"""One question view over bundled content and the account's synced SQLite snapshot."""
import hashlib
import json
import logging

from core.lesson_ids import stable_id
from core.questions import Question, questions_for_topic as bundled_questions_for_topic

log = logging.getLogger("lrnmath.catalog")


class CatalogStore:
    def __init__(self, conn):
        self.conn = conn
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS desktop_catalog_questions (
                id TEXT PRIMARY KEY, subject_id TEXT NOT NULL, topic_id TEXT NOT NULL,
                version TEXT NOT NULL, snapshot TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS desktop_catalog_questions_topic
                ON desktop_catalog_questions(subject_id,topic_id);
            CREATE TABLE IF NOT EXISTS desktop_catalog_exams (
                id TEXT PRIMARY KEY, subject_id TEXT NOT NULL,
                version TEXT NOT NULL, snapshot TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS desktop_catalog_meta (
                key TEXT PRIMARY KEY, value TEXT NOT NULL);
        """)
        self.conn.commit()

    @staticmethod
    def _encoded(row):
        payload=json.dumps(row,ensure_ascii=False,sort_keys=True,separators=(",",":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest(),payload

    def apply(self, payload):
        questions=payload.get("questions") if isinstance(payload,dict) else None
        exams=payload.get("exams") if isinstance(payload,dict) else None
        if not isinstance(questions,list) or not isinstance(exams,list):
            raise ValueError("Сервер вернул неполный каталог Desktop")
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]
        subjects=json.loads((root/"data"/"subjects.json").read_text(encoding="utf-8"))
        allowed={(stable_id(s["name"]),stable_id(t)) for s in subjects for t in s["topics"]}
        local_ids={question.id for subject in subjects for topic in subject["topics"]
                   for question in bundled_questions_for_topic(subject["name"],topic)}
        accepted={}
        skipped={}
        seen=set()
        for row in questions:
            if not isinstance(row,dict) or not isinstance(row.get("id"),str):
                raise ValueError("В каталоге есть вопрос без ID")
            if row["id"] in seen:raise ValueError("Сервер вернул повторяющийся ID вопроса")
            seen.add(row["id"])
            pair=(row.get("subject_id"),row.get("topic_id"))
            reason=None
            if pair not in allowed:reason="unknown_subject_or_topic"
            elif row.get("answer_type") not in {"choice","multi_choice","numeric","short_text","matching","fill_blank"}:reason="unsupported_type"
            elif row["id"] in local_ids:reason="local_id_collision"
            if reason:
                skipped[reason]=skipped.get(reason,0)+1
                continue
            accepted[row["id"]]=row
        exam_rows={}
        for row in exams:
            if not isinstance(row,dict) or not isinstance(row.get("id"),str):
                raise ValueError("В каталоге есть экзамен без ID")
            if row["id"] in exam_rows:raise ValueError("Сервер вернул повторяющийся ID экзамена")
            if row.get("subject_id") in {sid for sid,_ in allowed}:exam_rows[row["id"]]=row
        previous=dict(self.conn.execute("SELECT id,version FROM desktop_catalog_questions"))
        versions={row["id"]:self._encoded(row)[0] for row in accepted.values()}
        created=sum(qid not in previous for qid in accepted)
        updated=sum(qid in previous and previous[qid]!=version for qid,version in versions.items())
        archived=len(previous.keys()-accepted.keys())
        with self.conn:
            for row in accepted.values():
                version,encoded=self._encoded(row)
                self.conn.execute("INSERT INTO desktop_catalog_questions(id,subject_id,topic_id,version,snapshot) VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET subject_id=excluded.subject_id,topic_id=excluded.topic_id,version=excluded.version,snapshot=excluded.snapshot WHERE version<>excluded.version",
                    (row["id"],row["subject_id"],row["topic_id"],version,encoded))
            existing={row[0] for row in self.conn.execute("SELECT id FROM desktop_catalog_questions")}
            self.conn.executemany("DELETE FROM desktop_catalog_questions WHERE id=?",((qid,) for qid in existing-set(accepted)))
            for row in exam_rows.values():
                version=row.get("version") or self._encoded(row)[0]
                _,encoded=self._encoded(row)
                self.conn.execute("INSERT INTO desktop_catalog_exams(id,subject_id,version,snapshot) VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET subject_id=excluded.subject_id,version=excluded.version,snapshot=excluded.snapshot WHERE version<>excluded.version",
                    (row["id"],row["subject_id"],version,encoded))
            existing={row[0] for row in self.conn.execute("SELECT id FROM desktop_catalog_exams")}
            self.conn.executemany("DELETE FROM desktop_catalog_exams WHERE id=?",((exam_id,) for exam_id in existing-set(exam_rows)))
            rows=[tuple(row) for row in self.conn.execute("SELECT id,version FROM desktop_catalog_questions ORDER BY id")]
            exams=[tuple(row) for row in self.conn.execute("SELECT id,version FROM desktop_catalog_exams ORDER BY id")]
            version=hashlib.sha256(json.dumps([rows,exams],sort_keys=True).encode("utf-8")).hexdigest()
            self.conn.execute("INSERT INTO desktop_catalog_meta(key,value) VALUES('version',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(version,))
        for reason,count in sorted(skipped.items()):
            log.info("catalog_question_skipped reason=%s count=%s",reason,count)
        log.info("catalog_sync_result source=desktop_api received=%s created=%s updated=%s archived=%s saved=%s exams=%s",
            len(questions),created,updated,archived,len(accepted),len(exam_rows))
        return {"questions":len(accepted),"exams":len(exam_rows),"version":version,
                "received":len(questions),"created":created,"updated":updated,"archived":archived,
                "skipped":skipped}

    def questions_for_topic(self,subject,topic):
        merged={q.id:q for q in bundled_questions_for_topic(subject,topic)}
        rows=self.conn.execute("SELECT snapshot FROM desktop_catalog_questions WHERE subject_id=? AND topic_id=?",
            (stable_id(subject),stable_id(topic)))
        for (encoded,) in rows:
            row=json.loads(encoded)
            options=tuple(row.get("options") or ())
            option_ids={str(option["text"]):str(option["id"]) for option in options}
            kind=row["answer_type"];key=row.get("answer_key")
            if kind=="choice":expected=option_ids.get(str(key),str(key))
            elif kind=="multi_choice":expected="|".join(option_ids.get(str(value),str(value)) for value in key or [])
            else:expected=key
            merged[row["id"]]=Question(id=row["id"],subject=subject,topic=topic,
                prompt=row["prompt"],answer_type=kind,expected_answer=expected,
                explanation=row.get("explanation") or "",difficulty=row.get("difficulty") or "medium",
                hint=row.get("hint") or "",options=options,image=row.get("image_path") or row.get("image_url"),
                materials=tuple(row.get("formulas") or ()),source="cloud",
                tolerance=float(str(row.get("validator") or "numeric:1e-6").partition(":")[2] or "1e-6") if kind=="numeric" else 1e-6)
        return list(merged.values())

    def questions_for_subject(self,subject):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]
        rows=json.loads((root/"data"/"subjects.json").read_text(encoding="utf-8"))
        item=next((row for row in rows if row["name"]==subject),None)
        return [question for topic in (item["topics"] if item else [])
                for question in self.questions_for_topic(subject,topic)]

    def exams_for_subject(self,subject):
        rows=self.conn.execute("SELECT snapshot,version FROM desktop_catalog_exams WHERE subject_id=? ORDER BY id",(stable_id(subject),))
        return [dict(json.loads(snapshot),version=version) for snapshot,version in rows]
