"""Read-only preflight for a Supabase Preview separate from Production."""
from pathlib import Path
from urllib.parse import urlsplit
import argparse

from alembic.script import ScriptDirectory
from dotenv import dotenv_values
from sqlalchemy import URL, create_engine, text
from sqlalchemy.engine import make_url


class PreviewConfigurationError(ValueError):
    """A configuration problem safe to show without exposing connection values."""


def supabase_ref(url):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or not parsed.hostname.endswith(".supabase.co"):
        raise PreviewConfigurationError("Для проверки нужен HTTPS URL проекта *.supabase.co")
    return parsed.hostname.split(".")[0]


def database_matches(database: URL, ref):
    host = database.host or ""
    if host == f"db.{ref}.supabase.co":
        return database.port in (None, 5432)
    return host.endswith(".pooler.supabase.com") and (database.username or "").endswith(f".{ref}") and (
        database.port in (None, 5432)
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", default=".env.preview", type=Path)
    parser.add_argument("--production", default=".env", type=Path)
    args = parser.parse_args()
    if not args.preview.is_file() or not args.production.is_file():
        parser.exit(2, "Укажите два существующих файла настроек Preview и Production. Подключение не выполнялось.\n")
    preview, production = dotenv_values(args.preview), dotenv_values(args.production)
    required = ("SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY", "SUPABASE_SECRET_KEY",
                "DATABASE_URL", "FLASK_SECRET_KEY", "RATELIMIT_STORAGE_URI")
    missing = [key for key in required if not preview.get(key)]
    if missing:
        parser.exit(2, "В настройках Preview отсутствуют: " + ", ".join(missing) + "\n")
    try:
        ref = supabase_ref(preview["SUPABASE_URL"])
        production_ref = supabase_ref(production.get("SUPABASE_URL") or "")
        database = make_url(preview["DATABASE_URL"])
        if ref == production_ref or not database_matches(database, ref):
            raise PreviewConfigurationError("Проверьте отдельный проект Preview и соответствие Auth и PostgreSQL")
        if not database.drivername.startswith("postgres"):
            raise PreviewConfigurationError("Для Preview требуется PostgreSQL")
        if not preview["SUPABASE_PUBLISHABLE_KEY"].startswith("sb_publishable_"):
            raise PreviewConfigurationError("Укажите современный Publishable Key проекта Preview")
        if urlsplit(preview["RATELIMIT_STORAGE_URI"]).scheme not in ("redis", "rediss"):
            raise PreviewConfigurationError("Для Vercel требуется Redis")
        issuer = preview["SUPABASE_URL"].rstrip("/") + "/auth/v1"
        if preview.get("SUPABASE_JWT_ISSUER") not in (None, "", issuer):
            raise PreviewConfigurationError("SUPABASE_JWT_ISSUER отличается от адреса Auth Preview")
        if preview.get("SUPABASE_JWKS_URL") not in (None, "", issuer + "/.well-known/jwks.json"):
            raise PreviewConfigurationError("SUPABASE_JWKS_URL отличается от адреса JWKS Preview")
    except PreviewConfigurationError as error:
        parser.exit(2, str(error) + "\n")
    except Exception:
        parser.exit(2, "Некорректный формат настроек Preview. Подключение не выполнялось.\n")

    print("Проекты Preview и Production различаются. Auth и PostgreSQL Preview согласованы.")
    engine = create_engine(database.set(drivername="postgresql+psycopg"),
                           connect_args={"connect_timeout": 8}, hide_parameters=True)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            old = connection.execute(text("SELECT to_regclass('public.alembic_version')")).scalar()
            revisions = connection.execute(text("SELECT version_num FROM public.alembic_version")).scalars().all() if old else []
            has_cms = connection.execute(text("SELECT to_regclass('public.content_revisions') IS NOT NULL")).scalar()
            if has_cms:
                rls, readable = connection.execute(text("""
                    SELECT relrowsecurity, has_table_privilege('authenticated', oid, 'SELECT')
                    FROM pg_class WHERE oid = 'public.content_revisions'::regclass
                """)).one()
                print(f"RLS истории CMS: {rls}. Прямое чтение authenticated: {readable}.")
                if not rls or readable:
                    parser.exit(1, "Политики истории CMS не готовы.\n")
    except Exception as error:
        parser.exit(1, f"Проверка PostgreSQL завершилась ошибкой {type(error).__name__}.\n")
    finally:
        engine.dispose()
    scripts = ScriptDirectory(str(Path(__file__).resolve().parents[1] / "server" / "flask_migrations"))
    heads = scripts.get_heads()
    print("Alembic Preview:", ", ".join(revisions) or "база без ревизии")
    print("Alembic проекта:", ", ".join(heads))
    if sorted(revisions) != sorted(heads) or not has_cms:
        parser.exit(3, "База Preview подключена, но миграции ещё не доведены до текущей вершины.\n")


if __name__ == "__main__":
    main()
