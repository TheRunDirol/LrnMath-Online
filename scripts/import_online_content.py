"""Preview or explicitly import the existing course JSON into PostgreSQL."""
import argparse
import ast
import json
import re
from fractions import Fraction
from pathlib import Path
from sqlalchemy.exc import SQLAlchemyError

from core.lesson_ids import stable_id
from core.lesson_language import localized_lesson
from server.app import create_app
from server.app.extensions import db
from server.app.models import AuditLog, ContentRevision, Lesson, Profile, Question, Subject, Topic

ROOT = Path(__file__).resolve().parents[1]
VALIDATORS = {"choice", "multi_choice", "numeric", "short_text"}


def legacy_tasks():
    """Read the authored fallback tuples without executing Desktop code."""
    path = ROOT / "core" / "questions.py"
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    assignment = next((node for node in tree.body if isinstance(node, ast.Assign)
                       and any(isinstance(target, ast.Name) and target.id == "TASKS"
                               for target in node.targets)), None)
    if assignment is None:
        raise ValueError("core/questions.py: список TASKS не найден")
    records = ast.literal_eval(assignment.value)
    if not isinstance(records, list) or any(not isinstance(row, tuple) or len(row) != 5
                                            or any(not isinstance(value, str) for value in row)
                                            for row in records):
        raise ValueError("core/questions.py: неизвестный формат TASKS")
    return records


def unused_inline_theory_count():
    """Count old UI constants separately; the current LessonLoader never reads them."""
    path = ROOT / "ui" / "main_window.py"
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    assignment = next((node for node in tree.body if isinstance(node, ast.Assign)
                       and any(isinstance(target, ast.Name) and target.id == "LESSONS"
                               for target in node.targets)), None)
    return len(ast.literal_eval(assignment.value)) if assignment else 0


def inventory(*, validate_lessons=True):
    """Local-only inventory; never opens a database or imports executable modules."""
    subjects, lessons, questions, errors, statuses = build_plan()
    lesson_issues = []
    if validate_lessons:
        from core.lesson_loader import LessonLoader
        lesson_issues = LessonLoader(ROOT).audit_catalog()["issues"]
        errors.extend(f"{issue.get('location')}: {issue.get('message')}"
                      for issue in lesson_issues if issue.get("severity") == "error")
    catalog = {(stable_id(subject["name"]), stable_id(topic)) for subject in subjects
               for topic in subject["topics"]}
    known_ids = set()
    recognized = []
    for path, catalog_row, item in questions:
        question_id = item.get("id") if isinstance(item, dict) else None
        if not isinstance(catalog_row.get("subject"), str) or not isinstance(catalog_row.get("topic"), str):
            errors.append(f"{path.relative_to(ROOT)}: отсутствуют названия дисциплины или темы")
            continue
        pair = (stable_id(catalog_row["subject"]), stable_id(catalog_row["topic"]))
        if pair not in catalog or not isinstance(item, dict) or not all(
                isinstance(item.get(key), str) and item[key].strip()
                for key in ("id", "prompt", "answer_type", "explanation")):
            errors.append(f"{path.relative_to(ROOT)}: недопустимая тема или структура вопроса")
            continue
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,160}", question_id) or question_id in known_ids:
            errors.append(f"{path.relative_to(ROOT)}: пустой или повторяющийся ID вопроса {question_id!r}")
        else:
            known_ids.add(question_id)
            recognized.append(question_id)
    lesson_ids = set()
    for path, item in lessons:
        pair = (item.get("subject_id"), item.get("topic_id")) if isinstance(item, dict) else None
        if not isinstance(item, dict) or pair not in catalog or not isinstance(item.get("id"), str) \
                or not re.fullmatch(r"[A-Za-z0-9_.-]{1,160}", item["id"]) \
                or item["id"] in lesson_ids or not isinstance(item.get("title"), str) \
                or not item["title"].strip():
            errors.append(f"{path.relative_to(ROOT)}: неизвестная тема, повторяющийся ID или недопустимый урок")
            continue
        lesson_ids.add(item["id"])
    media = [path.relative_to(ROOT).as_posix() for base in ("lessons", "questions")
             for path in (ROOT / "data" / base).rglob("*")
             if path.is_file() and path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".svg"}]
    publication_review = [item["id"] for _, _, item in questions if isinstance(item, dict)
                          and (item.get("answer_type") not in VALIDATORS or item.get("image"))]
    def content_metrics(value):
        counts={"formulas":0,"images":0,"python_blocks":0,"interactive_modules":0,"tables":0}
        def visit(item):
            if isinstance(item,dict):
                kind=item.get("type")
                if kind=="formula" or "latex" in item:counts["formulas"]+=1
                if kind=="image" or item.get("image_url") or item.get("image"):counts["images"]+=1
                if kind=="python" or "python_code" in item:counts["python_blocks"]+=1
                if kind=="module":counts["interactive_modules"]+=1
                if kind=="table":counts["tables"]+=1
                for child in item.values():visit(child)
            elif isinstance(item,list):
                for child in item:visit(child)
        visit(value)
        return counts
    metrics=content_metrics([item for _,item in lessons]+[item for _,_,item in questions])
    return {"subjects": len(subjects), "sections": 0, "topics": len(catalog), "lessons": len(lessons),
            "questions": len(recognized), "unused_inline_theory_definitions": unused_inline_theory_count(),
            "python_fallback_questions": sum(
                str(path).endswith("questions.py") for path, _, _ in questions),
            **metrics, "images": len(media), "image_paths": media, "statuses": statuses,
            "questions_requiring_media_or_validator_review": publication_review,
            "lesson_validation_warnings": sum(issue.get("severity") == "warning"
                                              for issue in lesson_issues),
            "errors": errors,
            "sources": ["data/subjects.json", "data/lessons/", "data/questions/", "core/questions.py:TASKS"]}


def read_json(path):
    with path.open(encoding="utf-8") as source:
        return json.load(source)


def build_plan():
    subjects = read_json(ROOT / "data" / "subjects.json")
    lessons, questions, errors = [], [], []
    for path in sorted((ROOT / "data" / "lessons").rglob("*.json")):
        try:
            value = read_json(path)
            if not isinstance(value, dict):
                raise ValueError("Урок должен быть JSON-объектом")
            lessons.append((path, value))
        except (OSError, ValueError) as error:
            errors.append(f"{path.relative_to(ROOT)}: {error}")
    for path in sorted((ROOT / "data" / "questions").rglob("*.json")):
        if path.suffix.lower() != ".json":
            continue
        try:
            value = read_json(path)
            if not isinstance(value, dict) or not isinstance(value.get("questions"), list):
                raise ValueError("Банк вопросов должен содержать список questions")
            questions.extend((path, value, item) for item in value.get("questions", []))
        except (OSError, ValueError) as error:
            errors.append(f"{path.relative_to(ROOT)}: {error}")
    authored_topics = {(stable_id(catalog["subject"]), stable_id(catalog["topic"]))
                       for _, catalog, _ in questions if isinstance(catalog.get("subject"), str)
                       and isinstance(catalog.get("topic"), str)}
    catalog_topics = {(stable_id(subject["name"]), stable_id(topic)) for subject in subjects
                      for topic in subject["topics"]}
    try:
        counts = {}
        for index, (subject, topic, prompt, answer, explanation) in enumerate(legacy_tasks(), 1):
            pair = (stable_id(subject), stable_id(topic))
            counts[pair] = counts.get(pair, 0) + 1
            if pair not in catalog_topics:
                errors.append(f"core/questions.py:TASKS[{index}]: тема отсутствует в каталоге")
                continue
            # Desktop uses these tuples only when no authored JSON bank exists.
            if pair in authored_topics:
                continue
            item = {"id": f"legacy-{pair[0]}-{pair[1]}-{counts[pair]}", "answer_type": "short_text",
                    "prompt": prompt, "expected_answer": answer, "explanation": explanation,
                    "hint": explanation, "difficulty": "medium", "points": 1}
            questions.append((ROOT / "core" / "questions.py", {"subject": subject, "topic": topic}, item))
    except (OSError, ValueError, SyntaxError) as error:
        errors.append(f"core/questions.py: {error}")
    lesson_by_id = {(value.get("subject_id"), value.get("topic_id")): value for _, value in lessons}
    statuses = {"complete": 0, "partial": 0, "missing": 0}
    for subject in subjects:
        sid = stable_id(subject["name"])
        for name in subject["topics"]:
            lesson = lesson_by_id.get((sid, stable_id(name)))
            status = lesson.get("status", "partial") if lesson else "missing"
            statuses[status if status in statuses else "partial"] += 1
    return subjects, lessons, questions, errors, statuses


def apply_import(subjects, lessons, questions, *, actor_id, update_existing=False):
    """Stage local materials as private CMS drafts; never replace published rows."""
    actor = db.session.get(Profile, actor_id)
    if actor is None or actor.role != "admin" or not actor.is_active:
        raise ValueError("Укажите ID действующего администратора для журнала импорта")
    counts = {"subjects": 0, "topics": 0, "lessons": 0, "questions": 0, "skipped": 0}
    try:
        for position, subject in enumerate(subjects):
            sid = stable_id(subject["name"])
            row = db.session.get(Subject, sid)
            if row is None:
                db.session.add(Subject(id=sid, name=subject["name"], position=position,
                                       description="", is_active=True))
                counts["subjects"] += 1
            for index, name in enumerate(subject["topics"]):
                tid = stable_id(name)
                topic = db.session.get(Topic, tid)
                if topic is not None and topic.subject_id != sid:
                    raise ValueError(f"Тема {tid} уже привязана к другой дисциплине")
                if topic is None:
                    db.session.add(Topic(id=tid, subject_id=sid, name=name, position=index,
                                         description="", content_status="missing", is_active=True))
                    counts["topics"] += 1
        db.session.flush()

        def stage(kind, material_id, snapshot):
            model = Lesson if kind == "lesson" else Question
            latest = (ContentRevision.query.filter_by(kind=kind, material_id=material_id)
                      .order_by(ContentRevision.id.desc()).first())
            if latest is not None and latest.snapshot == snapshot:
                counts["skipped"] += 1
                return
            if not update_existing and (latest is not None or db.session.get(model, material_id) is not None):
                counts["skipped"] += 1
                return
            db.session.add(ContentRevision(kind=kind, material_id=material_id, actor_id=actor_id,
                                           action="draft", snapshot=snapshot))
            db.session.add(AuditLog(actor_id=actor_id, action="cms_import_draft",
                                    target_type=kind, target_id=material_id))
            counts[kind + "s"] += 1

        for _, value in lessons:
            if not db.session.get(Topic, value["topic_id"]):
                raise ValueError(f"Урок {value.get('id')} ссылается на неизвестную тему")
            content = {key: item for key, item in value.items() if key != "translations"}
            translations = {}
            for code in ("kk", "en"):
                if (value.get("translations") or {}).get(code):
                    localized = localized_lesson(value, code)
                    localized = {key: item for key, item in localized.items() if key != "translations"}
                    translations[code] = {"title": localized["title"], "content": localized}
            stage("lesson", value["id"], {"topic_id": value["topic_id"],
                 "title": value["title"], "content": content,
                 "translations": translations, "position": 0})
        for path, catalog, item in questions:
            qid = item["id"]
            topic_id = stable_id(catalog["topic"])
            subject_id = stable_id(catalog["subject"])
            topic = db.session.get(Topic, topic_id)
            if topic is None or topic.subject_id != subject_id:
                raise ValueError(f"Вопрос {qid} ссылается на неизвестную тему")
            options = item.get("options", [])
            labels = {str(option["id"]): option["text"] for option in options if isinstance(option, dict)}
            answer = item.get("expected_answer")
            if item.get("answer_type") == "choice":
                answer = labels.get(str(answer), answer)
            elif item.get("answer_type") == "multi_choice":
                values = answer if isinstance(answer, list) else str(answer or "").split("|")
                answer = [labels.get(str(value).strip(), str(value).strip()) for value in values]
            elif item.get("answer_type") == "numeric" and isinstance(answer, str) \
                    and re.fullmatch(r"[+-]?\d+/[+-]?\d+", answer.strip()):
                try:
                    answer = float(Fraction(answer))
                except ZeroDivisionError as error:
                    raise ValueError(f"Вопрос {qid}: нулевой знаменатель в ответе") from error
            # Unsupported visual checks remain private drafts until an editor
            # supplies a server-validated question type and hosted media URL.
            snapshot = {"topic_id": topic_id, "question_text": item.get("prompt", ""),
                        "question_type": item.get("answer_type", "short_text"),
                        "difficulty": item.get("difficulty", "medium"),
                        "hint": item.get("hint", ""), "explanation": item.get("explanation", ""),
                        "points": int(item.get("points", 1)), "options": [
                            option.get("text", "") if isinstance(option, dict) else str(option)
                            for option in options], "answer_key": answer,
                        "image_url": item.get("image_url") or "", "formulas": item.get("formulas", [])}
            stage("question", qid, snapshot)
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Write to the configured cloud database")
    parser.add_argument("--actor-id", help="Existing admin profile ID, required for --apply")
    parser.add_argument("--update-existing", action="store_true", help="Create a new private draft for matching IDs")
    parser.add_argument("--inventory-json", action="store_true", help="Print a local source inventory as JSON")
    parser.add_argument("--compare-db", action="store_true", help="Read existing cloud IDs without writing")
    args = parser.parse_args()
    if args.inventory_json:
        print(json.dumps(inventory(), ensure_ascii=False, indent=2))
        return
    if args.compare_db:
        if args.apply:raise SystemExit("--compare-db нельзя совмещать с --apply")
        subjects,lessons,questions,errors,_=build_plan()
        if errors:raise SystemExit(f"Источники содержат {len(errors)} ошибок; сравнение остановлено")
        app=create_app()
        try:
            with app.app_context():
                existing={"subjects":{row[0] for row in db.session.query(Subject.id).all()},
                          "topics":{row[0] for row in db.session.query(Topic.id).all()},
                          "lessons":{row[0] for row in db.session.query(Lesson.id).all()},
                          "questions":{row[0] for row in db.session.query(Question.id).all()}}
                db.session.rollback()
        except SQLAlchemyError as error:
            raise SystemExit(f"Сравнение с PostgreSQL недоступно ({type(error).__name__}); импорт не запускался") from None
        planned={"subjects":{stable_id(item["name"]) for item in subjects},
                 "topics":{stable_id(name) for item in subjects for name in item["topics"]},
                 "lessons":{item["id"] for _,item in lessons},
                 "questions":{item["id"] for _,_,item in questions}}
        print(json.dumps({kind:{"existing":len(existing[kind]),"matching":len(existing[kind]&ids),
                                "missing":len(ids-existing[kind])} for kind,ids in planned.items()},ensure_ascii=False,indent=2))
        return
    plan = build_plan()
    subjects, lessons, questions, errors, statuses = plan
    print(f"Предпросмотр: {len(subjects)} дисциплин, {sum(len(s['topics']) for s in subjects)} тем, {len(lessons)} уроков, {len(questions)} вопросов")
    print("Состояния уроков:", json.dumps(statuses, ensure_ascii=False))
    print(f"Ошибок чтения JSON: {len(errors)}")
    for error in errors:
        print(error)
    if args.apply and errors:
        raise SystemExit("Импорт отменён: исправьте ошибки источников до записи в базу.")
    if not args.apply:
        print("Режим preview. Импорт создаёт только приватные черновики и требует --apply, --actor-id и проверенную схему.")
        return
    if not args.actor_id:
        raise SystemExit("Отказ от записи: укажите --actor-id действующего администратора.")
    if not __import__("os").getenv("DATABASE_URL", "").startswith(("postgresql://", "postgresql+psycopg://")):
        raise SystemExit("Отказ от записи: для --apply требуется PostgreSQL DATABASE_URL.")
    app = create_app()
    with app.app_context():
        result = apply_import(subjects, lessons, questions, actor_id=args.actor_id,
                              update_existing=args.update_existing)
    print("Импорт черновиков завершён:", json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
