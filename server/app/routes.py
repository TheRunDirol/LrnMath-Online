from functools import wraps
from fractions import Fraction
import math
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
import json
import re
import json as _json
import hashlib
import time
from random import SystemRandom
from types import SimpleNamespace
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from datetime import date
from uuid import uuid4
from core.exam_rules import grade_for
from flask import Blueprint, current_app, g, jsonify, request, make_response
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy import Integer, case, cast, inspect as sa_inspect, literal
from sqlalchemy.orm import load_only
import jwt
from jwt import PyJWKClient
from jwt.exceptions import PyJWKClientConnectionError, PyJWKClientError
from core.lesson_ids import stable_id
from core.youtube import youtube_video_id
from core.countries import country_choices, valid_country_code
from core.education import canonical_education, valid_education_course
from core.content_language import language as content_language, translated, validate_translations
from core.preferences import normalize_shared_preferences
from .extensions import db, limiter
from .models import (Profile, Note, UserProgress, UserSetting, XpEvent,
                     Subject, Topic, Lesson, Question, QuestionOption,
                     UserAnswer, ExamResult, Achievement, UserAchievement,
                     AuditLog, AdminNotification, ContentRevision, SyncEvent, QuestionAnswerKey)
from .models import UserActivity, HistoricalAttempt, HistoricalImport, MistakeRecord, UserPet, UserLessonProgress, ExamDefinition, ExamQuestion
from .avatar_storage import AvatarStorageError, avatar_bucket, process_image, storage_path, storage_request
from .question_storage import question_image_download_url

api = Blueprint("api_v1", __name__, url_prefix="/api/v1")
_USERNAME_RE=re.compile(r"^[A-Za-z0-9_.-]{3,32}$")

def _public_role(value):
    return value if value in ("admin", "manager") else "user"

def _supabase_auth_users():
    """Read Auth metadata for admin reporting; secret credentials never leave Flask."""
    base=current_app.config.get("SUPABASE_URL","").rstrip("/")
    secret=current_app.config.get("SUPABASE_SECRET_KEY","")
    if not base or not secret:
        return None
    cache_key=hashlib.sha256((base+"\0"+secret).encode("utf-8")).hexdigest()
    cached=current_app.extensions.get("lrnm_auth_admin_users")
    if cached and cached[0]==cache_key and cached[1]>time.monotonic():
        return cached[2]
    users=[];page=1
    try:
        while page<=100:
            query=urlencode({"page":page,"per_page":100})
            # New sb_secret keys are API keys, not JWTs: send them only as `apikey`.
            req=Request(f"{base}/auth/v1/admin/users?{query}",headers={"apikey":secret,"Accept":"application/json"})
            with urlopen(req,timeout=6) as response: body=_json.loads(response.read().decode("utf-8"))
            batch=body.get("users",[]) if isinstance(body,dict) else []
            users.extend(batch)
            if len(batch)<100:break
            page+=1
        if page>100:
            current_app.logger.warning("Supabase Auth admin listing reached the configured pagination cap")
            return None
    except (HTTPError,URLError,TimeoutError,ValueError,OSError) as error:
        current_app.logger.warning("Supabase Auth admin metadata unavailable (%s)",type(error).__name__)
        return None
    result={str(user.get("id")):user for user in users if isinstance(user,dict) and user.get("id")}
    current_app.extensions["lrnm_auth_admin_users"]=(cache_key,time.monotonic()+30,result)
    return result

_AUTH_API_KEY_CODES={"invalid_api_key","missing_api_key","unauthorized_invalid_api_key",
                     "unauthorized_missing_api_key","api_key_invalid"}
_AUTH_SESSION_CODES={"bad_jwt","invalid_jwt","session_expired","session_not_found",
                     "user_not_found","no_authorization","invalid_credentials"}


def _auth_error_code(error):
    """Keep only known machine codes; never log upstream messages or response bodies."""
    header=error.headers.get("sb-error-code") if error.headers else None
    try:
        body=_json.loads(error.read(4096).decode("utf-8"))
    except (OSError,ValueError,UnicodeError):
        body=None
    candidates=(header,body.get("code") if isinstance(body,dict) else None,
                body.get("error_code") if isinstance(body,dict) else None,
                body.get("error") if isinstance(body,dict) else None)
    known=_AUTH_API_KEY_CODES|_AUTH_SESSION_CODES|{"request_timeout","over_request_rate_limit",
        "unexpected_failure","email_not_confirmed","user_banned"}
    for value in candidates:
        if isinstance(value,str) and value.lower() in known:
            return value.lower()
    return "unknown"


def _auth_failure(status,code):
    if code in _AUTH_API_KEY_CODES:return "auth_api_key_invalid"
    if status==401:return "auth_session_rejected"
    if code=="request_timeout" or status in (408,504):return "auth_timeout"
    if code=="over_request_rate_limit" or status==429:return "auth_rate_limited"
    if code=="email_not_confirmed":return "email_not_confirmed"
    if code in _AUTH_SESSION_CODES:return "auth_session_rejected"
    if status==403:return "auth_access_denied"
    if status in (400,404):return "auth_configuration_invalid"
    return "auth_service_unavailable"


def _confirmed_supabase_session(token,expected_user_id=None):
    """Fail closed until Auth confirms the session's email; cache by token digest briefly."""
    base=current_app.config.get("SUPABASE_URL","").rstrip("/")
    public_key=current_app.config.get("SUPABASE_PUBLISHABLE_KEY","")
    if not base or not public_key:return None,"auth_configuration_missing"
    digest=hashlib.sha256(token.encode("utf-8")).hexdigest()
    cache=current_app.extensions.setdefault("lrnmath_email_confirmation_cache",{})
    now=time.monotonic();cached=cache.get(digest)
    if cached and cached[0]>now:
        if expected_user_id is not None and (len(cached)<3 or str(cached[2])!=str(expected_user_id)):
            return None,"auth_session_rejected"
        return cached[1],None
    req=Request(f"{base}/auth/v1/user",headers={"apikey":public_key,"Authorization":f"Bearer {token}","Accept":"application/json"})
    try:
        with urlopen(req,timeout=5) as response:user=_json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        status=error.code if type(error.code) is int else None
        code=_auth_error_code(error)
        reason=_auth_failure(status,code)
        current_app.logger.warning("supabase_auth_user_failed endpoint=/auth/v1/user status=%s code=%s category=%s",
                                   status,code,reason)
        return None,reason
    except TimeoutError:
        current_app.logger.warning("supabase_auth_user_failed endpoint=/auth/v1/user status=none code=timeout category=auth_timeout")
        return None,"auth_timeout"
    except URLError as error:
        reason="auth_timeout" if isinstance(error.reason,TimeoutError) else "auth_network_unavailable"
        current_app.logger.warning("supabase_auth_user_failed endpoint=/auth/v1/user status=none code=%s category=%s",
                                   "timeout" if reason=="auth_timeout" else "network_error",reason)
        return None,reason
    except OSError:
        current_app.logger.warning("supabase_auth_user_failed endpoint=/auth/v1/user status=none code=network_error category=auth_network_unavailable")
        return None,"auth_network_unavailable"
    except ValueError:
        current_app.logger.warning("supabase_auth_user_failed endpoint=/auth/v1/user status=200 code=invalid_json category=auth_service_unavailable")
        return None,"auth_service_unavailable"
    if not isinstance(user,dict) or not user.get("id"):
        return None,"auth_user_missing"
    if expected_user_id is not None and str(user["id"])!=str(expected_user_id):
        return None,"auth_session_rejected"
    confirmed=bool(isinstance(user,dict) and (user.get("email_confirmed_at") or user.get("confirmed_at")))
    if len(cache)>4096:cache.clear()
    cache[digest]=(now+90,confirmed,str(user["id"]))
    return confirmed,None

def _valid_username(value):
    return isinstance(value,str) and bool(_USERNAME_RE.fullmatch(value.strip()))

def _legacy_datetime(value):
    if not value:return None
    try:
        parsed=datetime.fromisoformat(str(value).replace("Z","+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except (TypeError,ValueError):return None

def require_user(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        token = request.headers.get("Authorization", "")
        if not token.startswith("Bearer "):
            return jsonify(error="Требуется авторизация"), 401
        try:
            client = current_app.extensions.get("supabase_jwks")
            if client is None:
                url = current_app.config["SUPABASE_JWKS_URL"]
                if not url:
                    return jsonify(error="Авторизация пока не настроена"), 503
                # Keep cold-start JWKS lookup below the Website request budget.
                # The former 30s default exceeded the browser's 25s abort timer.
                client = PyJWKClient(url, timeout=5, cache_keys=True)
                current_app.extensions["supabase_jwks"] = client
            value = token[7:]
            key = client.get_signing_key_from_jwt(value).key
            claims = jwt.decode(value, key, algorithms=["ES256", "RS256"],
                issuer=current_app.config["SUPABASE_JWT_ISSUER"],
                audience="authenticated", options={"require": ["exp","sub","iss"]})
            if claims.get("is_anonymous") is True:
                return jsonify(error="Подтвердите адрес электронной почты перед использованием аккаунта",code="email_not_confirmed"),403
            confirmed,auth_error=_confirmed_supabase_session(value,claims["sub"])
            if auth_error:
                errors={
                    "auth_configuration_missing":("Не настроено подключение сервера к Supabase Auth",503),
                    "auth_configuration_invalid":("Неверно настроен адрес Supabase Auth на сервере",503),
                    "auth_api_key_invalid":("Публичный ключ Supabase Auth отклонён сервером",503),
                    "auth_session_rejected":("Сессия отклонена Supabase. Войдите снова",401),
                    "auth_access_denied":("Supabase Auth отказал в доступе",403),
                    "auth_timeout":("Supabase Auth не ответил вовремя. Повторите позже",503),
                    "auth_rate_limited":("Supabase Auth временно ограничил запросы. Повторите позже",503),
                    "email_not_confirmed":("Подтвердите адрес электронной почты перед использованием аккаунта",403),
                    "auth_network_unavailable":("Сервер не может связаться с Supabase Auth. Повторите позже",503),
                    "auth_service_unavailable":("Supabase Auth временно недоступен. Повторите позже",503),
                    "auth_user_missing":("Пользователь не найден в Supabase Auth",401),
                }
                message,status=errors[auth_error]
                return jsonify(error=message,code=auth_error),status
            if not confirmed:
                return jsonify(error="Подтвердите адрес электронной почты перед использованием аккаунта",code="email_not_confirmed"),403
            g.auth_claims=claims
            g.user_id, g.user_email = claims["sub"], claims.get("email")
            account=Profile.query.get(g.user_id)
            if account is not None and not account.is_active:
                return jsonify(error="Аккаунт заблокирован"),403
            if account is None:
                metadata=claims.get("user_metadata") or {}
                candidate=metadata.get("username") if isinstance(metadata,dict) else None
                if not _valid_username(candidate):candidate=None
                country=metadata.get("country_code") if isinstance(metadata,dict) else None
                if not valid_country_code(country):country=None
                db.session.add(Profile(id=g.user_id,email=g.user_email,username=candidate,
                                       country_code=country,role="student"))
                db.session.commit()
                g.user_role, g.user_is_active = "student", True
            else:
                g.user_role, g.user_is_active = account.role, account.is_active
                if g.user_email and account.email != g.user_email:
                    account.email=g.user_email
                    db.session.commit()
        except PyJWKClientConnectionError:
            current_app.logger.error("JWT signing-key service unavailable category=jwks_network_error")
            return jsonify(error="Не удалось проверить сессию. Проверьте соединение сервера с Supabase и повторите вход.",code="jwt_key_service_unavailable"),503
        except PyJWKClientError:
            current_app.logger.warning("JWT signing key rejected status=401 code=jwt_signing_key_unknown")
            return jsonify(error="Недействительная или просроченная сессия",code="jwt_invalid_or_expired"),401
        except SQLAlchemyError as error:
            db.session.rollback()
            original=getattr(error,"orig",None)
            sqlstate=getattr(original,"sqlstate",None) or getattr(original,"pgcode",None)
            db_message=str(original or "").lower()
            missing_column=sqlstate=="42703" or "undefinedcolumn" in type(original).__name__.lower() or "no such column" in db_message or "does not exist" in db_message
            if missing_column:
                current_app.logger.error("authenticated profile lookup failed: missing database column (sqlstate=%s, exception=%s)",sqlstate or "unknown",type(error).__name__)
                return jsonify(error="Схема базы данных устарела. Администратору необходимо применить ожидающие миграции профиля.",code="database_schema_outdated"),503
            current_app.logger.error("authenticated profile lookup failed (sqlstate=%s, exception=%s)",sqlstate or "unknown",type(error).__name__)
            return jsonify(error="Не удалось загрузить профиль из базы данных. Повторите попытку позже.",code="profile_database_unavailable"),503
        except (jwt.PyJWTError, KeyError, ValueError) as error:
            # Safe claim diagnostics distinguish expiry/project mismatch without logging the JWT.
            try:
                header=jwt.get_unverified_header(value)
                unverified=jwt.decode(value,algorithms=["ES256","RS256","HS256"],
                    options={"verify_signature":False,"verify_exp":False,"verify_aud":False,"verify_iss":False})
                issuer_matches=unverified.get("iss")==current_app.config["SUPABASE_JWT_ISSUER"]
                audience_matches=unverified.get("aud")=="authenticated"
                algorithm=header.get("alg") if header.get("alg") in {"ES256","RS256","HS256"} else "other"
                key_id_present=bool(header.get("kid"))
            except (jwt.PyJWTError,KeyError,ValueError,TypeError):
                issuer_matches=audience_matches=False;algorithm="unknown";key_id_present=False
            current_app.logger.warning("JWT rejected status=401 code=jwt_invalid_or_expired validation=%s alg=%s kid_present=%s issuer_match=%s audience_match=%s",
                type(error).__name__,algorithm,key_id_present,issuer_matches,audience_matches)
            return jsonify(error="Недействительная или просроченная сессия",code="jwt_invalid_or_expired"), 401
        return fn(*args, **kwargs)
    return wrapped

@api.get("/health")
@limiter.exempt
def health():
    return jsonify(status="ok")

@api.get("/me")
@require_user
def profile():
    item = Profile.query.get(g.user_id)
    if item is None:
        item = Profile(id=g.user_id, email=g.user_email)
        db.session.add(item)
        db.session.commit()
    return jsonify(id=item.id,email=item.email,username=item.username,
                   avatar_url=item.avatar_url,role=item.role,is_active=item.is_active,
                   created_at=item.created_at.isoformat() if item.created_at else None,
                   birth_date=item.birth_date.isoformat() if item.birth_date else None,
                   education=item.education,study_course=item.study_course,country_code=item.country_code,
                   onboarding_completed=item.onboarding_completed)

@api.get("/countries")
def available_countries():
    return jsonify(items=[dict(code=code,name=name) for code,name in country_choices()])


@api.get("/auth/username-availability")
@limiter.limit("30 per minute")
def username_availability():
    username=request.args.get("username","").strip()
    if not _valid_username(username):
        return jsonify(error="Никнейм должен содержать 3–32 латинские буквы, цифры или символы . _ -"),400
    if not current_app.config.get("ONLINE_AUTH_CONFIGURED"):
        current_app.logger.error("username availability blocked: online auth/database configuration is incomplete")
        return jsonify(error="Сервер регистрации не настроен. Обратитесь к администратору."),503
    try:
        # Load only the stable, pre-onboarding primary key. Loading a Profile
        # entity here selects every mapped column, including onboarding fields
        # that may not exist until the additive profile migrations are applied.
        taken=Profile.query.with_entities(Profile.id).filter(
            db.func.lower(Profile.username)==username.lower()
        ).first() is not None
    except SQLAlchemyError as error:
        original=getattr(error,"orig",None)
        raw=str(original or "").lower()
        sqlstate=getattr(original,"sqlstate",None) or getattr(original,"pgcode",None)
        if "getaddrinfo" in raw or "resolve host" in raw or "name or service not known" in raw:
            reason="database_dns_resolution_failed"
        elif "timeout" in raw or "timed out" in raw:
            reason="database_connection_timeout"
        elif sqlstate=="42703" or "undefinedcolumn" in type(original).__name__.lower() or "no such column" in raw or "does not exist" in raw:
            reason="database_schema_outdated"
        else:
            reason="database_query_failed"
        current_app.logger.error("username availability failed: %s (sqlstate=%s, exception=%s)",reason,sqlstate or "unknown",type(error).__name__)
        db.session.rollback()
        if reason=="database_schema_outdated":
            return jsonify(error="Схема базы данных не соответствует серверной версии. Администратору необходимо проверить и применить ожидающие миграции.",code=reason),503
        return jsonify(error="Не удалось проверить никнейм: база данных временно недоступна. Повторите попытку позже.",code="username_check_unavailable"),503
    return jsonify(available=not taken)

@api.get("/me/progress")
@require_user
def progress():
    saved={(x.subject_id,x.topic_id):x for x in UserProgress.query.filter_by(user_id=g.user_id).all()}
    states=latest_answer_states()
    counts={}; last_activity={}
    for answer, question in states:
        total, correct=counts.get(question.topic_id,(0,0))
        counts[question.topic_id]=(total+1,correct+int(answer.is_correct))
        current=last_activity.get(question.topic_id)
        if current is None or answer.created_at>current:last_activity[question.topic_id]=answer.created_at
    rows=(db.session.query(Topic,Subject).join(Subject,Topic.subject_id==Subject.id)
          .filter(Topic.is_active.is_(True),Subject.is_active.is_(True))
          .order_by(Subject.position,Topic.position).all())
    published_counts=dict(db.session.query(Question.topic_id,db.func.count(Question.id))
          .join(Topic,Question.topic_id==Topic.id).join(Subject,Topic.subject_id==Subject.id)
          .filter(Question.is_active.is_(True),Topic.is_active.is_(True),Subject.is_active.is_(True))
          .group_by(Question.topic_id).all())
    items=[]
    for topic,subject in rows:
        answered,correct=counts.get(topic.id,(0,0))
        available=published_counts.get(topic.id,0)
        row=saved.get((subject.id,topic.id))
        if row and (topic.id not in last_activity or row.updated_at>last_activity[topic.id]):last_activity[topic.id]=row.updated_at
        percent=round(100*correct/available,2) if available else (100 if row and row.completed else 0)
        items.append(dict(subject_id=subject.id,topic_id=topic.id,subject=subject.name,topic=topic.name,
                          progress=min(100,percent),completed=bool(row and row.completed),
                          status="completed" if row and row.completed else "in_progress" if answered else "not_started",
                          last_activity=last_activity[topic.id].isoformat() if topic.id in last_activity else None,
                          answered=answered,correct=correct,incorrect=answered-correct,total=available))
    return jsonify(items=items)


@api.post("/me/topics/<topic_id>/complete")
@require_user
@limiter.limit("20 per minute")
def complete_topic_from_website(topic_id):
    topic=Topic.query.filter_by(id=topic_id,is_active=True).first()
    if topic is None or not Subject.query.filter_by(id=topic.subject_id,is_active=True).first():
        return jsonify(error="Тема недоступна"),404
    Profile.query.filter_by(id=g.user_id).with_for_update().one()
    total=published_questions().filter(Question.topic_id==topic.id).count()
    latest=[answer for answer,question in latest_answer_states() if question.topic_id==topic.id]
    answered=len(latest);correct=sum(int(answer.is_correct) for answer in latest)
    row=UserProgress.query.filter_by(user_id=g.user_id,subject_id=topic.subject_id,topic_id=topic.id).first()
    if row and row.completed:
        return jsonify(completed=True,already_completed=True,progress=row.progress,answered=answered,total=total,correct=correct)
    percent=(100*correct/total) if total else 0
    if not total or not answered or correct*100<total*70:
        return jsonify(error="Для завершения темы нужно освоить не менее 70% активных уникальных заданий.",
            completed=False,progress=round(percent,2),answered=answered,total=total,correct=correct,incorrect=answered-correct),409
    now=datetime.now(timezone.utc)
    if row is None:row=UserProgress(user_id=g.user_id,subject_id=topic.subject_id,topic_id=topic.id)
    row.progress=100;row.completed=True;row.updated_at=now;db.session.add(row)
    reward_key=f"topic-complete:{topic.subject_id}:{topic.id}"[:128]
    if not XpEvent.query.filter_by(user_id=g.user_id,idempotency_key=reward_key).first():
        db.session.add(XpEvent(user_id=g.user_id,amount=20,reason="topic_complete",idempotency_key=reward_key))
    db.session.add(UserActivity(user_id=g.user_id,event_key=str(uuid4()),event_type="progress",payload={
        "subject_id":topic.subject_id,"topic_id":topic.id,"subject":Subject.query.get(topic.subject_id).name,"topic":topic.name,
        "progress":100,"completed":True,"attempts":answered,"correct":correct,"verified":"server_checked"}))
    learning_awards();db.session.commit()
    return jsonify(completed=True,already_completed=False,progress=100,answered=answered,total=total,correct=correct,xp_awarded=20)

@api.get("/me/lessons")
@require_user
def my_lessons():
    rows=(db.session.query(Lesson,UserLessonProgress,Topic,Subject)
        .join(Topic,Lesson.topic_id==Topic.id).join(Subject,Topic.subject_id==Subject.id)
        .outerjoin(UserLessonProgress,(UserLessonProgress.lesson_id==Lesson.id)&(UserLessonProgress.user_id==g.user_id))
        .filter(Lesson.is_published.is_(True),Topic.is_active.is_(True),Subject.is_active.is_(True))
        .order_by(Subject.position,Topic.position,Lesson.position).all())
    return jsonify(items=[dict(id=lesson.id,title=lesson.title,content=lesson.content,topic_id=topic.id,topic=topic.name,
        subject_id=subject.id,subject=subject.name,completed=completion is not None,
        completed_at=completion.completed_at.isoformat() if completion else None,
        is_historical=completion.is_historical if completion else False)
        for lesson,completion,topic,subject in rows])

@api.post("/me/lessons/<lesson_id>/complete")
@require_user
@limiter.limit("60 per minute")
def complete_lesson(lesson_id):
    lesson=published_lessons().filter(Lesson.id == lesson_id).first()
    if lesson is None:return jsonify(error="Опубликованный урок не найден"),404
    row=UserLessonProgress.query.filter_by(user_id=g.user_id,lesson_id=lesson.id).first()
    created=row is None
    if created:
        row=UserLessonProgress(user_id=g.user_id,lesson_id=lesson.id,is_historical=False)
        db.session.add(row)
        db.session.add(UserActivity(user_id=g.user_id,event_key=str(uuid4()),event_type="lesson_complete",
            payload={"lesson_id":lesson.id,"completed":True,"is_historical":False}))
    db.session.commit()
    return jsonify(lesson_id=lesson.id,completed=True,completed_at=row.completed_at.isoformat(),already_completed=not created)

@api.get("/me/notes")
@require_user
def notes():
    rows = Note.query.filter_by(user_id=g.user_id).order_by(Note.updated_at.desc()).all()
    return jsonify(items=[{"id":x.id,"title":x.title,"content":x.content,
        "created_at":x.created_at.isoformat(),"updated_at":x.updated_at.isoformat()} for x in rows])

@api.post("/me/notes")
@require_user
@limiter.limit("30 per minute")
def create_note():
    data = request.get_json(silent=True) or {}
    title, content = data.get("title"), data.get("content", "")
    if not isinstance(title,str) or not title.strip() or len(title)>200:
        return jsonify(error="Некорректный заголовок"),400
    if not isinstance(content,str) or len(content)>50000:
        return jsonify(error="Некорректное содержимое"),400
    item=Note(user_id=g.user_id,title=title.strip(),content=content)
    db.session.add(item)
    db.session.commit()
    db.session.add(UserActivity(user_id=g.user_id,event_key=str(uuid4()),event_type="note",payload={"id":item.id,"title":item.title,"content":item.content,"deleted":False}))
    db.session.commit()
    return jsonify(id=item.id,title=item.title,content=item.content),201

@api.get("/me/history")
@require_user
def my_history():
    rows=UserActivity.query.filter_by(user_id=g.user_id).filter(UserActivity.event_type.notin_(("learning_time","ai_diagnostic"))).order_by(UserActivity.occurred_at.desc()).limit(500).all()
    return jsonify(items=[dict(id=x.event_key,type=x.event_type,payload=x.payload,occurred_at=x.occurred_at.isoformat()) for x in rows])

@api.get("/me/exams")
@require_user
def my_exams():
    rows=ExamResult.query.filter_by(user_id=g.user_id).order_by(ExamResult.completed_at.desc()).limit(200).all()
    return jsonify(items=[dict(id=x.id,score=x.score,total_questions=x.total_questions,correct_answers=x.correct_answers,completed_at=x.completed_at.isoformat(),details=x.details,is_historical=x.is_historical) for x in rows])

@api.get("/me/activity-days")
@require_user
def my_activity_days():
    day = db.func.date(UserActivity.occurred_at)
    counts = db.session.query(day, db.func.count(UserActivity.id)).filter(
        UserActivity.user_id == g.user_id,
        UserActivity.event_type.in_(("attempt","exam","progress","lesson_complete"))
    ).group_by(day).order_by(day)
    return jsonify(items=[dict(date=str(date), count=count) for date,count in counts])


def latest_answer_states():
    """One current answer per question; inactive questions never affect learning progress."""
    latest=(db.session.query(UserAnswer.question_id,db.func.max(UserAnswer.id).label("latest_id"))
            .filter(UserAnswer.user_id==g.user_id).group_by(UserAnswer.question_id).subquery())
    return (db.session.query(UserAnswer,Question).join(latest,UserAnswer.id==latest.c.latest_id)
            .join(Question,UserAnswer.question_id==Question.id)
            .join(Topic,Question.topic_id==Topic.id).join(Subject,Topic.subject_id==Subject.id)
            .filter(Question.is_active.is_(True),Topic.is_active.is_(True),Subject.is_active.is_(True)).all())


def learning_awards():
    """Evaluate milestones from persisted learning records within the caller transaction."""
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    from sqlalchemy.dialects.sqlite import insert as sqlite_insert
    insert = sqlite_insert if db.engine.dialect.name == "sqlite" else pg_insert
    current_answers=latest_answer_states()
    answer_count=len(current_answers)
    correct_count=sum(answer.is_correct for answer,_ in current_answers)
    completed=(db.session.query(db.func.count(UserProgress.id)).join(Topic,UserProgress.topic_id==Topic.id)
        .join(Subject,Topic.subject_id==Subject.id).filter(UserProgress.user_id==g.user_id,UserProgress.completed.is_(True),
            Topic.is_active.is_(True),Subject.is_active.is_(True)).scalar() or 0)
    xp_total=int(db.session.query(db.func.coalesce(db.func.sum(XpEvent.amount),0)).filter_by(user_id=g.user_id).scalar() or 0)
    exams=ExamResult.query.filter_by(user_id=g.user_id).all()
    passed=sum(float(row.score or 0)>=60 for row in exams if not row.is_historical)
    last_ten=[bool(answer.is_correct) for answer,_ in sorted(current_answers,key=lambda pair:pair[0].id,reverse=True)[:10]]
    perfect_ten=len(last_ten) if last_ten and all(last_ten) else 0
    topic_accuracy=0
    topic_counts={}
    for answer,question in current_answers:
        total,correct=topic_counts.get(question.topic_id,(0,0))
        topic_counts[question.topic_id]=(total+1,correct+int(answer.is_correct))
    if topic_counts:topic_accuracy=max((int(100*correct/total) for total,correct in topic_counts.values() if total>=5),default=0)
    activity_dates={str(value) for (value,) in db.session.query(db.func.date(UserActivity.occurred_at)).filter(
        UserActivity.user_id==g.user_id,UserActivity.event_type.in_(("attempt","exam","progress"))).distinct().all()}
    streak=0;day=date.today()
    if day.isoformat() not in activity_dates:day-=timedelta(days=1)
    while day.isoformat() in activity_dates:
        streak+=1;day-=timedelta(days=1)
    subject_topic_counts=dict(db.session.query(Topic.subject_id,db.func.count(Topic.id)).filter_by(is_active=True).group_by(Topic.subject_id).all())
    completed_by_subject=dict(db.session.query(Topic.subject_id,db.func.count(UserProgress.id)).join(
        UserProgress,db.and_(UserProgress.topic_id==Topic.id,UserProgress.user_id==g.user_id,UserProgress.completed.is_(True)))
        .filter(Topic.is_active.is_(True)).group_by(Topic.subject_id).all())
    mastered=sum(1 for key,count in subject_topic_counts.items() if count and completed_by_subject.get(key,0)>=count)
    metrics={"correct_answers":correct_count,"solved_questions":answer_count,"completed_topics":completed,
             "completed_disciplines":mastered,"passed_exams":passed,
             "accuracy":int(100*correct_count/answer_count) if answer_count else 0,
             "learning_streak":streak,"total_xp":xp_total,"account_level":xp_total//100+1,
             "legacy_topic_accuracy":topic_accuracy,"legacy_perfect_ten":perfect_ten}
    definitions=Achievement.query.filter_by(is_active=True).order_by(Achievement.name,Achievement.id).all()
    existing_ids={key for (key,) in db.session.query(UserAchievement.achievement_id).filter(
        UserAchievement.user_id==g.user_id).all()}
    catalog = []
    for definition in definitions:
        key=definition.id;target=definition.condition_target;progress=metrics.get(definition.condition_type,0)
        if progress>=target and key not in existing_ids:
            granted=db.session.execute(insert(UserAchievement).values(user_id=g.user_id,achievement_id=key)
                .on_conflict_do_nothing(index_elements=["user_id","achievement_id"]).returning(UserAchievement.id)).scalar_one_or_none()
            if granted is not None:
                existing_ids.add(key)
                reward_key=(f"achievement:{key}" if len(key)<=116 else
                            "achievement:"+hashlib.sha256(key.encode()).hexdigest())
                if definition.xp_reward:
                    db.session.execute(insert(XpEvent).values(user_id=g.user_id,amount=definition.xp_reward,
                        reason=f"achievement:{key}",idempotency_key=reward_key)
                        .on_conflict_do_nothing(index_elements=["user_id","idempotency_key"]))
                db.session.execute(insert(AdminNotification).values(campaign_id=str(uuid4()),actor_id=None,
                    user_id=g.user_id,title="Новое достижение!",body=f"Вы получили достижение «{definition.name}».",
                    event_key="achievement:"+hashlib.sha256(f"{g.user_id}:{key}".encode()).hexdigest())
                    .on_conflict_do_nothing(index_elements=["event_key"]))
        catalog.append(dict(id=key,name=definition.name,description=definition.description,
                            icon=definition.icon,progress=min(progress,target),target=target,
                            xp_reward=definition.xp_reward))
    return catalog


def daily_quest_state(*, claim=False):
    """Derive daily challenges from server-verified activity and XP only.

    Rewards use XpEvent's existing per-user idempotency key. Unverified
    Desktop records never qualify, even when they are present in the outbox.
    """
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    from sqlalchemy.dialects.sqlite import insert as sqlite_insert
    insert = sqlite_insert if db.engine.dialect.name == "sqlite" else pg_insert
    profile = db.session.get(Profile, g.user_id)
    zone = ZoneInfo("Asia/Almaty" if profile and profile.country_code == "KZ" else "UTC")
    now = datetime.now(timezone.utc)
    local_start = now.astimezone(zone).replace(hour=0, minute=0, second=0, microsecond=0)
    begin = local_start.astimezone(timezone.utc)
    end = (local_start + timedelta(days=1)).astimezone(timezone.utc)
    day_key = local_start.date().isoformat()
    # Topic completion XP is created only after the server checks theory and
    # practice requirements. A bare client-supplied lesson_complete event is
    # intentionally insufficient to earn a daily reward.
    lessons = int(db.session.query(db.func.count(XpEvent.id)).filter(
        XpEvent.user_id == g.user_id, XpEvent.reason == "topic_complete",
        XpEvent.is_historical.is_(False), XpEvent.created_at >= begin,
        XpEvent.created_at < end).scalar() or 0)
    tasks = int(db.session.query(db.func.count(db.distinct(UserAnswer.question_id))).filter(
        UserAnswer.user_id == g.user_id, UserAnswer.is_correct.is_(True),
        UserAnswer.created_at >= begin, UserAnswer.created_at < end).scalar() or 0)
    base_xp = int(db.session.query(db.func.coalesce(db.func.sum(XpEvent.amount), 0)).filter(
        XpEvent.user_id == g.user_id, XpEvent.is_historical.is_(False),
        XpEvent.created_at >= begin, XpEvent.created_at < end,
        ~XpEvent.reason.like("daily:%")).scalar() or 0)
    progress = {"lesson": min(lessons, 1), "tasks": min(tasks, 5), "xp": min(base_xp, 50)}
    targets = {"lesson": 1, "tasks": 5, "xp": 50}
    rewards = {"lesson": 10, "tasks": 20, "xp": 15, "all": 25}
    eligible = {key for key in targets if progress[key] >= targets[key]}
    if len(eligible) == 3:
        eligible.add("all")
    if claim:
        for key in eligible:
            db.session.execute(insert(XpEvent).values(
                user_id=g.user_id, amount=rewards[key], reason=f"daily:{key}",
                idempotency_key=f"daily:{day_key}:{key}", created_at=now,
            ).on_conflict_do_nothing(index_elements=["user_id", "idempotency_key"]))
    earned = {value for (value,) in db.session.query(XpEvent.reason).filter(
        XpEvent.user_id == g.user_id,
        XpEvent.idempotency_key.in_([f"daily:{day_key}:{key}" for key in rewards])).all()}
    return {"day": day_key, "timezone": zone.key, "progress": progress,
            "targets": targets, "rewards": rewards,
            "claimed": sorted(key for key in rewards if f"daily:{key}" in earned),
            "next_reset_at": end.isoformat()}


@api.get("/me/daily-quests")
@require_user
def my_daily_quests():
    return jsonify(daily_quest_state())


@api.post("/me/daily-quests/claim")
@require_user
def claim_daily_quests():
    state = daily_quest_state(claim=True)
    db.session.commit()
    state["xp_total"] = int(db.session.query(db.func.coalesce(db.func.sum(XpEvent.amount), 0)).filter(
        XpEvent.user_id == g.user_id).scalar() or 0)
    return jsonify(state)


@api.get("/me/learning-position")
@require_user
def my_learning_position():
    settings = db.session.get(UserSetting, g.user_id)
    return jsonify(position=(settings.preferences or {}).get("learning_position") if settings else None)


@api.get("/me/activity-calendar")
@require_user
def my_activity_calendar():
    try:
        year = int(request.args.get("year", datetime.now(timezone.utc).year))
    except (TypeError, ValueError):
        return jsonify(error="Некорректный год"), 400
    if year < 2020 or year > datetime.now(timezone.utc).year + 1:
        return jsonify(error="Некорректный год"), 400
    profile = db.session.get(Profile, g.user_id)
    zone = ZoneInfo("Asia/Almaty" if profile and profile.country_code == "KZ" else "UTC")
    begin = datetime(year, 1, 1, tzinfo=zone).astimezone(timezone.utc)
    end = datetime(year + 1, 1, 1, tzinfo=zone).astimezone(timezone.utc)
    days = {}
    def bucket(instant):
        value = instant if instant.tzinfo else instant.replace(tzinfo=timezone.utc)
        day = value.astimezone(zone).date().isoformat()
        return days.setdefault(day, {"tasks": 0, "lessons": 0, "xp": 0, "events": []})
    answers = (db.session.query(UserAnswer.created_at, UserAnswer.is_correct, Subject.name, Topic.name)
        .join(Question, UserAnswer.question_id == Question.id)
        .join(Topic, Question.topic_id == Topic.id)
        .join(Subject, Topic.subject_id == Subject.id)
        .filter(UserAnswer.user_id == g.user_id, UserAnswer.created_at >= begin,
                UserAnswer.created_at < end).order_by(UserAnswer.created_at).all())
    for occurred_at, correct, subject, topic in answers:
        item = bucket(occurred_at)
        item["tasks"] += 1
        if len(item["events"]) < 100:
            item["events"].append({"kind": "task", "subject": subject,
                                   "topic": topic, "correct": bool(correct)})
    rewards = (db.session.query(XpEvent.created_at, XpEvent.amount, XpEvent.reason)
        .filter(XpEvent.user_id == g.user_id, XpEvent.created_at >= begin,
                XpEvent.created_at < end, XpEvent.is_historical.is_(False))
        .order_by(XpEvent.created_at).all())
    for occurred_at, amount, reason in rewards:
        item = bucket(occurred_at)
        item["xp"] += int(amount or 0)
        if reason == "topic_complete":
            item["lessons"] += 1
            if len(item["events"]) < 100:
                item["events"].append({"kind": "lesson", "subject": "", "topic": "", "correct": True})
    return jsonify(year=year, timezone=zone.key, days=days)


@api.put("/me/learning-position")
@require_user
def update_learning_position():
    body = request.get_json(silent=True) or {}
    source_subject = str(body.get("subject_id") or "")[:160]
    source_topic = str(body.get("topic_id") or "")[:160]
    subject = db.session.get(Subject, source_subject)
    topic = db.session.get(Topic, source_topic)
    if not subject or not topic or topic.subject_id != subject.id:
        return jsonify(error="Тема не найдена"), 404
    position = {"subject_id": subject.id, "topic_id": topic.id,
                "subject": subject.name, "topic": topic.name,
                "tab": body.get("tab") if body.get("tab") in {"Теория", "Практика"} else "Теория",
                "updated_at": datetime.now(timezone.utc).isoformat()}
    setting = db.session.get(UserSetting, g.user_id) or UserSetting(user_id=g.user_id)
    setting.preferences = {**(setting.preferences or {}), "learning_position": position}
    db.session.add(setting)
    db.session.commit()
    return jsonify(position=position)


@api.get("/me/achievements")
@require_user
def my_achievements():
    catalog = learning_awards()
    db.session.commit()
    catalog_by_id={row["id"]:row for row in catalog}
    rows=(db.session.query(UserAchievement,Achievement)
          .join(Achievement,Achievement.id==UserAchievement.achievement_id)
          .filter(UserAchievement.user_id==g.user_id).all())
    items=[dict(id=item.id,name=item.name,description=item.description,icon=item.icon,
                xp_reward=catalog_by_id.get(item.id,{}).get("xp_reward",item.xp_reward),
                earned_at=earned.earned_at.isoformat()) for earned,item in rows]
    return jsonify(items=items,catalog=catalog)

@api.get("/me/attempts")
@require_user
def my_attempts():
    rows=(db.session.query(UserAnswer,Question.question_text)
          .outerjoin(Question,Question.id==UserAnswer.question_id)
          .filter(UserAnswer.user_id==g.user_id)
          .order_by(UserAnswer.created_at.desc()).limit(500).all())
    items=[]
    for row,prompt in rows:
        items.append(dict(id=row.id,question_id=row.question_id,prompt=prompt or "",
            answer=row.selected_answer,is_correct=row.is_correct,verified=True,is_historical=False,created_at=row.created_at.isoformat()))
    legacy=HistoricalAttempt.query.filter_by(user_id=g.user_id).order_by(HistoricalAttempt.created_at.desc()).limit(500).all()
    items.extend(dict(id=x.source_id,question_id=x.question_id,prompt=x.prompt,answer=x.answer,is_correct=None,
        verified=False,is_historical=x.is_historical,created_at=x.created_at.isoformat()) for x in legacy)
    items.sort(key=lambda x:x["created_at"],reverse=True)
    return jsonify(items=items[:500])


@api.get("/me/attempts-page")
@require_user
def my_attempts_page():
    """Page verified and imported attempts together without loading their full history."""
    active=(db.session.query(UserAnswer.id.label("row_id"),UserAnswer.created_at.label("created_at"),
                             literal(1).label("kind")).filter(UserAnswer.user_id==g.user_id))
    imported=(db.session.query(HistoricalAttempt.id.label("row_id"),HistoricalAttempt.created_at.label("created_at"),
                               literal(0).label("kind")).filter(HistoricalAttempt.user_id==g.user_id))
    combined=active.union_all(imported).subquery()
    query=db.session.query(combined.c.row_id,combined.c.created_at,combined.c.kind)
    before=request.args.get("before")
    if before:
        try:
            stamp_text,kind_text,id_text=before.rsplit("|",2)
            stamp=_legacy_datetime(stamp_text);kind=int(kind_text);row_id=int(id_text)
            if stamp is None or kind not in (0,1) or row_id<1:raise ValueError()
        except (ValueError,TypeError):return jsonify(error="Некорректный курсор попыток"),400
        query=query.filter(db.or_(combined.c.created_at<stamp,
            db.and_(combined.c.created_at==stamp,combined.c.kind<kind),
            db.and_(combined.c.created_at==stamp,combined.c.kind==kind,combined.c.row_id<row_id)))
    page=(query.order_by(combined.c.created_at.desc(),combined.c.kind.desc(),combined.c.row_id.desc())
          .limit(11).all())
    active_ids=[row.row_id for row in page[:10] if row.kind==1]
    imported_ids=[row.row_id for row in page[:10] if row.kind==0]
    active_rows=(db.session.query(UserAnswer,Question.question_text).outerjoin(
        Question,Question.id==UserAnswer.question_id).filter(UserAnswer.user_id==g.user_id,
        UserAnswer.id.in_(active_ids)).all()) if active_ids else []
    imported_rows=(HistoricalAttempt.query.filter(HistoricalAttempt.user_id==g.user_id,
        HistoricalAttempt.id.in_(imported_ids)).all()) if imported_ids else []
    details={(1,item.id):dict(id=item.id,question_id=item.question_id,prompt=prompt or "",
        answer=item.selected_answer,is_correct=item.is_correct,verified=True,is_historical=False,
        created_at=item.created_at.isoformat()) for item,prompt in active_rows}
    details.update({(0,item.id):dict(id=item.source_id,question_id=item.question_id,prompt=item.prompt,
        answer=item.answer,is_correct=None,verified=False,is_historical=item.is_historical,
        created_at=item.created_at.isoformat()) for item in imported_rows})
    last=page[9] if len(page)>10 else None
    return jsonify(items=[details[(row.kind,row.row_id)] for row in page[:10]],
                   next=f"{last.created_at.isoformat()}|{last.kind}|{last.row_id}" if last else None)

@api.get("/me/mistakes")
@require_user
def my_mistakes():
    rows=MistakeRecord.query.filter_by(user_id=g.user_id).order_by(MistakeRecord.created_at.desc()).limit(500).all()
    return jsonify(items=[dict(id=x.source_id,subject=x.subject,topic=x.topic,prompt=x.prompt,answer=x.answer,
        resolved=x.resolved,status=x.status,times_missed=x.times_missed,last_review_answer=x.last_review_answer,
        is_historical=x.is_historical,created_at=x.created_at.isoformat()) for x in rows])

@api.patch("/me/notes/<int:note_id>")
@require_user
def update_note(note_id):
    item=Note.query.filter_by(id=note_id,user_id=g.user_id).first_or_404()
    data=request.get_json(silent=True) or {}
    if "title" in data:
        if not isinstance(data["title"],str) or not data["title"].strip() or len(data["title"])>200:return jsonify(error="Некорректный заголовок"),400
        item.title=data["title"].strip()
    if "content" in data:
        if not isinstance(data["content"],str) or len(data["content"])>50000:return jsonify(error="Некорректное содержимое"),400
        item.content=data["content"]
    db.session.commit()
    db.session.add(UserActivity(user_id=g.user_id,event_key=str(uuid4()),event_type="note",payload={"id":item.id,"title":item.title,"content":item.content,"deleted":False}))
    db.session.commit(); return jsonify(id=item.id,title=item.title,content=item.content)

@api.delete("/me/notes/<int:note_id>")
@require_user
def delete_note(note_id):
    item=Note.query.filter_by(id=note_id,user_id=g.user_id).first_or_404()
    db.session.delete(item)
    db.session.add(UserActivity(user_id=g.user_id,event_key=str(uuid4()),event_type="note",payload={"id":note_id,"deleted":True}))
    db.session.commit(); return "",204

# Each grant covers only the decorated operation, including its HTTP method.
_MANAGER_OPERATIONS = frozenset("""
    admin_users admin_user_detail admin_user_xp_history admin_user_avatar admin_user_activity
    admin_audience admin_achievements admin_xp_ledger cms_platform site_analytics
    admin_notification_history create_admin_notification
    admin_subjects admin_topics admin_lessons admin_create_lesson admin_update_lesson
    cms_index cms_detail cms_write
    list_exams create_exam edit_exam archive_exam exam_candidates
    list_flashcards get_flashcard create_flashcard update_flashcard delete_flashcard
    assessment_workspace
""".split())


def _manager_allowed(operation, kind):
    if operation in {"cms_detail", "cms_write"}:
        return kind == "lesson"
    if operation == "upload_question_illustration":
        return request.url_rule.rule == "/api/v1/admin/flashcards/image"
    if operation == "assessment_workspace":
        return kind in {"exams", "flashcards"}
    return operation in _MANAGER_OPERATIONS


def require_admin(fn):
    @wraps(fn)
    @require_user
    def wrapped(*args, **kwargs):
        role = getattr(g, "user_role", None)
        allowed = role == "admin" or (role == "manager" and _manager_allowed(fn.__name__, kwargs.get("kind")))
        if not allowed or not getattr(g, "user_is_active", False):
            return jsonify(error="Недостаточно прав"), 403
        return fn(*args, **kwargs)
    return wrapped

@api.patch("/me")
@require_user
def update_profile():
    data = request.get_json(silent=True) or {}
    user = Profile.query.get(g.user_id)
    if user is None:
        user = Profile(id=g.user_id, email=g.user_email)
        db.session.add(user)
    if "username" in data:
        name = data["username"]
        if not _valid_username(name):
            return jsonify(error="Никнейм должен содержать 3–32 латинские буквы, цифры или символы . _ -"), 400
        name=name.strip()
        existing=Profile.query.filter(db.func.lower(Profile.username)==name.lower(),Profile.id!=g.user_id).first()
        if existing:return jsonify(error="Этот никнейм уже занят"),409
        user.username = name
    if "avatar_url" in data:
        return jsonify(error="Загрузите фотографию через раздел профиля сайта"), 400
    if "birth_date" in data:
        value=data["birth_date"]
        try:
            parsed=date.fromisoformat(value) if isinstance(value,str) and value else None
            if parsed and (parsed<date(1900,1,1) or parsed>date.today()):raise ValueError
            user.birth_date=parsed
        except ValueError:return jsonify(error="Укажите корректную дату рождения"),400
    if "country_code" in data:
        country=data["country_code"]
        if country is not None and not valid_country_code(country):
            return jsonify(error="Выберите страну из списка"),400
        user.country_code=country
    for field,limit in (("education",120),("study_course",80)):
        if field in data:
            value=data[field]
            if not isinstance(value,str) or len(value.strip())>limit:return jsonify(error="Проверьте поля образования и курса"),400
            setattr(user,field,canonical_education(value) if field=="education" else value.strip())
    if "education" in data and "study_course" not in data and not valid_education_course(user.education,user.study_course):
        user.study_course=""
    if ("education" in data or "study_course" in data) and user.education and user.study_course and not valid_education_course(user.education,user.study_course):
        return jsonify(error="Выберите подходящий класс или курс для уровня образования"),400
    if data.get("onboarding_completed") is True:
        setting=UserSetting.query.get(g.user_id); pet=UserPet.query.get(g.user_id)
        prefs=(setting.preferences or {}) if setting else {}
        if not (user.username and user.birth_date and user.country_code and user.education and
                valid_education_course(user.education,user.study_course) and
                setting and setting.pet in {"Луми","Луна","Искра","Пиксель"} and pet and
                prefs.get("math_level") in {"Начальный","Средний","Продвинутый"}):
            return jsonify(error="Заполните профиль, выберите питомца и уровень математики"),400
        user.onboarding_completed=True
    try:db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify(error="Этот никнейм уже занят"),409
    db.session.add(UserActivity(user_id=g.user_id,event_key=str(uuid4()),event_type="profile",payload={"username":user.username,"avatar_url":user.avatar_url}))
    db.session.commit()
    return jsonify(id=user.id,email=user.email,username=user.username,avatar_url=user.avatar_url,
        role=user.role,is_active=user.is_active,created_at=user.created_at.isoformat() if user.created_at else None,
        birth_date=user.birth_date.isoformat() if user.birth_date else None,education=user.education,study_course=user.study_course,country_code=user.country_code,
        onboarding_completed=user.onboarding_completed)


@api.post("/me/avatar")
@limiter.limit("8/hour")
@require_user
def upload_my_avatar():
    upload=request.files.get("avatar")
    if upload is None:
        return jsonify(error="Выберите фотографию"),400
    try:
        image=process_image(upload.stream.read(4*1024*1024+1))
    except ValueError as error:
        return jsonify(error=str(error)),400
    path=f"{g.user_id}/{uuid4().hex}.jpg"
    user=db.session.get(Profile,g.user_id)
    if user is None:return jsonify(error="Профиль не найден"),404
    # The upload is an external HTTP call; release the read transaction first.
    db.session.remove()
    try:
        storage_request("POST",path,image)
    except ValueError as error:
        return jsonify(error=str(error)),400
    except AvatarStorageError as error:
        current_app.logger.warning("Avatar upload failed type=%s", type(error).__name__)
        return jsonify(error="Не удалось сохранить фотографию. Проверьте соединение и попробуйте позже."),503
    try:
        user=db.session.get(Profile,g.user_id)
    except SQLAlchemyError:
        db.session.rollback()
        try:
            storage_request("DELETE",path)
        except AvatarStorageError as cleanup_error:
            current_app.logger.warning(
                "New avatar cleanup failed after profile reload failure type=%s",
                type(cleanup_error).__name__,
            )
        raise
    if user is None:
        try:storage_request("DELETE",path)
        except AvatarStorageError:current_app.logger.warning("New avatar cleanup deferred after missing profile")
        return jsonify(error="Профиль не найден"),404
    previous_path=storage_path(user.avatar_url,g.user_id) if user.avatar_url else None
    user.avatar_url=f"storage:{avatar_bucket()}/{path}"
    db.session.add(UserActivity(user_id=g.user_id,event_key=str(uuid4()),event_type="profile",
                                payload={"avatar_url":user.avatar_url}))
    try:db.session.commit()
    except Exception:
        db.session.rollback()
        try:storage_request("DELETE",path)
        except AvatarStorageError:current_app.logger.warning("Avatar rollback cleanup deferred")
        raise
    if previous_path:
        try:storage_request("DELETE",previous_path)
        except AvatarStorageError:current_app.logger.warning("Old avatar cleanup deferred")
    return jsonify(avatar_url=user.avatar_url)


@api.get("/me/avatar")
@require_user
def get_my_avatar():
    user=db.session.get(Profile,g.user_id)
    if user is None or not user.avatar_url:return jsonify(error="Фотография не установлена"),404
    avatar_url=user.avatar_url
    path=storage_path(avatar_url,g.user_id)
    if path is None:return jsonify(error="Старый внешний аватар не доступен через приватное хранилище"),404
    version=hashlib.sha256(avatar_url.encode("utf-8")).hexdigest()
    if request.headers.get("If-None-Match", "").strip('"')==version:
        response=make_response("",304)
    else:
        # Do not keep a DB connection checked out while Storage serves the file.
        db.session.remove()
        try:
            response=make_response(storage_request("GET",path))
        except AvatarStorageError as error:
            current_app.logger.warning("Avatar download failed type=%s", type(error).__name__)
            return jsonify(error="Не удалось загрузить фотографию. Проверьте соединение и попробуйте позже."),503
        response.headers["Content-Type"]="image/jpeg"
    response.headers["ETag"]=f'"{version}"'
    response.headers["Cache-Control"]="private, max-age=300"
    return response


@api.delete("/me/avatar")
@limiter.limit("12/hour")
@require_user
def delete_my_avatar():
    user=db.session.get(Profile,g.user_id)
    if user is None:return jsonify(error="Профиль не найден"),404
    previous_url=user.avatar_url
    path=storage_path(previous_url,g.user_id) if previous_url else None
    db.session.remove()
    try:
        if path:storage_request("DELETE",path)
    except AvatarStorageError as error:
        current_app.logger.warning("Avatar delete failed type=%s", type(error).__name__)
        return jsonify(error="Не удалось удалить фотографию. Попробуйте позже."),503
    user=db.session.get(Profile,g.user_id)
    if user is None:return "",204
    # A concurrent upload may have replaced the photo while Storage was deleting
    # the old object. Preserve that newer profile value.
    if user.avatar_url!=previous_url:return "",204
    user.avatar_url=None
    db.session.add(UserActivity(user_id=g.user_id,event_key=str(uuid4()),event_type="profile",
                                payload={"avatar_url":None}))
    db.session.commit()
    return "",204

@api.get("/me/settings")
@require_user
def get_settings():
    item = UserSetting.query.get(g.user_id)
    pet=UserPet.query.get(g.user_id)
    selected=pet.pet_type if pet else (item.pet if item else "Луми")
    return jsonify(pet=selected,pet_name=pet.display_name if pet else selected,pet_state=pet.state if pet else {},preferences=normalize_shared_preferences(item.preferences or {}) if item else {},pet_saved=bool(item and pet),mode_saved=bool(item and (item.preferences or {}).get("desktop_mode")),math_level=(item.preferences or {}).get("math_level") if item else None,
                   learning_position=(item.preferences or {}).get("learning_position") if item else None)

@api.patch("/me/settings")
@require_user
def update_settings():
    data = request.get_json(silent=True) or {}
    Profile.query.filter_by(id=g.user_id).with_for_update().one()
    item = UserSetting.query.get(g.user_id) or UserSetting(user_id=g.user_id)
    if "pet" in data:
        if data["pet"] not in {"Луми","Луна","Искра","Пиксель"}:
            return jsonify(error="Некорректный питомец"), 400
        item.pet = data["pet"]
        pet=UserPet.query.get(g.user_id) or UserPet(user_id=g.user_id)
        previous_type=pet.pet_type
        pet.pet_type=data["pet"]
        if isinstance(data.get("pet_name"),str):pet.display_name=data["pet_name"][:80]
        elif not pet.display_name or pet.display_name==previous_type:pet.display_name=pet.pet_type
        if isinstance(data.get("pet_state"),dict):pet.state=data["pet_state"]
        db.session.add(pet)
    if "preferences" in data:
        if not isinstance(data["preferences"], dict):
            return jsonify(error="Настройки должны быть объектом"), 400
        prefs=normalize_shared_preferences(data["preferences"])
        if "desktop_mode" in prefs and prefs["desktop_mode"] not in {"Лёгкий режим","Ускоренный курс","Интенсивный вызов"}:return jsonify(error="Выберите существующий режим обучения"),400
        if "math_level" in prefs and prefs["math_level"] not in {"Начальный","Средний","Продвинутый"}:return jsonify(error="Выберите уровень математики"),400
        item.preferences = {**(item.preferences or {}),**prefs}
    db.session.add(item)
    pet=UserPet.query.get(g.user_id)
    db.session.add(UserActivity(user_id=g.user_id,event_key=str(uuid4()),event_type="settings",payload={
        "pet":item.pet,"pet_name":pet.display_name if pet else "Луми","pet_state":pet.state if pet else {},"preferences":item.preferences}))
    db.session.commit()
    return jsonify(pet=item.pet, preferences=normalize_shared_preferences(item.preferences or {}))

def account_stats():
    xp = db.session.query(db.func.coalesce(db.func.sum(XpEvent.amount), 0)).filter_by(user_id=g.user_id).scalar()
    completed = (db.session.query(db.func.count(UserProgress.id)).join(Topic,UserProgress.topic_id==Topic.id)
        .join(Subject,Topic.subject_id==Subject.id).filter(UserProgress.user_id==g.user_id,UserProgress.completed.is_(True),
            Topic.is_active.is_(True),Subject.is_active.is_(True)).scalar() or 0)
    completed_lessons=UserLessonProgress.query.filter_by(user_id=g.user_id).count()
    answer_states=latest_answer_states()
    total,correct=len(answer_states),sum(int(answer.is_correct) for answer,_ in answer_states)
    answer_attempts=UserAnswer.query.filter_by(user_id=g.user_id).count()
    exam_rows=ExamResult.query.filter_by(user_id=g.user_id).all()
    average_exam=round(sum(float(row.score or 0) for row in exam_rows)/len(exam_rows),1) if exam_rows else None
    achievement_count=UserAchievement.query.filter_by(user_id=g.user_id).count()
    return dict(xp=int(xp), level=int(xp)//100+1, completed_topics=completed,
                   verified_answers=total, verified_correct=correct,verified_incorrect=total-correct,
                   answered=answer_attempts+HistoricalAttempt.query.filter_by(user_id=g.user_id).count(), accuracy=round(correct*100/total, 1) if total else None,
                   exams=len(exam_rows),average_exam_score=average_exam,achievements=achievement_count,completed_lessons=completed_lessons)


@api.get("/me/stats")
@require_user
def stats():
    return jsonify(account_stats())


@api.get("/me/subject-stats")
@require_user
def subject_stats():
    progress = dict(db.session.query(UserProgress.subject_id, db.func.count(UserProgress.id))
                    .join(Topic,UserProgress.topic_id==Topic.id).join(Subject,Topic.subject_id==Subject.id)
                    .filter(UserProgress.user_id==g.user_id,UserProgress.completed.is_(True),Topic.is_active.is_(True),Subject.is_active.is_(True))
                    .group_by(UserProgress.subject_id).all())
    topic_subject=dict(db.session.query(Topic.id,Topic.subject_id).all())
    verified={}
    for answer,question in latest_answer_states():
        subject=topic_subject[question.topic_id]
        total,correct=verified.get(subject,(0,0))
        verified[subject]=(total+1,correct+int(answer.is_correct))
    items = []
    for subject in Subject.query.filter_by(is_active=True).order_by(Subject.position):
        total, correct = verified.get(subject.id, (0, 0))
        items.append(dict(id=subject.id, name=subject.name, completed_topics=progress.get(subject.id, 0),
                          verified_answers=total, verified_correct=correct))
    return jsonify(items=items)

@api.get("/subjects")
def subjects():
    rows = Subject.query.filter_by(is_active=True).order_by(Subject.position).all()
    lang=content_language(request.args.get("lang"))
    return jsonify(items=[translated(dict(id=x.id,name=x.name,description=x.description),x.translations,lang,("name","description")) for x in rows])

@api.get("/subjects/<subject_id>/topics")
def subject_topics(subject_id):
    if not Subject.query.filter_by(id=subject_id, is_active=True).first():
        return jsonify(items=[])
    rows = Topic.query.filter_by(subject_id=subject_id,is_active=True).order_by(Topic.position).all()
    lang=content_language(request.args.get("lang"))
    return jsonify(items=[translated(dict(id=x.id,name=x.name,description=x.description,content_status=x.content_status),x.translations,lang,("name","description")) for x in rows])

@api.get("/topics/<topic_id>")
def topic_detail(topic_id):
    topic = Topic.query.get_or_404(topic_id)
    if not topic.is_active or not Subject.query.filter_by(id=topic.subject_id, is_active=True).first():
        return jsonify(error="Тема недоступна"),404
    lessons = Lesson.query.filter_by(topic_id=topic_id,is_published=True).order_by(Lesson.position).all()
    lang=content_language(request.args.get("lang"))
    topic_payload=translated(dict(id=topic.id,subject_id=topic.subject_id,name=topic.name,
                   description=topic.description,content_status=topic.content_status),topic.translations,lang,("name","description"))
    topic_payload["lessons"]=[translated(dict(id=x.id,title=x.title,content=x.content),x.translations,lang,("title","content")) for x in lessons]
    return catalog_response(topic_payload)

@api.get("/topics/<topic_id>/questions")
def topic_questions(topic_id):
    rows = practice_questions().filter(Question.topic_id == topic_id).order_by(Question.id).all()
    return catalog_response(dict(items=[public_question(q,release_before_image=True) for q in rows]))


def catalog_response(payload):
    response = jsonify(payload)
    response.add_etag()
    response.headers["Cache-Control"] = "no-cache"
    return response.make_conditional(request)


def matching_choices(key):
    return sorted(set(key.answer.values())) if key and isinstance(key.answer, dict) else []


def public_question(question, *, release_before_image=False, resolve_image=True, exam_display_translations=False):
    options = QuestionOption.query.filter_by(question_id=question.id).order_by(QuestionOption.position).all()
    right = matching_choices(db.session.get(QuestionAnswerKey, question.id)) if question.question_type == "matching" else []
    key = db.session.get(QuestionAnswerKey, question.id) if question.question_type == "matching" else None
    image_url=question.image_url
    # Snapshot every ORM-backed value before releasing the connection for Storage I/O.
    selected=content_language(request.args.get("lang"))
    payload=dict(id=question.id, topic_id=question.topic_id, question_text=question.question_text,
                 match_prompts=sorted(key.answer) if key and isinstance(key.answer, dict) else [],
                 question_type=question.question_type, difficulty=question.difficulty, points=question.points,
                 hint=question.hint, explanation=question.explanation, image_url=image_url, formulas=question.formulas,
                 options=[dict(id=option.id, text=option.option_text, value=option.option_text) for option in options], match_choices=right)
    if exam_display_translations:
        from core.content_language import question_versions
        versions=question_versions(question.question_text,"","",payload["options"],question.translations)
        # Exam display metadata contains no grading keys, hints or explanations.
        payload["display_translations"]={
            code:{"prompt":variant["prompt"],"options":variant["options"]}
            for code,variant in versions.items()
        }
    payload=translated(payload,question.translations,selected,("question_text","hint","explanation"))
    option_labels=(question.translations or {}).get(selected,{}).get("options")
    if isinstance(option_labels,list) and len(option_labels)<=len(options):
        for option,label in zip(payload["options"],option_labels):
            if isinstance(label,str) and label.strip():option["text"]=label
    if release_before_image and image_url:
        db.session.remove()  # URL signing may make an outbound Storage request.
    if resolve_image:
        payload["image_url"]=question_image_download_url(image_url)
    return payload

@api.post("/catalog/changes")
@require_user
def catalog_changes():
    body = request.get_json(silent=True)
    known = body.get("versions", {}) if isinstance(body, dict) else {}
    if not isinstance(known,dict) or len(known)>50000:
        return jsonify(error="Некорректные версии каталога"),400
    live = set()
    changes = {}
    size = 0
    more = False
    reserved_exam_ids=db.session.query(ExamQuestion.question_id)
    published_ids = published_questions().filter(~Question.id.in_(reserved_exam_ids)).with_entities(Question.id)
    options_by_question = {}
    options = (QuestionOption.query.filter(QuestionOption.question_id.in_(published_ids.statement))
               .order_by(QuestionOption.question_id, QuestionOption.position, QuestionOption.id))
    for option in options:
        options_by_question.setdefault(option.question_id, []).append(option.option_text)
    for model, published in ((Lesson,Lesson.is_published),(Question,Question.is_active)):
        query=db.session.query(model, Topic, Subject).select_from(model).join(Topic,model.topic_id==Topic.id).join(
            Subject,Topic.subject_id==Subject.id).filter(published.is_(True),Topic.is_active.is_(True),Subject.is_active.is_(True))
        if model is Question:
            query=query.filter(~Question.id.in_(reserved_exam_ids))
        rows = query.order_by(
                Subject.position, Topic.position, Lesson.position if model is Lesson else Question.id, model.id).all()
        for item,topic,subject in rows:
            key=model.__tablename__+":"+item.id
            live.add(key)
            record = dict(id=item.id, topic=topic.name, topic_id=topic.id, subject=subject.name, subject_id=subject.id,
                          topic_translations=topic.translations or {},subject_translations=subject.translations or {},
                          translations=item.translations or {},position=item.position if model is Lesson else 0)
            if model is Lesson:
                record.update(title=item.title,content=item.content)
            else:
                record.update(title=item.question_text,kind=item.question_type,hint=item.hint,image=item.image_url,
                    formulas=item.formulas,options=options_by_question.get(item.id, []))
                if item.question_type == "matching":
                    record["match_choices"] = matching_choices(db.session.get(QuestionAnswerKey, item.id))
            encoded=json.dumps(record,sort_keys=True,ensure_ascii=False).encode()
            version=hashlib.sha256(encoded).hexdigest()
            if known.get(key)==version:continue
            if size and size+len(encoded)>1800000:
                more=True
                continue
            size+=len(encoded)
            changes[key]=dict(version=version,record=record)
    if any(change["record"].get("image") for change in changes.values()):
        db.session.remove()
        for change in changes.values():
            record=change["record"]
            if "image" in record:
                record["image"]=question_image_download_url(record["image"])
    return jsonify(changes=changes,removed=sorted(set(known)-live),more=more)


def published_questions():
    return (Question.query.join(Topic, Question.topic_id == Topic.id)
            .join(Subject, Topic.subject_id == Subject.id)
            # Avoid selecting the optional title column on older deployments
            # while learner and sync endpoints remain compatible.
            .options(load_only(Question.id, Question.topic_id, Question.question_text,
                               Question.question_type, Question.difficulty, Question.explanation,
                               Question.points, Question.is_active, Question.hint, Question.image_url,
                               Question.formulas, Question.translations, Question.created_by, Question.created_at,
                               Question.updated_at))
            .filter(Question.is_active.is_(True), Topic.is_active.is_(True), Subject.is_active.is_(True)))


def practice_questions():
    """Published learner questions that are not reserved for an official exam."""
    reserved = db.session.query(ExamQuestion.question_id).filter(ExamQuestion.question_id == Question.id)
    return published_questions().filter(~reserved.exists())


def published_lessons():
    return (Lesson.query.join(Topic, Lesson.topic_id == Topic.id)
            .join(Subject, Topic.subject_id == Subject.id)
            .filter(Lesson.is_published.is_(True), Topic.is_active.is_(True), Subject.is_active.is_(True)))


_NUMERIC_ANSWER = re.compile(r"[+-]?(?:[0-9]+(?:[.,][0-9]*)?|[.,][0-9]+)(?:/[0-9]+|[eE][+-]?[0-9]{1,3})?")


def parse_numeric_answer(value):
    if type(value) not in (str, int, float):
        raise ValueError("Not a numeric answer")
    text = str(value).strip()
    if len(text) > 120 or not _NUMERIC_ANSWER.fullmatch(text):
        raise ValueError("Not a numeric answer")
    return Fraction(text.replace(",", "."))


def check_answer(question, submitted, *, key=None, pinned_options=None):
    if key is None:
        key = db.session.get(QuestionAnswerKey, question.id)
    if key is None:
        return False
    expected=key.answer
    def find_option(value):
        if pinned_options is not None:
            return next((SimpleNamespace(option_text=option.get("value",option["text"])) for option in pinned_options
                         if str(value) in (str(option["id"]), option.get("value",option["text"]))), None)
        option=QuestionOption.query.filter_by(question_id=question.id,option_text=str(value)).first()
        if option is None and re.fullmatch(r"[0-9]{1,9}", str(value)):
            option=QuestionOption.query.filter_by(question_id=question.id,id=int(value)).first()
        return option
    if question.question_type=="choice":
        if type(submitted) not in (str, int):return False
        option=find_option(submitted)
        return (option.option_text==str(expected)) if option else str(submitted)==str(expected)
    if question.question_type=="multi_choice":
        if not isinstance(submitted,list) or len(submitted)>50:return False
        chosen=[]
        for value in submitted:
            if type(value) not in (str, int):return False
            option=find_option(value)
            chosen.append(option.option_text if option else str(value))
        return sorted(chosen)==sorted(map(str,expected if isinstance(expected,list) else [expected]))
    if question.question_type=="numeric":
        try:
            tolerance = float(key.validator.split(":",1)[1]) if key.validator.startswith("numeric:") else 1e-6
            if not math.isfinite(tolerance) or tolerance < 0:
                return False
            return abs(parse_numeric_answer(submitted) - parse_numeric_answer(expected)) <= Fraction(str(tolerance))
        except (ValueError, ZeroDivisionError):
            return False
    if question.question_type=="short_text":
        return (isinstance(submitted,str) and
                " ".join(submitted.casefold().split())==" ".join(str(expected).casefold().split()))
    if question.question_type == "matching":
        return isinstance(submitted, dict) and isinstance(expected, dict) and submitted == expected
    if question.question_type == "fill_blank":
        answers = expected if isinstance(expected, list) else [expected]
        values = submitted if isinstance(submitted, list) else [submitted]
        def normalize(value):
            return " ".join(value.casefold().split())
        return len(values) == len(answers) and all(
            isinstance(a, str) and isinstance(b, str) and normalize(a) == normalize(b)
            for a, b in zip(values, answers)
        )
    return False


def grade_desktop_exam_answer(detail):
    """Grade a legacy Desktop snapshot only when its published prompt is identifiable."""
    if not isinstance(detail.get("question_id"), str) or not isinstance(detail.get("prompt"), str):
        return None
    question_id, prompt = detail["question_id"], detail["prompt"]
    current = published_questions().filter(Question.id == question_id).first()
    previous = [row.snapshot for row in ContentRevision.query.filter_by(kind="question", material_id=question_id)
                .filter(ContentRevision.action.in_(("baseline", "publish")))
                .order_by(ContentRevision.id.desc()).limit(20) if row.snapshot.get("question_text") == prompt]
    answer = detail["answer"]
    options = detail.get("options")
    options = {str(item["id"]): item["text"] for item in options
               if isinstance(item, dict) and "id" in item and isinstance(item.get("text"), str)} if isinstance(options, list) else {}
    if isinstance(answer, str):
        choice_answer = options.get(answer, answer)
    elif isinstance(answer, list):
        choice_answer = [options.get(str(value), value) for value in answer]
    else:
        choice_answer = answer
    if current is not None and current.question_text == prompt:
        key = db.session.get(QuestionAnswerKey, question_id)
        if key is None:
            return None
        if any(row.get("answer_key") != key.answer or row.get("question_type") != current.question_type
               for row in previous):
            return None
        submitted = choice_answer if current.question_type in ("choice", "multi_choice") else answer
        return current, check_answer(current, submitted, key=key)
    if not previous or not db.session.query(Question.id).filter_by(id=question_id).first():
        return None
    snapshot = previous[0]
    if any(any(row.get(key) != snapshot.get(key) for key in ("answer_key", "question_type", "points"))
           for row in previous[1:]):
        return None
    old = SimpleNamespace(id=question_id, question_type=snapshot["question_type"], points=snapshot.get("points", 1),
                          explanation=snapshot.get("explanation", ""))
    key = SimpleNamespace(answer=snapshot["answer_key"], validator="builtin")
    pinned_options = [dict(id=index, text=value) for index, value in enumerate(snapshot.get("options", []))]
    submitted = choice_answer if old.question_type in ("choice", "multi_choice") else answer
    return old, check_answer(old, submitted, key=key, pinned_options=pinned_options)


@api.post("/exams/start")
@require_user
@limiter.limit("10 per minute")
def start_catalog_exam():
    payload = request.get_json(silent=True) or {}
    subject_id = payload.get("subject_id")
    if not isinstance(subject_id, str):
        return jsonify(error="Выберите дисциплину"), 400
    subject = db.session.get(Subject, subject_id)
    if not subject or not subject.is_active:
        return jsonify(error="Дисциплина недоступна"), 404
    # Use only exam-reserved questions: practice questions have offline answer keys.
    reserved_ids=db.session.query(ExamQuestion.question_id)
    rows = (published_questions().filter(Subject.id == subject_id,Question.id.in_(reserved_ids))
            .join(QuestionAnswerKey, QuestionAnswerKey.question_id == Question.id)
            .add_entity(QuestionAnswerKey).with_for_update(of=Question, read=True).all())
    if len(rows) < 15 or len({question.topic_id for question, _ in rows}) < 2:
        return jsonify(error="Для экзамена нужно не менее 15 вопросов из двух тем"), 409
    rng = SystemRandom()
    first = rng.choice(rows)
    second = rng.choice([row for row in rows if row[0].topic_id != first[0].topic_id])
    picked = [first, second] + rng.sample([row for row in rows if row not in (first, second)], 13)
    rng.shuffle(picked)
    exam_id = str(uuid4())
    questions, grading = [], {}
    for question, key in picked:
        # Materialize the grading snapshot before releasing the row locks.
        public = public_question(question, resolve_image=False, exam_display_translations=True)
        questions.append(public)
        grading[question.id] = {**public, "answer": key.answer, "validator": key.validator,
                                "explanation": question.explanation}
    subject_name=subject.name
    db.session.remove()
    for public in questions:
        public["image_url"]=question_image_download_url(public["image_url"])
        grading[public["id"]]["image_url"]=public["image_url"]
        public.pop("explanation",None)
        public.pop("hint",None)
    if len(json.dumps(questions, ensure_ascii=True).encode()) > 3500000:
        return jsonify(error="Иллюстрации выбранных вопросов слишком велики. Повторите выбор или уменьшите изображения"), 409
    db.session.add(SyncEvent(user_id=g.user_id, event_key="exam-start:" + exam_id, event_type="exam_started",
                             payload={"subject": subject_name, "grading": grading}))
    db.session.commit()
    return jsonify(id=exam_id, questions=questions), 201

@api.post("/attempts")
@require_user
@limiter.limit("60 per minute")
def submit_attempt():
    data=request.get_json(silent=True) or {}
    key=request.headers.get("Idempotency-Key", "")
    if not isinstance(data, dict):
        return jsonify(error="Передайте объект попытки"), 400
    qid, answer=data.get("question_id"), data.get("answer")
    if not key or len(key)>128 or key.startswith(("exam:", "exam-start:")) or not isinstance(qid,str) or answer is None:
        return jsonify(error="Нужны Idempotency-Key, вопрос и ответ"),400
    Profile.query.filter_by(id=g.user_id).with_for_update().one()
    prior=SyncEvent.query.filter_by(user_id=g.user_id,event_key=key).first()
    if prior:
        if prior.event_type != "attempt" or prior.payload.get("question_id") != qid:
            return jsonify(error="Ключ повтора уже связан с другой операцией"), 409
        fields = ("question_id", "is_correct", "explanation", "xp_awarded")
        response={name: prior.payload[name] for name in fields if name in prior.payload}
        question=db.session.get(Question,qid)
        if question:response=translated(response,question.translations,request.args.get("lang"),("explanation",))
        return jsonify(response), 200
    question=practice_questions().filter(Question.id == qid).first()
    if question is None:
        return jsonify(error="Вопрос не найден"),404
    correct=check_answer(question,answer)
    result={"question_id":qid,"is_correct":correct,"explanation":question.explanation,
            "xp_awarded":question.points if correct else 0}
    db.session.add(UserAnswer(user_id=g.user_id,question_id=qid,selected_answer=answer,is_correct=correct))
    db.session.add(SyncEvent(user_id=g.user_id,event_key=key,event_type="attempt",payload=result))
    if correct:
        db.session.add(XpEvent(user_id=g.user_id,amount=question.points,reason="practice",idempotency_key=key))
    topic=Topic.query.get(question.topic_id)
    subject=Subject.query.get(topic.subject_id) if topic else None
    activity={**result,"prompt":question.question_text,"subject":subject.name if subject else "",
        "topic":topic.name if topic else "","answer":answer,"verification":"server_checked"}
    db.session.add(UserActivity(user_id=g.user_id,event_key=key,event_type="attempt",payload=activity))
    db.session.commit()
    return jsonify(translated(result,question.translations,request.args.get("lang"),("explanation",))),201

@api.post("/exams/submit")
@require_user
@limiter.limit("10 per minute")
def submit_exam():
    data=request.get_json(silent=True) or {}; key=request.headers.get("Idempotency-Key","")
    if not isinstance(data, dict):
        return jsonify(error="Передайте объект ответов экзамена"), 400
    answers=data.get("answers")
    if not key or len(key)>100 or not isinstance(answers,list) or not 1<=len(answers)<=100:
        return jsonify(error="Передайте Idempotency-Key и список ответов длиной от 1 до 100"),400
    Profile.query.filter_by(id=g.user_id).with_for_update().one()
    exam_id = data.get("exam_id")
    pinned = None
    if not isinstance(exam_id, str) or len(exam_id) != 36:
        return jsonify(error="Сначала начните экзамен на сервере"), 400
    start = SyncEvent.query.filter_by(user_id=g.user_id, event_key="exam-start:" + exam_id,
                                     event_type="exam_started").first()
    if start is None:
        return jsonify(error="Этот экзамен недоступен"), 404
    key, pinned = exam_id, start.payload
    prior=SyncEvent.query.filter_by(user_id=g.user_id,event_key="exam:"+key).first()
    if prior:
        if prior.event_type != "exam_submit":
            return jsonify(error="Ключ повтора уже связан с другой операцией"), 409
        return jsonify(prior.payload), 200
    settings = pinned.get("settings")
    if pinned.get("deadline") and datetime.now(timezone.utc) > datetime.fromisoformat(pinned["deadline"]):
        return jsonify(error="Время экзамена истекло"), 409
    details=[]; correct_count=0; total_points=0; earned_points=0
    seen = set()
    for index,item in enumerate(answers):
        if not isinstance(item,dict) or not isinstance(item.get("question_id"),str) or "answer" not in item:
            return jsonify(error="Каждый ответ должен содержать question_id и answer"),400
        question_id = item["question_id"]
        if question_id in seen:
            return jsonify(error="Вопросы не должны повторяться"), 400
        seen.add(question_id)
        snapshot = pinned.get("grading", {}).get(question_id)
        if snapshot is None or len(answers) != len(pinned.get("grading", {})):
            return jsonify(error="Набор ответов не совпадает с начатым экзаменом"), 400
        question = SimpleNamespace(**snapshot)
        correct = check_answer(question, item["answer"], key=question, pinned_options=question.options)
        correct_count+=int(correct);points=max(0,question.points);total_points+=points
        award=points if correct else 0;earned_points+=award
        details.append({"question_id":question.id,"prompt":question.question_text,"answer_type":question.question_type,
                        "answer":item["answer"],"is_correct":correct,"correct":correct,
                        "explanation":question.explanation,"xp_awarded":award})
        db.session.add(UserAnswer(user_id=g.user_id,question_id=question.id,selected_answer=item["answer"],is_correct=correct))
        if award:
            db.session.add(XpEvent(user_id=g.user_id,amount=award,reason="exam",idempotency_key=f"exam:{key}:{index}"[:128]))
    score=round(100*correct_count/len(answers),2)
    finished_at=datetime.now(timezone.utc)
    subject=pinned["subject"]
    grade=grade_for(correct_count,len(answers))
    result_metadata = {}
    passed = grade >= 3
    if settings:
        exam_points = round(settings["max_points"] * (earned_points / total_points if total_points else correct_count / len(answers)), 2)
        passed = exam_points >= settings["pass_points"]
        result_metadata = dict(definition_id=pinned["definition_id"], exam_points=exam_points,
                               max_points=settings["max_points"], pass_points=settings["pass_points"], passed=passed)
        details[0]["exam_settings"] = result_metadata
    if passed:
        earned_points+=50
        db.session.add(XpEvent(user_id=g.user_id,amount=50,reason="exam_pass",idempotency_key=("exam-pass:"+key)[:128]))
    result=ExamResult(user_id=g.user_id,score=score,total_questions=len(answers),correct_answers=correct_count,details=details,external_id="api:"+key,completed_at=finished_at)
    db.session.add(result)
    response={"idempotency_key":key,"score":score,"total_questions":len(answers),"correct_answers":correct_count,"xp_awarded":earned_points,"details":details,**result_metadata}
    db.session.add(SyncEvent(user_id=g.user_id,event_key="exam:"+key,event_type="exam_submit",payload=response))
    db.session.add(UserActivity(user_id=g.user_id,event_key="exam:"+key,event_type="exam",payload={"score":score,"grade":grade,"total":len(answers),"correct":correct_count,"xp_awarded":earned_points,"results":details,"finished_at":finished_at.isoformat(),"subject":subject,"verification":"server_checked"}))
    db.session.commit();return jsonify(response),201

@api.get("/admin/users")
@require_admin
def admin_users():
    query=Profile.query
    role=request.args.get("role")
    if role in ("admin","manager"):query=query.filter_by(role=role)
    elif role=="user":query=query.filter(~Profile.role.in_(("admin","manager")))
    status=request.args.get("status")
    if status=="active":query=query.filter_by(is_active=True)
    elif status=="blocked":query=query.filter_by(is_active=False)
    term=request.args.get("q","").strip()[:160]
    if term:
        pattern=f"%{term}%"
        query=query.filter(db.or_(Profile.id.ilike(pattern),Profile.email.ilike(pattern),
                                  Profile.username.ilike(pattern)))
    page=max(1,request.args.get("page",1,type=int))
    page_size=min(100,max(10,request.args.get("page_size",25,type=int)))
    sort=request.args.get("sort","created")
    sort_fields={"created":Profile.created_at,"username":Profile.username,"email":Profile.email}
    if sort=="xp":
        xp_sort=(db.session.query(XpEvent.user_id.label("user_id"),db.func.sum(XpEvent.amount).label("total_xp"))
                 .group_by(XpEvent.user_id).subquery())
        query=query.outerjoin(xp_sort,xp_sort.c.user_id==Profile.id)
        column=db.func.coalesce(xp_sort.c.total_xp,0)
    elif sort=="activity":
        activity_sort=(db.session.query(UserActivity.user_id.label("user_id"),
                       db.func.max(UserActivity.occurred_at).label("last_activity"))
                       .group_by(UserActivity.user_id).subquery())
        query=query.outerjoin(activity_sort,activity_sort.c.user_id==Profile.id)
        column=activity_sort.c.last_activity
    else:
        column=sort_fields.get(sort,Profile.created_at)
    order=column.asc() if request.args.get("direction")=="asc" else column.desc()
    total=query.count()
    rows=query.order_by(order,Profile.id).offset((page-1)*page_size).limit(page_size).all()
    ids=[row.id for row in rows]
    pets={p.user_id:p for p in UserPet.query.filter(UserPet.user_id.in_(ids)).all()} if ids else {}
    settings={s.user_id:s for s in UserSetting.query.filter(UserSetting.user_id.in_(ids)).all()} if ids else {}
    xp_by_user=dict(db.session.query(XpEvent.user_id,db.func.coalesce(db.func.sum(XpEvent.amount),0))
        .filter(XpEvent.user_id.in_(ids)).group_by(XpEvent.user_id).all()) if ids else {}
    activity_by_user=dict(db.session.query(UserActivity.user_id,db.func.max(UserActivity.occurred_at))
        .filter(UserActivity.user_id.in_(ids)).group_by(UserActivity.user_id).all()) if ids else {}
    items=[dict(id=row.id,email=row.email,username=row.username,avatar_url=row.avatar_url,role=_public_role(row.role),is_active=row.is_active,
        created_at=row.created_at.isoformat() if row.created_at else None,
        onboarding_completed=row.onboarding_completed,
        pet=(pets.get(row.id).display_name if pets.get(row.id) else
             (settings.get(row.id).pet if settings.get(row.id) else None)),
        xp=int(xp_by_user.get(row.id,0)),level=max(0,int(xp_by_user.get(row.id,0)))//100+1,
        last_activity=activity_by_user.get(row.id).isoformat() if activity_by_user.get(row.id) else None)
        for row in rows]
    # Only plain dictionaries/scalars survive the session boundary.
    db.session.remove()
    auth_users=_supabase_auth_users()
    for item in items:
        item["email_confirmed_at"]=(auth_users.get(item["id"]) or {}).get("email_confirmed_at") if auth_users is not None else None
    return jsonify(items=items,email_verification_available=auth_users is not None,
                   page=page,page_size=page_size,total=total)

@api.get("/admin/overview")
@require_admin
def admin_overview():
    now=datetime.now(timezone.utc)
    reporting_zone=ZoneInfo("Asia/Almaty")
    today_start=now.astimezone(reporting_zone).replace(hour=0,minute=0,second=0,microsecond=0).astimezone(timezone.utc)
    total,onboarded,active,registrations_today,registrations_7d,registrations_30d=db.session.query(
        db.func.count(Profile.id),
        db.func.coalesce(db.func.sum(case((Profile.onboarding_completed.is_(True),1),else_=0)),0),
        db.func.coalesce(db.func.sum(case((Profile.is_active.is_(True),1),else_=0)),0),
        db.func.coalesce(db.func.sum(case((Profile.created_at>=today_start,1),else_=0)),0),
        db.func.coalesce(db.func.sum(case((Profile.created_at>=now-timedelta(days=7),1),else_=0)),0),
        db.func.coalesce(db.func.sum(case((Profile.created_at>=now-timedelta(days=30),1),else_=0)),0),
    ).one()
    active_row=db.session.query(
        db.func.count(db.distinct(case((UserActivity.occurred_at>=today_start,UserActivity.user_id),else_=None))),
        db.func.count(db.distinct(case((UserActivity.occurred_at>=now-timedelta(days=7),UserActivity.user_id),else_=None))),
        db.func.count(db.distinct(case((UserActivity.occurred_at>=now-timedelta(days=30),UserActivity.user_id),else_=None))),
    ).one()
    active_today,active_7d,active_30d=(int(value or 0) for value in active_row)
    xp=int(db.session.query(db.func.coalesce(db.func.sum(XpEvent.amount),0)).scalar() or 0)
    xp_by_profile=(db.session.query(Profile.id.label("user_id"),
        db.func.coalesce(db.func.sum(XpEvent.amount),0).label("total_xp"))
        .outerjoin(XpEvent,XpEvent.user_id==Profile.id).group_by(Profile.id).subquery())
    xp_distribution_row=db.session.query(
        db.func.coalesce(db.func.sum(case((xp_by_profile.c.total_xp<100,1),else_=0)),0),
        db.func.coalesce(db.func.sum(case((xp_by_profile.c.total_xp.between(100,499),1),else_=0)),0),
        db.func.coalesce(db.func.sum(case((xp_by_profile.c.total_xp.between(500,999),1),else_=0)),0),
        db.func.coalesce(db.func.sum(case((xp_by_profile.c.total_xp>=1000,1),else_=0)),0),
    ).one()
    computed_level=cast(xp_by_profile.c.total_xp/100,Integer)+1
    level_expr=case((computed_level<1,1),else_=computed_level)
    level_distribution=[dict(level=int(level),users=int(count)) for level,count in db.session.query(
        level_expr.label("level"),db.func.count(xp_by_profile.c.user_id)).group_by(level_expr).order_by(level_expr).limit(100).all()]
    drafts=None
    if sa_inspect(db.session.connection()).has_table("content_revisions"):
        latest_revisions=(db.session.query(db.func.max(ContentRevision.id).label("revision_id"))
                          .group_by(ContentRevision.kind,ContentRevision.material_id).subquery())
        drafts=(db.session.query(db.func.count(ContentRevision.id))
                .join(latest_revisions,ContentRevision.id==latest_revisions.c.revision_id)
                .filter(ContentRevision.action=="draft").scalar() or 0)
    # Counts and draft metrics are materialized before the external Auth lookup.
    db.session.remove()
    auth_users=_supabase_auth_users()
    confirmed=sum(1 for item in auth_users.values() if item.get("email_confirmed_at")) if auth_users is not None else None
    verified_total=len(auth_users) if auth_users is not None else None
    practice_answers,practice_correct=db.session.query(
        db.func.count(UserAnswer.id),
        db.func.coalesce(db.func.sum(case((UserAnswer.is_correct.is_(True),1),else_=0)),0),
    ).one()
    practice_answers,practice_correct=int(practice_answers or 0),int(practice_correct or 0)
    exam_count,average_exam_score=db.session.query(
        db.func.count(ExamResult.id),db.func.avg(ExamResult.score)
    ).one()
    return jsonify(users_total=verified_total if verified_total is not None else int(total or 0),
        users_source="supabase_auth" if auth_users is not None else "profiles_only",
        users_active=int(active or 0),users_active_today=active_today,users_active_7d=active_7d,users_active_30d=active_30d,
        users_onboarded=int(onboarded or 0),
        users_unconfirmed=(verified_total-confirmed if confirmed is not None else None),users_confirmed=confirmed,
        registrations_today=int(registrations_today or 0),registrations_7d=int(registrations_7d or 0),registrations_30d=int(registrations_30d or 0),
        registrations_recent=int(registrations_7d or 0),active_learners=active_30d,total_xp=xp,
        xp_distribution=[dict(range=label,users=int(value or 0)) for label,value in zip(("0–99","100–499","500–999","1000+"),xp_distribution_row)],
        level_distribution=level_distribution,
        completed_topics=UserProgress.query.filter_by(completed=True).count(),exam_count=int(exam_count or 0),
        average_exam_score=round(float(average_exam_score),1) if average_exam_score is not None else None,
        subjects_count=Subject.query.count(),topics_count=Topic.query.count(),
        lessons_published=Lesson.query.filter_by(is_published=True).count(),
        questions_count=Question.query.count(),questions_published=Question.query.filter_by(is_active=True).count(),
        questions_archived=Question.query.filter_by(is_active=False).count(),
        exam_definitions_count=ExamDefinition.query.count(),
        exam_definitions_active=ExamDefinition.query.filter_by(archived=False).count(),
        practice_attempts=practice_answers,
        practice_accuracy=round(100*practice_correct/practice_answers,1) if practice_answers else None,
        content_drafts=drafts,
        email_verification_available=auth_users is not None,
        refreshed_at=now.isoformat(),timezone="Asia/Almaty")

@api.get("/admin/audience")
@require_admin
def admin_audience():
    """Aggregate current demographics and actual registrations, not profile history."""
    period=request.args.get("period","30")
    if period not in {"7","30","90","all"}:return jsonify(error="Выберите допустимый период"),400
    local_today=datetime.now(ZoneInfo("Asia/Almaty")).date()
    cutoff=(datetime.combine(local_today-timedelta(days=int(period)-1),datetime.min.time(),
                             tzinfo=ZoneInfo("Asia/Almaty")).astimezone(timezone.utc)
            if period!="all" else None)
    filters=[Profile.deletion_started_at.is_(None)]
    if cutoff is not None:filters.append(Profile.created_at>=cutoff)
    total=db.session.query(db.func.count(Profile.id)).filter(*filters).scalar() or 0
    def aggregate(expression,join_settings=False):
        query=db.session.query(expression,db.func.count(Profile.id)).filter(*filters)
        if join_settings:query=query.outerjoin(UserSetting,UserSetting.user_id==Profile.id)
        return [dict(value=str(value) if value not in (None,"") else "Не указано",
                     count=int(count),percent=round(count*100/total,1) if total else 0)
                for value,count in query.group_by(expression).order_by(db.func.count(Profile.id).desc()).all()]
    postgres=db.engine.dialect.name=="postgresql"
    if postgres:
        age=db.func.extract("year",db.func.age(local_today,Profile.birth_date))
    else:
        age=(db.cast(db.func.strftime("%Y","now"),Integer)-db.cast(db.func.strftime("%Y",Profile.birth_date),Integer)-
             case((db.func.strftime("%m-%d","now")<db.func.strftime("%m-%d",Profile.birth_date),1),else_=0))
    age_group=case((Profile.birth_date.is_(None),"Не указано"),(age<18,"До 18"),
                   (age<25,"18–24"),(age<35,"25–34"),(age<50,"35–49"),else_="50+")
    math_level=UserSetting.preferences["math_level"].as_string()
    education=case((db.func.lower(db.func.trim(Profile.education)).in_(("бакалавр","бакалавриат")),"Бакалавриат"),
                   (db.func.lower(db.func.trim(Profile.education)).in_(("школа","школьное","средняя школа","высшая школа")),"Школа"),
                   else_=db.func.trim(Profile.education))
    course=db.func.trim(Profile.study_course)
    education_course=case((education.is_(None),"Не указано"),(education=="","Не указано"),
                          (course.is_(None),education),(course=="",education),
                          else_=education+" — "+course)
    countries=aggregate(Profile.country_code)
    top_countries=[item["value"] for item in countries if item["value"]!="Не указано"][:6]
    country_group=case((Profile.country_code.is_(None),"Не указано"),(Profile.country_code=="","Не указано"),
                       (Profile.country_code.in_(top_countries),Profile.country_code),else_="Другие страны")
    local_created=db.func.timezone("Asia/Almaty",Profile.created_at) if postgres else Profile.created_at
    bucket=(db.func.date(db.func.date_trunc("month",local_created)) if period=="all" and postgres else
            db.func.strftime("%Y-%m-01",local_created) if period=="all" else db.func.date(local_created))
    trend=(db.session.query(bucket,country_group,db.func.count(Profile.id))
           .filter(*filters).group_by(bucket,country_group).order_by(bucket,country_group).all())
    return jsonify(period=period,timezone="Asia/Almaty",total=int(total),countries=countries,
                   ages=aggregate(age_group),education_courses=aggregate(education_course),
                   math_levels=aggregate(math_level,True),
                   registration_trend=[dict(date=str(day),country=country,count=int(count))
                                       for day,country,count in trend])


@api.get("/admin/achievements")
@require_admin
def admin_achievements():
    rows=(db.session.query(Achievement,db.func.count(UserAchievement.id))
          .outerjoin(UserAchievement,UserAchievement.achievement_id==Achievement.id)
          .group_by(Achievement.id).order_by(Achievement.name,Achievement.id).all())
    return jsonify(items=[dict(id=item.id,name=item.name,description=item.description,icon=item.icon,
                               xp_reward=item.xp_reward,condition_type=item.condition_type,
                               condition_target=item.condition_target,is_active=item.is_active,
                               earned_count=int(count)) for item,count in rows])


_ADMIN_ACHIEVEMENT_CONDITIONS={"correct_answers","solved_questions","completed_topics","completed_disciplines",
    "passed_exams","accuracy","learning_streak","total_xp","account_level"}


def _achievement_rule_error(data,existing=None):
    kind=data.get("condition_type",existing.condition_type if existing else None)
    target=data.get("condition_target",existing.condition_target if existing else None)
    if kind not in _ADMIN_ACHIEVEMENT_CONDITIONS and not (existing and kind==existing.condition_type):
        return "Выберите допустимый тип условия"
    if type(target) is not int or not 1<=target<=1000000 or (kind=="accuracy" and target>100):
        return "Укажите допустимое значение условия"
    if "is_active" in data and type(data["is_active"]) is not bool:return "Активность должна быть логическим значением"
    return None

@api.post("/admin/achievements")
@require_admin
def admin_create_achievement():
    data=request.get_json(silent=True)
    if not isinstance(data,dict):return jsonify(error="Передайте данные достижения объектом"),400
    if set(data)-{"name","description","icon","xp_reward","condition_type","condition_target","is_active"}:
        return jsonify(error="Укажите только поля достижения"),400
    key="custom-"+uuid4().hex;name=data.get("name");description=data.get("description","");icon=data.get("icon","");reward=data.get("xp_reward",0)
    if not isinstance(name,str) or not name.strip() or len(name.strip())>200:return jsonify(error="Название достижения обязательно (до 200 символов)"),400
    if not isinstance(description,str) or len(description)>5000:return jsonify(error="Описание не должно превышать 5000 символов"),400
    if not isinstance(icon,str) or len(icon)>120:return jsonify(error="Иконка не должна превышать 120 символов"),400
    if type(reward) is not int or not 0<=reward<=10000:return jsonify(error="Награда должна быть целым числом от 0 до 10000 XP"),400
    rule_error=_achievement_rule_error(data)
    if rule_error:return jsonify(error=rule_error),400
    item=Achievement(id=key,name=name.strip(),description=description.strip(),icon=icon.strip(),xp_reward=reward,
        condition_type=data["condition_type"],condition_target=data["condition_target"],is_active=data.get("is_active",True))
    db.session.add(item);db.session.add(AuditLog(actor_id=g.user_id,action="create_achievement",target_type="achievement",target_id=key));db.session.commit()
    return jsonify(id=item.id),201

@api.patch("/admin/achievements/<achievement_id>")
@require_admin
def admin_update_achievement(achievement_id):
    item=db.session.get(Achievement,achievement_id)
    if item is None:return jsonify(error="Достижение не найдено"),404
    data=request.get_json(silent=True)
    if not isinstance(data,dict) or not data or set(data)-{"name","description","icon","xp_reward","condition_type","condition_target","is_active"}:
        return jsonify(error="Укажите только поля достижения"),400
    rule_error=_achievement_rule_error(data,item)
    if rule_error:return jsonify(error=rule_error),400
    if "name" in data:
        if not isinstance(data["name"],str) or not data["name"].strip() or len(data["name"].strip())>200:return jsonify(error="Название достижения обязательно (до 200 символов)"),400
        item.name=data["name"].strip()
    if "description" in data:
        if not isinstance(data["description"],str) or len(data["description"])>5000:return jsonify(error="Описание не должно превышать 5000 символов"),400
        item.description=data["description"].strip()
    if "icon" in data:
        if not isinstance(data["icon"],str) or len(data["icon"])>120:return jsonify(error="Иконка не должна превышать 120 символов"),400
        item.icon=data["icon"].strip()
    if "xp_reward" in data:
        if type(data["xp_reward"]) is not int or not 0<=data["xp_reward"]<=10000:return jsonify(error="Награда должна быть целым числом от 0 до 10000 XP"),400
        item.xp_reward=data["xp_reward"]
    if "condition_type" in data:item.condition_type=data["condition_type"]
    if "condition_target" in data:item.condition_target=data["condition_target"]
    if "is_active" in data:item.is_active=data["is_active"]
    db.session.add(AuditLog(actor_id=g.user_id,action="update_achievement",target_type="achievement",target_id=item.id));db.session.commit()
    return jsonify(ok=True)

@api.delete("/admin/achievements/<achievement_id>")
@require_admin
def admin_delete_achievement(achievement_id):
    item=db.session.get(Achievement,achievement_id)
    if item is None:return jsonify(error="Достижение не найдено"),404
    earned_count=UserAchievement.query.filter_by(achievement_id=achievement_id).count()
    if earned_count:return jsonify(error="Нельзя удалить достижение из истории пользователей. Измените его описание или оставьте без изменений."),409
    db.session.add(AuditLog(actor_id=g.user_id,action="delete_achievement",target_type="achievement",target_id=item.id))
    db.session.delete(item);db.session.commit();return jsonify(ok=True)

@api.get("/admin/xp")
@require_admin
def admin_xp_ledger():
    query=request.args.get("q","").strip()[:160]
    page=max(1,request.args.get("page",1,type=int));page_size=min(100,max(10,request.args.get("page_size",25,type=int)))
    totals=(db.session.query(XpEvent.user_id.label("user_id"),db.func.sum(XpEvent.amount).label("xp"))
            .group_by(XpEvent.user_id).subquery())
    users=db.session.query(Profile,db.func.coalesce(totals.c.xp,0).label("xp")).outerjoin(totals,totals.c.user_id==Profile.id)
    if query:
        pattern=f"%{query}%";users=users.filter(db.or_(Profile.email.ilike(pattern),Profile.username.ilike(pattern)))
    total=users.count();ranked=users.order_by(db.desc("xp"),Profile.id).offset((page-1)*page_size).limit(page_size).all()
    overall=int(db.session.query(db.func.coalesce(db.func.sum(XpEvent.amount),0)).scalar() or 0)
    user_count=Profile.query.count();average=round(overall/user_count,1) if user_count else None
    events_before=request.args.get("events_before")
    events_query=(db.session.query(XpEvent,Profile.username,Profile.email)
                  .join(Profile,Profile.id==XpEvent.user_id))
    if events_before:
        try:
            stamp_text,event_id=events_before.rsplit("|",1)
            stamp=_legacy_datetime(stamp_text);event_id=int(event_id)
            if stamp is None or event_id<1:raise ValueError()
        except (ValueError,TypeError):return jsonify(error="Некорректный курсор XP"),400
        events_query=events_query.filter(db.or_(XpEvent.created_at<stamp,
            db.and_(XpEvent.created_at==stamp,XpEvent.id<event_id)))
    events=events_query.order_by(XpEvent.created_at.desc(),XpEvent.id.desc()).limit(11).all()
    return jsonify(total_xp=overall,average_xp=average,leaders=[dict(user_id=user.id,name=user.username or user.email,
        email=user.email,xp=int(xp or 0),level=max(0,int(xp or 0))//100+1) for user,xp in ranked],
        page=page,page_size=page_size,total=total,
        events=[dict(user_id=event.user_id,name=username or email,amount=event.amount,reason=event.reason,
                     historical=event.is_historical,created_at=event.created_at.isoformat()) for event,username,email in events[:10]],
        events_next=f"{events[9][0].created_at.isoformat()}|{events[9][0].id}" if len(events)>10 else None)

@api.get("/admin/users/<user_id>")
@require_admin
def admin_user_detail(user_id):
    user=Profile.query.get_or_404(user_id)
    xp=int(db.session.query(db.func.coalesce(db.func.sum(XpEvent.amount),0)).filter_by(user_id=user_id).scalar())
    xp_history=XpEvent.query.filter_by(user_id=user_id).order_by(XpEvent.created_at.desc(),XpEvent.id.desc()).limit(11).all()
    answer_count,correct_count=db.session.query(
        db.func.count(UserAnswer.id),
        db.func.coalesce(db.func.sum(case((UserAnswer.is_correct.is_(True),1),else_=0)),0),
    ).filter(UserAnswer.user_id==user_id).one()
    progress=UserProgress.query.filter_by(user_id=user_id).all()
    lesson_progress=UserLessonProgress.query.filter_by(user_id=user_id).order_by(UserLessonProgress.completed_at.desc()).all()
    settings=UserSetting.query.get(user_id)
    activity=UserActivity.query.filter_by(user_id=user_id).order_by(UserActivity.occurred_at.desc()).limit(200).all()
    exams=ExamResult.query.filter_by(user_id=user_id).order_by(ExamResult.completed_at.desc()).limit(100).all()
    attempts=HistoricalAttempt.query.filter_by(user_id=user_id).order_by(HistoricalAttempt.created_at.desc()).limit(100).all()
    mistakes=MistakeRecord.query.filter_by(user_id=user_id).order_by(MistakeRecord.created_at.desc()).limit(100).all()
    notes=Note.query.filter_by(user_id=user_id).order_by(Note.updated_at.desc()).limit(100).all()
    pet=UserPet.query.get(user_id)
    answers=UserAnswer.query.filter_by(user_id=user_id).order_by(UserAnswer.created_at.desc()).limit(200).all()
    earned=(db.session.query(UserAchievement,Achievement)
            .join(Achievement,Achievement.id==UserAchievement.achievement_id)
            .filter(UserAchievement.user_id==user_id)
            .order_by(UserAchievement.earned_at.desc()).all())
    activity_count=UserActivity.query.filter_by(user_id=user_id).count()

    profile_data=dict(id=user.id,email=user.email,username=user.username,avatar_url=user.avatar_url,role=_public_role(user.role),
        is_active=user.is_active,created_at=user.created_at.isoformat() if user.created_at else None,
        birth_date=user.birth_date.isoformat() if user.birth_date else None,country_code=user.country_code,
        education=user.education,study_course=user.study_course,
        math_level=(settings.preferences or {}).get("math_level") if settings else None,
        onboarding_completed=user.onboarding_completed)
    response_data=dict(
        xp=xp,level=xp//100+1,
        solved_answers=int(answer_count or 0),correct_answers=int(correct_count or 0),
        xp_history=[dict(id=row.id,amount=row.amount,reason=row.reason,is_historical=row.is_historical,
                         created_at=row.created_at.isoformat()) for row in xp_history[:10]],
        xp_history_next=f"{xp_history[9].created_at.isoformat()}|{xp_history[9].id}" if len(xp_history)>10 else None,
        pet=dict(type=pet.pet_type,name=pet.display_name,state=pet.state) if pet else
            dict(type=settings.pet if settings else "Луми",name="Луми",state={}),
        progress=[dict(subject_id=row.subject_id,topic_id=row.topic_id,progress=row.progress,
                       completed=row.completed,updated_at=row.updated_at.isoformat()) for row in progress],
        completed_lessons=[dict(lesson_id=row.lesson_id,completed_at=row.completed_at.isoformat(),
                                is_historical=row.is_historical) for row in lesson_progress],
        exams=[dict(id=row.id,score=row.score,total_questions=row.total_questions,
                    correct_answers=row.correct_answers,completed_at=row.completed_at.isoformat()) for row in exams],
        attempts=[dict(id=row.source_id,subject=row.subject,topic=row.topic,prompt=row.prompt,answer=row.answer,
                       verified=False,is_historical=row.is_historical,created_at=row.created_at.isoformat()) for row in attempts],
        mistakes=[dict(id=row.source_id,subject=row.subject,topic=row.topic,prompt=row.prompt,answer=row.answer,
                       resolved=row.resolved,status=row.status,times_missed=row.times_missed,
                       last_review_answer=row.last_review_answer,created_at=row.created_at.isoformat()) for row in mistakes],
        notes=[dict(id=row.id,title=row.title,content=row.content,updated_at=row.updated_at.isoformat()) for row in notes],
        answers=[dict(id=row.id,question_id=row.question_id,answer=row.selected_answer,is_correct=row.is_correct,
                      created_at=row.created_at.isoformat()) for row in answers],
        achievements=[dict(id=achievement.id,name=achievement.name,description=achievement.description,
                           icon=achievement.icon,earned_at=earned_row.earned_at.isoformat())
                      for earned_row,achievement in earned],
        last_activity=activity[0].occurred_at.isoformat() if activity else None,
        sync_status=dict(last_server_event=activity[0].occurred_at.isoformat() if activity else None,
                         accepted_event_count=activity_count),
        activity=[dict(id=row.event_key,type=row.event_type,payload=row.payload,
                       occurred_at=row.occurred_at.isoformat()) for row in activity])
    db.session.remove()
    auth_users=_supabase_auth_users()
    auth_metadata=(auth_users or {}).get(user_id) if auth_users is not None else None
    profile_data.update(email_confirmed_at=(auth_metadata or {}).get("email_confirmed_at") if auth_users is not None else None,
                        email_verification_available=auth_users is not None)
    return jsonify(profile=profile_data,**response_data)


@api.get("/admin/users/<user_id>/xp-history")
@require_admin
def admin_user_xp_history(user_id):
    if db.session.query(Profile.id).filter_by(id=user_id).first() is None:
        return jsonify(error="Пользователь не найден"),404
    query=XpEvent.query.filter_by(user_id=user_id)
    before=request.args.get("before")
    if before:
        try:
            stamp_text,event_id=before.rsplit("|",1)
            stamp=_legacy_datetime(stamp_text);event_id=int(event_id)
            if stamp is None or event_id<1:raise ValueError()
        except (ValueError,TypeError):return jsonify(error="Некорректный курсор XP"),400
        query=query.filter(db.or_(XpEvent.created_at<stamp,
            db.and_(XpEvent.created_at==stamp,XpEvent.id<event_id)))
    rows=query.order_by(XpEvent.created_at.desc(),XpEvent.id.desc()).limit(11).all()
    return jsonify(items=[dict(id=row.id,amount=row.amount,reason=row.reason,is_historical=row.is_historical,
                              created_at=row.created_at.isoformat()) for row in rows[:10]],
                   next=f"{rows[9].created_at.isoformat()}|{rows[9].id}" if len(rows)>10 else None)

@api.get("/admin/users/<user_id>/avatar")
@require_admin
def admin_user_avatar(user_id):
    user=db.session.query(Profile.id,Profile.avatar_url).filter(Profile.id==user_id).first()
    if user is None:return jsonify(error="Пользователь не найден"),404
    avatar_url=user.avatar_url
    path=storage_path(avatar_url,user_id) if avatar_url else None
    if path is None:return jsonify(error="Фотография недоступна"),404
    db.session.remove()
    try:
        content=storage_request("GET",path)
    except AvatarStorageError as error:
        current_app.logger.warning("Admin avatar read failed type=%s",type(error).__name__)
        return jsonify(error="Не удалось загрузить фотографию"),503
    response=make_response(content)
    response.headers["Content-Type"]="image/jpeg"
    response.headers["Cache-Control"]="private, no-store"
    return response

@api.get("/admin/users/<user_id>/activity")
@require_admin
def admin_user_activity(user_id):
    if not Profile.query.get(user_id):return jsonify(error="Пользователь не найден"),404
    query=UserActivity.query.filter_by(user_id=user_id)
    kind=request.args.get("type")
    if kind:query=query.filter_by(event_type=kind)
    after=request.args.get("after")
    before=request.args.get("before")
    if after:
        try:query=query.filter(UserActivity.occurred_at>=datetime.fromisoformat(after))
        except ValueError:return jsonify(error="Неверный формат даты after"),400
    if before:
        try:query=query.filter(UserActivity.occurred_at<=datetime.fromisoformat(before))
        except ValueError:return jsonify(error="Неверный формат даты before"),400
    rows=query.order_by(UserActivity.occurred_at.desc()).limit(500).all()
    return jsonify(items=[dict(id=x.event_key,type=x.event_type,payload=x.payload,occurred_at=x.occurred_at.isoformat()) for x in rows])

@api.patch("/admin/users/<user_id>")
@require_admin
def admin_update_user(user_id):
    user=Profile.query.get_or_404(user_id)
    if user.deletion_started_at is not None:
        return jsonify(error="Удаление аккаунта уже начато. Восстановление доступа недоступно"),409
    data=request.get_json(silent=True) or {}
    if "role" in data and data["role"] not in {"user","admin","manager"}:
        return jsonify(error="Недопустимая роль"),400
    if "is_active" in data and not isinstance(data["is_active"],bool):return jsonify(error="is_active должен быть логическим значением"),400
    if "username" in data:
        value = data["username"]
        if not _valid_username(value):
            return jsonify(error="Никнейм должен содержать 3–32 латинские буквы, цифры или символы . _ -"), 400
        value = value.strip()
        if Profile.query.filter(Profile.id != user_id, db.func.lower(Profile.username) == value.lower()).first():
            return jsonify(error="Никнейм уже занят"), 409
        user.username = value
    changes_active_admin=(user.role=="admin" and user.is_active and
        (("role" in data and data["role"]!="admin") or data.get("is_active") is False))
    if changes_active_admin:
        admins=Profile.query.filter_by(role="admin",is_active=True).with_for_update().all()
        if len(admins)<=1:return jsonify(error="Нельзя отключить или понизить последнего активного администратора"),409
    old_role, was_active = user.role, user.is_active
    if "role" in data: user.role="student" if data["role"]=="user" else data["role"]
    if "is_active" in data: user.is_active=bool(data["is_active"])
    actions = []
    if user.role != old_role:
        actions.append("change_user_role")
    if user.is_active != was_active:
        actions.append("unblock_user" if user.is_active else "block_user")
    if "username" in data:
        actions.append("update_user_name")
    for action in actions:
        db.session.add(AuditLog(actor_id=g.user_id,action=action,target_type="profile",target_id=user_id))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify(error="Не удалось сохранить изменения профиля. Проверьте уникальность никнейма"), 409
    return jsonify(id=user.id,username=user.username,role=_public_role(user.role),is_active=user.is_active)

def valid_material_image(value):
    if not isinstance(value,str):return False
    if len(value)<=2048 and not value.startswith("data:"):return True
    return len(value)<=600000 and re.fullmatch(r"data:image/jpeg;base64,/9j/[A-Za-z0-9+/]+=*",value) is not None


def valid_lesson_video_blocks(content):
    blocks=content.get("blocks",[]) if isinstance(content,dict) else []
    return (isinstance(blocks,list) and all(
        isinstance(block,dict) and (block.get("type")!="video" or
        (youtube_video_id(block.get("url")) and block.get("language","ru") in {"ru","kk","en"}
         and isinstance(block.get("title",""),str) and len(block.get("title",""))<=200
         and type(block.get("position",0)) is int))
        for block in blocks))


@api.get("/admin/subjects")
@require_admin
def admin_subjects():
    return jsonify(items=[dict(id=x.id,name=x.name,description=x.description,translations=x.translations or {},position=x.position,is_active=x.is_active) for x in Subject.query.order_by(Subject.position)])

@api.get("/admin/topics")
@require_admin
def admin_topics():
    query=Topic.query
    subject_id=request.args.get("subject_id")
    if subject_id:query=query.filter_by(subject_id=subject_id)
    rows=query.order_by(Topic.subject_id,Topic.position).all()
    return jsonify(items=[dict(id=x.id,subject_id=x.subject_id,name=x.name,description=x.description,translations=x.translations or {},position=x.position,is_active=x.is_active,content_status=x.content_status) for x in rows])

@api.get("/admin/lessons")
@require_admin
def admin_lessons():
    query=Lesson.query
    topic_id=request.args.get("topic_id")
    if topic_id:query=query.filter_by(topic_id=topic_id)
    rows=query.order_by(Lesson.topic_id,Lesson.position).all()
    return jsonify(items=[dict(id=x.id,topic_id=x.topic_id,title=x.title,content=x.content,translations=x.translations or {},position=x.position,is_published=x.is_published,content_status=x.content_status) for x in rows])

def _catalog_error(data, *, creating, topic):
    """Reject malformed catalogue edits before touching shared course rows."""
    if not isinstance(data, dict):
        return "Передайте объект дисциплины или темы"
    if creating and (not isinstance(data.get("id"),str)
                     or not re.fullmatch(r"[A-Za-z0-9_.-]{1,160}",data["id"])):
        return "ID должен содержать от 1 до 160 латинских символов, цифр, точек, дефисов или подчёркиваний"
    if "name" in data or creating:
        if not isinstance(data.get("name"),str) or not 1 <= len(data["name"].strip()) <= 200:
            return "Название обязательно и не должно превышать 200 символов"
    if "description" in data and (not isinstance(data["description"],str)
                                   or len(data["description"]) > 10000):
        return "Описание должно быть текстом до 10000 символов"
    if "translations" in data:
        try:validate_translations(data["translations"],{"name":200,"description":10000})
        except ValueError as error:return str(error)
    if "position" in data and (type(data["position"]) is not int
                               or abs(data["position"]) > 100000):
        return "Порядок должен быть целым числом от −100000 до 100000"
    if "is_active" in data and type(data["is_active"]) is not bool:
        return "Статус видимости должен быть логическим значением"
    if topic and ("subject_id" in data or creating):
        if not isinstance(data.get("subject_id"),str) or not re.fullmatch(
                r"[A-Za-z0-9_.-]{1,160}",data["subject_id"]):
            return "Укажите корректный ID дисциплины"
    return None


@api.post("/admin/subjects")
@require_admin
def admin_create_subject():
    data=request.get_json(silent=True)
    error=_catalog_error(data, creating=True, topic=False)
    if error:return jsonify(error=error),400
    if db.session.get(Subject,str(data["id"])):
        return jsonify(error="Дисциплина с таким ID уже существует"),409
    row=Subject(id=data["id"],name=data["name"].strip(),description=data.get("description", ""),translations=data.get("translations") or {},
                position=data.get("position",0),is_active=data.get("is_active",True))
    db.session.add(row); db.session.add(AuditLog(actor_id=g.user_id,action="create_subject",target_type="subject",target_id=row.id)); db.session.commit()
    return jsonify(id=row.id,name=row.name),201

@api.patch("/admin/subjects/<subject_id>")
@require_admin
def admin_update_subject(subject_id):
    row=Subject.query.get_or_404(subject_id); data=request.get_json(silent=True)
    error=_catalog_error(data, creating=False, topic=False)
    if error:return jsonify(error=error),400
    for field in ("name","description","translations","position","is_active"):
        if field in data:setattr(row,field,data[field])
    db.session.add(AuditLog(actor_id=g.user_id,action="update_subject",target_type="subject",target_id=row.id)); db.session.commit()
    return jsonify(id=row.id,name=row.name)

@api.delete("/admin/subjects/<subject_id>")
@require_admin
def admin_delete_subject(subject_id):
    row=Subject.query.get_or_404(subject_id); row.is_active=False
    db.session.add(AuditLog(actor_id=g.user_id,action="deactivate_subject",target_type="subject",target_id=row.id)); db.session.commit()
    return "",204

@api.post("/admin/topics")
@require_admin
def admin_create_topic():
    data=request.get_json(silent=True)
    error=_catalog_error(data, creating=True, topic=True)
    if error:return jsonify(error=error),400
    if not db.session.get(Subject,data["subject_id"]):return jsonify(error="Дисциплина не найдена"),404
    if db.session.get(Topic,str(data["id"])):return jsonify(error="Тема с таким ID уже существует"),409
    row=Topic(id=data["id"],subject_id=data["subject_id"],name=data["name"].strip(),
              description=data.get("description",""),translations=data.get("translations") or {},position=data.get("position",0),
              is_active=data.get("is_active",True))
    db.session.add(row);db.session.add(AuditLog(actor_id=g.user_id,action="create_topic",target_type="topic",target_id=row.id));db.session.commit();return jsonify(id=row.id),201

@api.patch("/admin/topics/<topic_id>")
@require_admin
def admin_update_topic(topic_id):
    row=Topic.query.get_or_404(topic_id); data=request.get_json(silent=True)
    error=_catalog_error(data, creating=False, topic=True)
    if error:return jsonify(error=error),400
    if "subject_id" in data and not db.session.get(Subject,data["subject_id"]):return jsonify(error="Дисциплина не найдена"),404
    for field in ("subject_id","name","description","translations","position","is_active"):
        if field in data:setattr(row,field,data[field])
    db.session.add(AuditLog(actor_id=g.user_id,action="update_topic",target_type="topic",target_id=row.id));db.session.commit();return jsonify(id=row.id)

@api.delete("/admin/topics/<topic_id>")
@require_admin
def admin_delete_topic(topic_id):
    row=Topic.query.get_or_404(topic_id);row.is_active=False
    db.session.add(AuditLog(actor_id=g.user_id,action="deactivate_topic",target_type="topic",target_id=row.id));db.session.commit();return "",204

@api.post("/admin/lessons")
@require_admin
def admin_create_lesson():
    data=request.get_json(silent=True) or {}
    if not data.get("id") or not data.get("topic_id") or not data.get("title"):
        return jsonify(error="ID, тема и заголовок обязательны"),400
    if not db.session.get(Topic,data["topic_id"]):return jsonify(error="Тема не найдена"),404
    content=data.get("content",{})
    if not isinstance(content,dict):return jsonify(error="Содержимое урока должно быть JSON-объектом"),400
    if not valid_lesson_video_blocks(content):return jsonify(error="Укажите безопасную ссылку YouTube и данные видео"),400
    status=content.get("status","partial")
    if status not in {"complete","partial","missing"}:status="partial"
    if not isinstance(data["title"],str) or not data["title"].strip() or len(data["title"])>240:return jsonify(error="Заголовок урока должен содержать до 240 символов"),400
    if not isinstance(data.get("is_published",False),bool):return jsonify(error="is_published должен быть логическим значением"),400
    if data.get("is_published") and status=="missing":return jsonify(error="Нельзя публиковать урок без учебного содержимого"),400
    if db.session.get(Lesson,str(data["id"])):return jsonify(error="Урок с таким ID уже существует"),409
    row=Lesson(id=data["id"],topic_id=data["topic_id"],title=data["title"],content=content,content_status=status,position=int(data.get("position",0)),is_published=bool(data.get("is_published",False)))
    topic=db.session.get(Topic,row.topic_id);topic.content_status=status
    db.session.add(row);db.session.add(AuditLog(actor_id=g.user_id,action="create_lesson",target_type="lesson",target_id=row.id));db.session.commit();return jsonify(id=row.id),201

@api.patch("/admin/lessons/<lesson_id>")
@require_admin
def admin_update_lesson(lesson_id):
    row=Lesson.query.get_or_404(lesson_id); data=request.get_json(silent=True) or {}
    old_topic_id=row.topic_id
    if "topic_id" in data and not db.session.get(Topic,str(data["topic_id"])):return jsonify(error="Тема не найдена"),404
    if "title" in data and (not isinstance(data["title"],str) or not data["title"].strip() or len(data["title"])>240):return jsonify(error="Заголовок урока должен содержать до 240 символов"),400
    if "is_published" in data and not isinstance(data["is_published"],bool):return jsonify(error="is_published должен быть логическим значением"),400
    if "position" in data:
        try:data["position"]=int(data["position"])
        except (TypeError,ValueError):return jsonify(error="Позиция должна быть целым числом"),400
    if "topic_id" in data:row.topic_id=str(data["topic_id"])
    for field in ("title","position","is_published"):
        if field in data:setattr(row,field,data[field])
    if "content" in data:
        if not isinstance(data["content"],dict):return jsonify(error="Содержимое урока должно быть JSON-объектом"),400
        if not valid_lesson_video_blocks(data["content"]):return jsonify(error="Укажите безопасную ссылку YouTube и данные видео"),400
        row.content=data["content"]
        if data["content"].get("status") in {"complete","partial","missing"}:row.content_status=data["content"]["status"]
    if data.get("is_published",row.is_published) and row.content_status=="missing":return jsonify(error="Нельзя публиковать урок без учебного содержимого"),400
    topic=db.session.get(Topic,row.topic_id)
    if topic and row.content_status in {"complete","partial"}:topic.content_status=row.content_status
    if old_topic_id!=row.topic_id:
        old_topic=db.session.get(Topic,old_topic_id)
        if old_topic and not Lesson.query.filter(Lesson.topic_id==old_topic_id,Lesson.id!=lesson_id).first():old_topic.content_status="missing"
    db.session.add(AuditLog(actor_id=g.user_id,action="update_lesson",target_type="lesson",target_id=row.id));db.session.commit();return jsonify(id=row.id,is_published=row.is_published,content_status=row.content_status)

@api.delete("/admin/lessons/<lesson_id>")
@require_admin
def admin_delete_lesson(lesson_id):
    row=Lesson.query.get_or_404(lesson_id)
    topic=db.session.get(Topic,row.topic_id)
    db.session.add(AuditLog(actor_id=g.user_id,action="unpublish_lesson",target_type="lesson",target_id=row.id))
    row.is_published = False
    if topic and not Lesson.query.filter(Lesson.topic_id == topic.id, Lesson.id != lesson_id, Lesson.is_published.is_(True)).first():
        topic.content_status = "missing"
    db.session.commit();return "",204

@api.post("/sync/push")
@require_user
@limiter.limit("120 per minute")
def sync_push():
    data=request.get_json(silent=True) or {}
    events=data.get("events",[])
    if not isinstance(events,list) or len(events)>100:
        return jsonify(error="Пакет должен содержать не более 100 событий"),400
    # Serialize simultaneous batches for this account before checking event receipts.
    Profile.query.filter_by(id=g.user_id).with_for_update().one()
    applied=[]
    receipts={}
    note_mappings=[]
    for event in events:
        if not isinstance(event,dict) or not isinstance(event.get("id"),str):
            continue
        if event["id"].startswith(("exam-start:", "exam:")):
            continue
        previous=SyncEvent.query.filter_by(user_id=g.user_id,event_key=event["id"]).first()
        if previous:
            applied.append(event["id"])
            receipts[event["id"]]={"type":previous.event_type,"payload":previous.payload}
            previous_payload=event.get("payload") or {}
            device_id=str(previous_payload.get("device_id",""))
            local_id=str(previous_payload.get("id", ""))
            if previous.event_type=="note" and not previous_payload.get("deleted") and local_id.isdigit() and device_id:
                saved=Note.query.filter_by(user_id=g.user_id,client_id=f"desktop:{device_id}:{local_id}").first()
                if saved:note_mappings.append({"event_id":event["id"],"local_id":int(local_id),"cloud_id":saved.id})
            continue
        kind,payload=event.get("type"),event.get("payload",{})
        if not isinstance(payload,dict):
            continue
        if kind=="progress" and isinstance(payload,dict):
            source_subject,source_topic=payload.get("subject_id"),payload.get("topic_id")
            if not source_subject or not source_topic:
                continue
            subject=Subject.query.filter((Subject.id==str(source_subject))|(Subject.name==str(source_subject))).first()
            topic_query=Topic.query.filter((Topic.id==str(source_topic))|(Topic.name==str(source_topic)))
            if subject:topic_query=topic_query.filter(Topic.subject_id==subject.id)
            topic=topic_query.first()
            if not subject or not topic or topic.subject_id!=subject.id:
                normalized={"subject_id":str(source_subject),"topic_id":str(source_topic),"verification":"catalog_reference_missing","xp_approved":0}
            else:
                subject_id,topic_id=subject.id,topic.id
                row=UserProgress.query.filter_by(user_id=g.user_id,subject_id=subject_id,topic_id=topic_id).first()
                if row is None:
                    row=UserProgress(user_id=g.user_id,subject_id=subject_id,topic_id=topic_id)
                    db.session.add(row)
                was_completed=bool(row.completed)
                try:requested_progress=float(payload.get("progress",0))
                except (TypeError,ValueError):requested_progress=0
                requested_completion=payload.get("completed") is True
                eligible_lessons=[item.id for item in published_lessons().filter(Lesson.topic_id==topic.id).all()]
                theory_ready=bool(eligible_lessons and UserLessonProgress.query.filter(
                    UserLessonProgress.user_id==g.user_id,
                    UserLessonProgress.lesson_id.in_(eligible_lessons)).first())
                available_questions=practice_questions().filter(Question.topic_id==topic.id).count()
                checked=[answer for answer,question in latest_answer_states() if question.topic_id==topic.id]
                checked_total,checked_correct=len(checked),sum(answer.is_correct for answer in checked)
                practice_ready=not available_questions or (checked_total>=5 and
                    checked_correct/checked_total>=.70)
                completion_approved=bool(topic.is_active and subject.is_active and theory_ready and practice_ready)
                if row.updated_at is None or event.get("created_at","") >= row.updated_at.isoformat():
                    row.completed=was_completed or (requested_completion and completion_approved)
                    row.progress=100 if row.completed else max(0,min(99,requested_progress))
                    row.updated_at=datetime.now(timezone.utc)
                can_reward=bool(topic.is_active and subject.is_active and completion_approved)
                awarded=20 if row.completed and not was_completed and can_reward else 0
                if awarded:
                    bonus_key=f"topic-complete:{subject_id}:{topic_id}"[:128]
                    if not XpEvent.query.filter_by(user_id=g.user_id,idempotency_key=bonus_key).first():
                        db.session.add(XpEvent(user_id=g.user_id,amount=awarded,reason="topic_complete",idempotency_key=bonus_key))
                    else:awarded=0
                normalized={**payload,"subject_id":subject_id,"topic_id":topic_id,
                            "completed":bool(row.completed),"xp_approved":awarded,
                            "verification":"server_checked" if completion_approved else "requirements_missing",
                            "requirements":{"theory":theory_ready,"checked_answers":checked_total,
                                            "correct_answers":checked_correct,"practice":practice_ready}}
            db.session.add(UserActivity(user_id=g.user_id,event_key=event["id"],event_type="progress",payload=normalized))
        elif kind=="topic_reset":
            source_subject,source_topic=str(payload.get("subject_id","")),str(payload.get("topic_id",""))
            subject=Subject.query.filter((Subject.id==source_subject)|(Subject.name==source_subject)).first()
            topic=(Topic.query.filter(Topic.subject_id==subject.id)
                .filter((Topic.id==source_topic)|(Topic.name==source_topic)).first()) if subject else None
            if topic:
                UserProgress.query.filter_by(user_id=g.user_id,subject_id=topic.subject_id,topic_id=topic.id).delete()
                topic_lesson_ids=[row[0] for row in db.session.query(Lesson.id).filter_by(topic_id=topic.id).all()]
                if topic_lesson_ids:
                    UserLessonProgress.query.filter(UserLessonProgress.user_id==g.user_id,
                        UserLessonProgress.lesson_id.in_(topic_lesson_ids)).delete(synchronize_session=False)
                question_ids=[row[0] for row in db.session.query(Question.id).filter_by(topic_id=topic.id).all()]
                if question_ids:UserAnswer.query.filter(UserAnswer.user_id==g.user_id,UserAnswer.question_id.in_(question_ids)).delete(synchronize_session=False)
                HistoricalAttempt.query.filter_by(user_id=g.user_id,subject=source_subject,topic=source_topic).delete(synchronize_session=False)
                MistakeRecord.query.filter_by(user_id=g.user_id,subject=source_subject,topic=source_topic).delete(synchronize_session=False)
            db.session.add(UserActivity(user_id=g.user_id,event_key=event["id"],event_type=kind,payload={
                "subject_id":source_subject,"topic_id":source_topic,
                "lesson_ids":topic_lesson_ids if topic else [],"deleted":True}))
        elif kind=="attempt" and isinstance(payload,dict):
            question=None
            if isinstance(payload.get("question_id"), str):
                question = practice_questions().filter(Question.id == payload["question_id"]).first()
                if question and payload.get("prompt") != question.question_text:
                    question = None
            if question:
                answer=payload.get("answer")
                correct=check_answer(question,answer)
                db.session.add(UserAnswer(user_id=g.user_id,question_id=question.id,selected_answer=answer,is_correct=correct))
                if correct:
                    db.session.add(XpEvent(user_id=g.user_id,amount=question.points,reason="practice",idempotency_key=event["id"]))
                payload={**payload,"is_correct":correct,"xp_approved":question.points if correct else 0,"verification":"server_checked"}
                db.session.add(UserActivity(user_id=g.user_id,event_key=event["id"],event_type="attempt",payload=payload))
            else:
                # Legacy/Desktop prompts may not map to a published bank question.
                # Keep the attempt in normalized history, but never trust the local
                # correctness or expected-answer fields and never award XP for it.
                stored={k:v for k,v in payload.items() if k not in {"expected","is_correct","correct","xp","xp_awarded"}}
                stored["verification"]="historical_or_unmatched"
                source_id="desktop:"+event["id"]
                if not HistoricalAttempt.query.filter_by(user_id=g.user_id,source_id=source_id).first():
                    db.session.add(HistoricalAttempt(user_id=g.user_id,source_id=source_id,
                        subject=str(payload.get("subject",""))[:200],topic=str(payload.get("topic",""))[:200],
                        prompt=str(payload.get("prompt",""))[:10000],answer=str(payload.get("answer",""))[:10000],
                        expected="",locally_correct=False,is_historical=False))
                payload=stored
                db.session.add(UserActivity(user_id=g.user_id,event_key=event["id"],event_type="attempt",payload=stored))
        elif kind=="learning_position" and isinstance(payload, dict):
            source_subject = str(payload.get("subject") or "")[:160]
            source_topic = str(payload.get("topic") or "")[:160]
            subject = Subject.query.filter((Subject.id == source_subject) | (Subject.name == source_subject)).first()
            topic = (Topic.query.filter(Topic.subject_id == subject.id)
                     .filter((Topic.id == source_topic) | (Topic.name == source_topic)).first()) if subject else None
            if topic:
                position = {"subject_id": subject.id, "topic_id": topic.id,
                            "subject": subject.name, "topic": topic.name,
                            "tab": payload.get("tab") if payload.get("tab") in {"Теория", "Практика"} else "Теория",
                            "updated_at": datetime.now(timezone.utc).isoformat()}
                setting = db.session.get(UserSetting, g.user_id) or UserSetting(user_id=g.user_id)
                setting.preferences = {**(setting.preferences or {}), "learning_position": position}
                db.session.add(setting)
            else:
                position = {"verification": "catalog_reference_missing"}
            payload = position
            db.session.add(UserActivity(user_id=g.user_id,event_key=event["id"],event_type=kind,payload=position))
        elif kind=="profile":
            user=Profile.query.get(g.user_id)
            if user is None:
                user=Profile(id=g.user_id,email=g.user_email); db.session.add(user)
            # Nicknames are changed only through PATCH /me, which checks uniqueness.
            if isinstance(payload.get("mode"),str):
                setting=UserSetting.query.get(g.user_id) or UserSetting(user_id=g.user_id)
                setting.preferences={**(setting.preferences or {}),"desktop_mode":payload["mode"][:80]}
                db.session.add(setting)
            if isinstance(payload.get("pet"),str):
                setting=UserSetting.query.get(g.user_id) or UserSetting(user_id=g.user_id)
                setting.pet=payload["pet"][:80];db.session.add(setting)
                pet=UserPet.query.get(g.user_id) or UserPet(user_id=g.user_id)
                previous_type=pet.pet_type
                pet.pet_type=payload["pet"][:80]
                if not pet.display_name or pet.display_name==previous_type:pet.display_name=pet.pet_type
                db.session.add(pet)
            db.session.add(UserActivity(user_id=g.user_id,event_key=event["id"],event_type=kind,payload=payload))
        elif kind=="settings":
            setting=UserSetting.query.get(g.user_id) or UserSetting(user_id=g.user_id)
            if isinstance(payload.get("pet"),str):setting.pet=payload["pet"][:80]
            if isinstance(payload.get("preferences"),dict):
                setting.preferences = {
                    **(setting.preferences or {}),
                    **normalize_shared_preferences(payload["preferences"]),
                }
            db.session.add(setting)
            if isinstance(payload.get("pet"),str) or isinstance(payload.get("pet_state"),dict):
                pet=UserPet.query.get(g.user_id) or UserPet(user_id=g.user_id)
                if isinstance(payload.get("pet"),str):
                    previous_type=pet.pet_type
                    pet.pet_type=payload["pet"][:80]
                    if not pet.display_name or pet.display_name==previous_type:pet.display_name=pet.pet_type
                if isinstance(payload.get("pet_name"),str):pet.display_name=payload["pet_name"][:80]
                if isinstance(payload.get("pet_state"),dict):pet.state=payload["pet_state"]
                db.session.add(pet)
            db.session.add(UserActivity(user_id=g.user_id,event_key=event["id"],event_type=kind,payload=payload))
        elif kind=="exam":
            external_id="desktop:"+event["id"]
            if not ExamResult.query.filter_by(user_id=g.user_id,external_id=external_id).first():
                source_details=payload.get("results",[]);source_details=source_details if isinstance(source_details,list) else []
                verified_details=[];verified_total=0;verified_correct=0;earned=0;all_verified=bool(source_details)
                for index,detail in enumerate(source_details):
                    if not isinstance(detail,dict):all_verified=False;continue
                    graded = grade_desktop_exam_answer(detail) if "answer" in detail else None
                    if graded is None:
                        all_verified=False
                        verified_details.append({k:v for k,v in detail.items() if k not in {"expected","correct","is_correct","xp"}}|{"verification":"offline_unverified"})
                        continue
                    question, correct = graded
                    verified_total+=1;verified_correct+=int(correct)
                    verified_details.append({"question_id":question.id,"answer":detail["answer"],"is_correct":correct,"explanation":question.explanation,"verification":"server_checked"})
                    db.session.add(UserAnswer(user_id=g.user_id,question_id=question.id,selected_answer=detail["answer"],is_correct=correct))
                    if correct:
                        points=max(0,question.points);earned+=points
                        db.session.add(XpEvent(user_id=g.user_id,amount=points,reason="exam_answer",idempotency_key=f"exam:{event['id']}:{index}"[:128]))
                grade=grade_for(verified_correct,verified_total) if verified_total else 0
                score=round(100*verified_correct/verified_total,2) if verified_total else 0
                if all_verified and grade>=3:
                    earned+=50
                    db.session.add(XpEvent(user_id=g.user_id,amount=50,reason="exam_pass",idempotency_key=("exam-pass:"+event["id"])[:128]))
                try:
                    result=ExamResult(user_id=g.user_id,external_id=external_id,score=score,
                        total_questions=len(source_details),correct_answers=verified_correct,
                        details=verified_details,is_historical=not all_verified)
                except (TypeError,ValueError):continue
                db.session.add(result)
                payload={"local_id":payload.get("local_id"),"score":score,"grade":grade,"total":result.total_questions,"correct":verified_correct,"xp_awarded":earned,
                    "subject":str(payload.get("subject",""))[:200],"finished_at":payload.get("finished_at"),"results":verified_details,
                    "verification":"server_checked" if all_verified else "partially_or_fully_unverified"}
            db.session.add(UserActivity(user_id=g.user_id,event_key=event["id"],event_type=kind,payload=payload))
        elif kind=="note":
            cloud_id=payload.get("cloud_id")
            device_id=str(payload.get("device_id",""))
            device_id=device_id if len(device_id)<=64 and all(ch.isalnum() or ch in "-_" for ch in device_id) else ""
            client_id=("desktop:"+device_id+":" if device_id else "desktop:")+str(payload.get("id",event["id"]))[:100]
            note=Note.query.filter_by(id=int(cloud_id),user_id=g.user_id).first() if str(cloud_id or "").isdigit() else Note.query.filter_by(user_id=g.user_id,client_id=client_id).first()
            if payload.get("deleted"):
                if note:
                    db.session.delete(note)
            elif isinstance(payload.get("title"),str) and isinstance(payload.get("content"),str):
                if note is None:note=Note(user_id=g.user_id,client_id=client_id,title=payload["title"][:200],content=payload["content"][:50000])
                else:note.title=payload["title"][:200];note.content=payload["content"][:50000]
                db.session.add(note)
            if note:db.session.flush()
            payload={**payload,"id":note.id if note else (int(cloud_id) if str(cloud_id or "").isdigit() else payload.get("id")),"client_id":note.client_id if note else client_id}
            db.session.add(UserActivity(user_id=g.user_id,event_key=event["id"],event_type=kind,payload=payload))
            device_id=str(event.get("payload",{}).get("device_id",""))
            local_id=str(event.get("payload",{}).get("id", ""))
            if note and not payload.get("deleted") and local_id.isdigit() and device_id:
                note_mappings.append({"event_id":event["id"],"local_id":int(local_id),"cloud_id":note.id})
        elif kind=="mistake":
            source_id="desktop:"+str(payload.get("id",event["id"]))[:140]
            mistake=MistakeRecord.query.filter_by(user_id=g.user_id,source_id=source_id).first()
            if mistake is None:mistake=MistakeRecord(user_id=g.user_id,source_id=source_id,is_historical=False)
            mistake.subject=str(payload.get("subject",""))[:200];mistake.topic=str(payload.get("topic",""))[:200]
            mistake.prompt=str(payload.get("prompt",""))[:10000];mistake.answer=str(payload.get("answer",""))[:10000]
            state=payload.get("status")
            if state not in {"open","later","resolved"}:state="resolved" if payload.get("resolved") else "open"
            mistake.status=state;mistake.resolved=state=="resolved"
            try:mistake.times_missed=max(1,int(payload.get("times_missed",mistake.times_missed or 1)))
            except (TypeError,ValueError):pass
            if isinstance(payload.get("last_review_answer"),str):mistake.last_review_answer=payload["last_review_answer"][:10000]
            mistake.is_historical=False;db.session.add(mistake)
            db.session.add(UserActivity(user_id=g.user_id,event_key=event["id"],event_type=kind,payload=payload))
        elif kind=="lesson_complete":
            lesson_id=payload.get("lesson_id")
            lesson=published_lessons().filter(Lesson.id == lesson_id).first() if isinstance(lesson_id,str) else None
            if lesson is None:
                payload={"lesson_id":str(lesson_id or "")[:160],"completed":False,"verification":"lesson_unavailable"}
            else:
                row=UserLessonProgress.query.filter_by(user_id=g.user_id,lesson_id=lesson.id).first()
                if row is None:
                    row=UserLessonProgress(user_id=g.user_id,lesson_id=lesson.id,is_historical=False)
                    db.session.add(row)
                payload={"lesson_id":lesson.id,"completed":True,"is_historical":False,"completed_at":row.completed_at.isoformat()}
            db.session.add(UserActivity(user_id=g.user_id,event_key=event["id"],event_type=kind,payload=payload))
        elif kind=="ai_diagnostic":
            operation=payload.get("operation");model=payload.get("model");status=payload.get("status")
            if not isinstance(operation,str) or not isinstance(model,str) or not isinstance(status,str) or status not in {"success","failed"}:continue
            import re as _re
            safe={"operation":_re.sub(r"[^A-Za-z0-9_.:/ -]","",operation)[:80],
                  "model":_re.sub(r"[^A-Za-z0-9_.:/ -]","",model)[:120],"status":status}
            if not safe["operation"] or not safe["model"]:continue
            try:safe["duration_ms"]=max(0,min(600000,int(payload.get("duration_ms",0))))
            except (TypeError,ValueError):safe["duration_ms"]=0
            for key,limit in (("retries",100),("generated",10000),("rejected",10000)):
                try:safe[key]=max(0,min(limit,int(payload.get(key,0))))
                except (TypeError,ValueError):safe[key]=0
            api_status=payload.get("api_status")
            if isinstance(api_status,int) and not isinstance(api_status,bool) and 100<=api_status<=599:safe["api_status"]=api_status
            error_type=payload.get("error_type")
            if isinstance(error_type,str) and _re.fullmatch(r"[a-z0-9_]{1,80}",error_type):safe["error_type"]=error_type
            if isinstance(payload.get("timestamp"),str):safe["timestamp"]=payload["timestamp"][:40]
            payload=safe
            db.session.add(UserActivity(user_id=g.user_id,event_key=event["id"],event_type=kind,payload=payload))
        elif kind in {"xp","achievement","lesson_complete","activity"}:
            # Client-supplied XP and achievement grants are informational only.
            safe_payload={k:v for k,v in payload.items() if k not in {"amount","xp","xp_awarded","achievement_id"}}
            payload=safe_payload
            db.session.add(UserActivity(user_id=g.user_id,event_key=event["id"],event_type=kind,payload=safe_payload))
        else:
            continue
        db.session.add(SyncEvent(user_id=g.user_id,event_key=event["id"],event_type=kind or "unknown",payload=payload))
        applied.append(event["id"])
        receipts[event["id"]]={"type":kind,"payload":payload}
    learning_awards()
    db.session.commit()
    balance=int(db.session.query(db.func.coalesce(db.func.sum(XpEvent.amount),0)).filter_by(user_id=g.user_id).scalar())
    return jsonify(applied=applied,receipts=receipts,note_mappings=note_mappings,xp=balance)

@api.get("/sync/pull")
@require_user
def sync_pull():
    # Reconcile Website answers before sending awards back to Desktop.
    learning_awards()
    db.session.commit()
    rows = (db.session.query(UserProgress, Subject.name, Topic.name).select_from(UserProgress)
            .join(Subject, UserProgress.subject_id == Subject.id)
            .join(Topic, UserProgress.topic_id == Topic.id)
            .filter(UserProgress.user_id == g.user_id).all())
    try:cursor=max(0,int(request.args.get("after",0)))
    except ValueError:return jsonify(error="Курсор синхронизации должен быть числом"),400
    activities=UserActivity.query.filter(UserActivity.user_id==g.user_id,UserActivity.id>cursor).order_by(UserActivity.id.asc()).limit(500).all()
    lesson_rows=UserLessonProgress.query.filter_by(user_id=g.user_id).all()
    user=Profile.query.get(g.user_id)
    statistics=account_stats()
    awards = (db.session.query(UserAchievement, Achievement).select_from(UserAchievement)
              .join(Achievement, UserAchievement.achievement_id == Achievement.id)
              .filter(UserAchievement.user_id == g.user_id).order_by(UserAchievement.earned_at.desc()).all())
    return jsonify(achievements=[dict(id=item.id, name=item.name, earned_at=row.earned_at.isoformat())
                                 for row, item in awards],profile=dict(id=user.id,email=user.email,username=user.username,avatar_url=user.avatar_url,
            role=user.role,is_active=user.is_active,created_at=user.created_at.isoformat() if user.created_at else None),
        progress=[dict(subject_id=x.subject_id,topic_id=x.topic_id,subject=subject,topic=topic,
                       progress=x.progress,completed=x.completed,updated_at=x.updated_at.isoformat()) for x,subject,topic in rows],
        lessons=[dict(lesson_id=x.lesson_id,completed_at=x.completed_at.isoformat(),is_historical=x.is_historical) for x in lesson_rows],
        xp=statistics["xp"], statistics=statistics,
        settings=(lambda x,p: {"pet":x.pet if x else (p.pet_type if p else "Луми"),"pet_name":p.display_name if p else "Луми","pet_state":p.state if p else {},"preferences":x.preferences if x else {}})(UserSetting.query.get(g.user_id),UserPet.query.get(g.user_id)),
          activities=[dict(cursor=x.id,id=x.event_key,type=x.event_type,payload=x.payload,occurred_at=x.occurred_at.isoformat()) for x in activities],
          next_cursor=max([cursor]+[x.id for x in activities]))

@api.post("/sync/import-history")
@require_user
@limiter.limit("10 per hour")
def import_history():
    data=request.get_json(silent=True) or {}
    records=data.get("records")
    if not isinstance(records,list) or len(records)>500:
        return jsonify(error="Передайте до 500 исторических записей"),400
    source_hash=data.get("source_hash")
    if not isinstance(source_hash,str) or len(source_hash)!=64:
        return jsonify(error="Передайте SHA-256 исходной SQLite"),400
    marker=HistoricalImport.query.filter_by(user_id=g.user_id,source_hash=source_hash).first()
    if marker:
        return jsonify(imported=0,duplicates=len(records),already_imported=True),200
    if Profile.query.get(g.user_id) is None:
        db.session.add(Profile(id=g.user_id,email=g.user_email))
    imported=0
    for record in records:
        if not isinstance(record,dict) or not isinstance(record.get("id"),str) or not isinstance(record.get("type"),str):
            continue
        key="legacy:"+record["id"]
        if UserActivity.query.filter_by(user_id=g.user_id,event_key=key).first():
            continue
        payload=record.get("payload",{})
        if not isinstance(payload,dict):continue
        kind=record["type"]
        if kind=="profile":
            user=Profile.query.get(g.user_id) or Profile(id=g.user_id,email=g.user_email)
            db.session.add(user)
            if payload.get("mode"):
                setting=UserSetting.query.get(g.user_id) or UserSetting(user_id=g.user_id)
                setting.preferences={**(setting.preferences or {}),"desktop_mode":str(payload["mode"])[:80]}
                db.session.add(setting)
            pet=payload.get("pet")
            if pet:
                setting=UserSetting.query.get(g.user_id) or UserSetting(user_id=g.user_id)
                setting.pet=str(pet)[:80]; db.session.add(setting)
                pet_row=UserPet.query.get(g.user_id) or UserPet(user_id=g.user_id)
                pet_row.pet_type=str(pet)[:80];pet_row.display_name=str(pet)[:80]
                db.session.add(pet_row)
            historical_xp=max(0,int(payload.get("xp",0)))
            balance_key="legacy-balance:v1"
            if historical_xp and not XpEvent.query.filter_by(user_id=g.user_id,idempotency_key=balance_key).first():
                db.session.add(XpEvent(user_id=g.user_id,amount=historical_xp,reason="legacy_balance",idempotency_key=balance_key,is_historical=True))
        elif kind=="progress":
            subject=str(payload.get("subject","")); topic=str(payload.get("topic",""))
            sid=stable_id(subject); tid=stable_id(topic)
            subject_row=Subject.query.filter_by(id=sid).first()
            topic_row=Topic.query.filter_by(id=tid,subject_id=sid).first()
            if subject_row and topic_row:
                row=UserProgress.query.filter_by(user_id=g.user_id,subject_id=sid,topic_id=tid).first()
                if row is None:row=UserProgress(user_id=g.user_id,subject_id=sid,topic_id=tid)
                try:attempts=int(payload.get("attempts",0)); correct=int(payload.get("correct",0))
                except (TypeError,ValueError):attempts=correct=0
                valid_results=0<attempts<=1_000_000 and 0<=correct<=attempts
                requested=bool(payload.get("completed")) and valid_results and correct*100>=attempts*70
                newly_completed=requested and not bool(row.completed)
                row.progress=max(row.progress or 0,100 if requested else (100*correct/attempts if valid_results else 0))
                row.completed=bool(row.completed or requested); db.session.add(row)
                if newly_completed:
                    reward_key=f"topic-complete:{sid}:{tid}"[:128]
                    if not XpEvent.query.filter_by(user_id=g.user_id,idempotency_key=reward_key).first():
                        db.session.add(XpEvent(user_id=g.user_id,amount=20,reason="topic_complete",idempotency_key=reward_key))
                    payload={**payload,"completed":True,"verification":"server_checked","xp_awarded":20}
                else:
                    payload={**payload,"completed":bool(row.completed),"verification":"server_checked"}
            else:payload={**payload,"verification":"catalog_reference_missing"}
        elif kind=="attempts":
            attempt=HistoricalAttempt(user_id=g.user_id,source_id=key,subject=str(payload.get("subject","")),topic=str(payload.get("topic","")),
                prompt=str(payload.get("prompt","")),answer=str(payload.get("answer","")),expected=str(payload.get("expected","")),locally_correct=bool(payload.get("correct")),is_historical=True,
                created_at=_legacy_datetime(payload.get("created_at")) or datetime.now(timezone.utc))
            db.session.add(attempt)
            if not payload.get("correct"):
                db.session.add(MistakeRecord(user_id=g.user_id,source_id=key,subject=attempt.subject,topic=attempt.topic,prompt=attempt.prompt,answer=attempt.answer))
        elif kind=="exams":
            result=ExamResult(user_id=g.user_id,external_id=key,score=float(payload.get("grade",0)),total_questions=int(payload.get("total",0)),
                correct_answers=int(payload.get("correct",0)),details=payload.get("results",[]),is_historical=True,
                completed_at=_legacy_datetime(payload.get("finished_at")) or datetime.now(timezone.utc))
            db.session.add(result)
            for index,detail in enumerate(payload.get("results",[]) if isinstance(payload.get("results"),list) else []):
                if not isinstance(detail,dict):continue
                question_id=detail.get("question_id")
                if not isinstance(question_id,str) or not db.session.query(Question.id).filter_by(id=question_id).first():question_id=None
                db.session.add(HistoricalAttempt(user_id=g.user_id,source_id=f"{key}:exam:{index}",question_id=question_id,
                    subject=str(payload.get("subject",""))[:200],topic=str(detail.get("topic", ""))[:200],
                    prompt=str(detail.get("prompt",""))[:10000],answer=str(detail.get("answer",""))[:10000],
                    expected=str(detail.get("expected",detail.get("expected_answer","")))[:10000],
                    locally_correct=bool(detail.get("correct",detail.get("is_correct",False))),is_historical=True,
                    created_at=_legacy_datetime(detail.get("created_at") or payload.get("finished_at")) or datetime.now(timezone.utc)))
        elif kind=="notes":
            client_id=str(payload.get("id",key))
            existing=Note.query.filter_by(user_id=g.user_id,client_id=client_id).first()
            if existing is None:
                db.session.add(Note(user_id=g.user_id,client_id=client_id,title=str(payload.get("title","Заметка"))[:200],content=str(payload.get("body","")),created_at=_legacy_datetime(payload.get("created_at")) or datetime.now(timezone.utc),updated_at=_legacy_datetime(payload.get("updated_at")) or datetime.now(timezone.utc)))
        elif kind=="settings":
            setting=UserSetting.query.get(g.user_id) or UserSetting(user_id=g.user_id)
            legacy_key=str(payload.get("key","legacy"));legacy_value=payload.get("value")
            setting.preferences={**(setting.preferences or {}),legacy_key:legacy_value}
            db.session.add(setting)
            decoded=legacy_value
            if isinstance(decoded,str):
                try:decoded=json.loads(decoded)
                except (TypeError,ValueError):decoded=None
            if legacy_key=="online:pet_name" and isinstance(decoded,str):
                pet_row=UserPet.query.get(g.user_id) or UserPet(user_id=g.user_id)
                pet_row.display_name=decoded[:80];db.session.add(pet_row)
            elif legacy_key=="online:pet_state" and isinstance(decoded,dict):
                pet_row=UserPet.query.get(g.user_id) or UserPet(user_id=g.user_id)
                pet_row.state=decoded;db.session.add(pet_row)
            elif legacy_key.startswith("online:achievement:") and isinstance(decoded,dict):
                achievement_id=legacy_key.removeprefix("online:achievement:")
                if db.session.get(Achievement,achievement_id) and not UserAchievement.query.filter_by(user_id=g.user_id,achievement_id=achievement_id).first():
                    db.session.add(UserAchievement(user_id=g.user_id,achievement_id=achievement_id,
                        earned_at=_legacy_datetime(decoded.get("earned_at")) or datetime.now(timezone.utc)))
            if legacy_key=="assessment_history_v1" and isinstance(decoded,list):
                for session_index,session in enumerate(decoded):
                    if not isinstance(session,dict):continue
                    if session.get("mode")=="exam":continue
                    session_id=str(session.get("session_id",session_index))[:80]
                    session_start=_legacy_datetime(session.get("created_at"))
                    session_end=_legacy_datetime(session.get("finished_at"))
                    items=session.get("items",[])
                    if not isinstance(items,list):continue
                    for index,detail in enumerate(items):
                        if not isinstance(detail,dict):continue
                        source_id=f"{key}:assessment:{session_id}:{index}"[:160]
                        if HistoricalAttempt.query.filter_by(user_id=g.user_id,source_id=source_id).first():continue
                        subject_name=str(detail.get("subject",session.get("subject","")))[:200]
                        topic_name=str(detail.get("topic",session.get("topic","")))[:200]
                        prompt_text=str(detail.get("prompt",detail.get("question","")))[:10000]
                        answer_text=str(detail.get("answer",""))[:10000]
                        locally_correct=bool(detail.get("correct",False))
                        detail_time=_legacy_datetime(detail.get("created_at") or session.get("finished_at") or session.get("created_at")) or datetime.now(timezone.utc)
                        if session_start and session_end:
                            duplicate=HistoricalAttempt.query.filter_by(user_id=g.user_id,subject=subject_name,topic=topic_name,
                                prompt=prompt_text,answer=answer_text,locally_correct=locally_correct,is_historical=True).filter(
                                    HistoricalAttempt.created_at>=session_start,HistoricalAttempt.created_at<=session_end).first()
                            if duplicate:
                                question_id=detail.get("question_id")
                                if isinstance(question_id,str) and db.session.query(Question.id).filter_by(id=question_id).first() and duplicate.question_id is None:duplicate.question_id=question_id
                                continue
                        question_id=detail.get("question_id")
                        if not isinstance(question_id,str) or not db.session.query(Question.id).filter_by(id=question_id).first():question_id=None
                        db.session.add(HistoricalAttempt(user_id=g.user_id,source_id=source_id,question_id=question_id,
                            subject=subject_name,topic=topic_name,prompt=prompt_text,answer=answer_text,
                            expected=str(detail.get("expected",detail.get("expected_answer","")))[:10000],
                            locally_correct=locally_correct,is_historical=True,created_at=detail_time))
            elif legacy_key=="assessment_mistakes_v1" and isinstance(decoded,list):
                for index,entry in enumerate(decoded):
                    if not isinstance(entry,dict):continue
                    source_id="legacy-mistake:"+str(entry.get("mistake_id",f"{key}:{index}"))[:130]
                    mistake=MistakeRecord.query.filter_by(user_id=g.user_id,source_id=source_id).first()
                    if mistake is None:mistake=MistakeRecord(user_id=g.user_id,source_id=source_id,is_historical=True)
                    question=entry.get("question") if isinstance(entry.get("question"),dict) else {}
                    state=str(entry.get("status","open"))
                    mistake.subject=str(entry.get("subject",""))[:200];mistake.topic=str(entry.get("topic",""))[:200]
                    mistake.prompt=str(question.get("prompt",entry.get("prompt","")))[:10000]
                    mistake.answer=str(entry.get("last_answer",""))[:10000]
                    mistake.resolved=state=="resolved";mistake.status=state if state in {"open","later","resolved"} else "open"
                    try:mistake.times_missed=max(1,int(entry.get("times_missed",1)))
                    except (TypeError,ValueError):mistake.times_missed=1
                    mistake.last_review_answer=str(entry.get("last_review_answer",""))[:10000]
                    mistake.created_at=_legacy_datetime(entry.get("created_at")) or datetime.now(timezone.utc)
                    db.session.add(mistake)
        payload={k:v for k,v in payload.items() if k not in {"xp","xp_awarded"}}
        payload["verification"]="legacy_unverified"
        activity=UserActivity(user_id=g.user_id,event_key=key,event_type="legacy_"+kind[:60],payload=payload)
        activity.occurred_at=_legacy_datetime(payload.get("created_at") or payload.get("finished_at") or payload.get("updated_at")) or datetime.now(timezone.utc)
        db.session.add(activity)
        imported+=1
    if data.get("is_last"):
        db.session.add(HistoricalImport(user_id=g.user_id,source_hash=source_hash,record_count=imported))
    db.session.commit()
    return jsonify(imported=imported,duplicates=len(records)-imported),201
