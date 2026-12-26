"""Shared question-session and result components for practice and exams."""
from ui.i18n import bind_message as _bind_ui_message, tr as _ui_tr
from ui.i18n import bind_combo, bind_message, language_state, message, on_language_changed, retranslate_widgets, topic_title, tr, format_datetime as format_ru_datetime
from core.content_language import localize_question

import json
import random
import re
import sqlite3
import time
from dataclasses import replace
from datetime import datetime, timezone, timedelta
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import Qt, QTimer, QSize
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QPushButton, QRadioButton, QScrollArea, QDialog,
    QSplitter, QStackedWidget, QVBoxLayout, QWidget, QSizePolicy, QProgressBar,
)

from core.assessment_store import AssessmentStore
from core.exam_rules import grade_for
from core.questions import Question, check_question_answer, questions_for_topic
from database.db import Database
from ui.formula_widget import FormulaWidget
from ui.math_text import MathTextWidget, assessment_math_markup, lesson_math_markup
from ui.question_content import GraphMaterial, table_material, code_material
from ui.matrix_transform import MatrixTransformWidget

ROOT = Path(__file__).resolve().parents[1]
SUBJECTS = json.loads((ROOT / "data" / "subjects.json").read_text(encoding="utf-8"))
GRADING = json.loads((ROOT / "data" / "exam_grading.json").read_text(encoding="utf-8"))


def _card(title=None, parent=None):
    frame = QFrame(parent); frame.setObjectName("Card")
    layout = QVBoxLayout(frame); layout.setContentsMargins(14, 12, 14, 14); layout.setSpacing(9)
    if title:
        heading = bind_message(QLabel(),title); heading.setStyleSheet("font-size:14px;font-weight:750"); layout.addWidget(heading)
    return frame, layout


def _question_from_dict(data):
    return Question(
        id=data["id"], subject=data["subject"], topic=data["topic"], prompt=data["prompt"],
        answer_type=data["answer_type"], expected_answer=data["expected_answer"],
        explanation=data.get("explanation", ""), difficulty=data.get("difficulty", "medium"),
        hint=data.get("hint", ""), options=tuple(data.get("options", [])),
        visualization=data.get("visualization"), image=data.get("image"),
        materials=tuple(data.get("materials") or ()),source=data.get("source","local"),
        tolerance=float(data.get("tolerance",1e-6)),
        source_prompt=data.get("source_prompt",""), translations=data.get("translations") or {},
        translation_fallback=bool(data.get("translation_fallback")),
        source_language=data.get("source_language") or "ru",
    )


def _randomized_questions(questions, rng=None):
    rng = rng or random
    result = []
    for question in questions:
        options = list(question.options)
        rng.shuffle(options)
        result.append(replace(question, options=tuple(options)))
    rng.shuffle(result)
    return result


def _submitted_practice_answer(question, answer):
    options = {option["id"]: option["text"] for option in question.options}
    if question.answer_type == "multi_choice":
        return [options.get(value, value) for value in answer] if isinstance(answer, (list, tuple)) else []
    if question.answer_type == "choice":
        return options.get(answer, answer)
    return answer


def _answer_display(question, answer):
    if answer in (None, "", []):
        return "—"
    if isinstance(answer,dict):
        return "; ".join(f"{left} → {right}" for left,right in answer.items()) or "—"
    options = {str(item.get("id")): item.get("text", str(item.get("id"))) for item in question.options}
    if isinstance(answer, (list, tuple, set)):
        values = [str(v) for v in answer if str(v).strip()]
    elif isinstance(answer, str) and (question.answer_type == "multi_choice" or "|" in answer):
        values = [part.strip() for part in answer.split("|") if part.strip()]
    else:
        values = [str(answer)]
    rendered = [options.get(str(value), str(value)) for value in values]
    return ", ".join(rendered) if rendered else "—"


def _expected_value(question):
    if question.answer_type == "multi_choice":
        return [part.strip() for part in question.expected_answer.split("|") if part.strip()]
    return question.expected_answer


def _local_image_path(image_path):
    if not isinstance(image_path,str) or not image_path.strip():return None
    path=(ROOT/image_path).resolve() if not Path(image_path).is_absolute() else Path(image_path).resolve()
    if path.is_relative_to(ROOT):allowed=True
    else:allowed=path.parent.name=="catalog_media"
    return path if allowed and path.suffix.casefold() in {".png",".jpg",".jpeg",".webp"} and path.is_file() else None


def _option_row(layout,host,control,option):
    row=QWidget(host); line=QHBoxLayout(row); line.setContentsMargins(0,1,0,1); line.setSpacing(8)
    control.setText(""); line.addWidget(control,0,Qt.AlignmentFlag.AlignTop)
    content=QVBoxLayout(); content.setContentsMargins(0,0,0,0); content.setSpacing(4)
    option_text=MathTextWidget(assessment_math_markup(str(option.get("text",""))),max_width=560)
    option_text.set_content_font_size(16)
    content.addWidget(option_text)
    image_path=_local_image_path(option.get("image"))
    if image_path:
        pixmap=QPixmap(str(image_path))
        if not pixmap.isNull():
            image=QuestionImage(pixmap,max_width=480,max_height=260); image.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
            content.addWidget(image)
    line.addLayout(content,1); layout.addWidget(row)


def _answer_input(question, initial=None, parent=None):
    host = QWidget(parent); layout = QVBoxLayout(host); layout.setContentsMargins(0, 0, 0, 0); layout.setSpacing(7)
    host.setMinimumSize(0,0); host.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Maximum)
    kind = question.answer_type
    if kind == "multi_choice":
        checks = []
        selected = set(initial or [])
        for option in question.options:
            check = QCheckBox(); check.setProperty("answer_id", option.get("id"))
            check.setChecked(option.get("id") in selected); _option_row(layout,host,check,option); checks.append(check)
        host.answer = lambda: [check.property("answer_id") for check in checks if check.isChecked()]
        host.input_control = checks
    elif kind in {"choice", "visual_choice", "image_choice"}:
        group = QButtonGroup(host); group.setExclusive(True); radios = []
        for option in question.options:
            radio = QRadioButton(); radio.setProperty("answer_id", option.get("id"))
            group.addButton(radio); _option_row(layout,host,radio,option); radios.append(radio)
            if str(option.get("id")) == str(initial): radio.setChecked(True)
        host.answer = lambda: group.checkedButton().property("answer_id") if group.checkedButton() else ""
        host.input_control = radios
        host.button_group = group
    elif kind == "matching":
        fields=[]
        public_matching=question.visualization or {}
        prompts=(public_matching.get("match_prompts") if question.source=="server_exam" else None)
        choices=(public_matching.get("match_choices") if question.source=="server_exam" else None)
        for left in (prompts if prompts is not None else question.expected_answer if isinstance(question.expected_answer,dict) else []):
            row=QWidget(host); pair=QHBoxLayout(row); pair.setContentsMargins(0,2,0,2)
            label=MathTextWidget(left); pair.addWidget(label,1)
            combo=QComboBox(); combo.addItem("Выберите пару","")
            bind_combo(combo,lambda value,_:tr("Выберите пару") if value=="" else str(value))
            for right in (choices if choices is not None else sorted(set(question.expected_answer.values()))):combo.addItem(right,right)
            if isinstance(initial,dict):combo.setCurrentIndex(max(0,combo.findData(initial.get(left))))
            pair.addWidget(combo,1);layout.addWidget(row);fields.append((left,combo))
        host.answer=lambda:{left:combo.currentData() for left,combo in fields} if fields and all(combo.currentData() for _,combo in fields) else ""
        host.input_control=[combo for _,combo in fields]
    elif kind == "fill_blank":
        fields=[]
        count=max(1,question.prompt.count("{{blank}}"))
        for index in range(count):
            field=QLineEdit();bind_message(field,"Пропуск {index}",setter="setPlaceholderText",index=index+1)
            if isinstance(initial,list) and index<len(initial):field.setText(str(initial[index]))
            layout.addWidget(field);fields.append(field)
        host.answer=lambda:[field.text().strip() for field in fields] if all(field.text().strip() for field in fields) else ""
        host.input_control=fields
    else:
        field = QLineEdit(); bind_message(field,"Введите ответ" if kind != "error_find" else "Опишите найденную ошибку",setter="setPlaceholderText")
        if initial is not None: field.setText(str(initial))
        layout.addWidget(field); host.answer = field.text; host.input_control = field
    return host


class QuestionImage(QLabel):
    def __init__(self, pixmap, max_width=900, max_height=480):
        super().__init__()
        self.original = pixmap
        self.image_bounds = QSize(max_width,max_height)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(1)

    def resizeEvent(self,event):
        width=min(self.width(),self.image_bounds.width(),self.original.width())
        if width > 0:
            scaled=self.original.scaled(width,self.image_bounds.height(),Qt.AspectRatioMode.KeepAspectRatio,
                                        Qt.TransformationMode.SmoothTransformation)
            self.setPixmap(scaled)
            self.setFixedHeight(scaled.height())
        super().resizeEvent(event)

    def mousePressEvent(self,event):
        dialog=QDialog(self);_bind_ui_message(dialog, "Иллюстрация задания", setter='setWindowTitle')
        dialog.resize(min(1100,self.original.width()+40),min(800,self.original.height()+40))
        outer=QVBoxLayout(dialog);scroll=QScrollArea();scroll.setWidgetResizable(False)
        full=QLabel();full.setPixmap(self.original);scroll.setWidget(full);outer.addWidget(scroll)
        dialog.exec()
        super().mousePressEvent(event)


def _add_question_visual(layout, question):
    spec = question.visualization or {}
    if spec.get("kind") == "matrix_transform" and spec.get("matrix"):
        layout.addWidget(MatrixTransformWidget(spec["matrix"], controls=False))
    elif spec.get("kind") == "formula":
        latex = spec.get("latex", "")
        plain = spec.get("plain_text", latex)
        if latex: layout.addWidget(FormulaWidget(latex, plain))
    for block in question.materials:
        if isinstance(block,str):layout.addWidget(FormulaWidget(block,block));continue
        if not isinstance(block,dict):continue
        kind=block.get("type")
        if kind=="latex":layout.addWidget(FormulaWidget(block.get("latex", ""),block.get("latex", "")))
        elif kind in {"graph","points"}:layout.addWidget(GraphMaterial(block))
        elif kind=="table":layout.addWidget(table_material(block))
        elif kind=="python":layout.addWidget(code_material(block))
    image_path = question.image or (spec.get("path") or spec.get("image") if spec.get("kind") in {"image", "image_choice"} else None)
    path=_local_image_path(image_path)
    if path:
        pixmap = QPixmap(str(path))
        if not pixmap.isNull():
            image = QuestionImage(pixmap)
            layout.addWidget(image)
    elif image_path:
        message=QLabel("Иллюстрация недоступна. Проверьте синхронизацию и подключение к интернету.")
        message.setWordWrap(True);message.setObjectName("Muted");layout.addWidget(message)


def _add_explanation_content(layout,source):
    text=str(source or "")
    if not text.strip():
        empty=QLabel("Подробное объяснение отсутствует в сохранённой записи.");empty.setWordWrap(True);empty.setObjectName("Muted");layout.addWidget(empty);return
    image_pattern=re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+[^)]*)?\)")
    cursor=0
    for match in image_pattern.finditer(text):
        before=text[cursor:match.start()]
        if before.strip():layout.addWidget(MathTextWidget(assessment_math_markup(before)))
        path=_local_image_path(match.group(2))
        if path:
            pixmap=QPixmap(str(path))
            if not pixmap.isNull():
                if match.group(1).strip():
                    caption=QLabel(match.group(1).strip());caption.setWordWrap(True);caption.setObjectName("Muted");layout.addWidget(caption)
                image=QuestionImage(pixmap,max_width=760,max_height=520);image.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred);layout.addWidget(image)
            else:
                unavailable=QLabel("Иллюстрация в сохранённом объяснении недоступна.");unavailable.setWordWrap(True);unavailable.setObjectName("Muted");layout.addWidget(unavailable)
        else:
            unavailable=QLabel("Иллюстрация в сохранённом объяснении недоступна.");unavailable.setWordWrap(True);unavailable.setObjectName("Muted");layout.addWidget(unavailable)
        cursor=match.end()
    remaining=text[cursor:]
    if remaining.strip():layout.addWidget(MathTextWidget(assessment_math_markup(remaining)))


class AssessmentSessionWidget(QWidget):
    """One resumable attempt, with deferred marking and a reusable result screen."""

    def __init__(self, db, questions, *, mode, subject, topic=None, on_complete=None,
                 on_mistakes=None, on_history=None, on_topics=None, on_xp_changed=None,
                 question_count=None, sound_manager=None, source="standard", shuffle=True,
                 duration_minutes=None, server_graded=False, parent=None):
        super().__init__(parent)
        self.db = db; self.store = AssessmentStore(db); self.mode = mode; self.source=source
        self.subject = subject; self.topic = topic; self.on_complete = on_complete
        self.on_mistakes = on_mistakes; self.on_history = on_history
        self.on_topics = on_topics; self.on_xp_changed = on_xp_changed
        self.sound_manager=sound_manager
        self.server_graded=server_graded
        self._submitting=False
        self._finishing=False
        self.shuffle=shuffle
        self.duration_seconds=max(0,int(duration_minutes or 0))*60
        self.question_count = question_count or len(questions)
        self.source_questions = list(questions)
        self.setObjectName("AssessmentSession")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.pages = QStackedWidget(); self.pages.setMinimumSize(0,0); self.pages.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Expanding)
        root = QVBoxLayout(self); root.setContentsMargins(0,0,0,0); root.addWidget(self.pages)
        self.store_key = self.store.context_key(mode, subject, topic, source)
        saved = self.store.load_session(mode, subject, topic, source)
        if saved and saved.get("status") == "in_progress" and saved.get("questions"):
            self.session = saved
            self.questions = [_question_from_dict(item) for item in saved["questions"]]
        else:
            self.questions = _randomized_questions(self.source_questions[:]) if shuffle else self.source_questions[:]
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            self.session = {
                "session_id": str(uuid4()), "mode": mode, "subject": subject,
                "topic": topic, "source": source, "status": "in_progress", "question_count": len(self.questions),
                "questions": [question.as_dict() for question in self.questions],
                "answers": {}, "current_index": 0, "elapsed_seconds": 0,
                "created_at": now, "duration_seconds":self.duration_seconds,
                "deadline_at":(datetime.now(timezone.utc)+timedelta(seconds=self.duration_seconds)).isoformat(timespec="seconds") if self.duration_seconds else None,
            }
            self.store.save_session(self.session)
        self.questions = [localize_question(question,language_state.language) for question in self.questions]
        self.answers = dict(self.session.get("answers", {}))
        self.duration_seconds=int(self.session.get("duration_seconds",self.duration_seconds))
        self.index = min(max(0, int(self.session.get("current_index", 0))), max(0, len(self.questions)-1))
        self._elapsed_base = max(0, int(self.session.get("elapsed_seconds", 0)))
        self._started_monotonic = time.monotonic()
        # Start elapsed-time accounting only once the assessment becomes visible.
        self._paused = True
        self._last_persist = 0
        self.result = None
        self._closed = False
        self.autosave_timer=QTimer(self); self.autosave_timer.setSingleShot(True); self.autosave_timer.setInterval(250); self.autosave_timer.timeout.connect(self._save_session)
        self._build_attempt_page()
        self.timer = QTimer(self); self.timer.setInterval(1000); self.timer.timeout.connect(self._tick)
        self.render_question()
        language_state.changed.connect(self._change_language)

    def _change_language(self, language):
        if self._closed or self.session.get("status") != "in_progress" or self._submitting or self._finishing:
            return
        self._save_current_answer()
        self.questions = [localize_question(question, language) for question in self.questions]
        self.session["questions"] = [question.as_dict() for question in self.questions]
        self.render_question()

    def minimumSizeHint(self): return QSize(0, 0)
    def sizeHint(self): return QSize(0, 0)

    def showEvent(self,event):
        super().showEvent(event)
        QTimer.singleShot(0,self._configure_attempt_splitter)
        if self.session.get("status")=="in_progress" and self._paused:
            self._started_monotonic=time.monotonic(); self._paused=False; self.timer.start()
            if self._deadline_reached():QTimer.singleShot(0,self.finish_session)

    def hideEvent(self,event):
        if self.session.get("status")=="in_progress" and self.timer.isActive():
            self._elapsed_base=self._elapsed(); self._started_monotonic=time.monotonic()
            self.session["elapsed_seconds"]=self._elapsed_base
            self.timer.stop(); self.autosave_timer.stop(); self._paused=True; self._save_session()
        super().hideEvent(event)

    def shutdown(self):
        if self._closed: return
        if self.session.get("status")=="in_progress": self._save_session()
        self.timer.stop(); self.autosave_timer.stop(); self._closed=True

    def _stop_attempt_timers(self):
        """Stop all callbacks owned by this attempt before showing its result."""
        self.timer.stop()
        self.autosave_timer.stop()

    def closeEvent(self,event):
        self.shutdown()
        super().closeEvent(event)

    def _build_attempt_page(self):
        page = QWidget(); outer = QVBoxLayout(page); outer.setContentsMargins(0, 8, 0, 0); outer.setSpacing(10)
        head, head_layout = _card()
        head.setMinimumSize(0,0)
        head.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Maximum)
        row = QHBoxLayout(); self.title = QLabel(); self.title.setStyleSheet("font-size:19px;font-weight:800")
        row.addWidget(self.title, 1)
        self.timer_label = QLabel("00:00"); self.timer_label.setObjectName("AssessmentTimer")
        row.addWidget(self.timer_label)
        head_layout.addLayout(row)
        meta = QHBoxLayout(); self.current_label = QLabel(); self.current_label.setObjectName("Muted"); meta.addWidget(self.current_label)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, max(1,len(self.questions))); self.progress_bar.setTextVisible(False); self.progress_bar.setFixedHeight(7); meta.addWidget(self.progress_bar, 1)
        self.answered_label = QLabel(); self.answered_label.setObjectName("Muted"); meta.addWidget(self.answered_label); head_layout.addLayout(meta)
        outer.addWidget(head)

        split = QSplitter(Qt.Orientation.Horizontal); split.setChildrenCollapsible(False); split.setHandleWidth(6); split.setMinimumSize(0,0); split.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding); self.splitter = split
        question_frame, qlayout = _card("Текущий вопрос")
        question_frame.setMinimumSize(0,0)
        question_frame.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred)
        qlayout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.question_title = MathTextWidget(""); qlayout.addWidget(self.question_title)
        self.question_layout=qlayout
        self.question_meta = QLabel(); self.question_meta.setObjectName("Muted"); qlayout.addWidget(self.question_meta)
        self.visual_host = QWidget(); self.visual_host.setMinimumSize(0,0); self.visual_host.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Maximum); self.visual_host.hide()
        self.visual_layout = QVBoxLayout(self.visual_host); self.visual_layout.setContentsMargins(0,0,0,0); self.visual_layout.setSpacing(0); qlayout.addWidget(self.visual_host)
        self.answer_host = QWidget(); self.answer_host.setMinimumSize(0,0); self.answer_host.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Maximum)
        self.answer_layout = QVBoxLayout(self.answer_host); self.answer_layout.setContentsMargins(0,0,0,0); self.answer_layout.setSpacing(0); qlayout.addWidget(self.answer_host)
        self.hint_label = MathTextWidget(""); self.hint_label.set_content_font_size(16); self.hint_label.setObjectName("Muted"); self.hint_label.hide(); qlayout.addWidget(self.hint_label)
        self.answer_status = QLabel("Выбор сохранится при переходе. Результаты будут показаны после завершения.")
        self.answer_status.setObjectName("Muted"); self.answer_status.setWordWrap(True); qlayout.addWidget(self.answer_status)
        if self.mode == "practice":
            self.hint_button = QPushButton("Подсказка"); self.hint_button.clicked.connect(self.show_hint); qlayout.addWidget(self.hint_button,0,Qt.AlignmentFlag.AlignLeft)
        else:
            self.hint_button = None
        qlayout.addStretch(1)
        question_scroll=QScrollArea();question_scroll.setWidgetResizable(True)
        question_scroll.setFrameShape(QFrame.Shape.NoFrame)
        question_scroll.setWidget(question_frame);split.addWidget(question_scroll)
        self.question_scroll=question_scroll

        nav_frame, nav_layout = _card("Навигация по заданиям")
        nav_frame.setMinimumWidth(0)
        nav_frame.setMaximumWidth(16777215)
        nav_frame.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)
        nav_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.nav_grid = QGridLayout(); self.nav_grid.setSpacing(5); nav_layout.addLayout(self.nav_grid)
        self.nav_buttons=[]
        self._rebuild_navigation()
        legend=QLabel("Бирюзовый — текущий\nЗелёный — отвечено\nСерый — нет ответа")
        legend.setWordWrap(True); legend.setObjectName("Muted"); nav_layout.addWidget(legend)
        nav_scroll=QScrollArea();nav_scroll.setWidgetResizable(True)
        nav_scroll.setFrameShape(QFrame.Shape.NoFrame);nav_scroll.setMinimumWidth(0);nav_scroll.setMaximumWidth(16777215)
        nav_scroll.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Expanding)
        nav_scroll.setWidget(nav_frame);split.addWidget(nav_scroll)
        self.navigation_scroll=nav_scroll
        split.setStretchFactor(0,1); split.setStretchFactor(1,0); split.setSizes([950,240])
        outer.addWidget(split,1)
        footer = QHBoxLayout(); self.previous_button=QPushButton("← Назад"); self.next_button=QPushButton("Далее →")
        self.finish_button=QPushButton("Завершить тест" if self.mode=="practice" else "Завершить экзамен"); self.finish_button.setObjectName("Accent")
        self.previous_button.clicked.connect(lambda:self.go_to(self.index-1)); self.next_button.clicked.connect(lambda:self.go_to(self.index+1))
        self.finish_button.clicked.connect(self.confirm_finish)
        footer.addWidget(self.previous_button); footer.addWidget(self.next_button); footer.addStretch(1); footer.addWidget(self.finish_button)
        outer.addLayout(footer)
        page.setMinimumSize(0,0); page.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)
        self.attempt_page=page; self.pages.addWidget(page); self.pages.setCurrentWidget(page)
        QTimer.singleShot(0,self._configure_attempt_splitter)

    def _configure_attempt_splitter(self):
        if not hasattr(self,"splitter") or not self.splitter.isVisible():
            return
        width=max(0,self.splitter.contentsRect().width())
        height=max(0,self.splitter.contentsRect().height())
        vertical=width<690
        orientation=Qt.Orientation.Vertical if vertical else Qt.Orientation.Horizontal
        if self.splitter.orientation()!=orientation:
            self.splitter.setOrientation(orientation)
        if vertical:
            self.navigation_scroll.setMinimumHeight(130)
            self.question_scroll.setMinimumHeight(200)
            available=max(0,height)
            nav_height=min(max(170,int(available*.34)),max(170,available-200))
            self.splitter.setSizes([max(0,available-nav_height),nav_height])
        else:
            self.navigation_scroll.setMinimumHeight(0)
            self.question_scroll.setMinimumHeight(0)
            available=max(0,width)
            nav_width=min(290,max(210,int(available*.24)))
            self.splitter.setSizes([max(0,available-nav_width),nav_width])

    def _rebuild_navigation(self):
        while self.nav_grid.count():
            item=self.nav_grid.takeAt(0)
            if item.widget():item.widget().deleteLater()
        self.nav_buttons=[]
        self.navigation_columns=3 if len(self.questions)<=15 else 5
        for index in range(len(self.questions)):
            button=QPushButton(str(index+1));button.setFixedSize(42,34)
            button.clicked.connect(lambda _=False,i=index:self.go_to(i))
            self.nav_grid.addWidget(button,index//self.navigation_columns,index%self.navigation_columns)
            self.nav_buttons.append(button)
        self.progress_bar.setRange(0,max(1,len(self.questions)))

    def resizeEvent(self,event):
        super().resizeEvent(event)
        QTimer.singleShot(0,self._configure_attempt_splitter)

    def _elapsed(self): return self._elapsed_base if self._paused else self._elapsed_base + int(time.monotonic()-self._started_monotonic)

    @staticmethod
    def _format_time(seconds):
        seconds=max(0,int(seconds)); hours,rem=divmod(seconds,3600); minutes,secs=divmod(rem,60)
        return f"{hours:02d}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"

    def _tick(self):
        if self._closed: return
        if self._deadline_reached():
            self.finish_session(); return
        if self.duration_seconds:
            remaining=max(0,int((datetime.fromisoformat(self.session["deadline_at"])-datetime.now(timezone.utc)).total_seconds()))
            self.timer_label.setText(message("Осталось {time}",time=self._format_time(remaining)))
        else:self.timer_label.setText(self._format_time(self._elapsed()))
        if self._elapsed()-self._last_persist>=5:
            self._save_session(); self._last_persist=self._elapsed()

    def _deadline_reached(self):
        deadline=self.session.get("deadline_at")
        return bool(deadline and datetime.now(timezone.utc)>=datetime.fromisoformat(deadline))

    def _clear_layout(self,layout):
        while layout.count():
            item=layout.takeAt(0); widget=item.widget(); child=item.layout()
            if widget: widget.hide(); widget.setParent(None); widget.deleteLater()
            elif child: self._clear_layout(child); child.deleteLater()

    def _current_answer(self):
        field=getattr(self,"answer_field",None)
        return field.answer() if field is not None else ""

    def _save_current_answer(self):
        if not self.questions: return
        question=self.questions[self.index]; answer=self._current_answer()
        if answer not in (None,"",[]): self.answers[question.id]=answer
        else: self.answers.pop(question.id,None)
        self.session["answers"]=self.answers; self.session["current_index"]=self.index

    def _save_session(self):
        if self._closed: return
        self._save_current_answer(); self.session["elapsed_seconds"]=self._elapsed()
        try:
            self.store.save_session(self.session)
        except sqlite3.ProgrammingError:
            # A queued Qt timer can outlive its owning page during application teardown.
            self.timer.stop(); self.autosave_timer.stop(); self._closed=True

    def render_question(self):
        if not self.questions: return
        self._clear_layout(self.answer_layout); self._clear_layout(self.visual_layout)
        question=self.questions[self.index]; initial=self.answers.get(question.id)
        name=topic_title(self.subject,self.topic) if self.mode=="practice" and self.topic else _ui_tr(self.subject)
        self.title.setText(f"{_ui_tr(self.mode_title)}: {name}")
        _bind_ui_message(self.current_label,"Вопрос {index} из {total}",index=self.index+1,total=len(self.questions))
        chosen=sum(bool(value) for value in self.answers.values())
        _bind_ui_message(self.answered_label,"{count} из {total} отвечено",count=chosen,total=len(self.questions))
        self.progress_bar.setValue(chosen)
        self.question_layout.removeWidget(self.question_title); self.question_title.deleteLater()
        self.question_title=MathTextWidget(assessment_math_markup(question.prompt)); self.question_title.set_content_font_size(17); self.question_layout.insertWidget(0,self.question_title)
        difficulty=_ui_tr({"easy":"Лёгкая","medium":"Средняя","hard":"Сложная"}.get(question.difficulty,question.difficulty))
        meta=f"{topic_title(question.subject,question.topic)} · {difficulty}" if self.mode=="exam" else message(
            "Вопрос {index} · {difficulty}",index=self.index+1,difficulty=difficulty)
        if question.translation_fallback:
            meta+=" · "+message("Показан исходный текст ({code})",code=question.source_language.upper() if question.source_language!="kk" else "KZ")
        self.question_meta.setText(meta)
        _add_question_visual(self.visual_layout,question)
        self.answer_field=_answer_input(question,initial,self.answer_host); self.answer_layout.addWidget(self.answer_field)
        controls=self.answer_field.input_control if isinstance(self.answer_field.input_control,list) else [self.answer_field.input_control]
        for control in controls:
            if hasattr(control,"toggled"):control.toggled.connect(self._answer_changed)
            elif hasattr(control,"currentIndexChanged"):control.currentIndexChanged.connect(self._answer_changed)
            else:control.textChanged.connect(self._answer_changed)
        if self.hint_button: self.hint_button.setEnabled(bool(question.hint)); self.hint_label.set_text(""); self.hint_label.hide()
        self.answer_status.setText(tr("Выбор сохранён. Проверка будет после завершения." if initial else "Выберите или введите ответ. Результат будет известен после завершения."))
        self.previous_button.setEnabled(self.index>0); self.next_button.setEnabled(self.index<len(self.questions)-1)
        self.visual_host.setVisible(bool(self.visual_layout.count()))
        self._update_navigation(); self._save_session()

    @property
    def mode_title(self): return "Практика" if self.mode=="practice" else "Экзамен"

    def _answer_changed(self,*_):
        self._save_current_answer(); self._update_navigation()
        count=sum(bool(value) for value in self.answers.values())
        _bind_ui_message(self.answered_label,"{count} из {total} отвечено",count=count,total=len(self.questions)); self.progress_bar.setValue(count)
        self.answer_status.setText(tr("Ответ сохранён. Проверка после завершения." if self.answers.get(self.questions[self.index].id) else "Выберите или введите ответ. Результат будет известен после завершения."))
        self.autosave_timer.start()

    def _update_navigation(self):
        app=QApplication.instance(); light=bool(app and app.property("_lrnmath_theme")=="light")
        for index,button in enumerate(self.nav_buttons):
            answered=bool(self.answers.get(self.questions[index].id))
            if index==self.index:
                background,border,color=("#d9f5f6","#008e9b","#07515a") if light else ("#14505d","#35c5d0","#eaffff")
            elif answered:
                background,border,color=("#e0f3e7","#319d62","#185d36") if light else ("#123d34","#278766","#bcebd4")
            else:
                background,border,color=("#edf1f5","#c8d0dc","#536174") if light else ("#101e2b","#2b4050","#a8b7c6")
            button.setStyleSheet(
                f"QPushButton{{background:{background};border:1px solid {border};border-radius:9px;color:{color};font-weight:750;padding:4px}}"
                "QPushButton:hover{border-color:#42cbd2;background:#15303d}"
                "QPushButton:pressed{background:#0b2832;border-color:#22b9c4}"
            )

    def go_to(self,index):
        if index<0 or index>=len(self.questions): return
        self._save_current_answer(); self.index=index; self.session["current_index"]=index; self.render_question()

    def show_hint(self):
        question=self.questions[self.index]
        if question.hint:
            self.hint_label.set_text(assessment_math_markup(message("Подсказка: {hint}",hint=question.hint))); self.hint_label.show()

    def _answer_counts(self):
        selected=sum(bool(self.answers.get(question.id)) for question in self.questions)
        return selected, len(self.questions)-selected

    def confirm_finish(self):
        answered,skipped=self._answer_counts()
        dialog=QMessageBox(self); _bind_ui_message(dialog, "Завершить прохождение?", setter='setWindowTitle')
        app=QApplication.instance()
        if app and app.property("_lrnmath_theme")=="light":
            dialog.setStyleSheet(
                "QMessageBox{background:#fffdf9;color:#17242d}"
                "QMessageBox QLabel{background:transparent;color:#17242d;font-size:14px}"
                "QMessageBox QPushButton{background:#f1ece5;color:#17242d;border:1px solid #c9c1b7;"
                "border-radius:8px;padding:7px 14px;min-width:105px}"
                "QMessageBox QPushButton:hover{background:#d9f2ef;border-color:#19818b}"
            )
        dialog.setText(message("Отвечено: {answered} из {total}\nПропущено: {skipped}\n\nПосле завершения ответы нельзя изменить.",answered=answered,total=len(self.questions),skipped=skipped))
        dialog.setIcon(QMessageBox.Icon.Question)
        keep=dialog.addButton("Продолжить тест",QMessageBox.ButtonRole.RejectRole)
        finish=dialog.addButton("Завершить",QMessageBox.ButtonRole.AcceptRole)
        dialog.setDefaultButton(keep); dialog.exec()
        if dialog.clickedButton()==finish: self.finish_session()

    def finish_session(self):
        if self.session.get("status")!="in_progress": return self.result
        if self._submitting or self._finishing:return None
        self._finishing=True
        self._save_current_answer(); self._stop_attempt_timers(); self._closed=True
        if self.server_graded:
            self._closed=False
            self._submitting=True
            self.finish_button.setEnabled(False)
            _bind_ui_message(self.answer_status, "Ответы отправляются на проверку серверу…", setter='setText')
            self._save_session()
            self.on_complete({"session_id":self.session["session_id"],
                              "answers":[{"question_id":q.id,"answer":self.answers.get(q.id,"")}
                                         for q in self.questions],
                              "elapsed_seconds":self._elapsed(),
                              "finished_at":datetime.now(timezone.utc).isoformat(timespec="seconds")})
            return None
        finished=datetime.now(timezone.utc).isoformat(timespec="seconds")
        items=[]; correct=skipped=0
        for question in self.questions:
            answer=self.answers.get(question.id,"")
            is_skipped=answer in ("",None,[])
            is_correct=False if is_skipped else check_question_answer(question,answer)
            correct+=int(is_correct); skipped+=int(is_skipped)
            items.append({
                "question_id":question.id,"subject":question.subject,"topic":question.topic,
                "prompt":question.prompt,"answer_type":question.answer_type,
                "answer":answer,"expected":question.expected_answer,
                "explanation":question.explanation,"correct":is_correct,"skipped":is_skipped,
                "visualization":question.visualization,"image":question.image,
                "materials":list(question.materials),"source":question.source,"tolerance":question.tolerance,
                "options":list(question.options),
                "translations":question.translations,"source_language":question.source_language,
                "source_prompt":question.source_prompt,"translation_fallback":question.translation_fallback,
            })
        result={
            "session_id":self.session["session_id"],"mode":self.mode,"subject":self.subject,
            "topic":self.topic,"source":self.source,"correct":correct,"total":len(items),"skipped":skipped,
            "incorrect":len(items)-correct-skipped,"percent":round(correct*100/len(items)) if items else 0,
            "grade":grade_for(correct,len(items),GRADING),"elapsed_seconds":self._elapsed(),
            "finished_at":finished,"items":items,
        }
        if self.sound_manager:
            if correct: self.sound_manager.play("correct")
            if result["incorrect"] or skipped: self.sound_manager.play("incorrect")
            self.sound_manager.play("test_complete")
        self.session["status"]="completed"; self.session["finished_at"]=finished
        self.store.clear_session(self.mode,self.subject,self.topic,self.source)
        if self.mode=="practice":
            self.store.save_result(result)
            if self.source=="ai" and self.on_complete:
                self.on_complete(result)
            for item in items:
                question=next(question for question in self.questions if question.id==item["question_id"])
                self.db.record_attempt(self.subject,question.topic,question.prompt,
                _answer_display(question,item["answer"]),_answer_display(question,_expected_value(question)),bool(item["correct"]),
                question_id=question.id, submitted_answer=_submitted_practice_answer(question,item["answer"]),
                topic_question_ids=[q.id for q in self.source_questions])
            if self.on_xp_changed: self.on_xp_changed()
            record=result
        elif self.on_complete:
            record=self.on_complete(result) or result
            self.store.save_result(result)
        else:
            record=result; self.store.save_result(result)
        self.result=result; self.display_result(record)
        self._finishing=False
        return result

    def server_submission_failed(self,message):
        self._submitting=False; self._finishing=False
        self.finish_button.setEnabled(True)
        self.answer_status.setText(message)

    def complete_server_result(self,result):
        self._submitting=False;self._finishing=False;self._stop_attempt_timers();self._closed=True
        self.session["status"]="completed"
        self.store.clear_session(self.mode,self.subject,self.topic,self.source)
        self.store.save_result(result)
        self.result=result
        self.display_result(result)

    def display_result(self,record,*,return_to=None,historical=False):
        current_session=(self.result or {}).get("session_id")
        is_current=bool(current_session and record.get("session_id")==current_session and not historical)
        history_callback=None
        if is_current:
            history_callback=lambda:self.show_history(return_widget=result_page)
        elif self.mode=="exam" and not historical:
            history_callback=self.on_history
        result_page=AssessmentResultWidget(
            record, on_mistakes=(lambda:self.on_mistakes(record.get("session_id"))) if self.on_mistakes and not historical else None,
            on_repeat=self.start_new_session if is_current and self.mode=="practice" and self.source!="ai" else None,
            on_history=history_callback,on_back=(lambda:self.pages.setCurrentWidget(return_to)) if historical and return_to else None,
            on_topics=self.on_topics,
        )
        self.pages.addWidget(result_page); self.pages.setCurrentWidget(result_page)

    def start_new_session(self):
        # This is deliberately reachable only from the explicit result action.
        if self.session.get("status")!="completed" or self.result is None:return
        self.timer.stop(); self.store.clear_session(self.mode,self.subject,self.topic,self.source)
        for index in reversed(range(self.pages.count())):
            widget=self.pages.widget(index)
            if widget is not self.attempt_page: self.pages.removeWidget(widget); widget.deleteLater()
        from core.questions import select_practice_questions
        source=select_practice_questions(self.source_questions) if self.mode=="practice" and self.source=="standard" else self.source_questions[:]
        self.answers={}; self.questions=_randomized_questions(source); self.index=0
        self.question_count=len(self.questions)
        self._rebuild_navigation()
        self._elapsed_base=0; self._started_monotonic=time.monotonic(); self._last_persist=0; self._paused=False; self._closed=False
        now=datetime.now(timezone.utc).isoformat(timespec="seconds")
        self.session={"session_id":str(uuid4()),"mode":self.mode,"subject":self.subject,"topic":self.topic,"source":self.source,
            "status":"in_progress","question_count":len(self.questions),"questions":[q.as_dict() for q in self.questions],
            "answers":{},"current_index":0,"elapsed_seconds":0,"created_at":now}
        self.store.save_session(self.session); self.timer.start(); self.render_question(); self.pages.setCurrentWidget(self.attempt_page)
        self._finishing=False

    def show_history(self,return_widget=None):
        if self.session.get("status")=="in_progress":return
        if return_widget is None:
            return_widget=next((self.pages.widget(i) for i in range(self.pages.count())
                                if isinstance(self.pages.widget(i),AssessmentResultWidget)
                                and self.pages.widget(i).record.get("session_id")==((self.result or {}).get("session_id"))),
                               self.attempt_page)
        history=AssessmentHistoryWidget(
            self.store.history(mode=self.mode,subject=self.subject,topic=self.topic),
            lambda item:self.display_result(item,return_to=history,historical=True),
            on_back=lambda:self.pages.setCurrentWidget(return_widget))
        self.pages.addWidget(history); self.pages.setCurrentWidget(history)


class TheorySelfCheckWidget(QWidget):
    """Compact lesson self-check using the same question model and answer renderer."""

    def __init__(self, db, subject, topic, items, *, on_progress=None, parent=None):
        super().__init__(parent)
        self.db=db; self.subject=subject; self.topic=topic; self.on_progress=on_progress
        self.items=list(items or []); self.index=0; self.state={"index":0,"answered":0,"correct":0}
        outer=QVBoxLayout(self); outer.setContentsMargins(0,8,0,0); outer.setSpacing(10)
        frame,layout=_card("Проверка понимания · самопроверка по теории"); frame.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Maximum)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop); layout.setSpacing(10)
        self.position=QLabel(); self.position.setObjectName("Eyebrow"); layout.addWidget(self.position)
        self.prompt=MathTextWidget(""); self.prompt.setStyleSheet("font-weight:750"); layout.addWidget(self.prompt)
        self.answer_host=QWidget(); self.answer_layout=QVBoxLayout(self.answer_host); self.answer_layout.setContentsMargins(0,0,0,0); self.answer_layout.setSpacing(5); layout.addWidget(self.answer_host)
        self.feedback=QWidget(); self.feedback_layout=QVBoxLayout(self.feedback); self.feedback_layout.setContentsMargins(0,0,0,0); self.feedback.hide(); layout.addWidget(self.feedback)
        controls=QHBoxLayout(); controls.setSpacing(8)
        self.check=QPushButton("Проверить ответ"); self.check.setObjectName("Accent"); self.check.clicked.connect(self.check_answer)
        self.previous=QPushButton("← Назад"); self.previous.clicked.connect(lambda:self.move(-1))
        self.next=QPushButton("Следующий вопрос →"); self.next.clicked.connect(lambda:self.move(1)); self.next.setEnabled(False)
        controls.addWidget(self.previous); controls.addWidget(self.check); controls.addWidget(self.next); controls.addStretch(1); layout.addLayout(controls)
        self.summary=QLabel(); self.summary.setObjectName("Muted"); layout.addWidget(self.summary)
        layout.addStretch(1); outer.addWidget(frame); outer.addStretch(1)
        if self.items: self.draw()
        else:
            self._set_self_check_prompt(f"Банк вопросов для самопроверки по теме «{topic}» ещё не подготовлен.")
            self.position.hide(); self.answer_host.hide(); self.check.hide(); self.previous.hide(); self.next.hide()

    def _question(self):
        item=self.items[self.index]
        return Question(
            id=f"lesson-self-check-{self.index}",subject=self.subject,topic=self.topic,
            prompt=item["question"],answer_type=item.get("answer_type","short_text"),
            expected_answer=str(item["answer"]),explanation=item.get("explanation",""),
            options=tuple(item.get("options",[])),visualization=item.get("visualization"),image=item.get("image"),
        )

    def _clear_answer(self):
        while self.answer_layout.count():
            child=self.answer_layout.takeAt(0); widget=child.widget()
            if widget: widget.hide(); widget.setParent(None); widget.deleteLater()

    def _set_self_check_prompt(self,text):
        old=self.prompt; self.prompt_layout=old.parentWidget().layout(); self.prompt_layout.removeWidget(old); old.deleteLater()
        self.prompt=MathTextWidget(assessment_math_markup(text)); self.prompt.set_content_font_size(16); self.prompt.setStyleSheet("font-weight:750"); self.prompt_layout.insertWidget(1,self.prompt)

    def _set_feedback(self,text):
        while self.feedback_layout.count():
            item=self.feedback_layout.takeAt(0); widget=item.widget()
            if widget: widget.hide(); widget.setParent(None); widget.deleteLater()
        if text:self.feedback_layout.addWidget(MathTextWidget(assessment_math_markup(text)))

    def draw(self):
        self.state["index"]=self.index; self.question=self._question()
        self.position.setText(message("Вопрос {index} из {total}",index=self.index+1,total=len(self.items)))
        self._set_self_check_prompt(message("Вопрос {index} из {total} · {prompt}",index=self.index+1,total=len(self.items),prompt=self.question.prompt))
        self._clear_answer(); self.answer_field=_answer_input(self.question,parent=self.answer_host); self.answer_layout.addWidget(self.answer_field)
        self._set_feedback(""); self.feedback.hide(); self.check.setEnabled(True); self.check.show(); self.answer_field.setEnabled(True)
        self.previous.setEnabled(self.index>0); self.next.setEnabled(False); _bind_ui_message(self.next, "Следующий вопрос →", setter='setText')
        self.summary.setText(message("Проверено: {answered} · верно: {correct}",answered=self.state["answered"],correct=self.state["correct"]))
        self.self_check_controls={"answer":self.answer_field.input_control,"check":self.check,"next":self.next,"feedback":self.feedback,"prompt":self.prompt}
        self.self_check_state=self.state

    def check_answer(self):
        answer=self.answer_field.answer()
        if answer in (None,"",[]): self._set_feedback("Введите ответ или выберите вариант, затем проверьте его."); self.feedback.show(); return
        correct=check_question_answer(self.question,answer)
        self.state["answered"]+=1; self.state["correct"]+=int(correct)
        if self.db:
            self.db.record_attempt(self.subject,self.topic,self.question.prompt,
                _answer_display(self.question,answer),_answer_display(self.question,_expected_value(self.question)),correct,
                question_id=self.question.id, submitted_answer=_submitted_practice_answer(self.question,answer),
                topic_question_ids=[q.id for q in self.items])
        explanation=self.question.explanation
        self._set_feedback(("✓ Верно. " if correct else f"✗ Ожидаемый ответ: {_answer_display(self.question,_expected_value(self.question))}. ")+explanation)
        self.feedback.setStyleSheet("color:#65dfb1" if correct else "color:#ff9b88"); self.feedback.show()
        self.answer_field.setEnabled(False); self.check.hide(); self.next.setEnabled(True)
        if self.index==len(self.items)-1: _bind_ui_message(self.next, "Завершить самопроверку", setter='setText')
        self.summary.setText(message("Проверено: {answered} · верно: {correct}",answered=self.state["answered"],correct=self.state["correct"]))
        if self.on_progress: self.on_progress()

    def move(self,delta):
        if self.index==len(self.items)-1 and delta>0:
            if not self.next.isEnabled(): return
            self._set_self_check_prompt("Самопроверка завершена.")
            self.position.setText(message("Результат: {correct} верно из {total}",correct=self.state["correct"],total=self.state["answered"]))
            self.answer_host.hide(); self.feedback.hide(); self.check.hide(); self.next.hide(); return
        target=self.index+delta
        if 0<=target<len(self.items): self.index=target; self.draw()


class AssessmentHistoryWidget(QWidget):
    def __init__(self, records, on_open, on_back, parent=None):
        super().__init__(parent); layout=QVBoxLayout(self); layout.setContentsMargins(0,8,0,0)
        frame,box=_card("История прохождений"); layout.addWidget(frame)
        if not records:
            empty=QLabel("Завершённых прохождений пока нет."); empty.setObjectName("Muted"); box.addWidget(empty)
        for record in records:
            entry=QFrame();entry.setObjectName("Inset");entry_layout=QHBoxLayout(entry);entry_layout.setContentsMargins(10,8,10,8)
            row=QVBoxLayout(); date=record.get("finished_at","").replace("T"," ")
            total=int(record.get("total",0));correct=int(record.get("correct",0));skipped=int(record.get("skipped",sum(bool(item.get("skipped")) for item in record.get("items",[]))))
            incorrect=max(0,total-correct-skipped);elapsed=AssessmentSessionWidget._format_time(record.get("elapsed_seconds",0))
            label=QLabel(message("{date} · {percent}% · оценка {grade}",date=format_ru_datetime(record.get("finished_at")),percent=record.get("percent",0),grade=record.get("grade","—")));label.setStyleSheet("font-weight:700");label.setWordWrap(True);row.addWidget(label)
            details=QLabel(message("Правильно {correct} · ошибки {wrong} · пропущено {skipped} · время {elapsed}",correct=correct,wrong=incorrect,skipped=skipped,elapsed=elapsed));details.setObjectName("Muted");details.setWordWrap(True);row.addWidget(details)
            entry_layout.addLayout(row,1)
            view=QPushButton("Результат");view.clicked.connect(lambda _=False,item=record:on_open(item));entry_layout.addWidget(view);box.addWidget(entry)
        back=QPushButton("← Назад к результатам"); back.clicked.connect(on_back); layout.addWidget(back,0,Qt.AlignmentFlag.AlignLeft)


class AssessmentResultWidget(QWidget):
    """Summary, colored question map, and click-through answer explanations."""

    def __init__(self, record, *, on_mistakes=None, on_repeat=None, on_history=None, on_back=None, on_topics=None, parent=None):
        super().__init__(parent); self.record=record; self.on_mistakes=on_mistakes
        self.on_repeat=on_repeat; self.on_history=on_history; self.on_back=on_back; self.on_topics=on_topics
        self.setObjectName("AssessmentResults")
        outer=QVBoxLayout(self); outer.setContentsMargins(0,8,0,0); outer.setSpacing(10)
        header,hl=_card(); head=QHBoxLayout(); icon=QLabel("✓"); icon.setAlignment(Qt.AlignmentFlag.AlignCenter); icon.setFixedSize(52,52); icon.setStyleSheet("background:#10422d;color:#39df93;border-radius:26px;font-size:25px;font-weight:900"); head.addWidget(icon)
        title=QLabel("Результат теста" if record.get("mode")=="practice" else "Результат экзамена"); title.setStyleSheet("font-size:22px;font-weight:850"); head.addWidget(title,1); hl.addLayout(head)
        correct=int(record.get("correct",0)); total=int(record.get("total",0)); skipped=int(record.get("skipped",sum(bool(item.get("skipped")) for item in record.get("items",[]))))
        wrong=max(0,total-correct-skipped); percent=int(record.get("percent",round(correct*100/total) if total else 0)); grade=record.get("grade",grade_for(correct,total,GRADING))
        stats=QGridLayout(); stats.setSpacing(7)
        for index,(caption,value,color) in enumerate((("Результат",f"{percent}%","#39df93"),("Оценка",str(grade),"#00dce9"),("Правильно",str(correct),"#39df93"),("Ошибки",str(wrong),"#ff7066"),("Пропущено",str(skipped),"#a0a8b6"),("Время",AssessmentSessionWidget._format_time(record.get("elapsed_seconds",0)),"#aeb8cb"))):
            tile=QFrame(); tile.setObjectName("Inset"); tl=QVBoxLayout(tile); cap=QLabel(caption); cap.setObjectName("Muted"); val=QLabel(value); val.setStyleSheet(f"font-size:19px;font-weight:800;color:{color}"); tl.addWidget(cap); tl.addWidget(val); stats.addWidget(tile,index//6,index%6)
        hl.addLayout(stats)
        if record.get("exam_definition_id"):
            score=QLabel(message("{title} · балл: {score} · {status}",title=record.get("exam_title") or tr("Экзамен"),score=record.get("score",0),status=tr("порог пройден" if record.get("passed") else "порог не пройден")))
            score.setWordWrap(True);hl.addWidget(score)
        if record.get("mode")=="exam" and record.get("retake_available_at"):
            available=format_ru_datetime(record["retake_available_at"])
            cooldown=QLabel(message("Следующая попытка по этой дисциплине доступна {date}. Просмотр результата и истории уже открыт.",date=available))
            cooldown.setWordWrap(True); cooldown.setObjectName("Muted"); hl.addWidget(cooldown)
        actions=QHBoxLayout()
        if self.on_mistakes:
            mistakes=QPushButton("⚠  Работа над ошибками"); mistakes.setObjectName("Accent"); mistakes.clicked.connect(self.on_mistakes); actions.addWidget(mistakes)
        if self.on_repeat:
            repeat=QPushButton("↻  Повторить тест"); repeat.clicked.connect(self.on_repeat); actions.addWidget(repeat)
        if self.on_back:
            back=QPushButton("← Назад к истории"); back.clicked.connect(self.on_back); actions.addWidget(back)
        if self.on_history:
            history=QPushButton("История экзаменов" if record.get("mode")=="exam" else "История прохождений"); history.clicked.connect(self.on_history); actions.addWidget(history)
        if self.on_topics:
            return_label="К настройкам AI" if record.get("source")=="ai" else "К списку тем"
            topics=QPushButton(return_label); topics.clicked.connect(self.on_topics); actions.addWidget(topics)
        actions.addStretch(1); hl.addLayout(actions); outer.addWidget(header)

        map_frame,map_layout=_card("Разбор заданий"); self.map_grid=QGridLayout(); self.map_grid.setSpacing(5); map_layout.addLayout(self.map_grid)
        self.map_buttons=[];self.map_columns=8; self.items=list(record.get("items",[]))
        for index,item in enumerate(self.items):
            correct=bool(item.get("correct")); skipped=bool(item.get("skipped"))
            background="#124833" if correct else "#343945" if skipped else "#542d32"
            edge="#1b8959" if correct else "#596170" if skipped else "#a44549"
            color="#aaf0cc" if correct else "#c4cad3" if skipped else "#ffc0b8"
            button=QPushButton(f"{index+1}  {'✓' if correct else '—' if skipped else '×'}")
            button.setStyleSheet(f"QPushButton{{background:{background};border:1px solid {edge};border-radius:7px;color:{color};font-weight:750;padding:5px 9px}} QPushButton:hover{{border-color:#00dce9}}")
            button.clicked.connect(lambda _=False,i=index:self.show_detail(i)); self.map_grid.addWidget(button,index//8,index%8); self.map_buttons.append(button)
        outer.addWidget(map_frame)
        self.detail_frame,self.detail_layout=_card("Подробный разбор")
        self.detail_content=QVBoxLayout();self.detail_content.setSpacing(10);self.detail_layout.addLayout(self.detail_content)
        # The hosting page already supplies one vertical scroll area. Keep the summary,
        # question map and the complete explanation in that same document flow.
        self.detail_scroll=None
        outer.addWidget(self.detail_frame)
        if self.items: self.show_detail(0)
        retranslate_widgets(self,language_state.language)
        on_language_changed(self,self._refresh_result_language)

    def _refresh_result_language(self,language):
        retranslate_widgets(self,language)
        if self.items:self.show_detail(self.detail_index)

    def show_detail(self,index):
        self.detail_index=index
        while self.detail_content.count():
            item=self.detail_content.takeAt(0); widget=item.widget()
            if widget: widget.setParent(None); widget.deleteLater()
        item=self.items[index]
        data={**item,"id":item.get("question_id",str(index)),"expected_answer":item.get("expected",""),"hint":""}
        if not data.get("translations") and data.get("subject") and data.get("topic"):
            original=next((q for q in questions_for_topic(data["subject"],data["topic"]) if q.id==data["id"]),None)
            if original:
                data.update(translations=original.translations,source_language=original.source_language,
                            source_prompt=original.source_prompt)
        question=localize_question(_question_from_dict(data),language_state.language)
        prompt_box=self._detail_section("Задание")
        prompt=MathTextWidget(assessment_math_markup(f"{index+1}. {question.prompt}")); prompt.set_content_font_size(16); prompt.setStyleSheet("font-weight:750");prompt_box.addWidget(prompt)
        if question.translation_fallback:
            prompt_box.addWidget(QLabel(message("Показан исходный текст ({code})",code=question.source_language.upper())))
        if question.image or question.visualization or question.materials:
            visual_box=self._detail_section("Иллюстрации и материалы")
            _add_question_visual(visual_box,question)
        is_correct=bool(item.get("correct"))
        expected_vals=_expected_value(question)
        response_box=self._detail_section("Ваш ответ")
        if question.answer_type=="multi_choice":
            options_map={str(opt.get("id")): opt.get("text",str(opt.get("id"))) for opt in question.options}
            expected_list=expected_vals if isinstance(expected_vals,list) else [expected_vals]
            user_raw=item.get("answer")
            if isinstance(user_raw,(list,tuple,set)):
                user_ids=[str(x) for x in user_raw if str(x).strip()]
            elif isinstance(user_raw,str) and user_raw:
                user_ids=[p.strip() for p in user_raw.split("|") if p.strip()]
            else:
                user_ids=[]
            if not user_ids:
                user_text=tr("Ваш ответ: — (ответ не выбран)")
            else:
                tag=tr("зачтено" if is_correct else "не зачтено")
                user_lines=[f"• {options_map.get(uid,uid)}" for uid in user_ids]
                user_text=message("Ваш ответ ({tag}):",tag=tag)+"\n"+"\n".join(user_lines)
            user_w=MathTextWidget(lesson_math_markup(user_text))
            user_w.setStyleSheet("color:#65dfb1" if is_correct else "color:#ff9b88")
            response_box.addWidget(user_w)

            if item.get("source")!="server_exam":
                expected_lines=[f"✓ {options_map.get(eid,eid)}" for eid in expected_list]
                expected_text=message("Правильные варианты ({count} из {total}):",count=len(expected_list),total=len(question.options))+"\n"+"\n".join(expected_lines)
                expected_w=MathTextWidget(lesson_math_markup(expected_text))
                expected_w.setStyleSheet("color:#65dfb1;font-weight:650")
                expected_box=self._detail_section("Правильный ответ");expected_box.addWidget(expected_w)
        else:
            user_answer_str=_answer_display(question,item.get("answer"))
            answer_title=tr("Ваш ответ: " if is_correct else "Ваш ответ (не зачтено): ")
            answer=MathTextWidget(lesson_math_markup(answer_title+user_answer_str))
            answer.setStyleSheet("color:#65dfb1" if is_correct else "color:#ff9b88")
            response_box.addWidget(answer)
            if item.get("source")!="server_exam":
                expected=MathTextWidget(lesson_math_markup(tr("Правильный ответ: ")+_answer_display(question,expected_vals)))
                expected.setStyleSheet("color:#65dfb1;font-weight:650")
                expected_box=self._detail_section("Правильный ответ");expected_box.addWidget(expected)
        result_box=self._detail_section("Результат")
        skipped=bool(item.get("skipped"));result_text="Пропущено" if skipped else "Ответ верный" if is_correct else "Ответ неверный"
        result=QLabel(tr(result_text));result.setWordWrap(True);result.setStyleSheet("font-weight:800;color:"+("#65dfb1" if is_correct else "#aeb8cb" if skipped else "#ff9b88"));result_box.addWidget(result)
        explanation_box=self._detail_section("Подробное объяснение")
        _add_explanation_content(explanation_box,question.explanation)

    def _detail_section(self,title):
        frame,layout=_card(title);layout.setSpacing(8);self.detail_content.addWidget(frame);return layout

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if not hasattr(self,"map_grid") or not self.map_buttons:return
        columns=max(1,min(8,(event.size().width()-56)//72))
        if columns==self.map_columns:return
        self.map_columns=columns
        while self.map_grid.count():self.map_grid.takeAt(0)
        for index,button in enumerate(self.map_buttons):self.map_grid.addWidget(button,index//columns,index%columns)


class MistakeReviewItem(QFrame):
    def __init__(self, db, store, mistake, on_resolved=None, parent=None):
        super().__init__(parent); self.db=db; self.store=store; self.mistake=mistake; self.on_resolved=on_resolved
        self.setObjectName("Card"); layout=QVBoxLayout(self); layout.setContentsMargins(14,12,14,14); layout.setSpacing(8)
        question_data=mistake["question"]; self._source_question=_question_from_dict({**question_data,"id":question_data.get("question_id",mistake.get("question_id")),"expected_answer":question_data.get("expected",question_data.get("expected_answer",""))})
        self.question=localize_question(self._source_question,language_state.language)
        self._card_layout=layout; self._feedback_kind=None
        self.heading=QLabel(f"{tr(mistake.get('subject'))} · {topic_title(mistake.get('subject'),mistake.get('topic'))}"); self.heading.setObjectName("Eyebrow"); layout.addWidget(self.heading)
        state_text={"open":"Не исправлено","later":"Повторить позже","resolved":"Исправлено"}.get(mistake.get("status"),"Не исправлено")
        self.state_badge=QLabel(); bind_message(self.state_badge,state_text); self.state_badge.setObjectName("Muted"); layout.addWidget(self.state_badge)
        self.prompt=MathTextWidget(assessment_math_markup(self.question.prompt)); self.prompt.set_content_font_size(17); self.prompt.setStyleSheet("font-weight:750"); layout.addWidget(self.prompt)
        _add_question_visual(layout,self.question)
        self.previous=QLabel(); bind_message(self.previous,"Последний ответ: {answer}",answer=lambda:_answer_display(self.question,mistake.get("last_answer"))); self.previous.setObjectName("Muted"); self.previous.setWordWrap(True); layout.addWidget(self.previous)
        if mistake.get("status")=="resolved":
            self.expected=QLabel(); bind_message(self.expected,"Правильный ответ: {answer}",answer=lambda:_answer_display(self.question,_expected_value(self.question))); self.expected.setWordWrap(True); self.expected.setStyleSheet("color:#65dfb1;font-weight:650"); layout.addWidget(self.expected)
            self.explanation=MathTextWidget(assessment_math_markup(tr("Объяснение: ")+self.question.explanation)); self.explanation.set_content_font_size(16); layout.addWidget(self.explanation)
            self.input=None; self.feedback=None; self.check=None; self.resolve=None; self.defer=None
            on_language_changed(self,self._change_language)
            return
        self.input=_answer_input(self.question,None,self); layout.addWidget(self.input)
        self.feedback=QWidget(); self.feedback_layout=QVBoxLayout(self.feedback); self.feedback_layout.setContentsMargins(0,0,0,0); layout.addWidget(self.feedback)
        row=QHBoxLayout(); self.check=QPushButton("Проверить ответ"); self.check.setObjectName("Accent"); row.addWidget(self.check)
        self.resolve=QPushButton("Отметить исправленной"); self.resolve.hide(); row.addWidget(self.resolve)
        self.defer=QPushButton("Повторить позже" if mistake.get("status")=="open" else "Вернуть в «Не исправлено»")
        row.addWidget(self.defer); row.addStretch(1); layout.addLayout(row)
        self.check.clicked.connect(self.check_answer); self.resolve.clicked.connect(self.resolve_mistake); self.defer.clicked.connect(self.defer_or_reopen)
        self._last_correct=False
        on_language_changed(self,self._change_language)

    def _change_language(self, language):
        self.question=localize_question(self._source_question,language)
        subject=self.mistake.get("subject"); topic=self.mistake.get("topic")
        self.heading.setText(f"{tr(subject)} · {topic_title(subject,topic)}")
        self.prompt.set_text(assessment_math_markup(self.question.prompt))
        bind_message(self.previous,"Последний ответ: {answer}",answer=lambda:_answer_display(self.question,self.mistake.get("last_answer")))
        if self.input is None:
            bind_message(self.expected,"Правильный ответ: {answer}",answer=lambda:_answer_display(self.question,_expected_value(self.question)))
            self.explanation.set_text(assessment_math_markup(tr("Объяснение: ")+self.question.explanation))
            return
        answer=self.input.answer()
        previous=self.input
        self.input=_answer_input(self.question,answer,self)
        self._card_layout.replaceWidget(previous,self.input)
        previous.hide(); previous.deleteLater()
        if self._last_correct:
            controls=self.input.input_control
            for control in controls if isinstance(controls,list) else [controls]:
                control.setEnabled(False)
        if self._feedback_kind is not None:
            self._render_feedback()

    def _render_feedback(self):
        if self._feedback_kind:
            prefix=tr("✓ Верно. Ошибка исправлена — подтвердите закрытие.")
        else:
            prefix=message("✗ Пока неверно. Правильный ответ: {answer}. ",answer=_answer_display(self.question,_expected_value(self.question)))
        self._set_feedback(prefix+self.question.explanation)

    def check_answer(self):
        answer=self.input.answer();
        if answer in (None,"",[]): self._set_feedback("Сначала введите ответ или выберите вариант."); return
        correct=check_question_answer(self.question,answer); self._last_correct=correct
        self.store.update_mistake_attempt(self.mistake["mistake_id"],answer)
        expected=_answer_display(self.question,_expected_value(self.question))
        self._feedback_kind=correct
        self._render_feedback()
        self.feedback.setStyleSheet("color:#65dfb1" if correct else "color:#ff9b88")
        self.resolve.setVisible(correct)
        # Keep a wrong answer editable so the learner can try again. Correct answers
        # stay visible for review until explicitly marked as fixed.
        if correct:
            if isinstance(self.input.input_control,list):
                for control in self.input.input_control: control.setEnabled(False)
            else: self.input.input_control.setEnabled(False)
            self.check.setEnabled(False)

    def resolve_mistake(self):
        if not self._last_correct: return
        self.store.resolve_mistake(self.mistake["mistake_id"])
        self._set_feedback("Задание отмечено исправленным."); self.resolve.setEnabled(False)
        if self.on_resolved: self.on_resolved(self.mistake["mistake_id"])

    def defer_or_reopen(self):
        if self.mistake.get("status")=="later": self.store.reopen_mistake(self.mistake["mistake_id"])
        else: self.store.defer_mistake(self.mistake["mistake_id"])
        if self.on_resolved: self.on_resolved(self.mistake["mistake_id"])

    def _set_feedback(self,text):
        while self.feedback_layout.count():
            item=self.feedback_layout.takeAt(0); widget=item.widget()
            if widget: widget.hide(); widget.setParent(None); widget.deleteLater()
        message=MathTextWidget(lesson_math_markup(text)); message.setStyleSheet("color:#65dfb1" if "✓" in text else "color:#ff9b88"); self.feedback_layout.addWidget(message)


class MistakesWidget(QWidget):
    def __init__(self, db, *, subject=None, topic=None, session_id=None, parent=None):
        super().__init__(parent); self.db=db; self.store=AssessmentStore(db); self.initial_subject=subject; self.initial_topic=topic; self.session_id=session_id
        self.setObjectName("MistakesWorkspace"); self._build()

    def _build(self):
        outer=QVBoxLayout(self); outer.setContentsMargins(0,8,0,0); outer.setSpacing(10)
        header,_=_card("Работа над ошибками"); outer.addWidget(header)
        filters=QHBoxLayout(); filters.addWidget(QLabel("Дисциплина")); self.subject_filter=QComboBox(); self.subject_filter.addItem("Все дисциплины",None)
        for item in SUBJECTS: self.subject_filter.addItem(item["name"],item["name"])
        bind_combo(self.subject_filter,lambda value,_:tr(value) if value else tr("Все дисциплины"))
        filters.addWidget(self.subject_filter,1); filters.addWidget(QLabel("Тема")); self.topic_filter=QComboBox(); self.topic_filter.addItem("Все темы",None); filters.addWidget(self.topic_filter,1)
        filters.addWidget(QLabel("Статус")); self.status_filter=QComboBox()
        for label,value in (("Не исправлено","open"),("Повторить позже","later"),("Исправлено","resolved"),("Все статусы",None)): self.status_filter.addItem(label,value)
        status_names={"open":"Не исправлено","later":"Повторить позже","resolved":"Исправлено",None:"Все статусы"}
        bind_combo(self.status_filter,lambda value,_:tr(status_names[value]))
        bind_combo(self.topic_filter,lambda value,_:topic_title(*value) if value else tr("Все темы"))
        filters.addWidget(self.status_filter,1); outer.addLayout(filters)
        if self.initial_subject and self.subject_filter.findData(self.initial_subject)>=0: self.subject_filter.setCurrentIndex(self.subject_filter.findData(self.initial_subject))
        self.subject_filter.currentIndexChanged.connect(self._update_topics)
        self.topic_filter.currentIndexChanged.connect(self.refresh)
        self.status_filter.currentIndexChanged.connect(self.refresh)
        self.scroll=QScrollArea(); self.scroll.setWidgetResizable(True); self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.list_host=QWidget(); self.list_layout=QVBoxLayout(self.list_host); self.list_layout.setContentsMargins(0,0,0,0); self.list_layout.setSpacing(9); self.scroll.setWidget(self.list_host); outer.addWidget(self.scroll,1)
        if self.session_id:
            note=QLabel("Показаны ошибки и пропуски именно выбранного теста."); note.setObjectName("Muted"); outer.insertWidget(1,note)
        self._update_topics()

    def _update_topics(self,*_):
        subject=self.subject_filter.currentData(); old=self.topic_filter.blockSignals(True); self.topic_filter.clear(); self.topic_filter.addItem("Все темы",None)
        for item in SUBJECTS:
            if subject is None or item["name"]==subject:
                for topic in item["topics"]: self.topic_filter.addItem(topic,(item["name"],topic))
        if self.initial_topic:
            index=self.topic_filter.findData((self.initial_subject,self.initial_topic))
            if index>=0: self.topic_filter.setCurrentIndex(index)
            self.initial_topic=None
        bind_combo(self.topic_filter,lambda value,_:topic_title(*value) if value else tr("Все темы"))
        self.topic_filter.blockSignals(old); self.refresh()

    def refresh(self,*_):
        while self.list_layout.count():
            item=self.list_layout.takeAt(0); widget=item.widget()
            if widget: widget.setParent(None); widget.deleteLater()
        subject=self.subject_filter.currentData(); topic_value=self.topic_filter.currentData(); topic=topic_value[1] if topic_value else None
        status=self.status_filter.currentData()
        rows=self.store.mistakes(status=status,subject=subject,topic=topic,session_id=self.session_id)
        self.count_label=QLabel(); bind_message(self.count_label,"Заданий: {count}",count=len(rows)); self.count_label.setObjectName("Muted"); self.list_layout.addWidget(self.count_label)
        if not rows:
            empty=QLabel("В выбранном разделе нет неисправленных ошибок."); empty.setWordWrap(True); empty.setObjectName("Muted"); self.list_layout.addWidget(empty)
        for mistake in rows:
            item=MistakeReviewItem(self.db,self.store,mistake,on_resolved=lambda _id:self.refresh()); self.list_layout.addWidget(item)
        self.list_layout.addStretch(1)

