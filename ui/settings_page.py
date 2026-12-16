"""Application appearance, sound, and honest local-account settings."""
from ui.i18n import bind_message as _bind_ui_message, tr as _ui_tr
import os
from datetime import datetime, timezone
from ui.i18n import bind_combo, bind_message, format_datetime as format_ru_datetime, message as ui_message, on_language_changed, retranslate_widgets, tr
from pathlib import Path

from PySide6.QtCore import QSignalBlocker, Qt, Signal, QThread
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QSlider, QSpinBox, QVBoxLayout, QWidget,
)

from core.preferences import load_preferences, save_preferences
from core.windows_autostart import is_enabled as autostart_enabled, set_enabled as set_autostart
from core.gemini_settings import ENV_PATH, update_local_env
from core.ai_gateway import PROVIDERS, create_ai_gateway, get_active_provider, get_provider_model
from core.ai_cancellation import AICancellableWorker
from core.online_client import OnlineRequestCancelled

class OnlineSyncWorker(QThread):
    finishedSync=Signal(dict)
    failedSync=Signal(str)
    def __init__(self,client,parent=None):
        super().__init__(parent); self.client=client
    def cancel(self):
        self.requestInterruption()
        self.client.cancel_pending_requests()
    def run(self):
        try:
            from copy import copy
            import sqlite3
            # Each Qt worker needs its own connection to the active account file.
            client = copy(self.client)
            client.database = copy(self.client.database)
            connection = sqlite3.connect(client.database.path, timeout=15)
            try:
                connection.row_factory = sqlite3.Row
                connection.execute("PRAGMA foreign_keys=ON")
                client.conn = client.database.conn = connection
                from core.catalog import CatalogStore
                client.catalog=CatalogStore(connection)
                result = client.sync()
            finally:
                connection.close()
            self.finishedSync.emit(result)
        except OnlineRequestCancelled:
            return
        except Exception as error:
            if not self.isInterruptionRequested():self.failedSync.emit(str(error)[:400])


class AIConnectionCheckWorker(QThread, AICancellableWorker):
    succeeded=Signal()
    failed=Signal(str)

    def __init__(self,parent=None):
        super().__init__(parent); self._init_ai_cancellation()

    def run(self):
        try:
            gateway=create_ai_gateway(); self.bind_ai_gateway(gateway)
            if self.ai_request_cancelled():return
            gateway.check_connection()
            if not self.ai_request_cancelled():self.succeeded.emit()
        except Exception as exc:
            if not self.ai_request_cancelled():self.failed.emit(str(exc)[:500])
        finally:self.close_ai_gateway()


class SettingsPage(QWidget):
    preferencesChanged = Signal(dict)
    SOUND_LABELS = {
        "click":"Нажатие кнопки", "correct":"Правильный ответ", "incorrect":"Неправильный ответ",
        "test_complete":"Завершение теста", "xp":"Получение XP", "level_up":"Повышение уровня",
        "achievement":"Получение достижения", "notification":"Уведомление",
    }

    def __init__(self, db, sound_manager, parent=None, online_client=None, sync_callback=None):
        super().__init__(parent)
        self.db=db; self.sound_manager=sound_manager; self.online_client=online_client; self.prefs=load_preferences(db)
        outer=QVBoxLayout(self); outer.setContentsMargins(0,0,0,16); outer.setSpacing(12)
        title=QLabel("Настройки"); title.setObjectName("Title"); outer.addWidget(title)
        subtitle=QLabel("Оформление, удобство интерфейса и звук приложения."); subtitle.setObjectName("Muted"); outer.addWidget(subtitle)

        appearance,box=self._card("Внешний вид и интерфейс")
        self.theme=QComboBox(); self.theme.addItem("Тёмная тема","dark"); self.theme.addItem("Светлая тема","light"); self.theme.addItem("Как в Windows","system")
        bind_combo(self.theme,lambda value,_:tr({"dark":"Тёмная тема","light":"Светлая тема","system":"Как в Windows"}[value]))
        self.theme.setCurrentIndex(max(0,self.theme.findData(self.prefs["theme"]))); self._row(box,"Тема оформления",self.theme)
        self.scale=QComboBox()
        for value in (90,100,110,125,150): self.scale.addItem(f"{value}%",value)
        self.scale.setCurrentIndex(max(0,self.scale.findData(self.prefs["scale"]))); self._row(box,"Масштаб интерфейса",self.scale)
        self.text_size=QSpinBox(); self.text_size.setRange(11,18); self.text_size.setSuffix(" px"); self.text_size.setValue(self.prefs["text_size"]); self._row(box,"Размер основного текста",self.text_size)
        self.rewards=QCheckBox("Анимации карточек и наград"); self.rewards.setChecked(self.prefs["reward_animations"]); box.addWidget(self.rewards)
        self.notifications = QCheckBox("Включить уведомления")
        self.notifications.setChecked(self.prefs["notifications_enabled"])
        box.addWidget(self.notifications)
        outer.addWidget(appearance)

        language_card, language_box=self._card("Язык приложения")
        self.language=QComboBox()
        for code,label in (("ru","Русский"),("kk","Қазақша"),("en","English")):self.language.addItem(label,code)
        self.language.setCurrentIndex(max(0,self.language.findData(self.prefs["language"])))
        self._row(language_box,"Язык интерфейса",self.language)
        outer.addWidget(language_card)

        background,bg=self._card("Фоновый режим")
        self.minimize_to_tray=QCheckBox("Сворачивать в системный трей при закрытии")
        self.minimize_to_tray.setChecked(self.prefs["minimize_to_tray"]);bg.addWidget(self.minimize_to_tray)
        self.background_notifications=QCheckBox("Показывать фоновые уведомления Windows")
        self.background_notifications.setChecked(self.prefs["background_notifications"]);bg.addWidget(self.background_notifications)
        self.autostart=QCheckBox("Запускать LrnMath при входе в Windows")
        self.autostart.setChecked(autostart_enabled());self.autostart.setEnabled(os.name=="nt");bg.addWidget(self.autostart)
        self.autostart_status=QLabel();self.autostart_status.setObjectName("Muted");bg.addWidget(self.autostart_status)
        outer.addWidget(background)

        ai,ai_box=self._card("Подключение ИИ")
        self.ai_connection=QLabel(); self.ai_connection.setObjectName("Muted"); ai_box.addWidget(self.ai_connection)
        self.provider_input=QComboBox()
        for provider_id, config in PROVIDERS.items(): self.provider_input.addItem(config["label"],provider_id)
        selected_provider=get_active_provider(); self.provider_input.setCurrentIndex(max(0,self.provider_input.findData(selected_provider)))
        self._row(ai_box,"Провайдер / API",self.provider_input)
        self.model_input=QComboBox(); self.model_input.setEditable(True); self.model_input.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self._row(ai_box,"Модель (API ID)",self.model_input)
        self.base_url_row=QWidget(); base_layout=QHBoxLayout(self.base_url_row); base_layout.setContentsMargins(0,0,0,0)
        base_label=QLabel("API URL"); base_label.setMinimumWidth(210); base_layout.addWidget(base_label)
        self.base_url_input=QLineEdit(); self.base_url_input.setPlaceholderText("Например, https://api.openai.com/v1"); base_layout.addWidget(self.base_url_input,1); ai_box.addWidget(self.base_url_row)
        self.ai_api_hint=QLabel("OpenAI, DeepSeek и другие сервисы должны поддерживать OpenAI-compatible Chat Completions API.")
        self.ai_api_hint.setObjectName("Muted"); self.ai_api_hint.setWordWrap(True); ai_box.addWidget(self.ai_api_hint)
        self.key_input=QLineEdit(); self.key_input.setEchoMode(QLineEdit.EchoMode.Password); _bind_ui_message(self.key_input, "Введите новый ключ; сохранённый не отображается", setter='setPlaceholderText')
        self._row(ai_box,"API-ключ",self.key_input)
        key_actions=QHBoxLayout(); self.key_visibility=QPushButton("Показать ключ"); self.key_visibility.setCheckable(True); self.key_visibility.toggled.connect(self._toggle_key_visibility); key_actions.addWidget(self.key_visibility)
        self.save_ai=QPushButton("Сохранить подключение"); self.save_ai.setObjectName("Accent"); self.save_ai.clicked.connect(self._save_ai_settings); key_actions.addWidget(self.save_ai)
        self.remove_key=QPushButton("Удалить сохранённый ключ"); self.remove_key.clicked.connect(self._remove_ai_key); key_actions.addWidget(self.remove_key); ai_box.addLayout(key_actions)
        self.timeout=QSpinBox(); self.timeout.setRange(10,120); self.timeout.setSuffix(" с")
        try:self.timeout.setValue(max(10,min(120,round(int(os.getenv("AI_TIMEOUT_MS",os.getenv("GEMINI_TIMEOUT_MS","45000")))/1000))))
        except (TypeError,ValueError):self.timeout.setValue(45)
        self._row(ai_box,"Тайм-аут запроса",self.timeout)
        self.check_ai=QPushButton("Проверить подключение"); self.check_ai.clicked.connect(self._check_ai_connection); ai_box.addWidget(self.check_ai,0,Qt.AlignmentFlag.AlignLeft)
        self.ai_check_status=QLabel(); self.ai_check_status.setWordWrap(True); self.ai_check_status.setObjectName("Muted"); ai_box.addWidget(self.ai_check_status)
        self.ai_worker=None; self.ai_configured=False
        self._load_provider_fields(selected_provider)
        self.provider_input.currentIndexChanged.connect(lambda _index:self._load_provider_fields(self.provider_input.currentData()))
        self._refresh_ai_configuration()
        outer.addWidget(ai)

        sound,sl=self._card("Звуки")
        self.sound_enabled=QCheckBox("Включить звуковые эффекты"); self.sound_enabled.setChecked(self.prefs["sound_enabled"]); sl.addWidget(self.sound_enabled)
        volume_row=QHBoxLayout(); volume_row.addWidget(QLabel("Громкость")); self.volume=QSlider(Qt.Orientation.Horizontal); self.volume.setRange(0,100); self.volume.setValue(self.prefs["sound_volume"]); volume_row.addWidget(self.volume,1); self.volume_value=QLabel(f"{self.volume.value()}%"); volume_row.addWidget(self.volume_value); sl.addLayout(volume_row)
        self.effect_checks={}; self.preview_buttons={}
        for key,label in self.SOUND_LABELS.items():
            row=QHBoxLayout(); check=QCheckBox(label); check.setChecked(self.prefs["sound_effects"].get(key,True)); row.addWidget(check,1)
            preview=QPushButton("Прослушать"); preview.setFixedWidth(112); preview.clicked.connect(lambda _=False,sound_key=key:self.sound_manager.play(sound_key)); row.addWidget(preview)
            sl.addLayout(row); self.effect_checks[key]=check; self.preview_buttons[key]=preview
        outer.addWidget(sound)

        outer.addStretch(1)

        self.theme.currentIndexChanged.connect(self._changed); self.scale.currentIndexChanged.connect(self._changed)
        self.language.currentIndexChanged.connect(self._changed)
        self.text_size.valueChanged.connect(self._changed); self.rewards.toggled.connect(self._changed)
        self.sound_enabled.toggled.connect(self._changed); self.volume.valueChanged.connect(self._volume_changed)
        self.notifications.toggled.connect(self._changed)
        self.minimize_to_tray.toggled.connect(self._changed)
        self.background_notifications.toggled.connect(self._changed)
        self.autostart.toggled.connect(self._toggle_autostart)
        for check in self.effect_checks.values(): check.toggled.connect(self._changed)
        from ui.i18n import language_state
        retranslate_widgets(self,language_state.language)
        on_language_changed(self,lambda language:retranslate_widgets(self,language))

    @staticmethod
    def _card(title):
        frame=QFrame(); frame.setObjectName("Card"); box=QVBoxLayout(frame); box.setContentsMargins(16,14,16,14); box.setSpacing(9)
        label=QLabel(title); label.setStyleSheet("font-size:16px;font-weight:750"); box.addWidget(label)
        return frame,box

    @staticmethod
    def _row(layout,label,control):
        row=QHBoxLayout(); caption=QLabel(label); caption.setMinimumWidth(210); row.addWidget(caption); row.addWidget(control,1); layout.addLayout(row)

    def _volume_changed(self,value):
        self.volume_value.setText(f"{value}%"); self._changed()

    def _toggle_autostart(self,enabled):
        try:
            set_autostart(enabled)
            self.autostart_status.setText("Автозапуск включён." if enabled else "Автозапуск выключен.")
        except OSError:
            with QSignalBlocker(self.autostart):self.autostart.setChecked(autostart_enabled())
            _bind_ui_message(self.autostart_status, "Не удалось изменить автозапуск Windows.", setter='setText')

    def _refresh_ai_configuration(self):
        provider=self.provider_input.currentData(); config=PROVIDERS.get(provider,PROVIDERS["custom"])
        model=self.model_input.currentText().strip() or get_provider_model(provider)
        configured=bool(os.getenv(config["key_env"],""))
        bind_message(self.ai_connection,"Провайдер: {provider} · {key} · Модель: {model}",provider=config["label"],key=lambda:tr("ключ настроен" if configured else "ключ не настроен"),model=lambda:model or tr("не выбрана"))
        if not ENV_PATH.exists():_bind_ui_message(self.ai_check_status, "Файла .env пока нет. Он будет создан при сохранении конфигурации.", setter='setText')
        last=self.db.get_json_setting("ai_connection_last_check",{}) or self.db.get_json_setting("gemini_connection_last_check",{}) or {}
        if last.get("message") and last.get("provider",provider)==provider:
            self.ai_check_status.setText(tr(last["message"])+ (f" · {format_ru_datetime(last['time'])}" if last.get("time") else ""))

    def _load_provider_fields(self,provider):
        if provider not in PROVIDERS:return
        config=PROVIDERS[provider]
        model=get_provider_model(provider)
        self.model_input.blockSignals(True); self.model_input.clear(); self.model_input.addItems(config["models"])
        if model and self.model_input.findText(model)<0:self.model_input.addItem(model)
        self.model_input.setCurrentText(model); self.model_input.blockSignals(False)
        if config["base_env"]:
            self.base_url_input.setText(os.getenv(config["base_env"],config["default_url"]))
        else:self.base_url_input.clear()
        self.base_url_row.setVisible(provider!="gemini")
        self.ai_api_hint.setVisible(provider!="gemini")
        self.key_input.clear(); bind_message(self.key_input,"Ключ {key} не отображается; введите новый для замены",setter="setPlaceholderText",key=config["key_env"])
        self._refresh_ai_configuration()

    def _toggle_key_visibility(self,visible):
        self.key_input.setEchoMode(QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password)
        self.key_visibility.setText(tr("Скрыть ключ" if visible else "Показать ключ"))

    def _save_ai_settings(self):
        provider=self.provider_input.currentData(); config=PROVIDERS[provider]
        model=self.model_input.currentText().strip()
        if not model:
            _bind_ui_message(self.ai_check_status, "Укажите точный API ID модели.", setter='setText'); return
        updates={"AI_PROVIDER":provider,config["model_env"]:model,"AI_TIMEOUT_MS":str(self.timeout.value()*1000)}
        if config["base_env"]:
            base_url=self.base_url_input.text().strip() or config["default_url"]
            if provider=="custom" and not base_url:
                _bind_ui_message(self.ai_check_status, "Для собственного API укажите базовый API URL.", setter='setText'); return
            updates[config["base_env"]]=base_url
        if provider=="gemini":updates["GEMINI_TIMEOUT_MS"]=str(self.timeout.value()*1000)
        typed_key=self.key_input.text().strip()
        if typed_key:updates[config["key_env"]]=typed_key
        try:
            update_local_env(updates)
        except OSError:
            _bind_ui_message(self.ai_check_status, "Не удалось сохранить локальную конфигурацию .env. Проверьте права на папку проекта.", setter='setText'); return
        self.key_input.clear(); self.key_visibility.setChecked(False); self.ai_configured=bool(os.getenv(config["key_env"],""))
        self._refresh_ai_configuration(); _bind_ui_message(self.ai_check_status, "Конфигурация сохранена локально. Нажмите «Проверить подключение» для явной проверки.", setter='setText')

    def _remove_ai_key(self):
        provider=self.provider_input.currentData(); config=PROVIDERS[provider]
        updates={"AI_PROVIDER":provider,config["model_env"]:self.model_input.currentText().strip() or config["default_model"],
                 "AI_TIMEOUT_MS":str(self.timeout.value()*1000)}
        if config["base_env"]:updates[config["base_env"]]=self.base_url_input.text().strip() or config["default_url"]
        if provider=="gemini":updates["GEMINI_TIMEOUT_MS"]=str(self.timeout.value()*1000)
        try:update_local_env(updates,remove=(config["key_env"],))
        except OSError:
            _bind_ui_message(self.ai_check_status, "Не удалось обновить .env. Ключ в приложении не изменён.", setter='setText'); return
        self.key_input.clear(); self.ai_configured=False; self._refresh_ai_configuration()
        bind_message(self.ai_check_status,"Ключ {provider} удалён. Другие провайдеры и параметры сохранены.",provider=config["label"])

    def _check_ai_connection(self):
        if self.ai_worker and self.ai_worker.isRunning():return
        provider=self.provider_input.currentData(); config=PROVIDERS[provider]
        if provider!=get_active_provider() or self.model_input.currentText().strip()!=get_provider_model(provider) or self.key_input.text().strip():
            _bind_ui_message(self.ai_check_status, "Сначала нажмите «Сохранить подключение», затем запустите проверку.", setter='setText'); return
        if config["base_env"]:
            saved_url=os.getenv(config["base_env"],config["default_url"]).strip().rstrip("/")
            entered_url=(self.base_url_input.text().strip() or config["default_url"]).rstrip("/")
            if saved_url!=entered_url:
                _bind_ui_message(self.ai_check_status, "Сначала сохраните API URL, затем запустите проверку.", setter='setText'); return
        if not os.getenv(config["key_env"],""):
            bind_message(self.ai_check_status,"Для {provider} нет API-ключа. Сохраните его перед проверкой.",provider=config["label"]); return
        self.check_ai.setEnabled(False); _bind_ui_message(self.ai_check_status, "Проверяем выбранную модель одним коротким запросом…", setter='setText')
        self.ai_worker=AIConnectionCheckWorker(self); self.ai_worker.succeeded.connect(self._ai_check_succeeded)
        self.ai_worker.failed.connect(self._ai_check_failed); self.ai_worker.finished.connect(self._ai_check_finished); self.ai_worker.start()

    def _store_ai_check(self,message):
        now=datetime.now(timezone.utc).isoformat(timespec="seconds")
        self.db.set_json_setting("ai_connection_last_check",{"message":message,"time":now,"provider":self.provider_input.currentData()})
        self.ai_check_status.setText(tr(message)+" · "+format_ru_datetime(now))

    def _ai_check_succeeded(self):self._store_ai_check("Подключено. Ответ модели получен.")

    def _ai_check_failed(self,message):
        self._store_ai_check("Проверка не пройдена: "+message)

    def _ai_check_finished(self):
        worker=self.ai_worker; self.ai_worker=None; self.check_ai.setEnabled(True)
        if worker:worker.deleteLater()

    def reload_preferences(self):
        self.prefs = load_preferences(self.db)
        controls = (
            (self.theme, lambda: self.theme.setCurrentIndex(self.theme.findData(self.prefs["theme"]))),
            (self.language, lambda: self.language.setCurrentIndex(self.language.findData(self.prefs["language"]))),
            (self.scale, lambda: self.scale.setCurrentIndex(self.scale.findData(self.prefs["scale"]))),
            (self.text_size, lambda: self.text_size.setValue(self.prefs["text_size"])),
            (self.rewards, lambda: self.rewards.setChecked(self.prefs["reward_animations"])),
            (self.notifications, lambda: self.notifications.setChecked(self.prefs["notifications_enabled"])),
            (self.minimize_to_tray, lambda: self.minimize_to_tray.setChecked(self.prefs["minimize_to_tray"])),
            (self.background_notifications, lambda: self.background_notifications.setChecked(self.prefs["background_notifications"])),
            (self.sound_enabled, lambda: self.sound_enabled.setChecked(self.prefs["sound_enabled"])),
            (self.volume, lambda: self.volume.setValue(self.prefs["sound_volume"])),
        )
        for widget, apply in controls:
            with QSignalBlocker(widget):
                apply()
        self.volume_value.setText(f"{self.volume.value()}%")
        for name, checkbox in self.effect_checks.items():
            with QSignalBlocker(checkbox):
                checkbox.setChecked(self.prefs["sound_effects"][name])

    def _changed(self,*_):
        previous_language=self.prefs["language"]
        self.prefs.update({
            "theme":self.theme.currentData(), "language":self.language.currentData(), "scale":self.scale.currentData(), "text_size":self.text_size.value(),
            "transition_animations":False, "reward_animations":self.rewards.isChecked(),
            "notifications_enabled":self.notifications.isChecked(),
            "minimize_to_tray":self.minimize_to_tray.isChecked(),
            "background_notifications":self.background_notifications.isChecked(),
            "sound_enabled":self.sound_enabled.isChecked(), "sound_volume":self.volume.value(),
            "sound_effects":{key:check.isChecked() for key,check in self.effect_checks.items()},
        })
        self.prefs=save_preferences(self.db,self.prefs)
        if self.prefs["language"]!=previous_language and getattr(self,"online_client",None):
            if self.db.get_json_setting("online:active_user_id"):
                self.online_client.queue_event("settings",{"preferences":{"language":self.prefs["language"]}})
        self.preferencesChanged.emit(dict(self.prefs))
