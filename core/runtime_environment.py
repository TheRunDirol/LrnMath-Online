"""Load the requested environment file without falling back to another project."""
import os
import sys
from io import StringIO
from pathlib import Path
import warnings

from dotenv import dotenv_values, load_dotenv
from dotenv.parser import parse_stream


def _validate_env_file(path):
    """Validate dotenv syntax without ever including values in diagnostics."""
    try:
        content = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise RuntimeError("Не удалось прочитать выбранный файл окружения.") from exc

    for binding in parse_stream(StringIO(content)):
        if binding.error:
            line = binding.original.line
            raise RuntimeError(
                f"Некорректная строка в файле окружения (строка {line}); значения скрыты."
            )
    return dotenv_values(stream=StringIO(content), interpolate=False)


def load_runtime_environment():
    # PyInstaller OneFile extracts bundled data beside the frozen modules.
    # Prefer that location so its embedded .env is found before the source fallback.
    bundle_root = getattr(sys, "_MEIPASS", None)
    root = Path(bundle_root) if bundle_root else Path(__file__).resolve().parents[1]
    override = os.getenv("LRNMATH_ENV_FILE", "").strip()
    path = root / (override or ".env")
    if override and not path.is_file():
        raise RuntimeError("Файл LRNMATH_ENV_FILE не найден. Проверьте настройки окружения.")
    if not path.is_file():
        return

    file_values = _validate_env_file(path)
    # Capture process-provided names before loading: dotenv values must never
    # override them, and a malformed file value must not rewrite them either.
    process_database_url = "DATABASE_URL" in os.environ
    # Process-level variables always win, including when an alternate env file
    # was selected explicitly.
    load_dotenv(path, override=False)

    # Recover a known malformed line where a following assignment was appended
    # to DATABASE_URL (for example, ".../postgresDEEPSEEK_API_KEY=..."). The
    # separate DEEPSEEK_API_KEY assignment remains parsed normally. This is
    # limited to the file value; an explicit process variable is untouched.
    marker = "DEEPSEEK_API_KEY="
    file_database_url = file_values.get("DATABASE_URL")
    if not process_database_url and isinstance(file_database_url, str) and marker in file_database_url:
        loaded_database_url = os.environ.get("DATABASE_URL", file_database_url)
        clean_url = loaded_database_url.split(marker, 1)[0].rstrip().strip("\"'")
        if not clean_url:
            raise RuntimeError(
                "DATABASE_URL в файле окружения повреждён соседним назначением; "
                "проверьте разделение строк. Значения скрыты."
            )
        os.environ["DATABASE_URL"] = clean_url
        warnings.warn(
            "В файле окружения обнаружено склеенное назначение DATABASE_URL и "
            "DEEPSEEK_API_KEY; DATABASE_URL восстановлен до следующего назначения. "
            "Проверьте перенос строки в файле. Значения скрыты.",
            RuntimeWarning,
            stacklevel=2,
        )
