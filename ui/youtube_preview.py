"""Lazy, in-memory thumbnail for a validated YouTube lesson link."""

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QPixmap
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply
from PySide6.QtWidgets import QLabel

from core.youtube import youtube_video_id


class YouTubePreview(QLabel):
    def __init__(self, url, parent=None):
        super().__init__("▶  YouTube", parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumHeight(120)
        self.setStyleSheet("background:#0b2436;color:#e5f6fa;border:1px solid #245064;border-radius:12px;font-size:23px;font-weight:800")
        video_id = youtube_video_id(url)
        if not video_id:
            return
        self._network = QNetworkAccessManager(self)
        request = QNetworkRequest(QUrl(f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"))
        request.setTransferTimeout(7000)
        reply = self._network.get(request)
        reply.finished.connect(lambda: self._received(reply))

    def _received(self, reply):
        try:
            if reply.error() != QNetworkReply.NetworkError.NoError:
                return
            data = reply.readAll()
            if len(data) > 1_500_000:
                return
            pixmap = QPixmap()
            if pixmap.loadFromData(data, "JPG"):
                self.setPixmap(pixmap.scaled(360, 203, Qt.AspectRatioMode.KeepAspectRatio,
                                             Qt.TransformationMode.SmoothTransformation))
        finally:
            reply.deleteLater()
