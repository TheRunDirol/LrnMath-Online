"""Optional Supabase/API client with a durable, local SQLite event outbox."""
import json
import os
from pathlib import Path
import sqlite3
import uuid
from datetime import datetime, timezone

import keyring
import requests
from core.lesson_ids import stable_id


class OnlineClient:
    SERVICE = "LrnMath Online"

    def __init__(self, database, api_base=None, supabase_url=None, anon_key=None):
        self.database = database
        self.api_base = (api_base or os.getenv("LRNMATH_API_URL", "http://127.0.0.1:5000/api/v1")).rstrip("/")
        self.supabase_url = (supabase_url or os.getenv("SUPABASE_URL", "")).rstrip("/")
        self.anon_key = anon_key or os.getenv("SUPABASE_PUBLISHABLE_KEY", "") or os.getenv("SUPABASE_ANON_KEY", "")
        self.website_url = (os.getenv("LRNMATH_WEBSITE_URL") or os.getenv("APP_BASE_URL") or "http://127.0.0.1:5000").rstrip("/")
        self.auth_configured = bool(self.supabase_url and self.anon_key)
        self.conn = database.conn
        self.conn.execute("""CREATE TABLE IF NOT EXISTS online_outbox (
            event_id TEXT PRIMARY KEY, event_type TEXT NOT NULL, payload TEXT NOT NULL,
            created_at TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
            last_error TEXT NOT NULL DEFAULT '', synced_at TEXT)""")
        self.conn.executescript("""CREATE TABLE IF NOT EXISTS online_sync_state(key TEXT PRIMARY KEY,value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS online_sync_applied(event_id TEXT PRIMARY KEY,applied_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS online_note_conflicts(id INTEGER PRIMARY KEY,remote_event_id TEXT NOT NULL UNIQUE,local_note_id INTEGER,title TEXT NOT NULL,body TEXT NOT NULL,received_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS online_note_map(cloud_id TEXT PRIMARY KEY,local_id INTEGER NOT NULL UNIQUE);
            CREATE TABLE IF NOT EXISTS online_lesson_progress(lesson_id TEXT PRIMARY KEY,completed_at TEXT NOT NULL,confirmed INTEGER NOT NULL DEFAULT 0,is_historical INTEGER NOT NULL DEFAULT 0);""")
        columns={row[1] for row in self.conn.execute("PRAGMA table_info(online_lesson_progress)")}
        if "confirmed" not in columns:self.conn.execute("ALTER TABLE online_lesson_progress ADD COLUMN confirmed INTEGER NOT NULL DEFAULT 0")
        install=self.conn.execute("SELECT value FROM online_sync_state WHERE key='install_id'").fetchone()
        self.install_id=install[0] if install else str(uuid.uuid4())
        self.conn.execute("INSERT OR REPLACE INTO online_sync_state(key,value) VALUES('install_id',?)",(self.install_id,))
        self.conn.commit()

    def sign_up(self, email, password):
        return self._auth_request("signup", {"email": email, "password": password})

    def sign_in(self, email, password):
        result = self._auth_request("token?grant_type=password", {"email": email, "password": password})
        self._save_session(result)
        return result

    def reset_password(self,email):
        if not self.auth_configured:raise RuntimeError("Онлайн-вход временно недоступен. Проверьте настройки LrnMath Online.")
        response=requests.post(self.supabase_url+"/auth/v1/recover",params={"redirect_to":self.website_url+"/reset-password"},
            json={"email":email},headers=self._supabase_headers(),timeout=15)
        response.raise_for_status()
        return response

    def api_request(self,method,path,payload=None):
        token=self.access_token()
        if not token:raise RuntimeError("Сначала войдите в LrnMath Online")
        response=requests.request(method,self.api_base+path,json=payload,
            headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"},timeout=20)
        if response.status_code>=400:
            try:message=response.json().get("error") or response.json().get("msg")
            except (ValueError,AttributeError):message=None
            raise RuntimeError(message or f"Сервер вернул HTTP {response.status_code}")
        return None if response.status_code==204 else response.json()

    def get_profile(self):
        profile=self.api_request("GET","/me")
        self.database.cache_online_profile(profile)
        return profile

    def update_profile(self,username,avatar_url=None):
        profile=self.api_request("PATCH","/me",{"username":username,"avatar_url":avatar_url})
        self.database.cache_online_profile(profile)
        return profile

    def sign_out(self):
        try:
            token = self.access_token()
            if token and self.auth_configured:
                requests.post(self.supabase_url + "/auth/v1/logout",
                    headers=self._supabase_headers(token), timeout=12)
        finally:
            try:keyring.delete_password(self.SERVICE, "session")
            except keyring.errors.PasswordDeleteError:pass

    def _auth_request(self, route, payload):
        if not self.supabase_url or not self.anon_key:
            raise RuntimeError("Укажите SUPABASE_URL и SUPABASE_PUBLISHABLE_KEY в окружении")
        response = requests.post(self.supabase_url + "/auth/v1/" + route,
            json=payload, headers=self._supabase_headers(), timeout=15)
        response.raise_for_status()
        return response.json()

    def _supabase_headers(self, token=None):
        headers = {"apikey": self.anon_key, "Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        return headers

    def _save_session(self, data):
        session = {name: data[name] for name in ("access_token", "refresh_token", "expires_at", "expires_in", "token_type") if name in data}
        keyring.set_password(self.SERVICE, "session", json.dumps(session))

    def access_token(self):
        raw = keyring.get_password(self.SERVICE, "session")
        if not raw:
            return None
        session = json.loads(raw)
        if session.get("expires_at", 0) > datetime.now(timezone.utc).timestamp() + 60:
            return session.get("access_token")
        refreshed = requests.post(self.supabase_url + "/auth/v1/token?grant_type=refresh_token",
            json={"refresh_token": session.get("refresh_token")},
            headers=self._supabase_headers(), timeout=15)
        refreshed.raise_for_status()
        data = refreshed.json()
        self._save_session(data)
        return data.get("access_token")

    def has_session(self):
        return bool(keyring.get_password(self.SERVICE, "session"))

    def link_consent_key(self):
        profile=self.database.get_json_setting("online:profile",{}) or {}
        user_id=profile.get("id") if isinstance(profile,dict) else None
        return f"online:link_consent:{user_id}" if user_id else None

    def link_consent_granted(self):
        key=self.link_consent_key()
        return bool(key and self.database.get_json_setting(key,False))

    def grant_link_consent(self,granted=True):
        key=self.link_consent_key()
        if not key:raise RuntimeError("Профиль аккаунта ещё не загружен")
        self.database.set_json_setting(key,bool(granted))

    def queue_event(self, event_type, payload, event_id=None):
        event_id = event_id or str(uuid.uuid4())
        self.conn.execute("INSERT OR IGNORE INTO online_outbox(event_id,event_type,payload,created_at) VALUES(?,?,?,?)",
            (event_id, event_type, json.dumps(payload, ensure_ascii=False), datetime.now(timezone.utc).isoformat()))
        self.conn.commit()
        return event_id

    def sync(self):
        token = self.access_token()
        if not token:
            return {"synced": 0, "pending": self.pending_count(), "status": "signed_out"}
        if not self.link_consent_granted():
            return {"synced":0,"pending":self.pending_count(),"status":"consent_required"}
        # Preserve local transaction order when several events share a timestamp.
        # In particular, a topic reset must arrive after that topic's queued work.
        rows = self.conn.execute("SELECT * FROM online_outbox WHERE synced_at IS NULL ORDER BY rowid LIMIT 100").fetchall()
        if rows:
            events=[]
            for row in rows:
                payload=json.loads(row["payload"])
                if row["event_type"]=="note":payload["device_id"]=self.install_id
                events.append({"id":row["event_id"],"type":row["event_type"],"payload":payload,"created_at":row["created_at"]})
            try:
                response = requests.post(self.api_base + "/sync/push", json={"events": events},
                    headers={"Authorization": "Bearer " + token}, timeout=20)
                response.raise_for_status()
                acknowledgement=response.json()
                accepted = set(acknowledgement.get("applied", []))
                now = datetime.now(timezone.utc).isoformat()
                for mapping in acknowledgement.get("note_mappings", []):
                    try:
                        self.conn.execute("INSERT OR REPLACE INTO online_note_map(cloud_id,local_id) VALUES(?,?)",
                            (str(mapping["cloud_id"]),int(mapping["local_id"])))
                    except (KeyError,TypeError,ValueError,sqlite3.IntegrityError):
                        continue
                for row in rows:
                    receipt=acknowledgement.get("receipts",{}).get(row["event_id"],{})
                    payload=receipt.get("payload") or {}
                    if receipt.get("type")=="attempt" and payload.get("verification")=="server_checked" and payload.get("local_attempt_id"):
                        self.conn.execute("UPDATE attempts SET correct=? WHERE id=?",
                            (int(bool(payload.get("is_correct"))),int(payload["local_attempt_id"])))
                    elif receipt.get("type")=="exam" and payload.get("local_id") and payload.get("verification") in {"server_checked","partially_or_fully_unverified"}:
                        self.conn.execute("UPDATE exams SET correct=?,total=?,grade=?,results=? WHERE id=?",
                            (int(payload.get("correct",0)),int(payload.get("total",0)),int(payload.get("grade",0)),
                             json.dumps(payload.get("results",[]),ensure_ascii=False),int(payload["local_id"])))
                    elif receipt.get("type")=="lesson_complete" and payload.get("lesson_id"):
                        self.conn.execute("UPDATE online_lesson_progress SET confirmed=? WHERE lesson_id=?",
                            (1 if payload.get("completed") is True else -1,payload["lesson_id"]))
                if "xp" in acknowledgement:
                    self.conn.execute("UPDATE profile SET xp=? WHERE id=1",(max(0,int(acknowledgement["xp"])),))
                self.conn.executemany("UPDATE online_outbox SET synced_at=?,last_error='' WHERE event_id=?",
                    [(now, row["event_id"]) for row in rows if row["event_id"] in accepted])
                # The server returns our own activity events in the next pull.
                # Mark acknowledged IDs now so they are not replayed as remote edits.
                self.conn.executemany("INSERT OR IGNORE INTO online_sync_applied(event_id,applied_at) VALUES(?,?)",
                    [(row["event_id"], now) for row in rows if row["event_id"] in accepted])
                self.conn.commit()
            except (requests.RequestException, ValueError) as error:
                self.conn.executemany("UPDATE online_outbox SET attempts=attempts+1,last_error=? WHERE event_id=?",
                    [(str(error)[:500], row["event_id"]) for row in rows])
                self.conn.commit()
                return {"synced": 0, "pending": self.pending_count(), "status": "offline"}
        cursor = self.conn.execute("SELECT value FROM online_sync_state WHERE key='activity_cursor'").fetchone()
        cursor_value = int(cursor[0]) if cursor else 0
        response = requests.get(self.api_base + "/sync/pull", params={"after": cursor_value}, headers={"Authorization": "Bearer " + token}, timeout=20)
        response.raise_for_status()
        cloud = response.json()
        self._apply_cloud_changes(cloud)
        return {"synced": len(rows), "pending": self.pending_count(), "status": "online", "cloud": cloud}

    def _apply_cloud_changes(self, cloud):
        cursor = int(cloud.get("next_cursor", 0))
        subjects = {}
        topics = {}
        catalog = Path(__file__).resolve().parents[1] / "data" / "subjects.json"
        try:
            for item in json.loads(catalog.read_text(encoding="utf-8")):
                subjects[stable_id(item["name"])] = item["name"]
                topics.update({stable_id(name): name for name in item["topics"]})
        except (OSError, ValueError, KeyError):
            pass
        with self.conn:
            if isinstance(cloud.get("profile"),dict):
                self.database.cache_online_profile(cloud["profile"])
            for row in cloud.get("progress", []):
                subject = subjects.get(row["subject_id"], row["subject_id"])
                topic = topics.get(row["topic_id"], row["topic_id"])
                self.conn.execute("INSERT OR IGNORE INTO progress(subject,topic) VALUES(?,?)", (subject, topic))
                local = self.conn.execute("SELECT completed FROM progress WHERE subject=? AND topic=?", (subject, topic)).fetchone()
                if not local or row.get("completed") or not local["completed"]:
                    self.conn.execute("UPDATE progress SET completed=MAX(completed,?) WHERE subject=? AND topic=?",
                        (int(bool(row.get("completed"))), subject, topic))
            cloud_xp=max(0,int(cloud.get("xp",0)))
            self.conn.execute("UPDATE profile SET xp=? WHERE id=1", (cloud_xp,))
            for lesson in cloud.get("lessons",[]):
                if lesson.get("lesson_id") and lesson.get("completed_at"):
                    self.conn.execute("INSERT OR REPLACE INTO online_lesson_progress(lesson_id,completed_at,confirmed,is_historical) VALUES(?,?,1,?)",
                        (lesson["lesson_id"],lesson["completed_at"],int(bool(lesson.get("is_historical")))))
            for event in cloud.get("activities", []):
                event_id = event.get("id")
                if not event_id or self.conn.execute("SELECT 1 FROM online_sync_applied WHERE event_id=?", (event_id,)).fetchone():
                    continue
                payload = event.get("payload") or {}
                kind = event.get("type")
                if kind == "profile":
                    self.conn.execute("UPDATE profile SET name=COALESCE(NULLIF(?,''),name) WHERE id=1", (payload.get("username", ""),))
                    if payload.get("mode"):
                        self.conn.execute("UPDATE profile SET mode=? WHERE id=1",(str(payload["mode"])[:80],))
                    if "avatar_url" in payload:
                        self.conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('online:avatar_url',?)",
                            (json.dumps(payload.get("avatar_url"),ensure_ascii=False),))
                    if payload.get("pet"):
                        self.conn.execute("UPDATE profile SET pet=? WHERE id=1",(payload["pet"],))
                elif kind == "settings":
                    if payload.get("pet"):
                        self.conn.execute("UPDATE profile SET pet=? WHERE id=1", (payload["pet"],))
                    if isinstance(payload.get("preferences"), dict):
                        pending=self.conn.execute("SELECT 1 FROM online_outbox WHERE synced_at IS NULL AND event_type='settings' LIMIT 1").fetchone()
                        if pending:
                            self.conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",("online:preferences_conflict",json.dumps(payload["preferences"],ensure_ascii=False)))
                        else:
                            from core.preferences import normalize_preferences
                            current=self.conn.execute("SELECT value FROM settings WHERE key='ui_preferences'").fetchone()
                            local=json.loads(current[0]) if current else {}
                            merged=normalize_preferences({**local,**payload["preferences"]})
                            self.conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('ui_preferences',?)",(json.dumps(merged,ensure_ascii=False),))
                    if payload.get("pet_name"):
                        self.conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", ("online:pet_name", json.dumps(payload["pet_name"],ensure_ascii=False)))
                    if isinstance(payload.get("pet_state"), dict):
                        self.conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", ("online:pet_state", json.dumps(payload["pet_state"],ensure_ascii=False)))
                elif kind == "attempt" and {"subject", "topic", "prompt", "answer"}.issubset(payload):
                    self.conn.execute("INSERT INTO attempts(subject,topic,prompt,answer,expected,correct) VALUES(?,?,?,?,?,?)",
                        (payload["subject"], payload["topic"], payload["prompt"], payload["answer"], payload.get("expected", ""), int(bool(payload.get("is_correct")))))
                    self.conn.execute("INSERT OR IGNORE INTO progress(subject,topic) VALUES(?,?)",(payload["subject"],payload["topic"]))
                    self.conn.execute("UPDATE progress SET attempts=attempts+1,correct=correct+? WHERE subject=? AND topic=?",
                        (int(bool(payload.get("is_correct"))),payload["subject"],payload["topic"]))
                elif kind == "topic_reset":
                    subject=subjects.get(stable_id(payload.get("subject_id","")),payload.get("subject_id","")) if payload.get("subject_id") else ""
                    topic=topics.get(stable_id(payload.get("topic_id","")),payload.get("topic_id","")) if payload.get("topic_id") else ""
                    self.conn.execute("DELETE FROM progress WHERE subject=? AND topic=?",(subject,topic))
                    self.conn.execute("DELETE FROM attempts WHERE subject=? AND topic=?",(subject,topic))
                    lesson_ids=payload.get("lesson_ids")
                    if not isinstance(lesson_ids,list):
                        lesson_ids=[f"{stable_id(subject)}.{stable_id(topic)}"] if subject and topic else []
                    lesson_ids=[str(value)[:160] for value in lesson_ids if isinstance(value,str) and value]
                    if lesson_ids:
                        placeholders=",".join("?" for _ in lesson_ids)
                        self.conn.execute(f"DELETE FROM online_lesson_progress WHERE lesson_id IN ({placeholders})",lesson_ids)
                elif kind == "lesson_complete" and payload.get("completed") is True and payload.get("lesson_id"):
                    self.conn.execute("INSERT OR REPLACE INTO online_lesson_progress(lesson_id,completed_at,confirmed,is_historical) VALUES(?,?,1,?)",
                        (payload["lesson_id"],payload.get("completed_at",event.get("occurred_at",datetime.now(timezone.utc).isoformat())),int(bool(payload.get("is_historical")))))
                elif kind == "exam":
                    finished=payload.get("finished_at") or event.get("occurred_at",datetime.now(timezone.utc).isoformat())
                    total=payload.get("total",payload.get("total_questions",0));correct=payload.get("correct",payload.get("correct_answers",0))
                    grade=payload.get("grade",payload.get("score",0));subject=payload.get("subject","")
                    duplicate = self.conn.execute("SELECT 1 FROM exams WHERE finished_at=? AND subject=? AND total=?",
                        (finished,subject,total)).fetchone()
                    if not duplicate:
                        self.conn.execute("INSERT INTO exams(subject,correct,total,grade,results,finished_at) VALUES(?,?,?,?,?,?)",
                            (subject,correct,total,grade,json.dumps(payload.get("results",payload.get("details",[])),ensure_ascii=False),finished))
                elif kind == "note":
                    cloud_id=str(payload.get("id", ""))
                    mapped=self.conn.execute("SELECT local_id FROM online_note_map WHERE cloud_id=?",(cloud_id,)).fetchone()
                    local=self.conn.execute("SELECT id,updated_at FROM notes WHERE id=?", (mapped["local_id"],)).fetchone() if mapped else None
                    if payload.get("deleted"):
                        if local:
                            pending=self.conn.execute("SELECT 1 FROM online_outbox WHERE synced_at IS NULL AND event_type='note' AND json_extract(payload,'$.id')=? LIMIT 1",(str(local["id"]),)).fetchone()
                            if pending:
                                self.conn.execute("INSERT OR IGNORE INTO online_note_conflicts(remote_event_id,local_note_id,title,body,received_at) VALUES(?,?,?,?,?)",
                                    (event_id,local["id"],"[Заметка удалена в облаке]","Удалённая версия сохранена как конфликт; локальная заметка оставлена без изменений.",event.get("occurred_at",datetime.now(timezone.utc).isoformat())))
                            else:
                                self.conn.execute("DELETE FROM notes WHERE id=?", (local["id"],))
                                self.conn.execute("DELETE FROM online_note_map WHERE cloud_id=?",(cloud_id,))
                    elif payload.get("title") and payload.get("content") is not None:
                        pending=self.conn.execute("SELECT 1 FROM online_outbox WHERE synced_at IS NULL AND event_type='note' AND json_extract(payload,'$.id')=? LIMIT 1",(str(local["id"]),)).fetchone() if local else None
                        if local and pending:
                            self.conn.execute("INSERT OR IGNORE INTO online_note_conflicts(remote_event_id,local_note_id,title,body,received_at) VALUES(?,?,?,?,?)",
                                (event_id, local["id"], payload["title"], payload["content"], event.get("occurred_at", datetime.now(timezone.utc).isoformat())))
                        elif local:
                            self.conn.execute("UPDATE notes SET subject=?,topic=?,title=?,body=?,updated_at=? WHERE id=?",
                                (payload.get("subject"),payload.get("topic"),payload["title"],payload["content"],event.get("occurred_at",datetime.now(timezone.utc).isoformat()),local["id"]))
                        else:
                            client_id=str(payload.get("client_id", ""));parts=client_id.split(":")
                            local_id=int(parts[2]) if len(parts)==3 and parts[0]=="desktop" and parts[1]==self.install_id and parts[2].isdigit() else None
                            if local_id and self.conn.execute("SELECT 1 FROM notes WHERE id=?",(local_id,)).fetchone():
                                self.conn.execute("UPDATE notes SET title=?,body=?,updated_at=? WHERE id=?",(payload["title"],payload["content"],event.get("occurred_at",datetime.now(timezone.utc).isoformat()),local_id))
                            else:
                                self.conn.execute("INSERT INTO notes(subject,topic,title,body) VALUES(?,?,?,?)",
                                    (payload.get("subject"), payload.get("topic"), payload["title"], payload["content"]))
                                local_id=self.conn.execute("SELECT last_insert_rowid()").fetchone()[0]
                            self.conn.execute("INSERT OR REPLACE INTO online_note_map(cloud_id,local_id) VALUES(?,?)",(cloud_id,local_id))
                elif kind == "mistake":
                    stored=self.conn.execute("SELECT value FROM settings WHERE key='assessment_mistakes_v1'").fetchone()
                    mistakes=json.loads(stored[0]) if stored else []
                    mistake_id=str(payload.get("id",event_id));item=next((x for x in mistakes if str(x.get("mistake_id"))==mistake_id),None)
                    if item is None:item={"mistake_id":mistake_id,"created_at":event.get("occurred_at"),"source_sessions":[],"times_missed":1,"question":{}}
                    item.update({"subject":payload.get("subject",item.get("subject","")),"topic":payload.get("topic",item.get("topic","")),
                        "status":payload.get("status","resolved" if payload.get("resolved") else "open"),"last_answer":payload.get("answer",item.get("last_answer","")),
                        "last_seen_at":payload.get("updated_at",event.get("occurred_at"))})
                    if payload.get("times_missed") is not None:item["times_missed"]=payload["times_missed"]
                    if payload.get("last_review_answer") is not None:item["last_review_answer"]=payload["last_review_answer"]
                    item["question"]={**(item.get("question") or {}),"prompt":payload.get("prompt",(item.get("question") or {}).get("prompt",""))}
                    if item not in mistakes:mistakes.append(item)
                    self.conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('assessment_mistakes_v1',?)",(json.dumps(mistakes,ensure_ascii=False),))
                elif kind == "achievement":
                    self.conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",
                        ("online:achievement:"+str(payload.get("achievement_id",event_id)),json.dumps(payload,ensure_ascii=False)))
                self.conn.execute("INSERT OR IGNORE INTO online_sync_applied(event_id,applied_at) VALUES(?,?)",
                    (event_id, datetime.now(timezone.utc).isoformat()))
            self.conn.execute("INSERT OR REPLACE INTO online_sync_state(key,value) VALUES('activity_cursor',?)", (str(cursor),))

    def pending_count(self):
        return self.conn.execute("SELECT count(*) FROM online_outbox WHERE synced_at IS NULL").fetchone()[0]

    def note_conflicts(self):
        return [dict(row) for row in self.conn.execute(
            "SELECT id,local_note_id,title,body,received_at FROM online_note_conflicts ORDER BY id DESC")]
