"""Load the requested environment file without falling back to another project."""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv


def load_runtime_environment():
    # PyInstaller OneFile extracts bundled data beside the frozen modules.
    # Prefer that location so its embedded .env is found before the source fallback.
    bundle_root = getattr(sys, "_MEIPASS", None)
    root = Path(bundle_root) if bundle_root else Path(__file__).resolve().parents[1]
    override = os.getenv("LRNMATH_ENV_FILE", "").strip()
    path = root / (override or ".env")
    if override and not path.is_file():
        raise RuntimeError("Файл LRNMATH_ENV_FILE не найден. Проверьте настройки окружения.")
    # Process-level variables always win, including when an alternate env file
    # was selected explicitly.
    load_dotenv(path, override=False)
