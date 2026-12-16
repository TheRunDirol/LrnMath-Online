"""Supabase Auth six-digit recovery flow for Desktop."""
from ui.i18n import bind_message as _bind_ui_message, tr as _ui_tr
from PySide6.QtCore import QThread, QTimer, Signal
from PySide6.QtWidgets import QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout


class RecoveryWorker(QThread):
    succeeded=Signal(object)
    failed=Signal()

    def __init__(self,client,action,*args,parent=None):
        super().__init__(parent);self.client=client;self.action=action;self.args=list(args)

    def run(self):
        try:
            result=getattr(self.client,self.action)(*self.args)
            self.succeeded.emit(result)
        except Exception:self.failed.emit()
        finally:self.args.clear()


class PasswordRecoveryDialog(QDialog):
    def __init__(self,client,email="",parent=None):
        super().__init__(parent)
        self.client=client;self.token=None;self.attempts=0;self.cooldown=0;self.worker=None
        _bind_ui_message(self, "Восстановление пароля LrnMath", setter='setWindowTitle')
        self.setMinimumWidth(420)
        layout=QVBoxLayout(self);layout.setSpacing(12)
        title=QLabel("Восстановление доступа");title.setStyleSheet("font-size:20px;font-weight:750")
        layout.addWidget(title)
        self.status=QLabel("Получите шестизначный код на почту.");self.status.setWordWrap(True);layout.addWidget(self.status)
        fields=QFormLayout()
        self.email=QLineEdit(email);_bind_ui_message(self.email, "Электронная почта", setter='setPlaceholderText');fields.addRow("Email",self.email)
        self.code=QLineEdit();self.code.setInputMask("999999");_bind_ui_message(self.code, "Шесть цифр", setter='setPlaceholderText');fields.addRow("Код",self.code)
        self.password=QLineEdit();self.password.setEchoMode(QLineEdit.EchoMode.Password);_bind_ui_message(self.password, "Новый пароль", setter='setPlaceholderText');fields.addRow("Новый пароль",self.password)
        self.confirm=QLineEdit();self.confirm.setEchoMode(QLineEdit.EchoMode.Password);fields.addRow("Повторите пароль",self.confirm)
        layout.addLayout(fields)
        actions=QHBoxLayout()
        self.send=QPushButton("Отправить код");self.send.clicked.connect(self._send)
        self.verify=QPushButton("Проверить код");self.verify.clicked.connect(self._verify)
        self.save=QPushButton("Сохранить пароль");self.save.clicked.connect(self._save)
        for button in (self.send,self.verify,self.save):actions.addWidget(button)
        layout.addLayout(actions)
        self.timer=QTimer(self);self.timer.timeout.connect(self._tick)
        self._step(0)

    def _step(self,step):
        self.code.setVisible(step==1);self.verify.setVisible(step==1)
        self.password.setVisible(step==2);self.confirm.setVisible(step==2);self.save.setVisible(step==2)
        self.layout().itemAt(2).layout().labelForField(self.code).setVisible(step==1)
        for field in (self.password,self.confirm):self.layout().itemAt(2).layout().labelForField(field).setVisible(step==2)
        self.send.setVisible(step!=2)

    def _start(self,action,args,success,failure):
        if self.worker and self.worker.isRunning():return
        self.setEnabled(False)
        worker=RecoveryWorker(self.client,action,*args,parent=self);self.worker=worker
        worker.succeeded.connect(success);worker.failed.connect(failure)
        worker.finished.connect(lambda:self._worker_finished(worker))
        worker.start()

    def _worker_finished(self,worker):
        if self.worker is worker:self.worker=None
        self.setEnabled(True)
        worker.deleteLater()

    def _send(self):
        email=self.email.text().strip()
        if "@" not in email:_bind_ui_message(self.status, "Введите корректный Email.", setter='setText');return
        if self.cooldown:return
        _bind_ui_message(self.status, "Отправляем код…", setter='setText')
        self._start("reset_password",(email,),self._sent,
            lambda:self.status.setText("Не удалось отправить код. Проверьте соединение и попробуйте позже."))

    def _sent(self,_result):
        self.attempts=0;self.token=None;self.code.clear();self._step(1)
        self.cooldown=60;self.send.setEnabled(False);self.timer.start(1000)
        _bind_ui_message(self.status, "Если аккаунт существует, код отправлен. Проверьте почту.", setter='setText')

    def _tick(self):
        self.cooldown-=1
        self.send.setText(f"Повторить через {self.cooldown} с" if self.cooldown else "Отправить код повторно")
        if not self.cooldown:self.timer.stop();self.send.setEnabled(True)

    def _verify(self):
        code=self.code.text().strip()
        if len(code)!=6 or not code.isdigit():_bind_ui_message(self.status, "Введите все шесть цифр.", setter='setText');return
        if self.attempts>=5:_bind_ui_message(self.status, "Попытки исчерпаны. Запросите новый код.", setter='setText');return
        self.attempts+=1;_bind_ui_message(self.status, "Проверяем код…", setter='setText')
        self._start("verify_recovery_code",(self.email.text().strip(),code),self._verified,
            lambda:self.status.setText("Код неверный или срок действия истёк. Проверьте его или запросите новый."))

    def _verified(self,token):
        self.token=token;self.code.clear();self._step(2)
        _bind_ui_message(self.status, "Код подтверждён. Установите новый пароль.", setter='setText')

    def _save(self):
        password=self.password.text()
        if len(password)<8:_bind_ui_message(self.status, "Пароль должен содержать не менее 8 символов.", setter='setText');return
        if password!=self.confirm.text():_bind_ui_message(self.status, "Пароли не совпадают.", setter='setText');return
        _bind_ui_message(self.status, "Сохраняем пароль…", setter='setText')
        self._start("update_recovered_password",(self.token,password),self._saved,
            lambda:self.status.setText("Не удалось сохранить пароль. Запросите новый код и повторите попытку."))
        self.password.clear();self.confirm.clear()

    def _saved(self,_result):
        self.token=None;_bind_ui_message(self.status, "Пароль изменён. Войдите с новым паролем.", setter='setText')
        QTimer.singleShot(1200,self.accept)

    def reject(self):
        if self.worker and self.worker.isRunning():
            _bind_ui_message(self.status, "Дождитесь завершения запроса.", setter='setText');return
        self.token=None;super().reject()
