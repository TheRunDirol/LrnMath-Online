"""Editorial revisions. Existing catalogue tables remain the public projection."""
import json
import math
import re
from time import perf_counter
from datetime import datetime, timezone
from urllib.parse import urlsplit

from flask import current_app, g, jsonify, request
from sqlalchemy import and_, or_, text
from sqlalchemy.exc import SQLAlchemyError
from core.lesson_ids import stable_id
from core.youtube import youtube_video_id
from core.content_language import validate_translations
from core.lesson_language import apply_lesson_translation

from .extensions import db
from .models import (Achievement, AuditLog, ContentRevision, ExamResult, Lesson, Question,
                     QuestionAnswerKey, QuestionOption, Subject, Topic, UserAchievement, UserPet)
from .routes import api, require_admin


MODELS = {"lesson": Lesson, "question": Question}
ID_PATTERN = re.compile(r"[A-Za-z0-9_.-]{1,160}")
BLOCKS = {
    "heading": ("text",), "text": ("text",), "definition": ("term", "text"),
    "formula": ("latex",), "image": ("url",), "video": ("url",),
    "table": ("rows",), "graph": ("function",), "module": ("function",),
    "python": ("code",), "example": ("text", "solution"), "checkpoint": ("text", "answer"),
}
FUNCTIONS = ("linear", "quadratic", "sin", "cos")
QUESTION_KINDS = ("choice", "multi_choice", "numeric", "matching", "short_text")
QUESTION_FIELDS = ("topic_id", "question_text", "question_type", "difficulty", "explanation",
                   "points", "hint", "image_url", "formulas")


def https_url(value):
    if not isinstance(value, str) or len(value) > 2048:
        return False
    try:
        parsed = urlsplit(value)
        return parsed.scheme == "https" and bool(parsed.hostname) and parsed.username is None and parsed.password is None
    except ValueError:
        return False


def image_url(value):
    return https_url(value) or isinstance(value, str) and len(value) <= 600000 and bool(
        re.fullmatch(r"data:image/(?:jpeg|png|webp);base64,[A-Za-z0-9+/]+=*", value)
    )


def current_snapshot(kind, item):
    if kind == "lesson":
        return {key: getattr(item, key) for key in ("topic_id", "title", "content", "position", "translations")}
    result = {key: getattr(item, key) for key in QUESTION_FIELDS}
    result["translations"]=item.translations or {}
    result["options"] = [row.option_text for row in QuestionOption.query.filter_by(question_id=item.id)
                         .order_by(QuestionOption.position, QuestionOption.id)]
    key = db.session.get(QuestionAnswerKey, item.id)
    result["answer_key"] = key.answer if key else None
    return result


def validate_blocks(content):
    blocks = content.get("blocks")
    if blocks is None and any(content.get(k) for k in ("definition", "explanation", "body", "formulas")):
        return
    if not isinstance(blocks, list) or not 1 <= len(blocks) <= 100:
        raise ValueError("Добавьте от 1 до 100 блоков урока")
    for index, block in enumerate(blocks, 1):
        try:
            kind = block.get("type") if isinstance(block, dict) else None
            if kind not in BLOCKS:
                raise ValueError("неизвестный тип")
            for field in BLOCKS[kind]:
                value = block.get(field)
                if field == "rows":
                    if not isinstance(value, list) or not 1 <= len(value) <= 30:
                        raise ValueError("в таблице должно быть от 1 до 30 строк")
                    if not all(isinstance(row, list) and 1 <= len(row) <= 12 and all(
                            isinstance(cell, str) and len(cell) <= 1000 for cell in row) for row in value):
                        raise ValueError("в строке должно быть от 1 до 12 текстовых ячеек")
                elif field == "url":
                    if not (image_url(value) if kind == "image" else youtube_video_id(value)):
                        raise ValueError("некорректный адрес медиа")
                elif field == "function":
                    if value not in FUNCTIONS:
                        raise ValueError("выберите функцию из списка")
                elif not isinstance(value, str) or not value.strip() or len(value) > 20000:
                    raise ValueError(f"заполните поле {field}")
            if kind == "video":
                if not isinstance(block.get("title", ""), str) or len(block.get("title", "")) > 200:
                    raise ValueError("название видео слишком длинное")
                if block.get("language", "ru") not in {"ru", "kk", "en"}:
                    raise ValueError("выберите язык видео")
                if type(block.get("position", 0)) is not int or abs(block.get("position", 0)) > 100000:
                    raise ValueError("порядок видео должен быть целым числом")
        except (ValueError, TypeError) as error:
            raise ValueError(f"Блок {index}: {error}") from error


def validate_snapshot(kind, snapshot):
    topic_id = snapshot.get("topic_id")
    if not isinstance(topic_id, str) or db.session.get(Topic, topic_id) is None:
        raise ValueError("Выберите существующую тему")
    title = snapshot.get("title" if kind == "lesson" else "question_text")
    if not isinstance(title, str) or not title.strip() or len(title) > (240 if kind == "lesson" else 10000):
        raise ValueError("Укажите название урока или условие вопроса допустимой длины")
    if kind == "lesson":
        variants=snapshot.get("translations") or {}
        if not isinstance(variants,dict) or set(variants)-{"ru","kk","en"}:
            raise ValueError("Неизвестный язык перевода урока")
        for variant in variants.values():
            if not isinstance(variant,dict) or set(variant)-{"title","content"}:
                raise ValueError("Проверьте поля перевода урока")
            if "title" in variant and (not isinstance(variant["title"],str) or len(variant["title"])>240):
                raise ValueError("Название перевода урока слишком длинное")
            if "content" in variant and not isinstance(variant["content"],dict):
                raise ValueError("Перевод урока должен быть объектом")
        if type(snapshot.get("position", 0)) is not int or abs(snapshot.get("position", 0)) > 100000:
            raise ValueError("Позиция должна быть целым числом от −100000 до 100000")
        content = snapshot.get("content")
        if not isinstance(content, dict):
            raise ValueError("Содержимое урока должно быть объектом")
        validate_blocks(content)
        for variant in variants.values():
            localized=variant.get("content")
            if not localized:continue
            blocks=localized.get("blocks")
            source=content.get("blocks")
            if blocks is None and source is None:
                if apply_lesson_translation(content, localized) != localized:
                    raise ValueError("Перевод изменил структуру, формулу или ответ урока")
                validate_blocks(localized)
                continue
            if not isinstance(blocks,list) or not isinstance(source,list) or len(blocks)!=len(source):
                raise ValueError("Перевод должен сохранять порядок блоков урока")
            text_fields={"heading":{"text"},"text":{"text"},"definition":{"term","text"},
                         "table":{"rows"},"example":{"text","solution"},"checkpoint":{"text","answer"}}
            for original,localized_block in zip(source,blocks):
                if not isinstance(localized_block,dict) or localized_block.get("type")!=original.get("type"):
                    raise ValueError("Перевод изменил тип блока урока")
                permitted=text_fields.get(original["type"],set())
                if {k:v for k,v in localized_block.items() if k not in permitted}!={k:v for k,v in original.items() if k not in permitted}:
                    raise ValueError("Перевод изменил формулу, видео или структуру блока")
            validate_blocks(localized)
        return

    qtype, options, answer = snapshot.get("question_type"), snapshot.get("options", []), snapshot.get("answer_key")
    if qtype not in QUESTION_KINDS or snapshot.get("difficulty", "medium") not in ("easy", "medium", "hard"):
        raise ValueError("Выберите тип и сложность вопроса")
    if not isinstance(options, list) or len(options) > 50 or not all(
            isinstance(option, str) and option.strip() and len(option) <= 1000 for option in options):
        raise ValueError("Укажите до 50 непустых текстовых вариантов")
    if len(options) != len(set(options)):
        raise ValueError("Варианты ответа должны отличаться")
    if qtype == "choice" and (len(options) < 2 or answer not in options):
        raise ValueError("Выберите один вариант из списка")
    if qtype == "multi_choice" and (len(options) < 2 or not isinstance(answer, list) or not answer
                                    or any(value not in options for value in answer)
                                    or len(answer) != len(set(answer))):
        raise ValueError("Отметьте правильные варианты без повторов")
    if qtype == "matching" and (len(options) < 2 or not isinstance(answer, dict)
                               or set(answer) != set(options) or not all(
                                   isinstance(value, str) and value.strip() and len(value) <= 1000
                                   for value in answer.values()) or len(set(answer.values())) != len(options)):
        raise ValueError("Укажите минимум две пары с уникальными левыми и правыми значениями")
    if qtype == "numeric":
        try:
            valid = not isinstance(answer, bool) and math.isfinite(float(answer))
        except (TypeError, ValueError, OverflowError):
            valid = False
        if not valid:
            raise ValueError("Ключ должен быть конечным числом")
    if qtype == "short_text" and (not isinstance(answer, str) or not answer.strip() or len(answer) > 5000):
        raise ValueError("Введите текст правильного ответа")
    points = snapshot.get("points", 1)
    if type(points) is not int or not 0 <= points <= 100:
        raise ValueError("Укажите целое количество XP от 0 до 100")
    for name, limit in (("hint", 5000), ("explanation", 20000)):
        value = snapshot.get(name, "")
        if not isinstance(value, str) or len(value) > limit:
            raise ValueError(f"Поле {name} превышает допустимую длину")
    source = snapshot.get("image_url")
    if source and not image_url(source):
        raise ValueError("Некорректное изображение вопроса")
    formulas = snapshot.get("formulas", [])
    if not isinstance(formulas, list) or len(formulas) > 30 or not all(
            (isinstance(item, str) and 0 < len(item) <= 2000)
            or (isinstance(item, dict) and item.get("type") == "graph" and item.get("function") in FUNCTIONS)
            for item in formulas):
        raise ValueError("Добавьте корректную формулу LaTeX или выберите готовый график")
    translations=validate_translations(snapshot.get("translations") or {},
        {"title":240,"question_text":10000,"explanation":20000,"hint":5000,"options":1000})
    for variant in translations.values():
        if len(variant.get("options",[]))>len(options):raise ValueError("Слишком много переведённых вариантов")


def publish_snapshot(kind, material_id, snapshot, item):
    if kind == "lesson":
        item = item or Lesson(id=material_id)
        for name in ("topic_id", "title", "content", "position"):
            setattr(item, name, snapshot.get(name, 0))
        if "translations" in snapshot:item.translations=snapshot["translations"]
        item.is_published, item.content_status = True, "complete"
        db.session.add(item)
        db.session.get(Topic, item.topic_id).content_status = "complete"
        return
    item = item or Question(id=material_id, created_by=g.user_id)
    defaults = {"difficulty": "medium", "explanation": "", "points": 1, "hint": "", "formulas": []}
    for name in QUESTION_FIELDS:
        setattr(item, name, snapshot.get(name, defaults.get(name)))
    if "translations" in snapshot:item.translations=snapshot["translations"]
    item.is_active = True
    db.session.add(item)
    db.session.flush()
    key = db.session.get(QuestionAnswerKey, material_id) or QuestionAnswerKey(question_id=material_id)
    key.answer = snapshot["answer_key"]
    key.validator = "builtin"
    db.session.add(key)
    QuestionOption.query.filter_by(question_id=material_id).delete()
    db.session.add_all([QuestionOption(question_id=material_id, option_text=option, position=index)
                        for index, option in enumerate(snapshot.get("options", []))])


@api.get("/admin/content")
@require_admin
def cms_index():
    items = {}
    for kind, model in MODELS.items():
        if getattr(g,"user_role",None) == "manager" and kind != "lesson":
            continue
        for row in model.query.order_by(model.id):
            published = row.is_published if kind == "lesson" else row.is_active
            items[kind, row.id] = dict(kind=kind, id=row.id, topic_id=row.topic_id, published=published,
                                      title=row.title if kind == "lesson" else row.question_text)
    latest = db.session.query(db.func.max(ContentRevision.id)).group_by(ContentRevision.kind, ContentRevision.material_id)
    for row in ContentRevision.query.filter(ContentRevision.id.in_(latest.statement)):
        if getattr(g,"user_role",None) == "manager" and row.kind != "lesson":
            continue
        key = row.kind, row.material_id
        item = items.setdefault(key, dict(kind=row.kind, id=row.material_id, published=False))
        title_field = "title" if row.kind == "lesson" else "question_text"
        item.update(title=row.snapshot.get(title_field) or row.material_id, topic_id=row.snapshot.get("topic_id"),
                    action=row.action, version=row.id)
    return jsonify(items=list(items.values()))


@api.get("/admin/content/local-import")
@require_admin
def cms_local_import_preview():
    """Inventory bundled source files and compare IDs, without writing data."""
    from scripts.import_online_content import inventory, build_plan

    try:
        report = inventory(validate_lessons=False)
        subjects, lessons, questions, _, _ = build_plan()
    except (OSError, ValueError, TypeError, SyntaxError) as error:
        return jsonify(error=f"Локальные источники недоступны: {type(error).__name__}"), 503
    local_subjects = {stable_id(row["name"]) for row in subjects}
    local_topics = {stable_id(topic) for subject in subjects for topic in subject["topics"]}
    report["existing"] = {
        "subjects": Subject.query.filter(Subject.id.in_(local_subjects)).count(),
        "topics": Topic.query.filter(Topic.id.in_(local_topics)).count(),
        "lessons": Lesson.query.filter(Lesson.id.in_([row["id"] for _, row in lessons])).count(),
        "questions": Question.query.filter(Question.id.in_([row["id"] for _, _, row in questions])).count(),
        "drafts": (db.session.query(ContentRevision.kind, ContentRevision.material_id)
                   .filter(or_(and_(ContentRevision.kind == "lesson",
                                           ContentRevision.material_id.in_([row["id"] for _, row in lessons])),
                               and_(ContentRevision.kind == "question",
                                    ContentRevision.material_id.in_([row["id"] for _, _, row in questions]))))
                   .distinct().count()),
    }
    report["write_mode"] = "private_drafts_only"
    return jsonify(report)


@api.post("/admin/content/local-import")
@require_admin
def cms_local_import_apply():
    """Explicit admin action: idempotently stage local files in private CMS drafts."""
    from scripts.import_online_content import apply_import, build_plan, inventory

    body = request.get_json(silent=True)
    if not isinstance(body, dict) or body.get("confirm") != "IMPORT_LOCAL_AS_DRAFTS":
        return jsonify(error="Подтвердите импорт локальных материалов как черновиков"), 400
    if body.get("update_existing") not in (True, False, None):
        return jsonify(error="Некорректный режим обновления"), 400
    try:
        report = inventory(validate_lessons=False)
        if report["errors"]:
            return jsonify(error="Ошибка в исходных материалах", issues=report["errors"]), 422
        subjects, lessons, questions, _, _ = build_plan()
        counts = apply_import(subjects, lessons, questions, actor_id=g.user_id,
                              update_existing=body.get("update_existing") is True)
    except (OSError, ValueError, TypeError, SyntaxError) as error:
        return jsonify(error=str(error)), 422
    return jsonify(counts=counts), 201


@api.get("/admin/content/<kind>/<material_id>")
@require_admin
def cms_detail(kind, material_id):
    model = MODELS.get(kind)
    if model is None:
        return jsonify(error="Неизвестный тип материала"), 404
    item = db.session.get(model, material_id)
    rows = ContentRevision.query.filter_by(kind=kind, material_id=material_id).order_by(ContentRevision.id.desc()).limit(100).all()
    if item is None and not rows:
        return jsonify(error="Материал не найден"), 404
    requested_version = request.args.get("version", type=int)
    if requested_version is not None:
        selected = ContentRevision.query.filter_by(kind=kind, material_id=material_id, id=requested_version).first()
        if selected is None:
            return jsonify(error="Версия не найдена"), 404
        return jsonify(version=selected.id, snapshot=selected.snapshot)
    return jsonify(version=rows[0].id if rows else None,
                   snapshot=rows[0].snapshot if rows else current_snapshot(kind, item),
                   history=[dict(id=row.id, action=row.action, actor_id=row.actor_id,
                                 created_at=row.created_at.isoformat()) for row in rows])


@api.post("/admin/content/<kind>/<material_id>")
@require_admin
def cms_write(kind, material_id):
    model = MODELS.get(kind)
    if model is None or not ID_PATTERN.fullmatch(material_id):
        return jsonify(error="Проверьте тип и идентификатор материала"), 400
    data = request.get_json(silent=True)
    action = data.get("action") if isinstance(data, dict) else None
    if action not in ("draft", "publish", "restore", "unpublish"):
        return jsonify(error="Неизвестная операция"), 400
    if db.engine.dialect.name == "postgresql":
        db.session.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
                           {"key": f"cms:{kind}:{material_id}"})
    query = ContentRevision.query.filter_by(kind=kind, material_id=material_id)
    latest = query.order_by(ContentRevision.id.desc()).first()
    if data.get("base_version") != (latest.id if latest else None):
        return jsonify(error="Материал изменился. Откройте его заново"), 409
    item = model.query.filter_by(id=material_id).with_for_update().first()
    publication_field = "is_published" if kind == "lesson" else "is_active"
    if item and action != "draft" and getattr(item, publication_field):
        live = current_snapshot(kind, item)
        last_live = query.filter(ContentRevision.action.in_(("baseline", "publish"))).order_by(ContentRevision.id.desc()).first()
        if last_live is None or last_live.snapshot != live:
            db.session.add(ContentRevision(kind=kind, material_id=material_id, actor_id=g.user_id,
                                           action="baseline", snapshot=live))
    if action == "restore":
        version = data.get("version")
        previous = query.filter_by(id=version).first() if type(version) is int else None
        if previous is None:
            return jsonify(error="Версия не найдена"), 404
        snapshot = previous.snapshot
    elif action == "unpublish":
        if item is None:
            return jsonify(error="Материал ещё не опубликован"), 409
        snapshot = latest.snapshot if latest else current_snapshot(kind, item)
        setattr(item, publication_field, False)
        if kind == "lesson":
            other = Lesson.query.filter(Lesson.id != item.id, Lesson.topic_id == item.topic_id,
                                        Lesson.is_published.is_(True)).order_by(Lesson.position).first()
            db.session.get(Topic, item.topic_id).content_status = other.content_status if other else "missing"
    else:
        snapshot = data.get("snapshot")
    if not isinstance(snapshot, dict):
        return jsonify(error="Передайте объект материала"), 400
    try:
        if len(json.dumps(snapshot, ensure_ascii=False, allow_nan=False).encode()) > 1600000:
            raise ValueError("Материал превышает 1,6 МБ")
        if action == "publish":
            validate_snapshot(kind, snapshot)
            publish_snapshot(kind, material_id, snapshot, item)
    except (ValueError, TypeError) as error:
        db.session.rollback()
        return jsonify(error=str(error)), 400
    revision = ContentRevision(kind=kind, material_id=material_id, actor_id=g.user_id, action=action, snapshot=snapshot)
    db.session.add(revision)
    db.session.flush()
    db.session.add(AuditLog(actor_id=g.user_id, action=f"cms_{action}", target_type=kind, target_id=material_id))
    version = revision.id
    db.session.commit()
    return jsonify(version=version, action=action), 201


@api.get("/admin/audit")
@require_admin
def cms_audit():
    before = request.args.get("before", type=int)
    query = AuditLog.query
    if before:
        query = query.filter(AuditLog.id < before)
    rows = query.order_by(AuditLog.id.desc()).limit(11).all()
    return jsonify(items=[dict(id=row.id, actor_id=row.actor_id, action=row.action, target_id=row.target_id,
                               target_type=row.target_type, created_at=row.created_at.isoformat()) for row in rows[:10]],
                   next=rows[9].id if len(rows) > 10 else None)


@api.get("/admin/platform")
@require_admin
def cms_platform():
    from flask import current_app

    awards = (db.session.query(Achievement.id, Achievement.name, db.func.count(UserAchievement.id))
              .outerjoin(UserAchievement, Achievement.id == UserAchievement.achievement_id)
              .group_by(Achievement.id, Achievement.name).order_by(Achievement.name).all())
    pets = (db.session.query(UserPet.pet_type, db.func.count(UserPet.user_id))
            .group_by(UserPet.pet_type).order_by(UserPet.pet_type).all())
    exams = ExamResult.query.order_by(ExamResult.completed_at.desc()).limit(25).all()
    return jsonify(
        achievements=[dict(id=key, name=name, count=count) for key, name, count in awards],
        pets=[dict(name=name, count=count) for name, count in pets],
        exams=[dict(id=row.id, profile=row.user_id, score=row.score, verified=not row.is_historical,
                    completed_at=row.completed_at.isoformat()) for row in exams],
        settings={} if getattr(g,"user_role",None)=="manager" else {"email_auth": bool(current_app.config.get("SUPABASE_AUTH_CONFIGURED")),
                  "shared_rate_limits": str(current_app.config.get("RATELIMIT_STORAGE_URI", "")).startswith(("rediss:", "redis:"))},
    )


@api.get("/admin/system-health")
@require_admin
def cms_system_health():
    started=perf_counter()
    try:
        db.session.execute(text("SELECT 1")).scalar_one()
    except SQLAlchemyError as error:
        db.session.rollback()
        original=getattr(error,"orig",None)
        sqlstate=getattr(original,"sqlstate",None) or getattr(original,"pgcode",None)
        current_app.logger.error("Admin database health check failed (sqlstate=%s exception=%s)",
                                 sqlstate or "unknown",type(error).__name__)
        return jsonify(api="available",database="unavailable",supabase_auth="not_checked",
                       error="Проверка подключения к базе данных не прошла"),503
    finally:
        db.session.remove()
    pool=db.engine.pool
    checked_out=getattr(pool,"checkedout",None)
    return jsonify(api="available",database="available",supabase_auth="not_checked",
                   database_latency_ms=round((perf_counter()-started)*1000),
                   checked_out_connections=int(checked_out()) if callable(checked_out) else None,
                   checked_at=datetime.now(timezone.utc).isoformat())
