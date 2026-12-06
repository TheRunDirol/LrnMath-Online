"""Preview or explicitly import the existing course JSON into PostgreSQL."""
import argparse
import json
from pathlib import Path

from core.lesson_ids import stable_id
from server.app import create_app
from server.app.extensions import db
from server.app.models import Lesson, Question, QuestionAnswerKey, QuestionOption, Subject, Topic

ROOT = Path(__file__).resolve().parents[1]
VALIDATORS = {"choice", "multi_choice", "numeric", "short_text"}


def read_json(path):
    with path.open(encoding="utf-8") as source:
        return json.load(source)


def build_plan():
    subjects = read_json(ROOT / "data" / "subjects.json")
    lessons, questions, errors = [], [], []
    for path in sorted((ROOT / "data" / "lessons").rglob("*.json")):
        try:
            value = read_json(path)
            lessons.append((path, value))
        except (OSError, ValueError) as error:
            errors.append(f"{path.relative_to(ROOT)}: {error}")
    for path in sorted((ROOT / "data" / "questions").rglob("*.json")):
        if path.suffix.lower() != ".json":
            continue
        try:
            value = read_json(path)
            questions.extend((path, value, item) for item in value.get("questions", []))
        except (OSError, ValueError) as error:
            errors.append(f"{path.relative_to(ROOT)}: {error}")
    lesson_by_id = {(value.get("subject_id"), value.get("topic_id")): value for _, value in lessons}
    statuses = {"complete": 0, "partial": 0, "missing": 0}
    for subject in subjects:
        sid = stable_id(subject["name"])
        for name in subject["topics"]:
            lesson = lesson_by_id.get((sid, stable_id(name)))
            status = lesson.get("status", "partial") if lesson else "missing"
            statuses[status if status in {"complete", "partial"} else "partial"] += 1
    return subjects, lessons, questions, errors, statuses


def apply_import(subjects, lessons, questions):
    lesson_by_id={(value.get("subject_id"),value.get("topic_id")):value for _,value in lessons}
    for position, subject in enumerate(subjects):
        sid = stable_id(subject["name"])
        row = db.session.get(Subject, sid) or Subject(id=sid)
        row.name, row.position, row.is_active = subject["name"], position, True
        db.session.add(row)
        for index, name in enumerate(subject["topics"]):
            tid = stable_id(name)
            topic = db.session.get(Topic, tid) or Topic(id=tid)
            lesson=lesson_by_id.get((sid,tid))
            status=lesson.get("status","partial") if lesson else "missing"
            if status not in {"complete","partial","missing"}:status="partial"
            topic.subject_id, topic.name, topic.position, topic.content_status = sid, name, index, status
            db.session.add(topic)
    for _, value in lessons:
        topic_id = value.get("topic_id")
        if not topic_id or not db.session.get(Topic, topic_id):
            continue
        row = db.session.get(Lesson, value.get("id")) or Lesson(id=value.get("id"))
        row.topic_id, row.title = topic_id, value.get("title", "")
        row.content = value
        row.content_status = value.get("status", "partial")
        row.is_published = row.content_status in {"complete", "partial"}
        db.session.add(row)
    for path, catalog, item in questions:
        qtype = item.get("answer_type", "short_text")
        qid = item.get("id")
        topic_id = stable_id(catalog.get("topic", ""))
        subject_id = stable_id(catalog.get("subject", ""))
        topic = db.session.get(Topic, topic_id)
        if not qid or not topic or topic.subject_id != subject_id:
            continue
        row = db.session.get(Question, qid) or Question(id=qid)
        row.topic_id, row.question_text = topic_id, item.get("prompt", "")
        row.question_type = qtype
        row.difficulty = item.get("difficulty", "medium")
        row.explanation, row.hint = item.get("explanation", ""), item.get("hint", "")
        row.points = int(item.get("points", 1))
        row.is_active = qtype in VALIDATORS and bool(item.get("expected_answer") is not None)
        db.session.add(row)
        if qtype in VALIDATORS and item.get("expected_answer") is not None:
            db.session.merge(QuestionAnswerKey(question_id=qid, answer=item["expected_answer"], validator="builtin"))
        QuestionOption.query.filter_by(question_id=qid).delete()
        for index, option in enumerate(item.get("options", [])):
            text = option.get("text", "") if isinstance(option, dict) else str(option)
            db.session.add(QuestionOption(question_id=qid, option_text=text, position=index))
    db.session.commit()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Write to the configured cloud database")
    args = parser.parse_args()
    plan = build_plan()
    subjects, lessons, questions, errors, statuses = plan
    print(f"Предпросмотр: {len(subjects)} дисциплин, {sum(len(s['topics']) for s in subjects)} тем, {len(lessons)} уроков, {len(questions)} вопросов")
    print("Состояния уроков:", json.dumps(statuses, ensure_ascii=False))
    print(f"Ошибок чтения JSON: {len(errors)}")
    for error in errors:
        print(error)
    if not args.apply:
        print("Режим preview. Для импорта укажите --apply после настройки DATABASE_URL.")
        return
    if not __import__("os").getenv("DATABASE_URL", "").startswith(("postgresql://", "postgresql+psycopg://")):
        raise SystemExit("Отказ от записи: для --apply требуется PostgreSQL DATABASE_URL.")
    app = create_app()
    with app.app_context():
        apply_import(subjects, lessons, questions)
    print("Импорт завершён.")


if __name__ == "__main__":
    main()
