"""Prepare a Desktop-only environment payload for a local PyInstaller build."""

from pathlib import Path

from dotenv import dotenv_values


DESKTOP_ENV_KEYS = frozenset({
    "SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY", "SUPABASE_ANON_KEY",
    "LRNMATH_API_URL", "LRNMATH_API_ENV", "LRNMATH_WEBSITE_URL", "APP_BASE_URL",
    "AI_PROVIDER", "AI_TIMEOUT_MS",
    "GEMINI_API_KEY", "GEMINI_MODEL", "GEMINI_TIMEOUT_MS",
    "OPENAI_API_KEY", "OPENAI_MODEL", "OPENAI_BASE_URL",
    "DEEPSEEK_API_KEY", "DEEPSEEK_MODEL", "DEEPSEEK_BASE_URL",
    "CUSTOM_AI_API_KEY", "CUSTOM_AI_MODEL", "CUSTOM_AI_BASE_URL",
})


def prepare_desktop_env(source: Path, destination: Path) -> Path:
    """Write only settings read by Desktop; never include server credentials."""
    values = dotenv_values(source)
    has_supabase_key = any(values.get(key) for key in ("SUPABASE_PUBLISHABLE_KEY", "SUPABASE_ANON_KEY"))
    missing = []
    if not values.get("SUPABASE_URL"):
        missing.append("SUPABASE_URL")
    if not has_supabase_key:
        missing.append("SUPABASE_PUBLISHABLE_KEY or SUPABASE_ANON_KEY")
    if missing:
        raise RuntimeError("Desktop environment is missing required settings: " + ", ".join(missing))

    selected = [(key, values[key]) for key in sorted(DESKTOP_ENV_KEYS)
                if values.get(key) not in (None, "")]
    destination.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    for key, value in selected:
        escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r")
        lines.append(f'{key}="{escaped}"')
    destination.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return destination
