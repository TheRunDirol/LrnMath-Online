"""Optional Supabase/API client with a durable, local SQLite event outbox."""
import json
import os
import re
import sys
import base64
import binascii
from pathlib import Path
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from urllib.parse import urlsplit
import logging
import hashlib
import time

import keyring
import requests
from core.lesson_ids import stable_id
from core.local_profile import local_profile_name
from core.catalog import CatalogStore

_logger=logging.getLogger("lrnmath.online")


class OnlineNetworkError(RuntimeError):
    """A connection problem; keep the locally stored session intact."""


class OnlineSessionExpiredError(RuntimeError):
    """Supabase rejected the refresh token and a new login is required."""


class OnlineRequestCancelled(RuntimeError):
    """An in-flight sync worker was asked to stop during application shutdown."""


class OnlineAPIError(RuntimeError):
    def __init__(self, message, status_code=None, code=None, payload=None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.payload = payload


class OnlineClient:
    SERVICE = "LrnMath Online"
    DEFAULT_API_BASE = "https://lrn-math-ai-online.vercel.app/api/v1"
    DEFAULT_LOCAL_API_BASE = "http://127.0.0.1:5000/api/v1"
    DEFAULT_WEBSITE_URL = "https://lrn-math-ai-online.vercel.app"
    ROUTE_404_COOLDOWN_SECONDS = 300

    def __init__(self, database, api_base=None, supabase_url=None, anon_key=None):
        self.database = database
        profile_name = local_profile_name()
        self.session_service = f"{self.SERVICE} ({profile_name})" if profile_name else self.SERVICE
        self.supabase_url = (supabase_url or os.getenv("SUPABASE_URL", "")).rstrip("/")
        self.anon_key = anon_key or os.getenv("SUPABASE_PUBLISHABLE_KEY", "") or os.getenv("SUPABASE_ANON_KEY", "")
        self.website_url = (os.getenv("LRNMATH_WEBSITE_URL") or os.getenv("APP_BASE_URL") or self.DEFAULT_WEBSITE_URL).rstrip("/")
        configured_api=api_base or os.getenv("LRNMATH_API_URL")
        requested_environment=(os.getenv("LRNMATH_API_ENV") or "").strip().casefold()
        if configured_api:
            self.api_environment="custom"
            selected_api=configured_api
        else:
            default_environment=requested_environment or "production"
            if default_environment=="local":
                self.api_environment="local"
                selected_api=self.DEFAULT_LOCAL_API_BASE
            elif default_environment=="production":
                self.api_environment="production"
                selected_api=self.DEFAULT_API_BASE
            else:
                raise ValueError("LRNMATH_API_ENV должен быть local или production; для другого сервера задайте LRNMATH_API_URL")
        self.api_base=selected_api.rstrip("/")
        self._missing_route_until={}
        self._diagnostic("api_target_configuration",None,f"{self.api_environment}_selected")
        if getattr(sys, "frozen", False) and (not self.supabase_url or not self.anon_key):
            self._load_bundled_auth_config()
            if not self.supabase_url or not self.anon_key:
                self._load_public_auth_config()
        self.auth_configured = bool(self.supabase_url and self.anon_key)
        self._session_lock = threading.RLock()
        self._cancel_requests = threading.Event()
        self.conn = database.conn
        self.conn.execute("""CREATE TABLE IF NOT EXISTS online_outbox (
            event_id TEXT PRIMARY KEY, event_type TEXT NOT NULL, payload TEXT NOT NULL,
            created_at TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
            last_error TEXT NOT NULL DEFAULT '', synced_at TEXT)""")
        if "owner_user_id" not in {row[1] for row in self.conn.execute("PRAGMA table_info(online_outbox)")}:
            self.conn.execute("ALTER TABLE online_outbox ADD COLUMN owner_user_id TEXT")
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
        self.catalog=CatalogStore(self.conn)

    @staticmethod
    def _public_key(key):
        if not isinstance(key, str):
            return False
        if key.startswith("sb_publishable_"):
            return True
        try:
            payload = key.split(".")[1]
            claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
            return claims.get("role") == "anon"
        except (IndexError, ValueError, TypeError, binascii.Error):
            return False

    def _apply_public_auth_config(self, config):
        url, key = config.get("supabaseUrl", ""), config.get("supabasePublishableKey", "")
        parsed = urlsplit(url)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            return
        if not self._public_key(key):
            return
        if self.supabase_url and self.supabase_url.rstrip("/") != url.rstrip("/"):
            return
        self.supabase_url = self.supabase_url or url.rstrip("/")
        self.anon_key = self.anon_key or key

    def _load_bundled_auth_config(self):
        root = getattr(sys, "_MEIPASS", None)
        if not root:
            return
        try:
            path = Path(root) / "desktop-public-config.json"
            if path.is_file():
                self._apply_public_auth_config(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            _logger.warning("Bundled public sign-in configuration unavailable")

    def _load_public_auth_config(self):
        """Read the same public configuration used by the website."""
        target = urlsplit(self.website_url)
        if target.scheme != "https" or not target.hostname or target.username or target.password:
            return
        try:
            response = requests.get(self.website_url + "/config.js", timeout=(3, 5), allow_redirects=False)
            if response.status_code != 200 or len(response.content) > 16384:
                return
            match = re.fullmatch(r"\s*window\.LRNMATH_CONFIG\s*=\s*(\{.*\})\s*;?\s*", response.text, re.S)
            if not match:
                return
            config = json.loads(match.group(1))
            self._apply_public_auth_config(config)
        except (requests.RequestException, ValueError, TypeError):
            _logger.warning("Public sign-in configuration unavailable")

    def sign_up(self, email, password):
        return self._auth_request("signup", {"email": email, "password": password})

    def sign_in(self, email, password):
        result = self._auth_request("token?grant_type=password", {"email": email, "password": password})
        if not result.get("access_token") or not result.get("refresh_token"):
            raise OnlineAPIError("Supabase не вернул полноценную сессию. Попробуйте войти ещё раз.")
        self._save_session(result)
        return result

    def sign_in_with_oauth_code(self, code, verifier):
        """Exchange a one-use PKCE code without handling Google credentials locally."""
        result = self._auth_request("token?grant_type=pkce",
                                    {"auth_code": code, "code_verifier": verifier})
        if not result.get("access_token") or not result.get("refresh_token"):
            raise OnlineAPIError("Supabase не вернул полноценную сессию Google.")
        try:
            self._save_session(result)
        except Exception as error:
            error.oauth_stage = "session_storage"
            raise
        return result

    def reset_password(self,email):
        if not self.auth_configured:raise RuntimeError("Онлайн-вход временно недоступен. Проверьте настройки LrnMath Online.")
        return self._auth_request("recover",{"email":email.strip()})

    def verify_recovery_code(self,email,code):
        if not isinstance(code,str) or not code.isdigit() or len(code)!=6:
            raise ValueError("Введите шестизначный код из письма.")
        result=self._auth_request("verify",{"email":email.strip(),"token":code,"type":"recovery"})
        token=result.get("access_token") if isinstance(result,dict) else None
        if not token:raise OnlineAPIError("Не удалось подтвердить код. Запросите новый.")
        return token

    def update_recovered_password(self,token,password):
        if not isinstance(password,str) or len(password)<8:
            raise ValueError("Новый пароль должен содержать не менее 8 символов.")
        try:
            response=requests.put(self.supabase_url+"/auth/v1/user",json={"password":password},
                headers=self._supabase_headers(token),timeout=15)
        except requests.RequestException as error:
            raise OnlineNetworkError("Не удалось связаться с Supabase Auth. Попробуйте позже.") from error
        if response.status_code>=400:
            raise OnlineAPIError("Не удалось изменить пароль. Запросите новый код и повторите попытку.",
                                 response.status_code,self._response_code(response))
        return True

    def api_request(self,method,path,payload=None,params=None,headers=None):
        if self._cancel_requests.is_set():
            raise OnlineRequestCancelled("Синхронизация остановлена при закрытии приложения.")
        token=self.access_token()
        if not token:raise RuntimeError("Сначала войдите в LrnMath Online")
        route_key=(str(method).upper(),str(path).split("?",1)[0])
        missing_until=self._missing_route_until.get(route_key,0)
        if missing_until>time.monotonic():
            failure=OnlineAPIError(
                f"API-маршрут {route_key[1]} не найден (HTTP 404). Проверьте выбранное API-окружение или версию локального backend.",
                404,"route_not_found")
            failure.cache_hit=True
            failure.diagnostics={"stage":"api_request","http_status":404,"code":"route_not_found",
                                 "endpoint":self.api_base,"route":route_key[1],"cached":True}
            raise failure
        self._missing_route_until.pop(route_key,None)
        for attempt in range(2):
            if self._cancel_requests.is_set():
                raise OnlineRequestCancelled("Синхронизация остановлена при закрытии приложения.")
            try:
                response=requests.request(method,self.api_base+path,json=payload,params=params,
                    headers={"Authorization":"Bearer "+token,"Content-Type":"application/json",**(headers or {})},timeout=20)
            except requests.RequestException as error:
                if self._cancel_requests.is_set():
                    raise OnlineRequestCancelled("Синхронизация остановлена при закрытии приложения.") from error
                if path == "/desktop/catalog":
                    _logger.warning("catalog_sync_http method=%s endpoint=%s status=none reason=network_error page=%s",
                        str(method).upper(),route_key[1],
                        (params or {}).get("page",1))
                failure=OnlineNetworkError("Нет соединения с сервером LrnMath. Сессия сохранена; проверьте сеть и повторите попытку.")
                failure.diagnostics=self._diagnostic("api_request",None,"network_error",route=route_key[1])
                raise failure from error
            if self._cancel_requests.is_set():
                response.close()
                raise OnlineRequestCancelled("Синхронизация остановлена при закрытии приложения.")
            if path == "/desktop/catalog":
                _logger.info("catalog_sync_http method=%s endpoint=%s status=%s page=%s",
                    str(method).upper(),route_key[1],
                    response.status_code,(params or {}).get("page",1))
            if response.status_code == 401 and attempt == 0:
                self._diagnostic("api_request",response.status_code,self._response_code(response))
                old_token=token
                token=self.access_token(force_refresh=True)
                if not token or token == old_token:
                    raise OnlineAPIError("Сервер отклонил сессию. Войдите в аккаунт повторно.",401,"session_rejected")
                continue
            if response.status_code>=400:
                body={}
                try:
                    body=response.json()
                    message=body.get("error") or body.get("msg")
                    code=body.get("code")
                except (ValueError,AttributeError):message,code=None,None;body={}
                if response.status_code == 401:
                    message="Сервер отклонил сессию после её обновления. Проверьте настройки API или войдите повторно."
                if response.status_code==404:
                    code="route_not_found"
                    message=f"API-маршрут {route_key[1]} не найден (HTTP 404). Проверьте выбранное API-окружение или версию локального backend."
                    self._missing_route_until[route_key]=time.monotonic()+self.ROUTE_404_COOLDOWN_SECONDS
                elif response.status_code==401:
                    code=code or "authentication_required"
                elif response.status_code==403:
                    code=code or "authorization_denied"
                failure=OnlineAPIError(message or f"Сервер вернул HTTP {response.status_code}",
                                       response.status_code,code,payload=body if isinstance(body,dict) else None)
                failure.diagnostics=self._diagnostic("api_request_retry_after_refresh" if attempt else "api_request",response.status_code,code,route=route_key[1])
                raise failure
            break
        return None if response.status_code==204 else response.json()

    def cancel_pending_requests(self):
        """Stop issuing further sync requests; an active request has a 20 s timeout."""
        self._cancel_requests.set()

    def get_profile(self, cache=True):
        profile=self.api_request("GET","/me")
        self._assert_session_owner(profile)
        if cache:
            self._assert_local_owner(profile)
            self.database.cache_online_profile(profile)
        return profile

    def cached_avatar_path(self):
        profile=self.database.get_json_setting("online:profile",{}) or {}
        version=self.database.get_json_setting("online:avatar_version","")
        path=Path(self.database.path).with_suffix(".avatar.jpg")
        return path if version and version==profile.get("avatar_url") and path.is_file() else None

    def _refresh_avatar_cache(self):
        profile=self.database.get_json_setting("online:profile",{}) or {}
        reference=profile.get("avatar_url") or ""
        if not reference.startswith("storage:"):
            self.database.set_json_setting("online:avatar_version","")
            return
        if self.cached_avatar_path():return
        token=self.access_token()
        for attempt in range(2):
            try:
                response=requests.get(self.api_base+"/me/avatar",
                    headers={"Authorization":"Bearer "+token},timeout=15)
            except requests.RequestException as error:
                raise OnlineNetworkError("Не удалось загрузить фотографию профиля") from error
            if response.status_code==401 and attempt==0:
                token=self.access_token(force_refresh=True)
                continue
            if response.status_code!=200:
                raise OnlineAPIError("Не удалось загрузить фотографию профиля",response.status_code,"avatar_download_failed")
            if len(response.content)>2*1024*1024 or response.headers.get("Content-Type","").split(";",1)[0]!="image/jpeg":
                raise OnlineAPIError("Сервер вернул некорректную фотографию профиля")
            target=Path(self.database.path).with_suffix(".avatar.jpg")
            temp=target.with_suffix(".avatar.tmp")
            temp.write_bytes(response.content)
            temp.replace(target)
            self.database.set_json_setting("online:avatar_version",reference)
            return

    def update_profile(self,username):
        profile=self.api_request("PATCH","/me",{"username":username})
        self._assert_session_owner(profile)
        self._assert_local_owner(profile)
        self.database.cache_online_profile(profile)
        return profile

    def _assert_session_owner(self,profile):
        session_user=self.session_user_id()
        if session_user and str(profile.get("id")) != session_user:
            raise OnlineSessionExpiredError("Сервер вернул профиль другого аккаунта. Войдите заново, чтобы защитить локальные данные.")

    def _assert_local_owner(self,profile):
        owner=self.database.get_json_setting("online:active_user_id")
        if owner and str(profile.get("id"))!=str(owner):
            raise OnlineSessionExpiredError("Локальная база принадлежит другому аккаунту. Данные не загружены и не отправлены.")

    def sign_out(self):
        try:
            token = self.access_token()
            if token and self.auth_configured:
                requests.post(self.supabase_url + "/auth/v1/logout",
                    headers=self._supabase_headers(token), timeout=12)
        finally:
            self._clear_session()

    def _auth_request(self, route, payload):
        if not self.supabase_url or not self.anon_key:
            raise RuntimeError("Укажите SUPABASE_URL и SUPABASE_PUBLISHABLE_KEY в окружении")
        try:
            response = requests.post(self.supabase_url + "/auth/v1/" + route,
                json=payload, headers=self._supabase_headers(), timeout=15)
        except requests.RequestException as error:
            failure=OnlineNetworkError("Не удалось связаться с Supabase Auth. Проверьте подключение к интернету.")
            failure.diagnostics=self._diagnostic("supabase_"+route.split("?",1)[0],None,"network_error",target=self.supabase_url)
            raise failure from error
        if response.status_code >= 400:
            code=None
            try:
                body=response.json(); message=body.get("msg") or body.get("message") or body.get("error_description")
                code=body.get("error_code") or body.get("code") or body.get("error")
            except (ValueError,AttributeError):message=None
            if route.startswith("token?grant_type=password") and code=="invalid_credentials":
                message="Неверный email или пароль. Проверьте раскладку, пробелы и при необходимости восстановите пароль через код."
            failure=OnlineAPIError(message or "Supabase Auth отклонил запрос.",response.status_code,code)
            failure.diagnostics=self._diagnostic("supabase_"+route.split("?",1)[0],response.status_code,code,target=self.supabase_url)
            raise failure
        return response.json()

    @staticmethod
    def _response_code(response):
        try:
            body=response.json()
            code=body.get("error_code") or body.get("code")
            return str(code)[:80] if code is not None else None
        except (ValueError,AttributeError):return None

    def _diagnostic(self,stage,status,code,target=None,route=None):
        raw=target or self.api_base
        try:
            parsed=urlsplit(raw)
            address=f"{parsed.scheme}://{parsed.hostname or ''}"
            if parsed.port:address+=f":{parsed.port}"
            address+=parsed.path.rstrip("/")
        except (TypeError,ValueError):address="(invalid URL)"
        diagnostic={"stage":str(stage)[:80],"http_status":status,
                    "code":str(code)[:80] if code else None,"endpoint":address[:240]}
        if route:
            diagnostic["route"]=str(route).split("?",1)[0][:160]
        if stage=="api_target_configuration":
            _logger.info("api_environment_selected environment=%s endpoint=%s",code or "unknown",diagnostic["endpoint"])
            return diagnostic
        log_event="online_api_failure" if stage.startswith("api_request") else "online_auth_failure"
        _logger.warning("%s stage=%s status=%s code=%s endpoint=%s route=%s",
            log_event,diagnostic["stage"],status,diagnostic["code"] or "none",diagnostic["endpoint"],diagnostic.get("route","none"))
        return diagnostic

    def _supabase_headers(self, token=None):
        headers = {"apikey": self.anon_key, "Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        return headers

    def _save_session(self, data):
        access=data.get("access_token")
        if not access:raise OnlineAPIError("Supabase не вернул access token.")
        previous=self._read_session(required=False) or {}
        expiry=data.get("expires_at") or self._token_claim(access,"exp")
        if not expiry and data.get("expires_in"):
            expiry=datetime.now(timezone.utc).timestamp()+int(data["expires_in"])
        user=data.get("user") or {}
        user_id=user.get("id") or self._token_claim(access,"sub")
        if previous.get("user_id") and user_id and str(previous["user_id"]) != str(user_id) and not user.get("id"):
            raise OnlineSessionExpiredError("Обновлённая сессия относится к другому аккаунту. Выполните вход повторно.")
        session={"access_token":access,"refresh_token":data.get("refresh_token") or previous.get("refresh_token"),
                 "expires_at":float(expiry or 0),"user_id":str(user_id or ""),"token_type":data.get("token_type","bearer")}
        if not session["user_id"]:raise OnlineAPIError("Supabase не вернул идентификатор владельца сессии.")
        if not session["refresh_token"]:raise OnlineSessionExpiredError("В сессии отсутствует refresh token. Войдите в аккаунт повторно.")
        # Windows Credential Manager limits the size of each credential blob.
        # Store large JWT sessions in separate protected entries, publishing the
        # manifest last so an interrupted write cannot corrupt the old session.
        raw = json.dumps(session, ensure_ascii=True)
        with self._session_lock:
            old = keyring.get_password(self.session_service, "session")
            generation = uuid.uuid4().hex
            chunks = [raw[i:i + 800] for i in range(0, len(raw), 800)]
            written = []
            try:
                for index, chunk in enumerate(chunks):
                    name = f"session:{generation}:{index}"
                    keyring.set_password(self.session_service, name, chunk)
                    written.append(name)
                keyring.set_password(self.session_service, "session", json.dumps(
                    {"version": 2, "generation": generation, "count": len(chunks)}))
            except Exception:
                for name in written:
                    try: keyring.delete_password(self.session_service, name)
                    except keyring.errors.KeyringError: pass
                raise
            self._delete_session_chunks(old)

    def _delete_session_chunks(self, raw):
        try:
            manifest = json.loads(raw) if raw else {}
        except (ValueError, TypeError):
            return
        if not isinstance(manifest, dict) or manifest.get("version") != 2:
            return
        generation, count = manifest.get("generation"), manifest.get("count")
        if not isinstance(generation, str) or not re.fullmatch(r"[0-9a-f]{32}", generation):
            return
        if not isinstance(count, int) or not 0 < count <= 100:
            return
        for index in range(count):
            try: keyring.delete_password(self.session_service, f"session:{generation}:{index}")
            except keyring.errors.KeyringError: pass

    @staticmethod
    def _token_claim(token, name):
        try:
            part=token.split(".")[1]
            part += "=" * (-len(part) % 4)
            claims=json.loads(base64.urlsafe_b64decode(part.encode("ascii")))
            return claims.get(name)
        except (IndexError,ValueError,TypeError,UnicodeDecodeError,json.JSONDecodeError,binascii.Error):
            return None

    def _read_session(self,required=True):
        with self._session_lock:raw=keyring.get_password(self.session_service,"session")
        if not raw:return None
        try:session=json.loads(raw)
        except (TypeError,json.JSONDecodeError):
            self._clear_session()
            if required:raise OnlineSessionExpiredError("Локальная сессия повреждена. Войдите повторно.")
            return None
        if isinstance(session, dict) and session.get("version") == 2:
            generation, count = session.get("generation"), session.get("count")
            valid = (isinstance(generation, str) and re.fullmatch(r"[0-9a-f]{32}", generation)
                     and isinstance(count, int) and 0 < count <= 100)
            try:
                parts = [keyring.get_password(self.session_service, f"session:{generation}:{i}")
                         for i in range(count)] if valid else []
                session = json.loads("".join(parts)) if parts and all(parts) else None
            except (ValueError, TypeError):
                session = None
        if not isinstance(session,dict) or not session.get("access_token"):
            self._clear_session()
            if required:raise OnlineSessionExpiredError("Локальная сессия недействительна. Войдите повторно.")
            return None
        return session

    def _clear_session(self):
        with self._session_lock:
            raw = keyring.get_password(self.session_service, "session")
            try:keyring.delete_password(self.session_service,"session")
            except keyring.errors.PasswordDeleteError:pass
            self._delete_session_chunks(raw)

    def session_user_id(self):
        session=self._read_session(required=False)
        return str(session.get("user_id") or self._token_claim(session.get("access_token",""),"sub") or "") if session else ""

    def access_token(self,force_refresh=False):
        with self._session_lock:
            return self._access_token_locked(force_refresh)

    def _access_token_locked(self,force_refresh=False):
        if self._cancel_requests.is_set():
            raise OnlineRequestCancelled("Синхронизация остановлена при закрытии приложения.")
        session=self._read_session()
        if not session:return None
        access=session.get("access_token")
        expiry_values=[]
        for value in (session.get("expires_at"),self._token_claim(access,"exp")):
            try:
                if value is not None and float(value)>0:expiry_values.append(float(value))
            except (TypeError,ValueError):continue
        # The signed JWT exp is authoritative; use the earlier value if the
        # stored session metadata is stale or disagrees with the token itself.
        expiry=min(expiry_values) if expiry_values else 0
        if not force_refresh and expiry > datetime.now(timezone.utc).timestamp()+60:return access
        refresh_token=session.get("refresh_token")
        if not refresh_token:
            self._clear_session()
            raise OnlineSessionExpiredError("Сессия истекла и не содержит токен обновления. Войдите повторно.")
        try:
            response=requests.post(self.supabase_url+"/auth/v1/token?grant_type=refresh_token",
                json={"refresh_token":refresh_token},headers=self._supabase_headers(),timeout=15)
        except requests.RequestException as error:
            if self._cancel_requests.is_set():
                raise OnlineRequestCancelled("Синхронизация остановлена при закрытии приложения.") from error
            failure=OnlineNetworkError("Не удалось обновить сессию из-за ошибки сети. Сессия и локальные данные сохранены; повторите позже.")
            failure.diagnostics=self._diagnostic("supabase_refresh",None,"network_error",target=self.supabase_url)
            raise failure from error
        if self._cancel_requests.is_set():
            response.close()
            raise OnlineRequestCancelled("Синхронизация остановлена при закрытии приложения.")
        if response.status_code in (400,401,403):
            code=self._response_code(response)
            diagnostic=self._diagnostic("supabase_refresh",response.status_code,code,target=self.supabase_url)
            self._clear_session()
            failure=OnlineSessionExpiredError("Сессия Supabase истекла или refresh token недействителен. Войдите снова.")
            failure.diagnostics=diagnostic
            raise failure
        if response.status_code>=400:
            code=self._response_code(response)
            failure=OnlineAPIError("Supabase временно не смог обновить сессию. Повторите попытку позже.",response.status_code,code)
            failure.diagnostics=self._diagnostic("supabase_refresh",response.status_code,code,target=self.supabase_url)
            raise failure
        try:data=response.json()
        except ValueError as error:raise OnlineAPIError("Supabase вернул некорректный ответ при обновлении сессии.") from error
        if not data.get("access_token") or not data.get("refresh_token"):
            raise OnlineAPIError("Supabase не вернул новую пару токенов; сохранённая сессия оставлена без изменений.")
        refreshed_sub=self._token_claim(data["access_token"],"sub")
        expected=session.get("user_id") or self._token_claim(access,"sub")
        if expected and refreshed_sub and str(expected)!=str(refreshed_sub):
            self._clear_session()
            raise OnlineSessionExpiredError("Supabase вернул сессию другого пользователя. Войдите снова.")
        self._save_session(data)
        return data["access_token"]

    def has_session(self):
        return bool(self._read_session(required=False))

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
        owner=self.database.get_json_setting("online:active_user_id")
        self.conn.execute("INSERT OR IGNORE INTO online_outbox(event_id,event_type,payload,created_at,owner_user_id) VALUES(?,?,?,?,?)",
            (event_id, event_type, json.dumps(payload, ensure_ascii=False), datetime.now(timezone.utc).isoformat(),owner))
        self.conn.commit()
        return event_id

    def sync(self):
        if not self.access_token():
            return {"synced": 0, "pending": self.pending_count(), "status": "signed_out"}
        # Resolve the owner through the JWT-protected API for every sync cycle.
        # Rows with a NULL or different owner are never eligible for upload.
        try:
            cloud_profile=self.get_profile(cache=False)
        except (OnlineAPIError,OnlineNetworkError) as error:
            if not getattr(error,"cache_hit",False):
                _logger.warning("catalog_sync_skipped endpoint=/me reason=profile_unavailable status=%s code=%s",
                    getattr(error,"status_code",None),getattr(error,"code",None))
            raise
        # get_profile may refresh the session after an initial near-expiry token.
        # Subsequent requests go through api_request and always read the current token.
        user_id=str(cloud_profile.get("id") or "")
        if not user_id:
            raise RuntimeError("Сервер не подтвердил владельца синхронизации")
        local_owner=self.database.get_json_setting("online:active_user_id")
        if not local_owner or str(local_owner)!=user_id:
            raise OnlineSessionExpiredError("Локальный аккаунт не совпадает с текущей сессией. Синхронизация остановлена для защиты данных.")
        self.database.cache_online_profile(cloud_profile)
        _logger.info("catalog_sync_start endpoint=/desktop/catalog")
        catalog_result=None
        try:
            catalog_payload=self._fetch_catalog()
            _logger.info("catalog_sync_received endpoint=/desktop/catalog questions=%s exams=%s",
                len(catalog_payload["questions"]),len(catalog_payload["exams"]))
            self._cache_catalog_media(catalog_payload)
            catalog_result=self.catalog.apply(catalog_payload)
        except (OnlineAPIError,OnlineNetworkError,ValueError,requests.RequestException) as error:
            if isinstance(error,OnlineAPIError) and error.status_code==401:
                raise
            route=(getattr(error,"diagnostics",{}) or {}).get("route","/desktop/catalog")
            _logger.warning("catalog_sync_skipped endpoint=%s status=%s code=%s reason=%s",
                route,
                getattr(error,"status_code",None),getattr(error,"code",None),type(error).__name__)
        notifications=self._sync_notifications(user_id)
        if not self.link_consent_granted():
            return {"synced":0,"pending":self.pending_count(),"status":"consent_required","catalog":catalog_result,
                    "notifications":notifications}
        try:self._sync_flashcard_reviews()
        except (OnlineAPIError,OnlineNetworkError,requests.RequestException,ValueError) as error:
            route=(getattr(error,"diagnostics",{}) or {}).get("route","/flashcards/progress")
            _logger.warning("flashcard_progress_sync_skipped endpoint=%s status=%s code=%s reason=%s",
                route,getattr(error,"status_code",None),getattr(error,"code",None),type(error).__name__)
        # Preserve local transaction order when several events share a timestamp.
        # In particular, a topic reset must arrive after that topic's queued work.
        rows = self.conn.execute("SELECT * FROM online_outbox WHERE synced_at IS NULL AND owner_user_id=? AND event_type<>'lesson_complete' ORDER BY rowid LIMIT 5",(user_id,)).fetchall()
        if rows:
            events=[]
            for row in rows:
                payload=json.loads(row["payload"])
                if row["event_type"]=="note":payload["device_id"]=self.install_id
                events.append({"id":row["event_id"],"type":row["event_type"],"payload":payload,"created_at":row["created_at"]})
            try:
                acknowledgement = self.api_request("POST", "/sync/push", {"events": events})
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
                    if receipt.get("type")=="exam" and payload.get("local_id") and payload.get("verification") in {"server_checked","partially_or_fully_unverified"}:
                        self.conn.execute("UPDATE exams SET correct=?,total=?,grade=?,results=? WHERE id=?",
                            (int(payload.get("correct",0)),int(payload.get("total",0)),int(payload.get("grade",0)),
                             json.dumps(payload.get("results",[]),ensure_ascii=False),int(payload["local_id"])))
                    elif receipt.get("type")=="progress" and payload.get("completed") is False:
                        source=json.loads(row["payload"])
                        if source.get("completed") is True:
                            self.conn.execute("UPDATE progress SET completed=0 WHERE subject=? AND topic=?",
                                (source.get("subject_id"),source.get("topic_id")))
                if "xp" in acknowledgement:
                    self.conn.execute("UPDATE profile SET xp=? WHERE id=1",(max(0,int(acknowledgement["xp"])),))
                self.conn.executemany("UPDATE online_outbox SET synced_at=?,last_error='' WHERE event_id=?",
                    [(now, row["event_id"]) for row in rows if row["event_id"] in accepted])
                # The server returns our own activity events in the next pull.
                # Mark acknowledged IDs now so they are not replayed as remote edits.
                self.conn.executemany("INSERT OR IGNORE INTO online_sync_applied(event_id,applied_at) VALUES(?,?)",
                    [(event["id"], now) for event in events if event["id"] in accepted
                     and not (event["type"] == "attempt" and event["payload"].get("server_grading_only"))])
                self.conn.commit()
            except (OnlineNetworkError, requests.RequestException, ValueError) as error:
                self.conn.executemany("UPDATE online_outbox SET attempts=attempts+1,last_error=? WHERE event_id=?",
                    [(str(error)[:500], row["event_id"]) for row in rows])
                self.conn.commit()
                return {"synced": 0, "pending": self.pending_count(), "status": "offline"}
        cursor = self.conn.execute("SELECT value FROM online_sync_state WHERE key='activity_cursor'").fetchone()
        cursor_value = int(cursor[0]) if cursor else 0
        cloud = self.api_request("GET", "/sync/pull", params={"after": cursor_value})
        known_awards = {item["id"] for item in self.database.get_json_setting("online:verified_achievements", [])}
        new_achievements = sum(item["id"] not in known_awards for item in cloud.get("achievements", []))
        self._apply_cloud_changes(cloud)
        try:
            pending_position=self.conn.execute("SELECT 1 FROM online_outbox WHERE synced_at IS NULL AND owner_user_id=? AND event_type='learning_position' LIMIT 1",(user_id,)).fetchone()
            if not pending_position:
                remote=self.api_request("GET","/me/learning-position").get("position")
                if isinstance(remote,dict) and remote.get("subject") and remote.get("topic"):
                    local=self.database.get_json_setting("ui:last_topic",{}) or {}
                    if str(remote.get("updated_at") or "")>str(local.get("updated_at") or ""):
                        self.database.set_json_setting("ui:last_topic",{
                            "subject":remote["subject"],"topic":remote["topic"],
                            "tab":remote.get("tab") if remote.get("tab") in {"Теория","Практика"} else "Теория",
                            "updated_at":remote.get("updated_at")})
        except (OnlineNetworkError, OnlineAPIError, ValueError, TypeError, AttributeError) as error:
            _logger.warning("learning_position_sync_skipped status=%s code=%s",
                getattr(error,"status_code",None),getattr(error,"code",None))
        try:self._refresh_avatar_cache()
        except (OnlineNetworkError, OnlineAPIError) as error:
            _logger.warning("avatar_cache_refresh_failed status=%s code=%s",getattr(error,"status_code",None),getattr(error,"code",None))
        try:
            awards=self.api_request("GET","/me/achievements")
            if isinstance(awards,dict):
                self.database.set_json_setting("online:achievement_catalog",awards)
        except (OnlineNetworkError, OnlineAPIError) as error:
            _logger.warning("achievement_catalog_refresh_failed status=%s code=%s",getattr(error,"status_code",None),getattr(error,"code",None))
        try:
            last_check=self.database.get_json_setting("online:daily_quests_checked_at",0) or 0
            if rows or time.time()-float(last_check)>600:
                quests=self.api_request("POST","/me/daily-quests/claim")
                if isinstance(quests,dict) and isinstance(quests.get("progress"),dict):
                    self.database.set_json_setting("online:daily_quests",quests)
                    self.database.set_json_setting("online:daily_quests_checked_at",time.time())
                    if type(quests.get("xp_total")) is int and quests["xp_total"] >= 0:
                        self.conn.execute("UPDATE profile SET xp=? WHERE id=1", (quests["xp_total"],))
                        self.conn.commit()
        except (OnlineNetworkError, OnlineAPIError, ValueError, TypeError) as error:
            _logger.warning("daily_quest_sync_skipped status=%s code=%s",
                getattr(error,"status_code",None),getattr(error,"code",None))
        try:
            year=datetime.now().year
            created=str(cloud_profile.get("created_at") or "")
            first_year=int(created[:4]) if created[:4].isdigit() else year
            first_year=max(2020,min(first_year,year))
            for calendar_year in range(first_year,year+1):
                cache_key=f"online:activity_calendar:{calendar_year}"
                previous=self.database.get_json_setting(cache_key,{}) or {}
                interval=600 if calendar_year==year else 86400
                if (calendar_year==year and rows) or time.time()-float(previous.get("fetched_at",0))>interval:
                    snapshot=self.api_request("GET","/me/activity-calendar",params={"year":calendar_year})
                    if isinstance(snapshot,dict) and isinstance(snapshot.get("days"),dict):
                        self.database.set_json_setting(cache_key,{**snapshot,"fetched_at":time.time()})
        except (OnlineNetworkError, OnlineAPIError, ValueError, TypeError) as error:
            _logger.warning("activity_calendar_sync_skipped status=%s code=%s",
                getattr(error,"status_code",None),getattr(error,"code",None))
        return {"sent": len(rows), "synced": len(accepted) if rows else 0, "pending": self.pending_count(),
                "status": "online", "catalog":catalog_result,
                "more_activity": len(cloud.get("activities", [])) == 500,
                "notifications": notifications,
                "new_achievements": new_achievements, "cloud": cloud}

    def _sync_notifications(self,user_id):
        notifications=[]
        try:
            from core.notifications import pending_reads, confirm_read
            for notification_id in pending_reads(self.database,user_id):
                try:
                    self.api_request("POST",f"/me/notifications/{notification_id}/read")
                except (OnlineNetworkError,OnlineAPIError,requests.RequestException):
                    continue
                confirm_read(self.database,user_id,notification_id)
            response=self.api_request("GET","/me/notifications")
            if isinstance(response,dict) and isinstance(response.get("items"),list):
                notifications=response["items"]
            else:
                raise ValueError("Некорректный список уведомлений")
        except (OnlineNetworkError,OnlineAPIError,ValueError,requests.RequestException) as error:
            _logger.warning("notification_sync_skipped status=%s code=%s reason=%s",
                getattr(error,"status_code",None),getattr(error,"code",None),type(error).__name__)
        return notifications

    def _fetch_catalog(self):
        """Fetch every page before replacing the offline snapshot."""
        questions=[];exams=[];videos=[];page=1;expected_pages=None;expected_total=None
        while True:
            payload=self.api_request("GET","/desktop/catalog",params={"page":page,"per_page":200})
            if not isinstance(payload,dict) or not isinstance(payload.get("questions"),list) or not isinstance(payload.get("exams"),list):
                raise ValueError("Сервер вернул неполный каталог Desktop")
            if page==1:
                exams=payload["exams"]
                videos=payload.get("videos",[])
                if not isinstance(videos,list):raise ValueError("Сервер вернул некорректный список видео")
                expected_pages=payload.get("pages",1)
                expected_total=payload.get("total",len(payload["questions"]))
                if (type(expected_pages) is not int or type(expected_total) is not int
                        or expected_pages<1 or expected_total<0):
                    raise ValueError("Сервер вернул некорректную пагинацию каталога")
            if payload.get("page",page)!=page or payload.get("pages",expected_pages)!=expected_pages or payload.get("total",expected_total)!=expected_total:
                raise ValueError("Каталог изменился во время синхронизации; повторите загрузку")
            if page>1 and payload["exams"]:
                raise ValueError("Сервер повторил список экзаменов в каталоге")
            questions.extend(payload["questions"])
            if page>=expected_pages:break
            page+=1
        if len(questions)!=expected_total:
            raise ValueError("Сервер вернул неполный каталог Desktop")
        flashcards=[];card_page=1;card_pages=None;card_total=None
        while True:
            payload=self.api_request("GET","/desktop/flashcards",params={"page":card_page,"per_page":200})
            if not isinstance(payload,dict) or not isinstance(payload.get("items"),list):raise ValueError("Сервер вернул неполный каталог карточек")
            if card_page==1:
                card_pages=payload.get("pages",1);card_total=payload.get("total",len(payload["items"]))
                if type(card_pages) is not int or type(card_total) is not int or card_pages<1 or card_total<0:raise ValueError("Сервер вернул некорректную пагинацию карточек")
            if payload.get("page",card_page)!=card_page or payload.get("pages",card_pages)!=card_pages or payload.get("total",card_total)!=card_total:raise ValueError("Каталог карточек изменился во время синхронизации; повторите загрузку")
            flashcards.extend(payload["items"])
            if card_page>=card_pages:break
            card_page+=1
        if len(flashcards)!=card_total:raise ValueError("Сервер вернул неполный каталог карточек")
        return {"questions":questions,"exams":exams,"flashcards":flashcards,"videos":videos}

    def _sync_flashcard_reviews(self):
        remote=self.api_request("GET","/flashcards/progress")
        if isinstance(remote,dict):self.catalog.apply_flashcard_review_events(remote.get("events",[]))
        accepted_total=0;rejected_ids=set();batch_count=0
        while True:
            pending=self.catalog.pending_flashcard_reviews(100)
            if not pending:break
            batch_count+=1
            before={item["event_id"] for item in pending}
            try:
                response=self.api_request("POST","/flashcards/progress",{"events":pending})
            except OnlineAPIError as error:
                # A partial batch is deliberately HTTP 409 so older Desktop
                # clients keep the entire batch pending and remain data-safe.
                if error.status_code!=409 or error.code!="partial_review_batch" or not isinstance(error.payload,dict):
                    raise
                response=error.payload
            if not isinstance(response,dict):
                raise ValueError("Сервер не подтвердил повторения карточек")
            acknowledged=response.get("accepted_event_ids")
            if not isinstance(acknowledged,list):
                # Counts from older API versions cannot prove which event was
                # stored (nor whether its original timestamp was preserved).
                # Keep the local outbox intact until the exact-ack API is live.
                raise ValueError("Сервер не вернул список подтверждённых событий карточек")
            acknowledged={value for value in acknowledged if isinstance(value,str) and value in before}
            confirmed=response.get("confirmed_events",[])
            if not isinstance(confirmed,list):confirmed=[]
            self.catalog.apply_flashcard_review_events([],accepted=acknowledged,confirmed_events=confirmed)
            rejected=response.get("rejected_events",[])
            if isinstance(rejected,list):
                rejected_ids.update(item.get("event_id") for item in rejected
                                    if isinstance(item,dict) and isinstance(item.get("event_id"),str))
            accepted_total+=len(acknowledged)
            remaining={item["event_id"] for item in self.catalog.pending_flashcard_reviews(100)}
            if not acknowledged or before.issubset(remaining):
                break
        return {"accepted":accepted_total,"rejected":len(rejected_ids),"batches":batch_count,
                "pending":len(self.catalog.pending_flashcard_reviews(100))}

    def _cache_catalog_media(self,payload):
        """Cache only verified Supabase Storage images for offline assessments."""
        if not isinstance(payload,dict):return
        media_root=Path(self.database.path).parent/"catalog_media"
        supabase_host=urlsplit(self.supabase_url).hostname
        for row in [*payload.get("questions",[]),*payload.get("flashcards",[])]:
            if not isinstance(row,dict):continue
            canonical=row.get("image_url")
            source=row.pop("image_download_url",canonical)
            if not canonical:continue
            digest=hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            is_data=canonical.startswith("data:image/jpeg;base64,")
            suffix=".jpg" if is_data else Path(urlsplit(canonical).path).suffix.lower()
            if suffix not in {".png",".jpg",".jpeg",".webp"}:suffix=".png"
            target=media_root/(digest+suffix)
            if target.is_file():row["image_path"]=str(target);continue
            if not source:continue
            host=urlsplit(source).hostname if not is_data else None
            if not is_data and (not source.startswith("https://") or host!=supabase_host):
                _logger.warning("catalog_image_unavailable reason=unsupported_host");continue
            try:
                media_root.mkdir(parents=True,exist_ok=True)
                if is_data:
                    blob=base64.b64decode(source.partition(",")[2],validate=True)
                else:
                    with requests.get(source,timeout=10,stream=True,allow_redirects=False) as response:
                        response.raise_for_status()
                        if 300<=response.status_code<400:raise ValueError("image_redirect")
                        chunks=[];size=0
                        for chunk in response.iter_content(65536):
                            size+=len(chunk)
                            if size>5*1024*1024:raise ValueError("image_size")
                            chunks.append(chunk)
                        blob=b"".join(chunks)
                if not blob or len(blob)>5*1024*1024:raise ValueError("image_size")
                temp=media_root/(digest+".tmp")
                temp.write_bytes(blob);os.replace(temp,target)
                row["image_path"]=str(target)
            except (requests.RequestException,ValueError,OSError,binascii.Error) as error:
                _logger.warning("catalog_image_unavailable reason=%s",type(error).__name__)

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
        if isinstance(cloud.get("profile"),dict):
            self._assert_local_owner(cloud["profile"])
            self.database.cache_online_profile({**(self.database.get_json_setting("online:profile", {}) or {}), **cloud["profile"]})
        with self.conn:
            if isinstance(cloud.get("achievements"), list):
                self.conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('online:verified_achievements',?)",
                                  (json.dumps(cloud["achievements"], ensure_ascii=False),))
            for row in cloud.get("progress", []):
                subject = row.get("subject") or subjects.get(row["subject_id"], row["subject_id"])
                topic = row.get("topic") or topics.get(row["topic_id"], row["topic_id"])
                self.conn.execute("INSERT OR IGNORE INTO progress(subject,topic) VALUES(?,?)", (subject, topic))
                local = self.conn.execute("SELECT completed FROM progress WHERE subject=? AND topic=?", (subject, topic)).fetchone()
                if not local or row.get("completed") or not local["completed"]:
                    completed=bool(row.get("completed"))
                    completed_at=row.get("completed_at") or (row.get("updated_at") if completed else None)
                    self.conn.execute("UPDATE progress SET completed=MAX(completed,?),completed_at=COALESCE(completed_at,?) WHERE subject=? AND topic=?",
                        (int(completed),completed_at,subject,topic))
            if "xp" in cloud:
                self.conn.execute("UPDATE profile SET xp=? WHERE id=1", (max(0, int(cloud["xp"])),))
            if isinstance(cloud.get("statistics"), dict):
                self.conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('online:statistics',?)",
                                  (json.dumps(cloud["statistics"], ensure_ascii=False),))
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
                elif kind == "attempt" and payload.get("verification") == "server_checked" and {
                    "subject", "topic", "prompt", "answer"
                }.issubset(payload):
                    answer = payload["answer"]
                    if not isinstance(answer, str):
                        answer = json.dumps(answer, ensure_ascii=False)
                    occurred_at=event.get("occurred_at")
                    if not isinstance(occurred_at,str) or len(occurred_at)>40:
                        occurred_at=datetime.now(timezone.utc).isoformat()
                    self.conn.execute("INSERT INTO attempts(subject,topic,prompt,answer,expected,correct,created_at) VALUES(?,?,?,?,?,?,?)",
                        (payload["subject"], payload["topic"], payload["prompt"], answer, payload.get("expected", ""), int(bool(payload.get("is_correct"))), occurred_at))
                    self.conn.execute("INSERT OR IGNORE INTO progress(subject,topic) VALUES(?,?)",(payload["subject"],payload["topic"]))
                    qid=payload.get("question_id")
                    if isinstance(qid,str) and qid:
                        state_key=f"topic_question_progress:{stable_id(payload['subject'])}:{stable_id(payload['topic'])}"
                        saved=self.database.get_json_setting(state_key,{}) or {}
                        saved[qid]=bool(payload.get("is_correct"))
                        self.conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",
                            (state_key,json.dumps(saved,ensure_ascii=False)))
                        mastered=sum(value is True for value in saved.values())
                        self.conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",
                            (f"topic_question_attempts:{stable_id(payload['subject'])}:{stable_id(payload['topic'])}",json.dumps(len(saved))))
                    else:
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
                                self.conn.execute("INSERT INTO notes(subject,topic,title,body,created_at) VALUES(?,?,?,?,?)",
                                    (payload.get("subject"), payload.get("topic"), payload["title"], payload["content"],
                                     payload.get("created_at") or event.get("occurred_at")))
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
                self.conn.execute("INSERT OR IGNORE INTO online_sync_applied(event_id,applied_at) VALUES(?,?)",
                    (event_id, datetime.now(timezone.utc).isoformat()))
            if isinstance(cloud.get("settings"), dict):
                self._apply_settings_snapshot(cloud["settings"])
            self.conn.execute("INSERT OR REPLACE INTO online_sync_state(key,value) VALUES('activity_cursor',?)", (str(cursor),))

    def _apply_settings_snapshot(self, settings):
        from core.preferences import normalize_preferences

        owner = self.database.get_json_setting("online:active_user_id")
        pending_preferences = {}
        pending_fields = set()
        rows = self.conn.execute(
            "SELECT payload FROM online_outbox WHERE owner_user_id=? AND synced_at IS NULL "
            "AND event_type IN ('profile', 'settings') ORDER BY rowid", (owner,))
        for row in rows:
            payload = json.loads(row["payload"])
            pending_fields.update(payload.keys())
            pending_preferences.update(payload.get("preferences") or {})
        remote = settings.get("preferences") or {}
        local = self.database.get_json_setting("ui_preferences", {}) or {}
        merged = normalize_preferences({**local, **remote, **pending_preferences})
        self.conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('ui_preferences',?)",
                          (json.dumps(merged, ensure_ascii=False),))
        if settings.get("pet") and "pet" not in pending_fields:
            self.conn.execute("UPDATE profile SET pet=? WHERE id=1", (settings["pet"],))
        if remote.get("desktop_mode") and "mode" not in pending_fields and "desktop_mode" not in pending_preferences:
            self.conn.execute("UPDATE profile SET mode=? WHERE id=1", (remote["desktop_mode"],))
        for field in ("pet_name", "pet_state"):
            if field in settings and field not in pending_fields:
                self.conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",
                                  ("online:" + field, json.dumps(settings[field], ensure_ascii=False)))

    def pending_count(self):
        owner=self.database.get_json_setting("online:active_user_id")
        if not owner:return 0
        return self.conn.execute("SELECT count(*) FROM online_outbox WHERE synced_at IS NULL AND owner_user_id=? AND event_type<>'lesson_complete'",(owner,)).fetchone()[0]

    def note_conflicts(self):
        return [dict(row) for row in self.conn.execute(
            "SELECT id,local_note_id,title,body,received_at FROM online_note_conflicts ORDER BY id DESC")]
