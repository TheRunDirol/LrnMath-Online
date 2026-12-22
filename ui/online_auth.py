"""Email/password sign-in dialog with links to the canonical website auth flow."""
from ui.i18n import bind_message as _bind_ui_message, tr as _ui_tr
import threading
import re
from PySide6.QtCore import QUrl, QThread, Signal, QPropertyAnimation, QEasingCurve, QAbstractAnimation, Qt
from PySide6.QtGui import QDesktopServices, QIcon
from pathlib import Path
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,
    QPushButton,QMessageBox)
from core.online_client import OnlineNetworkError, OnlineSessionExpiredError, OnlineAPIError
from core.google_oauth import google_sign_in, OAuthCancelled, OAuthTimeout
from ui.password_recovery import PasswordRecoveryDialog
from ui.i18n import retranslate_widgets, tr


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


class GoogleSignInWorker(QThread):
    browser_url = Signal(str)
    finished_with_profile = Signal(object)
    failed = Signal(object)

    def __init__(self, client, parent=None):
        super().__init__(parent)
        self.client = client
        self.cancelled = threading.Event()

    def run(self):
        try:
            google_sign_in(self.client, self.browser_url.emit, self.cancelled)
            if not self.cancelled.is_set():
                try:
                    profile = self.client.get_profile(cache=False)
                except Exception as error:
                    error.oauth_stage = "profile"
                    raise
                self.finished_with_profile.emit(profile)
        except OAuthCancelled:
            pass
        except Exception as error:
            self.failed.emit(error)


class OnlineAuthDialog(QDialog):
    def __init__(self,client,parent=None):
        super().__init__(parent)
        self.client=client
        settings=client.database.get_json_setting("ui_preferences", {}) or {}
        self.oauth_language=settings.get("language") if settings.get("language") in ("ru","kk","en") else "ru"
        self.worker=None;self._pending_profile=None;self._fade=None;self._close_when_done=False
        _bind_ui_message(self, "Вход в LrnMath Online", setter='setWindowTitle')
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
        self.email=QLineEdit();_bind_ui_message(self.email, "Электронная почта", setter='setPlaceholderText');self.email.setClearButtonEnabled(True);layout.addWidget(self.email)
        self.password=QLineEdit();_bind_ui_message(self.password, "Пароль", setter='setPlaceholderText');self.password.setEchoMode(QLineEdit.EchoMode.Password)
        password_row=QHBoxLayout();password_row.setSpacing(6);password_row.addWidget(self.password,1)
        self.password_visibility=QPushButton("Показать");self.password_visibility.setCheckable(True);self.password_visibility.setFixedWidth(92)
        self.password_visibility.toggled.connect(self._toggle_password_visibility);password_row.addWidget(self.password_visibility);layout.addLayout(password_row)
        self.status=QLabel();self.status.setWordWrap(True);self.status.setObjectName("Muted");layout.addWidget(self.status)
        row=QHBoxLayout();self.login=QPushButton("Войти");self.login.setObjectName("Gradient");self.login.clicked.connect(self._login);row.addWidget(self.login)
        self.create=QPushButton("Создать аккаунт");self.create.setObjectName("Ghost");self.create.clicked.connect(self._register);row.addWidget(self.create);layout.addLayout(row)
        row=QHBoxLayout();self.recover=QPushButton("Забыли пароль?");self.recover.setObjectName("Ghost");self.recover.clicked.connect(self._recover);row.addWidget(self.recover)
        # Desktop learning requires an authenticated account; cancel exits the app.
        layout.addLayout(row)
        divider=QLabel("или");divider.setAlignment(Qt.AlignmentFlag.AlignCenter)
        divider.setObjectName("Muted");layout.addWidget(divider)
        self.google=QPushButton({"ru":"Продолжить с Google","kk":"Google арқылы жалғастыру",
                                 "en":"Continue with Google"}[self.oauth_language])
        self.google.setIcon(QIcon(str(Path(__file__).resolve().parents[1]/"website/static/icons/google-g.svg")))
        self.google.clicked.connect(self._google_login);layout.addWidget(self.google)
        if not self.client.auth_configured:
            self.login.setEnabled(False);self.recover.setEnabled(False);self.google.setEnabled(False)
            _bind_ui_message(self.status, "Онлайн-вход пока не настроен. Для запуска Desktop настройте подключение и повторите попытку.", setter='setText')
        retranslate_widgets(self,self.oauth_language)

    def _toggle_password_visibility(self,visible):
        from PySide6.QtWidgets import QLineEdit
        self.password.setEchoMode(QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password)
        self.password_visibility.setText(tr("Скрыть" if visible else "Показать",self.oauth_language))

    def _register(self):
        QDesktopServices.openUrl(QUrl(self.client.website_url+"/register?source=desktop"))

    def _recover(self):
        if self.worker and self.worker.isRunning():return
        dialog=PasswordRecoveryDialog(self.client,self.email.text().strip(),self)
        if dialog.exec():self.status.setText(tr("Пароль изменён. Войдите с новым паролем.",self.oauth_language))

    @staticmethod
    def _diagnostic_text(error):
        details=getattr(error,"diagnostics",None)
        if not isinstance(details,dict):return ""
        return (f"\nЭтап: {details.get('stage') or 'не указан'} · "
                f"HTTP: {details.get('http_status') if details.get('http_status') is not None else 'нет ответа'} · "
                f"код: {details.get('code') or 'нет'} · адрес: {details.get('endpoint') or 'не указан'}")

    def _login(self):
        email=self.email.text().strip();password=self.password.text()
        if not email or not password:
            self.status.setText(tr("Введите email и пароль.",self.oauth_language));return
        if self.worker and self.worker.isRunning():return
        self.login.setEnabled(False);self.login.setText(tr("Входим…",self.oauth_language));self.status.setText(tr("Выполняется вход…",self.oauth_language))
        self.worker=SignInWorker(self.client,email,password,self)
        self.password.clear();self.worker.finished_with_profile.connect(self._signed_in)
        self.worker.failed.connect(self._sign_in_failed)
        self.worker.finished.connect(self._finish_login)
        self.worker.start()

    def _google_login(self):
        if self.worker and self.worker.isRunning():return
        self.google.setEnabled(False);self.login.setEnabled(False)
        self.status.setText({"ru":"Ожидаем вход через Google в браузере…",
                             "kk":"Браузерде Google арқылы кіру күтілуде…",
                             "en":"Waiting for Google sign-in in your browser…"}[self.oauth_language])
        self.worker=GoogleSignInWorker(self.client,self)
        self.worker.browser_url.connect(lambda url: QDesktopServices.openUrl(QUrl(url)))
        self.worker.finished_with_profile.connect(self._signed_in)
        self.worker.failed.connect(self._sign_in_failed)
        self.worker.finished.connect(self._finish_login)
        self.worker.start()

    def _signed_in(self,profile):
        self._pending_profile=profile

    def _finish_login(self):
        self.login.setEnabled(True);self.google.setEnabled(True);self.login.setText(tr("Войти",self.oauth_language))
        if self._close_when_done:
            self._close_when_done=False
            super().reject()
            return
        profile=self._pending_profile;self._pending_profile=None
        if profile is None:return
        if not profile.get("onboarding_completed"):
            QDesktopServices.openUrl(QUrl(self.client.website_url+"/login"))
            self.client.sign_out()
            self.status.setText(tr("Завершите настройку аккаунта на сайте и войдите снова.",self.oauth_language))
            return
        self.login.setEnabled(False)
        self.status.setText(tr("Будим питомца…",self.oauth_language))
        self._fade=QPropertyAnimation(self,b"windowOpacity",self)
        self._fade.setDuration(170);self._fade.setStartValue(1.0);self._fade.setEndValue(0.0)
        self._fade.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._fade.finished.connect(self.accept)
        self._fade.start()

    def _sign_in_failed(self,error):
        google_flow=isinstance(self.worker,GoogleSignInWorker)
        if isinstance(error,OAuthTimeout):
            message={"ru":"Время ожидания входа через Google истекло. Попробуйте ещё раз.",
                     "kk":"Google арқылы кіру уақыты аяқталды. Қайта көріңіз.",
                     "en":"Google sign-in timed out. Please try again."}[self.oauth_language]
        elif google_flow and isinstance(error,OnlineNetworkError):
            message={"ru":"Нет соединения для входа через Google. Проверьте интернет.",
                     "kk":"Google арқылы кіру үшін байланыс жоқ. Интернетті тексеріңіз.",
                     "en":"Google sign-in needs a network connection. Check your internet."}[self.oauth_language]
        elif google_flow:
            message={"ru":"Не удалось завершить вход через Google. Попробуйте ещё раз.",
                     "kk":"Google арқылы кіру аяқталмады. Қайта көріңіз.",
                     "en":"Could not complete Google sign-in. Please try again."}[self.oauth_language]
        elif isinstance(error,OnlineNetworkError):
            message=str(error)
        elif isinstance(error,OnlineSessionExpiredError):
            message=f"{error} Введите email и пароль ещё раз."
        elif isinstance(error,OnlineAPIError):
            message=str(error) if error.status_code in (400,401,403) else "Сервис входа временно недоступен. Попробуйте позже."
        else:message="Не удалось завершить вход. Проверьте подключение и повторите попытку."
        if google_flow:
            stage = getattr(error, "oauth_stage", None)
            labels = {"code_exchange": "PKCE", "session_storage": "Keyring", "profile": "API /me"}
            if stage in labels:
                status = getattr(error, "status_code", None)
                code = getattr(error, "code", None)
                # Never display provider messages or arbitrary response bodies.
                safe_code = code if isinstance(code, str) and re.fullmatch(r"[a-zA-Z0-9_]{1,64}", code) else "—"
                message += f"\n{labels[stage]} · HTTP {status if isinstance(status, int) else '—'} · {safe_code}"
            self.status.setText(message)
        else:
            self.status.setText(message+self._diagnostic_text(error))

    def reject(self):
        if isinstance(self.worker,GoogleSignInWorker) and self.worker.isRunning():
            self.worker.cancelled.set()
            self._close_when_done=True
            self.status.setText({"ru":"Вход через Google отменён.",
                                 "kk":"Google арқылы кіру тоқтатылды.",
                                 "en":"Google sign-in cancelled."}[self.oauth_language])
            return
        if (self.worker and self.worker.isRunning()) or (self._fade and self._fade.state()==QAbstractAnimation.State.Running):
            self.status.setText(tr("Дождитесь завершения запроса входа.",self.oauth_language))
            return
        super().reject()
