"""Compact interactive Matplotlib view of a 2D linear transformation."""

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QHBoxLayout, QSlider, QSizePolicy
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure

from graph.matrix_transform import transform_points, transform_summary
from ui.math_viewport import MathPlotViewport
from ui.i18n import bind_message, on_language_changed, tr


class MatrixTransformWidget(QFrame):
    def __init__(self, matrix=((1.5, 0), (0, 1)), controls=True, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumHeight(0)
        self.setMaximumHeight(680)
        self._matrix = np.asarray(matrix, dtype=float)
        if self._matrix.shape != (2, 2):
            raise ValueError("Матрица преобразования должна иметь размер 2×2.")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(5)
        self.heading = QLabel("Линейное преобразование: x ↦ Ax")
        bind_message(self.heading, "Линейное преобразование: x ↦ Ax")
        self.heading.setStyleSheet("font-size:15px;font-weight:750")
        layout.addWidget(self.heading)
        self.matrix_label = QLabel()
        self.matrix_label.setObjectName("Muted")
        layout.addWidget(self.matrix_label)
        if controls:
            row = QHBoxLayout()
            self.sliders = []
            for index, name in enumerate(("a₁₁", "a₁₂", "a₂₁", "a₂₂")):
                column = QVBoxLayout()
                value = QLabel(name)
                slider = QSlider(Qt.Orientation.Horizontal)
                slider.setRange(-30, 30)
                slider.setValue(round(self._matrix.flat[index] * 10))
                column.addWidget(value)
                column.addWidget(slider)
                row.addLayout(column)
                self.sliders.append(slider)
                slider.valueChanged.connect(self._read_sliders)
            layout.addLayout(row)
        else:
            self.sliders = []
        self.canvas = FigureCanvasQTAgg(Figure(figsize=(8.5, 4.4), facecolor="#171a24"))
        self.viewport = MathPlotViewport(self.canvas, height=440, equal_aspect=True)
        layout.addWidget(self.viewport)
        self.description = QLabel()
        self.description.setWordWrap(True)
        self.description.setObjectName("Muted")
        layout.addWidget(self.description)
        self.description.setVisible(controls)
        self.draw()
        on_language_changed(self, lambda _language: self.draw())

    @property
    def matrix(self):
        return self._matrix.copy()

    def set_matrix(self, matrix):
        matrix = np.asarray(matrix, dtype=float)
        if matrix.shape != (2, 2):
            raise ValueError("Матрица преобразования должна иметь размер 2×2.")
        self._matrix = matrix
        if self.sliders:
            for slider, value in zip(self.sliders, matrix.flat):
                slider.blockSignals(True)
                slider.setValue(int(round(float(value) * 10)))
                slider.blockSignals(False)
        self.draw()

    def _read_sliders(self, _value):
        self._matrix = np.asarray([slider.value() / 10 for slider in self.sliders]).reshape(2, 2)
        self.draw()

    def draw(self):
        a = self._matrix
        self.matrix_label.setText(f"A = [[{a[0,0]:.1f}, {a[0,1]:.1f}], [{a[1,0]:.1f}, {a[1,1]:.1f}]]")
        self.canvas.figure.clear()
        ax = self.canvas.figure.add_subplot(111)
        ax.set_facecolor("#11141c")
        colors = {"grid": "#546075", "source": "#61c7fa", "image": "#32d7d8", "e1": "#ff806e", "e2": "#63dfa4", "text": "#e9edf5"}
        extent = max(2.5, float(np.max(np.abs(transform_points(a, np.array([[-1, -1], [1, 1], [1, -1], [-1, 1]]))))) * 1.4)
        axis = np.linspace(-2, 2, 9)
        for x in axis:
            source = np.array([[x, -2], [x, 2]])
            image = transform_points(a, source)
            ax.plot(source[:, 0], source[:, 1], color=colors["grid"], alpha=.2, lw=.7)
            ax.plot(image[:, 0], image[:, 1], color=colors["grid"], alpha=.3, lw=.8, ls="--")
        for y in axis:
            source = np.array([[-2, y], [2, y]])
            image = transform_points(a, source)
            ax.plot(source[:, 0], source[:, 1], color=colors["grid"], alpha=.2, lw=.7)
            ax.plot(image[:, 0], image[:, 1], color=colors["grid"], alpha=.3, lw=.8, ls="--")
        square = np.array([[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]], dtype=float)
        image_square = transform_points(a, square)
        ax.fill(square[:, 0], square[:, 1], color=colors["source"], alpha=.18, label=tr("Единичный квадрат"))
        ax.plot(square[:, 0], square[:, 1], color=colors["source"], lw=2)
        ax.fill(image_square[:, 0], image_square[:, 1], color=colors["image"], alpha=.40, label=tr("Образ A·квадрат"))
        ax.plot(image_square[:, 0], image_square[:, 1], color=colors["image"], lw=2)
        basis = np.eye(2)
        transformed_basis = transform_points(a, basis)
        for vector, color, label, image_vector in zip(basis, (colors["e1"], colors["e2"]), ("e₁", "e₂"), transformed_basis):
            ax.quiver(0, 0, vector[0], vector[1], angles="xy", scale_units="xy", scale=1, color=color, width=.009, label=tr("{label} исходный").format(label=label))
            ax.quiver(0, 0, image_vector[0], image_vector[1], angles="xy", scale_units="xy", scale=1, color=color, width=.015, alpha=.72, linestyle="dashed", label=f"A{label}")
        info = transform_summary(a)
        det = info["determinant"]
        ax.set_xlim(-extent, extent)
        ax.set_ylim(-extent, extent)
        ax.set_aspect("equal", adjustable="box")
        ax.axhline(0, color="#9aa2b2", lw=.8, alpha=.7)
        ax.axvline(0, color="#9aa2b2", lw=.8, alpha=.7)
        ax.grid(True, color=colors["grid"], alpha=.18)
        ax.tick_params(colors="#aab2c2", labelsize=8)
        for spine in ax.spines.values():
            spine.set_color("#3a4150")
        ax.legend(loc="upper left", fontsize=7, facecolor="#171a24", edgecolor="#3a4150", labelcolor=colors["text"], ncol=2)
        bind_message(self.description, "det(A) = {det} · {area}. {orientation} Голубой квадрат — до, бирюзовый — после; пунктирная сетка показывает образ координатной сетки.",
                     det=f"{det:.2f}", area=lambda: tr("Площадь: 1 → {area}").format(area=f"{info['area_scale']:.2f}"),
                     orientation=lambda: tr(info["orientation"]))
        self.canvas.figure.tight_layout(pad=1.1)
        self.viewport.set_axes(ax)
        self.canvas.draw_idle()
