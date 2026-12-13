import pytest
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

from core.geometry3d import build_custom_geometry


def property_value(model, label):
    return next(value for key, value in model.properties if key == label)


def test_tetrahedron_volume_and_center_of_mass_from_ordered_faces():
    points = {"A": (0, 0, 0), "B": (1, 0, 0), "C": (0, 1, 0), "D": (0, 0, 1)}
    faces = [["A", "C", "B"], ["A", "B", "D"], ["B", "C", "D"], ["C", "A", "D"]]

    model = build_custom_geometry(points, faces=faces)

    assert model.vertex_count == "4"
    assert model.edge_count == "6"
    assert model.face_count == "4"
    assert float(property_value(model, "Объём замкнутого многогранника").split("= ")[1]) == pytest.approx(1 / 6)
    center = property_value(model, "Центр масс однородного тела").strip("() ").split("; ")
    assert [float(value) for value in center] == pytest.approx([0.25, 0.25, 0.25])


def test_cube_surface_area_volume_and_edge_lengths_are_calculated():
    points = {"A": (0, 0, 0), "B": (1, 0, 0), "C": (1, 1, 0), "D": (0, 1, 0),
              "E": (0, 0, 1), "F": (1, 0, 1), "G": (1, 1, 1), "H": (0, 1, 1)}
    faces = [["A", "D", "C", "B"], ["E", "F", "G", "H"], ["A", "B", "F", "E"],
             ["B", "C", "G", "F"], ["C", "D", "H", "G"], ["D", "A", "E", "H"]]

    model = build_custom_geometry(points, faces=faces)

    assert property_value(model, "Площадь поверхности") == "S = 6"
    assert property_value(model, "Объём замкнутого многогранника") == "V = 1"
    assert "A–B: 1" in property_value(model, "Длины рёбер")


def test_fractional_negative_coordinates_and_ordered_polygon_area_work():
    points = {"A": (-1.5, 0, 0), "B": (0.5, 0, 0), "C": (0.5, 2, 0), "D": (-1.5, 2, 0)}

    model = build_custom_geometry(points, faces=[["A", "B", "C", "D"]])

    assert property_value(model, "Площадь грани 1") == "S = 4"
    assert property_value(model, "Объём").startswith("Не рассчитан")


def test_all_point_distances_are_reported_separately_from_edge_lengths():
    points = {"A": (0, 0, 0), "B": (3, 0, 0), "C": (0, 4, 0)}

    model = build_custom_geometry(points, edges=[("A", "B")])

    distances = property_value(model, "Расстояния между точками")
    assert "3 пар" in distances
    assert "A–B: 3" in distances
    assert "A–C: 4" in distances
    assert "B–C: 5" in distances
    assert "A–B: 3" in property_value(model, "Длины рёбер")


def test_concave_planar_polygon_area_uses_ordered_boundary_without_fan_overcount():
    points = {"A": (0, 0, 0), "B": (3, 0, 0), "C": (3, 3, 0), "D": (2, 3, 0),
              "E": (2, 1, 0), "F": (1, 1, 0), "G": (1, 3, 0), "H": (0, 3, 0)}

    model = build_custom_geometry(points, faces=[["A", "B", "C", "D", "E", "F", "G", "H"]])

    assert property_value(model, "Площадь грани 1") == "S = 7"


@pytest.mark.parametrize("points,edges,faces,message", [
    ({"A": (0, 0, 0), "B": (1, 0, 0)}, [("A", "Z")], [], "две существующие точки"),
    ({"A": (0, 0, 0)}, [("A", "A")], [], "саму с собой"),
    ({"A": (0, 0, 0), "B": (1, 0, 0), "C": (2, 0, 0)}, [], [["A", "B", "C"]], "вырождена"),
    ({"A": (0, 0, 0), "B": (1, 0, 0), "C": (1, 1, 0), "D": (0, 1, 1)}, [], [["A", "B", "C", "D"]], "одной плоскости"),
])
def test_invalid_geometry_links_and_faces_are_rejected(points, edges, faces, message):
    with pytest.raises(ValueError, match=message):
        build_custom_geometry(points, edges, faces)


def test_unclosed_surface_reports_why_volume_is_unavailable():
    points = {"A": (0, 0, 0), "B": (1, 0, 0), "C": (0, 1, 0)}

    model = build_custom_geometry(points, faces=[["A", "B", "C"]])

    assert property_value(model, "Объём").startswith("Не рассчитан")
    assert "не каждое ребро входит ровно в две грани" in property_value(model, "Объём")


def test_geometry_workspace_custom_modes_update_from_the_coordinate_table():
    from PySide6.QtWidgets import QApplication
    from database.db import Database
    from ui.geometry_3d import Geometry3DWidget

    app=QApplication.instance() or QApplication([])
    db=Database(":memory:")
    widget=Geometry3DWidget(db)
    widget.mode.setCurrentText("Своя модель")
    widget._set_custom_data({"A":(0,0,0),"B":(1,0,0),"C":(0,1,0)},[("A","B")],[])
    assert widget.model.vertex_count=="3"
    widget.points_table.item(1,1).setText("-2.5")
    assert widget.model.vertices[1,0]==pytest.approx(-2.5)
    widget.mode.setCurrentText("Точки в пространстве")
    assert widget.model.edge_count=="0"
    widget._set_custom_data({"A":(0,0,0),"C":(1,0,0)},[],[])
    widget._add_point()
    assert widget.points_table.item(2,0).text()=="B"
    widget.geometry_examples.setCurrentText("Тетраэдр")
    widget.load_geometry_example.click()
    assert widget.mode.currentText()=="Многогранники"
    assert widget.model.face_count=="4"
    widget.close();db.conn.close();app.processEvents()


def test_geometry_editor_manages_relations_json_persistence_themes_and_sizes(monkeypatch, tmp_path, request):
    from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog
    from database.db import Database
    from ui.geometry_3d import Geometry3DWidget

    app=QApplication.instance() or QApplication([])
    previous_theme=app.property("_lrnmath_theme")
    request.addfinalizer(lambda:app.setProperty("_lrnmath_theme",previous_theme))
    db=Database(":memory:")
    widget=Geometry3DWidget(db)
    widget.mode.setCurrentText("Своя модель")
    points={"A":(-1.5,0,0),"B":(1.5,0,0),"C":(0,2,0),"D":(0,0,2)}
    widget._set_custom_data(points,[],[])

    widget.edge_start.setCurrentText("A");widget.edge_end.setCurrentText("B");widget._add_edge()
    assert widget._custom_edges==[("A","B")]
    widget.edge_list.setCurrentRow(0);widget._remove_selected_edge()
    assert widget._custom_edges==[]
    widget.face_vertices.setText("A, B, C");widget._add_face()
    assert widget._custom_faces==[["A","B","C"]]
    widget.face_list.setCurrentRow(0);widget._remove_selected_face()
    assert widget._custom_faces==[]
    widget._delete_point(3)
    assert widget._table_point_names()==["A","B","C"]

    monkeypatch.setattr(QInputDialog,"getText",lambda *args,**kwargs:("Тестовая модель",True))
    widget._save_custom_model()
    assert "Тестовая модель" in widget._saved_model_data()
    widget._clear_custom_model();widget._open_saved_model()
    assert widget._table_point_names()==["A","B","C"]

    export_path=tmp_path/"model.json"
    monkeypatch.setattr(QFileDialog,"getSaveFileName",lambda *args,**kwargs:(str(export_path),"JSON (*.json)"))
    widget._export_custom_model()
    assert export_path.is_file()
    widget._clear_custom_model()
    monkeypatch.setattr(QFileDialog,"getOpenFileName",lambda *args,**kwargs:(str(export_path),"JSON (*.json)"))
    widget._import_custom_model()
    assert widget._table_point_names()==["A","B","C"]

    widget.resize(640,480);widget.show();app.processEvents()
    app.setProperty("_lrnmath_theme","light");widget.redraw()
    assert widget.figure.get_facecolor()[:3]==pytest.approx((0.9608,0.9686,0.9843),abs=0.002)
    app.setProperty("_lrnmath_theme","dark");widget.redraw()
    assert widget.figure.get_facecolor()[:3]==pytest.approx((0.0667,0.0784,0.1098),abs=0.002)
    widget.resize(1920,1080);app.processEvents()
    assert widget.width()>=640
    app.setProperty("_lrnmath_theme",previous_theme)
    widget.close();db.conn.close();app.processEvents()
