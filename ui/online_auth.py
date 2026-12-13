"""Email/password sign-in dialog with links to the canonical website auth flow."""
from PySide6.QtCore import QUrl, QThread, Signal, QPropertyAnimation, QEasingCurve, QAbstractAnimation
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,
    QPushButton,QMessageBox)
from core.online_client import OnlineNetworkError, OnlineSessionExpiredError, OnlineAPIError
from core.user_messages import user_error_message
import logging

logger=logging.getLogger(__name__)


class SignInWorker(QThread):
    finished_with_profile = Signal(object)
    failed = Signal(object)

    def __init__(self, client, email, password, parent=None):
        super().__init__(parent)
        self.client, self.email, self.password = client, email, password

    def run(self):
        try:
            self.client.sign_in(self.email, self.password)
            self.password = ""
            self.finished_with_profile.emit(self.client.get_profile(cache=False))
        except Exception as error:
            self.password = ""
            self.failed.emit(error)


class RecoverWorker(QThread):
    completed = Signal()
    failed = Signal(object)

    def __init__(self, client, email, parent=None):
        super().__init__(parent)
        self.client, self.email = client, email

    def run(self):
        try:
            self.client.reset_password(self.email)
            self.completed.emit()
        except Exception as error:self.failed.emit(error)


class OnlineAuthDialog(QDialog):
    def __init__(self,client,parent=None):
        super().__init__(parent)
        self.client=client
        self.worker=None;self.recovery_worker=None;self._pending_profile=None;self._fade=None
        self.setWindowTitle("Вход в LrnMath Online")
        self.setObjectName("OnlineAuth")
        self.setMinimumWidth(420);self.resize(480,390)
        self.setStyleSheet("""
            QDialog#OnlineAuth { background:#071019; }
            QDialog#OnlineAuth QLabel { color:#e5edf5; font-family:'Segoe UI'; font-size:13px; }
            QDialog#OnlineAuth QLabel#Muted { color:#96a6b6; }
            QDialog#OnlineAuth QLineEdit { background:#0d1924; color:#e5edf5;
                border:1px solid #294354; border-radius:9px; padding:9px; min-height:28px; }
            QDialog#OnlineAuth QPushButton { background:#10202c; color:#e5edf5;
                border:1px solid #294354; border-radius:9px; min-height:28px; padding:7px 12px; }
            QDialog#OnlineAuth QPushButton#Gradient { background:#00d8e7; color:#07151b;
                border:0; font-weight:800; }
        """)
        layout=QVBoxLayout(self);layout.setContentsMargins(32,30,32,30);layout.setSpacing(16)
        title=QLabel("LrnMath · Вход в аккаунт");title.setStyleSheet("font-size:22px;font-weight:800;color:#00dce9")
        layout.addWidget(title)
        hint=QLabel("Используйте один аккаунт на сайте и в приложении Windows.")
        hint.setWordWrap(True);hint.setObjectName("Muted");layout.addWidget(hint)
        self.email=QLineEdit();self.email.setPlaceholderText("Электронная почта");self.email.setClearButtonEnabled(True);layout.addWidget(self.email)
        self.password=QLineEdit();self.password.setPlaceholderText("Пароль");self.password.setEchoMode(QLineEdit.EchoMode.Password)
        password_row=QHBoxLayout();password_row.setSpacing(6);password_row.addWidget(self.password,1)
        self.password_visibility=QPushButton("Показать");self.password_visibility.setCheckable(True);self.password_visibility.setFixedWidth(92)
        self.password_visibility.toggled.connect(self._toggle_password_visibility);password_row.addWidget(self.password_visibility);layout.addLayout(password_row)
        self.status=QLabel();self.status.setWordWrap(True);self.status.setObjectName("Muted");layout.addWidget(self.status)
        row=QHBoxLayout();self.login=QPushButton("Войти");self.login.setObjectName("Gradient");self.login.clicked.connect(self._login);row.addWidget(self.login)
        self.create=QPushButton("Создать аккаунт");self.create.setObjectName("Ghost");self.create.clicked.connect(self._register);row.addWidget(self.create);layout.addLayout(row)
        row=QHBoxLayout();self.recover=QPushButton("Забыли пароль?");self.recover.setObjectName("Ghost");self.recover.clicked.connect(self._recover);row.addWidget(self.recover)
        # Desktop learning requires an authenticated account; cancel exits the app.
        layout.addLayout(row)
        if not self.client.auth_configured:
            self.login.setEnabled(False);self.recover.setEnabled(False)
            self.status.setText("Онлайн-вход пока не настроен. Для запуска Desktop настройте подключение и повторите попытку.")

    def _toggle_password_visibility(self,visible):
        from PySide6.QtWidgets import QLineEdit
        self.password.setEchoMode(QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password)
        self.password_visibility.setText("Скрыть" if visible else "Показать")

    def _register(self):
        QDesktopServices.openUrl(QUrl(self.client.website_url+"/register?source=desktop"))

    def _recover(self):
        email=self.email.text().strip()
        if not email:
            self.status.setText("Введите email, чтобы запросить ссылку для восстановления.");return
        if (self.recovery_worker and self.recovery_worker.isRunning()) or (self.worker and self.worker.isRunning()):return
        self.recover.setEnabled(False);self.status.setText("Отправляем ссылку восстановления…")
        self.recovery_worker=RecoverWorker(self.client,email,self)
        self.recovery_worker.completed.connect(lambda:self.status.setText("Если адрес зарегистрирован, инструкция для восстановления придёт на почту."))
        self.recovery_worker.failed.connect(lambda error:self.status.setText(user_error_message(error,"Не удалось отправить письмо. Проверьте Email и попробуйте снова.")))
        self.recovery_worker.finished.connect(lambda:self.recover.setEnabled(True))
        self.recovery_worker.start()

    def _login(self):
        email=self.email.text().strip();password=self.password.text()
        if not email or not password:
            self.status.setText("Введите email и пароль.");return
        if (self.worker and self.worker.isRunning()) or (self.recovery_worker and self.recovery_worker.isRunning()):return
        self.login.setEnabled(False);self.login.setText("Входим…");self.status.setText("Выполняется вход…")
        self.worker=SignInWorker(self.client,email,password,self)
        self.password.clear();self.worker.finished_with_profile.connect(self._signed_in)
        self.worker.failed.connect(self._sign_in_failed)
        self.worker.finished.connect(self._finish_login)
        self.worker.start()

    def _signed_in(self,profile):
        self._pending_profile=profile

    def _finish_login(self):
        self.login.setEnabled(True);self.login.setText("Войти")
        profile=self._pending_profile;self._pending_profile=None
        if profile is None:return
        if not profile.get("onboarding_completed"):
            QDesktopServices.openUrl(QUrl(self.client.website_url+"/login"))
            self.client.sign_out()
            self.status.setText("Завершите настройку аккаунта на сайте и войдите снова.")
            return
        self.login.setEnabled(False)
        self.status.setText("Будим питомца…")
        self._fade=QPropertyAnimation(self,b"windowOpacity",self)
        self._fade.setDuration(170);self._fade.setStartValue(1.0);self._fade.setEndValue(0.0)
        self._fade.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._fade.finished.connect(self.accept)
        self._fade.start()

    def _sign_in_failed(self,error):
        diagnostics=getattr(error,"diagnostics",{})
        logger.warning("Desktop sign-in failed type=%s status=%s code=%s stage=%s",
            type(error).__name__,getattr(error,"status_code",None),getattr(error,"code",None),
            diagnostics.get("stage") if isinstance(diagnostics,dict) else None)
        fallback="Не удалось войти. Проверьте Email и пароль, затем попробуйте снова."
        if isinstance(error,OnlineNetworkError):fallback="Нет соединения с сервером. Проверьте интернет; локальный прогресс сохранён."
        elif isinstance(error,OnlineSessionExpiredError):fallback="Сессия входа истекла. Введите Email и пароль ещё раз."
        elif isinstance(error,OnlineAPIError):fallback="Сервис входа временно недоступен. Попробуйте позже."
        self.status.setText(user_error_message(error,fallback))

    def reject(self):
        if (self.worker and self.worker.isRunning()) or (self.recovery_worker and self.recovery_worker.isRunning()) or (self._fade and self._fade.state()==QAbstractAnimation.State.Running):
            self.status.setText("Дождитесь завершения запроса входа.")
            return
        super().reject()
