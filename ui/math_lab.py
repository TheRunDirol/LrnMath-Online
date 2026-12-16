"""Responsive Math Lab with bounded graph viewports and a teaching solver."""
from ui.i18n import bind_message as _bind_ui_message, tr as _ui_tr

import json
import re
from ui.i18n import bind_combo, bind_message, format_datetime as format_ru_datetime, language_state, message, on_language_changed, retranslate_widgets, solver_text, tr
from datetime import datetime

import numpy as np
from PySide6.QtCore import Qt, QSize, QTimer
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit,
    QPushButton, QScrollArea, QSplitter, QTabWidget, QToolButton, QVBoxLayout,
    QWidget, QSizePolicy,
)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure

from core.math_engine import X, Y, calculate, parse_expression, parse_real_number
from core.solver import OPERATIONS, Solution, solve
from core.solver.explanations import RULES
from graph.plotting import sample_2d, sample_3d
from ui.math_viewport import MathPlotViewport
from ui.geometry_3d import Geometry3DWidget
from ui.i18n import tr
from core.preferences import load_preferences
from ui.style import adapt_inline_stylesheet


EXAMPLES = [
    ("x²", "simplify", "x^2"), ("sin(x)", "simplify", "sin(x)"),
    ("Уравнение", "linear_equation", "2*x + 5 = 13"),
    ("Производная", "derivative", "x^3 + 2*x^2 - 5*x + 1"),
    ("Интеграл", "integral", "3*x^2 + 4*x"),
    ("Сокращение", "simplify", "(x^2 - 1)/(x - 1)"),
    ("Система", "linear_system", "2*x + y = 5; x - y = 1"),
    ("Матрица", "determinant", "[[1, 2], [3, 4]]"),
]


def _card(title=None, parent=None):
    frame = QFrame(parent); frame.setObjectName("Card")
    layout = QVBoxLayout(frame); layout.setContentsMargins(14, 12, 14, 14); layout.setSpacing(9)
    if title:
        label = bind_message(QLabel(),title); label.setStyleSheet("font-size:14px;font-weight:750"); layout.addWidget(label)
    return frame, layout


def _configure_axes(ax, grid=True, show_axes=True):
    app=QApplication.instance(); light=bool(app and app.property("_lrnmath_theme")=="light")
    ax.set_facecolor("#fffdf9" if light else "#11141c")
    ax.tick_params(colors="#33444e" if light else "#aeb8cb", labelsize=9)
    for spine in ax.spines.values(): spine.set_color("#aeb8ba" if light else "#3a4150")
    ax.grid(grid, color="#8ca2ac" if light else "#64708a", alpha=.3 if light else .22, linewidth=.7)
    if show_axes:
        ax.axhline(0, color="#506675" if light else "#d8deeb", linewidth=.8, alpha=.8)
        ax.axvline(0, color="#506675" if light else "#d8deeb", linewidth=.8, alpha=.8)


class MathLabWidget(QWidget):
    HISTORY_KEY = "math_lab_solver_history_v1"
    HISTORY_LIMIT = 30

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self.setObjectName("MathLabWorkspace")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.viewports = []
        self.splitters = []
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        layout = QVBoxLayout(self); layout.setContentsMargins(0, 0, 0, 0); layout.addWidget(self.tabs)
        self.tabs.addTab(self._graph_tab(is_3d=False), "∿  2D График")
        self.tabs.addTab(self._graph_tab(is_3d=True), "⬡  3D Поверхность")
        self.tabs.addTab(self._solver_tab(), "▦  Вычисления")
        geometry_placeholder=QWidget(); placeholder_layout=QVBoxLayout(geometry_placeholder)
        placeholder_note=QLabel("3D-сцена подготовится при первом открытии этой вкладки."); placeholder_note.setObjectName("Muted"); placeholder_layout.addWidget(placeholder_note)
        self.geometry3d=None
        self.tabs.addTab(geometry_placeholder, "⬡  3D Геометрия")
        self.tabs.currentChanged.connect(self._ensure_geometry3d)
        self.tabs.currentChanged.connect(lambda _index: QTimer.singleShot(0,self._adapt_current_splitters))
        retranslate_widgets(self,language_state.language)
        on_language_changed(self,lambda language:retranslate_widgets(self,language))

    def minimumSizeHint(self):
        # Do not let a Matplotlib figure's nominal 8-inch width constrain the app.
        return QSize(0, 0)

    def resizeEvent(self, event):
        self.adapt_to_width(event.size().width())
        QTimer.singleShot(0, lambda width=self.width(): self.adapt_to_width(width))
        super().resizeEvent(event)

    def adapt_to_width(self, width):
        vertical = width < 900
        for splitter in self.findChildren(QSplitter):
            splitter.setOrientation(Qt.Orientation.Vertical if vertical else Qt.Orientation.Horizontal)
            extent=splitter.height() if vertical else splitter.width()
            if extent>0:
                splitter.setSizes([max(1,int(extent*.3)),max(1,int(extent*.7))])
        height = 310 if width < 700 else 440
        for viewport in self.viewports:
            viewport.setFixedHeight(height)
            viewport.canvas.setMaximumHeight(height - 34)
        if self.geometry3d is not None:
            self.geometry3d.set_viewport_height(min(height, 420))

    def _adapt_current_splitters(self):
        self.adapt_to_width(self.width())

    def _ensure_geometry3d(self,index):
        if index==3 and self.geometry3d is None:
            widget=Geometry3DWidget(self.db); self.geometry3d=widget
            self.tabs.removeTab(index); self.tabs.insertTab(index,widget,"⬡  3D Геометрия"); self.tabs.setCurrentIndex(index)
            retranslate_widgets(self,language_state.language)
            self.adapt_to_width(self.width())

    def _workspace_split(self, left, right):
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False); split.setHandleWidth(7)
        left.setMinimumWidth(0); right.setMinimumWidth(0)
        left_scroll=QScrollArea(); left_scroll.setWidgetResizable(True); left_scroll.setFrameShape(QFrame.Shape.NoFrame)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff); left_scroll.setWidget(left)
        split.addWidget(left_scroll); split.addWidget(right); split.setStretchFactor(0, 3); split.setStretchFactor(1, 7)
        split.setSizes([330, 770])
        self.splitters.append(split)
        return split

    def _graph_tab(self, is_3d):
        page = QWidget(); outer = QVBoxLayout(page); outer.setContentsMargins(0, 10, 0, 0)
        left, controls = _card("Построение поверхности" if is_3d else "Параметры графика")
        expression_title = QLabel("z = f(x, y)" if is_3d else "f(x)"); expression_title.setObjectName("Muted")
        controls.addWidget(expression_title)
        expression = QLineEdit("sin(x)*cos(y)" if is_3d else "sin(x) + x^2")
        expression.setClearButtonEnabled(True); expression.setMinimumHeight(40)
        _bind_ui_message(expression, "Введите математическое выражение", setter='setPlaceholderText')
        controls.addWidget(expression)
        ranges = QGridLayout(); ranges.addWidget(QLabel("Диапазон X"),0,0)
        low = QDoubleSpinBox(); low.setRange(-100, 100); low.setValue(-5); low.setDecimals(1)
        high = QDoubleSpinBox(); high.setRange(-100, 100); high.setValue(5); high.setDecimals(1)
        ranges.addWidget(low,0,1); ranges.addWidget(high,0,2)
        if is_3d:
            ranges.addWidget(QLabel("Диапазон Y"),1,0)
            low_y = QDoubleSpinBox(); low_y.setRange(-100,100); low_y.setValue(-5); low_y.setDecimals(1)
            high_y = QDoubleSpinBox(); high_y.setRange(-100,100); high_y.setValue(5); high_y.setDecimals(1)
            ranges.addWidget(low_y,1,1); ranges.addWidget(high_y,1,2)
        else:
            low_y = high_y = None
        controls.addLayout(ranges)
        grid_check = QCheckBox("Координатная сетка"); grid_check.setChecked(True); controls.addWidget(grid_check)
        axes_check = QCheckBox("Оси координат"); axes_check.setChecked(True); controls.addWidget(axes_check)
        build = QPushButton("▶  Построить график"); build.setObjectName("Accent"); controls.addWidget(build)
        status = QLabel("Выберите пример или введите выражение."); status.setObjectName("Muted"); status.setWordWrap(True); controls.addWidget(status)
        examples_frame, examples_layout = _card("Быстрые примеры")
        example_grid = QGridLayout(); examples_layout.addLayout(example_grid)
        example_items = [("sin(x)", "sin(x)"), ("cos(x)", "cos(x)"), ("x²", "x^2"), ("eˣ", "exp(x)"),
                         ("ln(x)", "log(x)"), ("√x", "sqrt(x)"), ("|x|", "abs(x)"), ("1/(1+x²)", "1/(1+x^2)")]
        for index, (label, formula) in enumerate(example_items):
            button = QPushButton(label); button.setMinimumHeight(32)
            button.clicked.connect(lambda _=False, value=formula: expression.setText(value))
            example_grid.addWidget(button, index // 2, index % 2)
        controls.addWidget(examples_frame)
        controls.addStretch(1)

        right, plot_layout = _card("Поверхность функции" if is_3d else "График функции")
        heading = QHBoxLayout(); badge=QLabel("⬡" if is_3d else "∿"); badge.setStyleSheet("font-size:20px;color:#00dce9;background:#10252c;padding:8px;border-radius:8px"); heading.addWidget(badge)
        chart_title = QLabel("3D поверхность" if is_3d else "График функции"); chart_title.setStyleSheet("font-size:17px;font-weight:750"); heading.addWidget(chart_title)
        subtitle = QLabel(expression.text()); subtitle.setObjectName("PlotExpression"); subtitle.setStyleSheet("color:#9299a9"); heading.addWidget(subtitle,1); plot_layout.addLayout(heading)
        app=QApplication.instance();light=bool(app and app.property("_lrnmath_theme")=="light")
        figure = Figure(figsize=(8, 4.6), facecolor="#fffdf9" if light else "#11141c"); canvas = FigureCanvasQTAgg(figure)
        viewport = MathPlotViewport(canvas,height=440); self.viewports.append(viewport); plot_layout.addWidget(viewport)
        metrics = QLabel("Параметры и вычисленные значения появятся после построения."); metrics.setWordWrap(True); metrics.setObjectName("Muted")
        metrics.setStyleSheet("background:#11141c;border:1px solid #252936;border-radius:9px;padding:12px")
        plot_layout.addWidget(metrics)
        build.clicked.connect(lambda: self._draw_plot(is_3d, expression, low, high, low_y, high_y, grid_check, axes_check, status, canvas, figure, viewport, metrics, subtitle))
        expression.returnPressed.connect(build.click)
        splitter = self._workspace_split(left, right); outer.addWidget(splitter, 1)
        return page

    def _draw_plot(self, is_3d, expression, low, high, low_y, high_y, grid_check, axes_check,
                   status, canvas, figure, viewport, metrics, subtitle_label):
        try:
            app=QApplication.instance();light=bool(app and app.property("_lrnmath_theme")=="light")
            figure.patch.set_facecolor("#fffdf9" if light else "#11141c")
            xmin, xmax = low.value(), high.value()
            if xmin >= xmax: raise ValueError("Верхняя граница X должна быть больше нижней.")
            source=expression.text().strip()
            signature=(is_3d,source,xmin,xmax,low_y.value() if is_3d else None,high_y.value() if is_3d else None,grid_check.isChecked(),axes_check.isChecked(),light)
            if getattr(canvas,"_lrnmath_signature",None)==signature and figure.axes:
                _bind_ui_message(status, "График уже построен для этих параметров.", setter='setText'); return
            figure.clear()
            if is_3d:
                ymin, ymax = low_y.value(), high_y.value()
                if ymin >= ymax: raise ValueError("Верхняя граница Y должна быть больше нижней.")
                xx, yy, zz = sample_3d(source, low=min(xmin,ymin), high=max(xmax,ymax), count=45, x_range=(xmin,xmax), y_range=(ymin,ymax))
                axis = figure.add_subplot(111, projection="3d")
                axis.plot_surface(xx, yy, zz, cmap="winter", linewidth=0, antialiased=True, alpha=.92)
                axis.set_xlim(xmin,xmax); axis.set_ylim(ymin,ymax); axis.set_xlabel("x"); axis.set_ylabel("y"); axis.set_zlabel("z")
                axis.xaxis.label.set_color("#33444e" if light else "#dce4f2"); axis.yaxis.label.set_color("#33444e" if light else "#dce4f2"); axis.zaxis.label.set_color("#33444e" if light else "#dce4f2")
                axis.tick_params(colors="#33444e" if light else "#aeb8cb",labelsize=8); axis.set_facecolor("#fffdf9" if light else "#11141c")
                finite = zz[np.isfinite(zz)]
                metrics.setText(f"Сетка: {zz.shape[0]} × {zz.shape[1]}   ·   z min = {finite.min():.4g}   ·   z max = {finite.max():.4g}" if finite.size else "На выбранном диапазоне нет конечных значений.")
            else:
                xx, yy = sample_2d(source, low=xmin, high=xmax, count=500)
                axis = figure.add_subplot(111); axis.plot(xx, yy, color="#00dce9", linewidth=2.4, label=f"f(x) = {source}")
                axis.set_xlim(xmin,xmax); _configure_axes(axis,grid_check.isChecked(),axes_check.isChecked())
                axis.legend(loc="upper right",facecolor="#fffdf9" if light else "#171a24",edgecolor="#c9c1b7" if light else "#343d4f",labelcolor="#17242d" if light else "#eef3ff",fontsize=9)
                try:
                    value = parse_expression(source).subs(X,2)
                    slope = parse_expression(source).diff(X).subs(X,2)
                    metrics.setText(f"f(2) = {sp_n(value)}     ·     f′(2) = {sp_n(slope)}     ·     x ∈ [{xmin:g}, {xmax:g}]")
                except Exception: bind_message(metrics,"Диапазон X: [{min}, {max}] · Функция построена по безопасному математическому парсеру.",min=f"{xmin:g}",max=f"{xmax:g}")
            subtitle_label.setText(source)
            if is_3d:
                axis.grid(grid_check.isChecked())
                axis.set_axis_on() if axes_check.isChecked() else axis.set_axis_off()
            figure.tight_layout(pad=1.4); viewport.set_axes(axis); canvas.draw_idle(); canvas._lrnmath_signature=signature
            _bind_ui_message(status, "График построен. Масштаб меняется внутри области просмотра.", setter='setText'); status.setStyleSheet("color:#65dfb1")
        except Exception as exc:
            status.setText(str(exc)); status.setStyleSheet("color:#ff9b88")

    def _solver_tab(self):
        page=QWidget(); outer=QVBoxLayout(page); outer.setContentsMargins(0,10,0,0)
        left, left_layout=_card("Задача")
        self.operation=QComboBox()
        for key,label in OPERATIONS.items(): self.operation.addItem(label,key)
        bind_combo(self.operation,lambda key,_:tr(OPERATIONS[key]))
        left_layout.addWidget(QLabel("Операция")); left_layout.addWidget(self.operation)
        left_layout.addWidget(QLabel("Выражение, уравнение или матрица"))
        self.input=QPlainTextEdit(); _bind_ui_message(self.input, "Например: 2*x + 5 = 13", setter='setPlaceholderText'); self.input.setMinimumHeight(94); self.input.setMaximumHeight(150); left_layout.addWidget(self.input)
        self.variable=QComboBox(); self.variable.addItems(["x","y","z"])
        self.value=QLineEdit("2"); self.lower=QLineEdit("0"); self.upper=QLineEdit("1"); self.point=QLineEdit("0")
        self.direction=QComboBox()
        for direction in ("оба направления","справа","слева"):self.direction.addItem(direction,direction)
        bind_combo(self.direction,lambda key,_:tr(key))
        self.parameter_grid=QGridLayout(); self.parameter_grid.addWidget(QLabel("Переменная"),0,0); self.parameter_grid.addWidget(self.variable,0,1)
        self.parameter_grid.addWidget(QLabel("Значение"),1,0); self.parameter_grid.addWidget(self.value,1,1)
        self.parameter_grid.addWidget(QLabel("Нижний предел"),2,0); self.parameter_grid.addWidget(self.lower,2,1)
        self.parameter_grid.addWidget(QLabel("Верхний предел"),3,0); self.parameter_grid.addWidget(self.upper,3,1)
        self.parameter_grid.addWidget(QLabel("Точка предела"),4,0); self.parameter_grid.addWidget(self.point,4,1)
        self.parameter_grid.addWidget(QLabel("Сторона предела"),5,0); self.parameter_grid.addWidget(self.direction,5,1)
        left_layout.addLayout(self.parameter_grid)
        actions=QHBoxLayout(); self.solve_button=QPushButton("▶  Решить пошагово"); self.solve_button.setObjectName("Accent")
        self.clear_button=QPushButton("Очистить"); actions.addWidget(self.solve_button,1); actions.addWidget(self.clear_button); left_layout.addLayout(actions)
        examples, examples_layout=_card("Примеры задач"); example_grid=QGridLayout(); examples_layout.addLayout(example_grid)
        for index,(label,operation,source) in enumerate(EXAMPLES):
            button=QPushButton(label); button.clicked.connect(lambda _=False,op=operation,text=source:self._load_example(op,text))
            example_grid.addWidget(button,index//2,index%2)
        left_layout.addWidget(examples)
        history_title=QLabel("История вычислений"); history_title.setStyleSheet("font-weight:700"); left_layout.addWidget(history_title)
        self.history=QListWidget(); self.history.setMaximumHeight(140); self.history.itemClicked.connect(self._load_history); left_layout.addWidget(self.history)

        right, right_layout=_card("Пошаговое решение")
        right_header=QHBoxLayout(); self.solution_heading=QLabel("Решение появится здесь"); self.solution_heading.setStyleSheet("font-size:17px;font-weight:750"); right_header.addWidget(self.solution_heading,1)
        self.copy_button=QPushButton("Копировать ответ"); self.copy_button.setEnabled(False); right_header.addWidget(self.copy_button)
        right_layout.addLayout(right_header)
        self.solution_scroll=QScrollArea(); self.solution_scroll.setWidgetResizable(True); self.solution_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.solution_body=QWidget(); self.solution_layout=QVBoxLayout(self.solution_body); self.solution_layout.setContentsMargins(2,2,4,2); self.solution_layout.setSpacing(9)
        self.solution_scroll.setWidget(self.solution_body); right_layout.addWidget(self.solution_scroll,1)
        nav=QHBoxLayout(); self.next_step=QPushButton("Показать следующий шаг →"); self.next_step.setEnabled(False)
        self.show_all=QPushButton("Показать всё"); self.show_all.setEnabled(False); nav.addWidget(self.next_step); nav.addWidget(self.show_all); nav.addStretch(1); right_layout.addLayout(nav)
        self.splitter=self._workspace_split(left,right); outer.addWidget(self.splitter,1)
        self.operation.currentIndexChanged.connect(self._update_parameter_visibility)
        self.solve_button.clicked.connect(self._solve_current); self.input.textChanged.connect(lambda: self.copy_button.setEnabled(False))
        self.clear_button.clicked.connect(self._clear_solver); self.next_step.clicked.connect(self._reveal_next); self.show_all.clicked.connect(self._reveal_all)
        self.copy_button.clicked.connect(self._copy_result)
        self._refresh_history(); self._update_parameter_visibility()
        self._solver_show_message("Введите задачу или выберите пример. Объяснения показываются только для шагов, которые удалось проверить.")
        return page

    def _update_parameter_visibility(self, *_):
        op=self.operation.currentData()
        rows={"value":op=="substitution", "lower":op=="definite_integral", "upper":op=="definite_integral",
              "point":op=="limit", "direction":op=="limit", "variable":op in {"linear_equation","quadratic_equation","derivative","integral","definite_integral","limit","substitution"}}
        for row, key in enumerate(("variable","value","lower","upper","point","direction")):
            for col in (0,1): self.parameter_grid.itemAtPosition(row,col).widget().setVisible(rows[key])
        if op=="linear_system": _bind_ui_message(self.input, "Например: 2*x + y = 5; x - y = 1", setter='setPlaceholderText')
        elif op in {"determinant","inverse","rank"}: _bind_ui_message(self.input, "Например: [[1, 2], [3, 4]]", setter='setPlaceholderText')
        else: self.input.setPlaceholderText("Например: 2*x + 5 = 13" if op.endswith("equation") else "Введите математическое выражение")

    def _load_example(self, operation, source):
        index=self.operation.findData(operation)
        if index>=0: self.operation.setCurrentIndex(index)
        self.input.setPlainText(source); self._solve_current()

    def _clear_solver(self):
        self.input.clear(); _bind_ui_message(self.solution_heading, "Решение появится здесь", setter='setText')
        self._solver_show_message("Введите задачу или выберите пример. История вычислений сохранена.")
        self.copy_button.setEnabled(False)

    def _solve_current(self):
        try:
            solution=solve(self.operation.currentData(),self.input.toPlainText(),variable=self.variable.currentText(),
                           value=self.value.text(),lower=self.lower.text(),upper=self.upper.text(),point=self.point.text(),
                           direction=self.direction.currentData())
        except Exception as exc:
            _bind_ui_message(self.solution_heading, "Не удалось решить задачу", setter='setText')
            self._solver_show_message(str(exc), error=True); self.copy_button.setEnabled(False); return
        self.current_solution=solution; bind_message(self.solution_heading,solution.operation)
        self._render_solution(solution); self.copy_button.setEnabled(True)
        self._store_history(solution)

    def _solver_show_message(self, message, error=False):
        while self.solution_layout.count():
            item=self.solution_layout.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        label=QLabel(tr(message)); label.setWordWrap(True); label.setObjectName("Muted")
        if error: label.setStyleSheet("color:#ff9b88;background:#291b20;border:1px solid #663b42;border-radius:8px;padding:12px")
        self.solution_layout.addWidget(label); self.solution_layout.addStretch(1)

    @staticmethod
    def _pretty_formula(value):
        value=value.replace("sqrt", "√").replace("pi", "π").replace("oo", "∞")
        superscript={"0":"⁰","1":"¹","2":"²","3":"³","4":"⁴","5":"⁵","6":"⁶","7":"⁷","8":"⁸","9":"⁹","-":"⁻"}
        value=re.sub(r"([A-Za-z])\*\*(-?\d+)",lambda match:match.group(1)+"".join(superscript[ch] for ch in match.group(2)),value)
        return value.replace("**", "^").replace("*", " · ").replace("!=", "≠")

    def _render_solution(self, solution):
        while self.solution_layout.count():
            item=self.solution_layout.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        app=QApplication.instance(); theme="light" if app and app.property("_lrnmath_theme")=="light" else "dark"
        def themed(widget,source):
            widget.setProperty("_lrnmath_style_source",source)
            widget.setStyleSheet(adapt_inline_stylesheet(source,theme,load_preferences(self.db)["scale"]))
        intro=QLabel(); bind_message(intro,"Исходная задача: {value}",value=solution.original); intro.setWordWrap(True); intro.setObjectName("Muted"); self.solution_layout.addWidget(intro)
        self.step_cards=[]
        for index, step in enumerate(solution.steps,1):
            frame,box=_card(parent=self.solution_body)
            toggle=QToolButton(); bind_message(toggle,"Шаг {index}.  {action}",index=index,action=lambda step=step:solver_text(step.action)); toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            toggle.setArrowType(Qt.ArrowType.DownArrow); toggle.setCheckable(True); toggle.setChecked(True); toggle.setStyleSheet("font-weight:750;text-align:left")
            box.addWidget(toggle)
            detail=QWidget(); detail_layout=QVBoxLayout(detail); detail_layout.setContentsMargins(4,2,4,4)
            why=QLabel(); bind_message(why,"{value}",value=lambda step=step:solver_text(step.why)); why.setWordWrap(True); why.setObjectName("Muted"); detail_layout.addWidget(why)
            rule_text=RULES.get(step.rule,step.rule)
            rule=QLabel(); bind_message(rule,"Правило: {rule}",rule=lambda text=rule_text:tr(text)); rule.setWordWrap(True); themed(rule,"color:#6fdbd3;font-size:11px"); detail_layout.addWidget(rule)
            formula=QLabel(self._pretty_formula(step.formula)); formula.setWordWrap(True); formula.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            themed(formula,"font-family:'Cambria Math','Segoe UI';font-size:17px;color:#f3f5fb;background:#11141c;border-radius:7px;padding:9px")
            detail_layout.addWidget(formula); box.addWidget(detail)
            toggle.toggled.connect(detail.setVisible); toggle.toggled.connect(lambda checked,button=toggle:button.setArrowType(Qt.ArrowType.DownArrow if checked else Qt.ArrowType.RightArrow))
            frame.setVisible(index==1); self.step_cards.append(frame); self.solution_layout.addWidget(frame)
        final,final_layout=_card("Итоговый ответ",self.solution_body); themed(final,"QFrame#Card{background:#0c292f;border:1px solid #08727c;border-radius:11px}")
        answer=QLabel();bind_message(answer,"{value}",value=lambda:self._pretty_formula(solver_text(solution.result))); answer.setWordWrap(True); answer.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        themed(answer,"font-family:'Cambria Math','Segoe UI';font-size:20px;font-weight:750;color:#4fe2d5;padding:8px")
        final_layout.addWidget(answer); self.solution_layout.addWidget(final)
        if solution.verification:
            check=QLabel(); bind_message(check,"Проверка: {value}",value=lambda:tr(solution.verification)); check.setWordWrap(True); check.setObjectName("Muted"); themed(check,"color:#a9bac8;background:#11141c;border-radius:8px;padding:10px"); self.solution_layout.addWidget(check)
        if solution.limitations:
            note=QLabel(); bind_message(note,"Границы объяснения: {value}",value=lambda:tr(solution.limitations)); note.setWordWrap(True); themed(note,"color:#edc77a;background:#2a2519;border:1px solid #554627;border-radius:8px;padding:10px"); self.solution_layout.addWidget(note)
        self.solution_layout.addStretch(1); self.revealed_steps=1
        self.next_step.setEnabled(len(self.step_cards)>1); self.show_all.setEnabled(len(self.step_cards)>1)
        if len(self.step_cards)<=1: self.next_step.setEnabled(False)

    def _reveal_next(self):
        if self.revealed_steps<len(self.step_cards):
            self.step_cards[self.revealed_steps].show(); self.revealed_steps+=1
        self.next_step.setEnabled(self.revealed_steps<len(self.step_cards))

    def _reveal_all(self):
        for card in self.step_cards: card.show()
        self.revealed_steps=len(self.step_cards); self.next_step.setEnabled(False); self.show_all.setEnabled(False)

    def _copy_result(self):
        if hasattr(self,"current_solution"): QApplication.clipboard().setText(self.current_solution.result)

    def _read_history(self):
        row=self.db.conn.execute("SELECT value FROM settings WHERE key=?",(self.HISTORY_KEY,)).fetchone()
        if not row: return []
        try:
            value=json.loads(row[0]); return value if isinstance(value,list) else []
        except (ValueError,TypeError): return []

    def _store_history(self,solution):
        history=self._read_history()
        history.insert(0,{"created_at":datetime.now().astimezone().isoformat(timespec="minutes"),
                          "operation_id":self.operation.currentData(),"solution":solution.to_dict()})
        history=history[:self.HISTORY_LIMIT]
        self.db.conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",(self.HISTORY_KEY,json.dumps(history,ensure_ascii=False)))
        self.db.conn.commit(); self._refresh_history()

    def _refresh_history(self):
        self.history.clear()
        for record in self._read_history()[:8]:
            solution=record.get("solution",{}); stamp=format_ru_datetime(record.get("created_at"))
            item=QListWidgetItem(f"{stamp[:16].replace('T',' ')}  ·  {solution.get('operation','')}\n{solution.get('original','')} = {solution.get('result','')}")
            item.setData(Qt.ItemDataRole.UserRole,record); item.setToolTip(solution.get("original","")); self.history.addItem(item)

    def _load_history(self,item):
        record=item.data(Qt.ItemDataRole.UserRole); data=record.get("solution")
        if not data: return
        solution=Solution.from_dict(data); self.input.setPlainText(solution.original)
        index=self.operation.findData(record.get("operation_id"))
        if index<0: index=self.operation.findText(solution.operation)
        if index>=0: self.operation.setCurrentIndex(index)
        self.current_solution=solution; bind_message(self.solution_heading,solution.operation); self._render_solution(solution); self.copy_button.setEnabled(True)


def sp_n(value):
    """Compact numeric display for computed graph annotations."""
    try:
        number=float(value)
        return f"{number:.4f}" if np.isfinite(number) else str(value)
    except (TypeError,ValueError):
        return str(value)
