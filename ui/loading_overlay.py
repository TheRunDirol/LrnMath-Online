"""Small non-blocking overlay for first-time page construction."""
from ui.i18n import bind_message as _bind_ui_message, tr as _ui_tr

from time import monotonic
from uuid import uuid4

from PySide6.QtCore import QAbstractAnimation, QEvent, QObject, QPropertyAnimation, QEasingCurve, Qt, QTimer, Signal
from PySide6.QtWidgets import QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton, QSizePolicy, QVBoxLayout


class PageLoadingManager(QObject):
    loadComplete=Signal()
    FACTS = (
        "У матрицы ранга r есть ненулевой минор порядка r.",
        "Производная показывает локальную скорость изменения функции.",
        "Сумма углов треугольника на евклидовой плоскости равна 180°.",
        "Ряд Фибоначчи связан с золотым отношением через предел соседних членов.",
    )

    def __init__(self, parent):
        super().__init__(parent)
        self.parent=parent; self.request_id=None; self.retry_callback=None; self._active=False; self._filter_installed=False
        self._shown_at=0.0
        self.overlay=QFrame(parent); self.overlay.setObjectName("PageLoadingOverlay"); self.overlay.setStyleSheet(
            "QFrame#PageLoadingOverlay{background:rgba(7,16,25,235);border:1px solid #17404a;border-radius:14px;}"
        )
        self.opacity=QGraphicsOpacityEffect(self.overlay); self.opacity.setOpacity(1.0); self.overlay.setGraphicsEffect(self.opacity)
        self.animation=QPropertyAnimation(self.opacity,b"opacity",self); self.animation.setDuration(170)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hide_on_finish=False; self._pending_complete_id=None; self.animation.finished.connect(self._animation_finished)
        layout=QVBoxLayout(self.overlay); layout.setContentsMargins(22,22,22,22); layout.setSpacing(12)
        self.title=QLabel(); self.title.setStyleSheet("font-size:18px;font-weight:800;color:#00dce9"); layout.addWidget(self.title)
        self.status=QLabel("Подготавливаем раздел…"); self.status.setObjectName("Muted"); layout.addWidget(self.status)
        self.progress=QProgressBar(); self.progress.setRange(0,0); self.progress.setTextVisible(False); self.progress.setFixedHeight(5); layout.addWidget(self.progress)
        self.skeleton=QFrame(); self.skeleton.setObjectName("LoadingSkeleton")
        self.skeleton_parts=[];self.skeleton_bars=[]
        sk=QVBoxLayout(self.skeleton); sk.setContentsMargins(14,14,14,14); sk.setSpacing(12)
        hero=self._skeleton_part(104); sk.addWidget(hero)
        columns=QHBoxLayout(); columns.setSpacing(12)
        article=QVBoxLayout(); article.setSpacing(10)
        for height in (54,76,76):article.addWidget(self._skeleton_part(height))
        columns.addLayout(article,7)
        sidebar=QVBoxLayout(); sidebar.setSpacing(10)
        for height in (75,75,75):sidebar.addWidget(self._skeleton_part(height))
        columns.addLayout(sidebar,3); self.skeleton_sidebar=sidebar
        sk.addLayout(columns)
        layout.addWidget(self.skeleton,1)
        self.skeleton_opacity=QGraphicsOpacityEffect(self.skeleton)
        self.skeleton.setGraphicsEffect(self.skeleton_opacity)
        self.skeleton_pulse=QPropertyAnimation(self.skeleton_opacity,b"opacity",self)
        self.skeleton_pulse.setDuration(1100)
        self.skeleton_pulse.setStartValue(.78)
        self.skeleton_pulse.setKeyValueAt(.5,1.0)
        self.skeleton_pulse.setEndValue(.78)
        self.skeleton_pulse.setLoopCount(-1)
        self.skeleton_pulse.setEasingCurve(QEasingCurve.Type.InOutSine)
        self.fact=QLabel(); self.fact.setWordWrap(True); self.fact.setObjectName("Muted"); layout.addWidget(self.fact)
        self.retry=QPushButton("Повторить"); self.retry.setObjectName("Accent"); self.retry.clicked.connect(self._retry); self.retry.hide(); layout.addWidget(self.retry,0,Qt.AlignmentFlag.AlignLeft)
        self.overlay.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,True); self.error_dialog=None
        self.overlay.hide()
        if not self._filter_installed:
            parent.installEventFilter(self); self._filter_installed=True

    def set_theme(self, theme):
        """Match the loading surface to the active application theme."""
        light=theme=="light"
        self.overlay.setStyleSheet(
            "QFrame#PageLoadingOverlay{"
            f"background:{'#f4f1eb' if light else 'rgba(7,16,25,235)'};"
            f"border:1px solid {'#d6cec4' if light else '#17404a'};"
            "border-radius:14px;}"
        )
        self.title.setStyleSheet(
            f"font-size:18px;font-weight:800;color:{'#08747a' if light else '#00dce9'}"
        )
        self.skeleton.setStyleSheet(
            "QFrame#LoadingSkeleton{"
            f"background:{'#fffdf9' if light else '#0c1b27'};"
            f"border:1px solid {'#d6cec4' if light else '#1b3442'};"
            "border-radius:10px;}"
        )
        for part in self.skeleton_parts:
            part.setStyleSheet(
                f"background:{'#e8e4de' if light else '#18303b'};border-radius:9px"
            )
        for bar in self.skeleton_bars:
            bar.setStyleSheet(
                f"background:{'#cbd7d9' if light else '#315362'};border-radius:5px"
            )

    def _skeleton_part(self, height):
        part=QFrame(self.skeleton);part.setFixedHeight(height)
        part.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
        inner=QVBoxLayout(part);inner.setContentsMargins(14,12,14,10);inner.setSpacing(8)
        for width in (440,260,340)[:3 if height>90 else 2]:
            bar=QFrame(part);bar.setFixedHeight(9);bar.setMaximumWidth(width)
            bar.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
            self.skeleton_bars.append(bar);inner.addWidget(bar)
        inner.addStretch(1)
        self.skeleton_parts.append(part)
        return part

    def _show_if_pending(self, request_id):
        if request_id!=self.request_id or not self._active:return
        self.overlay.setGeometry(self.parent.rect())
        self.opacity.setOpacity(0.0)
        self.overlay.show(); self.overlay.raise_()
        self.animation.setStartValue(0.0); self.animation.setEndValue(1.0)
        self.animation.start()

    def eventFilter(self, watched, event):
        if watched is self.parent:
            if event.type() in (QEvent.Type.Resize,QEvent.Type.Show):
                self.overlay.setGeometry(self.parent.rect())
                if self._active:
                    self.overlay.show(); self.overlay.raise_()
            elif event.type() in (QEvent.Type.Hide,QEvent.Type.Close):
                self.animation.stop()
                self.skeleton_pulse.stop()
                self.overlay.hide()
                if event.type()==QEvent.Type.Close:
                    if self.error_dialog:self.error_dialog.close(); self.error_dialog=None
                    self._active=False; self.request_id=None; self.retry_callback=None
        return super().eventFilter(watched,event)

    def begin(self, title, callback):
        self.animation.stop()
        self._hide_on_finish=False; self._pending_complete_id=None
        self.request_id=uuid4().hex; self.retry_callback=callback; self._active=True
        self._shown_at=monotonic()
        _bind_ui_message(self.title,"Открываем: {title}",title=lambda:_ui_tr(title)); _bind_ui_message(self.status, "Подготавливаем раздел…", setter='setText')
        _bind_ui_message(self.fact,self.FACTS[int(self.request_id[:2],16)%len(self.FACTS)])
        self.retry.hide(); self.skeleton.show(); self.progress.show()
        self.skeleton_pulse.start()
        self.overlay.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,False)
        self._show_if_pending(self.request_id)
        return self.request_id

    def complete(self, request_id):
        if request_id!=self.request_id:return
        remaining=max(0,0.16-(monotonic()-self._shown_at))
        if remaining:
            QTimer.singleShot(max(1,int(remaining*1000)),lambda:self.complete(request_id))
            return
        self._active=False; self.retry_callback=None
        if not self.overlay.isVisible():
            self.loadComplete.emit()
            return
        # Let a real fade-in finish if page preparation completes during it.
        if self.animation.state()==QAbstractAnimation.State.Running and not self._hide_on_finish:
            self._pending_complete_id=request_id
            return
        self.animation.stop(); self.animation.setStartValue(self.opacity.opacity()); self.animation.setEndValue(0.0)
        self._hide_on_finish=True; self.animation.start()

    def _animation_finished(self):
        pending=self._pending_complete_id
        if pending is not None:
            self._pending_complete_id=None
            self.complete(pending)
            return
        if self._hide_on_finish:
            self._hide_on_finish=False
            self.skeleton_pulse.stop()
            self.overlay.hide(); self.overlay.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,True)
            self.loadComplete.emit()

    def fail(self, request_id, message):
        if request_id!=self.request_id:return
        self.animation.stop(); self._hide_on_finish=False; self._pending_complete_id=None; self.opacity.setOpacity(1.0)
        self.skeleton_pulse.stop()
        self._active=False; self.overlay.hide(); self.overlay.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,True)
        self.skeleton.hide(); self.progress.hide(); self.retry.hide()
        if self.error_dialog:self.error_dialog.close()
        dialog=QMessageBox(QMessageBox.Icon.Warning,"Не удалось открыть раздел",message,QMessageBox.StandardButton.NoButton,self.parent.window())
        retry=dialog.addButton("Повторить",QMessageBox.ButtonRole.AcceptRole); dialog.addButton("Закрыть",QMessageBox.ButtonRole.RejectRole)
        dialog.setModal(False); dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose,True); retry.clicked.connect(self._retry)
        self.error_dialog=dialog
        def closed(*_):
            if self.error_dialog is dialog:self.error_dialog=None
            if self.request_id==request_id:self.retry_callback=None
        dialog.finished.connect(closed); dialog.show()

    def _retry(self):
        callback=self.retry_callback
        self.retry_callback=None
        if callback:callback()
