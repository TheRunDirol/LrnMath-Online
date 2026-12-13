"""Read-only PostgreSQL connection and role diagnostic.

Run from the repository root with the project's Python environment. This script
never prints DATABASE_URL and does not modify database state.
"""
import os
import re
import socket
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.exc import SQLAlchemyError  # noqa: E402
from core.runtime_environment import load_runtime_environment  # noqa: E402


def _exception_chain(error):
    seen = set()
    current = error
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        yield current
        current = getattr(current, "orig", None) or getattr(current, "__cause__", None)


def _sqlstate(error):
    for item in _exception_chain(error):
        state = getattr(item, "sqlstate", None) or getattr(item, "pgcode", None)
        if not state:
            state = getattr(getattr(item, "diag", None), "sqlstate", None)
        if state:
            return str(state)
    return None


def _safe_message(error):
    # Prefer the driver message; SQLAlchemy's full message may include a URL.
    original = next((item for item in _exception_chain(error) if item is not error), error)
    message = str(original)
    message = re.sub(
        r"(?i)\b(?:postgres(?:ql)?(?:\+[a-z0-9_.-]+)?|mysql|mariadb)://[^\s\"'<>]+",
        "<URL скрыт>", message,
    )
    message = re.sub(
        r"(?i)(\b(?:password|passwd|pwd|secret|token|api[_-]?key|authorization)\b\s*[:=]\s*)"
        r"(?:\"[^\"]*\"|'[^']*'|[^\s,;]+)",
        r"\1<скрыто>", message,
    )
    message = re.sub(r"(?i)\bBearer\s+[^\s,;]+", "Bearer <скрыто>", message)
    return message[:1000] or "Сообщение драйвера отсутствует"


def _error_class(error, state, safe_message):
    items = list(_exception_chain(error))
    message = safe_message.lower()
    codes = {getattr(item, "errno", None) for item in items}
    if any(isinstance(item, (socket.timeout, TimeoutError)) for item in items) or codes.intersection({110, 10060}):
        return "timeout"
    if state and state.startswith("28") or any(word in message for word in ("authentication failed", "password authentication", "invalid password")):
        return "authentication"
    if any(word in message for word in ("ssl", "tls", "certificate", "handshake")):
        return "SSL"
    if codes.intersection({111, 10061}) or "connection refused" in message:
        return "connection refused"
    if any(isinstance(item, socket.gaierror) for item in items) or any(
        word in message for word in ("could not translate host", "name or service not known", "getaddrinfo", "nodename nor servname")
    ):
        return "DNS"
    return "другая"


def main():
    load_runtime_environment()
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        print("Проверка не выполнена: DATABASE_URL не задан")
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
            connection.exec_driver_sql("SET LOCAL statement_timeout = '5s'")
            row = connection.execute(text("""
                SELECT current_user AS current_user,
                       session_user AS session_user,
                       r.rolsuper,
                       r.rolbypassrls
                FROM pg_roles AS r
                WHERE r.rolname = current_user
            """)).mappings().one()
            print("Подключение успешно; роль и атрибуты:")
            print(dict(row))

            table_rows = connection.execute(text("""
                SELECT requested.table_name,
                       (table_info.oid IS NOT NULL) AS exists,
                       pg_get_userbyid(table_info.relowner) AS owner,
                       table_info.relrowsecurity AS rls_enabled,
                       table_info.relforcerowsecurity AS force_rls,
                       (SELECT count(*)
                          FROM pg_policies AS policy
                         WHERE policy.schemaname = 'public'
                           AND policy.tablename = requested.table_name) AS policy_count
                FROM (VALUES ('memory_cards'),
                             ('user_memory_card_reviews')) AS requested(table_name)
                LEFT JOIN pg_namespace AS namespace
                  ON namespace.nspname = 'public'
                LEFT JOIN pg_class AS table_info
                  ON table_info.relnamespace = namespace.oid
                 AND table_info.relname = requested.table_name
                 AND table_info.relkind IN ('r', 'p')
                ORDER BY requested.table_name
            """)).mappings().all()
            print("Состояние таблиц Memory Cards:")
            for table_row in table_rows:
                print(dict(table_row))
        return 0
    except Exception as error:
        state = _sqlstate(error)
        message = _safe_message(error)
        print(f"Тип исключения: {type(error).__name__}")
        print(f"SQLSTATE: {state or 'недоступен'}")
        print(f"Класс ошибки: {_error_class(error, state, message)}")
        print(f"Сообщение: {message}")
        return 1
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
