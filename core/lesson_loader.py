"""Loads lesson JSON files and audits their coverage against subjects.json."""

import json
from pathlib import Path

from core.lesson_ids import lesson_id, stable_id
from core.lesson_language import localized_lesson
from core.lesson_validator import validate_lesson, validate_unique_lesson_ids


class LessonLoader:
    def __init__(self, project_root=None):
        self.project_root = Path(project_root or Path(__file__).resolve().parents[1])
        self.lessons_root = self.project_root / "data" / "lessons"
        self.subjects_path = self.project_root / "data" / "subjects.json"
        self.subjects = json.loads(self.subjects_path.read_text(encoding="utf-8"))
        self._lesson_cache = {}

    def path_for(self, subject_name, topic_name):
        subject_id = stable_id(subject_name)
        topic_id = stable_id(topic_name)
        return self.lessons_root / subject_id / f"{topic_id}.json"

    def name_for_ids(self, subject_id, topic_id):
        for subject in self.subjects:
            if stable_id(subject["name"]) == subject_id:
                return next((topic for topic in subject["topics"] if stable_id(topic) == topic_id), None)
        return None

    def load(self, subject_name, topic_name, language="ru"):
        """Return a valid lesson for an exact catalog entry, or None."""
        if not any(item["name"] == subject_name and topic_name in item["topics"] for item in self.subjects):
            return None
        path = self.path_for(subject_name, topic_name)
        cache_key=str(path)
        if cache_key in self._lesson_cache:return localized_lesson(self._lesson_cache[cache_key], language)
        if not path.is_file():
            self._lesson_cache[cache_key]=None; return None
        try:
            lesson = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            self._lesson_cache[cache_key]=None; return None
        if any(issue["severity"] == "error" for issue in validate_lesson(lesson, self.subjects)):
            self._lesson_cache[cache_key]=None; return None
        self._lesson_cache[cache_key]=lesson
        return localized_lesson(lesson, language)

    def audit_catalog(self):
        """Report status for each topic plus any malformed or invalid files."""
        documents = []
        file_issues = []
        for path in sorted(self.lessons_root.rglob("*.json")) if self.lessons_root.exists() else []:
            try:
                lesson = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                file_issues.append({
                    "severity": "error", "code": "json_read", "location": str(path.relative_to(self.project_root)),
                    "message": f"Не удалось прочитать JSON: {exc}",
                })
                continue
            documents.append((path, lesson))
            for issue in validate_lesson(lesson, self.subjects):
                file_issues.append({**issue, "location": f"{path.relative_to(self.project_root)}:{issue['location']}"})
        file_issues.extend(validate_unique_lesson_ids(documents))

        by_topic = {}
        for path, lesson in documents:
            if isinstance(lesson, dict):
                key = (lesson.get("subject_id"), lesson.get("topic_id"))
                by_topic.setdefault(key, []).append((path, lesson))

        rows = []
        for subject in self.subjects:
            subject_id = stable_id(subject["name"])
            for topic_name in subject["topics"]:
                topic_id = stable_id(topic_name)
                matches = by_topic.get((subject_id, topic_id), [])
                if not matches:
                    status = "missing"
                    lesson = None
                elif len(matches) > 1:
                    status = "error"
                    lesson = matches[0][1]
                    file_issues.append({
                        "severity": "error", "code": "duplicate_topic_file",
                        "location": f"{subject_id}/{topic_id}",
                        "message": "Для одной темы найдено несколько материалов.",
                    })
                else:
                    lesson = matches[0][1]
                    lesson_errors = validate_lesson(lesson, self.subjects)
                    if any(issue["severity"] == "error" for issue in lesson_errors):
                        status = "error"
                    elif lesson.get("status") == "complete":
                        status = "complete"
                    else:
                        status = "partial"
                rows.append({
                    "subject_id": subject_id,
                    "subject": subject["name"],
                    "topic_id": topic_id,
                    "topic": topic_name,
                    "lesson_id": lesson_id(subject_id, topic_id),
                    "status": status,
                    "path": str(matches[0][0].relative_to(self.project_root)) if matches else None,
                })
        return {"rows": rows, "issues": file_issues}
