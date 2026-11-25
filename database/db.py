"""SQLite persistence; defaults to a per-user database unless a path is passed."""
import sqlite3
from pathlib import Path
from datetime import date
from PySide6.QtCore import QStandardPaths

class Database:
    def __init__(self, path=None):
        if path is None:
            base = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))
            base.mkdir(parents=True, exist_ok=True)
            path = base / "lrnmath.sqlite3"
        self.path = str(path)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.initialize()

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
            self.conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", (key, encoded))

    def delete_setting(self, key):
        with self.conn:
            self.conn.execute("DELETE FROM settings WHERE key=?", (key,))

    def seed_topics(self, subjects):
        self.conn.executemany("INSERT OR IGNORE INTO topics(subject,title) VALUES(?,?)", [(s["name"],t) for s in subjects for t in s["topics"]])
        self.conn.commit()

    def profile(self): return dict(self.conn.execute("SELECT * FROM profile WHERE id=1").fetchone())
    def update_profile(self, name, pet, mode):
        self.conn.execute("UPDATE profile SET name=?,pet=?,mode=? WHERE id=1", (name,pet,mode)); self.conn.commit()

    def update_pet(self, pet):
        self.conn.execute("UPDATE profile SET pet=? WHERE id=1", (pet,)); self.conn.commit()

    def award_xp(self, amount):
        amount = max(0, int(amount))
        with self.conn:
            self.conn.execute("UPDATE profile SET xp=xp+? WHERE id=1", (amount,))
        return self.profile()["xp"]

    def record_attempt(self, subject, topic, prompt, answer, expected, correct):
        self.conn.execute("INSERT INTO attempts(subject,topic,prompt,answer,expected,correct) VALUES(?,?,?,?,?,?)", (subject,topic,prompt,answer,expected,int(correct)))
        self.conn.execute("INSERT OR IGNORE INTO progress(subject,topic) VALUES(?,?)", (subject,topic))
        self.conn.execute("UPDATE progress SET attempts=attempts+1, correct=correct+? WHERE subject=? AND topic=?", (int(correct),subject,topic))
        # One small XP award per correct response, with attempt XP logged only once.
        if correct: self.conn.execute("UPDATE profile SET xp=xp+5 WHERE id=1")
        self._activity()
        self.conn.commit()

    def _activity(self):
        today = date.today().isoformat(); row = self.conn.execute("SELECT last_active,streak FROM profile WHERE id=1").fetchone()
        streak = row["streak"] if row["last_active"] == today else (row["streak"]+1 if row["last_active"] == date.today().fromordinal(date.today().toordinal()-1).isoformat() else 1)
        self.conn.execute("UPDATE profile SET last_active=?,streak=? WHERE id=1", (today,streak))

    def complete_topic(self, subject, topic):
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
            reward = self.conn.execute(
                "INSERT OR IGNORE INTO settings(key,value) VALUES(?, '1')", (reward_key,)
            )
            awarded = reward.rowcount == 1
            if awarded:
                self.conn.execute("UPDATE profile SET xp=xp+20 WHERE id=1")
        return {"completed": True, "xp_awarded": awarded}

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

    def summary(self):
        return {"attempts": self.conn.execute("SELECT COUNT(*) FROM attempts").fetchone()[0],
                "correct": self.conn.execute("SELECT COALESCE(SUM(correct),0) FROM attempts").fetchone()[0],
                "errors": self.conn.execute("SELECT COUNT(*) FROM attempts WHERE correct=0").fetchone()[0],
                "completed": self.conn.execute("SELECT COUNT(*) FROM progress WHERE completed=1").fetchone()[0],
                "weak": self.conn.execute("SELECT subject,topic,COUNT(*) errors FROM attempts WHERE correct=0 GROUP BY subject,topic ORDER BY errors DESC LIMIT 5").fetchall()}

    def save_note(self, note_id, subject, topic, title, body):
        if note_id: self.conn.execute("UPDATE notes SET subject=?,topic=?,title=?,body=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (subject,topic,title,body,note_id))
        else: self.conn.execute("INSERT INTO notes(subject,topic,title,body) VALUES(?,?,?,?)", (subject,topic,title,body))
        self.conn.commit()

    def notes(self, query=""):
        pattern=f"%{query}%"
        return self.conn.execute("SELECT * FROM notes WHERE title LIKE ? OR body LIKE ? ORDER BY updated_at DESC", (pattern,pattern)).fetchall()

    def delete_note(self, note_id):
        self.conn.execute("DELETE FROM notes WHERE id=?", (note_id,)); self.conn.commit()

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
        self.conn.commit()
        return cursor.lastrowid
