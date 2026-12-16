"""Lazy, in-memory thumbnail for a validated YouTube lesson link."""

from PySide6.QtCore import Qt, QUrl, QSize
from PySide6.QtGui import QPixmap
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply
from PySide6.QtWidgets import QLabel, QSizePolicy

from core.youtube import youtube_video_id


class YouTubePreview(QLabel):
    def __init__(self, url, parent=None):
        super().__init__("▶  YouTube", parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumWidth(0)
        policy=QSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self._source=QPixmap()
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
                self._source=pixmap
                self._fit_pixmap()
        finally:
            reply.deleteLater()

    def sizeHint(self):
        return QSize(320,180)

    def minimumSizeHint(self):
        return QSize(0,0)

    def heightForWidth(self,width):
        return max(1,round(width*9/16))

    def resizeEvent(self,event):
        super().resizeEvent(event)
        target_height=self.heightForWidth(event.size().width())
        if self.height()!=target_height:
            self.setFixedHeight(target_height)
        self._fit_pixmap()

    def _fit_pixmap(self):
        if not self._source.isNull():
            self.setPixmap(self._source.scaled(self.size(),Qt.AspectRatioMode.KeepAspectRatio,
                                               Qt.TransformationMode.SmoothTransformation))
