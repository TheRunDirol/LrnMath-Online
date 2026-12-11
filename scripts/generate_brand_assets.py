"""Render all LrnMath brand icons from the canonical SVG source."""
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "assets" / "lrnmath.svg"
WEB = ROOT / "website" / "static" / "icons"


def render(size: int) -> Image.Image:
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    QSvgRenderer(QByteArray(SOURCE.read_bytes())).render(painter)
    painter.end()
    buffer = image.bits()
    return Image.frombytes("RGBA", (size, size), bytes(buffer), "raw", "BGRA")


def main():
    WEB.mkdir(parents=True, exist_ok=True)
    (WEB / "lrnmath.svg").write_bytes(SOURCE.read_bytes())
    for size, name in ((16, "favicon-16.png"), (32, "favicon-32.png"),
                       (180, "apple-touch-icon.png"), (192, "icon-192.png"),
                       (512, "icon-512.png")):
        render(size).save(WEB / name, optimize=True)
    render(256).save(ROOT / "assets" / "lrnmath.ico", format="ICO",
                     sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    render(64).save(WEB / "favicon.ico", format="ICO", sizes=[(16, 16), (32, 32)])


if __name__ == "__main__":
    main()
