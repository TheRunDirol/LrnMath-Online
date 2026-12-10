"""Offline reader for the published catalogue cached in this account's SQLite."""
import base64
import math
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (QVBoxLayout,QHBoxLayout,QComboBox,QLabel,QScrollArea,
                                QWidget,QLineEdit,QPushButton,QCheckBox,QTableWidget,
                                QTableWidgetItem,QSlider)
from ui.assessment import QuestionImage
from ui.formula_widget import FormulaWidget
from ui.math_text import MathTextWidget


FUNCTIONS = {"linear": lambda x: x, "quadratic": lambda x: x*x, "sin": math.sin, "cos": math.cos}


def add_image(layout, source):
    if not isinstance(source, str):
        return
    header, _, data = source.partition(",")
    if header in ("data:image/jpeg;base64", "data:image/png;base64", "data:image/webp;base64"):
        try:
            raw = base64.b64decode(data, validate=True)
        except ValueError:
            return
        pixmap = QPixmap()
        if pixmap.loadFromData(raw):
            layout.addWidget(QuestionImage(pixmap))
    elif QUrl(source).scheme() == "https":
        link = QPushButton("Открыть изображение")
        link.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(source)))
        layout.addWidget(link)


def add_graph(layout, name, interactive):
    evaluate = FUNCTIONS.get(name)
    if evaluate is None:
        return
    figure = Figure(figsize=(4, 2.4), layout="constrained")
    canvas = FigureCanvasQTAgg(figure)
    axes = figure.add_subplot()
    axes.grid(True, alpha=.3)
    axes.axhline(0, color="#7892a6", linewidth=.7)
    axes.axvline(0, color="#7892a6", linewidth=.7)
    values = [index / 20 for index in range(-60, 61)]
    line, = axes.plot(values, [evaluate(x) for x in values], color="#049eae")
    layout.addWidget(canvas)
    if interactive:
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(-12, 12)
        slider.setValue(4)
        slider.setAccessibleName("Коэффициент функции")
        def update(value):
            line.set_ydata([value / 4 * evaluate(x) for x in values])
            axes.relim()
            axes.autoscale_view()
            canvas.draw_idle()
        slider.valueChanged.connect(update)
        layout.addWidget(QLabel("Коэффициент функции"))
        layout.addWidget(slider)


def render_blocks(layout, blocks):
    for block in blocks:
        kind = block.get("type")
        if kind in {"heading", "text", "definition"}:
            source = block.get("text", "")
            if kind == "definition":
                source = f"**{block.get('term', '')}**\n{source}"
            elif kind == "heading":
                source = "## " + source
            layout.addWidget(MathTextWidget(source))
        elif kind == "formula":
            formula = block.get("latex", "")
            layout.addWidget(FormulaWidget(formula, formula, display=True))
        elif kind == "image":
            add_image(layout, block.get("url"))
        elif kind == "video" and QUrl(block.get("url", "")).scheme() == "https":
            button = QPushButton("Открыть видео")
            button.clicked.connect(lambda _, url=block["url"]: QDesktopServices.openUrl(QUrl(url)))
            layout.addWidget(button)
        elif kind == "table":
            rows = block.get("rows", [])
            table = QTableWidget(max(0, len(rows) - 1), max(map(len, rows), default=0))
            if rows:
                table.setHorizontalHeaderLabels(rows[0])
            table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
            for i, row in enumerate(rows[1:]):
                for j, value in enumerate(row):
                    table.setItem(i, j, QTableWidgetItem(value))
            layout.addWidget(table)
        elif kind in {"graph", "module"}:
            add_graph(layout, block.get("function"), kind == "module")
        elif kind == "python":
            code = QLabel(block.get("code", ""))
            code.setTextFormat(Qt.TextFormat.PlainText)
            code.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            code.setWordWrap(True)
            layout.addWidget(code)
        elif kind in {"example", "checkpoint"}:
            layout.addWidget(MathTextWidget(block.get("text", "")))
            answer = MathTextWidget(block.get("solution" if kind == "example" else "answer", ""))
            answer.hide()
            toggle = QPushButton("Показать ответ")
            toggle.setCheckable(True)
            toggle.toggled.connect(answer.setVisible)
            layout.addWidget(toggle)
            layout.addWidget(answer)

class PublishedMaterials(QWidget):
    PAGE_SIZE = 20

    def __init__(self, db, sync, subject, topic, *, questions=False, parent=None):
        super().__init__(parent)
        self.db,self.sync=db,sync
        self.subject, self.topic = subject, topic
        self.prefix = "questions:" if questions else "lessons:"
        self.page = 0
        layout=QVBoxLayout(self)
        toolbar = QHBoxLayout()
        self.select=QComboBox()
        toolbar.addWidget(self.select, 1)
        self.previous = QPushButton("Назад")
        self.next = QPushButton("Далее")
        self.pagination = QLabel()
        toolbar.addWidget(self.previous)
        toolbar.addWidget(self.pagination)
        toolbar.addWidget(self.next)
        layout.addLayout(toolbar)
        self.scroll=QScrollArea()
        self.scroll.setWidgetResizable(True)
        layout.addWidget(self.scroll)
        self.select.currentIndexChanged.connect(self.render)
        self.previous.clicked.connect(lambda: self.change_page(-1))
        self.next.clicked.connect(lambda: self.change_page(1))
        self.refresh()

    def refresh(self):
        items = self.db.get_json_setting("online:catalog", {}) or {}
        rows = [value["record"] for key, value in items.items() if key.startswith(self.prefix)
                and value["record"]["subject"] == self.subject and value["record"]["topic"] == self.topic]
        new_rows = sorted(rows, key=lambda row: (row.get("position", 0), row["title"], row["id"]))
        if getattr(self, "rows", None) == new_rows:
            return
        selected = (self.select.currentData() or {}).get("id")
        self.rows = new_rows
        selected_index = next((i for i, row in enumerate(self.rows) if row["id"] == selected), None)
        if selected_index is not None:
            self.page = selected_index // self.PAGE_SIZE
        self.change_page(0, selected)

    def change_page(self, direction, selected=None):
        total = max(1, (len(self.rows) + self.PAGE_SIZE - 1) // self.PAGE_SIZE)
        self.page = max(0, min(total - 1, self.page + direction))
        start = self.page * self.PAGE_SIZE
        self.select.blockSignals(True)
        self.select.clear()
        for row in self.rows[start:start + self.PAGE_SIZE]:
            self.select.addItem(row["title"], row)
            if row["id"] == selected:
                self.select.setCurrentIndex(self.select.count() - 1)
        self.select.blockSignals(False)
        self.select.setEnabled(bool(self.rows))
        self.pagination.setText(f"{self.page + 1} / {total}")
        self.previous.setEnabled(self.page > 0)
        self.next.setEnabled(self.page + 1 < total)
        for widget in (self.pagination, self.previous, self.next):
            widget.setVisible(total > 1)
        self.render()

    def render(self,*_):
        host=QWidget()
        box=QVBoxLayout(host)
        self.scroll.setWidget(host)
        def text(value):
            label=QLabel(str(value))
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            box.addWidget(label)
        row=self.select.currentData()
        if not row:
            text("Опубликованных материалов пока нет. Проверьте синхронизацию.")
            return
        text(row["title"])
        content=row.get("content") or {}
        if isinstance(content.get("blocks"), list):
            render_blocks(box, content["blocks"])
        else:
            for field in ("definition", "explanation", "body"):
                if isinstance(content.get(field), str) and content[field]:
                    box.addWidget(MathTextWidget(content[field]))
            for formula in content.get("formulas",row.get("formulas",[])):
                if isinstance(formula,str):box.addWidget(FormulaWidget(formula,formula))
                elif isinstance(formula, dict) and formula.get("type") == "graph":
                    add_graph(box, formula.get("function"), False)
                elif isinstance(formula,dict):
                    latex=formula.get("latex","")
                    box.addWidget(FormulaWidget(latex,formula.get("plain_text") or latex))
            for src in content.get("images",[])+[row.get("image")]:
                add_image(box, src)
        if row.get("kind"):
            if row.get("hint"):text(row["hint"])
            choices=[]
            if row["kind"]=="multi_choice":
                for option in row["options"]:
                    check=QCheckBox(option);box.addWidget(check);choices.append(check)
                answer=lambda:[c.text() for c in choices if c.isChecked()]
            elif row["kind"]=="choice":
                field=QComboBox();field.addItems(row["options"]);box.addWidget(field);answer=field.currentText
            elif row["kind"] == "matching":
                fields = {}
                for left in row["options"]:
                    select = QComboBox()
                    select.addItem("Выберите пару", "")
                    for right in row.get("match_choices", []):
                        select.addItem(right, right)
                    text(left)
                    box.addWidget(select)
                    fields[left] = select
                def answer():
                    values = {left: select.currentData() for left, select in fields.items()}
                    return values if values and all(values.values()) else None
            else:
                field=QLineEdit();field.setPlaceholderText("Ваш ответ");box.addWidget(field);answer=field.text
            send=QPushButton("Сохранить ответ");box.addWidget(send)
            def save():
                value=answer()
                if not value:return
                owner=self.db.get_json_setting("online:active_user_id")
                if not owner:return
                with self.db.conn:
                    self.db._queue_online_event("attempt", {
                        "question_id": row["id"], "subject": row["subject"], "topic": row["topic"],
                        "prompt": row["title"], "answer": value, "server_grading_only": True,
                    })
                send.setDisabled(True);text("Ответ сохранён для проверки на сервере.");self.sync()
            send.clicked.connect(save)
        else:
            done = QPushButton("Отметить урок изученным")
            saved = self.db.conn.execute("SELECT confirmed FROM online_lesson_progress WHERE lesson_id=?", (row["id"],)).fetchone()
            if saved and saved["confirmed"] >= 0:
                done.setText("Урок завершён" if saved["confirmed"] else "Ожидает синхронизации")
                done.setEnabled(False)
            def finish():
                if self.db.complete_lesson(row["id"]):
                    done.setText("Ожидает синхронизации")
                    done.setEnabled(False)
                    self.sync()
            done.clicked.connect(finish)
            box.addWidget(done)
        box.addStretch()
