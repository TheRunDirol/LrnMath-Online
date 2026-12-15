"""One question view over bundled content and the account's synced SQLite snapshot."""
import hashlib
import json
import logging
import sqlite3
from datetime import datetime, timezone

from core.lesson_ids import stable_id
from core.youtube import youtube_video_id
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
            CREATE TABLE IF NOT EXISTS desktop_catalog_flashcards (
                id TEXT PRIMARY KEY, subject_id TEXT NOT NULL, topic_id TEXT NOT NULL,
                version TEXT NOT NULL, snapshot TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS desktop_catalog_flashcards_topic
                ON desktop_catalog_flashcards(subject_id,topic_id);
            CREATE TABLE IF NOT EXISTS desktop_catalog_videos (
                id TEXT PRIMARY KEY, subject_id TEXT NOT NULL, topic_id TEXT NOT NULL,
                version TEXT NOT NULL, snapshot TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS desktop_catalog_videos_topic
                ON desktop_catalog_videos(subject_id,topic_id);
            CREATE TABLE IF NOT EXISTS flashcard_reviews (
                event_id TEXT PRIMARY KEY, card_id TEXT NOT NULL, result TEXT NOT NULL,
                reviewed_at TEXT NOT NULL, received_at TEXT, synced INTEGER NOT NULL DEFAULT 0);
            CREATE INDEX IF NOT EXISTS flashcard_reviews_card
                ON flashcard_reviews(card_id,reviewed_at);
            CREATE TABLE IF NOT EXISTS desktop_catalog_meta (
                key TEXT PRIMARY KEY, value TEXT NOT NULL);
        """)
        review_columns={row[1] for row in self.conn.execute("PRAGMA table_info(flashcard_reviews)")}
        if "received_at" not in review_columns:
            self.conn.execute("ALTER TABLE flashcard_reviews ADD COLUMN received_at TEXT")
        self.conn.commit()

    @staticmethod
    def _utc_timestamp(value):
        if not value:
            return ""
        try:
            parsed=datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            return ""
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            parsed=parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).isoformat()

    @staticmethod
    def _encoded(row):
        payload=json.dumps(row,ensure_ascii=False,sort_keys=True,separators=(",",":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest(),payload

    def apply(self, payload):
        questions=payload.get("questions") if isinstance(payload,dict) else None
        exams=payload.get("exams") if isinstance(payload,dict) else None
        flashcards_present=isinstance(payload,dict) and "flashcards" in payload
        flashcards=payload.get("flashcards",[]) if isinstance(payload,dict) else None
        videos=payload.get("videos",[]) if isinstance(payload,dict) else None
        if not isinstance(questions,list) or not isinstance(exams,list) or not isinstance(flashcards,list) or not isinstance(videos,list):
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
        card_rows={}
        invalid_cards=0
        for row in flashcards:
            if (not isinstance(row,dict) or not isinstance(row.get("id"),str) or not row["id"].strip()
                    or not isinstance(row.get("front"),str) or not row["front"].strip()
                    or not isinstance(row.get("back"),str) or not row["back"].strip()):
                invalid_cards+=1
                continue
            if row["id"] in card_rows:raise ValueError("Сервер вернул повторяющийся ID карточки")
            if (row.get("subject_id"),row.get("topic_id")) in allowed:
                card_rows[row["id"]]=row
            else:invalid_cards+=1
        video_rows={}
        for row in videos:
            if not isinstance(row,dict) or not isinstance(row.get("id"),str):
                raise ValueError("В каталоге есть видео без ID")
            if row["id"] in video_rows:raise ValueError("Сервер вернул повторяющийся ID видео")
            if (row.get("subject_id"),row.get("topic_id")) in allowed and youtube_video_id(row.get("url")):
                video_rows[row["id"]]=row
        previous=dict(self.conn.execute("SELECT id,version FROM desktop_catalog_questions"))
        versions={row["id"]:self._encoded(row)[0] for row in accepted.values()}
        created=sum(qid not in previous for qid in accepted)
        updated=sum(qid in previous and previous[qid]!=version for qid,version in versions.items())
        archived=len(previous.keys()-accepted.keys())
        previous_cards={row[0]:row[1] for row in self.conn.execute("SELECT id,version FROM desktop_catalog_flashcards")}
        card_versions={card_id:self._encoded(row)[0] for card_id,row in card_rows.items()}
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
            for row in card_rows.values():
                version,encoded=self._encoded(row)
                self.conn.execute("INSERT INTO desktop_catalog_flashcards(id,subject_id,topic_id,version,snapshot) VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET subject_id=excluded.subject_id,topic_id=excluded.topic_id,version=excluded.version,snapshot=excluded.snapshot WHERE version<>excluded.version",
                    (row["id"],row["subject_id"],row["topic_id"],version,encoded))
            existing={row[0] for row in self.conn.execute("SELECT id FROM desktop_catalog_flashcards")}
            if flashcards_present and not invalid_cards:
                self.conn.executemany("DELETE FROM desktop_catalog_flashcards WHERE id=?",((card_id,) for card_id in existing-set(card_rows)))
            for row in video_rows.values():
                version,encoded=self._encoded(row)
                self.conn.execute("INSERT INTO desktop_catalog_videos(id,subject_id,topic_id,version,snapshot) VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET subject_id=excluded.subject_id,topic_id=excluded.topic_id,version=excluded.version,snapshot=excluded.snapshot WHERE version<>excluded.version",
                    (row["id"],row["subject_id"],row["topic_id"],version,encoded))
            existing={row[0] for row in self.conn.execute("SELECT id FROM desktop_catalog_videos")}
            self.conn.executemany("DELETE FROM desktop_catalog_videos WHERE id=?",((video_id,) for video_id in existing-set(video_rows)))
            rows=[tuple(row) for row in self.conn.execute("SELECT id,version FROM desktop_catalog_questions ORDER BY id")]
            exams=[tuple(row) for row in self.conn.execute("SELECT id,version FROM desktop_catalog_exams ORDER BY id")]
            cards=[tuple(row) for row in self.conn.execute("SELECT id,version FROM desktop_catalog_flashcards ORDER BY id")]
            videos=[tuple(row) for row in self.conn.execute("SELECT id,version FROM desktop_catalog_videos ORDER BY id")]
            version=hashlib.sha256(json.dumps([rows,exams,cards,videos],sort_keys=True).encode("utf-8")).hexdigest()
            self.conn.execute("INSERT INTO desktop_catalog_meta(key,value) VALUES('version',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(version,))
        for reason,count in sorted(skipped.items()):
            log.info("catalog_question_skipped reason=%s count=%s",reason,count)
        if invalid_cards:log.warning("catalog_flashcards_skipped count=%s; previous_snapshot_retained=true",invalid_cards)
        if not flashcards_present:log.info("catalog_flashcards_legacy_response previous_snapshot_retained=true")
        log.info("catalog_sync_result source=desktop_api received=%s created=%s updated=%s archived=%s saved=%s exams=%s",
            len(questions),created,updated,archived,len(accepted),len(exam_rows))
        return {"questions":len(accepted),"exams":len(exam_rows),"flashcards":len(card_rows),"videos":len(video_rows),"version":version,
                "received":len(questions),"created":created,"updated":updated,"archived":archived,
                "skipped":skipped}

    def questions_for_topic(self,subject,topic):
        from core.content_language import translated
        try:
            selected=json.loads(self.conn.execute("SELECT value FROM settings WHERE key='ui_preferences'").fetchone()[0]).get("language","ru")
        except (TypeError,ValueError,IndexError,AttributeError,sqlite3.Error):
            selected="ru"
        merged={q.id:q for q in bundled_questions_for_topic(subject,topic)}
        rows=self.conn.execute("SELECT snapshot FROM desktop_catalog_questions WHERE subject_id=? AND topic_id=?",
            (stable_id(subject),stable_id(topic)))
        for (encoded,) in rows:
            row=json.loads(encoded)
            row=translated(row,row.get("translations"),selected,("prompt","explanation","hint"))
            options=tuple(row.get("options") or ())
            option_ids={str(option["text"]):str(option["id"]) for option in options}
            labels=(row.get("translations") or {}).get(selected,{}).get("options")
            if isinstance(labels,list) and len(labels)==len(options):
                options=tuple({**option,"text":labels[index] or option["text"]} for index,option in enumerate(options))
            kind=row["answer_type"];key=row.get("answer_key")
            if kind=="choice":expected=option_ids.get(str(key),str(key))
            elif kind=="multi_choice":expected="|".join(option_ids.get(str(value),str(value)) for value in key or [])
            else:expected=key
            merged[row["id"]]=Question(id=row["id"],subject=subject,topic=topic,
                prompt=row["prompt"],answer_type=kind,expected_answer=expected,
                explanation=row.get("explanation") or "",difficulty=row.get("difficulty") or "medium",
                hint=row.get("hint") or "",options=options,image=row.get("image_path") or row.get("image_url"),
                materials=tuple(row.get("formulas") or ()),source="cloud",
                tolerance=float(str(row.get("validator") or "numeric:1e-6").partition(":")[2] or "1e-6") if kind=="numeric" else 1e-6,
                source_prompt=(json.loads(encoded).get("prompt") or row["prompt"]))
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

    def flashcards_for_topic(self,subject,topic):
        if not isinstance(subject,str) or not subject.strip() or not isinstance(topic,str) or not topic.strip():
            log.warning("catalog_flashcards_invalid_topic reason=missing_subject_or_topic")
            return []
        rows=self.conn.execute("SELECT snapshot,version FROM desktop_catalog_flashcards WHERE subject_id=? AND topic_id=? ORDER BY id",
            (stable_id(subject),stable_id(topic)))
        cards=[];invalid=0
        for snapshot,version in rows:
            try:card=json.loads(snapshot)
            except (TypeError,ValueError):invalid+=1;continue
            if not isinstance(card,dict) or not isinstance(card.get("id"),str) or not card["id"].strip():
                invalid+=1;continue
            cards.append(dict(card,version=version))
        if invalid:log.warning("catalog_flashcards_invalid_snapshot count=%s; valid_cards_kept=true",invalid)
        return cards

    def videos_for_topic(self,subject,topic):
        rows=self.conn.execute("SELECT snapshot FROM desktop_catalog_videos WHERE subject_id=? AND topic_id=? ORDER BY id",
            (stable_id(subject),stable_id(topic)))
        return sorted((json.loads(snapshot) for (snapshot,) in rows),key=lambda row:(row.get("position",0),row["id"]))

    def record_flashcard_review(self,card_id,result):
        import uuid
        event_id=str(uuid.uuid4());when=datetime.now(timezone.utc).isoformat()
        self.conn.execute("INSERT INTO flashcard_reviews(event_id,card_id,result,reviewed_at,received_at,synced) VALUES(?,?,?,?,NULL,0)",(event_id,card_id,result,when))
        self.conn.commit();return event_id

    def flashcard_review_state(self,card_ids):
        if not card_ids:return {}
        placeholders=",".join("?" for _ in card_ids)
        rows=self.conn.execute(f"SELECT card_id,result,reviewed_at FROM (SELECT card_id,result,reviewed_at,ROW_NUMBER() OVER(PARTITION BY card_id ORDER BY reviewed_at DESC,event_id DESC) AS rn FROM flashcard_reviews WHERE card_id IN ({placeholders})) WHERE rn=1",tuple(card_ids))
        return {row[0]:{"result":row[1],"reviewed_at":row[2]} for row in rows}

    def pending_flashcard_reviews(self,limit=100):
        return [dict(row) for row in self.conn.execute("SELECT event_id,card_id,result,reviewed_at FROM flashcard_reviews WHERE synced=0 ORDER BY reviewed_at,event_id LIMIT ?",(int(limit),))]

    def apply_flashcard_review_events(self,events,accepted=(),confirmed_events=()):
        accepted=set(accepted)
        with self.conn:
            for event in events:
                event_id=str(event.get("event_id") or "")
                if not event_id or event.get("result") not in {"known","repeat"}:continue
                reviewed_at=self._utc_timestamp(event.get("reviewed_at"))
                if not reviewed_at:continue
                received_at=self._utc_timestamp(event.get("received_at")) or None
                self.conn.execute("INSERT OR IGNORE INTO flashcard_reviews(event_id,card_id,result,reviewed_at,received_at,synced) VALUES(?,?,?,?,?,1)",
                    (event_id,str(event.get("card_id") or ""),event["result"],reviewed_at,received_at))
            confirmations={str(item.get("event_id")):item for item in confirmed_events
                          if isinstance(item,dict) and item.get("event_id")}
            for event_id,item in confirmations.items():
                received_at=self._utc_timestamp(item.get("received_at")) or None
                self.conn.execute("UPDATE flashcard_reviews SET synced=1,received_at=COALESCE(?,received_at) WHERE event_id=? AND card_id=? AND result=?",
                    (received_at,event_id,str(item.get("card_id") or ""),str(item.get("result") or "")))
            for event_id in accepted-set(confirmations):
                self.conn.execute("UPDATE flashcard_reviews SET synced=1 WHERE event_id=?",(event_id,))
