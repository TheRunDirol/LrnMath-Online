"""Edit account education and country through the existing authenticated API."""
from ui.i18n import bind_message as _bind_ui_message, tr as _ui_tr
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import QComboBox, QCompleter, QDialog, QFormLayout, QLabel, QPushButton, QVBoxLayout

from core.countries import country_choices
from core.education import EDUCATION_COURSES, canonical_education, valid_education_course
from core.preferences import load_preferences


class ProfileDetailsWorker(QThread):
    saved=Signal(dict)
    failed=Signal(str)

    def __init__(self,client,values,parent=None):
        super().__init__(parent);self.client=client;self.values=values

    def run(self):
        try:self.saved.emit(self.client.api_request("PATCH","/me",self.values))
        except Exception:self.failed.emit("Не удалось сохранить профиль. Проверьте соединение и повторите попытку.")


class ProfileDetailsDialog(QDialog):
    LABELS={
        "ru":["Начальная и средняя школа","Старшая школа","Колледж / профессиональное образование","Бакалавриат","Магистратура","Докторантура","Закончил обучение","Другое"],
        "kk":["Бастауыш және орта мектеп","Жоғары сынып","Колледж / кәсіптік білім","Бакалавриат","Магистратура","Докторантура","Оқуды аяқтады","Басқа"],
        "en":["Primary and middle school","High school","College / vocational education","Bachelor's degree","Master's degree","Doctoral degree","Finished education","Other"],
    }

    def __init__(self,client,profile,parent=None):
        super().__init__(parent);self.client=client;self.worker=None;self.profile=profile;self._pending_saved=False
        _bind_ui_message(self, "Образование и страна", setter='setWindowTitle');self.setMinimumWidth(400)
        language=load_preferences(client.database)["language"]
        layout=QVBoxLayout(self);fields=QFormLayout();layout.addLayout(fields)
        self.education=QComboBox();self.education.addItem("Не указано","")
        for key,label in zip(EDUCATION_COURSES,self.LABELS[language]):self.education.addItem(label,key)
        selected=canonical_education(profile.get("education"))
        index=self.education.findData(selected)
        if index<0 and selected:self.education.addItem(selected,selected);index=self.education.count()-1
        self.education.setCurrentIndex(max(0,index));fields.addRow("Образование",self.education)
        self.course=QComboBox();self.course.setEditable(True);self.course.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        fields.addRow("Класс, курс или уточнение",self.course)
        self.country=QComboBox();self.country.setEditable(True);self.country.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.country.addItem("Не указано",None)
        for code,name in country_choices(language):self.country.addItem(name,code)
        completer=self.country.completer();completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self.country.setCurrentIndex(max(0,self.country.findData(profile.get("country_code"))))
        fields.addRow("Страна",self.country)
        self.status=QLabel();self.status.setWordWrap(True);layout.addWidget(self.status)
        self.save_button=QPushButton("Сохранить");self.save_button.clicked.connect(self.save);layout.addWidget(self.save_button)
        self.education.currentIndexChanged.connect(lambda:self._update_courses(True))
        self._update_courses(False)

    def _update_courses(self,changed):
        old=self.course.currentText() if changed else self.profile.get("study_course") or ""
        allowed=EDUCATION_COURSES.get(self.education.currentData())
        self.course.clear()
        if allowed:
            for value in allowed:self.course.addItem(value)
        self.course.setEnabled(allowed is None or bool(allowed))
        self.course.setCurrentText(old if not changed or allowed is None or old in (allowed or ()) else "")

    def save(self):
        if self.worker and self.worker.isRunning():return
        education=self.education.currentData() or ""
        course=self.course.currentText().strip() if self.course.isEnabled() else ""
        if EDUCATION_COURSES.get(education) and not course:
            _bind_ui_message(self.status, "Выберите класс или курс.", setter='setText');return
        if education and course and not valid_education_course(education,course):
            _bind_ui_message(self.status, "Выберите подходящий класс или курс. Для другого срока введите «Другое: …».", setter='setText');return
        country=self.country.currentData()
        if self.country.currentText().strip() and country is None and self.country.currentIndex()!=0:
            _bind_ui_message(self.status, "Выберите страну из списка.", setter='setText');return
        self.save_button.setEnabled(False);_bind_ui_message(self.status, "Сохраняем…", setter='setText')
        self.worker=ProfileDetailsWorker(self.client,{"education":education,"study_course":course,"country_code":country},self)
        self.worker.saved.connect(self._saved);self.worker.failed.connect(self._failed)
        self.worker.finished.connect(self._finished);self.worker.start()

    def _saved(self,profile):
        owner=self.client.database.get_json_setting("online:active_user_id")
        if not isinstance(profile,dict) or not owner or str(profile.get("id"))!=str(owner):
            self._failed("Аккаунт изменился во время сохранения. Войдите снова.")
            return
        try:self.client.database.cache_online_profile(profile)
        except Exception:
            self._failed("Профиль сохранён на сервере, но локальное обновление не завершилось. Повторите синхронизацию.")
            return
        self._pending_saved=True

    def _finished(self):
        if self._pending_saved:self.accept()

    def _failed(self,message):
        self.save_button.setEnabled(True);self.status.setText(message)

    def reject(self):
        if self.worker and self.worker.isRunning():
            _bind_ui_message(self.status, "Дождитесь завершения сохранения.", setter='setText');return
        super().reject()
