from ui.i18n import bind_message as _bind_ui_message, tr as _ui_tr
import json
import math
import os
import random
import re
import time
from pathlib import Path
from datetime import datetime, timezone
from PySide6.QtCore import Qt, QTimer, QEvent, QPropertyAnimation, QParallelAnimationGroup, QEasingCurve, QSize, QPoint, Signal, QThread, QObject, Slot, QByteArray, QUrl
from PySide6.QtGui import QColor, QPalette, QTextCursor, QPixmap, QIcon, QFontMetrics, QDesktopServices
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QFrame,QBoxLayout,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,
    QTreeWidget,QTreeWidgetItem,QStackedWidget,QTabWidget,QLineEdit,QTextEdit,QComboBox,QMessageBox,
    QScrollArea,QGridLayout,QListWidget,QListWidgetItem,QInputDialog,QProgressBar,QSizePolicy,
    QRadioButton,QCheckBox,QButtonGroup,QGraphicsDropShadowEffect,QGraphicsOpacityEffect,QSpacerItem,QSlider,QToolButton,QSplitter,QCompleter,QDialog,QMenu,QSystemTrayIcon)
from database.db import Database
from ui.fibonacci_game import FibonacciGame
from core.questions import TASKS, check_question_answer, mixed_practice_questions, questions_for_topic, select_practice_questions, tasks_for_topic
from core.xp import level_progress
from core.lesson_loader import LessonLoader
from ui.exam_page import ExamPage
from ui.pet_chat import PetChatDialog
from ui.formula_widget import FormulaWidget
from ui.formula_reference import FormulaReference
from ui.scientific_calculator import ScientificCalculator
from ui.activity_calendar import ActivityCalendar, DailyQuests
from ui.math_text import MathTextWidget, assessment_math_markup, lesson_math_markup
from ui.matrix_transform import MatrixTransformWidget
from core.lesson_ids import stable_id
from ui.math_lab import MathLabWidget
from ui.assessment import AssessmentSessionWidget, MistakesWidget, TheorySelfCheckWidget, _answer_display, _expected_value
from ui.icons import icon, icon_size
from ui.fibonacci_spiral import FibonacciGoldenWidget
from core.fibonacci_geometry import fibonacci_values, golden_ratio
from core.preferences import load_preferences, save_preferences, resolve_theme
from ui.settings_page import SettingsPage, OnlineSyncWorker
from core.online_client import OnlineClient
from ui.sound_manager import SoundManager
from ui.ai_practice import AiPracticeWidget
from ui.expert_evaluation import ExpertEvaluationWidget
from ui.loading_overlay import PageLoadingManager
from core.catalog import CatalogStore
from core import notifications as desktop_notifications
from ui.ai_wave_panel import AiWavePanel
from ui.pet_assets import pet_pixmap
from ui.profile_details import ProfileDetailsDialog
from ui.youtube_preview import YouTubePreview
from ui.i18n import (bind_combo, bind_message, format_datetime as format_ru_datetime,
                     format_date as format_ru_date, bind_instruction, completion_message, language_state, message, on_language_changed, plural_count, retranslate_widgets, topic_title, tr)
from core.countries import country_choices
from ui.style import build_stylesheet, adapt_inline_stylesheet

ROOT=Path(__file__).resolve().parents[1]

class _ResponsiveTheoryVideos(QWidget):
    """Keep lesson text wide; stack videos below it when the page narrows."""
    def __init__(self,text_widget,video_widget,parent=None):
        super().__init__(parent)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        text_widget.setMinimumWidth(0)
        text_widget.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        video_widget.setMinimumWidth(0)
        video_widget.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Maximum)
        self._layout=QBoxLayout(QBoxLayout.Direction.LeftToRight,self)
        self._layout.setContentsMargins(0,0,0,0)
        self._layout.setSpacing(14)
        self._layout.addWidget(text_widget,68,Qt.AlignmentFlag.AlignTop)
        self._layout.addWidget(video_widget,32,Qt.AlignmentFlag.AlignTop)
        self._stacked=False

    def resizeEvent(self,event):
        stacked=event.size().width()<850
        if stacked!=self._stacked:
            self._stacked=stacked
            self._layout.setDirection(QBoxLayout.Direction.TopToBottom if stacked else QBoxLayout.Direction.LeftToRight)
            self._layout.setStretch(0,0 if stacked else 68)
            self._layout.setStretch(1,0 if stacked else 32)
            self.updateGeometry()
        super().resizeEvent(event)

class _VideoLessonPanel(QFrame):
    def resizeEvent(self,event):
        super().resizeEvent(event)
        margins=self.layout().contentsMargins()
        preview_width=max(1,event.size().width()-margins.left()-margins.right())
        for preview in self.findChildren(YouTubePreview):
            height=preview.heightForWidth(preview_width)
            if preview.height()!=height:
                preview.setFixedHeight(height)
        self.updateGeometry()

class _ResponsiveLessonSplit(QSplitter):
    def __init__(self,text_widget,visual_widget,parent=None,*,visual_left=False,visual_ratio=.6):
        super().__init__(Qt.Orientation.Horizontal,parent);self.setChildrenCollapsible(False);self.setHandleWidth(6)
        text_widget.setMinimumWidth(0);visual_widget.setMinimumWidth(0)
        self.addWidget(visual_widget if visual_left else text_widget);self.addWidget(text_widget if visual_left else visual_widget)
        self._visual_ratio=visual_ratio
        self.setStretchFactor(0,round(10*visual_ratio) if visual_left else round(10*(1-visual_ratio)))
        self.setStretchFactor(1,round(10*(1-visual_ratio)) if visual_left else round(10*visual_ratio))
        self._vertical=False

    def resizeEvent(self,event):
        vertical=event.size().width()<850
        if vertical!=self._vertical:
            self._vertical=vertical
            self.setOrientation(Qt.Orientation.Vertical if vertical else Qt.Orientation.Horizontal)
            left_ratio=1-self._visual_ratio
            self.setSizes([max(140,event.size().height()//2),max(180,event.size().height()//2)] if vertical else [max(280,int(event.size().width()*left_ratio)),max(280,int(event.size().width()*(1-left_ratio)))])
        super().resizeEvent(event)

class _CenteredFlashcardLane(QWidget):
    def __init__(self,card,parent=None):
        super().__init__(parent);self.card=card;self.setMinimumWidth(0);self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)
        row=QHBoxLayout(self);row.setContentsMargins(0,0,0,0);row.addStretch(1);row.addWidget(card,0,Qt.AlignmentFlag.AlignCenter);row.addStretch(1)

    def set_card_width(self,width):
        desired=max(1,min(840,int(width)-32))
        self.card.setMinimumWidth(desired);self.card.setMaximumWidth(desired)
        return desired

    def resizeEvent(self,event):
        self.set_card_width(event.size().width())
        self.card.setFixedHeight(max(280,min(460,event.size().height()-24)))
        super().resizeEvent(event)


class _AIDiagnosticBridge(QObject):
    received=Signal(dict)
    def __init__(self,database,parent):
        super().__init__(parent);self.database=database;self.received.connect(self._save)
    @Slot(dict)
    def _save(self,event):self.database.queue_ai_diagnostic(event)


class _ShutdownOverlay(QFrame):
    def __init__(self,parent):
        super().__init__(parent);self.setObjectName("ShutdownOverlay");self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True)
        self.setStyleSheet("QFrame#ShutdownOverlay{background:rgba(3,10,18,210)} QFrame#ShutdownCard{background:#0d1924;border:1px solid #1a9aab;border-radius:18px} QLabel{color:#edf8fc}")
        root=QVBoxLayout(self);root.setContentsMargins(24,24,24,24);root.addStretch(1)
        card=QFrame();card.setObjectName("ShutdownCard");card.setMaximumWidth(440);layout=QVBoxLayout(card);layout.setContentsMargins(28,24,28,24);layout.setSpacing(14)
        title=QLabel("Подождите, мы сохраняем ваш прогресс");title.setWordWrap(True);title.setAlignment(Qt.AlignmentFlag.AlignCenter);title.setStyleSheet("font-size:17px;font-weight:750");layout.addWidget(title)
        self.status=QLabel("Сохраняем локальные данные и завершаем фоновые операции…");self.status.setWordWrap(True);self.status.setAlignment(Qt.AlignmentFlag.AlignCenter);self.status.setObjectName("Muted");layout.addWidget(self.status)
        self.spinner=QProgressBar();self.spinner.setRange(0,0);self.spinner.setTextVisible(False);self.spinner.setFixedHeight(7);layout.addWidget(self.spinner)
        row=QHBoxLayout();row.addStretch(1);row.addWidget(card);row.addStretch(1);root.addLayout(row);root.addStretch(1)
        self.opacity=QGraphicsOpacityEffect(self);self.opacity.setOpacity(.0);self.setGraphicsEffect(self.opacity)
        self.fade=QPropertyAnimation(self.opacity,b"opacity",self);self.fade.setDuration(220);self.fade.setStartValue(0.0);self.fade.setEndValue(1.0);self.fade.setEasingCurve(QEasingCurve.Type.OutCubic)


SUBJECTS=json.loads((ROOT/"data/subjects.json").read_text(encoding="utf-8"))
SUBJECT_ICONS={
    "Линейная и высшая алгебра":"grid","Аналитическая геометрия":"triangle",
    "Математический анализ":"chart_line","Дифференциальные уравнения":"chart_spline",
    "Числовые и функциональные ряды":"sigma","ТФКП (Комплексный анализ)":"infinity",
    "Операционное исчисление":"function_square","Теория вероятностей и статистика":"pie_chart",
}

LESSONS={
 "Матрицы и определители":("Определитель матрицы 2×2","Для матрицы A = [[a,b],[c,d]] определитель равен det(A)=ad−bc. Он показывает, во сколько раз линейное преобразование меняет ориентированную площадь. Если det(A)=0, строки линейно зависимы и матрица необратима.","det([[a,b],[c,d]]) = ad − bc", "Для [[2,1],[3,4]]: 2·4−1·3=5."),
 "Производные":("Производная и касательная","Производная f′(x₀) — предел отношения приращения функции к приращению аргумента. Геометрически это наклон касательной к графику, а в задачах движения — мгновенная скорость.","(xⁿ)′ = n·xⁿ⁻¹; (sin x)′=cos x", "Для f(x)=x³−2x производная f′(x)=3x²−2."),
 "Правила дифференцирования":("Правила дифференцирования","Производная суммы равна сумме производных; постоянный множитель можно вынести. Для произведения используется правило (fg)′=f′g+fg′, для композиции — цепное правило.","(fg)′=f′g+fg′; (f∘g)′=f′(g)g′", "Для x²·sin x: 2x·sin x + x²·cos x."),
 "Неопределённые интегралы":("Первообразная и интеграл","F является первообразной f на промежутке, если F′=f. Неопределённый интеграл — семейство всех первообразных, поэтому к результату добавляют произвольную константу C.","∫xⁿ dx = xⁿ⁺¹/(n+1)+C, n≠−1", "∫(2x+1)dx=x²+x+C."),
 "Пределы функций":("Предел функции","Число L — предел f(x) при x→a, если значения f(x) можно сделать сколь угодно близкими к L, выбирая x достаточно близким к a. Предел зависит от поведения около точки, а не обязательно от значения в ней.","lim(x→a) f(x)=L", "lim(x→2)(x²−4)/(x−2)=lim(x→2)(x+2)=4."),
 "Комплексные числа и формы записи":("Комплексная плоскость","Комплексное число z=a+bi задаётся парой действительных координат. Модуль |z|=√(a²+b²), аргумент задаёт направление. Умножение на e^{iφ} поворачивает вектор на φ.","i²=−1; |a+bi|=√(a²+b²)", "Для z=3+4i модуль равен 5."),
 "Классическое и геометрическое определение вероятности":("Классическая вероятность","Если все исходы равновозможны, вероятность события равна отношению числа благоприятных исходов к общему числу исходов. Значение находится между 0 и 1.","P(A)=|A|/|Ω|", "При честном кубике P(чётное)=3/6=1/2."),
}

def card(title, value, caption=""):
    box=QFrame(); box.setObjectName("Card"); lay=QVBoxLayout(box); lay.setContentsMargins(14,12,14,12); lay.setSpacing(6)
    h=bind_message(QLabel(),title); h.setObjectName("KpiCaption"); h.setWordWrap(True); v=QLabel(tr(str(value))); v.setObjectName("KpiValue"); v.setWordWrap(True)
    lay.addWidget(h); lay.addWidget(v)
    if caption:
        c=QLabel()
        if isinstance(caption,tuple):bind_message(c,caption[0],**caption[1])
        else:bind_message(c,caption)
        c.setObjectName("Muted"); c.setWordWrap(True); c.setStyleSheet("font-size:10px"); lay.addWidget(c)
    return box

def clear_layout(layout):
    """Detach and schedule deletion of every widget and nested layout item."""
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        child_layout = item.layout()
        if widget is not None:
            widget.hide()
            widget.setParent(None)
            widget.deleteLater()
        elif child_layout is not None:
            clear_layout(child_layout)
            child_layout.setParent(None)
            child_layout.deleteLater()
    layout.invalidate()

class MainWindow(QMainWindow):
    logoutRequested = Signal()
    def __init__(self, db:Database, online_client=None):
        super().__init__(); self.db=db; self.online_client=online_client or OnlineClient(db); self.catalog=CatalogStore(db.conn); self.online_sync_worker=None; self.current=None; self.lesson_loader=LessonLoader(ROOT); self.preferences=load_preferences(db); self.sound_manager=SoundManager(db); self.sound_manager.install(QApplication.instance()); _bind_ui_message(self, "LrnMath — высшая математика", setter='setWindowTitle'); self.setWindowIcon(QIcon(str(ROOT/"assets/lrnmath.svg"))); self.resize(1440,900); self.setMinimumSize(760,560)
        language_state.set_language(self.preferences["language"])
        self.setWindowTitle(tr("LrnMath — высшая математика"))
        self._pet_action_buttons=[]
        from core.ai_diagnostics import set_event_sink
        self._ai_diagnostic_bridge=_AIDiagnosticBridge(db,self);set_event_sink(self._ai_diagnostic_bridge.received.emit)
        self.online_sync_timer=QTimer(self);self.online_sync_timer.setInterval(45000);self.online_sync_timer.timeout.connect(self._request_online_sync)
        self._last_online_sync_request=0.0
        self._shutdown_prepared=False; self._shutdown_requested=False; self._shutdown_escalated=False; self._shutdown_deadline=0.0;self._shutdown_overlay=None
        self._tray_exit_requested=False; self._replacing_after_logout=False
        self._setup_system_tray()
        self._shutdown_timer=QTimer(self); self._shutdown_timer.setInterval(100); self._shutdown_timer.timeout.connect(self._poll_shutdown)
        self._window_state_timer=QTimer(self);self._window_state_timer.setSingleShot(True);self._window_state_timer.setInterval(300);self._window_state_timer.timeout.connect(self._persist_window_state)
        self._restore_window_state()
        if self.online_client.has_session() and not getattr(self.online_client,"offline_mode",False):
            self.online_sync_timer.start();QTimer.singleShot(1000,self._request_online_sync)
        root=QWidget(); root.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding); self.setCentralWidget(root); shell=QVBoxLayout(root); shell.setContentsMargins(0,0,0,0); shell.setSpacing(0)
        top=QWidget(); top.setObjectName("TopBar"); top.setFixedHeight(44); top_l=QHBoxLayout(top); top_l.setContentsMargins(12,0,12,0); top_l.setSpacing(12);self.title_bar=top
        brand=QWidget(top);brand_l=QHBoxLayout(brand);brand_l.setContentsMargins(0,0,0,0);brand_l.setSpacing(8)
        mark=QLabel();mark.setObjectName("BrandMark");mark.setFixedSize(29,29);mark.setAlignment(Qt.AlignmentFlag.AlignCenter);mark.setPixmap(QIcon(str(ROOT/"assets/lrnmath.svg")).pixmap(29,29));brand_l.addWidget(mark)
        brand_name=QLabel("LrnMath");brand_name.setStyleSheet("font-size:16px;font-weight:750;color:#eaf5fb");brand_l.addWidget(brand_name);top_l.addWidget(brand,0)
        search_holder=QWidget(top);search_l=QHBoxLayout(search_holder);search_l.setContentsMargins(8,0,8,0);search_l.addStretch(1)
        self.topic_search=QLineEdit();self.topic_search.setObjectName("TopSearch");_bind_ui_message(self.topic_search, "Поиск по темам…   Ctrl+K", setter='setPlaceholderText');self.topic_search.addAction(icon("search",17),QLineEdit.ActionPosition.LeadingPosition);self.topic_search.setMaximumWidth(560);self.topic_search.setMinimumWidth(150);search_l.addWidget(self.topic_search,1);search_l.addStretch(1);top_l.addWidget(search_holder,1)
        self.notification_button=QToolButton(top);self.notification_button.setObjectName("Ghost");self.notification_button.setIcon(icon("bell",20));_bind_ui_message(self.notification_button, "Уведомления", setter='setToolTip');_bind_ui_message(self.notification_button, "Уведомления", setter='setAccessibleName');self.notification_button.setMinimumSize(40,34)
        self.notification_menu=QMenu(self.notification_button);self.notification_menu.aboutToShow.connect(self._populate_notification_menu);self.notification_button.setMenu(self.notification_menu);self.notification_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup);top_l.addWidget(self.notification_button,0)
        self.calculator_window=None
        self.calculator_button=QToolButton(top);self.calculator_button.setObjectName("Ghost")
        self.calculator_button.setIcon(icon("calculator",20))
        self.calculator_button.setToolTip(tr("Калькулятор"))
        self.calculator_button.setMinimumSize(40,34)
        self.calculator_button.clicked.connect(self.open_calculator)
        top_l.addWidget(self.calculator_button,0)
        self.ai_toggle=QPushButton("ИИ чат",top);self.ai_toggle.setObjectName("AiRestore");self.ai_toggle.setIcon(icon("brain",18,"#00dce9"));_bind_ui_message(self.ai_toggle, "Открыть ИИ-помощника", setter='setToolTip');self.ai_toggle.setMinimumSize(102,32);self.ai_toggle.clicked.connect(self.toggle_ai_panel);top_l.addWidget(self.ai_toggle,0)
        self._set_search_language()
        self.topic_search.returnPressed.connect(self._open_searched_topic)
        from PySide6.QtGui import QShortcut, QKeySequence
        self.search_shortcut=QShortcut(QKeySequence("Ctrl+K"),self); self.search_shortcut.activated.connect(lambda:(self.topic_search.setFocus(),self.topic_search.selectAll()))
        shell.addWidget(top)
        lower=QWidget(); lower.setMinimumHeight(0); lower.setMaximumHeight(16777215); lower.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding); row=QHBoxLayout(lower); row.setContentsMargins(0,0,0,0); row.setSpacing(0); shell.addWidget(lower,1); shell.setStretch(3,1)
        self.workspace=lower
        self.columns=QSplitter(Qt.Orientation.Horizontal); self.columns.setChildrenCollapsible(False); self.columns.setObjectName("WorkspaceColumns"); row.addWidget(self.columns,1)
        sidebar=QFrame(); sidebar.setObjectName("Sidebar"); self.sidebar=sidebar; sidebar.setMinimumWidth(62); sidebar.setMaximumWidth(270); sidebar.setFixedWidth(250); sl=QVBoxLayout(sidebar); sl.setContentsMargins(8,12,8,9); sl.setSpacing(5)
        self.quick_label=QLabel("ОБУЧЕНИЕ"); self.quick_label.setObjectName("Section"); sl.addWidget(self.quick_label)
        self.nav=QTreeWidget(); self.nav.setHeaderHidden(True); self.nav.setIndentation(10); self.nav.setIconSize(QSize(19,19)); self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff); self.nav.setUniformRowHeights(False); sl.addWidget(self.nav,1)
        self.nav_icon_items=[]
        menu_items=[("Главная панель","home","home"),("ИИ-аналитика и ошибки","stats","brain"),("Экспертная оценка","expert","brain"),("Фибоначчи и Игра 2584","fib","spiral"),("LrnMath GRAPH (2D/3D)","lab","activity"),("Справочник формул","formulas","book_open"),("Конспекты","notes","book_open"),("Работа над ошибками","mistakes","clipboard_list")]
        for label,key,icon_name in menu_items:
            if key=="notes": label=f"Конспекты ({self.db.conn.execute('SELECT COUNT(*) FROM notes').fetchone()[0]})"
            item=QTreeWidgetItem([label]); item.setIcon(0,icon(icon_name,19)); item.setData(0,Qt.ItemDataRole.UserRole,(key,None)); self.nav.addTopLevelItem(item); self.nav_icon_items.append((item,icon_name))
        heading=QTreeWidgetItem(["РАЗДЕЛЫ ВЫСШЕЙ МАТЕМАТИКИ"]); heading.setFlags(Qt.ItemFlag.ItemIsEnabled); self.nav.addTopLevelItem(heading)
        for index,sub in enumerate(SUBJECTS,1):
            icon_name=SUBJECT_ICONS.get(sub["name"],"grid")
            parent=QTreeWidgetItem([f"{index}.  {sub['name']}"]); parent.setIcon(0,icon(icon_name,19)); parent.setData(0,Qt.ItemDataRole.UserRole,("subject",sub["name"])); self.nav.addTopLevelItem(parent); self.nav_icon_items.append((parent,icon_name))
            for topic in sub["topics"]:
                child=QTreeWidgetItem([topic]); child.setIcon(0,icon(icon_name,16,"#778397")); child.setData(0,Qt.ItemDataRole.UserRole,("topic",(sub["name"],topic))); parent.addChild(child); self.nav_icon_items.append((child,icon_name))
            parent.setExpanded(index==1)
        self._nav_icons_by_id={id(nav_item):(nav_item,icon_name) for nav_item,icon_name in self.nav_icon_items}; self._active_nav_item=None
        self._install_topic_navigation_widgets()
        self.nav.currentItemChanged.connect(lambda current, previous: self.navigate(current))
        profile=QFrame(); profile.setObjectName("Card"); prof=QVBoxLayout(profile); prof.setContentsMargins(8,7,8,7); prof.setSpacing(3)
        prof_head=QHBoxLayout(); self.profile_badge=QLabel(); self.profile_badge.setFixedSize(24,24); self.profile_badge.setAlignment(Qt.AlignmentFlag.AlignCenter); prof_head.addWidget(self.profile_badge); self.profile_label=QLabel(); self.profile_label.setWordWrap(False); self.profile_label.setFixedHeight(20); self.profile_label.setMinimumWidth(0); self.profile_label.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed); self.profile_label.setStyleSheet("font-weight:750;font-size:12px"); prof_head.addWidget(self.profile_label,1); prof.addLayout(prof_head)
        self.profile_status=QLabel(); self.profile_status.setObjectName("Muted"); prof.addWidget(self.profile_status)
        self.profile_progress=QProgressBar(); self.profile_progress.setRange(0,100); self.profile_progress.setTextVisible(False); self.profile_progress.setFixedHeight(7); prof.addWidget(self.profile_progress)
        self.profile_button=QPushButton("Профиль"); self.profile_button.setObjectName("Ghost"); self.profile_button.setIcon(icon("user",18)); self.profile_button.clicked.connect(self.show_profile); prof.addWidget(self.profile_button)
        self.settings_button=QPushButton("Настройки"); self.settings_button.setObjectName("Ghost"); self.settings_button.setIcon(icon("settings",18)); _bind_ui_message(self.settings_button, "Настройки", setter='setToolTip'); self.settings_button.clicked.connect(lambda:self._open_named_page("settings")); prof.addWidget(self.settings_button); sl.addWidget(profile); self.columns.addWidget(sidebar)
        self.stack=QStackedWidget(); self.stack.setMinimumWidth(0); self.stack.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)
        host=QWidget(); self.host=host; host_l=QVBoxLayout(host); host_l.setContentsMargins(20,12,20,12); host_l.addWidget(self.stack,1)
        self.page_loading=PageLoadingManager(host)
        host.setMinimumWidth(0); self.columns.addWidget(host)
        self.ai_panel=AiWavePanel(); self.ai_panel.setMinimumWidth(320); self.ai_panel.setMaximumWidth(560); ai_layout=QVBoxLayout(self.ai_panel); ai_layout.setContentsMargins(10,10,10,10); ai_layout.setSpacing(8)
        ai_head=QHBoxLayout(); ai_identity=QVBoxLayout(); ai_title=QLabel("Чат с ИИ"); ai_title.setStyleSheet("font-weight:800;font-size:16px"); ai_identity.addWidget(ai_title); ai_head.addLayout(ai_identity,1)
        self.ai_collapse=QPushButton(); self.ai_collapse.setObjectName("Ghost"); self.ai_collapse.setIcon(icon("panel_right_close",18)); self.ai_collapse.setToolTip("Свернуть ИИ-панель"); self.ai_collapse.clicked.connect(self.toggle_ai_panel); ai_head.addWidget(self.ai_collapse); ai_layout.addLayout(ai_head)
        self.ai_chat=PetChatDialog(self.db.profile()["pet"],parent=self,database=self.db); self.ai_chat.setMinimumSize(0,0); self.ai_chat.setMaximumSize(16777215,16777215); self.ai_chat.setWindowFlags(Qt.WindowType.Widget); self.ai_chat.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding); ai_layout.addWidget(self.ai_chat,1)
        quick_row=QGridLayout(); quick_row.setSpacing(4)
        for index,(text,action_name) in enumerate([("Объясни проще","simpler"),("Другой пример","example"),("Реши задачу","solve"),("Дай подсказку","hint")]):
            action=QPushButton(text); action.setObjectName("QuickAction"); action.clicked.connect(lambda _=False,name=action_name:self._quick_chat(name)); quick_row.addWidget(action,index//2,index%2)
        quick_row.setColumnStretch(0,1); quick_row.setColumnStretch(1,1)
        ai_layout.addLayout(quick_row); self.columns.addWidget(self.ai_panel)
        self._ai_collapsed=not self.preferences.get("ai_panel_open",True); self._ai_force_open=False; self._ai_closing_animation=False
        self.ai_panel.setVisible(not self._ai_collapsed)
        self.columns.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)
        self.columns.setStretchFactor(0,0); self.columns.setStretchFactor(1,1); self.columns.setStretchFactor(2,0); self.columns.setSizes([250,850,420])
        saved_sizes=self.db.get_json_setting("ui:workspace_splitter_sizes",[])
        self._workspace_saved_sizes=saved_sizes if isinstance(saved_sizes,list) and len(saved_sizes)==3 and all(isinstance(value,int) and value>0 for value in saved_sizes) else [250,850,420]
        self._workspace_sizes_user=self._workspace_saved_sizes!=[250,850,420]
        if self._workspace_sizes_user:self.columns.setSizes(self._workspace_saved_sizes)
        self.columns.splitterMoved.connect(self._workspace_splitter_moved)
        self.pages={}; self.page_factories={"home":self.home_page,"stats":self.stats_page,"fib":self.fibonacci_page,
            "expert":self.expert_page,"lab":self.lab_page,"notes":self.notes_page,"profile":self.profile_page,"settings":self.settings_page,
            "plan":self.learning_plan_page,"formulas":self.formula_page}
        self.subject_pages={}; self.topic_pages={}; self.topic_tabs={}; self.lesson_cache={}; self.mistakes_pages={}; self.exam_page_scrolls={}
        self.exam_pages={}
        self._ensure_page("home")
        self.ai_chat.settingsRequested.connect(lambda:self._open_named_page("settings"))
        self.stack.currentChanged.connect(lambda _index: QTimer.singleShot(0,self._adapt_lab_workspace))
        self.home()
        self.refresh_chrome()
        self.nav.setCurrentItem(self.nav.topLevelItem(0))
        app=QApplication.instance(); hints=app.styleHints() if app else None
        if hints and hasattr(hints,"colorSchemeChanged"): hints.colorSchemeChanged.connect(lambda *_:self.apply_ui_preferences())
        self.apply_ui_preferences()
        if self._restore_maximized:self.setWindowState(self.windowState()|Qt.WindowState.WindowMaximized)

    def closeEvent(self, event):
        if (not self._tray_exit_requested and not self._replacing_after_logout
                and not self._shutdown_requested and self.preferences.get("minimize_to_tray",True)
                and self.tray_icon is not None and self.tray_icon.isVisible()):
            self._persist_window_state()
            self.hide()
            event.ignore()
            return
        self.online_sync_timer.stop()
        self._shutdown_requested=True
        self._prepare_window_shutdown()
        self._show_shutdown_overlay()
        self._persist_window_state()
        try:self.db.conn.commit()
        except Exception:pass
        active_threads=self._active_background_workers()
        if active_threads:
            event.ignore()
            self._cancel_shutdown_workers(active_threads)
            if not self._shutdown_deadline:self._shutdown_deadline=time.monotonic()+25.0
            self._shutdown_timer.start()
            return
        if self._shutdown_timer.isActive():self._shutdown_timer.stop()
        super().closeEvent(event)
        from core.ai_diagnostics import set_event_sink
        set_event_sink(None)
        if self.tray_icon:self.tray_icon.hide()
        app=QApplication.instance()
        if app and not self._replacing_after_logout:QTimer.singleShot(0,app.quit)

    def _setup_system_tray(self):
        self.tray_icon=None
        if not QSystemTrayIcon.isSystemTrayAvailable():return
        tray=QSystemTrayIcon(QIcon(str(ROOT/"assets/lrnmath.ico")),self)
        menu=QMenu(self)
        self.tray_open_action=menu.addAction("",self._restore_from_tray)
        self.tray_sound_action=menu.addAction("",self._toggle_tray_sound)
        self.tray_website_action=menu.addAction("",lambda:QDesktopServices.openUrl(QUrl(self.online_client.website_url)))
        self.tray_settings_action=menu.addAction("",lambda:(self._restore_from_tray(),self._open_named_page("settings")))
        menu.addSeparator()
        self.tray_exit_action=menu.addAction("",self._exit_from_tray)
        tray.setContextMenu(menu)
        tray.activated.connect(lambda reason:self._restore_from_tray() if reason==QSystemTrayIcon.ActivationReason.DoubleClick else None)
        tray.setToolTip("LrnMath")
        self.tray_icon=tray
        self._update_tray_sound_action()
        tray.show()

    def _restore_from_tray(self):
        self.show()
        if self.isMinimized():self.showNormal()
        self.raise_();self.activateWindow()

    def _update_tray_sound_action(self):
        if not hasattr(self,"tray_sound_action"):return
        language=self.preferences.get("language","ru")
        labels={
            "ru":("Открыть LrnMath","Выключить звук","Включить звук","Перейти на сайт LrnMath","Настройки","Выход"),
            "kk":("LrnMath қолданбасын ашу","Дыбысты өшіру","Дыбысты қосу","LrnMath сайтына өту","Баптаулар","Шығу"),
            "en":("Open LrnMath","Mute sound","Enable sound","Go to LrnMath website","Settings","Quit"),
        }[language if language in {"ru","kk","en"} else "ru"]
        self.tray_open_action.setText(labels[0])
        self.tray_sound_action.setText(labels[1] if self.preferences.get("sound_enabled",True) else labels[2])
        self.tray_website_action.setText(labels[3])
        self.tray_settings_action.setText(labels[4])
        self.tray_exit_action.setText(labels[5])

    def _toggle_tray_sound(self):
        prefs=load_preferences(self.db)
        prefs["sound_enabled"]=not prefs["sound_enabled"]
        self.preferences=save_preferences(self.db,prefs)
        if not self.preferences["sound_enabled"]:self.sound_manager.stop_all()
        if hasattr(self,"settings_workspace"):self.settings_workspace.reload_preferences()
        self._update_tray_sound_action()

    def _exit_from_tray(self):
        self._tray_exit_requested=True
        self.close()

    def _show_shutdown_overlay(self):
        if self._shutdown_overlay is None:
            self._shutdown_overlay=_ShutdownOverlay(self.centralWidget())
        self._shutdown_overlay.setGeometry(self.centralWidget().rect())
        self._shutdown_overlay.show();self._shutdown_overlay.raise_();self._shutdown_overlay.fade.start()
        self.workspace.setEnabled(False);self.title_bar.setEnabled(False);self.search_shortcut.setEnabled(False)

    @staticmethod
    def _cancel_shutdown_workers(workers):
        for worker in workers:
            cancel=getattr(worker,"cancel_ai_request",None) or getattr(worker,"cancel",None)
            try:
                if cancel:cancel()
                elif hasattr(worker,"requestInterruption"):worker.requestInterruption()
            except RuntimeError:pass

    def _schedule_window_state_save(self):
        if not getattr(self,"_shutdown_requested",False) and hasattr(self,"_window_state_timer"):self._window_state_timer.start()

    def _workspace_splitter_moved(self,*_):
        sizes=self.columns.sizes()
        if len(sizes)==3 and all(value>0 for value in sizes):
            self._workspace_saved_sizes=sizes;self._workspace_sizes_user=True
        self._schedule_window_state_save()

    def _persist_window_state(self):
        self.db.set_json_setting("ui:window_maximized",bool(self.isMaximized()))
        if self.isVisible() and not self.isMaximized():
            try:self.db.set_json_setting("ui:window_geometry",bytes(self.saveGeometry().toHex()).decode("ascii"))
            except (RuntimeError,TypeError):pass
        if hasattr(self,"columns"):
            self.db.set_json_setting("ui:workspace_splitter_sizes",list(self.columns.sizes()))

    def _restore_window_state(self):
        geometry=self.db.get_json_setting("ui:window_geometry","")
        restored=False
        if isinstance(geometry,str) and geometry:
            try:restored=bool(self.restoreGeometry(QByteArray.fromHex(geometry.encode("ascii"))))
            except (TypeError,ValueError):pass
        self._restore_maximized=bool(self.db.get_json_setting("ui:window_maximized",False))
        self._window_geometry_restored=restored or self._restore_maximized

    def _active_background_workers(self):
        from ui.online_practice import active_practice_requests
        from ui.exam_page import active_exam_requests
        workers=[worker for worker in self.findChildren(QThread) if worker.isRunning()]
        workers.extend(worker for worker in active_practice_requests() if worker.isRunning())
        workers.extend(worker for worker in active_exam_requests() if worker.isRunning())
        return workers

    def _prepare_window_shutdown(self):
        if self._shutdown_prepared:
            return
        self._shutdown_prepared=True
        for exam in self.exam_pages.values():
            exam.timer.stop()
        for session in self.findChildren(AssessmentSessionWidget):
            session.shutdown()

    def _poll_shutdown(self):
        active=self._active_background_workers()
        if not active:
            self._shutdown_timer.stop()
            self.close()
            return
        if time.monotonic() < self._shutdown_deadline:
            return
        self._cancel_shutdown_workers(active)
        try:
            self.db.conn.commit()
        except Exception:
            pass
        if not self._shutdown_escalated:
            self._shutdown_escalated=True
            if self._shutdown_overlay:self._shutdown_overlay.status.setText("Сервер не ответил вовремя. Локальный прогресс сохранён; завершаем отмену фоновых запросов…")
            self._shutdown_deadline=time.monotonic()+8.0
            return
        # Avoid destroying a running QThread. All learning writes have already
        # been committed; pending network events remain in the durable outbox.
        os._exit(0)

    def page_shell(self,title,subtitle=""):
        page=QWidget(); page.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred); lay=QVBoxLayout(page); lay.setContentsMargins(0,0,0,16); lay.setSpacing(14)
        if title: h=QLabel(title); h.setObjectName("Title"); lay.addWidget(h)
        if subtitle: m=QLabel(subtitle); m.setObjectName("Muted"); m.setWordWrap(True); lay.addWidget(m)
        return page,lay

    @staticmethod
    def _page_scroll(page):
        scroll=QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)
        scroll.setWidget(page)
        return scroll

    def _ensure_page(self,key):
        if key not in self.pages:
            if key not in self.page_factories:raise KeyError(f"Раздел «{key}» не найден.")
            self.pages[key]=self._page_scroll(self.page_factories[key]()); self.stack.addWidget(self.pages[key])
        return self.pages[key]

    def _open_cached_page(self,cache,cache_key,title,builder,after=None):
        if not self._allow_exam_navigation(cache.get(cache_key)):return
        request_id=self.page_loading.begin(title,lambda:self._open_cached_page(cache,cache_key,title,builder,after))
        def build():
            if request_id!=self.page_loading.request_id:return
            try:
                if cache_key in cache:widget=cache[cache_key]
                else:
                    widget=builder(); self._apply_page_preferences(widget); cache[cache_key]=widget
                if self.stack.indexOf(widget)<0:self.stack.addWidget(widget)
                self.stack.setCurrentWidget(widget)
                if after:after()
                self.page_loading.complete(request_id)
            except Exception as exc:
                self.page_loading.fail(request_id,f"Не удалось открыть раздел: {str(exc)[:240]}")
        QTimer.singleShot(16,build)

    def _open_named_page(self,key):
        title={"home":"Главная панель","stats":"Статистика","fib":"Фибоначчи","lab":"Математическая лаборатория",
            "notes":"Конспекты","profile":"Профиль","settings":"Настройки",
            "plan":"Мой учебный план","formulas":"Справочник формул"}.get(key,key)
        self._open_cached_page(self.pages,key,title,lambda:self._page_scroll(self.page_factories[key]()),
            after=(self.refresh_home if key=="home" else self.refresh_stats if key=="stats"
                   else self.refresh_profile_page if key=="profile" else self._reopen_notes if key=="notes" else None))

    def _reopen_notes(self):
        if hasattr(self,"notes_search"):
            self.notes_search.clear()
        if hasattr(self,"notes_refresh"):
            self.notes_refresh()

    def _adapt_lab_workspace(self):
        current=self.stack.currentWidget()
        workspace=current.widget().findChild(MathLabWidget) if isinstance(current,QScrollArea) and current.widget() else None
        if workspace: workspace.adapt_to_width(self.stack.width())

    def learning_changed(self):
        self.refresh_chrome()
        self.refresh_home()
        if self.current and self.current[1]:self._refresh_topic_gate(*self.current)
        elif self.current:self.show_subject(self.current[0])
        unlocked=self.db.consume_new_achievements()
        self._notify_earned_achievements(unlocked)
        if unlocked and self.preferences.get("notifications_enabled",True):
            self.statusBar().showMessage(message("Новое достижение: {names}",names=", ".join(tr(item.get("name","Новое достижение")) for item in unlocked[:3])),7000)
        if unlocked:self.refresh_profile_page()
        self._request_online_sync()

    def _install_topic_navigation_widgets(self):
        self._topic_nav_widgets={}
        for subject in SUBJECTS:
            parent=next((self.nav.topLevelItem(index) for index in range(self.nav.topLevelItemCount())
                         if self.nav.topLevelItem(index).data(0,Qt.ItemDataRole.UserRole)==("subject",subject["name"])),None)
            if parent is None:continue
            for index,topic in enumerate(subject["topics"]):
                item=parent.child(index);wrapper=QWidget();wrapper.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,True)
                row=QHBoxLayout(wrapper);row.setContentsMargins(0,1,4,1);row.setSpacing(6)
                detail=QVBoxLayout();detail.setContentsMargins(0,0,0,0);detail.setSpacing(1)
                name=bind_message(QLabel(),"{topic}",topic=lambda s=subject["name"],t=topic:topic_title(s,t));name.setMinimumWidth(0);name.setMaximumHeight(17);name.setStyleSheet("font-size:11px;font-weight:600")
                count=QLabel("0 доступных · освоено 0 из 0 · 0%");count.setObjectName("Muted");count.setStyleSheet("font-size:9px")
                bar=QProgressBar();bar.setRange(0,100);bar.setTextVisible(False);bar.setFixedHeight(4);bar.setObjectName("TopicNavProgress")
                detail.addWidget(name);detail.addWidget(count);detail.addWidget(bar);row.addLayout(detail,1)
                item.setText(0,"");item.setSizeHint(0,QSize(0,40));self.nav.setItemWidget(item,0,wrapper)
                self._topic_nav_widgets[(subject["name"],topic)]={"item":item,"name":name,"count":count,"bar":bar,"wrapper":wrapper}

    def refresh_chrome(self):
        p=self.db.profile(); level=level_progress(p['xp'])
        old_xp=getattr(self,"_last_displayed_xp",p["xp"]); old_level=getattr(self,"_last_displayed_level",level["level"])
        if p["xp"]>old_xp:
            self.sound_manager.play("xp")
            if self.preferences.get("reward_animations",True): self._animate_reward()
            if hasattr(self,"notification_button"):
                self._notify({"id":f"xp:{p['xp']}","title":"Получено XP!",
                              "body":f"Награда: {p['xp']-old_xp} XP.","icon":"bell"})
        if level["level"]>old_level: self.sound_manager.play("level_up")
        if level["level"]>old_level and hasattr(self,"notification_button"):
            self._notify({"id":f"level:{level['level']}","title":"Новый уровень!",
                          "body":f"Вы достигли уровня {level['level']}.","icon":"bell"})
        self._last_displayed_xp=p["xp"]; self._last_displayed_level=level["level"]
        online_profile=self.db.get_json_setting("online:profile",{}) or {}
        display_name=online_profile.get("username") or p["name"] or p["pet"]
        self._profile_full_label=message("{name} · уровень {level}",name=display_name,level=level["level"])
        self._update_profile_name()
        self._refresh_pet_action_labels(p.get("pet","Луми"))
        avatar_path=self.online_client.cached_avatar_path()
        avatar=QPixmap(str(avatar_path)) if avatar_path else QPixmap()
        self.profile_badge.setPixmap(avatar.scaled(22,22,Qt.AspectRatioMode.KeepAspectRatioByExpanding,Qt.TransformationMode.SmoothTransformation) if not avatar.isNull() else icon("user",22,"#00dce9").pixmap(22,22))
        self.profile_status.setText(message("{xp} XP · ещё {remaining} XP до уровня {level}",xp=p["xp"],remaining=level["xp_to_next"],level=level["level"]+1)); self.profile_progress.setValue(level['progress_percent'])
        if hasattr(self,"ai_chat") and self.ai_chat.pet_name != p["pet"]:
            self.ai_chat.set_pet_name(p["pet"])
        self._refresh_topic_navigation()
        if hasattr(self,"profile_page_pet") and self.stack.currentWidget()==self.pages.get("profile"):
            self.refresh_profile_page()
        if hasattr(self,"notification_button"):self._refresh_notification_button()

    def _pet_action_button(self,template,*,icon_name="message",icon_color="#a8b8c8"):
        button=QPushButton();button.setIcon(icon(icon_name,18,icon_color));button.clicked.connect(self.open_pet)
        button.setProperty("pet_action_template",template);self._pet_action_buttons.append(button)
        self._set_pet_action_label(button,self.db.profile().get("pet","Луми"))
        return button

    @staticmethod
    def _set_pet_action_label(button,pet):
        name=str(pet or "Луми")
        forms={"Луми":("Луми","Луми"),"Луна":("Луну","Луне"),"Искра":("Искру","Искре"),"Пиксель":("Пикселя","Пикселю")}
        accusative,dative=forms.get(name,forms["Луми"])
        if language_state.language=="ru":
            button.setText(button.property("pet_action_template").format(pet=accusative,pet_dative=dative))
        else:
            localized=tr(name) if name in forms else name
            button.setText(message(button.property("pet_action_template"),pet=localized,pet_dative=localized))

    def _refresh_pet_action_labels(self,pet):
        active=[]
        for button in self._pet_action_buttons:
            try:self._set_pet_action_label(button,pet);active.append(button)
            except RuntimeError:pass
        self._pet_action_buttons=active

    def _update_profile_name(self):
        if not hasattr(self,"profile_label"):return
        full=getattr(self,"_profile_full_label",self.profile_label.text())
        self.profile_label.setText(QFontMetrics(self.profile_label.font()).elidedText(full,Qt.TextElideMode.ElideRight,max(20,self.profile_label.width()-4)))
        self.profile_label.setToolTip(full)

    def _refresh_topic_navigation(self):
        if not hasattr(self,"nav"):return
        for (subject,topic),widgets in getattr(self,"_topic_nav_widgets",{}).items():
            mastery=self._topic_mastery(subject,topic)
            row=self.db.conn.execute("SELECT completed FROM progress WHERE subject=? AND topic=?",(subject,topic)).fetchone()
            done=bool(row and row["completed"])
            widgets["name"].setText(QFontMetrics(widgets["name"].font()).elidedText(topic_title(subject,topic),Qt.TextElideMode.ElideRight,max(35,widgets["name"].width()-4)))
            widgets["count"].setText(message("{total} доступных · освоено {count} из {total} · {percent}%",
                total=mastery["total"], count=mastery["mastered"], percent=mastery["percent"]))
            widgets["bar"].setValue(mastery["percent"])
            widgets["item"].setToolTip(0, topic_title(subject,topic)+"\n"+tr("Тема завершена" if done else "Освоение")+" · "+
                message("{count}/{total} уникальных заданий · {percent}%",count=mastery["mastered"],total=mastery["total"],percent=mastery["percent"]))

    def _animate_reward(self):
        effect=QGraphicsOpacityEffect(self.profile_badge); self.profile_badge.setGraphicsEffect(effect); effect.setOpacity(.35)
        animation=QPropertyAnimation(effect,b"opacity",self); animation.setDuration(420); animation.setStartValue(.35); animation.setEndValue(1.0)
        self._reward_animation=animation; animation.start()

    def refresh_notes_label(self):
        for index in range(self.nav.topLevelItemCount()):
            item=self.nav.topLevelItem(index)
            value=item.data(0,Qt.ItemDataRole.UserRole)
            if value and value[0]=="notes":
                item.setText(0,message("Конспекты ({count})",count=self.db.conn.execute("SELECT COUNT(*) FROM notes").fetchone()[0]))
                break

    def resizeEvent(self,event):
        if not hasattr(self,"sidebar"):
            super().resizeEvent(event);return
        width=event.size().width(); compact=width<940; old_sidebar_width=self.sidebar.width();sidebar_width=64 if compact else max(205,min(250,int(width*.19))); self.sidebar.setFixedWidth(sidebar_width)
        self._set_compact_navigation(compact)
        if hasattr(self,"ai_panel"):
            preferred_ai_width=max(280,min(380,round(width*.24)))
            content_width=width-sidebar_width-preferred_ai_width-24
            show_ai=(self._ai_closing_animation or self.preferences.get("ai_panel_open",True)) and (content_width>=740 or getattr(self,"_ai_force_open",False) or self._ai_closing_animation)
            self.ai_panel.setVisible(show_ai and (not self._ai_collapsed or self._ai_closing_animation))
            self.ai_toggle.setToolTip("Свернуть ИИ-помощника" if self.ai_panel.isVisible() else "Открыть ИИ-помощника")
            if not self.ai_toggle.isVisible(): self.ai_panel.setMinimumWidth(250 if width<1250 else 290)
        if hasattr(self,"lab_subtitle"):
            self.lab_subtitle.setVisible(width>=820)
        lab_page=self.pages.get("lab") if hasattr(self,"pages") else None
        if lab_page:
            workspace=lab_page.widget().findChild(MathLabWidget)
            if workspace: workspace.adapt_to_width(width-sidebar_width-56)
        if hasattr(self,"home_grid") and self.stack.currentWidget()==self.pages.get("home") and getattr(self,"home_columns",None)!=(4 if width>=1180 else 2): self.refresh_home()
        if hasattr(self,"home_tools"):
            available=width-sidebar_width-(self.ai_panel.width() if hasattr(self,"ai_panel") and self.ai_panel.isVisible() else 0)
            self.home_tools.setDirection(QBoxLayout.Direction.LeftToRight if available>=700 else QBoxLayout.Direction.TopToBottom)
        if hasattr(self,"stats_content") and self.stack.currentWidget()==self.pages.get("stats") and getattr(self,"stats_columns",None)!=(4 if width>=1180 else 2): self.refresh_stats()
        super().resizeEvent(event)
        self._update_profile_name()
        if old_sidebar_width!=sidebar_width:QTimer.singleShot(0,self._refresh_topic_navigation)
        if self._shutdown_overlay is not None:self._shutdown_overlay.setGeometry(self.centralWidget().rect())
        self._schedule_window_state_save()
        QTimer.singleShot(0,self._size_workspace_columns)

    def _set_compact_navigation(self,compact):
        if getattr(self,"_compact_navigation",None)==compact:return
        self._compact_navigation=compact
        self.nav.setToolTip("Наведите курсор на значок, чтобы увидеть название")
        self.nav.setIndentation(3 if compact else 10)
        for index in range(self.nav.topLevelItemCount()):
            item=self.nav.topLevelItem(index)
            self._update_nav_item(item,compact)
        for widget in (self.quick_label,self.profile_label,self.profile_status,self.profile_progress,self.profile_button):widget.setVisible(not compact)
        for row in getattr(self,"_topic_nav_widgets",{}).values():
            row["name"].setVisible(not compact);row["count"].setVisible(not compact);row["bar"].setVisible(not compact)
            row["wrapper"].setMinimumHeight(22 if compact else 40)
        self.settings_button.setText("" if compact else tr("Настройки"))
        if compact:self.settings_button.setFixedWidth(42)
        else:self.settings_button.setMaximumWidth(16777215)
        _bind_ui_message(self.settings_button, "Настройки", setter='setToolTip')
        self.profile_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)

    def _update_nav_item(self,item,compact):
        data=item.data(0,Qt.ItemDataRole.UserRole)
        if data and data[0]=="topic":
            for row in getattr(self,"_topic_nav_widgets",{}).values():
                if row["item"] is item:
                    row["name"].setVisible(not compact);row["count"].setVisible(not compact);row["bar"].setVisible(not compact)
                    row["wrapper"].setMinimumHeight(22 if compact else 40)
                    break
            return
        original=item.data(0,Qt.ItemDataRole.UserRole+1)
        if original is None:
            original=item.text(0); item.setData(0,Qt.ItemDataRole.UserRole+1,original)
        data=item.data(0,Qt.ItemDataRole.UserRole)
        label=tr(data[1]) if data and data[0]=="subject" else tr(original)
        if data and data[0]=="subject" and "." in original:
            label=original.split(".",1)[0]+".  "+label
        item.setToolTip(0,label); item.setText(0,"" if compact else label)
        is_heading=item.data(0,Qt.ItemDataRole.UserRole) is None
        if is_heading:item.setHidden(compact)
        for child_index in range(item.childCount()):self._update_nav_item(item.child(child_index),compact)

    def toggle_ai_panel(self):
        if self.ai_panel.isVisible():
            self._ai_collapsed=True; self._ai_force_open=False; self.preferences["ai_panel_open"]=False
            from core.preferences import save_preferences
            save_preferences(self.db,self.preferences)
            self._animate_ai_panel(opening=False)
        else:
            self._ai_collapsed=False; self._ai_force_open=True; self.preferences["ai_panel_open"]=True
            from core.preferences import save_preferences
            save_preferences(self.db,self.preferences)
            self.ai_panel.show(); self.ai_toggle.setToolTip("Свернуть ИИ-помощника")
            self._size_workspace_columns()
            self._animate_ai_panel(opening=True)

    def _animate_ai_panel(self, opening):
        self._ai_closing_animation=not opening
        if not self.preferences.get("transition_animations",True):
            if not opening:self._ai_closing_animation=False; self.ai_panel.hide(); self._size_workspace_columns()
            return
        previous=getattr(self,"_ai_panel_animation",None)
        if previous:
            previous.stop(); previous.deleteLater(); self._ai_panel_animation=None
        effect=QGraphicsOpacityEffect(self.ai_panel); self.ai_panel.setGraphicsEffect(effect)
        effect.setOpacity(0.0 if opening else 1.0)
        animation=QPropertyAnimation(effect,b"opacity",self); animation.setDuration(150)
        animation.setStartValue(0.0 if opening else 1.0); animation.setEndValue(1.0 if opening else 0.0)
        def finished():
            self._ai_closing_animation=False
            self.ai_panel.setGraphicsEffect(None)
            if not opening:
                self.ai_panel.hide(); self._size_workspace_columns()
            if getattr(self,"_ai_panel_animation",None) is animation:self._ai_panel_animation=None
            animation.deleteLater()
        animation.finished.connect(finished); self._ai_panel_animation=animation; animation.start()

    def _size_workspace_columns(self):
        if not hasattr(self,"ai_panel") or not self.columns.isVisible():return
        width=max(0,self.columns.width()); sidebar=self.sidebar.width()
        if self.ai_panel.isVisible():
            if self._workspace_sizes_user:
                base=max(1,self._workspace_saved_sizes[1]+self._workspace_saved_sizes[2])
                ai_width=max(250,min(560,round(max(0,width-sidebar)*self._workspace_saved_sizes[2]/base)))
            else:ai_width=max(280,min(380,round(width*.24)))
            self.columns.setSizes([sidebar,max(0,width-sidebar-ai_width),ai_width])
        else:
            self.columns.setSizes([sidebar,max(0,width-sidebar),0])

    def _quick_chat(self,action):
        subject,topic=self.current if self.current else ("Высшая математика",None)
        context=(f"теме «{topic}» из дисциплины «{subject}»" if topic else f"дисциплине «{subject}»")
        templates={
            "simpler":f"Объясни проще материал урока по {context}. Опирайся на определения и примеры этого урока.",
            "example":f"Дай подробный пример с пошаговым решением по {context}.",
            "solve":f"Помоги решить задачу по {context}. Условие задачи: ",
            "hint":f"Дай одну небольшую подсказку по {context}, не раскрывая полный ответ.",
        }
        self.ai_chat.topic=topic; self.ai_chat.input.setPlainText(templates[action]); self.ai_chat.input.setFocus()
        cursor=self.ai_chat.input.textCursor(); cursor.movePosition(QTextCursor.MoveOperation.End); self.ai_chat.input.setTextCursor(cursor)

    def _open_searched_topic(self):
        query=self.topic_search.text().strip().casefold()
        if not query:return
        matches=[(subject["name"],topic) for subject in SUBJECTS for topic in subject["topics"]
                 if query in topic.casefold() or query in topic_title(subject["name"],topic).casefold()]
        if matches:
            self.topic_search.clear(); self.show_topic(*matches[0])

    def _set_search_language(self):
        names=[topic_title(subject["name"],topic) for subject in SUBJECTS for topic in subject["topics"]]
        completer=QCompleter(names,self)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        old=getattr(self,"_topic_completer",None)
        self._topic_completer=completer
        self.topic_search.setCompleter(completer)
        if old:old.deleteLater()

    def open_pet(self):
        self.ai_chat.topic=self.current[1] if self.current else None
        self._ai_collapsed=False; self._ai_force_open=True; self.preferences["ai_panel_open"]=True
        from core.preferences import save_preferences
        save_preferences(self.db,self.preferences); self.ai_panel.show(); self.ai_toggle.setToolTip("Свернуть ИИ-помощника")
        QTimer.singleShot(0,self._size_workspace_columns)
        self.ai_chat.input.setFocus()

    def navigate(self,item):
        value=item.data(0,Qt.ItemDataRole.UserRole)
        if not value:return
        if self._active_exam_workspace() is not None:
            previous_item=self._active_nav_item
            if previous_item is not None:
                self.nav.blockSignals(True)
                self.nav.setCurrentItem(previous_item)
                self.nav.blockSignals(False)
            self._warn_active_exam()
            return
        key,arg=value
        previous=self._nav_icons_by_id.get(id(self._active_nav_item)) if self._active_nav_item is not None else None
        if previous and previous[0] is not item:
            nav_item,icon_name=previous; nav_item.setIcon(0,icon(icon_name,16 if nav_item.parent() is not None else 19,"#778397" if nav_item.parent() is not None else "#a8b2c3"))
        selected=self._nav_icons_by_id.get(id(item))
        if selected:item.setIcon(0,icon(selected[1],16 if item.parent() is not None else 19,"#00dce9"))
        self._active_nav_item=item
        if key in self.page_factories:
            self._open_named_page(key)
        elif key=="subject": self.show_subject(arg)
        elif key=="topic": self.show_topic(*arg)
        elif key=="mistakes": self.show_mistakes()

    def _active_exam_workspace(self):
        for exam in self.exam_pages.values():
            session=exam.session_widget
            if session is not None and session.session.get("status")=="in_progress":
                return exam
        return None

    def _warn_active_exam(self):
        QMessageBox.information(
            self,tr("Завершите экзамен"),
            tr("Чтобы перейти в другой раздел, завершите текущий экзамен. Ваши ответы сохраняются."),
        )

    def _allow_exam_navigation(self,target):
        exam=self._active_exam_workspace()
        if exam is None:return True
        current=self.stack.currentWidget()
        if current is not None and current.isAncestorOf(exam) and target is current:return True
        self._warn_active_exam()
        return False

    def home(self): self._open_named_page("home")

    def show_profile(self):
        self._open_named_page("profile")

    def settings_page(self):
        page,layout=self.page_shell("")
        self.settings_workspace=SettingsPage(self.db,self.sound_manager,online_client=self.online_client)
        self.settings_workspace.preferencesChanged.connect(self.apply_ui_preferences)
        self.settings_workspace.preferencesChanged.connect(lambda _: self._request_online_sync())
        layout.addWidget(self.settings_workspace); layout.addStretch(1); return page

    def _request_online_sync(self):
        if self._shutdown_requested:return
        if getattr(self.online_client,"offline_mode",False):return
        if not self.online_client.has_session():
            self.online_sync_timer.stop();return
        self.online_sync_timer.start()
        if self.online_sync_worker is not None and self.online_sync_worker.isRunning():return
        self._last_online_sync_request=time.monotonic()
        self.online_sync_worker=OnlineSyncWorker(self.online_client,self)
        self.online_sync_worker.finishedSync.connect(self._online_sync_finished)
        self.online_sync_worker.failedSync.connect(self._online_sync_failed)
        self.online_sync_worker.finished.connect(self._online_sync_thread_finished)
        self.online_sync_worker.start()

    def _online_sync_thread_finished(self):
        worker=self.sender()
        if worker is self.online_sync_worker:self.online_sync_worker=None
        if worker is not None:worker.deleteLater()

    def _notification_owner(self):
        return self.db.get_json_setting("online:active_user_id") or "local"

    def _refresh_notification_button(self):
        owner=self._notification_owner()
        if getattr(self,"_notification_display_owner",owner)!=owner and getattr(self,"_notification_toast",None):
            self._dismiss_notification_toast(self._notification_toast)
        self._notification_display_owner=owner
        unread=sum(not row.get("read_at") for row in desktop_notifications.items(self.db,owner))
        self.notification_button.setText(str(unread) if unread else "")
        self.notification_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        bind_message(self.notification_button,"Уведомления · непрочитанных: {count}",setter="setToolTip",count=unread)

    def _notify_earned_achievements(self, awards):
        for award in awards:
            if not isinstance(award,dict) or not award.get("id"):continue
            self._notify({"id":f"achievement:{award['id']}","title":"Получено достижение!",
                          "body":f"Вы получили достижение «{award.get('name','Достижение')}».",
                          "icon":"award","created_at":award.get("earned_at")})

    def _notify(self, notification):
        if desktop_notifications.add(self.db,self._notification_owner(),notification):
            self._refresh_notification_button()
            if self.preferences.get("notifications_enabled",False):
                key=str(notification.get("id") or "")
                if key.startswith("achievement:"):self.sound_manager.play("achievement")
                elif not key.startswith(("xp:","level:")):self.sound_manager.play("notification")
            self._show_notification_toast(notification)

    def _show_notification_toast(self, notification):
        title,body=self._notification_display(notification)
        if self.preferences.get("notifications_enabled",True):
            if not self.isVisible():
                if (self.tray_icon and self.tray_icon.isVisible() and
                        self.preferences.get("background_notifications",True)):
                    self.tray_icon.showMessage(title[:120],body[:500],QSystemTrayIcon.MessageIcon.Information,4500)
                return
            if getattr(self,"_notification_toast",None):self._dismiss_notification_toast(self._notification_toast)
            achievement=str(notification.get("id") or "").startswith("achievement:")
            toast=QFrame(self.centralWidget());toast.setObjectName("NotificationToast")
            light=getattr(self,"_effective_theme","dark")=="light"
            background=("#fff6e8" if achievement else "#fffdf9") if light else ("#30281b" if achievement else "#102536")
            foreground="#17242d" if light else "#eaf5fb"
            border="#d39a43" if achievement else "#18aab3"
            toast.setStyleSheet(f"QFrame#NotificationToast{{border:1px solid {border};border-radius:12px;background:{background}}}")
            row=QHBoxLayout(toast);row.setContentsMargins(13,11,13,11);row.setSpacing(10)
            symbol=QLabel();symbol.setPixmap(icon("award" if achievement else notification.get("icon") or "bell",26,border).pixmap(26,26));row.addWidget(symbol,0,Qt.AlignmentFlag.AlignTop)
            words=QVBoxLayout();words.setSpacing(3)
            heading=QLabel(title);heading.setWordWrap(True);heading.setStyleSheet(f"color:{foreground};font-weight:800")
            detail=QLabel(body);detail.setWordWrap(True);detail.setStyleSheet(f"color:{foreground}")
            words.addWidget(heading);words.addWidget(detail);row.addLayout(words,1)
            toast.setFixedWidth(min(350,max(250,self.width()//3)));toast.adjustSize()
            destination=QPoint(max(0,self.centralWidget().width()-toast.width()-18),48)
            toast.move(destination+QPoint(0,-12))
            fade_effect=QGraphicsOpacityEffect(toast);toast.setGraphicsEffect(fade_effect)
            animation=QParallelAnimationGroup(toast)
            fade=QPropertyAnimation(fade_effect,b"opacity",animation);fade.setDuration(260);fade.setStartValue(0.0);fade.setEndValue(1.0);fade.setEasingCurve(QEasingCurve.Type.OutCubic)
            slide=QPropertyAnimation(toast,b"pos",animation);slide.setDuration(260);slide.setStartValue(toast.pos());slide.setEndValue(destination);slide.setEasingCurve(QEasingCurve.Type.OutCubic)
            animation.addAnimation(fade);animation.addAnimation(slide)
            toast._notification_fade=animation;self._notification_toast=toast;toast.show();toast.raise_()
            if achievement and not self.preferences.get("reward_animations",False):
                fade_effect.setOpacity(1.0);toast.move(destination)
            else:animation.start()
            QTimer.singleShot(4500,lambda item=toast:self._dismiss_notification_toast(item))

    def _dismiss_notification_toast(self,toast):
        if getattr(self,"_notification_toast",None) is toast:self._notification_toast=None
        try:toast.deleteLater()
        except RuntimeError:pass

    def _mark_notification_read(self, notification_id=None):
        desktop_notifications.mark_read(self.db,self._notification_owner(),notification_id)
        self._refresh_notification_button();self._request_online_sync()

    def _populate_notification_menu(self):
        menu=self.notification_menu;menu.clear()
        rows=desktop_notifications.items(self.db,self._notification_owner())
        if any(not item.get("read_at") for item in rows):
            menu.addAction(tr("✓ Прочитать все"),lambda _=False:self._mark_notification_read())
            menu.addSeparator()
        if not rows:menu.addAction(tr("Уведомлений пока нет")).setEnabled(False)
        for item in rows[:30]:
            title,body=self._notification_display(item)
            text=f"{'● ' if not item.get('read_at') else ''}{title}\n{body[:130]}\n{format_ru_datetime(item.get('created_at'))}"
            action=menu.addAction(text,lambda checked=False,key=item.get("id"):self._mark_notification_read(key))
            action.setIcon(icon(item.get("icon") or "bell",16))

    @staticmethod
    def _notification_display(item):
        title=str(item.get("title") or "Уведомление")
        body=str(item.get("body") or "")
        key=str(item.get("id") or "")
        if not key.startswith(("xp:","level:","achievement:","activity:")):
            return title,body
        for pattern,template,field in (
            (r"Награда: (\d+) XP\.","Награда: {xp} XP","xp"),
            (r"Вы достигли уровня (\d+)\.","Вы достигли уровня {level}.","level"),
            (r"Результат: ([\d.]+)%\.","Результат: {score}%.","score"),
            (r"Получено (\d+) XP\.","Получено {xp} XP.","xp"),
            (r"Вы получили достижение «(.+)»\.","Вы получили достижение «{name}».","name"),
        ):
            match=re.fullmatch(pattern,body)
            if match:
                return tr(title),message(template,**{field:tr(match[1]) if field=="name" else match[1]})
        return tr(title),tr(body)

    def _online_sync_finished(self,result):
        owner=self._notification_owner()
        incoming=desktop_notifications.merge_server(self.db,owner,result.get("notifications",[]))
        if incoming and self.preferences.get("notifications_enabled",False):
            self.sound_manager.play("notification")
        for notification in incoming:
            self._show_notification_toast(notification)
        cloud=result.get("cloud") or {}
        for award in cloud.get("achievements",[]):
            if isinstance(award,dict) and award.get("id"):
                self._notify({"id":f"achievement:{award['id']}","title":"Получено достижение!",
                    "body":f"Вы получили достижение «{award.get('name','Новое достижение')}».",
                    "icon":"award","created_at":award.get("earned_at")})
        for event in cloud.get("activities",[]):
            if not isinstance(event,dict):continue
            payload=event.get("payload") or {};kind=event.get("type")
            if not isinstance(payload,dict) or not event.get("id"):continue
            if kind=="progress" and payload.get("completed") is True and payload.get("verification")=="server_checked":
                title,body="Тема изучена!", "Успешное завершение темы подтверждено сервером."
            elif kind=="exam" and payload.get("verification")=="server_checked":
                title,body="Экзамен завершён!",f"Результат: {payload.get('score',0)}%."
            elif kind=="attempt" and payload.get("verification")=="server_checked" and payload.get("xp_approved",0)>0:
                title,body="Верный ответ!",f"Получено {payload['xp_approved']} XP."
            else:continue
            self._notify({"id":f"activity:{event['id']}","title":title,"body":body,
                          "icon":"bell","created_at":event.get("occurred_at")})
        self._refresh_notification_button()
        if result.get("catalog") is not None:self._refresh_catalog_views()
        online=result.get("status") in {"online","consent_required"}
        self.db.set_json_setting("online:connection_state","online" if online else "offline")
        self.db.set_json_setting("online:catalog_state","current" if result.get("catalog") is not None else "unavailable")
        if online:
            stamp=datetime.now(timezone.utc).isoformat(timespec="seconds")
            self.db.set_json_setting("online:last_sync_at",stamp)
            if result.get("catalog") is not None:
                self.db.set_json_setting("online:last_catalog_sync_at",stamp)
        if hasattr(self,"profile_account_panel"):
            self.profile_account_panel.refresh()
            if result.get("status")=="consent_required":
                self.profile_account_panel.sync_status.setText("Подтвердите связывание локальных данных в профиле, чтобы включить синхронизацию.")
        if result.get("status") == "online" and self.preferences != load_preferences(self.db):
            self.apply_ui_preferences()
            if hasattr(self, "settings_workspace"):
                self.settings_workspace.reload_preferences()
        if result.get("new_achievements") and self.preferences["notifications_enabled"]:
            self.statusBar().showMessage("Получено достижение. Подробнее в профиле LrnMath.", 6500)
        if result.get("status") == "online" and (result.get("more_activity") or result.get("pending") and result.get("synced")):
            QTimer.singleShot(1200, self._request_online_sync)
        self.refresh_chrome()
        self.refresh_home()
        current=self.stack.currentWidget()
        if current is self.pages.get("stats"):self.refresh_stats()
        elif current is self.pages.get("profile"):self.refresh_profile_page()
        elif current is self.pages.get("notes") and hasattr(self,"notes_refresh"):
            self.notes_refresh();self.refresh_notes_label()
        if self.current and self.current[1]:self._refresh_topic_gate(*self.current)
        elif self.current and current is self.subject_pages.get(self.current[0]):self.show_subject(self.current[0])

    def _refresh_catalog_views(self):
        for (subject,topic),(tabs,lazy_tabs) in list(self.topic_tabs.items()):
            pool=mixed_practice_questions(self.catalog.questions_for_topic(subject,topic))
            controls=getattr(self,"topic_completion_controls",{}).get((subject,topic))
            if controls:
                self.topic_completion_controls[(subject,topic)]=(controls[0],controls[1],controls[2],bool(pool))
                self._refresh_topic_gate(subject,topic)
            self.db.set_json_setting(f"topic_question_total:{stable_id(subject)}:{stable_id(topic)}",len({q.id for q in pool}))
            state=next((item for item in lazy_tabs.values() if item["label"]=="Практика" and item["loaded"]),None)
            if state:
                old=state["layout"].itemAt(0).widget() if state["layout"].count() else None
                session=old if isinstance(old,AssessmentSessionWidget) else getattr(old,"practice_session",None)
                if session:session.source_questions=pool
                else:
                    if old:state["layout"].removeWidget(old);old.hide();old.deleteLater()
                    state["layout"].addWidget(self.practice_workspace(subject,topic))
            memory=next((item for item in lazy_tabs.values() if item["label"]=="Запоминание" and item["loaded"]),None)
            if memory:
                old_memory=memory["layout"].itemAt(0).widget() if memory["layout"].count() else None
                index=getattr(getattr(old_memory,"memory_state",None),"get",lambda *_:0)("index",0) if old_memory else 0
                if old_memory:memory["layout"].removeWidget(old_memory);old_memory.hide();old_memory.deleteLater()
                lesson=self.lesson_loader.load(subject,topic,self.preferences.get("language","ru"))
                memory["layout"].addWidget(self._memory_widget(subject,topic,lesson,index))
        for exam in self.exam_pages.values():exam.refresh_gate()

    def _online_sync_failed(self,message):
        self.db.set_json_setting("online:connection_state","offline")
        self.db.set_json_setting("online:catalog_state","unavailable")
        self.statusBar().showMessage("Нет подключения — локальные уроки и прогресс доступны офлайн.",6500)
        if hasattr(self,"profile_account_panel"):
            self.profile_account_panel._failed(message)

    def event(self,event):
        if event.type()==QEvent.Type.WindowActivate and getattr(self,"online_sync_timer",None):
            if time.monotonic()-self._last_online_sync_request>=10:
                QTimer.singleShot(0,self._request_online_sync)
        return super().event(event)

    def expert_page(self):
        page,layout=self.page_shell("")
        self.expert_workspace=ExpertEvaluationWidget(self.db,SUBJECTS)
        layout.addWidget(self.expert_workspace); layout.addStretch(1); return page

    def _system_uses_dark_theme(self):
        app=QApplication.instance()
        if not app:return True
        scheme=app.styleHints().colorScheme()
        if scheme==Qt.ColorScheme.Dark:return True
        if scheme==Qt.ColorScheme.Light:return False
        return app.palette().color(QPalette.ColorRole.Window).lightness()<128

    def apply_ui_preferences(self,*_):
        previous_language=getattr(self,"_display_language",None)
        self.preferences=load_preferences(self.db)
        self._display_language=self.preferences["language"]
        language_state.set_language(self._display_language)
        self.setWindowTitle(tr("LrnMath — высшая математика"))
        self._update_tray_sound_action()
        effective=resolve_theme(self.preferences["theme"],system_dark=self._system_uses_dark_theme())
        self._effective_theme=effective
        if hasattr(self,"notification_button"):
            self.notification_button.setIcon(icon("bell",20,"#52627a" if effective=="light" else "#a8b2c3"))
        app=QApplication.instance()
        if app:
            app.setProperty("_lrnmath_theme",effective)
            app.setStyleSheet(build_stylesheet(effective,self.preferences["scale"],self.preferences["text_size"]))
        self._apply_widget_preferences(self)
        self.page_loading.set_theme(effective)
        for game in self.findChildren(FibonacciGame):
            if not game._animating:game.render()
        retranslate_widgets(self,self.preferences["language"])
        self._translate_navigation()
        if previous_language is not None and previous_language!=self._display_language and hasattr(self,"home_grid"):
            self._set_search_language()
            self._refresh_topic_navigation()
            self.refresh_chrome()
            self.refresh_home()
            if hasattr(self,"stats_content"):
                self.refresh_stats()
            self.refresh_notes_label()
        for subject,topic in list(getattr(self,"topic_progress_widgets",{})):
            self._refresh_topic_gate(subject,topic)
        if previous_language is not None and previous_language!=self._display_language:
            for (subject,topic),(_,states) in list(getattr(self,"topic_tabs",{}).items()):
                theory=next((state for state in states.values() if state["label"]=="Теория" and state["loaded"]),None)
                if theory is None or not theory["layout"].count():continue
                old=theory["layout"].itemAt(0).widget()
                scroll_position=old.verticalScrollBar().value() if isinstance(old,QScrollArea) else 0
                replacement=self._page_scroll(self._theory_widget(subject,topic,self._topic_lesson(subject,topic)))
                self._apply_page_preferences(replacement)
                theory["layout"].replaceWidget(old,replacement)
                old.hide();old.deleteLater()
                if isinstance(replacement,QScrollArea):
                    QTimer.singleShot(0,lambda widget=replacement,value=scroll_position:widget.verticalScrollBar().setValue(value))
        for panel in self.findChildren(_VideoLessonPanel):
            panel.set_language(self.preferences["language"])
        self._apply_plot_palette(effective)

    def _translate_navigation(self):
        code=self.preferences["language"]
        names={"home":"Главная панель","stats":"ИИ-аналитика и ошибки","expert":"Экспертная оценка",
               "fib":"Фибоначчи и Игра 2584","lab":"LrnMath GRAPH (2D/3D)",
               "notes":"Конспекты","mistakes":"Работа над ошибками"}
        for index in range(self.nav.topLevelItemCount()):
            item=self.nav.topLevelItem(index)
            value=item.data(0,Qt.ItemDataRole.UserRole)
            if value and value[0]=="subject":
                original=item.data(0,Qt.ItemDataRole.UserRole+1) or item.text(0)
                compact=self.sidebar.width()<100
                label=tr(value[1])
                if "." in original:label=original.split(".",1)[0]+".  "+label
                item.setText(0,"" if compact else label);item.setToolTip(0,label)
            elif value and value[0] in names:
                label=tr(names[value[0]],code)
                if value[0]=="notes":
                    count=self.db.conn.execute("SELECT COUNT(*) FROM notes").fetchone()[0]
                    label=f"{label} ({count})"
                item.setText(0,label)
            elif item.text(0) in {"РАЗДЕЛЫ ВЫСШЕЙ МАТЕМАТИКИ",tr("РАЗДЕЛЫ ВЫСШЕЙ МАТЕМАТИКИ","kk"),tr("РАЗДЕЛЫ ВЫСШЕЙ МАТЕМАТИКИ","en")}:
                item.setText(0,tr("РАЗДЕЛЫ ВЫСШЕЙ МАТЕМАТИКИ",code))

    def _apply_widget_preferences(self,root):
        effective=getattr(self,"_effective_theme","dark")
        for widget in [root,*root.findChildren(QWidget)]:
            base=widget.property("_lrnmath_style_source")
            if base is None:
                base=widget.styleSheet(); widget.setProperty("_lrnmath_style_source",base)
            if base: widget.setStyleSheet(adapt_inline_stylesheet(base,effective,self.preferences["scale"]))
            if isinstance(widget,QFrame) and widget.objectName() in {"Card","Hero","ChatAssistant","ChatUser"} and not widget.property("_lrnmath_shadow_applied"):
                shadow=QGraphicsDropShadowEffect(widget); shadow.setBlurRadius(18); shadow.setOffset(0,3)
                shadow.setColor(QColor(0,0,0,48)); widget.setGraphicsEffect(shadow)
                widget.setProperty("_lrnmath_shadow_applied",True)

    def _apply_page_preferences(self,root):
        if root is None:return
        self._apply_widget_preferences(root)
        retranslate_widgets(root,self.preferences["language"])
        self._apply_plot_palette(getattr(self,"_effective_theme","dark"),root)

    def _apply_plot_palette(self,theme,root=None):
        bg="#f4f6fa" if theme=="light" else "#11141c"
        fg="#273447" if theme=="light" else "#d5dbea"
        grid="#c7d1de" if theme=="light" else "#343b49"
        scope=root or self
        for child in [scope,*scope.findChildren(QWidget)]:
            if isinstance(child, FormulaWidget):
                child.set_formula_theme(theme)
            if isinstance(child, MathTextWidget):
                child.set_math_theme(theme)
            figure=getattr(child,"figure",None)
            if figure is None: continue
            figure.set_facecolor(bg)
            for axes in figure.axes:
                axes.set_facecolor(bg); axes.tick_params(colors=fg)
                axes.title.set_color(fg); axes.xaxis.label.set_color(fg); axes.yaxis.label.set_color(fg)
                if hasattr(axes,"zaxis"):
                    axes.zaxis.label.set_color(fg); axes.zaxis.set_tick_params(colors=fg)
                for spine in getattr(axes,"spines",{}).values(): spine.set_color("#aeb9c8" if theme=="light" else "#515a6b")
                for text in axes.texts:text.set_color(fg)
                for axis in (axes.xaxis,axes.yaxis,getattr(axes,"zaxis",None)):
                    if axis:
                        for line in axis.get_gridlines():line.set_color(grid)
                legend=axes.get_legend()
                if legend:
                    legend.get_frame().set_facecolor("#ffffff" if theme=="light" else "#171a24")
                    legend.get_frame().set_edgecolor("#c8d0dc" if theme=="light" else "#353b49")
                    for text in legend.get_texts():text.set_color(fg)
            if getattr(figure,"canvas",None): figure.canvas.draw_idle()

    def profile_page(self):
        page,layout=self.page_shell("Профиль","Ваш аккаунт, активность обучения и параметры питомца.")
        identity=QFrame();identity.setObjectName("Card");box=QVBoxLayout(identity);box.setContentsMargins(20,18,20,18);box.setSpacing(9)
        title=QLabel("АККАУНТ LrnMath");title.setObjectName("KpiCaption");box.addWidget(title)
        identity_row=QHBoxLayout();self.profile_avatar=QLabel();self.profile_avatar.setFixedSize(72,72);self.profile_avatar.setPixmap(icon("user",52,"#00dce9").pixmap(72,72));identity_row.addWidget(self.profile_avatar)
        self.profile_identity=QLabel();self.profile_identity.setStyleSheet("font-size:20px;font-weight:800;color:#00dce9");identity_row.addWidget(self.profile_identity);self.profile_role=QLabel();self.profile_role.setObjectName("Eyebrow");identity_row.addWidget(self.profile_role);identity_row.addStretch(1)
        self.profile_logout=QPushButton();self.profile_logout.setObjectName("Ghost");self.profile_logout.setIcon(icon("logout",19));_bind_ui_message(self.profile_logout, "Выйти из аккаунта", setter='setToolTip');_bind_ui_message(self.profile_logout, "Выйти из аккаунта", setter='setAccessibleName');self.profile_logout.clicked.connect(self._begin_logout);identity_row.addWidget(self.profile_logout);box.addLayout(identity_row)
        self.profile_email=QLabel();self.profile_email.setObjectName("Muted");self.profile_email.setWordWrap(True);box.addWidget(self.profile_email)
        self.profile_created=QLabel();self.profile_created.setObjectName("Muted");box.addWidget(self.profile_created)
        self.profile_education=QLabel();self.profile_education.setObjectName("Muted");box.addWidget(self.profile_education)
        self.profile_country=QLabel();self.profile_country.setObjectName("Muted");box.addWidget(self.profile_country)
        details_button=QPushButton("Изменить образование и страну");details_button.setObjectName("Ghost")
        details_button.clicked.connect(self._edit_profile_details);box.addWidget(details_button,0,Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(identity)

        self.profile_metrics=QGridLayout();self.profile_metrics.setSpacing(10);layout.addLayout(self.profile_metrics)

        activity=QFrame();activity.setObjectName("Card");act=QVBoxLayout(activity);act.setContentsMargins(20,18,20,18);act.setSpacing(9)
        activity_title=QLabel("МОЯ АКТИВНОСТЬ");activity_title.setObjectName("KpiCaption");act.addWidget(activity_title)
        self.profile_page_xp=QLabel();self.profile_page_xp.setWordWrap(True);self.profile_page_xp.setStyleSheet("font-size:19px;font-weight:750");act.addWidget(self.profile_page_xp)
        self.profile_page_progress=QProgressBar();self.profile_page_progress.setRange(0,100);act.addWidget(self.profile_page_progress)
        self.profile_activity=QLabel();self.profile_activity.setWordWrap(True);self.profile_activity.setObjectName("Muted");act.addWidget(self.profile_activity);layout.addWidget(activity)

        learning=QFrame();learning.setObjectName("Card");learning_box=QVBoxLayout(learning);learning_box.setContentsMargins(20,18,20,18);learning_box.addWidget(QLabel("ПРОГРЕСС ПО ДИСЦИПЛИНАМ"));self.profile_subject_progress=QVBoxLayout();learning_box.addLayout(self.profile_subject_progress);layout.addWidget(learning)

        awards=QFrame();awards.setObjectName("Card");awards_box=QVBoxLayout(awards);awards_box.setContentsMargins(20,18,20,18);awards_box.addWidget(QLabel("ДОСТИЖЕНИЯ"));self.profile_awards=QGridLayout();self.profile_awards.setSpacing(8);awards_box.addLayout(self.profile_awards);layout.addWidget(awards)

        pet=QFrame();pet.setObjectName("Card");pet_box=QVBoxLayout(pet);pet_box.setContentsMargins(20,18,20,18);pet_box.setSpacing(9)
        pet_title=QLabel("МОЙ ПОМОЩНИК");pet_title.setObjectName("KpiCaption");pet_box.addWidget(pet_title)
        self.profile_page_pet=QLabel();self.profile_page_pet.setStyleSheet("font-size:20px;font-weight:800;color:#00dce9");pet_box.addWidget(self.profile_page_pet)
        self.profile_pet_image=QLabel();self.profile_pet_image.setFixedSize(100,100);pet_box.addWidget(self.profile_pet_image)
        pet_note=QLabel("Уровень показан по общей шкале обучения: отдельного уровня питомца в текущих данных нет.");pet_note.setObjectName("Muted");pet_note.setWordWrap(True);pet_box.addWidget(pet_note)
        save_pet=QPushButton("Сменить помощника");save_pet.setObjectName("Accent");save_pet.clicked.connect(self.show_pet_picker);pet_box.addWidget(save_pet,0,Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(pet)
        layout.addStretch();self.refresh_profile_page();return page

    def _edit_profile_details(self):
        if not self.online_client.has_session():
            self.statusBar().showMessage("Для изменения профиля войдите в аккаунт.",5000);return
        account=self.db.get_json_setting("online:profile",{}) or {}
        dialog=ProfileDetailsDialog(self.online_client,account,self)
        if dialog.exec():self.refresh_profile_page()

    def _begin_logout(self):
        if getattr(self,"_logout_pending",False):return
        self._logout_pending=True
        self.online_sync_timer.stop()
        workers=[]
        if self.online_sync_worker is not None:workers.append(self.online_sync_worker)
        if getattr(self,"ai_chat",None) is not None and self.ai_chat.worker is not None:workers.append(self.ai_chat.worker)
        from ui.ai_practice import GeminiGenerationWorker
        from ui.online_practice import active_practice_requests
        from ui.exam_page import active_exam_requests
        workers.extend(self.findChildren(GeminiGenerationWorker))
        practice_workers=active_practice_requests()
        exam_workers=active_exam_requests()
        self._logout_workers=[worker for worker in workers if worker.isRunning()]
        for worker in self._logout_workers:worker.finished.connect(self._finish_logout)
        for worker in practice_workers:worker.finished.connect(self._finish_logout)
        for worker in practice_workers:worker.requestInterruption()
        for worker in exam_workers:worker.finished.connect(self._finish_logout)
        for worker in exam_workers:worker.cancel()
        for exam in self.exam_pages.values():exam.timer.stop()
        for session in self.findChildren(AssessmentSessionWidget):session.shutdown()
        if self._logout_workers or practice_workers or exam_workers:
            self.statusBar().showMessage("Завершаю фоновые запросы перед выходом…")
            return
        self._finish_logout()

    def _finish_logout(self):
        from ui.online_practice import active_practice_requests
        from ui.exam_page import active_exam_requests
        if any(worker.isRunning() for worker in active_practice_requests()):return
        if any(worker.isRunning() for worker in active_exam_requests()):return
        if any(worker.isRunning() for worker in getattr(self,"_logout_workers",[])):return
        if getattr(self,"_logout_emitted",False):return
        self._logout_emitted=True
        if self.tray_icon:self.tray_icon.hide()
        self.hide()
        self.logoutRequested.emit()

    def refresh_profile_page(self):
        if not hasattr(self,"profile_page_pet"): return
        profile=self.db.profile(); level=level_progress(profile["xp"])
        account=self.db.get_json_setting("online:profile",{}) or {}
        self.profile_identity.setText(account.get("username") or profile["name"] or "Локальный профиль")
        avatar_path=self.online_client.cached_avatar_path()
        avatar=QPixmap(str(avatar_path)) if avatar_path else QPixmap()
        self.profile_avatar.setPixmap(avatar.scaled(72,72,Qt.AspectRatioMode.KeepAspectRatioByExpanding,Qt.TransformationMode.SmoothTransformation) if not avatar.isNull() else icon("user",52,"#00dce9").pixmap(72,72))
        self.profile_email.setText(message("Email: {email}",email=account.get("email") or tr("не привязан")))
        self.profile_role.setText(tr("♛ Администратор" if account.get("role")=="admin" else "Студент"))
        created=account.get("created_at")
        self.profile_created.setText(message("Дата регистрации: {date}",date=format_ru_datetime(created,"не указана")))
        self.profile_education.setText(message("Образование: {value}",value=" — ".join(filter(None,(tr(account.get("education") or ""),account.get("study_course")))) or tr("не указано")))
        country_names=dict(country_choices(self.preferences.get("language","ru")))
        self.profile_country.setText(message("Страна: {value}",value=country_names.get(account.get("country_code")) or tr("не указана")))
        self.profile_page_pet.setText(message("{name} · уровень {level}",name=tr(profile["pet"]),level=level["level"]))
        self.profile_pet_image.setPixmap(pet_pixmap(profile['pet'],100))
        self.profile_page_xp.setText(message("Всего: {xp} XP · {current}/{total} на уровне · ещё {remaining} XP до следующего",xp=profile["xp"],current=level["xp_in_level"],total=level["level_xp"],remaining=level["xp_to_next"]))
        self.profile_page_progress.setValue(level["progress_percent"])
        summary = self.db.summary()
        all_mastery=[self._topic_mastery(item["name"],topic) for item in SUBJECTS for topic in item["topics"]]
        mastered_total=sum(item["mastered"] for item in all_mastery);available_total=sum(item["total"] for item in all_mastery)
        achievements = self.db.get_json_setting("online:verified_achievements", []) or []
        local_awards=[item for item in self.db.local_achievement_catalog() if item.get("earned_at")]
        achievement_count=len({str(item.get("id")) for item in achievements}|{item["id"] for item in local_awards})
        cloud_stats = self.db.get_json_setting("online:statistics", {}) or {}
        clear_layout(self.profile_metrics)
        exam_count=self.db.conn.execute("SELECT COUNT(*) FROM exams").fetchone()[0]
        metrics=[("ИЗУЧЕНО ТЕМ",summary["completed"],"подтверждено в профиле"),
                 ("ОСВОЕНО ЗАДАНИЙ",f"{mastered_total}/{available_total}",f"{round(mastered_total*100/available_total) if available_total else 0}% по уникальным ID"),
                 ("РЕШЕНО ЗАДАНИЙ",summary["attempts"],"попыток на устройстве"),
                 ("ДОСТИЖЕНИЯ",achievement_count,"получено"),
                 ("ЭКЗАМЕНЫ",exam_count,"на устройстве"),
                 ("СЕРИЯ ЗАНЯТИЙ",profile["streak"],"дней подряд")]
        columns=3 if self.stack.width()>1100 else 2
        for index,(title,value,caption) in enumerate(metrics):
            self.profile_metrics.addWidget(card(title,value,tr(caption)),index//columns,index%columns)
        clear_layout(self.profile_subject_progress)
        for subject in SUBJECTS:
            states=[self._topic_mastery(subject["name"],topic) for topic in subject["topics"]]
            total=sum(item["total"] for item in states);studied=sum(item["mastered"] for item in states)
            row=QHBoxLayout();name=QLabel(tr(subject["name"]));name.setWordWrap(True);bar=QProgressBar();bar.setRange(0,max(1,total));bar.setValue(studied);bar.setFormat(message("{count}/{total} заданий · {percent}%",count=studied,total=total,percent=round(studied*100/total) if total else 0));row.addWidget(name,1);row.addWidget(bar,1);self.profile_subject_progress.addLayout(row)
        clear_layout(self.profile_awards)
        award_data=self.db.get_json_setting("online:achievement_catalog",{}) or {}
        earned_by_id={str(item.get("id")):item for item in award_data.get("items",[]) if isinstance(item,dict)}
        catalog=self.db.local_achievement_catalog()
        for item in local_awards:earned_by_id[item["id"]]=item
        if not catalog:
            empty=QLabel("Достижений пока нет.");empty.setObjectName("Muted");empty.setWordWrap(True);self.profile_awards.addWidget(empty,0,0)
        for index,item in enumerate(catalog):
            earned=earned_by_id.get(str(item.get("id")))
            current=int(item.get("progress") or 0);target=max(1,int(item.get("target") or 1))
            button=QPushButton(f"{item.get('icon') or '✦'}  {tr(item.get('name') or 'Достижение')}\n"+(tr("Получено") if earned else message("{count} из {total} · {percent}%",count=current,total=target,percent=round(current/target*100))))
            button.setObjectName("Ghost");button.setMinimumHeight(68)
            detail="\n".join((tr(item.get("name") or "Достижение"),tr(item.get("description") or ""),message("Прогресс: {count} из {total}",count=current,total=target),message("Награда: {xp} XP",xp=int(item.get("xp_reward") or 0))))
            detail+="\n"+(message("Получено: {date}",date=format_ru_date(earned.get("earned_at"))) if earned else message("Осталось: {count} · в процессе",count=max(0,target-current)))
            button.clicked.connect(lambda _=False,text=detail:QMessageBox.information(self,_ui_tr("Достижение"),text))
            self.profile_awards.addWidget(button,index//2,index%2)
        confirmed = cloud_stats.get("verified_correct", "нет данных")
        self.profile_activity.setText(message("Попыток на устройстве: {attempts} · верных подтверждено: {correct} · завершено тем: {topics} · достижений: {awards}",attempts=summary["attempts"],correct=confirmed,topics=summary["completed"],awards=achievement_count))
        named = [award["name"] for award in achievements[:3] if award.get("name")]
        if named:
            self.profile_activity.setText(self.profile_activity.text()+"\n"+message("Недавние награды: {names}",names=", ".join(named)))
        exam=self.db.conn.execute("SELECT subject,correct,total FROM exams ORDER BY finished_at DESC LIMIT 1").fetchone()
        if exam:
            self.profile_activity.setText(self.profile_activity.text()+"\n"+message("Последний экзамен · {subject} · {correct} из {total}",subject=tr(exam["subject"]),correct=exam["correct"],total=exam["total"]))
    def show_pet_picker(self):
        from PySide6.QtWidgets import QButtonGroup
        picker=QDialog(self);_bind_ui_message(picker, "Выберите ИИ-компаньона", setter='setWindowTitle');picker.setMinimumWidth(420)
        layout=QVBoxLayout(picker);layout.addWidget(QLabel("Выберите помощника для обучения"))
        choices=QButtonGroup(picker);choices.setExclusive(True);grid=QGridLayout()
        for index,name in enumerate(("Луми","Луна","Искра","Пиксель")):
            button=QPushButton(name);button.setCheckable(True);button.setIcon(QIcon(pet_pixmap(name,56)));button.setIconSize(QSize(56,56));button.setMinimumHeight(78);button.setChecked(name==self.db.profile()["pet"]);choices.addButton(button);grid.addWidget(button,index//2,index%2)
        layout.addLayout(grid)
        save=QPushButton("Сохранить выбор");save.setObjectName("Accent");save.clicked.connect(picker.accept);layout.addWidget(save)
        if picker.exec()!=QDialog.DialogCode.Accepted or not choices.checkedButton():return
        name=choices.checkedButton().text()
        if name==self.db.profile()["pet"]:return
        self.db.update_pet(name)
        self.ai_chat.set_pet_name(name)
        self.refresh_chrome();self.refresh_profile_page();self._request_online_sync()
    def open_calculator(self):
        if self.calculator_window is None:
            self.calculator_window=ScientificCalculator(self)
        self.calculator_window.show()
        self.calculator_window.raise_()
        self.calculator_window.activateWindow()

    def formula_page(self):
        return FormulaReference(self.db,SUBJECTS,self.lesson_loader)

    def learning_plan_page(self):
        page,layout=self.page_shell(tr("Мой учебный план"))
        recommendation=None
        for subject in SUBJECTS:
            for topic in subject["topics"]:
                if not self._topic_mastery(subject["name"],topic)["completed"]:
                    recommendation=(subject["name"],topic)
                    break
            if recommendation:break
        if recommendation:
            subject,topic=recommendation
            recommended=bind_message(QPushButton(),"Следующий урок: {topic}",
                                     topic=lambda:topic_title(subject,topic))
            recommended.setObjectName("Accent")
            recommended.clicked.connect(lambda:self.show_topic(subject,topic))
            layout.addWidget(recommended)
        for subject in SUBJECTS:
            box=QFrame();box.setObjectName("Card");body=QVBoxLayout(box)
            heading=QLabel(tr(subject["name"]));heading.setObjectName("KpiCaption")
            body.addWidget(heading)
            for topic in subject["topics"]:
                progress=self._topic_mastery(subject["name"],topic)
                row=QPushButton(f"{topic_title(subject['name'],topic)} · {progress['percent']}%")
                row.clicked.connect(lambda _=False,s=subject["name"],t=topic:self.show_topic(s,t))
                body.addWidget(row)
            layout.addWidget(box)
        layout.addStretch()
        return page

    def home_page(self):
        page,lay=self.page_shell("")
        hero=QFrame(); hero.setObjectName("Hero"); hl=QVBoxLayout(hero); hl.setContentsMargins(22,20,22,19); hl.setSpacing(9)
        eyebrow=bind_message(QLabel(),"ПЕРСОНАЛЬНОЕ ОБУЧЕНИЕ"); eyebrow.setObjectName("Eyebrow"); hl.addWidget(eyebrow)
        self.home_welcome=QLabel(); self.home_welcome.setObjectName("Title");hl.addWidget(self.home_welcome)
        actions=QHBoxLayout()
        start=bind_message(QPushButton(),"Начать обучение");start.setObjectName("Gradient")
        start.clicked.connect(self.continue_learning);actions.addWidget(start)
        plan=bind_message(QPushButton(),"Мой учебный план");plan.clicked.connect(lambda:self._open_named_page("plan"));actions.addWidget(plan)
        actions.addStretch();hl.addLayout(actions);lay.addWidget(hero)
        self.home_grid=QGridLayout(); self.home_grid.setSpacing(10); lay.addLayout(self.home_grid)
        continue_card=QFrame();continue_card.setObjectName("Card");continue_layout=QVBoxLayout(continue_card)
        continue_layout.addWidget(bind_message(QLabel(),"Продолжить обучение"))
        self.home_last_subject=QLabel();continue_layout.addWidget(self.home_last_subject)
        self.home_last_topic=QLabel();continue_layout.addWidget(self.home_last_topic)
        self.home_last_progress=QLabel();continue_layout.addWidget(self.home_last_progress)
        self.home_subject_bar=QProgressBar();self.home_subject_bar.setTextVisible(False);continue_layout.addWidget(self.home_subject_bar)
        resume=bind_message(QPushButton(),"Продолжить");resume.clicked.connect(self.continue_learning);continue_layout.addWidget(resume)
        lay.addWidget(continue_card)
        self.home_quests=DailyQuests(self.db)
        lay.addWidget(self.home_quests)
        self.home_activity=ActivityCalendar(self.db)
        lay.addWidget(self.home_activity)
        progress_card=QFrame(); progress_card.setObjectName("Card"); pl=QVBoxLayout(progress_card); pl.setContentsMargins(15,12,15,12); pl.setSpacing(7); ptitle=QLabel("ПРОГРЕСС КУРСА"); ptitle.setObjectName("KpiCaption"); pl.addWidget(ptitle); self.home_progress=QLabel(); self.home_progress.setObjectName("Muted"); pl.addWidget(self.home_progress); self.course_bar=QProgressBar(); self.course_bar.setTextVisible(False); pl.addWidget(self.course_bar); lay.addWidget(progress_card)
        tools=QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.home_tools=tools
        for label,action in (("Калькулятор",self.open_calculator),
                             ("Справочник формул",lambda:self._open_named_page("formulas")),
                             ("LrnMath GRAPH",lambda:self._open_named_page("lab"))):
            button=bind_message(QPushButton(),label);button.setMinimumHeight(70);button.clicked.connect(action);tools.addWidget(button)
        lay.addLayout(tools)
        lay.addStretch(); return page

    def continue_learning(self):
        saved=self.db.get_json_setting("ui:last_topic",{}) or {}
        subject=saved.get("subject");topic=saved.get("topic")
        if not any(item["name"]==subject and topic in item["topics"] for item in SUBJECTS):
            subject,topic=SUBJECTS[0]["name"],SUBJECTS[0]["topics"][0]
        self.show_topic(subject,topic)
    def refresh_home(self):
        while self.home_grid.count():
            item=self.home_grid.takeAt(0); widget=item.widget()
            if widget: widget.hide(); widget.setParent(None); widget.deleteLater()
        s=self.db.summary(); p=self.db.profile(); total_questions=mastered_questions=0
        for item in SUBJECTS:
            for topic in item["topics"]:
                questions=self._active_topic_questions(item["name"],topic)
                state=self.db.topic_learning_progress(item["name"],topic,[q.id for q in questions])
                total_questions+=state["total"];mastered_questions+=state["mastered"]
        days=plural_count(p["streak"],{"ru":("день","дня","дней"),"kk":("күн",),"en":("day","days")})
        self.home_welcome.setText(message("Добро пожаловать, {name}!",name=p["name"]))
        values=[("ОПЫТ (XP)",p['xp'],"Накопленный опыт"),("ДИСЦИПЛИНЫ",len(SUBJECTS),"В учебной программе"),("СЕРИЯ ОБУЧЕНИЯ",days,"Дни занятий подряд"),("УРОВЕНЬ",p["xp"]//100+1,"Уровень аккаунта")]
        saved=self.db.get_json_setting("ui:last_topic",{}) or {}
        subject=saved.get("subject");topic=saved.get("topic")
        if not any(item["name"]==subject and topic in item["topics"] for item in SUBJECTS):
            subject,topic=SUBJECTS[0]["name"],SUBJECTS[0]["topics"][0]
        selected=next(item for item in SUBJECTS if item["name"]==subject)
        mastered=total=0
        for current_topic in selected["topics"]:
            state=self._topic_mastery(subject,current_topic);mastered+=state["mastered"];total+=state["total"]
        self.home_last_subject.setText(tr(subject))
        self.home_last_topic.setText(topic_title(subject,topic))
        self.home_last_progress.setText(message("Освоено уникальных заданий: {count} из {total}",
                                                 count=mastered,total=total))
        self.home_subject_bar.setRange(0,max(1,total));self.home_subject_bar.setValue(mastered)
        columns=4 if self.width()>=1180 else 2
        self.home_columns=columns
        for i,(a,b,c) in enumerate(values): self.home_grid.addWidget(card(a,b,c),i//columns,i%columns)
        self.home_progress.setText(message("Освоено уникальных заданий: {count} из {total} · {attempts} попыток на устройстве",
            count=mastered_questions,total=total_questions,attempts=s["attempts"]))
        self.course_bar.setRange(0,max(1,total_questions));self.course_bar.setValue(mastered_questions);self.course_bar.setFormat(f"{round(mastered_questions*100/total_questions) if total_questions else 0}%")
        self.home_activity.refresh()
        self.home_quests.refresh()
        self.refresh_chrome()

    def _active_topic_questions(self,subject,topic):
        questions=self.catalog.questions_for_topic(subject,topic)
        unique={}
        for question in questions:
            if question.source!="server_exam":unique.setdefault(str(question.id),question)
        return list(unique.values())

    def _topic_mastery(self,subject,topic):
        questions=self._active_topic_questions(subject,topic)
        return self.db.topic_learning_progress(subject,topic,[question.id for question in questions])

    @staticmethod
    def _topic_learning_summary(mastery,completed=False,date_text=""):
        total=int(mastery.get("total",0) or 0)
        mastered=int(mastery.get("mastered",0) or 0)
        percent=int(mastery.get("percent",0) or 0)
        if not total:
            return tr("В этой теме пока нет активных заданий для подсчёта освоения.")
        required=(total*70+99)//100
        if completed:
            return message("Правильно решено {count} из {total} уникальных заданий ({percent}%). Тема изучена{date}.",
                           count=mastered,total=total,percent=percent,date=date_text)
        if mastered>=required:
            return message("Правильно решено {count} из {total} уникальных заданий ({percent}%). Порог завершения достигнут: нужно {required} из {total}. Можно отметить тему изученной.",
                           count=mastered,total=total,percent=percent,required=required)
        remaining=max(0,required-mastered)
        return message("Правильно решено {count} из {total} уникальных заданий ({percent}%). Для завершения нужно {required} из {total} (не менее 70%): нужно освоить ещё {remaining}. Задание засчитывается один раз после правильного ответа. Тема в процессе.",
                       count=mastered,total=total,percent=percent,required=required,remaining=remaining)

    def show_subject(self,subject):
        if not self._allow_exam_navigation(self.subject_pages.get(subject)):return
        self.current=(subject,None); self.ai_chat.topic=None
        old=self.subject_pages.pop(subject,None)
        if old is not None:self.stack.removeWidget(old);old.deleteLater()
        self._open_cached_page(self.subject_pages,subject,subject,
            lambda:self._page_scroll(self._build_subject_page(subject)))

    def _build_subject_page(self,subject):
        data=next(s for s in SUBJECTS if s['name']==subject); total=len(data['topics'])
        topic_stats={row["topic"]:dict(row) for row in self.db.conn.execute(
            "SELECT topic,completed,correct,attempts FROM progress WHERE subject=?",(subject,))}
        done=sum(bool(topic_stats.get(topic,{}).get("completed")) for topic in data['topics'])
        attempts=sum(int(topic_stats.get(topic,{}).get("attempts",0)) for topic in data['topics'])
        correct=sum(int(topic_stats.get(topic,{}).get("correct",0)) for topic in data['topics'])
        page,lay=self.page_shell(""); hero=QFrame(); hero.setObjectName("Hero"); hl=QVBoxLayout(hero); hl.setContentsMargins(18,16,18,15)
        eyebrow=bind_message(QLabel(),"ДИСЦИПЛИНА {number}  ·  LrnMath",number=SUBJECTS.index(data)+1); eyebrow.setObjectName("Eyebrow"); hl.addWidget(eyebrow)
        title=bind_message(QLabel(),subject); title.setObjectName("Title"); title.setWordWrap(True); hl.addWidget(title)
        desc=QLabel("Изучайте темы последовательно. Откройте урок, изучите материал и закрепите его практическими заданиями."); desc.setWordWrap(True); desc.setObjectName("Muted"); hl.addWidget(desc); lay.addWidget(hero)
        exam_button=bind_message(QPushButton(),"Сдать экзамен по дисциплине «{subject}»",subject=lambda:tr(subject)); exam_button.setObjectName("Accent"); exam_button.clicked.connect(lambda _=False,s=subject:self.show_exam(s)); lay.addWidget(exam_button,0,Qt.AlignmentFlag.AlignLeft)
        row=QGridLayout();row.setSpacing(8)
        mastery_rows=[self._topic_mastery(subject,topic) for topic in data["topics"]]
        mastered=sum(value["mastered"] for value in mastery_rows);question_total=sum(value["total"] for value in mastery_rows)
        test_stats=self.db.conn.execute("SELECT COUNT(*) AS attempts,COALESCE(SUM(correct),0) AS correct FROM attempts WHERE subject=?",(subject,)).fetchone()
        attempt_count=int(test_stats["attempts"]);test_correct=int(test_stats["correct"])
        metrics=[("ТЕМЫ",total,"в учебной программе"),("ИЗУЧЕНО ТЕМ",done,("осталось {count}",{"count":total-done})),
                 ("МАСТЕРСТВО",f"{round(mastered*100/question_total) if question_total else 0}%",("освоено {count} из {total} уникальных заданий",{"count":mastered,"total":question_total})),
                 ("ОСВОЕНО",f"{mastered}/{question_total}","по последнему проверенному ответу"),
                 ("ПОПЫТКИ",attempt_count,"на устройстве"),
                 ("ТОЧНОСТЬ ТЕСТОВ",f"{round(test_correct/attempt_count*100)}%" if attempt_count else "Нет данных","отдельно от освоения заданий")]
        for i,(title,value,caption) in enumerate(metrics):row.addWidget(card(title,value,caption),i//3,i%3)
        lay.addLayout(row)
        header=QLabel("Темы дисциплины"); header.setStyleSheet("font-size:15px;font-weight:750"); lay.addWidget(header); grid=QGridLayout(); grid.setSpacing(8); cols=2 if self.width()>=1050 else 1
        for i,topic in enumerate(data['topics']):
            stats=topic_stats.get(topic,{})
            mastery=self._topic_mastery(subject,topic);finished=bool(stats.get("completed"));count=mastery["total"];right=mastery["mastered"]
            box=QFrame();box.setObjectName("Card");box_layout=QVBoxLayout(box);box_layout.setContentsMargins(13,10,13,10)
            heading=bind_message(QLabel(),"✓  {topic}" if finished else "{topic}",topic=lambda s=subject,t=topic:topic_title(s,t));heading.setWordWrap(True);heading.setStyleSheet("font-weight:700;color:#56d8df" if finished else "font-weight:700");box_layout.addWidget(heading)
            details=QLabel()
            if count:bind_message(details,"{total} доступных · освоено {count} из {total} · {percent}%",total=count,count=right,percent=mastery["percent"])
            else:bind_message(details,"Активных заданий пока нет")
            details.setObjectName("Muted");details.setWordWrap(True);box_layout.addWidget(details)
            bar=QProgressBar();bar.setRange(0,100);bar.setValue(mastery["percent"]);bar.setFormat(f"{mastery['percent']}%");bar.setFixedHeight(12);bind_message(bar,"Освоено уникальных заданий: {count} из {total}",setter="setToolTip",count=right,total=count);box_layout.addWidget(bar)
            state=QLabel("Изучена" if finished else "В процессе");state.setObjectName("Eyebrow");box_layout.addWidget(state)
            button=QPushButton("Открыть тему");button.setObjectName("Ghost");bind_message(button,"{topic}",setter="setToolTip",topic=lambda s=subject,t=topic:topic_title(s,t));button.clicked.connect(lambda _=False,t=topic:self.show_topic(subject,t));box_layout.addWidget(button,0,Qt.AlignmentFlag.AlignLeft)
            grid.addWidget(box,i//cols,i%cols)
        lay.addLayout(grid); lay.addStretch(); return page

    def show_topic(self,subject,topic):
        if not self._allow_exam_navigation(self.topic_pages.get((subject,topic))):return
        self.current=(subject,topic); self.ai_chat.topic=topic
        previous=self.db.get_json_setting("ui:last_topic",{}) or {}
        tab=previous.get("tab") if (previous.get("subject"),previous.get("topic"))==(subject,topic) else "Теория"
        self.db.set_last_topic(subject,topic,tab)
        lesson_key=(subject,topic)
        self._open_cached_page(self.topic_pages,lesson_key,f"Тема: {topic}",
            lambda:self._page_scroll(self._build_topic_page(subject,topic,self._topic_lesson(subject,topic))),
            after=lambda:(self._set_topic_chat_context(subject,topic),self._refresh_topic_gate(subject,topic),
                          self._restore_topic_tab(subject,topic)))

    def _restore_topic_tab(self,subject,topic):
        saved=self.db.get_json_setting("ui:last_topic",{}) or {}
        if (saved.get("subject"),saved.get("topic"))!=(subject,topic):return
        tabs_state=self.topic_tabs.get((subject,topic))
        if not tabs_state:return
        tabs,lazy_tabs=tabs_state
        for index,state in lazy_tabs.items():
            if state["label"]==saved.get("tab"):
                tabs.setCurrentIndex(index)
                return

    def _topic_lesson(self,subject,topic):
        lesson_key=(subject,topic,self.preferences.get("language","ru"))
        if lesson_key not in self.lesson_cache:
            self.lesson_cache[lesson_key]=self.lesson_loader.load(subject,topic,self.preferences.get("language","ru"))
        return self.lesson_cache[lesson_key]

    def _set_topic_chat_context(self,subject,topic):
        lesson=self._topic_lesson(subject,topic)
        lesson_context={"definition":lesson.get("definition"),"explanation":lesson.get("explanation"),"formulas":lesson.get("formulas",[]),"examples":lesson.get("examples",[])} if lesson else {}
        self.ai_chat.system_context=(f"Текущая дисциплина: {subject}. Текущая тема: {topic}. Материал урока: "
            +json.dumps(lesson_context,ensure_ascii=False)[:12000])

    def _build_topic_page(self,subject,topic,lesson):
        page,lay=self.page_shell(""); page.setMinimumWidth(0); page.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        p=self.db.conn.execute("SELECT completed,correct,attempts,completed_at FROM progress WHERE subject=? AND topic=?",(subject,topic)).fetchone(); p=dict(p) if p else {"completed":0,"correct":0,"attempts":0,"completed_at":None}
        mastery=self._topic_mastery(subject,topic)
        header=QFrame(); header.setObjectName("Card"); hbox=QHBoxLayout(header); hbox.setContentsMargins(14,11,14,11)
        heading=QVBoxLayout(); crumb=bind_message(QLabel(),"{subject}",subject=lambda:tr(subject).upper()); crumb.setObjectName("Eyebrow"); heading.addWidget(crumb); title=bind_message(QLabel(),"{topic}",topic=lambda:topic_title(subject,topic)); title.setObjectName("Title"); title.setWordWrap(True); heading.addWidget(title); hbox.addLayout(heading,1)
        ask=self._pet_action_button("Спросить {pet}");hbox.addWidget(ask)
        percent=mastery["percent"]; badge=QLabel(f"{percent}%"); badge.setToolTip(f"Освоено уникальных заданий: {mastery['mastered']} из {mastery['total']}");badge.setAlignment(Qt.AlignmentFlag.AlignCenter); badge.setFixedSize(42,42); badge.setStyleSheet("background:#11141c;border:1px solid #282d39;border-radius:12px;font-weight:800;color:#00dce9"); hbox.addWidget(badge)
        if not hasattr(self,"topic_progress_widgets"):self.topic_progress_widgets={}
        lay.addWidget(header)
        line=QVBoxLayout(); date_text=message(" · дата завершения: {date}",date=format_ru_datetime(p.get("completed_at"))) if p.get("completed_at") else ""
        info=QLabel(self._topic_learning_summary(mastery,bool(p["completed"]),date_text)); info.setObjectName("Muted"); info.setWordWrap(True); line.addWidget(info)
        mastery_bar=bind_message(QProgressBar(),"Освоение уникальных заданий · {percent}%",setter="setFormat",percent=percent);mastery_bar.setRange(0,100);mastery_bar.setValue(percent);_bind_ui_message(mastery_bar, "Задание считается освоенным после правильного ответа. Повторные попытки не увеличивают количество уникальных заданий.", setter='setToolTip');line.addWidget(mastery_bar)
        actions=QGridLayout(); actions.setSpacing(7)
        self.topic_progress_widgets[(subject,topic)]=(info,badge,title,mastery_bar)
        lesson_id=lesson.get("id") if isinstance(lesson,dict) else None
        question_ids=[question.id for question in self._active_topic_questions(subject,topic)]
        practice_available=bool(question_ids)
        gate=self.db.topic_completion_status(subject,topic,lesson_id=lesson_id,
                                             practice_available=practice_available,question_ids=question_ids)
        reset=QPushButton("Сбросить прогресс"); reset.setIcon(icon("rotate",18)); reset.setObjectName("Ghost"); reset.clicked.connect(lambda:self.reset_topic(subject,topic)); actions.addWidget(reset,1,0)
        done=QPushButton("Тема изучена" if gate["completed"] else "Отметить тему изученной"); done.setIcon(icon("check",18,"#07151b")); done.setObjectName("Accent"); done.setEnabled(not gate["completed"]); done.clicked.connect(lambda:self.mark_complete(subject,topic)); actions.addWidget(done,0,0)
        self.topic_completion_controls=getattr(self,"topic_completion_controls",{})
        gate_label=QLabel(" · ".join(gate["missing"]) if gate["missing"] else f"Освоено: {gate['correct']}/{gate['total']} ({gate['accuracy']}%). Можно завершить тему." if not gate["completed"] else "Тема изучена")
        gate_label.setObjectName("Muted");gate_label.setWordWrap(True)
        self.topic_completion_controls[(subject,topic)]=(done,gate_label,lesson_id,practice_available)
        note=QPushButton("В конспект"); note.setIcon(icon("file_text",18)); note.clicked.connect(lambda:self.quick_note(subject,topic)); actions.addWidget(note,1,1)
        line.addLayout(actions);lay.addLayout(line);lay.addWidget(gate_label)
        tabs=QTabWidget(); tabs.setMinimumWidth(0); tabs.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding); tabs.setDocumentMode(True); tabs.setIconSize(QSize(18,18)); lazy_tabs={}
        def add_lazy_tab(label,tab_icon,builder,initial=False):
            placeholder=QWidget(); placeholder_layout=QVBoxLayout(placeholder); placeholder_layout.setContentsMargins(0,0,0,0)
            tabs.addTab(placeholder,icon(tab_icon),label); index=tabs.count()-1
            lazy_tabs[index]={"placeholder":placeholder,"layout":placeholder_layout,"builder":builder,"loaded":False,"label":label}
            if initial:
                lazy_tabs[index]["layout"].addWidget(builder()); lazy_tabs[index]["loaded"]=True
        local_topic = any(item["name"] == subject and topic in item["topics"] for item in SUBJECTS)
        def learning_tab(theory):
            if theory:
                return self._page_scroll(self._theory_widget(subject,topic,lesson))
            return self.practice_workspace(subject,topic)
        add_lazy_tab("Теория","book_open",lambda:learning_tab(True),initial=True)
        add_lazy_tab("Практика","clipboard_list",lambda:learning_tab(False))
        if local_topic:
            self._add_local_topic_tabs(add_lazy_tab, subject, topic, lesson)
        tabs.currentChanged.connect(lambda index:self._topic_tab_changed(tabs,index,lazy_tabs))
        self.topic_tabs[(subject,topic)]=(tabs,lazy_tabs)
        lay.addWidget(tabs, 1)
        return page

    def _topic_tab_changed(self,tabs,index,lazy_tabs):
        exam=self._active_exam_workspace()
        if exam is not None and tabs.isAncestorOf(exam):
            exam_index=next((number for number,state in lazy_tabs.items()
                             if state["label"]=="Экзамен"),None)
            if exam_index is not None and index!=exam_index:
                tabs.blockSignals(True)
                tabs.setCurrentIndex(exam_index)
                tabs.blockSignals(False)
                self._warn_active_exam()
                return
        memory=next((state for state in lazy_tabs.values() if state["label"]=="Запоминание" and state["loaded"]),None)
        if memory is not None and tabs.widget(index) is not memory["placeholder"] and memory["layout"].count():
            widget=memory["layout"].itemAt(0).widget()
            settle=getattr(widget,"_settle_flashcard_animation",None)
            if callable(settle):settle()
        state=lazy_tabs.get(index)
        if state is None:return
        if self.current and state["label"] in {"Теория","Практика"}:
            self.db.set_last_topic(self.current[0],self.current[1],state["label"])
        if state["loaded"]:
            request_id=self.page_loading.begin(state["label"],lambda:self._topic_tab_changed(tabs,index,lazy_tabs))
            QTimer.singleShot(16,lambda:self.page_loading.complete(request_id))
        else:self._load_topic_tab(tabs,index,lazy_tabs)

    def _add_local_topic_tabs(self, add_lazy_tab, subject, topic, lesson):
        add_lazy_tab("Запоминание","layers",lambda:self._memory_widget(subject,topic,lesson))
        add_lazy_tab("AI-практика","brain",lambda:AiPracticeWidget(
            self.db,SUBJECTS,subject,topic,sound_manager=self.sound_manager,
            on_mistakes=lambda session_id:self.show_mistakes(session_id=session_id),
            on_topics=lambda:self.show_subject(subject),on_xp_changed=self.learning_changed,
            preferences_applier=self.apply_ui_preferences,
            lesson_provider=lambda s,t:self.lesson_loader.load(s,t,self.preferences.get("language","ru"))))
        def topic_exam():
            cache_key=("topic",subject,topic)
            if cache_key not in self.exam_pages:
                self.exam_pages[cache_key]=ExamPage(
                    self.db,subject,on_xp_changed=self.learning_changed,online_client=self.online_client,
                    sound_manager=self.sound_manager,
                    on_mistakes=lambda session_id:self.show_mistakes(session_id=session_id),
                    on_topics=lambda:self.show_subject(subject))
            return self._page_scroll(self.exam_pages[cache_key])
        add_lazy_tab("Экзамен","file_text",topic_exam)

    def _load_topic_tab(self,tabs,index,lazy_tabs):
        state=lazy_tabs.get(index)
        if not state or state["loaded"]:return
        request_id=self.page_loading.begin(state["label"],lambda:self._load_topic_tab(tabs,index,lazy_tabs))
        def build():
            if request_id!=self.page_loading.request_id:return
            try:
                widget=state["builder"](); self._apply_page_preferences(widget)
                state["layout"].addWidget(widget); state["loaded"]=True
                self.page_loading.complete(request_id)
            except Exception as exc:self.page_loading.fail(request_id,f"Не удалось загрузить вкладку: {str(exc)[:240]}")
        QTimer.singleShot(16,build)

    def show_exam(self,subject):
        created=[False]
        def build():
            exam=ExamPage(self.db,subject,on_xp_changed=self.learning_changed,sound_manager=self.sound_manager,
                online_client=self.online_client,
                on_mistakes=lambda session_id:self.show_mistakes(session_id=session_id),
                on_topics=lambda:self.show_subject(subject))
            self.exam_pages[subject]=exam; page=self._page_scroll(exam); self.exam_page_scrolls[subject]=page; created[0]=True
            return page
        self._open_cached_page(self.exam_page_scrolls,subject,f"Экзамен: {subject}",build,
            after=lambda:self.exam_pages[subject].refresh_gate() if subject in self.exam_pages and not created[0] else None)

    def _theory_widget(self,subject,topic,lesson):
        page=QWidget(); full_layout=QVBoxLayout(page); full_layout.setContentsMargins(0,12,0,0); full_layout.setSpacing(12)
        lay=full_layout
        videos=self.catalog.videos_for_topic(subject,topic)
        selected_language=self.preferences.get("language","ru")
        videos.sort(key=lambda video:(video.get("position",0),video.get("id","")))

        def video_panel():
            panel=_VideoLessonPanel();panel.setObjectName("Card")
            video_layout=QVBoxLayout(panel);video_layout.setContentsMargins(16,16,16,16);video_layout.setSpacing(12)
            labels={"ru":("Видеоматериалы","Смотреть на YouTube"),"kk":("Бейнесабақтар","YouTube-та көру"),"en":("Video lessons","Watch on YouTube")}
            heading=QLabel();heading.setStyleSheet("font-size:16px;font-weight:750")
            header=QHBoxLayout();header.addWidget(heading,1)
            stack=QStackedWidget();stack.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Maximum)
            actions=[]
            for video in videos:
                slide=QWidget();slide_layout=QVBoxLayout(slide);slide_layout.setContentsMargins(0,0,0,0);slide_layout.setSpacing(8)
                cover=YouTubePreview(video["url"])
                slide_layout.addWidget(cover)
                title=QLabel(video.get("title") or "Видеоурок");title.setWordWrap(True)
                slide_layout.addWidget(title)
                language=QLabel({"ru":"Русский","kk":"Қазақша","en":"English"}.get(video.get("language"),""))
                language.setObjectName("Muted");slide_layout.addWidget(language)
                open_video=QPushButton()
                open_video.clicked.connect(lambda _=False,url=video["url"]:QDesktopServices.openUrl(QUrl(url)))
                slide_layout.addWidget(open_video)
                actions.append(open_video)
                stack.addWidget(slide)
            position=QLabel();position.setObjectName("Muted")
            previous=QToolButton();previous.setText("‹")
            following=QToolButton();following.setText("›")
            fallback=QLabel();fallback.setObjectName("Muted");fallback.setWordWrap(True)
            available=list(range(len(videos)))
            def select_video(index):
                current=available[index%len(available)]
                stack.setCurrentIndex(current)
                position.setText(f"{available.index(current)+1}/{len(available)}")
            def move_video(offset):
                select_video(available.index(stack.currentIndex())+offset)
            previous.clicked.connect(lambda:move_video(-1))
            following.clicked.connect(lambda:move_video(1))
            def set_language(code):
                nonlocal available
                video_heading,video_action=labels.get(code,labels["ru"])
                heading.setText(video_heading)
                for action in actions:action.setText(video_action)
                matching=[index for index,video in enumerate(videos) if video.get("language","ru")==code]
                available=matching or list(range(len(videos)))
                fallback.setText({"ru":"На выбранном языке видео пока нет. Доступны ролики на других языках.",
                                  "kk":"Таңдалған тілде видео жоқ. Басқа тілдегі бейнелер қолжетімді.",
                                  "en":"No video is available in the selected language. Other languages are shown."}.get(code,""))
                fallback.setVisible(not matching)
                previous.setToolTip({"ru":"Предыдущее видео","kk":"Алдыңғы бейне","en":"Previous video"}.get(code,""))
                following.setToolTip({"ru":"Следующее видео","kk":"Келесі бейне","en":"Next video"}.get(code,""))
                for control in (previous,position,following):control.setVisible(len(available)>1)
                select_video(0)
            header.addWidget(previous);header.addWidget(position);header.addWidget(following)
            video_layout.addLayout(header);video_layout.addWidget(stack)
            video_layout.addWidget(fallback)
            panel.set_language=set_language
            set_language(selected_language)
            return panel

        def section(title, color="#00dce9"):
            frame=QFrame(); frame.setObjectName("Card"); content=QVBoxLayout(frame); content.setContentsMargins(14,12,14,12); content.setSpacing(8)
            heading=QLabel(title); heading.setStyleSheet(f"font-size:14px;font-weight:750;color:{color}"); content.addWidget(heading)
            lay.addWidget(frame)
            return content

        def text_block(content, value, muted=False):
            label=MathTextWidget(lesson_math_markup(value))
            label.set_content_font_size(15)
            label.setObjectName("Muted" if muted else "MathText")
            content.addWidget(label)
            return label

        if not lesson:
            content=section("Материал темы")
            text_block(content, tr("Учебный материал находится в разработке."), True)
            if videos:full_layout.addWidget(video_panel())
            lay.addStretch(); return page

        status=QLabel("Материал готов" if lesson["status"] == "complete" else "Материал подготовлен частично")
        status.setObjectName("Eyebrow"); lay.addWidget(status)
        if lesson["status"] != "complete":
            content=section("Статус материала", "#e8bb69")
            text_block(content, tr("Часть учебных разделов ещё готовится. Приведённые ниже материалы перенесены без сокращения."), True)

        if videos:
            intro=QWidget();intro.setMinimumWidth(0)
            lay=QVBoxLayout(intro);lay.setContentsMargins(0,0,0,0);lay.setSpacing(12)
        content=section("1. Цели обучения")
        if lesson["learning_objectives"]:
            for item in lesson["learning_objectives"]: text_block(content, "•  "+item)
        else: text_block(content, tr("Цели для этой темы ещё готовятся."), True)

        if lesson.get("prerequisite_knowledge"):
            content=section("Предварительные знания", "#e8bb69")
            for item in lesson["prerequisite_knowledge"]: text_block(content, "•  "+item)

        if videos:
            full_layout.addWidget(_ResponsiveTheoryVideos(intro,video_panel()))
            lay=full_layout

        content=section("2. Определение")
        text_block(content, lesson["definition"] or tr("Определение для этой темы ещё готовится."), not bool(lesson["definition"]))

        content=section("3. Объяснение")
        text_block(content, lesson["explanation"] or tr("Объяснение для этой темы ещё готовится."), not bool(lesson["explanation"]))
        if lesson.get("beginner_guide"):
            guidance=section("Понятный старт: как разбирать эту тему", "#8fe3cf")
            text_block(guidance,lesson["beginner_guide"])

        content=section("4. Формулы и обозначения", "#39c7d9")
        if lesson["formulas"]:
            for formula in lesson["formulas"]:
                formula_card=QFrame(); formula_card.setObjectName("Inset"); fc=QVBoxLayout(formula_card); fc.setContentsMargins(10,8,10,8)
                description=QLabel(formula["description"]); description.setObjectName("KpiCaption"); fc.addWidget(description)
                fc.addWidget(FormulaWidget(formula["latex"],formula["plain_text"]))
                for variable in formula.get("variables", []):
                    text_block(fc, f"{variable['symbol']} — {variable['meaning']}", True)
                content.addWidget(formula_card)
        else: text_block(content, tr("Формулы для этой темы ещё готовятся."), True)
        if lesson["notations"]:
            grid=QGridLayout(); grid.setHorizontalSpacing(10); grid.setVerticalSpacing(6)
            for index, notation in enumerate(lesson["notations"]):
                symbol=QLabel(notation["symbol"]); symbol.setAlignment(Qt.AlignmentFlag.AlignCenter); symbol.setStyleSheet("background:#07333d;border:1px solid #075664;border-radius:6px;padding:5px;color:#00e0ed;font-weight:800")
                meaning=QLabel(notation["meaning"]); meaning.setWordWrap(True); meaning.setObjectName("Muted")
                grid.addWidget(symbol,index,0); grid.addWidget(meaning,index,1)
            content.addLayout(grid)

        content=section("Пошаговый вывод")
        if lesson["derivations"]:
            for derivation in lesson["derivations"]:
                text_block(content, derivation["title"])
                for index, step in enumerate(derivation["steps"],1): text_block(content, f"{index}. {step}")
        else: text_block(content, tr("Для этой темы отдельный вывод формул пока не подготовлен."), True)

        content=section("5. Разобранные примеры", "#47d996")
        if lesson["examples"]:
            for example in lesson["examples"]:
                text_block(content, example["problem"])
                for index, step in enumerate(example["solution_steps"],1): text_block(content, f"{index}. {step}")
                if example["answer"]: text_block(content, tr("Ответ: ")+example["answer"])
        else: text_block(content, tr("Пример для этой темы ещё готовится."), True)

        visual_data=lesson.get("visual_interpretation") or {}
        description=visual_data.get("description", "")
        suggestion=visual_data.get("suggested_visual")
        visualization=self._topic_visualization(subject,topic)
        if visual_data or visualization:
            content=section("6. Геометрическая интерпретация", "#5bd8d0")
            if visualization:
                explanation=MathTextWidget(lesson_math_markup(description or f"Схема показывает ключевую конструкцию темы «{topic}». Изменяйте параметры и сопоставляйте изображение с формулами и разобранными примерами выше."));explanation.setMinimumHeight(150)
                visual_caption=QLabel(suggestion or f"Интерактивная схема: {topic}");visual_caption.setObjectName("Muted");visual_caption.setWordWrap(True)
                visual_host=QWidget();visual_layout=QVBoxLayout(visual_host);visual_layout.setContentsMargins(0,0,0,0);visual_layout.addWidget(visual_caption);visual_layout.addWidget(visualization,1)
                content.addWidget(_ResponsiveLessonSplit(explanation,visual_host))
            elif description:
                text_block(content,description)
                if suggestion:text_block(content,tr("Иллюстрация: ")+suggestion,True)

        content=section("7. Типичные ошибки", "#ff9b88")
        if lesson["common_mistakes"]:
            for mistake in lesson["common_mistakes"]: text_block(content, "•  "+mistake["text"])
        else: text_block(content, tr("Типичные ошибки для этой темы ещё собираются."), True)

        content=section("Практические задания")
        if lesson["practice_tasks"]:
            for index, task in enumerate(lesson["practice_tasks"],1):
                text_block(content, f"{index}. {task['prompt']}")
                if task.get("hint"): text_block(content, tr("Подсказка: ")+task["hint"], True)
        else: text_block(content, tr("Практические задания для этой темы ещё готовятся."), True)

        if lesson.get("practical_applications"):
            content=section("Практическое применение", "#47d996")
            for item in lesson["practical_applications"]: text_block(content, "•  "+item)

        content=section("Вопросы для самопроверки")
        if lesson["self_check"]:
            for question in lesson["self_check"]:
                row=QHBoxLayout(); prompt=MathTextWidget(lesson_math_markup(question["question"])); row.addWidget(prompt,1)
                reveal=QPushButton("Показать ответ"); reveal.setObjectName("Ghost"); row.addWidget(reveal)
                answer=MathTextWidget(lesson_math_markup(question["answer"])); answer.setObjectName("Muted"); answer.hide()
                if question.get("explanation"):
                    answer.set_text(lesson_math_markup(question["answer"]+"\n\n"+tr("Почему: ")+question["explanation"]))
                reveal.clicked.connect(lambda _=False,button=reveal,label=answer: (label.setVisible(not label.isVisible()),button.setText(tr("Скрыть ответ" if label.isVisible() else "Показать ответ"))))
                content.addLayout(row); content.addWidget(answer)
        else: text_block(content, tr("Вопросы для самопроверки ещё готовятся."), True)

        if lesson.get("summary"):
            content=section("Краткий вывод", "#47d996")
            text_block(content, lesson["summary"])

        content=section("Темы для повторения")
        if lesson["review_topics"]:
            for reference in lesson["review_topics"]:
                name=self.lesson_loader.name_for_ids(reference["subject_id"],reference["topic_id"])
                if name:
                    reference_subject=next((item["name"] for item in SUBJECTS if stable_id(item["name"])==reference["subject_id"]),None)
                    text_block(content, topic_title(reference_subject,name) if reference_subject else name)
        else: text_block(content, tr("Предварительные темы для повторения не указаны."), True)
        text_block(content, message("Примерное время изучения: {minutes} мин.",minutes=lesson["estimated_minutes"]), True)
        lay.addStretch(); return page

    def _topic_visualization(self,subject,topic=None):
        # Accept the former one-argument form while lesson pages pass both IDs.
        if topic is None:
            topic=subject
            subject=None
        if topic == "Матрицы и определители" and subject in (None,"Линейная и высшая алгебра"):
            return MatrixTransformWidget()
        if "фибоначч" in topic.casefold() or "золот" in topic.casefold():
            from ui.fibonacci_spiral import FibonacciGoldenWidget
            return FibonacciGoldenWidget()
        page=QWidget(); outer=QVBoxLayout(page); outer.setContentsMargins(0,12,0,0)
        frame=QFrame(); frame.setObjectName("Card"); layout=QVBoxLayout(frame); layout.setContentsMargins(14,13,14,10)
        kind=None
        if any(name in topic for name in ("Эллипс","Окружность","Гипербола","Парабола")): kind="conic"
        elif "матриц" in topic.lower(): kind="matrix"
        elif "вектор" in topic.lower() or "координат" in topic.lower(): kind="vector"
        elif "комплекс" in topic.lower(): kind="complex"
        elif "ряд" in topic.lower(): kind="series"
        elif "лаплас" in topic.lower() or "операционное исчисление" in topic.lower(): kind="laplace"
        elif "вероят" in topic.lower() or "статист" in topic.lower() or "распредел" in topic.lower(): kind="probability"
        elif "предел" in topic.lower() and "последовательн" not in topic.lower(): kind="limit"
        elif "интеграл" in topic.lower(): kind="integral"
        elif "производ" in topic.lower() or ("функци" in topic.lower() and "ряд" not in topic.lower()): kind="function"
        if kind is None:return None
        specs={
            "conic":[("ПОЛУОСЬ A",5,40,20,10),("ПОЛУОСЬ B",5,30,12,10)],
            "matrix":[("МАСШТАБ ПО X",5,30,15,10),("МАСШТАБ ПО Y",5,30,10,10)],
            "vector":[("ДЛИНА ВЕКТОРА",5,40,25,10),("УГОЛ (ГРАДУСЫ)",0,360,35,1)],
            "complex":[("ДЕЙСТВИТЕЛЬНАЯ ЧАСТЬ",-30,30,20,10),("МНИМАЯ ЧАСТЬ",-30,30,12,10)],
            "series":[("ЧИСЛО ЧЛЕНОВ",3,30,12,1),("ПАРАМЕТР × 10",2,9,5,10)],
            "laplace":[("ПАРАМЕТР ЗАТУХАНИЯ a",2,30,10,10),("ДИАПАЗОН s",5,40,20,10)],
            "probability":[("ВЕРОЯТНОСТЬ p",5,95,50,100),("ОБЪЁМ ВЫБОРКИ",10,100,50,1)],
            "limit":[("ТОЧКА ПРЕДЕЛА a",-30,30,10,10),("МАСШТАБ ОКРЕСТНОСТИ",5,30,15,10)],
            "integral":[("НИЖНИЙ ПРЕДЕЛ a",-20,20,0,10),("ВЕРХНИЙ ПРЕДЕЛ b",5,40,20,10)],
            "function":[("ТОЧКА x₀",-30,30,12,10),("КОЭФФИЦИЕНТ",2,30,10,10)],
        }
        labels_title={"conic":"Интерактивная кривая: "+topic,"matrix":"Линейное преобразование матрицей 2×2","vector":"Вектор: направление, длина и координаты","complex":"Комплексная плоскость: z = a + bi","series":"Сходимость частичных сумм ряда","laplace":"Преобразование Лапласа: сигнал и изображение","probability":"Экспериментальная модель вероятности","limit":"Поведение функции в окрестности предела","integral":"Площадь под графиком и определённый интеграл","function":"Функция и касательная в точке"}
        title=QLabel(labels_title[kind]); title.setStyleSheet("font-size:14px;font-weight:750"); layout.addWidget(title)
        controls=QHBoxLayout(); sliders=[]
        for name,low,high,start,scale in specs[kind]:
            col=QVBoxLayout(); label=QLabel(f"{name}: {start/scale:g}"); label.setObjectName("KpiCaption"); slider=QSlider(Qt.Orientation.Horizontal); slider.setRange(low,high); slider.setValue(start); col.addWidget(label); col.addWidget(slider); controls.addLayout(col); sliders.append((label,slider,name,scale))
        layout.addLayout(controls)
        try:
            from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
            from matplotlib.figure import Figure
            import numpy as np
            fig=Figure(figsize=(6.8,3.1),facecolor="#171a24"); canvas=FigureCanvasQTAgg(fig); canvas.setMinimumHeight(260); layout.addWidget(canvas,1)
            def draw(*_):
                v=[slider.value()/scale for _,slider,_,scale in sliders]; a,b=v; sliders[0][0].setText(f"{sliders[0][2]}: {a:g}"); sliders[1][0].setText(f"{sliders[1][2]}: {b:g}")
                fig.clear(); ax=fig.add_subplot(111); ax.set_facecolor("#171a24"); caption=""
                if kind=="conic":
                    x=np.linspace(-a,a,500)
                    if "Эллипс" in topic:
                        y=b*np.sqrt(np.maximum(0,1-(x/a)**2)); ax.fill_between(x,-y,y,color="#118e9d",alpha=.62); ax.plot(x,y,color="#5ce5e5",lw=1.4); ax.plot(x,-y,color="#5ce5e5",lw=1.4); caption=f"Площадь эллипса S = πab = {math.pi*a*b:.2f}"
                    elif "Окружность" in topic:
                        y=a*np.sqrt(np.maximum(0,1-(x/a)**2)); ax.fill_between(x,-y,y,color="#118e9d",alpha=.55); ax.plot(x,y,color="#5ce5e5"); ax.plot(x,-y,color="#5ce5e5"); caption=f"Окружность: x² + y² = {a*a:.2f}"
                    elif "Гипербола" in topic:
                        x=np.linspace(a+.05,4*a,300); y=b*np.sqrt(x*x/(a*a)-1); ax.plot(x,y,color="#5ce5e5"); ax.plot(x,-y,color="#5ce5e5"); ax.plot(-x,y,color="#5ce5e5"); ax.plot(-x,-y,color="#5ce5e5"); caption="Гипербола: x²/a² − y²/b² = 1"
                    else:
                        y=x*x/max(a,0.5); ax.plot(x,y,color="#5ce5e5",lw=2); caption="Парабола: y = x²/(4p)"
                elif kind=="matrix":
                    for k in range(-3,4):
                        q=np.linspace(-2,2,80); ax.plot(a*q,np.full_like(q,k*b/10),color="#866cf2",alpha=.6); ax.plot(np.full_like(q,k*a/10),b*q,color="#866cf2",alpha=.6)
                    square=np.array([[0,0],[1,0],[1,1],[0,1],[0,0]]); ax.fill(square[:,0]*a,square[:,1]*b,color="#8263d3",alpha=.45); caption=f"A = [[{a:.1f}, 0], [0, {b:.1f}]]  ·  det(A) = {a*b:.2f}"
                elif kind=="vector":
                    angle=math.radians(b); x=a*math.cos(angle); y=a*math.sin(angle); ax.quiver(0,0,x,y,angles='xy',scale_units='xy',scale=1,color="#5ce5e5",width=.012); caption=f"v = ({x:.2f}, {y:.2f})  ·  |v| = {a:.1f}"
                elif kind=="complex":
                    ax.quiver(0,0,a,b,angles='xy',scale_units='xy',scale=1,color="#5ce5e5",width=.012); ax.scatter([a],[b],color="#00dce9"); caption=f"z = {a:g} + {b:g}i  ·  |z| = {math.hypot(a,b):.2f}"
                elif kind=="series":
                    n=int(a)
                    if "фурье" in topic.lower() or "гармоническ" in topic.lower():
                        x=np.linspace(-math.pi,math.pi,600);approx=np.zeros_like(x)
                        for harmonic in range(1,2*n,2):approx+=4/math.pi*np.sin(harmonic*x)/harmonic
                        ax.plot(x,np.where(x<0,-1,1),color="#9aa2b2",alpha=.45,label="прямоугольный сигнал");ax.plot(x,approx,color="#00dce9",label=f"сумма {n} гармоник");caption="Частичные суммы ряда Фурье приближают периодический сигнал"
                    elif "тейлор" in topic.lower() or "маклорен" in topic.lower():
                        x=np.linspace(-2,2,500);approx=np.zeros_like(x)
                        for power in range(n):approx+=x**power/math.factorial(power)
                        ax.plot(x,np.exp(x),color="#9aa2b2",alpha=.8,label="eˣ");ax.plot(x,approx,color="#00dce9",label=f"полином степени {n-1}");caption="Полином Маклорена приближает eˣ около x=0"
                    elif "лейбниц" in topic.lower() or "знакоперем" in topic.lower():
                        index=np.arange(1,n+1);terms=(-1.)**(index-1)/index;sums=np.cumsum(terms);ax.bar(index,terms,color="#118e9d",alpha=.6,label="члены ряда");ax.plot(index,sums,color="#00dce9",marker='o',ms=3,label="частичные суммы");caption=f"Чередующийся гармонический ряд; предел сумм ln 2 ≈ {math.log(2):.4f}"
                    else:
                        q=b;terms=q**np.arange(n);sums=np.cumsum(terms);ax.bar(np.arange(1,n+1),terms,color="#118e9d",alpha=.6,label="члены геометрического ряда");ax.plot(np.arange(1,n+1),sums,color="#00dce9",marker='o',ms=3,label="частичные суммы");caption=f"Геометрический пример для отношения q={q:g}; частичные суммы стремятся к 1/(1−q)"
                    ax.legend(facecolor="#171a24",labelcolor="#dfe4ed")
                elif kind=="laplace":
                    t=np.linspace(0,8,300); x=np.linspace(0,max(2,b*2),300); ax.plot(t,np.exp(-a*t),color="#5ce5e5",label="f(t)=e⁻ᵃᵗ"); ax.plot(x,1/(x+a),color="#00dce9",label="F(s)=1/(s+a)"); ax.legend(facecolor="#171a24",labelcolor="#dfe4ed"); caption="Экспоненциальный сигнал и его образ Лапласа"
                elif kind=="probability":
                    if "нормальн" in topic.lower():
                        mean=0.; sigma=max(.2,b/10);x=np.linspace(-4,4,500);density=np.exp(-.5*((x-mean)/sigma)**2)/(sigma*math.sqrt(2*math.pi));ax.plot(x,density,color="#00dce9",lw=2);ax.fill_between(x,0,density,where=(x>=mean-sigma)&(x<=mean+sigma),color="#118e9d",alpha=.45);caption=f"Нормальная плотность: μ={mean:g}, σ={sigma:g}; между μ−σ и μ+σ около 68%"
                    elif "дискретн" in topic.lower():
                        values=np.array([0,1,2,3]);weights=np.array([.1,.25,.4,.25]);ax.bar(values,weights,color="#00b7c6",width=.65);ax.set_xticks(values);caption="Дискретное распределение: столбцы вероятностей суммируются до 1"
                    elif "непрерывн" in topic.lower():
                        x=np.linspace(-3,3,400);density=np.exp(-x*x/2)/math.sqrt(2*math.pi);ax.plot(x,density,color="#00dce9",lw=2);ax.fill_between(x,0,density,where=(x>=-1)&(x<=1),color="#118e9d",alpha=.5);caption="Площадь под плотностью на отрезке равна вероятности попадания в него"
                    elif "байес" in topic.lower() or "полной вероятност" in topic.lower():
                        ax.axis("off");ax.plot([0,.45,.9],[.85,.65,.8],color="#00dce9");ax.plot([.45,.9],[.65,.35],color="#00dce9");ax.plot([.45,.9],[.65,.05],color="#00dce9");ax.scatter([0,.45,.9,.9,.9],[.85,.65,.8,.35,.05],color="#00dce9");ax.text(0,.92,"гипотезы",color="#e9f6fb");ax.text(.62,.92,"событие",color="#e9f6fb");caption="Дерево полной вероятности: складывайте ветви к событию, Байес обращает условие"
                    else:
                        p=a;ax.bar([0,1],[1-p,p],color=["#705bb7","#00b7c6"],width=.55);ax.set_xticks([0,1],labels=["0","1"]);caption=f"Схема Бернулли: P(X=1)={p:.2f}, P(X=0)={1-p:.2f}"
                elif kind=="limit":
                    x=np.linspace(-4,4,500); x=x[np.abs(x-a)>.06]; y=np.sin(x-a)/(x-a); ax.plot(x,y,color="#926df4"); ax.axvline(a,color="#00dce9",ls='--'); caption=f"lim(x→{a:g}) sin(x−a)/(x−a) = 1"
                elif kind=="integral":
                    lower,upper=sorted((a,b));x=np.linspace(lower,upper,300);y=x*x
                    ax.plot(x,y,color="#5ce5e5",lw=2);ax.fill_between(x,0,y,color="#00b7c6",alpha=.35)
                    caption=f"∫[{lower:g},{upper:g}] x² dx = {(upper**3-lower**3)/3:.3f}"
                elif kind=="function":
                    x=np.linspace(-4,4,500); y=b/10*x*x; y0=b/10*a*a; ax.plot(x,y,color="#926df4",lw=2); ax.plot(x,b/5*a*(x-a)+y0,color="#00dce9",lw=1.5); ax.scatter([a],[y0],color="#00dce9"); caption=f"f(x)={b/10:g}x²  ·  касательная в x₀={a:g}"
                else:
                    ax.scatter([a],[b],color="#00dce9",s=60); ax.annotate(f"P({a:g}, {b:g})",(a,b),xytext=(8,8),textcoords="offset points",color="#e9f6fb"); caption=f"Точка P = ({a:g}, {b:g})"
                ax.axhline(0,color="#00dce9",alpha=.45,lw=.7); ax.axvline(0,color="#00dce9",alpha=.45,lw=.7); ax.grid(True,color="#5b6270",alpha=.2); ax.tick_params(colors="#9aa2b2",labelsize=8); ax.set_title(caption,color="#dfe4ed",fontsize=9); fig.tight_layout(); canvas.draw_idle()
            for _,slider,_,_scale in sliders: slider.valueChanged.connect(draw)
            draw()
        except ImportError:
            layout.addWidget(QLabel("Для интерактивного графика установите matplotlib из requirements.txt."))
        outer.addWidget(frame,1); return page

    def _topic_game(self,subject,topic):
        page=QWidget(); outer=QVBoxLayout(page); outer.setContentsMargins(0,12,0,0); frame=QFrame(); frame.setObjectName("Card"); layout=QVBoxLayout(frame); layout.setContentsMargins(14,13,14,14)
        title=QLabel("♟  Мини-игра: Math Detective — найди правильный шаг"); title.setStyleSheet("font-size:14px;font-weight:750;color:#5ce5e5"); layout.addWidget(title)
        task=next((t for t in TASKS if t[0]==subject and t[1]==topic),None)
        if task:
            prompt=QLabel("Решите контрольный вопрос: "+task[2]); prompt.setWordWrap(True); prompt.setObjectName("Muted"); layout.addWidget(prompt)
            opts=QButtonGroup(page); choices=[task[3],task[3]+" + 1",task[3]+" − 1",task[3]+" · 2"]; random.Random(task[2]).shuffle(choices)
            for i,text in enumerate(choices):
                radio=QRadioButton(f"Шаг {i+1}: {text}"); radio.setStyleSheet("background:#11141c;border:1px solid #282d39;border-radius:8px;padding:9px"); layout.addWidget(radio); opts.addButton(radio,i)
            result=QLabel(""); result.setWordWrap(True); layout.addWidget(result); check=QPushButton("Проверить выбор"); check.setObjectName("Accent")
            def validate():
                chosen=opts.checkedButton()
                if not chosen: _bind_ui_message(result, "Выберите один из вариантов.", setter='setText'); return
                correct=chosen.text().endswith(": "+task[3]); result.setText(("Верно! +10 XP. " if correct else f"Ищите исходное выражение без лишнего слагаемого. Ответ: {task[3]}. ")+task[4]); result.setStyleSheet("color:#48da9b" if correct else "color:#ff9b88")
                if correct:
                    reward_key=f"game_reward:{subject}:{topic}"; earned=self.db.conn.execute("SELECT value FROM settings WHERE key=?",(reward_key,)).fetchone()
                    if not earned:
                        self.db.award_xp(10); self.db.conn.execute("INSERT INTO settings(key,value) VALUES(?, '1')",(reward_key,)); self.db.conn.commit(); result.setText("Верно! +10 XP. "+task[4]); self.refresh_chrome()
                    else: result.setText("Верно! Награда за это задание уже получена. "+task[4])
            check.clicked.connect(validate); layout.addWidget(check)
        else:
            title=QLabel("Для этой темы ещё не добавлено игровое задание."); title.setWordWrap(True); layout.addWidget(title); layout.addWidget(QLabel("Откройте практику: там доступны задания дисциплины и проверка ответов."))
        layout.addStretch(); outer.addWidget(frame,0); outer.addStretch(); return page

    def _memory_widget(self,subject,topic,lesson,start_index=0):
        page=QWidget(); layout=QVBoxLayout(page); layout.setContentsMargins(0,12,0,0); layout.setSpacing(12)
        remote_cards=self.catalog.flashcards_for_topic(subject,topic)
        def make_cards(material,language):
            cards=[]
            if material:
                if material.get("definition"): cards.append({"kind":"ОПРЕДЕЛЕНИЕ","front":message("Сформулируйте основное определение темы «{topic}».",language,topic=topic_title(subject,topic,language)),"back":material["definition"],"id":None})
                for formula in material.get("formulas",[]): cards.append({"kind":"ФОРМУЛА","front":formula["description"],"back":formula["plain_text"]+"\n\n"+"\n".join(f"{v['symbol']} — {v['meaning']}" for v in formula.get("variables",[])),"id":None})
                for example in material.get("examples",[]): cards.append({"kind":"РАЗОБРАННЫЙ ПРИМЕР","front":example["problem"],"back":"\n".join(example["solution_steps"])+"\n"+tr("Ответ: ",language)+example.get("answer",""),"id":None})
                for check in material.get("self_check",[]): cards.append({"kind":"САМОПРОВЕРКА","front":check["question"],"back":check["answer"]+(("\n\n"+check["explanation"]) if check.get("explanation") else ""),"id":None})
            from core.content_language import translated
            for remote in remote_cards:
                remote=translated(remote,remote.get("translations"),language,("front","back","description"))
                formula_text="\n\n".join("$$\n"+str(value)+"\n$$" for value in remote.get("formulas",[]))
                back=remote.get("back","")+("\n\n"+formula_text if formula_text else "")
                cards.append({"kind":"КАРТОЧКА","front":remote.get("front",""),"back":back,
                              "id":remote["id"],"image":remote.get("image_path"),"description":remote.get("description","")})
            return cards
        cards=make_cards(lesson,language_state.language)
        if not cards:
            empty=QLabel(f"Карточки для темы «{topic}» появятся после подготовки учебного материала."); empty.setWordWrap(True); empty.setObjectName("Muted"); layout.addWidget(empty); layout.addStretch(); return page
        progress=QLabel(); progress.setObjectName("Muted"); layout.addWidget(progress,0,Qt.AlignmentFlag.AlignHCenter)
        card=QFrame();card.setObjectName("Card");card.setMinimumWidth(0);card.setMaximumWidth(840);card.setMinimumHeight(280)
        card.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed)
        card.setStyleSheet("QFrame#Card{border:1px solid #245064;border-radius:18px;background:#101d29}")
        card_layout=QVBoxLayout(card);card_layout.setContentsMargins(28,22,28,22);card_layout.setSpacing(10)
        kind=QLabel();kind.setObjectName("Eyebrow");kind.setAlignment(Qt.AlignmentFlag.AlignCenter);kind.setFixedHeight(24);card_layout.addWidget(kind)
        card_scroll=QScrollArea(card);card_scroll.setWidgetResizable(True);card_scroll.setFrameShape(QFrame.Shape.NoFrame)
        card_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);card_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded);card_scroll.setMinimumHeight(0)
        sides=QStackedWidget();sides.setMinimumHeight(0);sides.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding);card_scroll.setWidget(sides);card_layout.addWidget(card_scroll,1)
        front_page=QWidget();front_layout=QVBoxLayout(front_page);front_layout.setContentsMargins(0,0,0,0);front_layout.setSpacing(12)
        question_host=QWidget();question_layout=QVBoxLayout(question_host);question_layout.setContentsMargins(0,0,0,0);question_layout.addStretch(1)
        question=MathTextWidget("");question.set_content_font_size(20);question.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred);question_layout.addWidget(question)
        question_layout.addStretch(1);front_layout.addWidget(question_host,1)
        image_label=QLabel();image_label.setAlignment(Qt.AlignmentFlag.AlignCenter);image_label.setMaximumHeight(220);image_label.setMinimumHeight(0);image_label.hide();front_layout.addWidget(image_label)
        description=MathTextWidget("");description.hide();front_layout.addWidget(description)
        back_page=QWidget();back_layout=QVBoxLayout(back_page);back_layout.setContentsMargins(0,0,0,0);back_layout.setSpacing(10)
        answer_label=MathTextWidget("");answer_label.set_content_font_size(16);back_layout.addWidget(answer_label,1)
        sides.addWidget(front_page);sides.addWidget(back_page)
        side_opacity=QGraphicsOpacityEffect(sides);sides.setGraphicsEffect(side_opacity)
        lane=_CenteredFlashcardLane(card);layout.addWidget(lane,1)
        controls=QGridLayout();controls.setHorizontalSpacing(12);controls.setVerticalSpacing(10)
        previous=QPushButton("←  Предыдущая");flip=QPushButton("Показать ответ");flip.setObjectName("Accent");following=QPushButton("Следующая  →")
        previous.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed);following.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed);flip.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
        controls.addWidget(previous,0,0);controls.addWidget(flip,0,1);controls.addWidget(following,0,2)
        controls.setColumnStretch(0,1);controls.setColumnStretch(1,2);controls.setColumnStretch(2,1)
        know=QPushButton("Знаю");repeat=QPushButton("Повторить")
        decision_area=QWidget();decision_area.setFixedHeight(42);decision_layout=QHBoxLayout(decision_area);decision_layout.setContentsMargins(0,0,0,0);decision_layout.setSpacing(10);decision_layout.addStretch(1);decision_layout.addWidget(know);decision_layout.addWidget(repeat);decision_layout.addStretch(1)
        controls.addWidget(decision_area,1,0,1,3)
        layout.addLayout(controls)
        state={"index":max(0,min(len(cards)-1,int(start_index or 0))),"shown":False,"decisions":{},"animating":False}
        remote_ids=[item["id"] for item in cards if item.get("id")]
        state["decisions"].update(self.catalog.flashcard_review_state(remote_ids))
        def center_content(widget,center):
            widget.set_content_alignment("center" if center else "left")
        def show_side(shown,animate=True):
            if state["animating"] or state["shown"]==shown:return
            animate=animate and self.preferences.get("reward_animations",False)
            if not animate:
                state["shown"]=shown;sides.setCurrentWidget(back_page if shown else front_page)
                kind.setText(tr("ОТВЕТ" if shown else cards[state["index"]]["kind"]))
                know.setVisible(shown);repeat.setVisible(shown);flip.setText(tr("Показать вопрос" if shown else "Показать ответ"));card_scroll.verticalScrollBar().setValue(0);return
            state["animating"]=True
            previous.setEnabled(False);following.setEnabled(False);flip.setEnabled(False);know.setEnabled(False);repeat.setEnabled(False)
            fade_out=QPropertyAnimation(side_opacity,b"opacity",page);fade_out.setDuration(90);fade_out.setStartValue(1.0);fade_out.setEndValue(0.0);fade_out.setEasingCurve(QEasingCurve.Type.InOutCubic)
            def swap():
                state["shown"]=shown;sides.setCurrentWidget(back_page if shown else front_page)
                kind.setText(tr("ОТВЕТ" if shown else cards[state["index"]]["kind"]))
                know.setVisible(shown);repeat.setVisible(shown);flip.setText(tr("Показать вопрос" if shown else "Показать ответ"))
                card_scroll.verticalScrollBar().setValue(0)
                fade_in=QPropertyAnimation(side_opacity,b"opacity",page);fade_in.setDuration(130);fade_in.setStartValue(0.0);fade_in.setEndValue(1.0);fade_in.setEasingCurve(QEasingCurve.Type.OutCubic)
                def finished():
                    state["animating"]=False
                    previous.setEnabled(True);following.setEnabled(True);flip.setEnabled(True);know.setEnabled(shown);repeat.setEnabled(shown)
                fade_in.finished.connect(finished);page._flashcard_animation=fade_in;fade_in.start()
            fade_out.finished.connect(swap);page._flashcard_animation=fade_out;fade_out.start()
        def settle_animation():
            animation=getattr(page,"_flashcard_animation",None)
            if animation and animation.state()==QAbstractAnimation.State.Running:animation.stop()
            side_opacity.setOpacity(1.0);state["animating"]=False
            previous.setEnabled(True);following.setEnabled(True);flip.setEnabled(True)
            know.setEnabled(state["shown"]);repeat.setEnabled(state["shown"])
        page._settle_flashcard_animation=settle_animation
        def draw():
            item=cards[state["index"]];state["shown"]=False;sides.setCurrentWidget(front_page);side_opacity.setOpacity(1.0);card_scroll.verticalScrollBar().setValue(0);know.hide();repeat.hide()
            kind.setText(tr(item["kind"]));question.set_text(assessment_math_markup(item["front"]));description.set_text(assessment_math_markup(item.get("description", "")));description.setVisible(bool(item.get("description")))
            center_content(question,True)
            image_path=item.get("image");pixmap=QPixmap(image_path) if image_path else QPixmap()
            if not pixmap.isNull():image_label.setPixmap(pixmap.scaled(640,260,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation));image_label.show()
            else:image_label.clear();image_label.hide()
            answer= item["back"];answer_label.set_text(assessment_math_markup(answer));short_answer=len(answer.strip())<150 and "\n" not in answer.strip()
            center_content(answer_label,short_answer);_bind_ui_message(flip, "Показать ответ", setter='setText')
            decision_keys=[value.get("id") or f"local:{position}" for position,value in enumerate(cards)]
            known=sum((state["decisions"].get(key,{}).get("result") if isinstance(state["decisions"].get(key),dict) else state["decisions"].get(key))=="known" for key in decision_keys)
            reviewed=sum(1 for key in decision_keys if key in state["decisions"])
            progress.setText(message("Карточка {index} из {total} · знаю: {known} · повторить: {repeat}",index=state["index"]+1,total=len(cards),known=known,repeat=reviewed-known))
        def turn():show_side(not state["shown"])
        def move(delta): state["index"]=(state["index"]+delta)%len(cards); draw()
        def decide(value):
            item=cards[state["index"]]
            if item.get("id"):
                self.catalog.record_flashcard_review(item["id"],value);state["decisions"][item["id"]]=value
            else:state["decisions"][f"local:{state['index']}"]=value
            move(1)
        flip.clicked.connect(turn); previous.clicked.connect(lambda:move(-1)); following.clicked.connect(lambda:move(1)); know.clicked.connect(lambda:decide("known")); repeat.clicked.connect(lambda:decide("repeat")); draw()
        language_retry=QTimer(page);language_retry.setSingleShot(True)
        language_retry.timeout.connect(lambda:refresh_language(language_state.language))
        def refresh_language(language):
            if state["animating"]:
                language_retry.start(250);return
            shown=state["shown"]
            material=self.lesson_loader.load(subject,topic,language)
            updated=make_cards(material,language)
            if len(updated)!=len(cards):
                return
            cards[:]=updated
            draw()
            if shown:show_side(True,animate=False)
        on_language_changed(page,refresh_language)
        page.memory_state=state
        return page

    def practice_widget(self,subject,topic):
        w=QWidget(); layout=QVBoxLayout(w); layout.setContentsMargins(0,12,0,0); candidates=questions_for_topic(subject,topic)
        panel=QFrame(); panel.setObjectName("Card"); box=QVBoxLayout(panel); box.setContentsMargins(18,16,18,16); box.setSpacing(12)
        header=QHBoxLayout(); title=QLabel("✎  Практика"); title.setStyleSheet("font-size:17px;font-weight:750"); header.addWidget(title,1); counter=QLabel(); counter.setObjectName("Muted"); header.addWidget(counter); box.addLayout(header)
        if not candidates:
            empty=QLabel(f"Банк заданий для темы «{topic}» ещё не подготовлен."); empty.setWordWrap(True); empty.setObjectName("Muted"); box.addWidget(empty); layout.addWidget(panel); layout.addStretch(); return w
        prompt=QLabel(); prompt.setWordWrap(True); prompt.setStyleSheet("font-size:17px;font-weight:700"); box.addWidget(prompt)
        answer_host=QWidget(); answer_layout=QVBoxLayout(answer_host); answer_layout.setContentsMargins(0,0,0,0); box.addWidget(answer_host)
        feedback=QLabel(); feedback.setWordWrap(True); feedback.setMinimumHeight(30); box.addWidget(feedback)
        controls=QHBoxLayout(); check=QPushButton("Проверить ответ"); check.setObjectName("Accent"); hint=QPushButton("Подсказка"); retry=QPushButton("Повторить ошибки"); nxt=QPushButton("Следующее задание →"); controls.addWidget(check); controls.addWidget(hint); controls.addWidget(retry); controls.addWidget(nxt); box.addLayout(controls); layout.addWidget(panel)
        wrong_rows=self.db.conn.execute("SELECT DISTINCT prompt FROM attempts WHERE subject=? AND topic=? AND correct=0",(subject,topic)).fetchall()
        retry.setVisible(bool(wrong_rows))
        state={"order":list(candidates),"index":0,"answered":False,"seen":[],"completed":0}
        random.shuffle(state["order"])
        def clear_answer():
            while answer_layout.count():
                item=answer_layout.takeAt(0)
                widget=item.widget()
                if widget: widget.setParent(None); widget.deleteLater()
        def current(): return state["order"][state["index"]]
        def show_question():
            clear_answer(); feedback.clear(); state["answered"]=False
            if state["index"] >= len(state["order"]):
                _bind_ui_message(prompt, "Сеанс завершён — вы прошли весь набор заданий.", setter='setText'); counter.setText(f"Показано: {len(state['seen'])} из {len(state['order'])} · ответов: {state['completed']}")
                check.setEnabled(False); hint.setEnabled(False); _bind_ui_message(nxt, "Начать новый сеанс", setter='setText'); return
            question=current(); state["seen"].append(question.id); prompt.setText(question.prompt)
            counter.setText(f"Задание {state['index']+1}/{len(state['order'])} · {question.difficulty.capitalize()} · решено: {state['completed']}")
            if question.answer_type == "multi_choice":
                checks = []
                for option in question.options:
                    check_box = QCheckBox(option["text"]); check_box.setProperty("answer_id", option["id"]); answer_layout.addWidget(check_box); checks.append(check_box)
                answer_host.answer_group = None; answer_host.answer_radios = []; answer_host.answer_checks = checks; answer_host.answer_edit = None
            elif question.answer_type in {"choice","visual_choice"}:
                group=QButtonGroup(answer_host); radios=[]
                for option in question.options:
                    radio=QRadioButton(option["text"]); radio.setProperty("answer_id",option["id"]); group.addButton(radio); answer_layout.addWidget(radio); radios.append(radio)
                answer_host.answer_group=group; answer_host.answer_radios=radios; answer_host.answer_checks=[]; answer_host.answer_edit=None
            else:
                edit=QLineEdit(); _bind_ui_message(edit, "Введите ответ", setter='setPlaceholderText'); answer_layout.addWidget(edit); answer_host.answer_group=None; answer_host.answer_edit=edit; answer_host.answer_radios=[]; answer_host.answer_checks=[]
                edit.returnPressed.connect(check.click)
            if question.visualization:
                visual=MatrixTransformWidget(question.visualization["matrix"],controls=False); answer_layout.addWidget(visual)
            check.setEnabled(True); hint.setEnabled(True); _bind_ui_message(nxt, "Следующее задание →", setter='setText')
        def submitted_answer():
            if getattr(answer_host, "answer_checks", None):
                return [cb.property("answer_id") for cb in answer_host.answer_checks if cb.isChecked()]
            if answer_host.answer_group:
                selected=answer_host.answer_group.checkedButton(); return selected.property("answer_id") if selected else ""
            return answer_host.answer_edit.text() if answer_host.answer_edit else ""
        def check_answer():
            if state["index"]>=len(state["order"]) or state["answered"]: return
            question=current(); answer_value=submitted_answer()
            if not answer_value: _bind_ui_message(feedback, "Введите ответ или выберите вариант.", setter='setText'); return
            ok=check_question_answer(question,answer_value); state["answered"]=True; state["completed"]+=1
            answer_display=_answer_display(question,answer_value)
            expected_vals=_expected_value(question)
            expected_label="Правильные варианты ("+str(len(expected_vals))+"): " if question.answer_type=="multi_choice" and len(expected_vals)>1 else "Правильный ответ: "
            expected_display=expected_label+_answer_display(question,expected_vals)
            self.db.record_attempt(subject,topic,question.prompt,answer_display,expected_display,ok,question_id=question.id,
                                   topic_question_ids=[q.id for q in pool])
            feedback.setText(("✓ Верно. " if ok else f"✗ {expected_display}. ")+question.explanation)
            feedback.setStyleSheet("color:#65dfb1" if ok else "color:#ff9b88")
            check.setEnabled(False); hint.setEnabled(False)
            if answer_host.answer_group:
                for radio in answer_host.answer_radios: radio.setEnabled(False)
            if getattr(answer_host, "answer_checks", None):
                for cb in answer_host.answer_checks: cb.setEnabled(False)
            if state["index"] == len(state["order"]) - 1:
                state["index"] = len(state["order"])
                _bind_ui_message(prompt, "Сеанс завершён — вы прошли весь набор заданий.", setter='setText')
                counter.setText(f"Показано: {len(state['seen'])} из {len(state['order'])} · ответов: {state['completed']}")
                _bind_ui_message(nxt, "Начать новый сеанс", setter='setText')
            self.refresh_home()
        def show_hint():
            question=current()
            if question.hint: feedback.setText("Подсказка: "+question.hint); feedback.setStyleSheet("color:#91a0b6")
        def next_question(): state["index"]+=1; show_question()
        def restart(question_pool=None):
            state.update(order=list(question_pool if question_pool is not None else candidates),index=0,answered=False,seen=[],completed=0); random.shuffle(state["order"]); check.setEnabled(True); hint.setEnabled(True); _bind_ui_message(nxt, "Следующее задание →", setter='setText'); show_question()
        def repeat_errors():
            failed_prompts={row[0] for row in self.db.conn.execute("SELECT DISTINCT prompt FROM attempts WHERE subject=? AND topic=? AND correct=0",(subject,topic))}
            failed=[question for question in candidates if question.prompt in failed_prompts]
            if failed: restart(failed)
            else: _bind_ui_message(feedback, "В этой теме пока нет ошибок для повторения.", setter='setText')
        def advance(): restart() if state["index"]>=len(state["order"]) else next_question()
        check.clicked.connect(check_answer); hint.clicked.connect(show_hint); retry.clicked.connect(repeat_errors); nxt.clicked.connect(advance); show_question(); layout.addStretch()
        w.practice_state=state; w.practice_controls={"check":check,"hint":hint,"retry":retry,"next":nxt,"prompt":prompt,"feedback":feedback,"answer_host":answer_host,"counter":counter}
        return w

    def practice_workspace(self,subject,topic):
        """Use one assessment screen for bundled and synchronized questions."""
        try:
            pool=mixed_practice_questions(self.catalog.questions_for_topic(subject,topic))
        except (OSError,ValueError,json.JSONDecodeError) as exc:
            return self._assessment_message(f"Не удалось загрузить задания темы «{topic}»: {exc}")
        if not pool:
            return self._assessment_message(f"Для темы «{topic}» пока нет банка заданий.")

        questions=select_practice_questions(pool)
        count=len(questions)
        session=AssessmentSessionWidget(
            self.db,questions,mode="practice",subject=subject,topic=topic,
            question_count=count,
            on_mistakes=lambda session_id:self.show_mistakes(session_id=session_id),
            on_topics=lambda:self.show_subject(subject),
            on_xp_changed=self.learning_changed,sound_manager=self.sound_manager,
        )
        session.source_questions=pool
        if count<15:
            note=bind_message(QLabel(),"В банке темы {count} заданий. Используются все доступные вопросы; для теста из 15 заданий нужно дополнить банк на {remaining}.",count=count,remaining=15-count)
            note.setWordWrap(True); note.setObjectName("Muted")
            container=QWidget(); layout=QVBoxLayout(container); layout.setContentsMargins(0,0,0,0)
            layout.addWidget(note); layout.addWidget(session,1)
            container.practice_session=session
            return container
        return session

    @staticmethod
    def _assessment_message(text):
        page=QWidget(); layout=QVBoxLayout(page); layout.setContentsMargins(0,12,0,0)
        message=QLabel(text); message.setWordWrap(True); message.setObjectName("Muted")
        layout.addWidget(message); layout.addStretch(1)
        return page

    def self_check_widget(self,subject,topic):
        page=QWidget(); outer=QVBoxLayout(page); outer.setContentsMargins(0,10,0,0); frame=QFrame(); frame.setObjectName("Card"); layout=QVBoxLayout(frame); layout.setContentsMargins(14,12,14,14); head=QHBoxLayout(); title=QLabel("♜  Мгновенное тестирование"); title.setStyleSheet("font-size:14px;font-weight:750"); head.addWidget(title); head.addStretch(); progress=QLabel("Вопрос 1"); progress.setObjectName("Muted"); head.addWidget(progress); layout.addLayout(head)
        pool=tasks_for_topic(subject,topic)
        if not pool:
            empty=QLabel(f"Банк вопросов для темы «{topic}» ещё не подготовлен.")
            empty.setWordWrap(True); empty.setObjectName("Muted"); layout.addWidget(empty)
            outer.addWidget(frame); outer.addStretch(); return page
        state={"index":0,"score":0,"answered":0,"question":None}; prompt=QLabel(); prompt.setWordWrap(True); prompt.setStyleSheet("font-size:14px;font-weight:700"); layout.addWidget(prompt); choices=QButtonGroup(page); option_widgets=[]
        for index in range(4):
            option=QRadioButton(); option.setStyleSheet("background:#11141c;border:1px solid #252936;border-radius:8px;padding:9px;font-size:11px"); choices.addButton(option,index); option_widgets.append(option); layout.addWidget(option)
        result=QLabel(""); result.setWordWrap(True); layout.addWidget(result); action=QPushButton("Следующий вопрос  →"); action.setObjectName("Accent"); layout.addWidget(action)
        def load():
            task=pool[state['index']%len(pool)]; state['question']=task; prompt.setText(task[2]); options=[task[3],task[3]+" + 1",task[3]+" − 1",task[3]+" × 2"]; random.Random(f"{task[2]}-{state['index']}").shuffle(options)
            for option,text in zip(option_widgets,options):option.setText(text); option.setChecked(False); option.setEnabled(True)
            choices.setExclusive(True); result.clear(); _bind_ui_message(action, "Проверить решение", setter='setText'); progress.setText(f"Вопрос {state['index']+1}  ·  Баллы {state['score']}/{state['answered']}")
        def validate():
            if action.text().startswith("Проверить"):
                selected=choices.checkedButton()
                if not selected:_bind_ui_message(result, "Выберите один из вариантов ответа.", setter='setText'); return
                task=state['question']; answer=selected.text()
                try:correct=equivalent(answer,task[3])
                except Exception:correct=answer.strip().casefold()==task[3].strip().casefold()
                self.db.record_attempt(subject,topic,task[2],answer,task[3],correct,question_id=f"legacy-{stable_id(subject)}-{stable_id(topic)}-{state['index']}",topic_question_ids=[f"legacy-{stable_id(subject)}-{stable_id(topic)}-{i}" for i in range(len(pool))]); state['answered']+=1; state['score']+=int(correct); result.setText(("✓  Верно по локальной проверке. " if correct else f"✗  Правильный ответ: {task[3]}. ")+task[4]); result.setStyleSheet("color:#48da9b" if correct else "color:#ff9b88"); _bind_ui_message(action, "Следующий вопрос  →", setter='setText')
                for option in option_widgets:option.setEnabled(False)
                self.learning_changed()
            else:state['index']+=1; load()
        action.clicked.connect(validate); load(); outer.addWidget(frame); outer.addStretch(); return page

    def show_mistakes(self,subject=None,topic=None,session_id=None):
        cache_key=(subject,topic,session_id)
        def build():
            page,layout=self.page_shell(
                "Работа над ошибками",
                "Повторите неверные и пропущенные задания. Ошибка останется в списке, пока вы не решите её правильно и не отметите исправленной.",
            )
            layout.addWidget(MistakesWidget(self.db,subject=subject,topic=topic,session_id=session_id),1)
            widget=self._page_scroll(page)
            self.mistakes_screen=widget
            return widget
        self._open_cached_page(self.mistakes_pages,cache_key,"Работа над ошибками",build)
        return self.mistakes_pages.get(cache_key)

    def mark_complete(self,s,t):
        controls=getattr(self,"topic_completion_controls",{}).get((s,t))
        lesson_id=controls[2] if controls else None
        practice_available=controls[3] if controls else bool(self.catalog.questions_for_topic(s,t))
        question_ids=[question.id for question in self._active_topic_questions(s,t)]
        gate=self.db.topic_completion_status(s,t,lesson_id=lesson_id,
                                             practice_available=practice_available,question_ids=question_ids)
        if gate["missing"]:
            QMessageBox.information(self,_ui_tr("Пока нельзя завершить тему"),"\n".join(completion_message(item) for item in gate["missing"]));return
        if gate["completed"]:return
        choice=QMessageBox.question(self,_ui_tr("Завершить тему"),message("Отметить тему «{topic}» изученной?",topic=topic_title(s,t)))
        if choice!=QMessageBox.StandardButton.Yes:return
        result=self.db.complete_topic(s,t,lesson_id=lesson_id,practice_available=practice_available,question_ids=question_ids)
        if result["completed"]:
            result_message=(message("Тема изучена: освоено {percent}% уникальных заданий. +20 XP.",percent=result.get("accuracy",0)) if result["xp_awarded"] else
                     message("Тема изучена: освоено {percent}% уникальных заданий. Результат сохранён локально и синхронизируется при подключении.",percent=result.get("accuracy",0)))
        else:
            result_message=tr("Эта тема уже завершена.")
        unlocked=self.db.consume_new_achievements() if result["completed"] else []
        if unlocked and self.preferences.get("notifications_enabled",True):
            self.statusBar().showMessage("Достижение получено: "+", ".join(item.get("name","Награда") for item in unlocked[:3]),8000)
        QMessageBox.information(self,_ui_tr("Тема завершена"),result_message)
        if result["completed"]:self.refresh_chrome()
        self._notify_earned_achievements(unlocked)
        self._refresh_topic_gate(s,t);self.refresh_home();self._request_online_sync()

    def _refresh_topic_gate(self,subject,topic):
        controls=getattr(self,"topic_completion_controls",{}).get((subject,topic))
        if not controls:return
        button,label,lesson_id,practice_available=controls
        question_ids=[question.id for question in self._active_topic_questions(subject,topic)]
        gate=self.db.topic_completion_status(subject,topic,lesson_id=lesson_id,
                                             practice_available=practice_available,question_ids=question_ids)
        progress=self.db.conn.execute("SELECT completed,correct,attempts,completed_at FROM progress WHERE subject=? AND topic=?",(subject,topic)).fetchone()
        progress=dict(progress) if progress else {"completed":0,"completed_at":None}
        mastery=self.db.topic_learning_progress(subject,topic,question_ids);date_text=message(" · завершена {date}",date=format_ru_datetime(progress.get("completed_at"))) if progress.get("completed_at") else ""
        text=self._topic_learning_summary(mastery,bool(progress["completed"]),date_text)
        widgets=self.topic_progress_widgets.get((subject,topic))
        if widgets:
            widgets[0].setText(text);widgets[1].setText(f"{mastery['percent']}%");widgets[2].setText(topic_title(subject,topic)+("  ✓" if progress["completed"] else ""))
            widgets[3].setValue(mastery["percent"]);widgets[3].setFormat(message("Освоение уникальных заданий · {percent}%",percent=mastery["percent"]))
        button.setEnabled(not gate["completed"])
        button.setText(tr("Тема изучена" if gate["completed"] else "Отметить тему изученной"))
        label.setText(tr("Тема изучена") if gate["completed"] else " · ".join(completion_message(item) for item in gate["missing"])
                      if gate["missing"] else message("Освоено: {count}/{total} ({percent}%). Можно завершить тему.",
                          count=gate["correct"],total=gate["total"],percent=gate["accuracy"]))
    def reset_topic(self,s,t):
        answer=QMessageBox.question(self,tr("Сброс прогресса"),message("Удалить прогресс и журнал попыток только по теме «{topic}»?",topic=topic_title(s,t)))
        if answer==QMessageBox.StandardButton.Yes:
            self.db.reset_topic(s,t)
            old=self.topic_pages.pop((s,t),None)
            if old is not None:self.stack.removeWidget(old);old.deleteLater()
            getattr(self,"topic_completion_controls",{}).pop((s,t),None)
            self.show_topic(s,t);self.refresh_home();self._request_online_sync()
    def quick_note(self,s,t):
        text,ok=QInputDialog.getMultiLineText(self,"Новая заметка",f"Конспект · {t}")
        if ok and text.strip(): self.db.save_note(None,s,t,t,text.strip()); self.refresh_notes_label(); self._request_online_sync(); QMessageBox.information(self,"Сохранено",_ui_tr("Запись добавлена в конспект."))

    def stats_page(self):
        page,lay=self.page_shell("Статистика и ИИ-Диагностика Ошибок"); self.stats_content=QVBoxLayout(); self.stats_content.setSpacing(12); lay.addLayout(self.stats_content); self.refresh_stats(); return page
    def refresh_stats(self):
        clear_layout(self.stats_content)
        s=self.db.summary(); p=self.db.profile()
        cloud = self.db.get_json_setting("online:statistics", {}) or {}
        accuracy = f"{cloud['accuracy']}%" if cloud.get("verified_answers") and cloud.get("accuracy") is not None else tr("Нет данных")
        confirmed = cloud.get("verified_correct")
        grid=QGridLayout(); completed_subjects=0
        for subject in SUBJECTS:
            done=self.db.conn.execute("SELECT COUNT(*) FROM progress WHERE subject=? AND completed=1",(subject['name'],)).fetchone()[0]
            if subject['topics'] and done>=len(subject['topics']):completed_subjects+=1
        self.stats_columns=4 if self.width()>=1180 else 2
        xp_level=level_progress(p['xp'])
        metrics = [
            ("ТОЧНОСТЬ ОТВЕТОВ", accuracy, "по проверке сервера"),
            ("ПОПЫТОК В АККАУНТЕ", cloud.get("answered", tr("Нет данных")), message("{count} на устройстве",count=s['attempts'])),
            ("ВЕРНЫХ ПОДТВЕРЖДЕНО", confirmed if confirmed is not None else tr("Нет данных"), "по проверке сервера"),
            ("ОПЫТ (XP)", p['xp'], message("Уровень {level}",level=xp_level['level'])),
        ]
        for i, (title, value, detail) in enumerate(metrics):
            grid.addWidget(card(tr(title), value, tr(detail)), i // self.stats_columns, i % self.stats_columns)
        self.stats_content.addLayout(grid); progress_title=QLabel(tr("Прогресс по дисциплинам")); progress_title.setStyleSheet("font-size:18px;font-weight:650"); self.stats_content.addWidget(progress_title)
        for subject in SUBJECTS:
            states=[self._topic_mastery(subject["name"],topic) for topic in subject["topics"]]
            done=sum(item["mastered"] for item in states);total=sum(item["total"] for item in states)
            row=QHBoxLayout(); name=QLabel(tr(subject['name'])); name.setWordWrap(True); bar=QProgressBar(); bar.setRange(0,max(1,total)); bar.setValue(done); bar.setFormat(message("{count}/{total} уникальных заданий · {percent}%",count=done,total=total,percent=round(done*100/total) if total else 0)); row.addWidget(name,1); row.addWidget(bar,1); self.stats_content.addLayout(row)
        rec_card=QFrame(); rec_card.setObjectName("Card"); rc=QVBoxLayout(rec_card); rc.setContentsMargins(14,12,14,12); rh=QHBoxLayout(); avatar=QLabel(); avatar.setPixmap(icon("brain",24,"#00dce9").pixmap(24,24)); avatar.setStyleSheet("background:#07353e;border:1px solid #087386;border-radius:10px;padding:7px"); rh.addWidget(avatar); rec_head=QLabel(message("Заключение ИИ-наставника {pet}",pet=p['pet'])); rec_head.setStyleSheet("font-size:13px;font-weight:750"); rh.addWidget(rec_head,1); tag=QLabel(tr("АНАЛИЗ ОБНОВЛЁН")); tag.setObjectName("Eyebrow"); rh.addWidget(tag); rc.addLayout(rh)
        if s['weak']:
            weak=s['weak'][0]; rec=QLabel(message("В теме «{topic}» дисциплины «{subject}» зафиксировано ошибок: {errors}. Повторите определение и решите несколько задач по теме.",topic=topic_title(weak['subject'],weak['topic']),subject=tr(weak['subject']),errors=weak['errors'])); rec.setWordWrap(True); rec.setObjectName("Muted"); rc.addWidget(rec)
        elif not s['attempts']:
            rc.addWidget(QLabel(tr("После первых сохранённых ответов здесь появится персональная рекомендация. Сейчас статистика начинается с нуля.")))
        else: rc.addWidget(QLabel(tr("Сохраненные ответы пока не указывают на одну выраженную слабую тему. Продолжайте учиться — анализ обновится.")))
        ifweak=s['weak'][0] if s['weak'] else None
        if ifweak:
            buttons=QHBoxLayout()
            action=QPushButton(message("Повторить: {topic}",topic=topic_title(ifweak['subject'],ifweak['topic']))); action.setObjectName("Accent"); action.clicked.connect(lambda:self.show_topic(ifweak['subject'],ifweak['topic'])); buttons.addWidget(action)
            buttons.addStretch(); rc.addLayout(buttons)
        self.stats_content.addWidget(rec_card)
        title=QLabel(tr("Журнал зафиксированных ошибок")); title.setStyleSheet("font-size:14px;font-weight:750"); self.stats_content.addWidget(title)
        errors=list(self.db.conn.execute("SELECT subject,topic,prompt,answer,expected,created_at FROM attempts WHERE correct=0 ORDER BY id DESC LIMIT 30"))
        for row in errors:
            frame=QFrame(); frame.setObjectName("Card"); line=QHBoxLayout(frame); line.setContentsMargins(12,10,12,10); text=QVBoxLayout(); subject_label=QLabel(f"{tr(row['subject'])}  ·  {topic_title(row['subject'],row['topic'])}"); subject_label.setObjectName("Eyebrow"); text.addWidget(subject_label); lbl=QLabel(row['prompt']+"\n"+message("Ваш ответ: {answer} · Ожидалось: {expected}",answer=row['answer'],expected=row['expected'])); lbl.setWordWrap(True); lbl.setObjectName("Muted"); text.addWidget(lbl); text.addWidget(QLabel(format_ru_datetime(row['created_at']))); line.addLayout(text,1); repeat=QPushButton(tr("Повторить")); repeat.clicked.connect(lambda _=False,s=row['subject'],t=row['topic']:self.show_topic(s,t)); line.addWidget(repeat); self.stats_content.addWidget(frame)
        if not errors:self.stats_content.addWidget(QLabel(tr("Здесь появятся ошибки из ваших практических попыток.")))
        self.stats_content.addStretch()

    def notes_page(self):
        page,lay=self.page_shell("Личный конспект","Ваши записи, определения и формулы — в одном месте."); row=QHBoxLayout(); search=QLineEdit(); _bind_ui_message(search, "Поиск по заметкам", setter='setPlaceholderText'); search.addAction(icon("search",17),QLineEdit.ActionPosition.LeadingPosition); row.addWidget(search,1); self.notes_search=search; add=QPushButton("Новая запись"); add.setIcon(icon("plus",18,"#07151b")); add.setObjectName("Accent"); row.addWidget(add); lay.addLayout(row)
        filters=QHBoxLayout(); subject_filter=QComboBox(); subject_filter.addItem("Все дисциплины",""); [subject_filter.addItem(name,name) for name in sorted({row[0] for row in self.db.conn.execute("SELECT DISTINCT subject FROM notes WHERE subject IS NOT NULL AND subject<>''")})]; filters.addWidget(subject_filter,1); sort=QComboBox(); sort.addItem("Сначала новые","desc"); sort.addItem("Сначала старые","asc"); filters.addWidget(sort); lay.addLayout(filters)
        bind_combo(subject_filter,lambda value,_:tr(value) if value else tr("Все дисциплины"))
        bind_combo(sort,lambda value,_:tr("Сначала новые" if value=="desc" else "Сначала старые"))
        scroll=QScrollArea(); scroll.setWidgetResizable(True); body=QWidget(); grid=QGridLayout(body); grid.setContentsMargins(0,0,4,0); grid.setSpacing(10); grid.setAlignment(Qt.AlignmentFlag.AlignTop); scroll.setWidget(body); lay.addWidget(scroll,1)
        def refresh():
            clear_layout(grid)
            choices=sorted({row[0] for row in self.db.conn.execute("SELECT DISTINCT subject FROM notes WHERE subject IS NOT NULL AND subject<>''")})
            selected=subject_filter.currentData() or ""
            if [subject_filter.itemData(i) for i in range(1,subject_filter.count())]!=choices:
                subject_filter.blockSignals(True);subject_filter.clear();subject_filter.addItem("Все дисциплины","");[subject_filter.addItem(name,name) for name in choices];subject_filter.setCurrentIndex(max(0,subject_filter.findData(selected)));subject_filter.blockSignals(False)
                bind_combo(subject_filter,lambda value,_:tr(value) if value else tr("Все дисциплины"))
            notes=[dict(row) for row in self.db.notes(search.text())]
            if subject_filter.currentData():notes=[note for note in notes if note.get('subject')==subject_filter.currentData()]
            if sort.currentData()=="asc":notes.reverse()
            columns=2 if self.width()>=1180 else 1
            if not notes:
                empty=QFrame(); empty.setObjectName("Card"); empty.setMaximumHeight(100); el=QVBoxLayout(empty); el.addWidget(QLabel("Нет записей по текущему поиску" if search.text() or subject_filter.currentData() else "Пока нет сохранённых записей")); hint=QLabel("Измените фильтр или поиск." if search.text() or subject_filter.currentData() else "Сохраняйте теорию и формулы с любой страницы темы."); hint.setObjectName("Muted"); el.addWidget(hint); grid.addWidget(empty,0,0,1,columns)
            for i,n in enumerate(notes):
                item=QFrame(); item.setObjectName("Card"); box=QVBoxLayout(item); box.setContentsMargins(13,12,13,11); top=QHBoxLayout(); subject=QLabel(f"{tr(n['subject']) if n['subject'] else tr('ЛИЧНЫЕ ЗАПИСИ')}  ·  {topic_title(n['subject'],n['topic']) if n['topic'] else ''}"); subject.setObjectName("Eyebrow"); top.addWidget(subject,1)
                edit=QPushButton(); edit.setIcon(icon("edit",17)); edit.setObjectName("Ghost"); edit.setFixedWidth(32); _bind_ui_message(edit, "Редактировать запись", setter='setToolTip'); edit.clicked.connect(lambda _=False,rec=dict(n):edit_note(rec)); top.addWidget(edit); delete=QPushButton(); delete.setIcon(icon("trash",17)); delete.setObjectName("Ghost"); delete.setFixedWidth(32); _bind_ui_message(delete, "Удалить запись", setter='setToolTip'); delete.clicked.connect(lambda _=False,nid=n['id']:delete_note(nid)); top.addWidget(delete); box.addLayout(top)
                heading=QLabel(n['title']); heading.setStyleSheet("font-size:13px;font-weight:750"); box.addWidget(heading); excerpt=QLabel(n['body']); excerpt.setWordWrap(True); excerpt.setMaximumHeight(72); excerpt.setObjectName("Muted"); box.addWidget(excerpt); stamp=QLabel(message("Создано: {created} · Изменено: {updated}",created=format_ru_datetime(n.get('created_at') or n.get('updated_at'),"не указано"),updated=format_ru_datetime(n.get('updated_at'),"не указано"))); stamp.setWordWrap(True); stamp.setObjectName("Muted"); box.addWidget(stamp); open_button=QPushButton(tr("Открыть запись"));open_button.setObjectName("Ghost");open_button.clicked.connect(lambda _=False,rec=dict(n):open_note(rec));box.addWidget(open_button,0,Qt.AlignmentFlag.AlignLeft);grid.addWidget(item,i//columns,i%columns)
        def open_note(n):
            dialog=QDialog(self);dialog.setWindowTitle(n['title']);dialog.resize(650,560)
            content=QVBoxLayout(dialog);title=QLabel(n['title']);title.setObjectName("Title");title.setWordWrap(True);content.addWidget(title)
            context=QLabel(f"{tr(n['subject'] or 'Личная запись')} · {topic_title(n['subject'],n['topic']) if n['topic'] else tr('Без темы')}");context.setObjectName("Muted");context.setWordWrap(True);content.addWidget(context)
            viewer=QScrollArea();viewer.setWidgetResizable(True);rendered=QWidget();render_layout=QVBoxLayout(rendered);render_layout.setContentsMargins(8,8,8,8);render_layout.addWidget(MathTextWidget(n['body']));render_layout.addStretch();viewer.setWidget(rendered);content.addWidget(viewer,1)
            close=QPushButton("Закрыть");close.clicked.connect(dialog.accept);content.addWidget(close,0,Qt.AlignmentFlag.AlignRight)
            dialog.exec()
        def create():
            title,ok=QInputDialog.getText(self,"Новая запись","Название")
            if ok and title.strip():
                body,ok=QInputDialog.getMultiLineText(self,"Новая запись",title)
                if ok and body.strip(): self.db.save_note(None,"","",title.strip(),body.strip()); refresh(); self.refresh_notes_label(); self._request_online_sync()
        def edit_note(n):
            title,ok=QInputDialog.getText(self,"Редактировать запись","Название",text=n['title'])
            if not ok:return
            body,ok=QInputDialog.getMultiLineText(self,title,"Текст заметки",n['body'])
            if ok: self.db.save_note(n['id'],n['subject'],n['topic'],title,body); refresh(); self.refresh_notes_label(); self._request_online_sync()
        def delete_note(note_id):
            answer=QMessageBox.question(self,_ui_tr("Удалить запись"),_ui_tr("Удалить эту запись из конспекта? Отмена невозможна."))
            if answer==QMessageBox.StandardButton.Yes:
                self.db.delete_note(note_id);refresh();self.refresh_notes_label();self._request_online_sync()
        search.textChanged.connect(refresh); subject_filter.currentIndexChanged.connect(refresh); sort.currentIndexChanged.connect(refresh); add.clicked.connect(create); self.notes_refresh=refresh; on_language_changed(body,lambda _:refresh()); refresh(); return page

    def fibonacci_page(self):
        page,lay=self.page_shell("");hero=QFrame();hero.setObjectName("Card");hl=QHBoxLayout(hero);hl.setContentsMargins(14,11,14,11);heading=QVBoxLayout();eyebrow=QLabel("◈  СПЕЦИАЛЬНЫЙ РАЗДЕЛ");eyebrow.setObjectName("Eyebrow");heading.addWidget(eyebrow);title=QLabel("Числа Фибоначчи и золотое сечение");title.setObjectName("Title");heading.addWidget(title);hl.addLayout(heading,1);ask=self._pet_action_button("Задать вопрос {pet_dative}");hl.addWidget(ask);lay.addWidget(hero)
        tabs=QTabWidget();tabs.setDocumentMode(True);tabs.setIconSize(QSize(18,18))
        theory=QWidget();tl=QVBoxLayout(theory);tl.setContentsMargins(0,10,0,0);tl.setSpacing(12)

        def lesson_card(title_text):
            box=QFrame();box.setObjectName("Card");box_layout=QVBoxLayout(box);box_layout.setContentsMargins(18,15,18,16);box_layout.setSpacing(10)
            heading=bind_message(QLabel(),title_text);heading.setStyleSheet("font-size:17px;font-weight:750;color:#00dce9");box_layout.addWidget(heading)
            return box,box_layout

        sequence,sequence_layout=lesson_card("1. Что такое последовательность Фибоначчи?")
        sequence_text=MathTextWidget("Каждое число, начиная с третьего, получается сложением двух предыдущих. Чтобы начать, задаём первые два значения: **1 и 1**. Дальше получаем 2, 3, 5, 8, 13, 21 и так далее. Иногда последовательность записывают с нулевого члена: $F_0=0$, $F_1=1$; правило сложения остаётся тем же.")
        bind_instruction(sequence_text,"fibonacci.sequence");sequence_text.set_content_font_size(15)
        sequence_formula=MathTextWidget(r"$$F_1=1,\quad F_2=1,\quad F_n=F_{n-1}+F_{n-2}\quad(n\ge3)$$")
        seq_values=fibonacci_values(12)
        visual_host=QWidget();visual_layout=QVBoxLayout(visual_host);visual_layout.setContentsMargins(0,0,0,0)
        visual_caption=QLabel("Первые числа растут по правилу сложения соседней пары.");visual_caption.setObjectName("Muted");visual_caption.setWordWrap(True);visual_layout.addWidget(visual_caption)
        try:
            from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
            from matplotlib.figure import Figure
            fig=Figure(figsize=(5.2,2.8),facecolor="#101d29");canvas=FigureCanvasQTAgg(fig);canvas.setMinimumSize(260,190)
            ax=fig.add_subplot(111);ax.set_facecolor("#101d29");ax.bar(range(1,11),seq_values[:10],color="#14b8c4",edgecolor="#55e1e5")
            ax.set_xticks(range(1,11),[f"F{i}" for i in range(1,11)]);ax.tick_params(colors="#b7c7d4",labelsize=8);ax.grid(axis="y",color="#637381",alpha=.22);ax.set_title("Первые десять членов",color="#eaf5fb",fontsize=10);fig.tight_layout();visual_layout.addWidget(canvas,1)
        except ImportError:
            visual_layout.addWidget(MathTextWidget(", ".join(str(number) for number in seq_values[:10])))
        sequence_split=_ResponsiveLessonSplit(sequence_text,visual_host,visual_left=True)
        sequence_layout.addWidget(sequence_split);sequence_layout.addWidget(sequence_formula)
        values_line=MathTextWidget("Первые члены: "+", ".join(str(number) for number in seq_values[:10])+", …")
        sequence_layout.addWidget(values_line);tl.addWidget(sequence)

        ratio,ratio_layout=lesson_card("2. Почему появляется золотое сечение?")
        ratio_copy=MathTextWidget(f"Если делить каждое число на предыдущее, отношение приближается к одному и тому же числу $\\varphi$. Это предел отношений соседних чисел, а не равенство для каждого конечного шага. Число $\\varphi$ положительно и удовлетворяет уравнению $\\varphi^2=\\varphi+1$, откуда $\\varphi=(1+\\sqrt5)/2\\approx{golden_ratio():.6f}$.")
        bind_instruction(ratio_copy,"fibonacci.ratio",phi_value=f"{golden_ratio():.6f}");ratio_copy.set_content_font_size(15)
        ratio_values=fibonacci_values(11);ratio_items=[]
        for index in range(2,9):ratio_items.append(f"$F_{{{index}}}/F_{{{index-1}}}=\\frac{{{ratio_values[index-1]}}}{{{ratio_values[index-2]}}}\\approx {ratio_values[index-1]/ratio_values[index-2]:.5f}$")
        ratio_table=MathTextWidget("\n\n".join("- "+item for item in ratio_items))
        ratio_layout.addWidget(ratio_copy);ratio_layout.addWidget(MathTextWidget(r"$$\lim_{n\to\infty}\frac{F_{n+1}}{F_n}=\varphi=\frac{1+\sqrt5}{2}$$"))
        ratio_grid=QGridLayout();ratio_grid.setHorizontalSpacing(14);ratio_grid.setVerticalSpacing(5)
        for column,title_text in enumerate(("Пара соседних членов","Отношение","Отклонение от φ")):
            heading=QLabel(title_text);heading.setObjectName("Eyebrow");heading.setWordWrap(True);ratio_grid.addWidget(heading,0,column)
        for row,index in enumerate(range(2,9),1):
            numerator,denominator=ratio_values[index-1],ratio_values[index-2];value=numerator/denominator
            ratio_grid.addWidget(MathTextWidget(f"$F_{{{index}}}/F_{{{index-1}}}$"),row,0)
            ratio_grid.addWidget(MathTextWidget(f"$\frac{{{numerator}}}{{{denominator}}}\approx {value:.5f}$"),row,1)
            ratio_grid.addWidget(QLabel(f"{abs(golden_ratio()-value):.5f}"),row,2)
        ratio_layout.addLayout(ratio_grid);tl.addWidget(ratio)

        geometry,geometry_layout=lesson_card("3. Золотой прямоугольник и узоры в природе")
        geometry_copy=MathTextWidget("Золотой прямоугольник имеет отношение длинной стороны к короткой, равное $\\varphi$. Если отрезать от него квадрат, оставшаяся часть снова будет золотым прямоугольником. Квадраты со сторонами $1,1,2,3,5,8,\\ldots$ можно укладывать последовательно; четверти окружностей внутри них дают **спираль Фибоначчи** — приближение, а не точное совпадение с золотой логарифмической спиралью.\n\nВ растениях часто встречается филлотаксис: расположение листьев или семян под углом, близким к $137.5^\\circ$. Число видимых спиральных рядов нередко оказывается соседними числами Фибоначчи, но это наблюдаемый биологический шаблон, а не обязательная пропорция для каждого растения.")
        bind_instruction(geometry_copy,"fibonacci.geometry");geometry_copy.set_content_font_size(15)
        geometry_visual=QWidget();gv_layout=QVBoxLayout(geometry_visual);gv_layout.setContentsMargins(0,0,0,0)
        try:
            from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
            from matplotlib.figure import Figure
            import numpy as np
            from matplotlib.patches import Rectangle
            fig=Figure(figsize=(7.4,3.25),facecolor="#101d29");canvas=FigureCanvasQTAgg(fig);canvas.setMinimumSize(300,220)
            rectangle_ax,ax=fig.subplots(1,2,gridspec_kw={"width_ratios":[1,1.25]})
            rectangle_ax.set_facecolor("#101d29");phi=golden_ratio()
            rectangle_ax.add_patch(Rectangle((0,0),phi,1,fill=False,edgecolor="#f1c66b",linewidth=2))
            rectangle_ax.add_patch(Rectangle((0,0),1,1,facecolor="#193b47",edgecolor="#24e0e8",linewidth=1.5,alpha=.9))
            rectangle_ax.plot([1,1],[0,1],color="#f1c66b",linewidth=1.2,linestyle="--")
            rectangle_ax.text(.5,.5,"квадрат\n1 × 1",ha="center",va="center",color="#eef4ff",fontsize=9)
            rectangle_ax.text((1+phi)/2,.5,"остаток",ha="center",va="center",color="#c5d6e2",fontsize=8)
            rectangle_ax.annotate("a = φb",xy=(phi,.98),xytext=(.48,1.18),ha="center",color="#f1c66b",arrowprops={"arrowstyle":"-","color":"#f1c66b"})
            rectangle_ax.text(.03,-.14,"b = 1",color="#c5d6e2",fontsize=8);rectangle_ax.set_xlim(-.12,phi+.12);rectangle_ax.set_ylim(-.22,1.35);rectangle_ax.set_aspect("equal");rectangle_ax.axis("off");rectangle_ax.set_title("Золотой прямоугольник",color="#eaf5fb",fontsize=9)
            ax.set_facecolor("#101d29");n=np.arange(180);angle=n*math.radians(137.5);radius=np.sqrt(n)
            ax.scatter(radius*np.cos(angle),radius*np.sin(angle),s=12,c=n,cmap="winter",alpha=.9);ax.set_aspect("equal",adjustable="datalim");ax.axis("off");ax.set_title("Филлотаксис · угол ≈ 137.5°",color="#eaf5fb",fontsize=9);fig.tight_layout();gv_layout.addWidget(canvas,1)
        except ImportError:
            gv_layout.addWidget(QLabel("Филлотаксис — расположение растительных элементов вокруг оси роста."))
        geometry_split=_ResponsiveLessonSplit(geometry_copy,geometry_visual,visual_left=True)
        geometry_layout.addWidget(geometry_split)
        spiral_caption=QLabel("Квадраты со сторонами 1, 1, 2, 3, 5, … образуют прямоугольник Фибоначчи; дуги четвертей окружностей показывают спиральное приближение. Сверьте числа на квадратах с таблицей отношений выше.")
        spiral_caption.setObjectName("Muted");spiral_caption.setWordWrap(True);geometry_layout.addWidget(spiral_caption)
        spiral_lesson=FibonacciGoldenWidget();spiral_lesson.visible_count=spiral_lesson.count;spiral_lesson.draw();geometry_layout.addWidget(spiral_lesson)
        tl.addWidget(geometry)

        worked,worked_layout=lesson_card("4. Разберём и попробуем")
        worked_layout.addWidget(bind_instruction(MathTextWidget("**Пример.** Найдём отношение $F_7/F_6$. Последовательность до нужных членов: $1,1,2,3,5,8,13$. Значит, $F_7/F_6=\\frac{13}{8}=1.625$ — это близко к $\\varphi\\approx1.618$, но ещё не равно ему.\n\n**Самопроверка:** 1) Найдите $F_8$. 2) Вычислите $F_6/F_5$. 3) Объясните, почему отношение соседних членов не всегда точно равно $\\varphi$."),"fibonacci.worked"))
        reveal=QPushButton("Показать ответы");reveal.setObjectName("Ghost");answers=bind_instruction(MathTextWidget("1) $F_8=21$. 2) $F_6/F_5=8/5=1.6$. 3) $\\varphi$ — предел отношений при росте $n$, а не значение каждого отношения."),"fibonacci.answers");answers.hide()
        reveal.clicked.connect(lambda:(answers.setVisible(not answers.isVisible()),reveal.setText("Скрыть ответы" if answers.isVisible() else "Показать ответы")))
        worked_layout.addWidget(reveal);worked_layout.addWidget(answers);tl.addWidget(worked);tl.addStretch(1)
        tabs.addTab(self._page_scroll(theory),icon("sigma"),"Теория Фибоначчи")
        lazy={}
        def add_lazy(label,tab_icon,builder):
            placeholder=QWidget(); placeholder_layout=QVBoxLayout(placeholder); placeholder_layout.setContentsMargins(0,0,0,0)
            tabs.addTab(placeholder,icon(tab_icon),label); lazy[tabs.count()-1]={"layout":placeholder_layout,"builder":builder,"loaded":False,"label":label}
        def make_game_page():
            game_page=QWidget(); gpl=QVBoxLayout(game_page); gpl.setContentsMargins(0,10,0,0); game=QFrame(); game.setObjectName("Card"); game_layout=QVBoxLayout(game); game_layout.addWidget(QLabel("Игра 2584 · объединяйте соседние числа последовательности Фибоначчи")); game_layout.addWidget(FibonacciGame(self.db,self.refresh_chrome)); gpl.addWidget(game); gpl.addStretch(1)
            return self._page_scroll(game_page)
        add_lazy("Игра 2584","grid",make_game_page)
        tabs.currentChanged.connect(lambda index:self._load_topic_tab(tabs,index,lazy) if index in lazy else None)
        lay.addWidget(tabs,1); return page

    def lab_page(self):
        page,lay=self.page_shell("Математическая лаборатория","Интерактивная лаборатория для вычислений, анализа функций и визуализаций")
        self.lab_subtitle=lay.itemAt(1).widget()
        self.math_lab=MathLabWidget(self.db,page); lay.addWidget(self.math_lab,1)
        return page
