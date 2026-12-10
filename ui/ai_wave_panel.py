"""Lightweight decorative waves behind the existing AI controls."""
import math

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame


class AiWavePanel(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("AiPanel")
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(80)
        self._timer.timeout.connect(self._advance)

    def showEvent(self, event):
        super().showEvent(event)
        self._timer.start()

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    def _advance(self):
        self._phase = (self._phase + 0.07) % (2 * math.pi)
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width, height = self.width(), self.height()
        if width < 100 or height < 160:
            return
        baseline = height * .72
        for index, (red, green, blue, alpha) in enumerate(((0, 216, 233, 90),
                                                             (36, 161, 220, 65),
                                                             (26, 196, 178, 50))):
            path = QPainterPath()
            for x in range(0, width + 5, 5):
                y = baseline + index * 12 + math.sin(x * .016 + self._phase + index * .8) * (11 + index * 3)
                y += math.sin(x * .029 - self._phase * .7) * 4
                if x == 0:path.moveTo(x, y)
                else:path.lineTo(x, y)
            painter.setPen(QPen(QColor(red, green, blue, alpha), 1.4))
            painter.drawPath(path)
