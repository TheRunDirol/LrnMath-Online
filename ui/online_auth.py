"""Email/password sign-in dialog with links to the canonical website auth flow."""
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,
    QPushButton,QMessageBox)
from core.online_client import OnlineNetworkError, OnlineSessionExpiredError, OnlineAPIError


class OnlineAuthDialog(QDialog):
    def __init__(self,client,parent=None):
        super().__init__(parent)
        self.client=client
        self.setWindowTitle("Вход в LrnMath Online")
        self.setMinimumWidth(420)
        layout=QVBoxLayout(self);layout.setContentsMargins(24,22,24,22);layout.setSpacing(12)
        title=QLabel("Войти в LrnMath Online");title.setStyleSheet("font-size:20px;font-weight:800")
        layout.addWidget(title)
        hint=QLabel("Используйте один аккаунт на сайте и в приложении Windows.")
        hint.setWordWrap(True);hint.setObjectName("Muted");layout.addWidget(hint)
        self.email=QLineEdit();self.email.setPlaceholderText("Электронная почта");self.email.setClearButtonEnabled(True);layout.addWidget(self.email)
        self.password=QLineEdit();self.password.setPlaceholderText("Пароль");self.password.setEchoMode(QLineEdit.EchoMode.Password);layout.addWidget(self.password)
        self.status=QLabel();self.status.setWordWrap(True);self.status.setObjectName("Muted");layout.addWidget(self.status)
        row=QHBoxLayout();self.login=QPushButton("Войти");self.login.setObjectName("Gradient");self.login.clicked.connect(self._login);row.addWidget(self.login)
        self.create=QPushButton("Создать аккаунт");self.create.setObjectName("Ghost");self.create.clicked.connect(self._register);row.addWidget(self.create);layout.addLayout(row)
        row=QHBoxLayout();self.recover=QPushButton("Забыли пароль?");self.recover.setObjectName("Ghost");self.recover.clicked.connect(self._recover);row.addWidget(self.recover)
        # Desktop learning requires an authenticated account; cancel exits the app.
        layout.addLayout(row)
        if not self.client.auth_configured:
            self.login.setEnabled(False);self.recover.setEnabled(False)
            self.status.setText("Онлайн-вход пока не настроен. Для запуска Desktop настройте подключение и повторите попытку.")

    def _register(self):
        QDesktopServices.openUrl(QUrl(self.client.website_url+"/register?source=desktop"))

    def _recover(self):
        email=self.email.text().strip()
        if not email:
            self.status.setText("Введите email, чтобы запросить ссылку для восстановления.");return
        try:
            self.client.reset_password(email)
            self.status.setText("Если адрес зарегистрирован, инструкция для восстановления придёт на почту.")
        except Exception as error:self.status.setText(str(error)[:350])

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
            self.status.setText("Введите email и пароль.");return
        self.login.setEnabled(False);self.status.setText("Выполняется вход…")
        try:
            self.client.sign_in(email,password)
            profile=self.client.get_profile(cache=False)
            if not profile.get("onboarding_completed"):
                QDesktopServices.openUrl(QUrl(self.client.website_url+"/login"))
                self.client.sign_out()
                self.status.setText("Завершите настройку аккаунта на сайте и войдите снова.")
                return
            self.accept()
        except OnlineNetworkError as error:
            self.status.setText(str(error)+self._diagnostic_text(error))
        except OnlineSessionExpiredError as error:
            self.status.setText(f"{error} Введите email и пароль ещё раз."+self._diagnostic_text(error))
        except OnlineAPIError as error:
            message=str(error) if error.status_code in (400,401,403) else "Сервис входа временно недоступен. Попробуйте позже."
            self.status.setText(message+self._diagnostic_text(error))
        except Exception:
            self.status.setText("Не удалось завершить вход. Проверьте подключение и повторите попытку.")
        finally:self.login.setEnabled(True)
