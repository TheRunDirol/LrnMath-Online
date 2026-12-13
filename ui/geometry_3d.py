"""Interactive, compact 3D geometry workspace for Math Lab."""

import numpy as np
import json
from pathlib import Path
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from mpl_toolkits.mplot3d.art3d import Line3DCollection, Poly3DCollection
from PySide6.QtCore import Qt, QSize, QTimer
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFrame,
    QGridLayout, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QListWidget,
    QListWidgetItem, QLineEdit, QMessageBox, QPushButton, QScrollArea, QSplitter,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QSizePolicy,
)

from core.geometry3d import SHAPES, build_custom_geometry, build_geometry, default_parameters
from core.user_messages import user_error_message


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

    def __init__(self, db=None, parent=None):
        super().__init__(parent)
        self.db=db
        self.setObjectName("Geometry3DWorkspace")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.model = None
        self.parameter_fields = {}
        self._view_limits = None
        self._camera_zoom = 1.0
        self._camera_pan = np.zeros(3)
        self._camera_orientation = (30, -60)
        self._updating = False
        self._custom_active=False
        self._point_names=[]

        outer = QVBoxLayout(self); outer.setContentsMargins(0, 10, 0, 0); outer.setSpacing(8)
        self.splitter = QSplitter(Qt.Orientation.Horizontal); self.splitter.setChildrenCollapsible(False); self.splitter.setHandleWidth(7)
        self.controls_card, self.controls_layout = _card("Каталог фигур и параметры")
        self.controls_layout.addWidget(QLabel("Режим"))
        self.mode=QComboBox();self.mode.addItems(["Готовые фигуры","Своя модель","Точки в пространстве","Многогранники"]);self.controls_layout.addWidget(self.mode)
        self.category_label=QLabel("Категория");self.controls_layout.addWidget(self.category_label)
        self.category = QComboBox(); self.category.addItems(["Плоские фигуры", "Пространственные тела"])
        self.controls_layout.addWidget(self.category)
        self.shape_label=QLabel("Фигура");self.controls_layout.addWidget(self.shape_label)
        self.shape = QComboBox(); self.shape.addItems(PLANAR); self.controls_layout.addWidget(self.shape)
        self.parameter_card, self.parameter_layout = _card("Размеры и положение")
        self.controls_layout.addWidget(self.parameter_card)
        self._build_custom_editor()
        self.controls_layout.addWidget(self.custom_card)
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
        self.mode.currentIndexChanged.connect(self._mode_changed)
        for checkbox in (self.show_axes,self.show_grid,self.show_vertices,self.show_edges,self.show_faces,self.wireframe,self.show_coordinates):
            checkbox.toggled.connect(self.redraw)
        self.zoom_in.clicked.connect(lambda: self._zoom(0.8))
        self.zoom_out.clicked.connect(lambda: self._zoom(1.25))
        self.reset_view.clicked.connect(self._reset_camera)
        self.canvas.mpl_connect("scroll_event",self._on_scroll)
        self.canvas.mpl_connect("button_release_event",lambda _event: QTimer.singleShot(0,self._save_view))
        self._build_parameter_fields()
        self._mode_changed()
        self.redraw()

    def minimumSizeHint(self):
        return QSize(0,0)

    @staticmethod
    def _examples():
        cube_points={"A":(0,0,0),"B":(1,0,0),"C":(1,1,0),"D":(0,1,0),"E":(0,0,1),"F":(1,0,1),"G":(1,1,1),"H":(0,1,1)}
        cube_faces=[["A","D","C","B"],["E","F","G","H"],["A","B","F","E"],["B","C","G","F"],["C","D","H","G"],["D","A","E","H"]]
        cube_edges=[(a,b) for face in cube_faces for a,b in zip(face,face[1:]+face[:1])]
        tetra_points={"A":(0,0,0),"B":(1,0,0),"C":(0,1,0),"D":(0,0,1)}
        tetra_faces=[["A","C","B"],["A","B","D"],["B","C","D"],["C","A","D"]]
        tetra_edges=[("A","B"),("A","C"),("A","D"),("B","C"),("B","D"),("C","D")]
        prism_points={"A":(0,0,0),"B":(2,0,0),"C":(1,1.5,0),"D":(0,0,2),"E":(2,0,2),"F":(1,1.5,2)}
        prism_faces=[["A","C","B"],["D","E","F"],["A","B","E","D"],["B","C","F","E"],["C","A","D","F"]]
        prism_edges=[(a,b) for face in prism_faces for a,b in zip(face,face[1:]+face[:1])]
        pyramid_points={"A":(0,0,0),"B":(2,0,0),"C":(2,2,0),"D":(0,2,0),"S":(1,1,2)}
        pyramid_faces=[["A","D","C","B"],["A","B","S"],["B","C","S"],["C","D","S"],["D","A","S"]]
        pyramid_edges=[(a,b) for face in pyramid_faces for a,b in zip(face,face[1:]+face[:1])]
        box_points={name:(2*x,1*y,1.5*z) for name,(x,y,z) in cube_points.items()}
        return {"Тетраэдр":(tetra_points,tetra_edges,tetra_faces),"Куб":(cube_points,cube_edges,cube_faces),
                "Прямоугольный параллелепипед":(box_points,cube_edges,cube_faces),
                "Треугольная призма":(prism_points,prism_edges,prism_faces),
                "Четырёхугольная пирамида":(pyramid_points,pyramid_edges,pyramid_faces)}

    def _build_custom_editor(self):
        self.custom_card,box=_card("Редактор 3D-модели")
        box.addWidget(QLabel("Введите координаты; дробные и отрицательные значения поддерживаются."))
        self.custom_name=QLineEdit("Своя модель");self.custom_name.setPlaceholderText("Название модели");box.addWidget(self.custom_name)
        self.custom_name.textChanged.connect(self.redraw)
        self.points_table=QTableWidget(0,5);self.points_table.setHorizontalHeaderLabels(["Точка","X","Y","Z",""])
        self.points_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.points_table.horizontalHeader().setSectionResizeMode(4,QHeaderView.ResizeMode.ResizeToContents)
        self.points_table.verticalHeader().setVisible(False);self.points_table.setMaximumHeight(210);self.points_table.setMinimumHeight(120)
        self.points_table.itemChanged.connect(self._point_table_changed);box.addWidget(self.points_table)
        row=QHBoxLayout();self.add_point_button=QPushButton("+ Добавить точку");self.add_point_button.clicked.connect(self._add_point);row.addWidget(self.add_point_button)
        self.delete_all_points=QPushButton("Очистить точки");self.delete_all_points.clicked.connect(self._clear_custom_model);row.addWidget(self.delete_all_points);box.addLayout(row)
        self.edge_editor=QFrame();edge_layout=QVBoxLayout(self.edge_editor);edge_layout.setContentsMargins(0,0,0,0)
        edge_row=QHBoxLayout();self.edge_start=QComboBox();self.edge_end=QComboBox();self.add_edge_button=QPushButton("Соединить")
        edge_row.addWidget(self.edge_start,1);edge_row.addWidget(QLabel("—"));edge_row.addWidget(self.edge_end,1);edge_row.addWidget(self.add_edge_button);edge_layout.addLayout(edge_row)
        edge_actions=QHBoxLayout();self.edge_list=QListWidget();self.edge_list.setMaximumHeight(90);edge_actions.addWidget(self.edge_list,1)
        remove_edge=QPushButton("Удалить выбранное ребро");remove_edge.clicked.connect(self._remove_selected_edge);edge_actions.addWidget(remove_edge);edge_layout.addLayout(edge_actions);box.addWidget(self.edge_editor)
        self.add_edge_button.clicked.connect(self._add_edge)
        self.face_editor=QFrame();face_layout=QVBoxLayout(self.face_editor);face_layout.setContentsMargins(0,0,0,0)
        face_row=QHBoxLayout();self.face_vertices=QLineEdit();self.face_vertices.setPlaceholderText("Порядок вершин грани: A, B, C, D")
        self.add_face_button=QPushButton("Создать грань");self.add_face_button.clicked.connect(self._add_face);face_row.addWidget(self.face_vertices,1);face_row.addWidget(self.add_face_button);face_layout.addLayout(face_row)
        face_actions=QHBoxLayout();self.face_list=QListWidget();self.face_list.setMaximumHeight(90);face_actions.addWidget(self.face_list,1)
        remove_face=QPushButton("Удалить выбранную грань");remove_face.clicked.connect(self._remove_selected_face);face_actions.addWidget(remove_face);face_layout.addLayout(face_actions);box.addWidget(self.face_editor)
        self.geometry_examples=QComboBox();self.geometry_examples.addItems(self._examples().keys())
        preset_row=QHBoxLayout();preset_row.addWidget(QLabel("Пример многогранника"));preset_row.addWidget(self.geometry_examples,1)
        self.load_geometry_example=QPushButton("Загрузить пример");self.load_geometry_example.clicked.connect(self._load_geometry_example);preset_row.addWidget(self.load_geometry_example);box.addLayout(preset_row)
        self.saved_models=QComboBox();self.refresh_saved_button=QPushButton("↻");self.refresh_saved_button.setToolTip("Обновить список сохранённых моделей")
        self.save_model_button=QPushButton("Сохранить модель");self.load_model_button=QPushButton("Открыть");self.delete_model_button=QPushButton("Удалить")
        saved_row=QHBoxLayout();saved_row.addWidget(self.saved_models,1);saved_row.addWidget(self.refresh_saved_button);saved_row.addWidget(self.save_model_button);saved_row.addWidget(self.load_model_button);saved_row.addWidget(self.delete_model_button);box.addLayout(saved_row)
        self.refresh_saved_button.clicked.connect(self._refresh_saved_models);self.save_model_button.clicked.connect(self._save_custom_model)
        self.load_model_button.clicked.connect(self._open_saved_model);self.delete_model_button.clicked.connect(self._delete_saved_model)
        io_row=QHBoxLayout();self.import_model_button=QPushButton("Импорт JSON");self.export_model_button=QPushButton("Экспорт JSON")
        self.import_model_button.clicked.connect(self._import_custom_model);self.export_model_button.clicked.connect(self._export_custom_model)
        io_row.addWidget(self.import_model_button);io_row.addWidget(self.export_model_button);box.addLayout(io_row)
        self.custom_status=QLabel("Добавьте точки, соедините рёбра и задайте порядок вершин граней.");self.custom_status.setWordWrap(True);self.custom_status.setObjectName("Muted");box.addWidget(self.custom_status)
        self._custom_edges=[];self._custom_faces=[];self._previous_point_names=[]
        self.edge_list.currentRowChanged.connect(self.redraw);self.face_list.currentRowChanged.connect(self.redraw)
        self.points_table.currentCellChanged.connect(lambda *_:self.redraw())
        self._refresh_saved_models()

    def _mode_changed(self,*_):
        mode=self.mode.currentText();ready=mode=="Готовые фигуры";poly=mode=="Многогранники"
        for widget in (self.category_label,self.category,self.shape_label,self.shape,self.parameter_card):widget.setVisible(ready)
        self.custom_card.setVisible(not ready)
        self.edge_editor.setVisible(mode in {"Своя модель","Многогранники"})
        self.face_editor.setVisible(mode in {"Своя модель","Многогранники"})
        for widget in (self.geometry_examples,self.load_geometry_example):widget.setVisible(poly)
        self._custom_active=not ready
        if not ready:self._refresh_point_selects();self.redraw()
        else:self.redraw()

    def _add_point(self):
        existing={self.points_table.item(row,0).text().strip() for row in range(self.points_table.rowCount()) if self.points_table.item(row,0)}
        name=next((chr(ord("A")+index) for index in range(26) if chr(ord("A")+index) not in existing),None)
        if name is None:
            index=1
            while f"P{index}" in existing:index+=1
            name=f"P{index}"
        self._append_point_row(name,(0,0,0));self._refresh_point_selects();self.redraw()

    def _append_point_row(self,name,coordinates):
        row=self.points_table.rowCount();previous=self.points_table.blockSignals(True);self.points_table.insertRow(row)
        for column,value in enumerate((name,*coordinates)):
            item=QTableWidgetItem(str(value));self.points_table.setItem(row,column,item)
        remove=QPushButton("×");remove.setToolTip(f"Удалить точку {name}");remove.clicked.connect(lambda _=False,button=remove:self._delete_point(self.points_table.indexAt(button.pos()).row()))
        self.points_table.setCellWidget(row,4,remove);self.points_table.blockSignals(previous);self._previous_point_names=self._table_point_names()

    def _table_point_names(self):
        return [self.points_table.item(row,0).text().strip() if self.points_table.item(row,0) else "" for row in range(self.points_table.rowCount())]

    def _point_table_changed(self,item):
        if self._updating:return
        if item.column()==0:
            old=self._previous_point_names[item.row()] if item.row()<len(self._previous_point_names) else ""
            new=item.text().strip()
            if old and new and old!=new:
                self._custom_edges=[tuple(new if value==old else value for value in edge) for edge in self._custom_edges]
                self._custom_faces=[[new if value==old else value for value in face] for face in self._custom_faces]
                self._refresh_relation_lists()
        self._previous_point_names=self._table_point_names();self._refresh_point_selects();self.redraw()

    def _delete_point(self,row):
        if not 0<=row<self.points_table.rowCount():return
        name=self.points_table.item(row,0).text().strip() if self.points_table.item(row,0) else ""
        self._custom_edges=[edge for edge in self._custom_edges if name not in edge]
        self._custom_faces=[face for face in self._custom_faces if name not in face]
        self.points_table.removeRow(row);self._previous_point_names=self._table_point_names();self._refresh_relation_lists();self._refresh_point_selects();self.redraw()

    def _clear_custom_model(self):
        self.points_table.setRowCount(0);self._custom_edges=[];self._custom_faces=[];self._previous_point_names=[]
        self._refresh_relation_lists();self._refresh_point_selects();self.redraw()

    def _refresh_point_selects(self):
        if not hasattr(self,"edge_start"):return
        names=[name for name in self._table_point_names() if name]
        for selector in (self.edge_start,self.edge_end):
            previous=selector.currentText();selector.blockSignals(True);selector.clear();selector.addItems(names)
            if previous in names:selector.setCurrentText(previous)
            selector.blockSignals(False)

    def _refresh_relation_lists(self):
        self.edge_list.clear();self.edge_list.addItems([f"{a} — {b}" for a,b in self._custom_edges])
        self.face_list.clear();self.face_list.addItems([" → ".join(face) for face in self._custom_faces])

    def _add_edge(self):
        a,b=self.edge_start.currentText(),self.edge_end.currentText()
        if not a or not b or a==b:self.custom_status.setText("Для ребра выберите две разные точки.");return
        if not any(set(edge)=={a,b} for edge in self._custom_edges):self._custom_edges.append((a,b))
        self._refresh_relation_lists();self.redraw()

    def _remove_selected_edge(self):
        index=self.edge_list.currentRow()
        if 0<=index<len(self._custom_edges):self._custom_edges.pop(index);self._refresh_relation_lists();self.redraw()

    def _add_face(self):
        face=[value.strip() for value in self.face_vertices.text().replace(";",",").split(",") if value.strip()]
        if len(face)<3:self.custom_status.setText("Грань должна содержать минимум три вершины в заданном порядке.");return
        try:build_custom_geometry(self._custom_points(),self._custom_edges,[*self._custom_faces,face])
        except (ValueError,KeyError) as error:self.custom_status.setText(user_error_message(error,"Проверьте данные модели."));return
        self._custom_faces.append(face);self.face_vertices.clear();self._refresh_relation_lists();self.redraw()

    def _remove_selected_face(self):
        index=self.face_list.currentRow()
        if 0<=index<len(self._custom_faces):self._custom_faces.pop(index);self._refresh_relation_lists();self.redraw()

    def _custom_points(self):
        points={}
        for row in range(self.points_table.rowCount()):
            items=[self.points_table.item(row,column) for column in range(4)]
            if any(item is None for item in items):raise ValueError("Заполните имя точки и три координаты.")
            name=items[0].text().strip()
            try:coordinates=tuple(float(items[column].text().strip().replace(",",".")) for column in (1,2,3))
            except (ValueError,OverflowError) as error:raise ValueError("Координаты должны быть числами; используйте точку или запятую в дробной части.") from error
            if name in points:raise ValueError(f"Имя точки {name} повторяется.")
            points[name]=coordinates
        return points

    def _load_geometry_example(self):
        name=self.geometry_examples.currentText();values=self._examples()[name]
        self.custom_name.setText(name);self._set_custom_data(*values);self.mode.setCurrentText("Многогранники")

    def _set_custom_data(self,points,edges,faces):
        self.points_table.blockSignals(True);self.points_table.setRowCount(0)
        for name,coordinates in points.items():self._append_point_row(name,coordinates)
        self.points_table.blockSignals(False);self._custom_edges=list(edges);self._custom_faces=[list(face) for face in faces]
        self._previous_point_names=self._table_point_names();self._refresh_relation_lists();self._refresh_point_selects();self.redraw()

    def _custom_document(self):
        return {"version":1,"name":self.custom_name.text().strip() or "Своя модель",
                "points":self._custom_points(),"edges":[list(edge) for edge in self._custom_edges],"faces":self._custom_faces}

    def _saved_model_data(self):
        return (self.db.get_json_setting("math_lab_saved_3d_models_v1",{}) or {}) if self.db else {}

    def _refresh_saved_models(self):
        if not hasattr(self,"saved_models"):return
        selected=self.saved_models.currentText();models=self._saved_model_data()
        self.saved_models.blockSignals(True);self.saved_models.clear();self.saved_models.addItems(sorted(models))
        if selected in models:self.saved_models.setCurrentText(selected)
        self.saved_models.blockSignals(False)

    def _save_custom_model(self):
        if not self.db:self.custom_status.setText("Локальное хранилище недоступно.");return
        try:model=self._custom_document();build_custom_geometry(model["points"],model["edges"],model["faces"],name=model["name"])
        except (ValueError,KeyError) as error:self.custom_status.setText(user_error_message(error,"Проверьте данные модели."));return
        name,ok=QInputDialog.getText(self,"Сохранить 3D-модель","Название модели:",text=model["name"])
        if not ok:return
        name=name.strip()
        if not name:self.custom_status.setText("Укажите название модели.");return
        model["name"]=name;models=self._saved_model_data();models[name]=model;self.db.set_json_setting("math_lab_saved_3d_models_v1",models)
        self._refresh_saved_models();self.saved_models.setCurrentText(name);self.custom_status.setText(f"Модель «{name}» сохранена на этом устройстве.")

    def _open_saved_model(self):
        model=self._saved_model_data().get(self.saved_models.currentText())
        if not isinstance(model,dict):self.custom_status.setText("Сохранённая модель не найдена.");return
        try:build_custom_geometry(model.get("points"),model.get("edges",[]),model.get("faces",[]),name=model.get("name","Своя модель"))
        except (ValueError,KeyError) as error:self.custom_status.setText(f"Не удалось открыть модель. {user_error_message(error,'Проверьте выбранный файл.')}");return
        self.custom_name.setText(model.get("name","Своя модель"));self._set_custom_data(model["points"],model.get("edges",[]),model.get("faces",[]));self.mode.setCurrentText("Своя модель")

    def _delete_saved_model(self):
        name=self.saved_models.currentText();models=self._saved_model_data()
        if name not in models:return
        if QMessageBox.question(self,"Удалить модель",f"Удалить сохранённую модель «{name}»?")==QMessageBox.StandardButton.Yes:
            del models[name];self.db.set_json_setting("math_lab_saved_3d_models_v1",models);self._refresh_saved_models()

    def _export_custom_model(self):
        try:model=self._custom_document();build_custom_geometry(model["points"],model["edges"],model["faces"],name=model["name"])
        except (ValueError,KeyError) as error:self.custom_status.setText(user_error_message(error,"Проверьте данные модели."));return
        path,_=QFileDialog.getSaveFileName(self,"Экспорт 3D-модели",f"{model['name']}.json","JSON (*.json)")
        if not path:return
        try:Path(path).write_text(json.dumps(model,ensure_ascii=False,indent=2),encoding="utf-8")
        except OSError:self.custom_status.setText("Не удалось сохранить файл модели.");return
        self.custom_status.setText("Модель экспортирована в JSON.")

    def _import_custom_model(self):
        path,_=QFileDialog.getOpenFileName(self,"Импорт 3D-модели","","JSON (*.json)")
        if not path:return
        try:
            source_path=Path(path)
            if source_path.stat().st_size>1_000_000:raise ValueError("Файл модели превышает 1 МБ.")
            model=json.loads(source_path.read_text(encoding="utf-8"))
            if not isinstance(model,dict) or model.get("version")!=1:raise ValueError("Неизвестная версия файла модели.")
            build_custom_geometry(model.get("points"),model.get("edges",[]),model.get("faces",[]),name=model.get("name","Своя модель"))
        except (OSError,json.JSONDecodeError,ValueError,KeyError) as error:self.custom_status.setText(f"Импорт не выполнен. {user_error_message(error,'Выберите корректный JSON-файл модели.')}");return
        self.custom_name.setText(str(model.get("name","Своя модель")));self._set_custom_data(model["points"],model.get("edges",[]),model.get("faces",[]));self.mode.setCurrentText("Своя модель")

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
        if self._custom_active:
            try:
                points=self._custom_points()
                if not points:
                    self.model=None;self.figure.clear();self.axes=self.figure.add_subplot(111,projection="3d")
                    light=QApplication.instance() is not None and QApplication.instance().property("_lrnmath_theme")=="light"
                    background="#f5f7fb" if light else "#11141c";self.axes.set_facecolor(background);self.figure.patch.set_facecolor(background)
                    self.axes.text2D(.08,.9,"Добавьте точки, чтобы построить модель",transform=self.axes.transAxes,color="#53657a" if light else "#b7c9da")
                    self.canvas.draw_idle();self.custom_status.setText("Модель пока пуста. Расстановка вершин влияет на масштаб сцены автоматически.");return
                point_mode=self.mode.currentText()=="Точки в пространстве"
                model=build_custom_geometry(points,[] if point_mode else self._custom_edges,
                    [] if point_mode else self._custom_faces,name=self.custom_name.text().strip() or "Своя модель")
                self._point_names=list(points)
                self.model=model;self._draw_model(model);self._show_properties(model)
                self.custom_status.setText("Модель обновлена автоматически. Порядок вершин грани берётся из списка слева.")
                self.render_status.setText("Модель обновлена · ЛКМ — вращение · ПКМ — перемещение камеры · колесо — масштаб.")
                return
            except (ValueError,KeyError,OverflowError) as error:
                message=user_error_message(error,"Не удалось построить модель. Проверьте координаты и связи.");self.custom_status.setText(message);self.render_status.setText(message);self.render_status.setStyleSheet("color:#ff9b88");return
        if not self.shape.currentText(): return
        try:
            model=build_geometry(self.shape.currentText(),self.parameters())
            self.model=model; self._draw_model(model); self._show_properties(model)
            self.render_status.setText("Модель обновлена. ЛКМ — вращение, ПКМ — перемещение камеры, колёсико и кнопки — масштаб.")
            self.render_status.setStyleSheet("color:#69dcb2")
        except (ValueError,KeyError,OverflowError) as error:
            self.render_status.setText(user_error_message(error,"Не удалось обновить модель. Проверьте геометрические данные.")); self.render_status.setStyleSheet("color:#ff9b88")

    def _draw_model(self, model):
        light=QApplication.instance() is not None and QApplication.instance().property("_lrnmath_theme")=="light"
        background="#f5f7fb" if light else "#11141c"
        foreground="#26374b" if light else "#dce4f2"
        muted="#53657a" if light else "#aeb8cb"
        self.figure.clear(); ax=self.figure.add_subplot(111,projection="3d")
        ax.set_facecolor(background); self.figure.patch.set_facecolor(background)
        ax.mouse_init(rotate_btn=1,pan_btn=3,zoom_btn=2)
        points=model.vertices
        if model.faces and self.show_faces.isChecked() and not self.wireframe.isChecked():
            palette=[(.08,.58,.65,.40),(.31,.42,.78,.37),(.62,.35,.63,.35),(.82,.47,.22,.36),(.29,.64,.40,.35),(.68,.62,.24,.35)]
            selected_face=self.face_list.currentRow() if self._custom_active else self.face.currentIndex() if model.name=="Куб" else -1
            colors=([(0.02,.82,.88,.82) if i==selected_face else palette[i%len(palette)] for i in range(len(model.faces))]
                    if self._custom_active else [(0.02,.82,.88,.76) if model.name=="Куб" and i==self.face.currentIndex() else (.08,.36,.43,.28) for i in range(len(model.faces))])
            collection=Poly3DCollection([points[list(face)] for face in model.faces],facecolors=colors,edgecolors="#4ce1e7",linewidths=.55)
            ax.add_collection3d(collection)
        if self.show_edges.isChecked() or self.wireframe.isChecked():
            edges=model.edges
            if model.name=="Сфера": edges=[edge for edge in edges if edge[0]%6==0 or edge[0]//48 != edge[1]//48]
            segments=[[points[a],points[b]] for a,b in edges]
            if segments: ax.add_collection3d(Line3DCollection(segments,colors="#168c98" if light else "#55e6ed",linewidths=1.05,alpha=.94))
            if self._custom_active and 0<=self.edge_list.currentRow()<len(self._custom_edges):
                names=self._point_names;selected=self._custom_edges[self.edge_list.currentRow()]
                if selected[0] in names and selected[1] in names:
                    a,b=names.index(selected[0]),names.index(selected[1]);ax.plot(*np.array([points[a],points[b]]).T,color="#ffbd59",linewidth=3.2,zorder=6)
        if self.show_vertices.isChecked():
            indices=list(range(len(points)))
            if model.name=="Сфера": indices=indices[::max(1,len(indices)//150)]
            elif model.curved and len(indices)>100: indices=indices[::max(1,len(indices)//100)]
            shown=points[indices]
            colors=np.tile(np.array([.14,.22,.32] if light else [.95,.97,1.]),(len(shown),1))
            if self._custom_active and 0<=self.points_table.currentRow()<len(shown):colors[self.points_table.currentRow()]=[1.,.58,.12]
            ax.scatter(shown[:,0],shown[:,1],shown[:,2],color=colors,s=22 if self._custom_active else 9,depthshade=False)
        if self.show_coordinates.isChecked() and (len(points)<=8 or self._custom_active and len(points)<=40):
            labels=self._point_names if self._custom_active else list("ABCDEFGH")
            for index,point in enumerate(points):
                label=labels[index] if index<len(labels) else str(index+1)
                text=f"{label} ({point[0]:.3g}; {point[1]:.3g}; {point[2]:.3g})"
                ax.text(*point,text,color="#146a76" if light else "#d5faff",fontsize=7)
        if self.show_edges.isChecked() and model.name=="Куб" and not self._custom_active:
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
        visible=self.show_axes.isChecked(); axis_color=foreground if visible else (0,0,0,0); tick_color=muted if visible else (0,0,0,0)
        ax.set_xlabel("X" if visible else "",color=axis_color); ax.set_ylabel("Y" if visible else "",color=axis_color); ax.set_zlabel("Z" if visible else "",color=axis_color)
        ax.tick_params(colors=tick_color,labelsize=7); ax.grid(self.show_grid.isChecked()); ax.set_axis_on()
        for axis in (ax.xaxis,ax.yaxis,ax.zaxis):
            axis.line.set_color(axis_color)
            axis.pane.set_facecolor((.84,.88,.93,.32) if light and self.show_grid.isChecked() else (.07,.08,.11,.22) if self.show_grid.isChecked() else (0,0,0,0))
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

