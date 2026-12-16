"""Interactive Fibonacci square tiling and its connected quarter-circle spiral."""

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from ui.i18n import bind_message, message, on_language_changed, tr
from matplotlib.figure import Figure
from matplotlib.patches import Arc, Rectangle
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
    QSlider, QSpinBox, QSplitter, QVBoxLayout, QWidget,
)

from core.fibonacci_geometry import fibonacci_rectangle, fibonacci_squares, fibonacci_values, golden_ratio
from ui.icons import icon, icon_size
from ui.math_viewport import MathPlotViewport


class FibonacciGoldenWidget(QWidget):
    COLORS=("#193b47","#20394b","#263650","#273248","#1c4145","#253d42")
    PHI=golden_ratio()

    def __init__(self,parent=None):
        super().__init__(parent)
        self.setObjectName("FibonacciGolden")
        self.count=8; self.visible_count=0
        self.timer=QTimer(self); self.timer.timeout.connect(self._add_next)
        self._build_ui(); self.draw()
        on_language_changed(self, self.draw)

    @staticmethod
    def _card(title=None):
        frame=QFrame(); frame.setObjectName("Card"); box=QVBoxLayout(frame)
        box.setContentsMargins(14,12,14,14); box.setSpacing(9)
        if title:
            label=QLabel(title); label.setStyleSheet("font-size:14px;font-weight:750"); box.addWidget(label)
        return frame,box

    def _build_ui(self):
        outer=QVBoxLayout(self); outer.setContentsMargins(0,10,0,0); outer.setSpacing(10)
        headline,_=self._card(); row=QHBoxLayout()
        title=QLabel("Золотой прямоугольник и спираль Фибоначчи"); title.setObjectName("Title"); title.setWordWrap(True); row.addWidget(title,1)
        self.phi_label=QLabel("φ = (1 + √5) / 2 ≈ 1.6180339887"); self.phi_label.setObjectName("Eyebrow"); self.phi_label.setWordWrap(True); row.addWidget(self.phi_label,0,Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)
        headline.layout().addLayout(row); outer.addWidget(headline)

        self.splitter=QSplitter(Qt.Orientation.Horizontal); self.splitter.setChildrenCollapsible(False); self.splitter.setHandleWidth(6)
        controls,box=self._card("Построение")
        form=QHBoxLayout(); form.addWidget(QLabel("Количество квадратов")); self.count_box=QSpinBox(); self.count_box.setRange(2,13); self.count_box.setValue(self.count); self.count_box.setSuffix("  шт."); form.addWidget(self.count_box); box.addLayout(form)
        speed_row=QHBoxLayout(); speed_row.addWidget(QLabel("Скорость")); self.speed=QSlider(Qt.Orientation.Horizontal); self.speed.setRange(1,10); self.speed.setValue(6); speed_row.addWidget(self.speed,1); self.speed_label=QLabel("Быстро"); speed_row.addWidget(self.speed_label); box.addLayout(speed_row)
        buttons=QGridLayout(); buttons.setHorizontalSpacing(6); buttons.setVerticalSpacing(6)
        self.build_button=QPushButton("Построить"); self.build_button.setObjectName("Accent"); self.build_button.setIcon(icon("play",17,"#07151b")); self.build_button.setIconSize(icon_size(17))
        self.pause_button=QPushButton("Пауза"); self.pause_button.setIcon(icon("pause")); self.resume_button=QPushButton("Продолжить"); self.resume_button.setIcon(icon("play")); self.reset_button=QPushButton("Сбросить"); self.reset_button.setIcon(icon("rotate"))
        for index,button in enumerate((self.build_button,self.pause_button,self.resume_button,self.reset_button)):
            buttons.addWidget(button,index//2,index%2)
        box.addLayout(buttons)
        self.pause_button.setEnabled(False); self.resume_button.setEnabled(False)
        self.build_button.clicked.connect(self.build); self.pause_button.clicked.connect(self.pause); self.resume_button.clicked.connect(self.resume); self.reset_button.clicked.connect(self.reset)
        self.count_box.valueChanged.connect(self._count_changed); self.speed.valueChanged.connect(self._speed_changed)
        for label,attr in (("Показывать длины сторон","show_numbers"),("Показывать дуги окружностей","show_arcs"),("Показывать общий прямоугольник","show_rectangle")):
            toggle=QCheckBox(label); toggle.setChecked(True); setattr(self,attr,toggle); toggle.toggled.connect(self.draw); box.addWidget(toggle)
        self.ratio_title=QLabel("Отношение соседних чисел"); self.ratio_title.setObjectName("Eyebrow"); box.addWidget(self.ratio_title)
        self.ratio_value=QLabel("Запустите построение, чтобы увидеть приближение к φ."); self.ratio_value.setWordWrap(True); self.ratio_value.setStyleSheet("font-size:16px;font-weight:800;color:#00dce9"); box.addWidget(self.ratio_value)
        self.animation_status=QLabel("Готово к построению."); self.animation_status.setObjectName("Muted"); self.animation_status.setWordWrap(True); box.addWidget(self.animation_status)
        controls.setMinimumWidth(0); controls.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        self.splitter.addWidget(controls)

        graph,graph_box=self._card("Квадраты и четверти окружностей")
        self.figure=Figure(figsize=(7.4,4.3),facecolor="#11141c"); self.canvas=FigureCanvasQTAgg(self.figure)
        self.canvas.setMinimumWidth(0); self.canvas.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
        self.viewport=MathPlotViewport(self.canvas,height=460,equal_aspect=True)
        graph_box.addWidget(self.viewport); self.splitter.addWidget(graph)
        self.splitter.setStretchFactor(0,3); self.splitter.setStretchFactor(1,7); self.splitter.setSizes([360,760])
        outer.addWidget(self.splitter)

        info,info_box=self._card("Как читать построение")
        info_text=QLabel(
            "Золотое сечение φ — положительное решение уравнения φ² = φ + 1. "
            "Золотой прямоугольник имеет отношение длинной стороны к короткой, равное φ. "
            "Квадраты со сторонами 1, 1, 2, 3, 5, … укладываются рядом и образуют прямоугольники, "
            "отношение сторон которых последовательно приближается к φ. При удалении наибольшего "
            "квадрата остаётся повернутый прямоугольник того же семейства — это самоподобие."
        ); info_text.setWordWrap(True); info_text.setObjectName("Muted"); info_box.addWidget(info_text)
        distinction=QLabel(
            "Спираль Фибоначчи на рисунке составлена из дуг четвертей окружностей радиусом, равным стороне каждого квадрата. "
            "Это приближение спиральной линии. Золотая логарифмическая спираль — точная кривая самоподобия, "
            "которая увеличивает радиус в φ раз за четверть оборота; эти две кривые не совпадают."
        ); distinction.setWordWrap(True); distinction.setStyleSheet("color:#aab5c7"); info_box.addWidget(distinction); outer.addWidget(info)

    def _count_changed(self,value):
        self.count=value
        if self.visible_count: self.visible_count=min(self.visible_count,value); self.draw()

    def _speed_changed(self,value):
        speed_names={1:"Медленно",4:"Спокойно",7:"Быстро",10:"Очень быстро"}
        name=max((key for key in speed_names if key<=value),default=1)
        bind_message(self.speed_label,speed_names[name])
        if self.timer.isActive(): self.timer.setInterval(self._interval())

    def _interval(self): return max(160,1460-(self.speed.value()-1)*140)

    def build(self):
        self.count=self.count_box.value(); self.visible_count=0; self.timer.start(self._interval())
        self.pause_button.setEnabled(True); self.resume_button.setEnabled(False); self.animation_status.setText("Построение: добавляются квадраты Фибоначчи."); self.draw()

    def pause(self):
        if self.timer.isActive(): self.timer.stop(); self.pause_button.setEnabled(False); self.resume_button.setEnabled(True); self.animation_status.setText(message("Пауза после {count} из {total} квадратов.",count=self.visible_count,total=self.count))

    def resume(self):
        if self.visible_count<self.count:
            self.timer.start(self._interval()); self.pause_button.setEnabled(True); self.resume_button.setEnabled(False); self.animation_status.setText("Построение продолжается.")

    def reset(self):
        self.timer.stop(); self.visible_count=0; self.pause_button.setEnabled(False); self.resume_button.setEnabled(False)
        self.animation_status.setText("Построение сброшено."); self.draw()

    def _add_next(self):
        self.visible_count=min(self.count,self.visible_count+1); self.draw()
        if self.visible_count>=self.count:
            self.timer.stop(); self.pause_button.setEnabled(False); self.resume_button.setEnabled(False); self.animation_status.setText(message("Построено квадратов: {count}.",count=self.count))

    def draw(self,*_):
        self.count=self.count_box.value() if hasattr(self,"count_box") else self.count
        self.figure.clear(); ax=self.figure.add_subplot(111); ax.set_facecolor("#11141c")
        if self.visible_count:
            squares=fibonacci_squares(self.visible_count); bounds=fibonacci_rectangle(self.visible_count)
            for square in squares:
                patch=Rectangle((square.x,square.y),square.side,square.side,
                    facecolor=self.COLORS[square.index%len(self.COLORS)],edgecolor="#72819a",linewidth=1.25,alpha=.92)
                ax.add_patch(patch)
                if self.show_numbers.isChecked():
                    ax.text(square.x+square.side/2,square.y+square.side/2,str(square.side),ha="center",va="center",color="#eef4ff",fontsize=max(7,min(16,7+square.side**.22)),fontweight="bold")
                if self.show_arcs.isChecked():
                    arc=Arc((square.arc_center_x,square.arc_center_y),2*square.side,2*square.side,
                        theta1=square.arc_start_deg,theta2=square.arc_end_deg,color="#24e0e8",linewidth=2.1,zorder=4)
                    ax.add_patch(arc)
            if self.show_rectangle.isChecked():
                ax.add_patch(Rectangle((bounds["x_min"],bounds["y_min"]),bounds["width"],bounds["height"],
                    fill=False,edgecolor="#f1c66b",linewidth=1.6,linestyle="--",zorder=5))
            pad=max(bounds["width"],bounds["height"])*.055
            ax.set_xlim(bounds["x_min"]-pad,bounds["x_max"]+pad); ax.set_ylim(bounds["y_min"]-pad,bounds["y_max"]+pad)
            ax.set_aspect("equal",adjustable="box"); ax.axis("off")
            if self.visible_count>=2:
                terms=fibonacci_values(self.visible_count+1); numerator,denominator=terms[-1],terms[-2]
                ratio=numerator/denominator; error=abs(self.PHI-ratio)
                bind_message(self.ratio_value,"Fₙ₊₁ / Fₙ = {numerator} / {denominator} = {ratio}\nφ ≈ {phi} · разница {error}",numerator=numerator,denominator=denominator,ratio=f"{ratio:.10f}",phi=f"{self.PHI:.10f}",error=f"{error:.3g}")
            else:
                bind_message(self.ratio_value,"1 / 1 = {ratio}\nС добавлением квадратов отношение начнёт сходиться к φ ≈ {phi}.",ratio=f"{bounds['ratio']:.10f}",phi=f"{self.PHI:.10f}")
        else:
            ax.set_xlim(-1,1); ax.set_ylim(-1,1); ax.set_aspect("equal",adjustable="box"); ax.axis("off")
            bind_message(self.ratio_value,"φ = (1 + √5) / 2 ≈ {phi}",phi=f"{self.PHI:.10f}")
        ax.set_title(tr("Прямоугольник Фибоначчи"),color="#aeb8ca",fontsize=10,pad=8)
        self.figure.tight_layout(pad=1.1); self.viewport.set_axes(ax); self.canvas.draw_idle()

    def resizeEvent(self,event):
        self.splitter.setOrientation(Qt.Orientation.Vertical if event.size().width()<1120 else Qt.Orientation.Horizontal)
        if event.size().width()>=1120: self.splitter.setSizes([int(event.size().width()*.30),int(event.size().width()*.70)])
        super().resizeEvent(event)

