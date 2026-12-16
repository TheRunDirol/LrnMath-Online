"""Startup transition and an event-loop friendly worker for remote reads."""
from ui.i18n import bind_message as _bind_ui_message, tr as _ui_tr
from PySide6.QtCore import Qt, QEventLoop, QPropertyAnimation, QEasingCurve, QThread, QTimer, Signal
from PySide6.QtWidgets import QDialog, QLabel, QProgressBar, QVBoxLayout

from ui.pet_assets import pet_pixmap


class NetworkCall(QThread):
    result = Signal(object)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self.fn = fn

    def run(self):
        try: self.result.emit((True, self.fn()))
        except Exception as error: self.result.emit((False, error))


class StartupSplash(QDialog):
    def __init__(self):
        super().__init__(None)
        _bind_ui_message(self, "LrnMath · Загрузка", setter='setWindowTitle')
        self.setMinimumSize(460, 340)
        self.setStyleSheet("""
            QDialog { background:#071019; color:#e5edf5; }
            QLabel { color:#e5edf5; font-family:'Segoe UI'; }
            QProgressBar { background:#12303a; border:0; border-radius:3px; min-height:6px; max-height:6px; }
            QProgressBar::chunk { background:#00dce9; }
        """)
        layout = QVBoxLayout(self); layout.setContentsMargins(40, 35, 40, 35); layout.setSpacing(16)
        logo = QLabel("LrnMath"); logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setStyleSheet("font-size:32px;font-weight:800;color:#00dce9"); layout.addWidget(logo)
        self.pet = QLabel(); self.pet.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pet.setPixmap(pet_pixmap("Луми", 108)); layout.addWidget(self.pet)
        self.message = QLabel("Входим в аккаунт..."); self.message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.message.setStyleSheet("font-size:16px"); layout.addWidget(self.message)
        self.progress = QProgressBar(); self.progress.setRange(0, 0); layout.addWidget(self.progress)
        self._angle = 0
        self._pulse = QTimer(self); self._pulse.setInterval(260); self._pulse.timeout.connect(self._animate_pet)
        self._pulse.start()
        self._fade = None; self._entry = None; self._exit = None

    def showEvent(self, event):
        super().showEvent(event)
        if self._entry is None:
            self.setWindowOpacity(0.0)
            self._entry = QPropertyAnimation(self, b"windowOpacity", self)
            self._entry.setDuration(200)
            self._entry.setStartValue(0.0); self._entry.setEndValue(1.0)
            self._entry.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._entry.start()

    def _animate_pet(self):
        self._angle = (self._angle + 1) % 4
        self.pet.setPixmap(pet_pixmap(self._pet_name, 104 + (self._angle % 3) * 4))

    _pet_name = "Луми"

    def stage(self, message, pet_name=None):
        self.message.setText(message)
        if pet_name:
            self._pet_name = pet_name
            self.pet.setPixmap(pet_pixmap(pet_name, 108))

    def call(self, fn):
        """Wait for a network result while the Qt event loop keeps painting."""
        loop = QEventLoop(self)
        worker = NetworkCall(fn, self)
        box = []
        worker.result.connect(lambda value: box.append(value))
        worker.finished.connect(loop.quit)
        worker.start(); loop.exec(); worker.wait()
        worker.deleteLater()
        if not box: raise RuntimeError("Сетевой запрос завершился без ответа")
        success, value = box[0]
        if success: return value
        raise value

    def finish(self, window):
        selected_pet=window.db.profile().get("pet","Луми") if hasattr(window,"db") else "Луми"
        self.stage("Загружаем ваши занятия...",selected_pet)
        if self._entry:self._entry.stop()
        window._startup_transition = self
        window.setWindowOpacity(0.0); window.show()
        self._fade = QPropertyAnimation(window, b"windowOpacity", window)
        self._fade.setDuration(320); self._fade.setStartValue(0.0); self._fade.setEndValue(1.0)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._exit = QPropertyAnimation(self, b"windowOpacity", self)
        self._exit.setDuration(320); self._exit.setStartValue(1.0); self._exit.setEndValue(0.0)
        self._exit.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._exit.finished.connect(lambda:setattr(window,"_startup_transition",None))
        self._exit.finished.connect(self.close)
        self._fade.finished.connect(lambda:window.setWindowOpacity(1.0))
        self._exit.start()
        self._fade.start()
