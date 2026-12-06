"""Email/password sign-in dialog with links to the canonical website auth flow."""
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,
    QPushButton,QMessageBox)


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
        self.offline=QPushButton("Продолжить офлайн");self.offline.setObjectName("Ghost");self.offline.clicked.connect(self.accept);row.addWidget(self.offline);layout.addLayout(row)
        if not self.client.auth_configured:
            self.login.setEnabled(False);self.recover.setEnabled(False)
            self.status.setText("Онлайн-вход пока не настроен. Можно продолжить с локальными данными.")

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

    def _login(self):
        email=self.email.text().strip();password=self.password.text()
        if not email or not password:
            self.status.setText("Введите email и пароль.");return
        self.login.setEnabled(False);self.status.setText("Выполняется вход…")
        try:
            self.client.sign_in(email,password)
            self.client.get_profile()
            self.accept()
        except Exception as error:
            QMessageBox.warning(self,"Не удалось войти",str(error)[:500])
            self.status.setText(str(error)[:350])
        finally:self.login.setEnabled(True)
