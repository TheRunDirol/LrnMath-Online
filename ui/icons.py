"""Small, consistent inline SVG icon set for the PySide6 interface."""

from functools import lru_cache

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer


_PATHS = {
    "home": '<path d="m3 10 9-7 9 7"/><path d="M5 9v12h14V9"/><path d="M9 21v-6h6v6"/>',
    "brain": '<path d="M12 18V5a3 3 0 0 0-5.6-1.5A4 4 0 0 0 4 10a4 4 0 0 0 1 7.8A3.5 3.5 0 0 0 12 18Z"/><path d="M12 8a2 2 0 0 1 2-2h.5a3 3 0 0 1 5.5 1.5 3 3 0 0 1-.7 6A3.5 3.5 0 0 1 12 18"/><path d="M8 8h.1M6 13h.1m4 4h.1m6-10h.1m2 7h.1"/>',
    "activity": '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
    "calculator": '<rect x="4" y="2.5" width="16" height="19" rx="2"/><path d="M8 6h8v4H8zM8 14h.01M12 14h.01M16 14h.01M8 18h.01M12 18h.01M16 18h.01"/>',
    "book_open": '<path d="M12 7v14"/><path d="M3 18V5a2 2 0 0 1 2-2h3a4 4 0 0 1 4 4 4 4 0 0 1 4-4h3a2 2 0 0 1 2 2v13a2 2 0 0 1-2 2h-4a3 3 0 0 0-3 2 3 3 0 0 0-3-2H5a2 2 0 0 1-2-2Z"/>',
    "clipboard_list": '<rect x="5" y="4" width="14" height="18" rx="2"/><path d="M9 4.5h6a1 1 0 0 0 1-1v-1H8v1a1 1 0 0 0 1 1ZM9 10h6M9 14h6M9 18h3"/>',
    "grid": '<rect x="3" y="3" width="8" height="8" rx="1"/><rect x="13" y="3" width="8" height="8" rx="1"/><rect x="3" y="13" width="8" height="8" rx="1"/><rect x="13" y="13" width="8" height="8" rx="1"/>',
    "triangle": '<path d="m12 3 10 18H2L12 3Z"/><path d="M12 3v18M2 21l15-9"/>',
    "chart_line": '<path d="M3 3v18h18"/><path d="m7 14 4-4 3 3 6-7"/><path d="M16 6h4v4"/>',
    "chart_spline": '<path d="M3 20h18M4 16c3 0 3-8 7-8s4 5 9-4"/><circle cx="4" cy="16" r="1"/><circle cx="11" cy="8" r="1"/><circle cx="20" cy="4" r="1"/>',
    "sigma": '<path d="M19 5H7l7 7-7 7h12"/>',
    "infinity": '<path d="M6.5 16.5c-2.2 0-3.5-1.8-3.5-4s1.3-4 3.5-4c3.4 0 7.6 8 11 8 2.2 0 3.5-1.8 3.5-4s-1.3-4-3.5-4c-3.4 0-7.6 8-11 8Z"/>',
    "function_square": '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M15 7h-3a2 2 0 0 0-2 2v8m-2-5h5"/>',
    "pie_chart": '<path d="M12 3a9 9 0 1 0 9 9h-9V3Z"/><path d="M16 3.7A9 9 0 0 1 20.3 8H16V3.7Z"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="m19.4 15 .1.1 1.3 1-1.4 2.4-1.6-.6a8 8 0 0 1-1.7 1l-.3 1.7h-2.8l-.3-1.7a8 8 0 0 1-1.7-1l-1.6.6L6 16.1l1.3-1a7 7 0 0 1 0-2l-1.3-1L7.4 9.7l1.6.6a8 8 0 0 1 1.7-1L11 7.6h2.8l.3 1.7a8 8 0 0 1 1.7 1l1.6-.6 1.4 2.4-1.3 1a7 7 0 0 1-.1 1.9Z"/>',
    "message": '<path d="M21 11.5a8.4 8.4 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.4 8.4 0 0 1-3.8-.9L3 21l1.9-5.7a8.4 8.4 0 0 1-.9-3.8A8.5 8.5 0 0 1 8.7 4a8.4 8.4 0 0 1 3.8-.9h.5a8.5 8.5 0 0 1 8 8v.4Z"/>',
    "layers": '<path d="m12 2 9 5-9 5-9-5 9-5Z"/><path d="m3 12 9 5 9-5M3 17l9 5 9-5"/>',
    "file_text": '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/><path d="M14 2v6h6M8 13h8M8 17h8"/>',
    "check": '<path d="m5 12 4 4L19 6"/>',
    "arrow_left": '<path d="m15 18-6-6 6-6M9 12h12"/>',
    "arrow_right": '<path d="m9 18 6-6-6-6M3 12h12"/>',
    "play": '<path d="m8 5 12 7-12 7V5Z"/>',
    "pause": '<path d="M8 5h3v14H8zM15 5h3v14h-3z"/>',
    "rotate": '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/>',
    "spiral": '<path d="M12 12c0-1.7 1.3-3 3-3s3 1.3 3 3-1.3 3-3 3H8a5 5 0 1 1 5-5"/><path d="M13 5a7 7 0 1 0 7 7"/>',
    "bell": '<path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9"/><path d="M10 21h4"/>',
    "award": '<circle cx="12" cy="8" r="5"/><path d="m8.7 12-1.2 9 4.5-2.6 4.5 2.6-1.2-9"/><path d="m12 5 1 2 2.2.3-1.6 1.5.4 2.2-2-1-2 1 .4-2.2-1.6-1.5L11 7z"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M5 21a7 7 0 0 1 14 0"/>',
    "logout": '<path d="M10 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h5"/><path d="M14 7l5 5-5 5M8 12h11"/>',
    "sparkles": '<path d="m12 3 1.9 5.8L20 11l-6.1 2.2L12 19l-1.9-5.8L4 11l6.1-2.2L12 3Z"/><path d="m19 14 .9 2.1L22 17l-2.1.9L19 20l-.9-2.1L16 17l2.1-.9L19 14Z"/>',
    "panel_right_close": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M15 4v16M11 10l-2 2 2 2"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "edit": '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L8 18l-4 1 1-4Z"/>',
    "trash": '<path d="M3 6h18M8 6V4h8v2m3 0-1 15H6L5 6m4 4v7m6-7v7"/>',
}


@lru_cache(maxsize=256)
def icon(name, size=18, color="#a8b2c3"):
    """Render a crisp 3× SVG-backed QIcon at the requested logical size."""
    path=_PATHS.get(name,_PATHS["grid"])
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{path}</svg>'
    renderer=QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pixmap=QPixmap(64,64); pixmap.fill(Qt.GlobalColor.transparent)
    painter=QPainter(pixmap); renderer.render(painter); painter.end()
    return QIcon(pixmap)


def icon_size(size=18):
    return QSize(size,size)

