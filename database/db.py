"""SQLite persistence; defaults to a per-user database unless a path is passed."""
import sqlite3
import json
import uuid
import hashlib
from pathlib import Path
from datetime import date, datetime, timezone
from PySide6.QtCore import QStandardPaths
from core.lesson_ids import stable_id
from core.local_profile import local_profile_name

class Database:
    def __init__(self, path=None):
        if path is None:
            base = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))
            profile_name = local_profile_name()
            if profile_name:
                base = base / "profiles" / profile_name
            base.mkdir(parents=True, exist_ok=True)
            path = base / "lrnmath.sqlite3"
        self.base_path = str(path)
        self.path = str(path)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.initialize()

    def activate_user(self, user_id, claim_legacy=False):
        """Open an isolated local database for a verified Supabase user.

        The pre-Online database is deliberately left untouched: its records have
        no provable owner and therefore must never be assigned to the first login.
        """
        value = str(user_id or "").strip()
        if not value or len(value) > 128:
            raise ValueError("Не удалось определить владельца локальной базы")
        digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:32]
        base = Path(self.base_path)
        user_dir = base.parent / (base.stem + "_accounts")
        user_dir.mkdir(parents=True, exist_ok=True)
        target = user_dir / (digest + ".sqlite3")
        if Path(self.path).resolve() == target.resolve():
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists() and claim_legacy and self.legacy_has_learning_data():
            destination = sqlite3.connect(str(target))
            try:
                self.conn.backup(destination)
                columns={row[1] for row in destination.execute("PRAGMA table_info(online_outbox)")}
                if "owner_user_id" not in columns:
                    destination.execute("ALTER TABLE online_outbox ADD COLUMN owner_user_id TEXT")
                destination.execute("UPDATE online_outbox SET owner_user_id=? WHERE owner_user_id IS NULL AND synced_at IS NULL",(value,))
                destination.commit()
            finally:
                destination.close()
        self.conn.commit()
        self.conn.close()
        self.path = str(target)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.initialize()

    def legacy_has_learning_data(self):
        """Return whether the original shared DB contains meaningful local work."""
        checks=("SELECT 1 FROM attempts LIMIT 1","SELECT 1 FROM exams LIMIT 1",
                "SELECT 1 FROM notes LIMIT 1","SELECT 1 FROM progress WHERE completed<>0 OR attempts<>0 LIMIT 1",
                "SELECT 1 FROM online_outbox WHERE synced_at IS NULL LIMIT 1")
        for query in checks:
            try:
                if self.conn.execute(query).fetchone():return True
            except sqlite3.OperationalError:continue
        row=self.conn.execute("SELECT name,pet,mode,xp FROM profile WHERE id=1").fetchone()
        return bool(row and (row["name"]!="Студент" or row["pet"]!="Луми" or row["xp"]))

    def legacy_cached_owner(self):
        profile=self.get_json_setting("online:profile",{}) or {}
        return str(profile.get("id")) if isinstance(profile,dict) and profile.get("id") else None

    def has_user_database(self,user_id):
        digest=hashlib.sha256(str(user_id).encode("utf-8")).hexdigest()[:32]
        base=Path(self.base_path)
        return (base.parent/(base.stem+"_accounts")/(digest+".sqlite3")).exists()

    def initialize(self):
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS profile(id INTEGER PRIMARY KEY CHECK(id=1), name TEXT NOT NULL DEFAULT 'Студент', pet TEXT NOT NULL DEFAULT 'Луми', mode TEXT NOT NULL DEFAULT 'Лёгкий режим', xp INTEGER NOT NULL DEFAULT 0, last_active TEXT, streak INTEGER NOT NULL DEFAULT 0);
        INSERT OR IGNORE INTO profile(id) VALUES(1);
        CREATE TABLE IF NOT EXISTS topics(subject TEXT NOT NULL, title TEXT NOT NULL, PRIMARY KEY(subject,title));
        CREATE TABLE IF NOT EXISTS progress(subject TEXT NOT NULL, topic TEXT NOT NULL, completed INTEGER NOT NULL DEFAULT 0, correct INTEGER NOT NULL DEFAULT 0, attempts INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(subject,topic));
        CREATE TABLE IF NOT EXISTS attempts(id INTEGER PRIMARY KEY, subject TEXT, topic TEXT, prompt TEXT, answer TEXT, expected TEXT, correct INTEGER NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, subject TEXT, topic TEXT, title TEXT NOT NULL, body TEXT NOT NULL, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS exams(id INTEGER PRIMARY KEY, subject TEXT NOT NULL, correct INTEGER NOT NULL, total INTEGER NOT NULL, grade INTEGER NOT NULL, results TEXT NOT NULL, finished_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS online_outbox(event_id TEXT PRIMARY KEY,event_type TEXT NOT NULL,payload TEXT NOT NULL,created_at TEXT NOT NULL,attempts INTEGER NOT NULL DEFAULT 0,last_error TEXT NOT NULL DEFAULT '',synced_at TEXT,owner_user_id TEXT);
        CREATE TABLE IF NOT EXISTS online_sync_state(key TEXT PRIMARY KEY,value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS online_sync_applied(event_id TEXT PRIMARY KEY,applied_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS online_note_map(cloud_id TEXT PRIMARY KEY,local_id INTEGER NOT NULL UNIQUE);
        CREATE TABLE IF NOT EXISTS online_note_conflicts(id INTEGER PRIMARY KEY,remote_event_id TEXT NOT NULL UNIQUE,local_note_id INTEGER,title TEXT NOT NULL,body TEXT NOT NULL,received_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS online_lesson_progress(lesson_id TEXT PRIMARY KEY,completed_at TEXT NOT NULL,confirmed INTEGER NOT NULL DEFAULT 0,is_historical INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS expert_criteria(
            criterion_id TEXT PRIMARY KEY, label TEXT NOT NULL, weight REAL NOT NULL,
            description TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS expert_evaluations(
            id INTEGER PRIMARY KEY, subject TEXT NOT NULL, topic TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            criteria_snapshot TEXT NOT NULL, analytics TEXT NOT NULL,
            ranking TEXT NOT NULL, recommendations TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS expert_ratings(
            evaluation_id INTEGER NOT NULL REFERENCES expert_evaluations(id) ON DELETE CASCADE,
            expert_no INTEGER NOT NULL, expert_name TEXT NOT NULL,
            alternative_id TEXT NOT NULL, criterion_id TEXT NOT NULL,
            score REAL NOT NULL CHECK(score >= 0 AND score <= 10),
            PRIMARY KEY(evaluation_id, expert_no, alternative_id, criterion_id)
        );
        """)
        if "owner_user_id" not in {row[1] for row in self.conn.execute("PRAGMA table_info(online_outbox)")}:
            self.conn.execute("ALTER TABLE online_outbox ADD COLUMN owner_user_id TEXT")
        if "created_at" not in {row[1] for row in self.conn.execute("PRAGMA table_info(notes)")}:
            self.conn.execute("ALTER TABLE notes ADD COLUMN created_at TEXT")
            self.conn.execute("UPDATE notes SET created_at=updated_at WHERE created_at IS NULL")
        self.conn.executemany(
            "INSERT OR IGNORE INTO expert_criteria(criterion_id,label,weight,description) VALUES(?,?,?,?)",
            [
                ("achievement", "Успеваемость", .35, "Доля правильных ответов по выбранной теме."),
                ("difficulty", "Сложность заданий", .15, "Насколько полезно выбрать этот вариант с учётом уровня заданий."),
                ("time", "Время выполнения", .20, "Среднее время на вопрос по завершённым занятиям."),
                ("progress", "Прогресс обучения", .30, "Динамика результатов и освоение темы."),
            ],
        )
        self.conn.commit()

    def expert_criteria(self):
        return [dict(row) for row in self.conn.execute(
            "SELECT criterion_id,label,weight,description FROM expert_criteria ORDER BY rowid"
        ).fetchall()]

    def save_expert_evaluation(self, subject, topic, criteria, analytics, ratings, ranking, recommendations):
        import json
        with self.conn:
            for criterion in criteria:
                self.conn.execute(
                    "UPDATE expert_criteria SET label=?,weight=?,description=?,updated_at=CURRENT_TIMESTAMP WHERE criterion_id=?",
                    (criterion["label"], float(criterion["weight"]), criterion.get("description", ""), criterion["criterion_id"]),
                )
            cursor = self.conn.execute(
                "INSERT INTO expert_evaluations(subject,topic,criteria_snapshot,analytics,ranking,recommendations) VALUES(?,?,?,?,?,?)",
                (subject, topic, json.dumps(criteria, ensure_ascii=False), json.dumps(analytics, ensure_ascii=False),
                 json.dumps(ranking, ensure_ascii=False), json.dumps(recommendations, ensure_ascii=False)),
            )
            evaluation_id = cursor.lastrowid
            self.conn.executemany(
                "INSERT INTO expert_ratings(evaluation_id,expert_no,expert_name,alternative_id,criterion_id,score) VALUES(?,?,?,?,?,?)",
                [(evaluation_id, row["expert_no"], row["expert_name"], row["alternative_id"], row["criterion_id"], row["score"]) for row in ratings],
            )
        return evaluation_id

    def expert_evaluation_history(self, limit=100):
        import json
        rows = self.conn.execute(
            "SELECT * FROM expert_evaluations ORDER BY id DESC LIMIT ?", (max(1, int(limit)),)
        ).fetchall()
        result=[]
        for row in rows:
            item=dict(row)
            for field in ("criteria_snapshot", "analytics", "ranking", "recommendations"):
                try: item[field] = json.loads(item[field])
                except (TypeError, json.JSONDecodeError): item[field] = [] if field in {"ranking", "recommendations", "criteria_snapshot"} else {}
            item["ratings"]=[dict(rating) for rating in self.conn.execute(
                "SELECT * FROM expert_ratings WHERE evaluation_id=? ORDER BY expert_no,alternative_id,criterion_id", (item["id"],)
            ).fetchall()]
            result.append(item)
        return result

    def get_json_setting(self, key, default=None):
        """Read a namespaced JSON setting without changing the SQLite schema."""
        import json
        row = self.conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        if row is None:
            return default
        try:
            return json.loads(row["value"])
        except (TypeError, json.JSONDecodeError):
            return default

    def set_json_setting(self, key, value):
        """Persist structured local state in the existing settings table."""
        import json
        encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        with self.conn:
            previous = self.get_json_setting(key, {}) if key == "ui_preferences" else {}
            self.conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", (key, encoded))
            if key == "ui_preferences":
                from core.preferences import normalize_preferences
                baseline = normalize_preferences(previous)
                changed = {name: item for name, item in value.items() if item != baseline.get(name)}
                if changed:
                    self._queue_online_event("settings", {"preferences": changed})

    def delete_setting(self, key):
        with self.conn:
            self.conn.execute("DELETE FROM settings WHERE key=?", (key,))

    def seed_topics(self, subjects):
        self.conn.executemany("INSERT OR IGNORE INTO topics(subject,title) VALUES(?,?)", [(s["name"],t) for s in subjects for t in s["topics"]])
        self.conn.commit()

    def profile(self): return dict(self.conn.execute("SELECT * FROM profile WHERE id=1").fetchone())

    def _queue_online_event(self, event_type, payload):
        self.conn.execute(
            "INSERT OR IGNORE INTO online_outbox(event_id,event_type,payload,created_at,owner_user_id) VALUES(?,?,?,CURRENT_TIMESTAMP,?)",
            (str(uuid.uuid4()), event_type, json.dumps(payload, ensure_ascii=False), self.get_json_setting("online:active_user_id")),
        )

    def update_profile(self, name, pet, mode, sync=True):
        self.conn.execute("UPDATE profile SET name=?,pet=?,mode=? WHERE id=1", (name,pet,mode))
        if sync:self._queue_online_event("profile", {"pet": pet, "mode": mode})
        self.conn.commit()

    def cache_online_profile(self, profile):
        if not isinstance(profile,dict):return
        with self.conn:
            username=profile.get("username")
            if isinstance(username,str) and username.strip():
                self.conn.execute("UPDATE profile SET name=? WHERE id=1",(username.strip()[:80],))
            self.conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('online:profile',?)",
                (json.dumps(profile,ensure_ascii=False),))
            if profile.get("id"):
                self.conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('online:active_user_id',?)", (json.dumps(str(profile["id"])),))

    def update_pet(self, pet):
        self.conn.execute("UPDATE profile SET pet=? WHERE id=1", (pet,))
        self._queue_online_event("settings", {"pet": pet})
        self.conn.commit()

    def award_xp(self, amount):
        amount = max(0, int(amount))
        with self.conn:
            self.conn.execute("UPDATE profile SET xp=xp+? WHERE id=1", (amount,))
            self._queue_online_event("xp", {"amount": amount, "reason": "manual_award"})
        return self.profile()["xp"]

    def record_attempt(self, subject, topic, prompt, answer, expected, correct, question_id=None, *, submitted_answer=None):
        cursor=self.conn.execute("INSERT INTO attempts(subject,topic,prompt,answer,expected,correct) VALUES(?,?,?,?,?,?)", (subject,topic,prompt,answer,expected,int(correct)))
        self.conn.execute("INSERT OR IGNORE INTO progress(subject,topic) VALUES(?,?)", (subject,topic))
        self.conn.execute("UPDATE progress SET attempts=attempts+1, correct=correct+? WHERE subject=? AND topic=?", (int(correct),subject,topic))
        # Linked accounts receive practice XP only after server verification.
        local_xp = 5 if correct and not self.get_json_setting("online:active_user_id") else 0
        if local_xp:
            self.conn.execute("UPDATE profile SET xp=xp+? WHERE id=1", (local_xp,))
        self._queue_online_event("attempt", {"local_attempt_id":cursor.lastrowid,"question_id":question_id,"subject": subject, "topic": topic, "prompt": prompt,
            "answer": answer if submitted_answer is None else submitted_answer, "expected": expected,
            "is_correct": bool(correct), "xp": local_xp})
        self._activity()
        self.conn.commit()

    def _activity(self):
        today = date.today().isoformat(); row = self.conn.execute("SELECT last_active,streak FROM profile WHERE id=1").fetchone()
        streak = row["streak"] if row["last_active"] == today else (row["streak"]+1 if row["last_active"] == date.today().fromordinal(date.today().toordinal()-1).isoformat() else 1)
        self.conn.execute("UPDATE profile SET last_active=?,streak=? WHERE id=1", (today,streak))

    def topic_completion_status(self, subject, topic, *, lesson_id=None, practice_available=True):
        """Use local, checked work for an offline completion gate."""
        row=self.conn.execute("SELECT attempts,correct,completed FROM progress WHERE subject=? AND topic=?",
                              (subject,topic)).fetchone()
        attempts=int(row["attempts"]) if row else 0
        correct=int(row["correct"]) if row else 0
        completed=bool(row["completed"]) if row else False
        catalog=self.get_json_setting("online:catalog",{}) or {}
        published=[(key,value.get("record",{})) for key,value in catalog.items()
                   if isinstance(value,dict) and isinstance(value.get("record"),dict)
                   and value["record"].get("subject")==subject
                   and value["record"].get("topic")==topic]
        lesson_ids={str(record["id"]) for key,record in published
                    if key.startswith("lessons:") and record.get("id")}
        if lesson_id:lesson_ids.add(str(lesson_id))
        theory_ready=any(self.conn.execute(
            "SELECT 1 FROM online_lesson_progress WHERE lesson_id=? AND confirmed>=0",(key,)).fetchone()
            for key in lesson_ids)
        practice_available=practice_available or any(key.startswith("questions:") for key,_ in published)
        accuracy=round(correct/attempts*100) if attempts else None
        missing=[]
        if not theory_ready:missing.append("Отметьте основной урок изученным")
        if practice_available:
            if attempts<5:missing.append(f"Решите ещё {5-attempts} проверяемых заданий")
            if accuracy is None or accuracy<70:missing.append("Достигните точности не менее 70%")
        return {"completed":completed,"attempts":attempts,"correct":correct,
                "accuracy":accuracy,"theory_ready":theory_ready,"missing":missing,
                "ready":not missing and not completed}

    def complete_topic(self, subject, topic, *, lesson_id=None, practice_available=True):
        gate=self.topic_completion_status(subject,topic,lesson_id=lesson_id,
                                          practice_available=practice_available)
        if gate["missing"]:
            return {"completed":False,"xp_awarded":False,"missing":gate["missing"]}
        reward_key = f"topic_reward:{subject}:{topic}"
        with self.conn:
            self.conn.execute("INSERT OR IGNORE INTO progress(subject,topic) VALUES(?,?)", (subject,topic))
            row = self.conn.execute(
                "SELECT completed FROM progress WHERE subject=? AND topic=?", (subject,topic)
            ).fetchone()
            if row["completed"]:
                # Existing completed rows predate the reward ledger; they are
                # proof that the one-time completion reward was already issued.
                self.conn.execute(
                    "INSERT OR IGNORE INTO settings(key,value) VALUES(?, '1')", (reward_key,)
                )
                return {"completed": False, "xp_awarded": False}

            self.conn.execute(
                "UPDATE progress SET completed=1 WHERE subject=? AND topic=?", (subject,topic)
            )
            linked=bool(self.get_json_setting("online:active_user_id"))
            reward = self.conn.execute(
                "INSERT OR IGNORE INTO settings(key,value) VALUES(?, '1')", (reward_key,)
            ) if not linked else None
            awarded = reward is not None and reward.rowcount == 1
            if awarded:
                self.conn.execute("UPDATE profile SET xp=xp+20 WHERE id=1")
            self._queue_online_event("progress", {"subject_id": subject, "topic_id": topic,
                "progress": 100, "completed": True, "xp": 20 if awarded else 0})
        return {"completed": True, "xp_awarded": awarded}

    def complete_lesson(self, lesson_id, completed_at=None):
        if not isinstance(lesson_id,str) or not lesson_id.strip():
            raise ValueError("Для сохранения завершения нужен ID урока")
        completed_at=completed_at or datetime.now(timezone.utc).isoformat()
        with self.conn:
            key=lesson_id.strip()[:160]
            cursor=self.conn.execute("INSERT OR IGNORE INTO online_lesson_progress(lesson_id,completed_at,confirmed,is_historical) VALUES(?,?,0,0)",(key,completed_at))
            row=self.conn.execute("SELECT confirmed FROM online_lesson_progress WHERE lesson_id=?",(key,)).fetchone()
            inserted=cursor.rowcount==1
            if not inserted and row and int(row["confirmed"])<0:
                self.conn.execute("UPDATE online_lesson_progress SET completed_at=?,confirmed=0 WHERE lesson_id=?",(completed_at,key))
                inserted=True
            if inserted:self._queue_online_event("lesson_complete",{"lesson_id":key,"completed_at":completed_at})
        return inserted

    def reset_topic(self, subject, topic):
        reward_key = f"topic_reward:{subject}:{topic}"
        with self.conn:
            row = self.conn.execute(
                "SELECT completed FROM progress WHERE subject=? AND topic=?", (subject,topic)
            ).fetchone()
            if row and row["completed"]:
                # Preserve the reward fact before deleting the progress row.
                self.conn.execute(
                    "INSERT OR IGNORE INTO settings(key,value) VALUES(?, '1')", (reward_key,)
                )
            self.conn.execute("DELETE FROM attempts WHERE subject=? AND topic=?", (subject,topic))
            self.conn.execute("DELETE FROM progress WHERE subject=? AND topic=?", (subject,topic))
            lesson_id=f"{stable_id(subject)}.{stable_id(topic)}"
            self.conn.execute("DELETE FROM online_lesson_progress WHERE lesson_id=?",(lesson_id,))
            self._queue_online_event("topic_reset", {"subject_id":subject,"topic_id":topic,"lesson_ids":[lesson_id],"deleted":True})

    def summary(self):
        return {"attempts": self.conn.execute("SELECT COUNT(*) FROM attempts").fetchone()[0],
                "correct": self.conn.execute("SELECT COALESCE(SUM(correct),0) FROM attempts").fetchone()[0],
                "errors": self.conn.execute("SELECT COUNT(*) FROM attempts WHERE correct=0").fetchone()[0],
                "completed": self.conn.execute("SELECT COUNT(*) FROM progress WHERE completed=1").fetchone()[0],
                "weak": self.conn.execute("SELECT subject,topic,COUNT(*) errors FROM attempts WHERE correct=0 GROUP BY subject,topic ORDER BY errors DESC LIMIT 5").fetchall()}

    def save_note(self, note_id, subject, topic, title, body):
        if note_id: self.conn.execute("UPDATE notes SET subject=?,topic=?,title=?,body=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (subject,topic,title,body,note_id))
        else: self.conn.execute("INSERT INTO notes(subject,topic,title,body,created_at) VALUES(?,?,?,?,CURRENT_TIMESTAMP)", (subject,topic,title,body))
        if note_id:
            saved_id = int(note_id)
        else:
            saved_id = self.conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        mapped=self.conn.execute("SELECT cloud_id FROM online_note_map WHERE local_id=?",(saved_id,)).fetchone()
        self._queue_online_event("note", {"id": str(saved_id), "cloud_id": mapped["cloud_id"] if mapped else None,"subject": subject, "topic": topic,
            "title": title, "content": body, "deleted": False})
        self.conn.commit()

    def notes(self, query=""):
        pattern=f"%{query}%"
        return self.conn.execute("SELECT * FROM notes WHERE title LIKE ? OR body LIKE ? ORDER BY updated_at DESC", (pattern,pattern)).fetchall()

    def delete_note(self, note_id):
        mapped=self.conn.execute("SELECT cloud_id FROM online_note_map WHERE local_id=?",(note_id,)).fetchone()
        self.conn.execute("DELETE FROM notes WHERE id=?", (note_id,))
        self._queue_online_event("note", {"id": str(note_id),"cloud_id":mapped["cloud_id"] if mapped else None,"deleted": True})
        self.conn.commit()

    def last_exam(self, subject):
        row=self.conn.execute("SELECT * FROM exams WHERE subject=? ORDER BY id DESC LIMIT 1",(subject,)).fetchone()
        return dict(row) if row else None

    def exam_history(self, subject):
        rows = self.conn.execute("SELECT * FROM exams WHERE subject=? ORDER BY id DESC", (subject,)).fetchall()
        return [dict(row) for row in rows]

    def exam_by_id(self, exam_id):
        row = self.conn.execute("SELECT * FROM exams WHERE id=?", (int(exam_id),)).fetchone()
        return dict(row) if row else None

    def save_exam(self, subject, correct, total, grade, results, finished_at):
        import json
        cursor=self.conn.execute("INSERT INTO exams(subject,correct,total,grade,results,finished_at) VALUES(?,?,?,?,?,?)",(subject,correct,total,grade,json.dumps(results,ensure_ascii=False),finished_at))
        self._queue_online_event("exam", {"local_id": cursor.lastrowid, "subject": subject, "correct": int(correct),
            "total": int(total), "grade": int(grade), "results": results, "finished_at": finished_at})
        self.conn.commit()
        return cursor.lastrowid
