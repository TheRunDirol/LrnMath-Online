"""Reusable bounded Matplotlib viewport with zoom and mouse panning."""
from ui.i18n import bind_message as _bind_ui_message, tr as _ui_tr

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout
from matplotlib.ticker import MaxNLocator


class MathPlotViewport(QFrame):
    """Keep a plot compact while allowing its coordinate range to change."""

    def __init__(self, canvas, *, height=420, equal_aspect=False, parent=None):
        super().__init__(parent)
        self.setObjectName("PlotViewport")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(height)
        self.canvas = canvas
        self.equal_aspect = equal_aspect
        self.axes = []
        self._limits = []
        self._scale = 1.0
        self._press = None
        self._views = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        bar = QHBoxLayout()
        self.zoom_out = QPushButton("−")
        self.zoom_in = QPushButton("+")
        self.reset_button = QPushButton("Сбросить масштаб")
        self.rotate_left = QPushButton("↶")
        self.rotate_right = QPushButton("↷")
        _bind_ui_message(self.rotate_left, "Повернуть 3D-график влево", setter='setToolTip')
        _bind_ui_message(self.rotate_right, "Повернуть 3D-график вправо", setter='setToolTip')
        for button in (self.zoom_out, self.zoom_in, self.reset_button, self.rotate_left, self.rotate_right):
            button.setFixedHeight(28)
            bar.addWidget(button)
        self.rotate_left.hide(); self.rotate_right.hide()
        self.scale_label = QLabel("100%")
        self.scale_label.setObjectName("Muted")
        _bind_ui_message(self.scale_label, "Перетаскивайте график мышью для перемещения", setter='setToolTip')
        bar.addWidget(self.scale_label, 1, Qt.AlignmentFlag.AlignRight)
        layout.addLayout(bar)
        self.canvas.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.canvas.setMinimumWidth(0)
        self.canvas.setMinimumHeight(0)
        self.canvas.setMaximumHeight(height - 34)
        layout.addWidget(self.canvas, 1)
        self.zoom_in.clicked.connect(lambda: self.zoom(0.8))
        self.zoom_out.clicked.connect(lambda: self.zoom(1.25))
        self.reset_button.clicked.connect(self.reset_view)
        self.rotate_left.clicked.connect(lambda: self.rotate(-15))
        self.rotate_right.clicked.connect(lambda: self.rotate(15))
        self.canvas.mpl_connect("button_press_event", self._mouse_down)
        self.canvas.mpl_connect("button_release_event", self._mouse_up)
        self.canvas.mpl_connect("motion_notify_event", self._mouse_move)

    def set_axes(self, axes):
        self.axes = list(axes) if isinstance(axes, (list, tuple)) else [axes]
        self._limits = [(ax.get_xlim(), ax.get_ylim()) for ax in self.axes]
        self._views = [(ax.elev, ax.azim) if getattr(ax, "name", "") == "3d" else None for ax in self.axes]
        has_3d = any(view is not None for view in self._views)
        self.rotate_left.setVisible(has_3d); self.rotate_right.setVisible(has_3d)
        self._scale = 1.0
        if self.equal_aspect:
            for ax in self.axes:
                ax.set_aspect("equal", adjustable="box")
        self._tick_density()
        self._update_label()

    def _tick_density(self):
        for ax in self.axes:
            ax.xaxis.set_major_locator(MaxNLocator(8))
            ax.yaxis.set_major_locator(MaxNLocator(8))

    def zoom(self, factor):
        if not self.axes:
            return
        for ax in self.axes:
            x0, x1 = ax.get_xlim(); y0, y1 = ax.get_ylim()
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            hx, hy = (x1 - x0) * factor / 2, (y1 - y0) * factor / 2
            ax.set_xlim(cx - hx, cx + hx); ax.set_ylim(cy - hy, cy + hy)
        self._scale /= factor
        self._tick_density(); self._update_label(); self.canvas.draw_idle()

    def reset_view(self):
        for ax, (xlim, ylim) in zip(self.axes, self._limits):
            ax.set_xlim(xlim); ax.set_ylim(ylim)
        for ax, view in zip(self.axes, self._views):
            if view is not None:
                ax.view_init(elev=view[0], azim=view[1])
        self._scale = 1.0
        self._tick_density(); self._update_label(); self.canvas.draw_idle()

    def rotate(self, degrees):
        for ax in self.axes:
            if getattr(ax, "name", "") == "3d":
                ax.view_init(elev=ax.elev, azim=ax.azim + degrees)
        self.canvas.draw_idle()

    def _update_label(self):
        self.scale_label.setText(f"{self._scale * 100:.0f}%")

    def _mouse_down(self, event):
        if event.inaxes in self.axes and event.xdata is not None and event.ydata is not None:
            self._press = (event.inaxes, event.xdata, event.ydata,
                           event.inaxes.get_xlim(), event.inaxes.get_ylim())

    def _mouse_up(self, _event):
        self._press = None

    def _mouse_move(self, event):
        if not self._press or event.inaxes is None or event.xdata is None or event.ydata is None:
            return
        ax, px, py, xlim, ylim = self._press
        if event.inaxes is not ax:
            return
        dx, dy = px - event.xdata, py - event.ydata
        ax.set_xlim(xlim[0] + dx, xlim[1] + dx)
        ax.set_ylim(ylim[0] + dy, ylim[1] + dy)
        self.canvas.draw_idle()
