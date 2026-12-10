"""Existing LrnMath companion artwork shared by Desktop views."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_IMAGES = {"Луми": "lumi.svg", "Искра": "iskra.svg",
           "Пиксель": "pixel-mascot.svg", "Луна": "luna.svg"}


def pet_pixmap(name, size=88):
    path = Path(__file__).resolve().parents[1] / "website" / "static" / "images" / _IMAGES.get(name, "lumi.svg")
    result = QPixmap(size, size)
    result.fill(Qt.GlobalColor.transparent)
    if path.is_file():
        painter = QPainter(result)
        QSvgRenderer(str(path)).render(painter)
        painter.end()
    return result
