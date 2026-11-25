import sys
from pathlib import Path
from dotenv import load_dotenv
from PySide6.QtWidgets import QApplication,QDialog,QVBoxLayout,QLabel,QLineEdit,QComboBox,QPushButton,QGridLayout,QHBoxLayout,QRadioButton,QButtonGroup,QFrame,QSizePolicy
from PySide6.QtCore import QStandardPaths,Qt
from PySide6.QtGui import QPalette
from database.db import Database
from ui.main_window import MainWindow,SUBJECTS
from ui.style import build_stylesheet
from ui.icons import icon, icon_size
from core.preferences import load_preferences, resolve_theme

class Welcome(QDialog):
    def __init__(self,db):
        super().__init__(); self.db=db; self.setWindowTitle("Добро пожаловать в LrnMath"); self.setMinimumWidth(440); self.resize(460,510)
        self.name=QLineEdit(db.profile().get("name","Студент")); self.name.hide()
        self.pet=QComboBox(); self.pet.addItems(["Луми","Луна","Искра","Пиксель"]); self.pet.hide()
        self.mode=QComboBox(); self.mode.addItems(["Лёгкий режим","Ускоренный курс","Интенсивный вызов"]); self.mode.hide()
        outer=QVBoxLayout(self); outer.setContentsMargins(20,18,20,18); outer.setSpacing(9); badge=QLabel("ДОБРО ПОЖАЛОВАТЬ В LrnMath"); badge.setObjectName("Eyebrow"); badge.setAlignment(Qt.AlignmentFlag.AlignCenter); outer.addWidget(badge)
        title=QLabel("Выберите вашего ИИ-Питомца и Режим Обучения"); title.setAlignment(Qt.AlignmentFlag.AlignCenter); title.setWordWrap(True); title.setStyleSheet("font-size:18px;font-weight:800"); outer.addWidget(title)
        desc=QLabel("Персональный наставник будет адаптировать математические задачи, отвечать на вопросы и давать подсказки."); desc.setWordWrap(True); desc.setAlignment(Qt.AlignmentFlag.AlignCenter); desc.setObjectName("Muted"); outer.addWidget(desc)
        phead=QLabel("①  ВЫБЕРИТЕ ИИ-КОМПАНЬОНА:"); phead.setObjectName("Eyebrow"); outer.addWidget(phead)
        pets=[("book_open","Луми","Мудрая Сова","Помогает разбирать определения, формулы и доказательства."),("spiral","Луна","Спокойный Спутник","Поддерживает последовательное повторение и закрепление."),("sparkles","Искра","Любознательная Искра","Подсказывает, как перейти от теории к решению задач."),("search","Пиксель","Кот-Исследователь","Любит матрицы, графики, алгоритмы и головоломки.")]
        grid=QGridLayout(); grid.setSpacing(7); group=QButtonGroup(self); group.setExclusive(True)
        current=db.profile().get("pet",""); selected=0
        for i,(icon_name,name,title_text,about) in enumerate(pets):
            button=QPushButton(f"{name}     · {title_text}\n{about}"); button.setIcon(icon(icon_name,20,"#00dce9")); button.setIconSize(icon_size(20)); button.setCheckable(True); button.setMinimumHeight(67); button.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred); button.setStyleSheet("QPushButton{text-align:left;white-space:normal;font-size:10px;padding:8px} QPushButton:checked{background:#123a49;border:1px solid #087e91;color:#f5f7ff}"); group.addButton(button,i); grid.addWidget(button,i//2,i%2); button.clicked.connect(lambda checked,n=name:self._set_combo(self.pet,n))
            if name==current:selected=i
        group.button(selected).setChecked(True); outer.addLayout(grid)
        mhead=QLabel("②  НАСТРОЙКА УРОВНЯ НАГРУЗОК И ЗАДАЧ:"); mhead.setObjectName("Eyebrow"); outer.addWidget(mhead)
        modes=[("Лайт-режим","3 задания в день · Экспресс-повторение формул"),("Университетский курс","5 задач в день · Подготовка к семинарам и экзаменам"),("Интенсивный вызов","10 задач в день · Сложные доказательства и лаборатории")]
        row=QHBoxLayout(); mgroup=QButtonGroup(self); mgroup.setExclusive(True)
        for i,(name,about) in enumerate(modes):
            button=QPushButton(f"{name}\n\n{about}"); button.setCheckable(True); button.setMinimumHeight(77); button.setStyleSheet("QPushButton{text-align:left;white-space:normal;font-size:9px;padding:8px} QPushButton:checked{background:#123a49;border:1px solid #00c9d7}"); mgroup.addButton(button,i); row.addWidget(button); button.clicked.connect(lambda checked,n=name,idx=i:self._set_combo(self.mode,["Лёгкий режим","Ускоренный курс","Интенсивный вызов"][idx]))
        mgroup.button(1).setChecked(True); self.mode.setCurrentIndex(1); outer.addLayout(row)
        start=QPushButton("Начать обучение Высшей Математике"); start.setIcon(icon("arrow_right",18,"#07151b")); start.setObjectName("Gradient"); start.setMinimumHeight(36); start.clicked.connect(self.accept); outer.addWidget(start)

    @staticmethod
    def _set_combo(combo,value):
        if combo.findText(value)>=0:combo.setCurrentText(value)

def main():
    load_dotenv(Path(__file__).resolve().with_name(".env"))
    app=QApplication(sys.argv); app.setApplicationName("LrnMath"); app.setOrganizationName("LrnMath")
    db=Database(); db.seed_topics(SUBJECTS)
    preferences=load_preferences(db)
    system_dark=app.palette().color(QPalette.ColorRole.Window).lightness()<128
    app.setStyleSheet(build_stylesheet(resolve_theme(preferences["theme"],system_dark=system_dark),preferences["scale"],preferences["text_size"]))
    if db.conn.execute("SELECT value FROM settings WHERE key='onboarding_done'").fetchone() is None:
        welcome=Welcome(db)
        if welcome.exec():
            db.update_profile(welcome.name.text().strip() or "Студент",welcome.pet.currentText(),welcome.mode.currentText())
            db.conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('onboarding_done','1')"); db.conn.commit()
    window=MainWindow(db)
    screen=app.primaryScreen(); available=screen.availableGeometry() if screen else None
    if available:
        width=min(1440,max(760,int(available.width()*.94)))
        height=min(900,max(560,int(available.height()*.92)))
        window.resize(width,height)
        window.move(available.x()+(available.width()-width)//2,available.y()+(available.height()-height)//2)
    window.show(); result=app.exec(); db.conn.close(); return result

if __name__=="__main__": raise SystemExit(main())
