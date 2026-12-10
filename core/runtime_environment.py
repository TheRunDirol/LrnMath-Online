"""Load the requested environment file without falling back to another project."""
import os
from pathlib import Path

from dotenv import load_dotenv


def load_runtime_environment():
    root = Path(__file__).resolve().parents[1]
    override = os.getenv("LRNMATH_ENV_FILE", "").strip()
    path = root / (override or ".env")
    if override and not path.is_file():
        raise RuntimeError("Файл LRNMATH_ENV_FILE не найден. Проверьте настройки окружения.")
    load_dotenv(path, override=bool(override))
