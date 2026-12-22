"""Check published Desktop releases before opening the application."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

import requests
from PySide6.QtWidgets import QApplication, QMessageBox, QProgressDialog
from PySide6.QtCore import Qt

CURRENT_VERSION = "1.0.4"
RELEASE_API = "https://api.github.com/repos/TheRunDirol/LrnMath-Online/releases/latest"
ASSET_NAME = "LrnMath-Setup.exe"


def _version(value):
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", str(value))
    return tuple(map(int, match.groups())) if match else None


def available_release():
    response = requests.get(RELEASE_API, headers={"Accept": "application/vnd.github+json"},
                            timeout=(3, 5))
    response.raise_for_status()
    release = response.json()
    latest = _version(release.get("tag_name"))
    if release.get("draft") or release.get("prerelease") or not latest or latest <= _version(CURRENT_VERSION):
        return None
    for asset in release.get("assets", []):
        if asset.get("name") != ASSET_NAME:
            continue
        url, digest = asset.get("browser_download_url", ""), asset.get("digest", "")
        parsed = urlsplit(url)
        if (parsed.scheme == "https" and parsed.hostname == "github.com" and
                re.fullmatch(r"/TheRunDirol/LrnMath-Online/releases/download/[^/]+/LrnMath-Setup\.exe", parsed.path)):
            return str(release["tag_name"]), url, digest[7:].lower() if re.fullmatch(r"sha256:[0-9a-fA-F]{64}", digest) else None
    return str(release["tag_name"]), None, None


def install_required_update(parent=None):
    """Return 'installed', 'blocked', or None when no update can be checked."""
    if not getattr(sys, "frozen", False) or sys.platform != "win32":
        return None
    try:
        release = available_release()
    except (requests.RequestException, ValueError, TypeError):
        return None  # Offline learning remains available.
    if not release:
        return None
    version, url, expected = release
    if not url or expected is None:
        QMessageBox.warning(parent, "Обновление LrnMath",
                            "Для новой версии отсутствует контрольная сумма. Обновление заблокировано.")
        return "blocked"
    dialog = QProgressDialog(f"Загружаем обязательное обновление {version}…", "", 0, 100, parent)
    dialog.setCancelButton(None)
    dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
    dialog.setMinimumDuration(0)
    dialog.show()
    target = Path(tempfile.gettempdir()) / f"LrnMath-Setup-{version}.exe"
    temp = target.with_suffix(".part")
    try:
        with requests.get(url, stream=True, timeout=(5, 30)) as response:
            response.raise_for_status()
            if urlsplit(response.url).scheme != "https":
                raise ValueError("Unsafe download URL")
            size = int(response.headers.get("Content-Length", 0) or 0)
            if size > 500_000_000:
                raise ValueError("Installer too large")
            digest = hashlib.sha256()
            received = 0
            with temp.open("wb") as output:
                for chunk in response.iter_content(256 * 1024):
                    if not chunk:
                        continue
                    received += len(chunk)
                    if received > 500_000_000:
                        raise ValueError("Installer too large")
                    digest.update(chunk)
                    output.write(chunk)
                    if size:
                        dialog.setValue(min(99, int(received * 100 / size)))
                    QApplication.processEvents()
        if digest.hexdigest() != expected:
            raise ValueError("Installer checksum mismatch")
        temp.replace(target)
        dialog.setValue(100)
        subprocess.Popen([str(target), "/SILENT", "/CLOSEAPPLICATIONS", "/NORESTART"],
                         close_fds=True)
        return "installed"
    except (requests.RequestException, OSError, ValueError):
        QMessageBox.warning(parent, "Обновление LrnMath",
                            "Не удалось безопасно загрузить обновление. Проверьте подключение и повторите запуск.")
        return "blocked"
    finally:
        dialog.close()
        temp.unlink(missing_ok=True)
