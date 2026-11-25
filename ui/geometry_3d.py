"""Interactive, compact 3D geometry workspace for Math Lab."""

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from mpl_toolkits.mplot3d.art3d import Line3DCollection, Poly3DCollection
from PySide6.QtCore import Qt, QSize, QTimer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QPushButton, QScrollArea, QSplitter, QVBoxLayout, QWidget,
    QSizePolicy,
)

from core.geometry3d import SHAPES, build_geometry, default_parameters


def _card(title=None, parent=None):
    frame=QFrame(parent); frame.setObjectName("Card")
    layout=QVBoxLayout(frame); layout.setContentsMargins(14,12,14,14); layout.setSpacing(9)
    if title:
        heading=QLabel(title); heading.setStyleSheet("font-size:14px;font-weight:750"); layout.addWidget(heading)
    return frame,layout


PLANAR = ("Квадрат", "Прямоугольник", "Треугольник", "Окружность")
ROTATION_KEYS = ("rx", "ry", "rz")
PARAMETER_LABELS = {
    "side": "Длина стороны / ребра", "width": "Ширина", "height": "Высота",
    "base": "Основание", "length": "Длина призмы", "radius": "Радиус",
    "x": "Положение X", "y": "Положение Y", "z": "Положение Z",
    "rx": "Поворот вокруг X°", "ry": "Поворот вокруг Y°", "rz": "Поворот вокруг Z°",
}


def _clear_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        child_layout = item.layout()
        if widget is not None:
            widget.setParent(None); widget.deleteLater()
        elif child_layout is not None:
            _clear_layout(child_layout)


class Geometry3DWidget(QWidget):
    """Model catalog, reactive parameter editor and 3D Matplotlib viewport."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Geometry3DWorkspace")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.model = None
        self.parameter_fields = {}
        self._view_limits = None
        self._camera_zoom = 1.0
        self._camera_pan = np.zeros(3)
        self._camera_orientation = (30, -60)
        self._updating = False

        outer = QVBoxLayout(self); outer.setContentsMargins(0, 10, 0, 0); outer.setSpacing(8)
        self.splitter = QSplitter(Qt.Orientation.Horizontal); self.splitter.setChildrenCollapsible(False); self.splitter.setHandleWidth(7)
        self.controls_card, self.controls_layout = _card("Каталог фигур и параметры")
        self.controls_layout.addWidget(QLabel("Категория"))
        self.category = QComboBox(); self.category.addItems(["Плоские фигуры", "Пространственные тела"])
        self.controls_layout.addWidget(self.category)
        self.controls_layout.addWidget(QLabel("Фигура"))
        self.shape = QComboBox(); self.shape.addItems(PLANAR); self.controls_layout.addWidget(self.shape)
        self.parameter_card, self.parameter_layout = _card("Размеры и положение")
        self.controls_layout.addWidget(self.parameter_card)
        self.options_card, options = _card("Отображение")
        self.show_axes = QCheckBox("Оси X, Y, Z"); self.show_axes.setChecked(True); options.addWidget(self.show_axes)
        self.show_grid = QCheckBox("Координатная сетка"); self.show_grid.setChecked(True); options.addWidget(self.show_grid)
        self.show_vertices = QCheckBox("Показывать вершины"); self.show_vertices.setChecked(True); options.addWidget(self.show_vertices)
        self.show_edges = QCheckBox("Показывать рёбра / сетку"); self.show_edges.setChecked(True); options.addWidget(self.show_edges)
        self.show_faces = QCheckBox("Закрашенные грани"); self.show_faces.setChecked(True); options.addWidget(self.show_faces)
        self.wireframe = QCheckBox("Каркасный режим"); options.addWidget(self.wireframe)
        self.show_coordinates = QCheckBox("Подписи координат вершин"); self.show_coordinates.setChecked(True); options.addWidget(self.show_coordinates)
        self.controls_layout.addWidget(self.options_card)
        self.controls_layout.addStretch(1)
        left_scroll = QScrollArea(); left_scroll.setWidgetResizable(True); left_scroll.setFrameShape(QFrame.Shape.NoFrame)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff); left_scroll.setWidget(self.controls_card)
        self.splitter.addWidget(left_scroll)

        right = QWidget(); right_layout = QVBoxLayout(right); right_layout.setContentsMargins(0,0,0,0); right_layout.setSpacing(8)
        self.viewport_card, viewport_layout = _card()
        heading = QHBoxLayout(); self.title = QLabel("3D Геометрия"); self.title.setStyleSheet("font-size:17px;font-weight:750")
        self.hint = QLabel("ЛКМ — вращение · ПКМ — панорамирование · колёсико — масштаб"); self.hint.setObjectName("Muted"); self.hint.setWordWrap(True)
        heading.addWidget(self.title); heading.addWidget(self.hint,1)
        self.zoom_out = QPushButton("−"); self.zoom_in = QPushButton("+"); self.reset_view = QPushButton("Сброс вида")
        for button in (self.zoom_out,self.zoom_in,self.reset_view): button.setFixedHeight(28)
        heading.addWidget(self.zoom_out); heading.addWidget(self.zoom_in); heading.addWidget(self.reset_view)
        viewport_layout.addLayout(heading)
        self.figure = Figure(figsize=(7.8,4.5), facecolor="#11141c")
        self.canvas = FigureCanvasQTAgg(self.figure); self.canvas.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed); self.canvas.setMinimumWidth(0); self.canvas.setFixedHeight(386)
        viewport_layout.addWidget(self.canvas)
        self.render_status = QLabel("3D-объект можно вращать мышью; все координаты задаются математически.")
        self.render_status.setObjectName("Muted"); self.render_status.setWordWrap(True); viewport_layout.addWidget(self.render_status)
        right_layout.addWidget(self.viewport_card)
        self.properties_card, self.properties_layout = _card("Математические свойства")
        self.definition = QLabel(); self.definition.setWordWrap(True); self.definition.setObjectName("Muted"); self.properties_layout.addWidget(self.definition)
        self.counts = QLabel(); self.counts.setWordWrap(True); self.properties_layout.addWidget(self.counts)
        self.formulas = QLabel(); self.formulas.setWordWrap(True); self.formulas.setTextFormat(Qt.TextFormat.PlainText); self.formulas.setObjectName("Muted"); self.properties_layout.addWidget(self.formulas)
        right_layout.addWidget(self.properties_card)
        self.splitter.addWidget(right); self.splitter.setStretchFactor(0,3); self.splitter.setStretchFactor(1,7); self.splitter.setSizes([330,770])
        outer.addWidget(self.splitter,1)

        self.category.currentIndexChanged.connect(self._category_changed)
        self.shape.currentTextChanged.connect(self._shape_changed)
        for checkbox in (self.show_axes,self.show_grid,self.show_vertices,self.show_edges,self.show_faces,self.wireframe,self.show_coordinates):
            checkbox.toggled.connect(self.redraw)
        self.zoom_in.clicked.connect(lambda: self._zoom(0.8))
        self.zoom_out.clicked.connect(lambda: self._zoom(1.25))
        self.reset_view.clicked.connect(self._reset_camera)
        self.canvas.mpl_connect("scroll_event",self._on_scroll)
        self.canvas.mpl_connect("button_release_event",lambda _event: QTimer.singleShot(0,self._save_view))
        self._build_parameter_fields()
        self.redraw()

    def minimumSizeHint(self):
        return QSize(0,0)

    def set_viewport_height(self, height):
        height=max(290,min(460,int(height)))
        self.canvas.setFixedHeight(height-54)

    def _category_changed(self, index):
        old=self.shape.blockSignals(True); self.shape.clear()
        self.shape.addItems(PLANAR if index==0 else [item for item in SHAPES if item not in PLANAR])
        self.shape.blockSignals(old); self._shape_changed(self.shape.currentText())

    def _shape_changed(self, name):
        if not name: return
        self._camera_zoom=1.0; self._camera_pan=np.zeros(3); self._camera_orientation=(30,-60)
        self._build_parameter_fields(); self.redraw()

    def _build_parameter_fields(self):
        _clear_layout(self.parameter_layout); self.parameter_fields={}
        name=self.shape.currentText()
        if not name: return
        defaults=default_parameters(name)
        grid=QGridLayout(); grid.setColumnStretch(1,1)
        row=0
        for key,value in defaults.items():
            if key in ("plane","face"): continue
            label=QLabel(PARAMETER_LABELS.get(key,key)); label.setWordWrap(True); grid.addWidget(label,row,0)
            field=QDoubleSpinBox(); field.setRange(-1000,1000) if key in ("x","y","z") else field.setRange(-360,360) if key in ROTATION_KEYS else field.setRange(0.05,500)
            field.setDecimals(2); field.setSingleStep(0.25 if key in ROTATION_KEYS else 0.5); field.setValue(float(value)); field.valueChanged.connect(self.redraw)
            grid.addWidget(field,row,1); self.parameter_fields[key]=field; row+=1
        if "plane" in defaults:
            grid.addWidget(QLabel("Плоскость"),row,0); self.plane=QComboBox(); self.plane.addItems(["XY","XZ","YZ"]); self.plane.setCurrentText(str(defaults["plane"])); self.plane.currentTextChanged.connect(self.redraw); grid.addWidget(self.plane,row,1); row+=1
        if name=="Куб":
            grid.addWidget(QLabel("Подсветить грань"),row,0); self.face=QComboBox(); self.face.addItems(["Нижняя","Верхняя","Передняя","Правая","Задняя","Левая"]); self.face.currentIndexChanged.connect(self.redraw); grid.addWidget(self.face,row,1); row+=1
        self.parameter_layout.addLayout(grid)
        self.parameter_layout.addWidget(QLabel("Поворот: сначала X, затем Y, затем Z; координаты смещения задают начало фигуры."))

    def parameters(self):
        result={key:field.value() for key,field in self.parameter_fields.items()}
        if hasattr(self,"plane") and "plane" in default_parameters(self.shape.currentText()): result["plane"]=self.plane.currentText()
        if self.shape.currentText()=="Куб": result["face"]=self.face.currentIndex()
        return result

    def redraw(self, *_):
        if not self.shape.currentText(): return
        try:
            model=build_geometry(self.shape.currentText(),self.parameters())
            self.model=model; self._draw_model(model); self._show_properties(model)
            self.render_status.setText("Модель обновлена. ЛКМ — вращение, ПКМ — перемещение камеры, колёсико и кнопки — масштаб.")
            self.render_status.setStyleSheet("color:#69dcb2")
        except (ValueError,KeyError,OverflowError) as error:
            self.render_status.setText(str(error)); self.render_status.setStyleSheet("color:#ff9b88")

    def _draw_model(self, model):
        self.figure.clear(); ax=self.figure.add_subplot(111,projection="3d")
        ax.set_facecolor("#11141c"); self.figure.patch.set_facecolor("#11141c")
        ax.mouse_init(rotate_btn=1,pan_btn=3,zoom_btn=2)
        points=model.vertices
        if model.faces and self.show_faces.isChecked() and not self.wireframe.isChecked():
            colors=[(0.02,.82,.88,.76) if model.name=="Куб" and i==self.face.currentIndex() else (.08,.36,.43,.28) for i in range(len(model.faces))]
            collection=Poly3DCollection([points[list(face)] for face in model.faces],facecolors=colors,edgecolors="#4ce1e7",linewidths=.55)
            ax.add_collection3d(collection)
        if self.show_edges.isChecked() or self.wireframe.isChecked():
            edges=model.edges
            if model.name=="Сфера": edges=[edge for edge in edges if edge[0]%6==0 or edge[0]//48 != edge[1]//48]
            segments=[[points[a],points[b]] for a,b in edges]
            if segments: ax.add_collection3d(Line3DCollection(segments,colors="#55e6ed",linewidths=1.05,alpha=.94))
        if self.show_vertices.isChecked():
            indices=list(range(len(points)))
            if model.name=="Сфера": indices=indices[::max(1,len(indices)//150)]
            elif model.curved and len(indices)>100: indices=indices[::max(1,len(indices)//100)]
            shown=points[indices]
            ax.scatter(shown[:,0],shown[:,1],shown[:,2],color="#f1f6ff",s=9,depthshade=False)
        if self.show_coordinates.isChecked() and len(points)<=8:
            labels="ABCDEFGH"
            for index,point in enumerate(points):
                text=f"{labels[index]} ({point[0]:.2f}; {point[1]:.2f}; {point[2]:.2f})"
                ax.text(*point,text,color="#d5faff",fontsize=7)
        if self.show_edges.isChecked() and model.name=="Куб":
            face_index=self.face.currentIndex(); face=model.faces[face_index]
            p0,p2=points[face[0]],points[face[2]]
            ax.plot(*np.array([p0,p2]).T,color="#ffcc66",linewidth=2.0,label="Диагональ грани")
            d0,d1=points[0],points[6]
            ax.plot(*np.array([d0,d1]).T,color="#fb83c5",linewidth=2.0,label="Пространственная диагональ")
        mins=points.min(axis=0); maxs=points.max(axis=0); center=(mins+maxs)/2+self._camera_pan
        span=max(float(np.max(maxs-mins)),0.5)*0.68/self._camera_zoom
        ax.set_xlim(center[0]-span,center[0]+span); ax.set_ylim(center[1]-span,center[1]+span); ax.set_zlim(center[2]-span,center[2]+span)
        ax.view_init(elev=self._camera_orientation[0],azim=self._camera_orientation[1])
        ax.set_box_aspect((1,1,1))
        visible=self.show_axes.isChecked(); axis_color="#dce4f2" if visible else (0,0,0,0); tick_color="#aeb8cb" if visible else (0,0,0,0)
        ax.set_xlabel("X" if visible else "",color=axis_color); ax.set_ylabel("Y" if visible else "",color=axis_color); ax.set_zlabel("Z" if visible else "",color=axis_color)
        ax.tick_params(colors=tick_color,labelsize=7); ax.grid(self.show_grid.isChecked()); ax.set_axis_on()
        for axis in (ax.xaxis,ax.yaxis,ax.zaxis):
            axis.line.set_color(axis_color)
            axis.pane.set_facecolor((.07,.08,.11,.22) if self.show_grid.isChecked() else (0,0,0,0))
            axis.pane.set_edgecolor((.23,.27,.34,.5) if visible else (0,0,0,0))
        self._view_limits=(ax.get_xlim3d(),ax.get_ylim3d(),ax.get_zlim3d(),ax.elev,ax.azim)
        self.axes=ax
        self.figure.tight_layout(pad=1.0); self.canvas.draw_idle()

    def _show_properties(self, model):
        self.title.setText(model.name)
        self.definition.setText(model.definition)
        self.counts.setText(f"Вершины: {model.vertex_count}    ·    Рёбра: {model.edge_count}    ·    Грани: {model.face_count}")
        values="\n".join(value for _,value in model.properties)
        explanations="\n".join("• "+line for line in model.formula_explanations)
        self.formulas.setText(values+"\n\n"+explanations)

    def _zoom(self,factor):
        if not hasattr(self,"axes"): return
        self._camera_zoom /= factor
        for getter,setter in ((self.axes.get_xlim3d,self.axes.set_xlim3d),(self.axes.get_ylim3d,self.axes.set_ylim3d),(self.axes.get_zlim3d,self.axes.set_zlim3d)):
            lo,hi=getter(); mid=(lo+hi)/2; half=(hi-lo)*factor/2; setter(mid-half,mid+half)
        self._save_view(); self.canvas.draw_idle()

    def _on_scroll(self,event):
        if event.inaxes is self.axes: self._zoom(.88 if event.button=="up" else 1.14)

    def _save_view(self):
        if not hasattr(self,"axes") or self.model is None: return
        ax=self.axes; self._camera_orientation=(ax.elev,ax.azim)
        center=(self.model.vertices.min(axis=0)+self.model.vertices.max(axis=0))/2
        limits=(ax.get_xlim3d(),ax.get_ylim3d(),ax.get_zlim3d())
        self._camera_pan=np.array([(lo+hi)/2 for lo,hi in limits])-center
        self._view_limits=(*limits,ax.elev,ax.azim)

    def _reset_camera(self):
        self._view_limits=None; self._camera_zoom=1.0; self._camera_pan=np.zeros(3); self._camera_orientation=(30,-60); self.redraw()

