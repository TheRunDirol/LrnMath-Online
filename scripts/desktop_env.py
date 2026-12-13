"""Prepare a Desktop-only environment payload for a local PyInstaller build."""

from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from dotenv import dotenv_values


DESKTOP_ENV_KEYS = frozenset({
    "SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY", "SUPABASE_ANON_KEY",
    "LRNMATH_API_URL", "LRNMATH_API_ENV", "LRNMATH_WEBSITE_URL", "APP_BASE_URL",
    "AI_PROVIDER", "AI_TIMEOUT_MS",
    "GEMINI_MODEL", "GEMINI_TIMEOUT_MS",
    "OPENAI_MODEL", "OPENAI_BASE_URL",
    "DEEPSEEK_MODEL", "DEEPSEEK_BASE_URL",
    "CUSTOM_AI_MODEL", "CUSTOM_AI_BASE_URL",
})

_SECRET_ENV_SUFFIXES = ("_API_KEY", "_SECRET", "_SECRET_KEY", "_PASSWORD", "_TOKEN", "_PRIVATE_KEY")
_URL_ENV_KEYS = frozenset({
    "SUPABASE_URL", "LRNMATH_API_URL", "LRNMATH_WEBSITE_URL", "APP_BASE_URL",
    "OPENAI_BASE_URL", "DEEPSEEK_BASE_URL", "CUSTOM_AI_BASE_URL",
})
_SECRET_QUERY_KEYS = frozenset({
    "api_key", "api-key", "apikey", "x-api-key", "key", "access_token", "auth",
    "authorization", "client_secret", "clientsecret", "credential", "password",
    "secret", "signature", "sig", "token", "x-amz-security-token",
})
_STATIC_DATA_FILES = ("subjects.json", "exam_grading.json")
_STATIC_DATA_DIRECTORIES = ("lessons", "questions")


def _is_secret_key(name: str) -> bool:
    return name.endswith(_SECRET_ENV_SUFFIXES) or name in {
        "DATABASE_URL", "SUPABASE_SECRET_KEY", "SUPABASE_SERVICE_ROLE_KEY",
        "FLASK_SECRET_KEY", "JWT_SECRET", "SUPABASE_JWT_SECRET",
    }


def _url_contains_credentials(name: str, value: str) -> bool:
    if name not in _URL_ENV_KEYS:
        return False
    parsed = urlsplit(value)
    if parsed.username is not None or parsed.password is not None:
        return True
    return any(key.lower() in _SECRET_QUERY_KEYS for key, _ in parse_qsl(parsed.query, keep_blank_values=True))


def desktop_data_files(root: Path) -> list[tuple[str, str]]:
    """Return only packaged learning content, excluding runtime/local data."""
    root = Path(root)
    selected = [root / name for name in _STATIC_DATA_FILES]
    for directory in _STATIC_DATA_DIRECTORIES:
        folder = root / directory
        if folder.is_dir():
            selected.extend(path for path in folder.rglob("*") if path.is_file())
    return [(str(path), (Path("data") / path.relative_to(root)).as_posix())
            for path in sorted(selected) if path.is_file()]


def prepare_desktop_env(source: Path, destination: Path) -> Path:
    """Write non-secret Desktop settings; credentials stay in runtime environment."""
    values = dotenv_values(source)
    has_supabase_key = any(values.get(key) for key in ("SUPABASE_PUBLISHABLE_KEY", "SUPABASE_ANON_KEY"))
    missing = []
    if not values.get("SUPABASE_URL"):
        missing.append("SUPABASE_URL")
    if not has_supabase_key:
        missing.append("SUPABASE_PUBLISHABLE_KEY or SUPABASE_ANON_KEY")
    if missing:
        raise RuntimeError("Desktop environment is missing required settings: " + ", ".join(missing))

    selected = []
    for key in sorted(DESKTOP_ENV_KEYS):
        value = values.get(key)
        if value in (None, "") or _is_secret_key(key):
            continue
        if _url_contains_credentials(key, value):
            raise RuntimeError(
                f"{key} содержит встроенные учётные данные; значение скрыто и не будет упаковано."
            )
        selected.append((key, value))
    destination.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    for key, value in selected:
        escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r")
        lines.append(f'{key}="{escaped}"')
    destination.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return destination
