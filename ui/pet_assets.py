"""Existing LrnMath companion artwork shared by Desktop views."""
from pathlib import Path
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_IMAGES = {"Луми": "lumi.svg", "Искра": "iskra.svg",
           "Пиксель": "pixel-mascot.svg", "Луна": "luna.svg"}


def pet_image_path(name):
    """Return the shared pet artwork from source or a PyInstaller bundle."""
    bundle_root = getattr(sys, "_MEIPASS", None)
    root = Path(bundle_root) if bundle_root else Path(__file__).resolve().parents[1]
    filename = _IMAGES.get(str(name), _IMAGES["Луми"])
    return root / "website" / "static" / "images" / filename


def pet_pixmap(name, size=88):
    result = QPixmap(size, size)
    result.fill(Qt.GlobalColor.transparent)
    path = pet_image_path(name)
    if path.is_file():
        renderer = QSvgRenderer(str(path))
        if not renderer.isValid():
            return result
        painter = QPainter(result)
        renderer.render(painter)
        painter.end()
    return result
