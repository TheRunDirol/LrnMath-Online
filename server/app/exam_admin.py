"""Configurable exams. Started attempts use the existing private sync snapshot."""
import json
import hashlib
from datetime import datetime, timedelta, timezone
from random import SystemRandom
from uuid import uuid4

from flask import g, jsonify, request
from core.content_language import validate_translations, translated, language as content_language

from .extensions import db, limiter
from .models import AuditLog, ExamDefinition, ExamQuestion, Question, QuestionAnswerKey, SyncEvent
from .question_admin import Invalid, bounded_text, error_response, identifier, topic_subject
from .question_storage import question_image_download_url
from .routes import api, public_question, published_questions, require_admin, require_user

FIELDS = ("title", "description", "subject_id", "topic_ids", "question_count",
          "duration_minutes", "pass_points", "max_points", "shuffle", "translations")


def question_ids(exam):
    return [link.question_id for link in ExamQuestion.query.filter_by(exam_id=exam.id).order_by(ExamQuestion.position)]


def serialize(exam):
    return dict(id=exam.id, archived=exam.archived, question_ids=question_ids(exam),
                **{field: getattr(exam, field) for field in FIELDS})


def exam_public_version(exam, ids=None):
    ids=question_ids(exam) if ids is None else ids
    by_id={row.id:row for row in Question.query.filter(Question.id.in_(ids)).all()}
    snapshot={"definition":dict(id=exam.id,archived=exam.archived,question_ids=ids,
                                 **{field:getattr(exam,field) for field in FIELDS}),
              "questions":[public_question(by_id[qid],resolve_image=False) if qid in by_id else None for qid in ids]}
    if any(row and row.get("image_url") for row in snapshot["questions"]):
        db.session.remove()
    for row in snapshot["questions"]:
        if row:
            row["image_url"]=question_image_download_url(row.get("image_url"))
    encoded=json.dumps(snapshot,ensure_ascii=False,sort_keys=True,separators=(",",":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def save_definition(exam):
    payload = request.get_json(silent=True)
    try:
        if not isinstance(payload, dict):
            raise Invalid("exam", "Ожидался объект экзамена")
        data = {**(serialize(exam) if exam else {}), **payload}
        data["title"] = bounded_text(data.get("title"), "title", 240, True)
        data["description"] = bounded_text(data.get("description", ""), "description", 10000)
        try:data["translations"] = validate_translations(data.get("translations") or {},{"title":240,"description":10000})
        except ValueError as error:raise Invalid("translations",str(error)) from error
        for field in ("topic_ids", "question_ids"):
            values = data.get(field)
            if not isinstance(values, list) or not 1 <= len(values) <= 200 or any(not identifier(v) for v in values) or len(values) != len(set(values)):
                raise Invalid(field, "Выберите от 1 до 200 разных записей")
        for field, minimum, maximum in (("question_count", 1, 100), ("duration_minutes", 1, 1440),
                                         ("max_points", 1, 100000), ("pass_points", 0, 100000)):
            value = data.get(field)
            if type(value) is not int or not minimum <= value <= maximum:
                raise Invalid(field, f"Введите целое число от {minimum} до {maximum}")
        if data["pass_points"] > data["max_points"]:
            raise Invalid("pass_points", "Проходной балл превышает максимальный")
        if data["question_count"] > len(data["question_ids"]):
            raise Invalid("question_count", "Недостаточно выбранных вопросов")
        if type(data.setdefault("shuffle", False)) is not bool:
            raise Invalid("shuffle", "Ожидалось логическое значение")
        if not identifier(data.get("subject_id")) or any(topic_subject(t) != data["subject_id"] for t in data["topic_ids"]):
            raise Invalid("topic_ids", "Все темы должны принадлежать выбранной дисциплине")
        questions = Question.query.filter(Question.id.in_(data["question_ids"])).all()
        if len(questions) != len(data["question_ids"]) or any(
                q.topic_id not in data["topic_ids"] or not q.is_active
                or not db.session.get(QuestionAnswerKey, q.id) for q in questions):
            raise Invalid("question_ids", "Выберите активные вопросы с ответами из указанных тем")
    except Invalid as error:
        return error_response(error)
    creating = exam is None
    if creating:
        exam = ExamDefinition(id=str(uuid4()), archived=False)
        db.session.add(exam)
    for field in FIELDS:
        setattr(exam, field, data[field])
    db.session.flush()
    old = {link.question_id: link for link in ExamQuestion.query.filter_by(exam_id=exam.id)}
    for position, qid in enumerate(data["question_ids"]):
        link = old.pop(qid, None) or ExamQuestion(exam_id=exam.id, question_id=qid)
        link.position = position
        db.session.add(link)
    for link in old.values():
        db.session.delete(link)
    db.session.add(AuditLog(actor_id=g.user_id, action="save_exam", target_type="exam", target_id=exam.id))
    db.session.commit()
    return jsonify(serialize(exam)), 201 if creating else 200


@api.get("/admin/exams")
@require_admin
def list_exams():
    return jsonify(items=[serialize(exam) for exam in ExamDefinition.query.order_by(ExamDefinition.title, ExamDefinition.id)])


@api.post("/admin/exams")
@require_admin
def create_exam():
    return save_definition(None)


@api.patch("/admin/exams/<exam_id>")
@require_admin
def edit_exam(exam_id):
    return save_definition(ExamDefinition.query.filter_by(id=exam_id).with_for_update().first_or_404())


@api.delete("/admin/exams/<exam_id>")
@require_admin
def archive_exam(exam_id):
    exam = ExamDefinition.query.filter_by(id=exam_id).with_for_update().first_or_404()
    exam.archived = True
    db.session.add(AuditLog(actor_id=g.user_id, action="archive_exam", target_type="exam", target_id=exam.id))
    db.session.commit()
    return jsonify(archived=True)


@api.get("/exams")
@require_user
def available_exams():
    selected=content_language(request.args.get("lang"))
    return jsonify(items=[translated(dict(id=exam.id, **{field: getattr(exam, field) for field in FIELDS}),exam.translations,selected,("title","description"))
                          for exam in ExamDefinition.query.filter_by(archived=False).order_by(ExamDefinition.title)])


@api.post("/exams/<definition_id>/start")
@require_user
@limiter.limit("10 per minute")
def start_defined_exam(definition_id):
    exam = ExamDefinition.query.filter_by(id=definition_id, archived=False).with_for_update(read=True).first_or_404()
    ids = question_ids(exam)
    rows = (published_questions().filter(Question.id.in_(ids), Question.topic_id.in_(exam.topic_ids))
            .join(QuestionAnswerKey, QuestionAnswerKey.question_id == Question.id)
            .add_entity(QuestionAnswerKey).with_for_update(of=Question, read=True).all())
    by_id = {question.id: (question, key) for question, key in rows}
    if len(by_id) != len(ids):
        return jsonify(error="Состав экзамена изменился. Обратитесь к администратору"), 409
    selected = SystemRandom().sample(ids, exam.question_count) if exam.shuffle else ids[:exam.question_count]
    # Snapshot all ORM values while the rows are locked; then release the DB
    # connection before signing any private Storage URLs.
    public = [public_question(by_id[qid][0],resolve_image=False,exam_display_translations=True) for qid in selected]
    grading = {row["id"]: {**row, "answer": by_id[row["id"]][1].answer,
                           "validator": by_id[row["id"]][1].validator,
                           "explanation": row["explanation"]} for row in public}
    attempt_id = str(uuid4())
    deadline = (datetime.now(timezone.utc) + timedelta(minutes=exam.duration_minutes)).isoformat()
    settings = translated({field: getattr(exam, field) for field in FIELDS},exam.translations,
                          content_language(request.args.get("lang")),("title","description"))
    subject_name=exam.title
    exam_id=exam.id
    version=exam_public_version(exam,ids)
    db.session.remove()
    for row in public:
        row["image_url"]=question_image_download_url(row.get("image_url"))
        grading[row["id"]]["image_url"]=row["image_url"]
        row.pop("explanation",None)
        row.pop("hint",None)
    if len(json.dumps(public, ensure_ascii=True).encode()) > 3500000:
        return jsonify(error="Иллюстрации экзамена слишком велики"), 409
    db.session.add(SyncEvent(user_id=g.user_id, event_key="exam-start:" + attempt_id,
                             event_type="exam_started",
                             payload=dict(subject=subject_name, definition_id=exam_id, settings=settings,
                                          deadline=deadline, grading=grading)))
    db.session.commit()
    return jsonify(id=attempt_id, questions=public, deadline=deadline, settings=settings,
                   version=version), 201
