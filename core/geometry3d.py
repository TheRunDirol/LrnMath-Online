"""Mathematical models for the interactive 3D geometry lab.

The mesh is only a rendering approximation for curved objects; reported
geometric properties always use the exact formulas shown in each model.
"""

from dataclasses import dataclass, field
from math import acos, cos, pi, radians, sin, sqrt
import re

import numpy as np


SHAPES = (
    "Квадрат", "Прямоугольник", "Треугольник", "Окружность", "Куб",
    "Прямоугольный параллелепипед", "Треугольная призма",
    "Четырёхугольная пирамида", "Цилиндр", "Конус", "Сфера",
)


@dataclass
class GeometryModel:
    name: str
    definition: str
    vertices: np.ndarray
    faces: list[tuple[int, ...]]
    edges: list[tuple[int, int]]
    vertex_count: str
    edge_count: str
    face_count: str
    properties: list[tuple[str, str]] = field(default_factory=list)
    formula_explanations: list[str] = field(default_factory=list)
    is_solid: bool = False
    curved: bool = False
    diagonals: list[tuple[int, int]] = field(default_factory=list)


def build_custom_geometry(points, edges=(), faces=(), *, name="Своя модель", max_points=300):
    """Validate named vertices and ordered faces, then calculate available geometry."""
    if not isinstance(points, dict) or not 1 <= len(points) <= max_points:
        raise ValueError(f"Добавьте от 1 до {max_points} точек.")
    names=list(points)
    if any(not isinstance(value,str) or not re.fullmatch(r"[A-Za-zА-Яа-яЁё][A-Za-zА-Яа-яЁё0-9_]{0,15}",value) for value in names):
        raise ValueError("Имя точки должно начинаться с буквы и содержать не более 16 букв, цифр или подчёркиваний.")
    if len(set(names))!=len(names):raise ValueError("Имена точек должны быть уникальными.")
    indices={value:index for index,value in enumerate(names)}
    try:vertices=np.asarray([points[value] for value in names],dtype=float)
    except (TypeError,ValueError,OverflowError) as error:raise ValueError("Координаты должны быть числами.") from error
    if vertices.shape!=(len(names),3) or not np.isfinite(vertices).all():raise ValueError("У каждой точки должны быть конечные координаты X, Y и Z.")
    if np.any(np.abs(vertices)>1_000_000):raise ValueError("Модуль координаты не должен превышать 1 000 000.")

    if not isinstance(edges,(tuple,list)) or not isinstance(faces,(tuple,list)):
        raise ValueError("Список рёбер и граней имеет неверный формат.")
    if len(edges)>3000:raise ValueError("Для быстрой отрисовки модель может содержать не более 3000 рёбер.")
    if len(faces)>300:raise ValueError("Модель может содержать не более 300 граней.")
    normalized_edges=[];edge_set=set()
    for pair in edges:
        if (not isinstance(pair,(tuple,list)) or len(pair)!=2 or
                any(not isinstance(value,str) or value not in indices for value in pair)):
            raise ValueError("Каждое ребро должно ссылаться на две существующие точки.")
        a,b=indices[pair[0]],indices[pair[1]]
        if a==b:raise ValueError("Нельзя соединить точку саму с собой.")
        key=tuple(sorted((a,b)))
        if key not in edge_set:normalized_edges.append(key);edge_set.add(key)

    normalized_faces=[];face_area_values=[]
    for face in faces:
        if not isinstance(face,(tuple,list)) or len(face)<3 or len(face)>len(names):raise ValueError("Грань должна содержать не менее трёх точек в заданном порядке.")
        if any(not isinstance(vertex,str) or vertex not in indices for vertex in face):raise ValueError("Грань ссылается на несуществующую точку.")
        if len(set(face))!=len(face):raise ValueError("В одной грани нельзя повторять точку.")
        face_indices=tuple(indices[vertex] for vertex in face)
        coords=vertices[list(face_indices)]
        normal=np.cross(coords[1]-coords[0],coords[2]-coords[0]);norm=float(np.linalg.norm(normal))
        if norm<=1e-12:raise ValueError("Грань вырождена: её точки не задают площадь.")
        unit=normal/norm;scale=max(1.,float(np.max(np.linalg.norm(coords-coords[0],axis=1))))
        if np.max(np.abs((coords-coords[0])@unit))>1e-8*scale:raise ValueError("Точки каждой грани должны лежать в одной плоскости.")
        projected=np.delete(coords,int(np.argmax(np.abs(unit))),axis=1)
        def crosses(a,b,c,d):
            def turn(p,q,r):return float(np.cross(q-p,r-p))
            first,second=turn(a,b,c),turn(a,b,d)
            third,fourth=turn(c,d,a),turn(c,d,b)
            epsilon=1e-10*scale*scale
            return first*second < -epsilon and third*fourth < -epsilon
        for i in range(len(face)):
            a,b=projected[i],projected[(i+1)%len(face)]
            if np.linalg.norm(b-a)<=1e-12:raise ValueError("Грань содержит совпадающие соседние точки.")
            for j in range(i+2,len(face)):
                if i==0 and j==len(face)-1:continue
                if crosses(a,b,projected[j],projected[(j+1)%len(face)]):
                    raise ValueError("Рёбра грани не должны пересекаться.")
        area=float(np.linalg.norm(sum(
            (np.cross(coords[i],coords[(i+1)%len(coords)]) for i in range(len(coords))),
            start=np.zeros(3),
        )))/2
        if area<=1e-12:raise ValueError("Площадь грани должна быть положительной.")
        normalized_faces.append(face_indices);face_area_values.append(area)

    used_edges=set(edge_set)
    for face in normalized_faces:
        for i,a in enumerate(face):
            b=face[(i+1)%len(face)];used_edges.add(tuple(sorted((a,b))))
    edge_rows=sorted(used_edges)
    point_distances=[]
    for a in range(len(names)):
        for b in range(a+1,len(names)):
            point_distances.append((names[a],names[b],float(np.linalg.norm(vertices[b]-vertices[a]))))
    distance_text=", ".join(f"{a}–{b}: {distance:.5g}" for a,b,distance in point_distances)
    properties=[("Расстояния между точками",f"{len(point_distances)} пар; {distance_text[:1100]}"+
                 (" … список сокращён" if len(distance_text)>1100 else ""))]
    degrees={index:[] for index in range(len(names))}
    edge_lengths=[]
    for a,b in edge_rows:
        vector=vertices[b]-vertices[a];length=float(np.linalg.norm(vector));edge_lengths.append(length)
        degrees[a].append(vector);degrees[b].append(-vector)
    properties.append(("Количество рёбер",str(len(edge_rows))))
    if edge_lengths:properties.append(("Длины рёбер",", ".join(f"{names[a]}–{names[b]}: {length:.5g}" for (a,b),length in zip(edge_rows,edge_lengths))[:1200]))
    angles=[];angle_checks=0;angles_truncated=False
    for vertex,vectors in degrees.items():
        for i in range(len(vectors)):
            for j in range(i+1,len(vectors)):
                if angle_checks>=20000:angles_truncated=True;break
                denominator=float(np.linalg.norm(vectors[i])*np.linalg.norm(vectors[j]))
                if denominator:
                    cosine=float(np.clip(np.dot(vectors[i],vectors[j])/denominator,-1,1))
                    angle_checks+=1
                    if len(angles)<40:angles.append(f"{names[vertex]}: {acos(cosine)*180/pi:.4g}°")
            if angles_truncated:break
        if angles_truncated:break
    if angles:properties.append(("Углы между рёбрами",", ".join(angles)+(" … вычисление ограничено для быстродействия" if angles_truncated or angle_checks>40 else "")))
    if face_area_values:
        for i,area in enumerate(face_area_values):properties.append((f"Площадь грани {i+1}",f"S = {area:.7g}"))
        properties.append(("Площадь поверхности",f"S = {sum(face_area_values):.7g}"))

    edge_uses={};orientation={}
    for face in normalized_faces:
        for i,a in enumerate(face):
            b=face[(i+1)%len(face)];key=tuple(sorted((a,b)))
            edge_uses[key]=edge_uses.get(key,0)+1
            orientation[key]=orientation.get(key,0)+(1 if (a,b)==key else -1)
    closed=bool(normalized_faces) and bool(edge_uses) and all(count==2 for count in edge_uses.values())
    oriented=closed and all(orientation[key]==0 for key in edge_uses)
    explanations=[]
    if closed and oriented:
        signed_volume=0.;weighted=np.zeros(3)
        for face in normalized_faces:
            a=vertices[face[0]]
            for i in range(1,len(face)-1):
                b,c=vertices[face[i]],vertices[face[i+1]]
                volume=float(np.dot(a,np.cross(b,c)))/6
                signed_volume+=volume;weighted+=volume*(a+b+c)/4
        volume=abs(signed_volume)
        if volume>1e-12:
            center=weighted/signed_volume
            properties.extend((("Объём замкнутого многогранника",f"V = {volume:.7g}"),
                               ("Центр масс однородного тела",f"({center[0]:.6g}; {center[1]:.6g}; {center[2]:.6g})")))
            explanations.append("Объём и центр масс рассчитаны по ориентированным треугольникам поверхности.")
        else:properties.append(("Объём","Не рассчитан: замкнутая поверхность имеет нулевой объём."))
    elif normalized_faces:
        reason="у каждой пары соседних граней нужно согласовать направление обхода" if closed else "не каждое ребро входит ровно в две грани"
        properties.append(("Объём",f"Не рассчитан: {reason}."))
    else:properties.append(("Объём","Не рассчитан: грани не заданы."))
    model=_model(name,"Пользовательская 3D-модель из именованных точек, рёбер и упорядоченных граней.",
                 vertices,normalized_faces,properties=properties,explanations=explanations,solid=closed and oriented)
    model.edges=edge_rows
    model.vertex_count=str(len(names));model.edge_count=str(len(edge_rows));model.face_count=str(len(normalized_faces))
    return model


def validate_constructions(points, objects):
    """Validate additional lines, vectors and planes against mathematical points."""
    if not isinstance(objects,list) or len(objects)>300:
        raise ValueError("Допускается не более 300 дополнительных построений.")
    vertices=build_custom_geometry(points).vertices
    indices={name:index for index,name in enumerate(points)}
    for obj in objects:
        if not isinstance(obj,dict) or obj.get("kind") not in {"line","vector","plane"}:
            raise ValueError("Неверный тип построения.")
        names=obj.get("points")
        expected=3 if obj["kind"]=="plane" else 2
        if not isinstance(names,list) or len(names)!=expected or any(not isinstance(name,str) for name in names) or len(set(names))!=expected or any(name not in indices for name in names):
            raise ValueError("Построение ссылается на неверные точки.")
        color=obj.get("color","#55e6ed")
        if not isinstance(color,str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}",color):
            raise ValueError("Цвет должен быть задан шестизначным HEX-кодом.")
        a,b=(vertices[indices[name]] for name in names[:2])
        if np.linalg.norm(b-a)<=1e-12:raise ValueError("Построение содержит совпадающие точки.")
        if expected==3:
            c=vertices[indices[names[2]]]
            if np.linalg.norm(np.cross(b-a,c-a))<=1e-12:
                raise ValueError("Три точки плоскости должны быть неколлинеарны.")


def default_parameters(name: str) -> dict[str, float | str]:
    """Return editable parameter defaults for a supported figure."""
    common = {"x": 0.0, "y": 0.0, "z": 0.0, "rx": 0.0, "ry": 0.0, "rz": 0.0}
    specific = {
        "Квадрат": {"side": 2.0, "plane": "XY"},
        "Прямоугольник": {"width": 3.0, "height": 2.0, "plane": "XY"},
        "Треугольник": {"base": 3.0, "height": 2.0, "plane": "XY"},
        "Окружность": {"radius": 1.5, "plane": "XY"},
        "Куб": {"side": 2.0, "face": 0},
        "Прямоугольный параллелепипед": {"length": 3.0, "width": 2.0, "height": 1.5},
        "Треугольная призма": {"base": 3.0, "height": 2.0, "length": 2.5},
        "Четырёхугольная пирамида": {"side": 2.5, "height": 3.0},
        "Цилиндр": {"radius": 1.5, "height": 3.0},
        "Конус": {"radius": 1.5, "height": 3.0},
        "Сфера": {"radius": 1.5},
    }
    if name not in specific:
        raise ValueError(f"Неизвестная фигура: {name}")
    return {**common, **specific[name]}


def _positive(params, key):
    value = float(params[key])
    if not np.isfinite(value) or value <= 0:
        raise ValueError("Размеры должны быть конечными положительными числами.")
    return value


def _transform(points, params, center=None):
    points = np.asarray(points, dtype=float)
    center = np.asarray(center if center is not None else points.mean(axis=0), dtype=float)
    rx, ry, rz = (radians(float(params.get(key, 0))) for key in ("rx", "ry", "rz"))
    sx, cx = sin(rx), cos(rx); sy, cy = sin(ry), cos(ry); sz, cz = sin(rz), cos(rz)
    # The UI names the order explicitly: rotate about X, then Y, then Z.
    mx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    my = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    mz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    rotation = mz @ my @ mx
    offset = np.array([float(params.get(axis, 0)) for axis in ("x", "y", "z")])
    return (points - center) @ rotation.T + center + offset


def _edges_from_faces(faces):
    edges = set()
    for face in faces:
        for index, start in enumerate(face):
            end = face[(index + 1) % len(face)]
            edges.add(tuple(sorted((int(start), int(end)))))
    return sorted(edges)


def _planar(points2, plane):
    axes = {"XY": (0, 1), "XZ": (0, 2), "YZ": (1, 2)}
    if plane not in axes:
        raise ValueError("Выберите плоскость XY, XZ или YZ.")
    points = np.zeros((len(points2), 3), dtype=float)
    first, second = axes[plane]
    points[:, first] = np.asarray(points2)[:, 0]
    points[:, second] = np.asarray(points2)[:, 1]
    return points


def _model(name, definition, vertices, faces, *, properties=(), explanations=(), solid=False,
           curved=False, vertex_count=None, edge_count=None, face_count=None, diagonals=()):
    vertices = np.asarray(vertices, dtype=float)
    faces = [tuple(face) for face in faces]
    edges = _edges_from_faces(faces)
    return GeometryModel(
        name=name, definition=definition, vertices=vertices, faces=faces, edges=edges,
        vertex_count=str(len(vertices)) if vertex_count is None else vertex_count,
        edge_count=str(len(edges)) if edge_count is None else edge_count,
        face_count=str(len(faces)) if face_count is None else face_count,
        properties=list(properties), formula_explanations=list(explanations),
        is_solid=solid, curved=curved, diagonals=list(diagonals),
    )


def build_geometry(name: str, params: dict | None = None, *, resolution=48) -> GeometryModel:
    """Create exact geometry data and formula results for one catalog figure."""
    params = {**default_parameters(name), **(params or {})}
    resolution = max(16, min(128, int(resolution)))

    if name == "Квадрат":
        a = _positive(params, "side"); plane = params.get("plane", "XY")
        points = _planar([(0, 0), (a, 0), (a, a), (0, a)], plane)
        points = _transform(points, params, points.mean(axis=0))
        return _model(name, "Квадрат — четырёхугольник с равными сторонами и прямыми углами; в пространстве он лежит в выбранной плоскости.",
            points, [(0, 1, 2, 3)], properties=[("Сторона", f"a = {a:g}"), ("Площадь", f"S = a² = {a*a:g}"), ("Периметр", f"P = 4a = {4*a:g}"), ("Плоскость", plane)],
            explanations=["S = a²: площадь равна произведению стороны на себя.", "P = 4a: у квадрата четыре одинаковые стороны."], vertex_count="4", edge_count="4", face_count="1 плоская")

    if name == "Прямоугольник":
        w = _positive(params, "width"); h = _positive(params, "height"); plane = params.get("plane", "XY")
        points = _planar([(0, 0), (w, 0), (w, h), (0, h)], plane)
        points = _transform(points, params, points.mean(axis=0))
        return _model(name, "Прямоугольник — четырёхугольник с прямыми углами и попарно равными противоположными сторонами.", points, [(0,1,2,3)],
            properties=[("Стороны", f"a = {w:g}, b = {h:g}"), ("Площадь", f"S = ab = {w*h:g}"), ("Периметр", f"P = 2(a+b) = {2*(w+h):g}"), ("Плоскость", plane)],
            explanations=["S = ab: перемножаем длину и ширину.", "P = 2(a+b): складываем по паре равных сторон."], vertex_count="4", edge_count="4", face_count="1 плоская")

    if name == "Треугольник":
        b = _positive(params, "base"); h = _positive(params, "height"); plane = params.get("plane", "XY")
        p2 = [(0,0), (b,0), (b/2,h)]
        points = _transform(_planar(p2, plane), params)
        side = sqrt((b/2)**2+h**2); perimeter = b+2*side; area=b*h/2
        return _model(name, "Треугольник — многоугольник с тремя сторонами; модель показывает равнобедренный треугольник по основанию и высоте.", points, [(0,1,2)],
            properties=[("Основание и высота", f"b = {b:g}, h = {h:g}"), ("Площадь", f"S = bh/2 = {area:g}"), ("Периметр модели", f"P = b + 2√((b/2)²+h²) = {perimeter:.5g}"), ("Плоскость", plane)],
            explanations=["S = bh/2: прямоугольник с тем же основанием и высотой вдвое больше треугольника."], vertex_count="3", edge_count="3", face_count="1 плоская")

    if name == "Окружность":
        r = _positive(params, "radius"); plane = params.get("plane", "XY")
        angles = np.linspace(0, 2*pi, resolution, endpoint=False)
        points = _transform(_planar(np.c_[r*np.cos(angles), r*np.sin(angles)], plane), params)
        return _model(name, "Окружность — множество точек плоскости, равноудалённых от центра; отображаемая ломаная лишь приближает её границу.", points, [tuple(range(resolution))],
            properties=[("Радиус", f"r = {r:g}"), ("Длина окружности", f"L = 2πr = {2*pi*r:.6g}"), ("Площадь круга", f"S = πr² = {pi*r*r:.6g}"), ("Плоскость", plane)],
            explanations=["L = 2πr — длина границы круга.", "S = πr² — площадь круга радиуса r."], curved=True, vertex_count="бесконечно много", edge_count="непрерывная кривая", face_count="1 плоская область")

    if name in ("Куб", "Прямоугольный параллелепипед"):
        if name == "Куб":
            a = _positive(params, "side"); sizes=(a,a,a); title="Куб"; definition="Куб — прямоугольный параллелепипед, у которого все рёбра равны."
        else:
            l=_positive(params,"length"); w=_positive(params,"width"); h=_positive(params,"height"); sizes=(l,w,h); title=name
            definition="Прямоугольный параллелепипед — тело с шестью прямоугольными гранями."
        l,w,h=sizes
        base=np.array([[0,0,0],[l,0,0],[l,w,0],[0,w,0],[0,0,h],[l,0,h],[l,w,h],[0,w,h]],float)
        points=_transform(base,params,base.mean(axis=0))
        faces=[(0,1,2,3),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
        if title == "Куб":
            area=6*l*l; volume=l**3; face_d=l*sqrt(2); space_d=l*sqrt(3)
            props=[("Ребро",f"a = {l:g}"),("Площадь поверхности",f"S = 6a² = {area:g}"),("Объём",f"V = a³ = {volume:g}"),("Диагональ грани",f"d₍гр₎ = a√2 = {face_d:.6g}"),("Пространственная диагональ",f"d = a√3 = {space_d:.6g}")]
            expl=["S = 6a²: у куба шесть квадратных граней площадью a².","V = a³: объём — произведение трёх равных измерений.","Диагональ грани следует из теоремы Пифагора: √(a²+a²)=a√2.","Пространственная диагональ: √((a√2)²+a²)=a√3."]
        else:
            area=2*(l*w+l*h+w*h); volume=l*w*h; d=sqrt(l*l+w*w+h*h)
            props=[("Размеры",f"a = {l:g}, b = {w:g}, c = {h:g}"),("Площадь поверхности",f"S = 2(ab+ac+bc) = {area:g}"),("Объём",f"V = abc = {volume:g}"),("Пространственная диагональ",f"d = √(a²+b²+c²) = {d:.6g}")]
            expl=["Две грани каждого из трёх типов дают S = 2(ab+ac+bc).","Объём равен произведению длины, ширины и высоты."]
        diagonals=[(0,6),(1,7),(2,4),(3,5)]
        return _model(title,definition,points,faces,properties=props,explanations=expl,solid=True,diagonals=diagonals)

    if name == "Треугольная призма":
        b=_positive(params,"base"); tri_h=_positive(params,"height"); length=_positive(params,"length")
        side=sqrt((b/2)**2+tri_h**2); base_area=b*tri_h/2; volume=base_area*length; surface=2*base_area+length*(b+2*side)
        base=np.array([[0,0,0],[b,0,0],[b/2,tri_h,0],[0,0,length],[b,0,length],[b/2,tri_h,length]],float)
        points=_transform(base,params,base.mean(axis=0)); faces=[(0,1,2),(3,5,4),(0,1,4,3),(1,2,5,4),(2,0,3,5)]
        return _model(name,"Треугольная призма имеет два равных параллельных треугольных основания и три боковые грани.",points,faces,
            properties=[("Основание",f"b = {b:g}, h = {tri_h:g}"),("Длина призмы",f"l = {length:g}"),("Площадь поверхности",f"S = 2Sₒ + Pₒl = {surface:.6g}"),("Объём",f"V = Sₒl = {volume:.6g}")],
            explanations=["Площадь основания Sₒ = bh/2; периметр равнобедренного основания Pₒ = b + 2√((b/2)²+h²).","Объём призмы — площадь основания, умноженная на длину."],solid=True)

    if name == "Четырёхугольная пирамида":
        a=_positive(params,"side"); h=_positive(params,"height"); slant=sqrt((a/2)**2+h*h); base=np.array([[0,0,0],[a,0,0],[a,a,0],[0,a,0],[a/2,a/2,h]],float)
        points=_transform(base,params,base.mean(axis=0)); faces=[(0,1,2,3),(0,1,4),(1,2,4),(2,3,4),(3,0,4)]
        surface=a*a+2*a*slant; volume=a*a*h/3
        return _model(name,"Четырёхугольная пирамида имеет квадратное основание и вершину вне его плоскости.",points,faces,
            properties=[("Сторона основания",f"a = {a:g}"),("Высота",f"h = {h:g}"),("Апофема",f"l = √(h²+(a/2)²) = {slant:.6g}"),("Площадь поверхности",f"S = a² + 2al = {surface:.6g}"),("Объём",f"V = a²h/3 = {volume:.6g}")],
            explanations=["Апофема — высота боковой треугольной грани.","Объём пирамиды равен трети произведения площади основания на высоту."],solid=True)

    if name in ("Цилиндр","Конус"):
        r=_positive(params,"radius"); h=_positive(params,"height"); theta=np.linspace(0,2*pi,resolution,endpoint=False)
        bottom=np.c_[r*np.cos(theta),r*np.sin(theta),np.zeros(resolution)]
        if name=="Цилиндр":
            top=bottom.copy(); top[:,2]=h; base=np.vstack((bottom,top)); faces=[tuple(range(resolution)),tuple(range(resolution,2*resolution))]
            faces += [(i,(i+1)%resolution,(i+1)%resolution+resolution,i+resolution) for i in range(resolution)]
            surface=2*pi*r*(r+h); volume=pi*r*r*h
            props=[("Радиус и высота",f"r = {r:g}, h = {h:g}"),("Площадь поверхности",f"S = 2πr(r+h) = {surface:.6g}"),("Объём",f"V = πr²h = {volume:.6g}")]
            expl=["Боковая поверхность равна длине окружности основания, умноженной на высоту.","Объём цилиндра — площадь круга основания πr², умноженная на h."]
        else:
            apex=np.array([[0,0,h]]); base=np.vstack((bottom,apex)); faces=[tuple(range(resolution))]+[(i,(i+1)%resolution,resolution) for i in range(resolution)]
            slant=sqrt(r*r+h*h); surface=pi*r*(r+slant); volume=pi*r*r*h/3
            props=[("Радиус и высота",f"r = {r:g}, h = {h:g}"),("Образующая",f"l = √(r²+h²) = {slant:.6g}"),("Площадь поверхности",f"S = πr(r+l) = {surface:.6g}"),("Объём",f"V = πr²h/3 = {volume:.6g}")]
            expl=["Образующая конуса образует прямоугольный треугольник с радиусом и высотой.","Объём конуса равен трети объёма цилиндра с теми же основанием и высотой."]
        points=_transform(base,params,base.mean(axis=0))
        return _model(name,f"{name} — тело вращения с круглым основанием и осью симметрии.",points,faces,properties=props,explanations=expl,solid=True,curved=True,vertex_count="бесконечно много",edge_count="2 окружности (цилиндр); 1 окружность (конус)",face_count="3 поверхности (цилиндр); 2 поверхности (конус)")

    if name == "Сфера":
        r=_positive(params,"radius"); u=np.linspace(0,2*pi,resolution,endpoint=False); v=np.linspace(0,pi,max(10,resolution//2+1))
        points=np.array([[r*cos(a)*sin(b),r*sin(a)*sin(b),r*cos(b)] for b in v for a in u])
        faces=[]
        for row in range(len(v)-1):
            for col in range(resolution):
                a=row*resolution+col; b=row*resolution+(col+1)%resolution
                faces.append((a,b,b+resolution,a+resolution))
        points=_transform(points,params,[0,0,0]); area=4*pi*r*r; volume=4*pi*r**3/3
        return _model(name,"Сфера — множество точек пространства, находящихся на расстоянии r от центра; её поверхность является границей шара.",points,faces,
            properties=[("Радиус",f"r = {r:g}"),("Площадь сферы",f"S = 4πr² = {area:.6g}"),("Объём шара",f"V = 4πr³/3 = {volume:.6g}")],
            explanations=["Площадь сферы равна четырём площадям большого круга.","Объём шара зависит от куба радиуса и равен 4πr³/3."],solid=True,curved=True,vertex_count="бесконечно много",edge_count="нет",face_count="1 криволинейная поверхность")

    raise ValueError(f"Фигура не поддерживается: {name}")
