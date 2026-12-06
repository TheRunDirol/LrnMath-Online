"""Account and sync controls shown on the Desktop profile page."""
from datetime import datetime
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QMessageBox
from ui.online_auth import OnlineAuthDialog
from ui.settings_page import OnlineSyncWorker


class AccountPanel(QFrame):
    def __init__(self,db,client,sync_callback,parent=None):
        super().__init__(parent);self.db=db;self.client=client;self.sync_callback=sync_callback;self.worker=None
        self.setObjectName("Card");layout=QVBoxLayout(self);layout.setContentsMargins(18,16,18,16);layout.setSpacing(8)
        title=QLabel("АККАУНТ LrnMath ONLINE");title.setObjectName("KpiCaption");layout.addWidget(title)
        self.email=QLabel();self.email.setWordWrap(True);layout.addWidget(self.email)
        self.auth_status=QLabel();self.auth_status.setObjectName("Muted");self.auth_status.setWordWrap(True);layout.addWidget(self.auth_status)
        self.sync_status=QLabel();self.sync_status.setObjectName("Muted");self.sync_status.setWordWrap(True);layout.addWidget(self.sync_status)
        self.conflicts=QLabel();self.conflicts.setObjectName("Muted");layout.addWidget(self.conflicts)
        self.consent=QPushButton("Разрешить синхронизацию локальных данных");self.consent.setObjectName("Ghost");self.consent.clicked.connect(self._grant_consent);layout.addWidget(self.consent,0,Qt.AlignmentFlag.AlignLeft)
        row=QHBoxLayout();self.login=QPushButton("Войти в аккаунт");self.login.clicked.connect(self._login);row.addWidget(self.login)
        self.sync=QPushButton("Синхронизировать");self.sync.clicked.connect(self._sync);row.addWidget(self.sync)
        self.logout=QPushButton("Выйти из аккаунта");self.logout.clicked.connect(self._logout);row.addWidget(self.logout);layout.addLayout(row)
        self.refresh()

    def refresh(self):
        profile=self.db.get_json_setting("online:profile",{}) or {}
        signed=self.client.has_session()
        self.email.setText(f"Email: {profile.get('email') or 'не подключён'} · никнейм: {profile.get('username') or self.db.profile()['name']}")
        self.auth_status.setText("Сеанс активен" if signed else "Локальный профиль этого устройства · вход в облачный аккаунт не выполнен")
        last=self.db.get_json_setting("online:last_sync_at","")
        self.sync_status.setText(f"Синхронизация: ожидают отправки {self.client.pending_count()} событий"+(f" · последняя {last}" if last else ""))
        count=len(self.client.note_conflicts());self.conflicts.setText(f"Неразрешённых конфликтов заметок: {count}")
        linked=self.client.link_consent_granted()
        self.login.setEnabled(not signed);self.sync.setEnabled(signed and linked);self.logout.setEnabled(signed)
        self.consent.setVisible(signed and not linked)
        if signed and not linked:self.sync_status.setText("Локальные результаты и настройки ещё не связаны с этим аккаунтом.")

    def _login(self):
        dialog=OnlineAuthDialog(self.client,self)
        if dialog.exec():self.refresh();self._sync()

    def _sync(self):
        if self.sync_callback:
            self.sync_status.setText("Синхронизация выполняется…");self.sync_callback();return
        if self.worker is not None and self.worker.isRunning():return
        self.worker=OnlineSyncWorker(self.client,self);self.worker.finishedSync.connect(self._finished);self.worker.failedSync.connect(self._failed);self.worker.start()

    def _grant_consent(self):
        answer=QMessageBox.question(self,"Связать локальный профиль",
            "Разрешить отправку на сервер результатов, прогресса, заметок, настроек и питомца с этого устройства? Данные будут связаны только с текущим онлайн-аккаунтом.",
            QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)
        if answer==QMessageBox.StandardButton.Yes:
            try:self.client.grant_link_consent(True);self.refresh();self._sync()
            except Exception as error:QMessageBox.warning(self,"Не удалось включить синхронизацию",str(error)[:400])

    def _finished(self,result):
        stamp=datetime.now().astimezone().strftime("%d.%m.%Y %H:%M")
        self.db.set_json_setting("online:last_sync_at",stamp)
        self.sync_status.setText(f"Синхронизация: {result.get('status')} · ожидают отправки {result.get('pending',0)} · {stamp}")
        self.refresh()

    def _failed(self,message):
        self.sync_status.setText("Ошибка синхронизации: "+str(message)[:300]);self.refresh()

    def _logout(self):
        try:
            self.client.sign_out();self.auth_status.setText("Сеанс завершён. Локальные данные сохранены.")
            self.refresh()
        except Exception as error:
            QMessageBox.warning(self,"Не удалось выйти",str(error)[:400]);self.refresh()
