"""Read-only Production PostgreSQL audit for the Memory Cards schema.

Run from the repository root with the project's Python environment. The script
uses DATABASE_URL without printing it and runs all catalog reads in a
READ-ONLY transaction. It never changes schema or data.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from sqlalchemy import create_engine, text  # noqa: E402
from core.runtime_environment import load_runtime_environment  # noqa: E402
from check_postgres_connection import _error_class, _safe_message, _sqlstate  # noqa: E402


TABLES_SQL = text("""
    SELECT requested.table_name,
           (table_info.oid IS NOT NULL) AS exists,
           pg_get_userbyid(table_info.relowner) AS owner,
           table_info.relrowsecurity AS rls_enabled,
           table_info.relforcerowsecurity AS force_rls
    FROM (VALUES ('memory_cards'), ('user_memory_card_reviews')) AS requested(table_name)
    LEFT JOIN pg_namespace AS namespace ON namespace.nspname = 'public'
    LEFT JOIN pg_class AS table_info
      ON table_info.relnamespace = namespace.oid
     AND table_info.relname = requested.table_name
     AND table_info.relkind IN ('r', 'p')
    ORDER BY requested.table_name
""")

ROLES_SQL = text("""
    SELECT roles.rolname,
           roles.rolcanlogin,
           roles.rolinherit,
           roles.rolsuper,
           roles.rolcreatedb,
           roles.rolcreaterole,
           roles.rolreplication,
           roles.rolbypassrls
    FROM pg_roles AS roles
    WHERE roles.rolname IN (current_user, 'anon', 'authenticated', 'service_role')
    ORDER BY roles.rolname
""")

POLICIES_SQL = text("""
    SELECT requested.table_name,
           policy.policyname,
           policy.permissive,
           policy.roles,
           policy.cmd,
           (policy.qual IS NOT NULL) AS has_using,
           (policy.with_check IS NOT NULL) AS has_with_check
    FROM (VALUES ('memory_cards'), ('user_memory_card_reviews')) AS requested(table_name)
    LEFT JOIN pg_policies AS policy
      ON policy.schemaname = 'public'
     AND policy.tablename = requested.table_name
    ORDER BY requested.table_name, policy.policyname
""")

PRIVILEGES_SQL = text("""
    WITH requested_tables(table_name) AS (
        VALUES ('memory_cards'), ('user_memory_card_reviews')
    ),
    requested_roles(label, role_name) AS (
        VALUES ('current_user', current_user::text),
               ('anon', 'anon'),
               ('authenticated', 'authenticated'),
               ('service_role', 'service_role')
    ),
    requested_privileges(privilege) AS (
        VALUES ('SELECT'), ('INSERT'), ('UPDATE'), ('DELETE'),
               ('TRUNCATE'), ('REFERENCES'), ('TRIGGER')
    )
    SELECT requested_tables.table_name,
           requested_roles.label AS role,
           requested_privileges.privilege,
           CASE WHEN table_info.oid IS NULL OR role_info.oid IS NULL THEN NULL
                ELSE has_table_privilege(role_info.rolname, table_info.oid,
                                         requested_privileges.privilege)
           END AS granted
    FROM requested_tables
    CROSS JOIN requested_roles
    CROSS JOIN requested_privileges
    LEFT JOIN pg_roles AS role_info ON role_info.rolname = requested_roles.role_name
    LEFT JOIN pg_namespace AS namespace ON namespace.nspname = 'public'
    LEFT JOIN pg_class AS table_info
      ON table_info.relnamespace = namespace.oid
     AND table_info.relname = requested_tables.table_name
     AND table_info.relkind IN ('r', 'p')
    ORDER BY requested_tables.table_name, requested_roles.label, requested_privileges.privilege
""")

ACL_SQL = text("""
    SELECT requested.table_name,
           COALESCE(grantee.rolname, 'PUBLIC') AS grantee,
           grantor.rolname AS grantor,
           acl.privilege_type,
           acl.is_grantable
    FROM (VALUES ('memory_cards'), ('user_memory_card_reviews')) AS requested(table_name)
    JOIN pg_namespace AS namespace ON namespace.nspname = 'public'
    JOIN pg_class AS table_info
      ON table_info.relnamespace = namespace.oid
     AND table_info.relname = requested.table_name
     AND table_info.relkind IN ('r', 'p')
    CROSS JOIN LATERAL aclexplode(
        COALESCE(table_info.relacl, acldefault('r', table_info.relowner))
    ) AS acl
    LEFT JOIN pg_roles AS grantee ON grantee.oid = acl.grantee
    LEFT JOIN pg_roles AS grantor ON grantor.oid = acl.grantor
    ORDER BY requested.table_name, grantee, acl.privilege_type
""")

CONSTRAINTS_SQL = text("""
    SELECT requested.table_name,
           constraint_info.conname AS name,
           constraint_info.contype AS type,
           pg_get_constraintdef(constraint_info.oid, true) AS definition,
           constraint_info.convalidated AS validated
    FROM (VALUES ('memory_cards'), ('user_memory_card_reviews')) AS requested(table_name)
    LEFT JOIN pg_namespace AS namespace ON namespace.nspname = 'public'
    LEFT JOIN pg_class AS table_info
      ON table_info.relnamespace = namespace.oid
     AND table_info.relname = requested.table_name
     AND table_info.relkind IN ('r', 'p')
    LEFT JOIN pg_constraint AS constraint_info ON constraint_info.conrelid = table_info.oid
    ORDER BY requested.table_name, constraint_info.contype, constraint_info.conname
""")

INDEXES_SQL = text("""
    WITH expected_indexes(table_name, index_name, expected_columns, expected_unique) AS (
        VALUES
            ('memory_cards', 'memory_cards_pkey', ARRAY['id']::text[], true),
            ('memory_cards', 'ix_memory_cards_topic_id', ARRAY['topic_id']::text[], false),
            ('user_memory_card_reviews', 'user_memory_card_reviews_pkey', ARRAY['event_id']::text[], true),
            ('user_memory_card_reviews', 'ix_user_memory_card_reviews_user_id', ARRAY['user_id']::text[], false),
            ('user_memory_card_reviews', 'ix_user_memory_card_reviews_card_id', ARRAY['card_id']::text[], false)
    )
    SELECT expected_indexes.table_name,
           expected_indexes.index_name AS expected_index,
           index_class.relname AS found_index,
           expected_indexes.expected_columns,
           actual.columns AS actual_columns,
           expected_indexes.expected_unique,
           index_info.indisunique AS unique_index,
           index_info.indisvalid AS valid,
           pg_get_indexdef(index_class.oid) AS definition,
           (index_class.oid IS NOT NULL
            AND index_info.indisvalid
            AND actual.columns = expected_indexes.expected_columns
            AND index_info.indisunique = expected_indexes.expected_unique) AS matches_migration
    FROM expected_indexes
    LEFT JOIN pg_namespace AS namespace ON namespace.nspname = 'public'
    LEFT JOIN pg_class AS table_info
      ON table_info.relnamespace = namespace.oid
     AND table_info.relname = expected_indexes.table_name
     AND table_info.relkind IN ('r', 'p')
    LEFT JOIN pg_class AS index_class
      ON index_class.relnamespace = namespace.oid
     AND index_class.relname = expected_indexes.index_name
     AND index_class.relkind = 'i'
    LEFT JOIN pg_index AS index_info
      ON index_info.indexrelid = index_class.oid
     AND index_info.indrelid = table_info.oid
    LEFT JOIN LATERAL (
        SELECT array_agg(attribute.attname::text ORDER BY key_column.ordinality) AS columns
        FROM unnest(index_info.indkey) WITH ORDINALITY AS key_column(attnum, ordinality)
        JOIN pg_attribute AS attribute
          ON attribute.attrelid = table_info.oid
         AND attribute.attnum = key_column.attnum
        WHERE key_column.ordinality <= index_info.indnkeyatts
    ) AS actual ON true
    ORDER BY expected_indexes.table_name, expected_indexes.index_name
""")


def _print_section(title, rows):
    print(f"\n{title}")
    for row in rows:
        print("  " + repr(dict(row)))


def _run_section(connection, title, operation):
    """Run each catalog check behind a savepoint so one failure is isolated."""
    try:
        with connection.begin_nested():
            result = operation()
    except Exception as error:
        state = _sqlstate(error)
        message = _safe_message(error)
        print(f"\nWARNING: проверка «{title}» не выполнена; аудит продолжается.")
        print(f"  Тип: {type(error).__name__}; SQLSTATE: {state or 'недоступен'}")
        print(f"  Класс: {_error_class(error, state, message)}; сообщение: {message}")
        return None
    return result


def _print_index_report(rows):
    print("\nИндексы: сравнение с Alembic Memory Cards")
    if rows is None:
        return
    for row in rows:
        details = dict(row)
        if details["matches_migration"] is True:
            print("  OK " + repr(details))
        else:
            print("  WARNING: ожидаемый индекс отсутствует или отличается: " + repr(details))


def main():
    load_runtime_environment()
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        print("Аудит не выполнен: DATABASE_URL не задан.")
        return 2
    if database_url.startswith(("postgres://", "postgresql://")):
        database_url = "postgresql+psycopg://" + database_url.partition("://")[2]

    engine = create_engine(
        database_url,
        connect_args={"connect_timeout": 5},
        hide_parameters=True,
    )
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            connection.exec_driver_sql("SET LOCAL statement_timeout = '10s'")

            print("PostgreSQL: read-only аудит Memory Cards")
            print("Результаты содержат только метаданные схемы и ролей; секреты не выводятся.")

            def revision_check():
                exists = connection.execute(
                    text("SELECT to_regclass('public.alembic_version') IS NOT NULL")
                ).scalar_one()
                if not exists:
                    return None
                return connection.execute(
                    text("SELECT version_num FROM public.alembic_version ORDER BY version_num")
                ).scalars().all()

            revisions = _run_section(connection, "Alembic-ревизия", revision_check)
            print("\nТекущая Alembic-ревизия:")
            if revisions is None:
                print("  WARNING: таблица ревизий отсутствует либо проверка не удалась")
            else:
                print("  " + (", ".join(revisions) if revisions else "таблица есть, записей нет"))

            checks = (
                ("Таблицы, владельцы и RLS", TABLES_SQL),
                ("Роли и атрибуты (без секретных полей)", ROLES_SQL),
                ("Политики RLS", POLICIES_SQL),
                ("Эффективные табличные привилегии", PRIVILEGES_SQL),
                ("Явные ACL / GRANT-записи", ACL_SQL),
                ("Ограничения", CONSTRAINTS_SQL),
            )
            for title, query in checks:
                rows = _run_section(
                    connection, title,
                    lambda query=query: connection.execute(query).mappings().all(),
                )
                if rows is not None:
                    _print_section(title, rows)

            index_rows = _run_section(
                connection, "индексы", lambda: connection.execute(INDEXES_SQL).mappings().all()
            )
            _print_index_report(index_rows)
        return 0
    except Exception as error:
        state = _sqlstate(error)
        message = _safe_message(error)
        print("\nАудит прерван:")
        print(f"  Тип исключения: {type(error).__name__}")
        print(f"  SQLSTATE: {state or 'недоступен'}")
        print(f"  Класс ошибки: {_error_class(error, state, message)}")
        print(f"  Сообщение: {message}")
        return 1
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
