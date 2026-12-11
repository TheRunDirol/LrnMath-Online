"""Persistent attempts and reviewable mistakes stored in existing SQLite settings."""

import json
from datetime import datetime, timezone
from uuid import uuid4

from core.lesson_ids import stable_id


class AssessmentStore:
    HISTORY_KEY = "assessment_history_v1"
    MISTAKES_KEY = "assessment_mistakes_v1"
    SESSION_PREFIX = "assessment_session_v1"
    HISTORY_LIMIT = 200

    def __init__(self, db):
        self.db = db

    @staticmethod
    def context_key(mode, subject, topic=None, source="standard"):
        parts=(AssessmentStore.SESSION_PREFIX, mode, stable_id(subject), stable_id(topic or "all"))
        # Keep the old key intact for standard attempts so active legacy sessions resume.
        return ":".join((*parts, stable_id(source))) if source != "standard" else ":".join(parts)

    def load_session(self, mode, subject, topic=None, source="standard"):
        return self.db.get_json_setting(self.context_key(mode, subject, topic, source))

    def active_website_exam(self, subject):
        prefix=self.context_key("exam",subject)+":website_"
        rows=self.db.conn.execute("SELECT key,value FROM settings WHERE key LIKE ?",(prefix+"%",))
        active=[]
        for key,encoded in rows:
            try:session=json.loads(encoded)
            except (TypeError,ValueError):continue
            if not isinstance(session,dict):continue
            source=session.get("source")
            if (session.get("mode")=="exam" and session.get("subject")==subject
                    and session.get("status")=="in_progress" and session.get("server_attempt_id")
                    and isinstance(source,str) and source.startswith("website:")
                    and key==self.context_key("exam",subject,source=source)):
                active.append(session)
        return max(active,key=lambda row:row.get("created_at") or "",default=None)

    def save_session(self, session):
        key = self.context_key(session["mode"], session["subject"], session.get("topic"), session.get("source", "standard"))
        self.db.set_json_setting(key, session)

    def clear_session(self, mode, subject, topic=None, source="standard"):
        self.db.delete_setting(self.context_key(mode, subject, topic, source))

    def save_result(self, result):
        history = self.db.get_json_setting(self.HISTORY_KEY, [])
        history = [item for item in history if item.get("session_id") != result.get("session_id")]
        history.insert(0, result)
        self.db.set_json_setting(self.HISTORY_KEY, history[:self.HISTORY_LIMIT])
        self._record_mistakes(result)

    def history(self, *, mode=None, subject=None, topic=None):
        rows = self.db.get_json_setting(self.HISTORY_KEY, [])
        return [row for row in rows
                if (mode is None or row.get("mode") == mode)
                and (subject is None or row.get("subject") == subject)
                and (topic is None or row.get("topic") == topic)]

    def _record_mistakes(self, result):
        mistakes = self.db.get_json_setting(self.MISTAKES_KEY, [])
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        for item in result.get("items", []):
            if item.get("correct"):
                continue
            key = (item.get("subject", result.get("subject")),
                   item.get("topic", result.get("topic")), item.get("question_id"))
            existing = next((row for row in mistakes
                             if row.get("status") in {"open", "later"}
                             and (row.get("subject"), row.get("topic"), row.get("question_id")) == key), None)
            if existing:
                sources = existing.setdefault("source_sessions", [])
                is_new_source = result["session_id"] not in sources
                if is_new_source:
                    sources.append(result["session_id"])
                    existing["times_missed"] = int(existing.get("times_missed", 1)) + 1
                existing["status"] = "open"
                existing["last_answer"] = item.get("answer", "")
                existing["last_seen_at"] = now
                existing["question"] = {**item, "subject": key[0], "topic": key[1]}
            else:
                mistakes.append({
                    "mistake_id": str(uuid4()), "question_id": key[2],
                    "subject": key[0], "topic": key[1], "status": "open",
                    "created_at": now, "last_seen_at": now,
                    "source_sessions": [result["session_id"]],
                    "last_answer": item.get("answer", ""), "times_missed": 1,
                    "question": {**item, "subject": key[0], "topic": key[1]},
                })
        self.db.set_json_setting(self.MISTAKES_KEY, mistakes)
        for row in mistakes:
            if result["session_id"] in row.get("source_sessions", []):
                self.db._queue_online_event("mistake", {
                    "id": row.get("mistake_id"), "subject": row.get("subject", ""),
                    "topic": row.get("topic", ""), "prompt": row.get("question", {}).get("prompt", ""),
                    "answer": row.get("last_answer", ""), "resolved": row.get("status") == "resolved",
                    "status": row.get("status", "open"), "times_missed": row.get("times_missed", 1),
                    "updated_at": row.get("last_seen_at"),
                })
        self.db.conn.commit()

    def mistakes(self, *, status="open", subject=None, topic=None, session_id=None):
        rows = self.db.get_json_setting(self.MISTAKES_KEY, [])
        return [row for row in rows
                if (status is None or row.get("status") == status)
                and (subject is None or row.get("subject") == subject)
                and (topic is None or row.get("topic") == topic)
                and (session_id is None or session_id in row.get("source_sessions", []))]

    def update_mistake_attempt(self, mistake_id, answer):
        rows = self.db.get_json_setting(self.MISTAKES_KEY, [])
        changed = False
        for row in rows:
            if row.get("mistake_id") == mistake_id and row.get("status") in {"open", "later"}:
                row["last_review_answer"] = answer
                row["last_reviewed_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
                row["review_attempts"] = int(row.get("review_attempts", 0)) + 1
                changed = True
                break
        if changed:
            self.db.set_json_setting(self.MISTAKES_KEY, rows)
            row=next(x for x in rows if x.get("mistake_id")==mistake_id)
            self.db._queue_online_event("mistake", {"id":mistake_id,"subject":row.get("subject",""),"topic":row.get("topic",""),
                "prompt":row.get("question",{}).get("prompt",""),"answer":row.get("last_answer",""),"resolved":False,
                "status":row.get("status","open"),"last_review_answer":answer,"updated_at":row.get("last_reviewed_at")})
            self.db.conn.commit()
        return changed

    def resolve_mistake(self, mistake_id):
        rows = self.db.get_json_setting(self.MISTAKES_KEY, [])
        for row in rows:
            if row.get("mistake_id") == mistake_id and row.get("status") in {"open", "later"}:
                row["status"] = "resolved"
                row["resolved_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
                self.db.set_json_setting(self.MISTAKES_KEY, rows)
                self.db._queue_online_event("mistake", {"id":mistake_id,"subject":row.get("subject",""),"topic":row.get("topic",""),
                    "prompt":row.get("question",{}).get("prompt",""),"answer":row.get("last_answer",""),"resolved":True,"status":"resolved","updated_at":row["resolved_at"]})
                self.db.conn.commit()
                return True
        return False

    def defer_mistake(self, mistake_id):
        rows = self.db.get_json_setting(self.MISTAKES_KEY, [])
        for row in rows:
            if row.get("mistake_id") == mistake_id and row.get("status") == "open":
                row["status"] = "later"
                row["deferred_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
                self.db.set_json_setting(self.MISTAKES_KEY, rows)
                self.db._queue_online_event("mistake", {"id":mistake_id,"subject":row.get("subject",""),"topic":row.get("topic",""),
                    "prompt":row.get("question",{}).get("prompt",""),"answer":row.get("last_answer",""),"resolved":False,"status":"later","updated_at":row["deferred_at"]})
                self.db.conn.commit()
                return True
        return False

    def reopen_mistake(self, mistake_id):
        rows = self.db.get_json_setting(self.MISTAKES_KEY, [])
        for row in rows:
            if row.get("mistake_id") == mistake_id and row.get("status") == "later":
                row["status"] = "open"
                row.pop("deferred_at", None)
                self.db.set_json_setting(self.MISTAKES_KEY, rows)
                self.db._queue_online_event("mistake", {"id":mistake_id,"subject":row.get("subject",""),"topic":row.get("topic",""),
                    "prompt":row.get("question",{}).get("prompt",""),"answer":row.get("last_answer",""),"resolved":False,"status":"open","updated_at":datetime.now(timezone.utc).isoformat(timespec="seconds")})
                self.db.conn.commit()
                return True
        return False
