"""Account and sync controls shown on the Desktop profile page."""
from datetime import datetime, timezone
from core.date_format import format_ru_datetime
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QMessageBox
from ui.online_auth import OnlineAuthDialog
from ui.settings_page import OnlineSyncWorker
from core.user_messages import user_error_message


class AccountPanel(QFrame):
    logoutRequested = Signal()
    def __init__(self,db,client,sync_callback,parent=None):
        super().__init__(parent);self.db=db;self.client=client;self.sync_callback=sync_callback;self.worker=None
        self.setObjectName("Card");layout=QVBoxLayout(self);layout.setContentsMargins(18,16,18,16);layout.setSpacing(8)
        title=QLabel("АККАУНТ LrnMath ONLINE");title.setObjectName("KpiCaption");layout.addWidget(title)
        self.email=QLabel();self.email.setWordWrap(True);layout.addWidget(self.email)
        self.sync_status=QLabel();self.sync_status.setObjectName("Muted");self.sync_status.setWordWrap(True);layout.addWidget(self.sync_status)

        self.consent=QPushButton("Разрешить синхронизацию локальных данных");self.consent.setObjectName("Ghost");self.consent.clicked.connect(self._grant_consent);layout.addWidget(self.consent,0,Qt.AlignmentFlag.AlignLeft)
        row=QHBoxLayout();self.logout=QPushButton("Выйти из аккаунта");self.logout.clicked.connect(self._logout);row.addWidget(self.logout);row.addStretch();layout.addLayout(row)
        self.refresh()

    def refresh(self):
        profile=self.db.get_json_setting("online:profile",{}) or {}
        signed=self.client.has_session()
        self.email.setText(f"Email: {profile.get('email') or 'не подключён'} · никнейм: {profile.get('username') or self.db.profile()['name']}")
        last=self.db.get_json_setting("online:last_sync_at","")
        connection=self.db.get_json_setting("online:connection_state","")
        catalog=self.db.get_json_setting("online:catalog_state","")
        state="Нет соединения" if connection=="offline" else ("Подключено" if connection=="online" else "Соединение не проверено")
        pending=self.client.pending_count()
        self.sync_status.setText(f"{state} · последняя синхронизация: {format_ru_datetime(last,'ещё не выполнялась')}" +
                                 (f" · ожидают отправки: {pending}" if pending else "") +
                                 (" · каталог временно недоступен" if catalog=="unavailable" and connection=="online" else ""))

        linked=self.client.link_consent_granted()
        self.logout.setEnabled(signed)
        self.consent.setVisible(signed and not linked)
        if signed and not linked:self.sync_status.setText("Локальные результаты и настройки ещё не связаны с этим аккаунтом.")

    def _login(self):
        self.logoutRequested.emit()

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
            except Exception as error:QMessageBox.warning(self,"Не удалось включить синхронизацию",user_error_message(error,"Проверьте соединение и повторите попытку."))

    def _finished(self,result):
        stamp=datetime.now(timezone.utc).isoformat(timespec="seconds")
        self.db.set_json_setting("online:last_sync_at",stamp)
        states={"online":"выполнена","offline":"нет соединения","signed_out":"войдите в аккаунт",
                "consent_required":"ожидает подтверждения связывания","pending":"ожидает отправки"}
        state=states.get(str(result.get("status") or ""),"состояние обновлено")
        self.sync_status.setText(f"Синхронизация {state} · ожидают отправки {result.get('pending',0)} · {format_ru_datetime(stamp)}")
        self.refresh()

    def _failed(self,message):
        self.refresh(); self.sync_status.setText("Не удалось связаться с сервером. Изменения сохранены на устройстве.")

    def _logout(self):
        self.logout.setEnabled(False)
        self.logoutRequested.emit()
