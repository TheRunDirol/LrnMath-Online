"""Question bank administration using the existing catalogue and answer keys."""
from functools import lru_cache
import json
import math
import re
from pathlib import Path
from uuid import uuid4

from flask import g, jsonify, request
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError

from core.lesson_ids import stable_id
from core.content_language import validate_translations
from .extensions import db
from .models import AuditLog, Question, QuestionAnswerKey, QuestionOption, Subject, Topic
from .routes import api, parse_numeric_answer, require_admin
from .question_storage import QuestionStorageError, upload_question_image, question_image_download_url
from .extensions import limiter
from .graph_expression import evaluate as evaluate_graph

TYPES = {"choice", "multi_choice", "numeric", "short_text", "matching", "fill_blank"}
FIELDS = ("title", "topic_id", "question_text", "question_type", "difficulty", "points",
          "is_active", "explanation", "hint", "image_url", "formulas", "translations")
ID = re.compile(r"[A-Za-z0-9_.-]{1,160}")


class Invalid(ValueError):
    def __init__(self, field, message):
        super().__init__(message)
        self.field = field


def bounded_text(value, field, limit, required=False):
    if (not isinstance(value, str) or len(value) > limit or re.search(r"[\x00\ud800-\udfff]", value)
            or (required and not value.strip())):
        raise Invalid(field, f"Укажите текст длиной до {limit} символов")
    return value.strip()


def identifier(value):
    return isinstance(value, str) and ID.fullmatch(value)


@lru_cache(maxsize=1)
def local_catalog():
    path = Path(__file__).resolve().parents[2] / "data" / "subjects.json"
    subjects = json.loads(path.read_text(encoding="utf-8"))
    return {stable_id(topic): (stable_id(s["name"]), s["name"], topic, si, ti)
            for si, s in enumerate(subjects) for ti, topic in enumerate(s["topics"])}


@api.get("/admin/editor-catalog")
@require_admin
def editor_catalog():
    topics = {tid: {"id": tid, "subject_id": sid, "name": name, "subject": subject}
              for tid, (sid, subject, name, _, _) in local_catalog().items()}
    return jsonify(items=list(topics.values()))


def topic_subject(topic_id):
    topic = db.session.get(Topic, topic_id)
    local = local_catalog().get(topic_id)
    if topic and local and topic.subject_id != local[0]:
        raise Invalid("topic_id", "ID темы в базе связан с другой дисциплиной")
    if topic:
        return topic.subject_id
    if local:
        return local[0]
    raise Invalid("topic_id", "Тема отсутствует в справочнике")


def ensure_topic(topic_id):
    if db.session.get(Topic, topic_id):
        return
    sid, subject, name, si, ti = local_catalog()[topic_id]
    if not db.session.get(Subject, sid):
        db.session.add(Subject(id=sid, name=subject, position=si))
        db.session.flush()
    db.session.add(Topic(id=topic_id, name=name, subject_id=sid, position=ti))
    db.session.flush()


def snapshot(row):
    key = db.session.get(QuestionAnswerKey, row.id)
    tolerance = 1e-6
    if key and key.validator.startswith("numeric:"):
        tolerance = float(key.validator.split(":", 1)[1])
    options = QuestionOption.query.filter_by(question_id=row.id).order_by(QuestionOption.position)
    return dict(id=row.id, **{field: getattr(row, field) for field in FIELDS},
                subject_id=db.session.get(Topic, row.topic_id).subject_id,
                options=[option.option_text for option in options],
                answer_key=key.answer if key else None, tolerance=tolerance)


def validate(data, previous=None):
    if not isinstance(data, dict):
        raise Invalid("item", "Ожидался объект вопроса")
    base = previous or {}
    unknown = set(data) - set(FIELDS) - {"id", "subject_id", "options", "answer_key", "tolerance"}
    if unknown:
        raise Invalid(sorted(unknown)[0], "Неизвестное поле")
    item = {**base, **data}
    item.setdefault("id", uuid4().hex)
    for field in ("id", "topic_id"):
        if not identifier(item.get(field)):
            raise Invalid(field, "Некорректный идентификатор")
    subject = topic_subject(item["topic_id"])
    if "subject_id" in data and data["subject_id"] != subject:
        raise Invalid("subject_id", "Тема принадлежит другой дисциплине")
    item["subject_id"] = subject
    for field, limit in (("title", 240), ("question_text", 10000), ("explanation", 20000), ("hint", 5000)):
        item[field] = bounded_text(item.get(field, ""), field, limit, field == "question_text")
    kind = item.setdefault("question_type", "choice")
    if not isinstance(kind, str) or kind not in TYPES:
        raise Invalid("question_type", "Неизвестный тип")
    if item.setdefault("difficulty", "medium") not in ("easy", "medium", "hard"):
        raise Invalid("difficulty", "Неизвестная сложность")
    if type(item.setdefault("points", 1)) is not int or not 0 <= item["points"] <= 100:
        raise Invalid("points", "Укажите целое число от 0 до 100")
    if type(item.setdefault("is_active", False)) is not bool:
        raise Invalid("is_active", "Ожидалось true или false")
    image = item.setdefault("image_url", None)
    if image is not None and not isinstance(image, str):
        raise Invalid("image_url", "Ожидалась ссылка на изображение")
    if image and (("image_url" in data or previous is None) and (
            not isinstance(image, str) or not (
                (len(image) <= 2048 and image.startswith("https://") and re.fullmatch(r"https://[^/\s]+(?:/[^\s]*)?", image))
                or (len(image) <= 600000 and re.fullmatch(r"data:image/jpeg;base64,/9j/[A-Za-z0-9+/]+=*", image))))):
        raise Invalid("image_url", "Разрешены HTTPS и JPEG")
    formulas = item.setdefault("formulas", [])
    if not isinstance(formulas, list) or len(formulas) > 50:
        raise Invalid("formulas", "Разрешено до 50 формул")
    for value in formulas:
        if isinstance(value, str):
            bounded_text(value, "formulas", 2000, True)
            continue
        if not isinstance(value, dict):
            raise Invalid("formulas", "Некорректный блок содержимого")
        block_type = value.get("type")
        if block_type == "latex":
            if set(value) != {"type", "latex"}:
                raise Invalid("formulas", "Формула содержит неизвестные поля")
            bounded_text(value.get("latex"), "formulas", 2000, True)
        elif block_type == "python":
            if set(value) != {"type", "code"}:
                raise Invalid("formulas", "Блок Python содержит неизвестные поля")
            bounded_text(value.get("code"), "formulas", 12000, True)
        elif block_type == "table":
            rows = value.get("rows")
            if set(value) != {"type", "rows"} or not isinstance(rows, list) or not 1 <= len(rows) <= 30:
                raise Invalid("formulas", "Таблица должна содержать от 1 до 30 строк")
            if not all(isinstance(row, list) and 1 <= len(row) <= 12 and all(
                    isinstance(cell, str) and len(cell) <= 1000 for cell in row) for row in rows):
                raise Invalid("formulas", "Проверьте строки и ячейки таблицы")
        elif block_type == "points":
            points = value.get("points")
            if set(value) != {"type", "points"} or not isinstance(points, list) or not 1 <= len(points) <= 200:
                raise Invalid("formulas", "Укажите от 1 до 200 координатных точек")
            for point in points:
                if not isinstance(point, dict) or set(point) - {"x", "y", "label"} or type(point.get("x")) not in (int, float) or type(point.get("y")) not in (int, float) or not math.isfinite(point["x"]) or not math.isfinite(point["y"]):
                    raise Invalid("formulas", "Координаты должны быть конечными числами")
                if "label" in point:
                    bounded_text(point["label"], "formulas", 120)
        elif block_type == "graph":
            if set(value) == {"type", "function"} and value.get("function") in ("linear", "quadratic", "sin", "cos"):
                continue
            allowed = {"type", "expression", "x_min", "x_max", "points"}
            points = value.get("points")
            if set(value) != allowed:
                raise Invalid("formulas", "График должен содержать выражение, диапазон и точки")
            bounded_text(value.get("expression"), "formulas", 300, True)
            low, high = value.get("x_min"), value.get("x_max")
            if type(low) not in (int, float) or type(high) not in (int, float) or not math.isfinite(low) or not math.isfinite(high) or low >= high or high - low > 100000:
                raise Invalid("formulas", "Укажите конечный диапазон X с нижней границей меньше верхней")
            if not isinstance(points, list) or not 2 <= len(points) <= 301:
                raise Invalid("formulas", "График должен содержать от 2 до 301 рассчитанной точки")
            previous_x = None
            if len(points) < 2 or abs(points[0][0] - low) > 1e-8 or abs(points[-1][0] - high) > 1e-8:
                raise Invalid("formulas", "График должен покрывать весь заданный диапазон")
            for point in points:
                if not isinstance(point, list) or len(point) != 2 or any(type(n) not in (int, float) or not math.isfinite(n) for n in point):
                    raise Invalid("formulas", "Координаты графика должны быть конечными числами")
                if not low <= point[0] <= high or previous_x is not None and point[0] <= previous_x:
                    raise Invalid("formulas", "Точки графика должны идти по X внутри заданного диапазона")
                try:
                    expected_y = evaluate_graph(value["expression"], point[0])
                except (ValueError, SyntaxError, ArithmeticError, OverflowError):
                    expected_y = None
                if expected_y is None or abs(expected_y - point[1]) > max(1e-7, abs(expected_y) * 1e-7):
                    raise Invalid("formulas", "Точки графика не соответствуют выражению")
                previous_x = point[0]
        else:
            raise Invalid("formulas", "Поддерживаются LaTeX, графики, таблицы, точки и Python-код")
    options = item.setdefault("options", [])
    if not isinstance(options, list) or len(options) > 50:
        raise Invalid("options", "Разрешено до 50 вариантов")
    options = item["options"] = [bounded_text(v, "options", 1000, True) for v in options]
    if len(set(options)) != len(options):
        raise Invalid("options", "Варианты не должны повторяться")
    answer = item.get("answer_key")
    if kind == "choice":
        if not isinstance(answer, str) or answer not in options:
            raise Invalid("answer_key", "Выберите один из вариантов")
    elif kind == "multi_choice":
        if not isinstance(answer, list) or not answer or any(not isinstance(v, str) or v not in options for v in answer) or len(set(answer)) != len(answer):
            raise Invalid("answer_key", "Выберите один или несколько разных вариантов")
    elif kind == "numeric":
        try:
            value = float(parse_numeric_answer(answer))
            if not math.isfinite(value):
                raise ValueError()
        except (ValueError, ZeroDivisionError, OverflowError):
            raise Invalid("answer_key", "Укажите число или дробь") from None
        tolerance = item.setdefault("tolerance", 1e-6)
        if type(tolerance) not in (int, float) or not 0 <= tolerance <= 1000000:
            raise Invalid("tolerance", "Укажите погрешность от 0 до 1000000")
    elif kind == "short_text":
        item["answer_key"] = bounded_text(answer, "answer_key", 1000, True)
    elif kind == "matching":
        if not isinstance(answer, dict) or not 1 <= len(answer) <= 50:
            raise Invalid("answer_key", "Добавьте от 1 до 50 пар")
        pairs = [(bounded_text(k, "answer_key", 1000, True), bounded_text(v, "answer_key", 1000, True))
                 for k, v in answer.items()]
        if len(dict(pairs)) != len(pairs):
            raise Invalid("answer_key", "Левые элементы не должны повторяться")
        item["answer_key"] = dict(pairs)
        item["options"] = [left for left, _ in pairs]
    elif kind == "fill_blank":
        count = item["question_text"].count("{{blank}}")
        if not isinstance(answer, list) or not 1 <= count <= 50 or len(answer) != count:
            raise Invalid("answer_key", "Укажите один ответ для каждого {{blank}}")
        item["answer_key"] = [bounded_text(v, "answer_key", 1000, True) for v in answer]
    try:
        item["translations"] = validate_translations(item.get("translations") or {},
            {"title":240,"question_text":10000,"explanation":20000,"hint":5000,"options":1000})
    except ValueError as error:
        raise Invalid("translations",str(error)) from error
    for variant in item["translations"].values():
        translated_options=variant.get("options")
        if translated_options is not None and len(translated_options)>len(item["options"]):
            raise Invalid("translations","Переведённых вариантов больше, чем исходных")
        translated_text=variant.get("question_text")
        if kind=="fill_blank" and translated_text and translated_text.count("{{blank}}")!=item["question_text"].count("{{blank}}"):
            raise Invalid("translations","Сохраните количество пропусков {{blank}} в переводе")
    return item


@api.post("/admin/flashcards/image")
@api.post("/admin/questions/image")
@require_admin
@limiter.limit("20 per hour")
def upload_question_illustration():
    upload = request.files.get("image")
    if upload is None:
        return jsonify(error="Выберите файл изображения"), 400
    try:
        # The admin guard loaded a Profile; release that read session before Storage I/O.
        db.session.remove()
        image_url = upload_question_image(upload.stream.read(4 * 1024 * 1024 + 1))
    except ValueError as error:
        return jsonify(error=str(error), field="image"), 400
    except QuestionStorageError as error:
        return jsonify(error=str(error)), 503
    return jsonify(image_url=image_url, image_preview_url=question_image_download_url(image_url)), 201


def audit(action, question_id):
    db.session.add(AuditLog(actor_id=g.user_id, action=action, target_type="question", target_id=question_id))


def save(item, row=None, action="create_question"):
    ensure_topic(item["topic_id"])
    if row is None:
        row = Question(id=item["id"], created_by=g.user_id)
        db.session.add(row)
    for field in FIELDS:
        setattr(row, field, item[field])
    db.session.flush()
    key = db.session.get(QuestionAnswerKey, row.id) or QuestionAnswerKey(question_id=row.id)
    key.answer = item["answer_key"]
    key.validator = f"numeric:{float(item['tolerance']):.16g}" if row.question_type == "numeric" else "builtin"
    db.session.add(key)
    options = QuestionOption.query.filter_by(question_id=row.id).order_by(QuestionOption.position).all()
    if [option.option_text for option in options] != item["options"]:
        for option in options:
            db.session.delete(option)
        for index, value in enumerate(item["options"]):
            db.session.add(QuestionOption(question_id=row.id, option_text=value, position=index))
    audit(action, row.id)
    return row


def error_response(error):
    return jsonify(error=str(error), field=error.field), 400


def content_signature(item):
    text = " ".join(item["question_text"].casefold().split())
    return item["topic_id"], item["question_type"], text


def commit():
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return False
    return True


def query_questions():
    query = Question.query.join(Topic, Question.topic_id == Topic.id)
    search = request.args.get("search", "").strip()[:160]
    if search:
        query = query.filter(or_(*(col.icontains(search, autoescape=True)
                                   for col in (Question.id, Question.title, Question.question_text))))
    for name, column in (("difficulty", Question.difficulty), ("type", Question.question_type),
                         ("topic_id", Question.topic_id), ("subject_id", Topic.subject_id)):
        if request.args.get(name):
            query = query.filter(column == request.args[name])
    topic_ids = request.args.getlist("topic_ids")
    if topic_ids:
        query = query.filter(Question.topic_id.in_(topic_ids[:200]))
    if request.args.get("active") in ("true", "false"):
        query = query.filter(Question.is_active == (request.args["active"] == "true"))
    column = {"title": Question.title, "updated": Question.updated_at, "difficulty": Question.difficulty,
              "text": Question.question_text, "type": Question.question_type,
              "topic": Question.topic_id}.get(request.args.get("sort"), Question.id)
    return query.order_by(column.desc() if request.args.get("direction") == "desc" else column.asc(), Question.id)


@api.get("/admin/exams/candidates")
@require_admin
def exam_candidates():
    page = query_questions().filter(Question.is_active.is_(True)).paginate(
        page=max(1, request.args.get("page", 1, type=int)), per_page=25, error_out=False)
    return jsonify(items=[dict(id=q.id, title=q.title, question_text=q.question_text) for q in page.items],
                   page=page.page, pages=max(1, page.pages))


@api.get("/admin/questions")
@require_admin
def list_questions():
    query = query_questions()
    total = query.order_by(None).count()
    size = max(1, min(100, request.args.get("per_page", 25, type=int)))
    pages = max(1, (total + size - 1) // size)
    page = max(1, min(pages, request.args.get("page", 1, type=int)))
    items=[snapshot(row) for row in query.offset((page - 1) * size).limit(size)]
    db.session.remove()
    for item in items:item["image_preview_url"]=question_image_download_url(item["image_url"])
    return jsonify(items=items,
                   page=page, pages=pages, total=total, per_page=size)


@api.get("/admin/questions/export")
@require_admin
def export_questions():
    return jsonify(items=[snapshot(row) for row in query_questions()])


@api.post("/admin/questions")
@require_admin
def create_question():
    try:
        item = validate(request.get_json(silent=True))
        if db.session.get(Question, item["id"]):
            return jsonify(error="ID вопроса уже существует"), 409
        save(item)
        if commit():
            return jsonify(id=item["id"], is_active=item["is_active"]), 201
    except Invalid as error:
        return error_response(error)
    except IntegrityError:
        db.session.rollback()
    return jsonify(error="Конфликт записи, обновите список"), 409


@api.patch("/admin/questions/<question_id>")
@require_admin
def update_question(question_id):
    row = Question.query.filter_by(id=question_id).with_for_update().first_or_404()
    try:
        data = request.get_json(silent=True)
        if isinstance(data, dict) and data.get("id", question_id) != question_id:
            raise Invalid("id", "ID вопроса нельзя изменить")
        item = validate(data, snapshot(row))
        save(item, row, "update_question")
        if commit():
            return jsonify(id=row.id, is_active=row.is_active)
    except Invalid as error:
        return error_response(error)
    except IntegrityError:
        db.session.rollback()
    return jsonify(error="Конфликт записи, обновите список"), 409


@api.post("/admin/questions/<question_id>/duplicate")
@require_admin
def duplicate_question(question_id):
    row = Question.query.filter_by(id=question_id).with_for_update().first_or_404()
    item = snapshot(row)
    item.update(id=uuid4().hex, is_active=False, title=((row.title or "Вопрос")[:230] + " (копия)"))
    save(item, action="duplicate_question")
    db.session.commit()
    return jsonify(id=item["id"]), 201


@api.delete("/admin/questions/<question_id>")
@require_admin
def archive_question(question_id):
    row = Question.query.get_or_404(question_id)
    row.is_active = False
    audit("archive_question", question_id)
    db.session.commit()
    return jsonify(id=question_id, archived=True)


@api.post("/admin/questions/bulk-archive")
@require_admin
def archive_questions():
    data = request.get_json(silent=True)
    ids = data.get("ids") if isinstance(data, dict) else None
    if not isinstance(ids, list) or not 1 <= len(ids) <= 200 or any(not identifier(i) for i in ids):
        return jsonify(error="Укажите от 1 до 200 ID"), 400
    rows = Question.query.filter(Question.id.in_(set(ids))).all()
    for row in rows:
        row.is_active = False
        audit("archive_question", row.id)
    db.session.commit()
    return jsonify(archived=len(rows), missing=len(set(ids)) - len(rows))


@api.post("/admin/questions/import")
@require_admin
def import_questions():
    if request.content_length is not None and request.content_length > 3_500_000:
        return jsonify(error="Файл импорта слишком велик"), 413
    data = request.get_json(silent=True)
    rows = data.get("items") if isinstance(data, dict) else None
    if not isinstance(rows, list) or not 1 <= len(rows) <= 200 or type(data.get("confirm", False)) is not bool:
        return jsonify(error="Ожидался список из 1–200 вопросов и логическое поле confirm"), 400
    errors, items, seen, signatures = [], [], set(), set()
    candidate_topics = {row.get("topic_id") for row in rows
                        if isinstance(row, dict) and identifier(row.get("topic_id"))}
    existing_signatures = {
        (row.topic_id, row.question_type, " ".join(row.question_text.casefold().split()))
        for row in Question.query.filter(Question.topic_id.in_(candidate_topics)).all()
    } if candidate_topics else set()
    for index, row in enumerate(rows, 1):
        try:
            if not isinstance(row, dict) or not identifier(row.get("id")):
                raise Invalid("id", "Для импорта нужен постоянный ID")
            item = validate(row)
            if item["id"] in seen or db.session.get(Question, item["id"]):
                raise Invalid("id", "ID уже существует в файле или банке")
            signature = content_signature(item)
            if signature in existing_signatures or signature in signatures:
                raise Invalid("question_text", "Похожий вопрос с тем же типом уже есть в этой теме")
            seen.add(item["id"])
            signatures.add(signature)
            items.append(item)
        except Invalid as error:
            errors.append(dict(index=index, id=row.get("id") if isinstance(row, dict) and identifier(row.get("id")) else None,
                               field=error.field, error=str(error)))
    if errors or not data.get("confirm"):
        return jsonify(valid=not errors, errors=errors, items=[
            {key: item[key] for key in ("id", "title", "topic_id", "question_text", "question_type")}
            for item in items]), 200
    try:
        for item in items:
            save(item, action="import_question")
        if commit():
            return jsonify(created=len(items)), 201
    except IntegrityError:
        db.session.rollback()
    return jsonify(error="Конфликт при записи, пакет не сохранён"), 409
