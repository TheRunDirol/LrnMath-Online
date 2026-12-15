"""Confirmed account deletion while retaining an anonymous FK tombstone."""
import json
import time
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen
from uuid import uuid4

from flask import current_app, g, jsonify, request
from sqlalchemy import delete, update

from .avatar_storage import AvatarStorageError, storage_path, storage_request
from .extensions import db, limiter
from .models import AdminNotification, AuditLog, Profile, SiteEvent
from .routes import api, require_admin, require_user


def _auth_request(method, path, payload=None, admin=False):
    base=current_app.config.get("SUPABASE_URL","").rstrip("/")
    key=current_app.config.get("SUPABASE_SECRET_KEY" if admin else "SUPABASE_PUBLISHABLE_KEY","")
    if not base or not key:raise RuntimeError("auth_config")
    headers={"apikey":key,"Content-Type":"application/json"}
    if admin and key.count(".")==2:headers["Authorization"]=f"Bearer {key}"
    body=json.dumps(payload).encode("utf-8") if payload is not None else None
    req=Request(base+"/auth/v1/"+path,data=body,headers=headers,method=method)
    try:
        with urlopen(req,timeout=10) as response:return json.loads(response.read().decode("utf-8") or "{}")
    except HTTPError as error:
        if admin and method=="DELETE" and error.code==404:
            try:
                body=json.loads(error.read(2048).decode("utf-8"))
                code=body.get("code") if isinstance(body,dict) else None
            except (OSError,ValueError,UnicodeError):code=None
            if code in {"user_not_found","user_not_exists"}:return {}
        if not admin and method=="POST" and error.code in (400,401,403):
            return {}  # Incorrect credentials; do not expose the Auth response.
        current_app.logger.warning("account_auth_step_failed method=%s status=%s",method,error.code)
        raise RuntimeError("auth_unavailable") from error
    except (URLError,TimeoutError,ValueError,OSError) as error:
        current_app.logger.warning("account_auth_step_failed method=%s reason=%s",method,type(error).__name__)
        raise RuntimeError("auth_unavailable") from error


def _verify_password(password, expected_id, email):
    if not isinstance(password,str) or not password or not email:return False
    result=_auth_request("POST","token?grant_type=password",{"email":email,"password":password})
    return isinstance(result,dict) and (result.get("user") or {}).get("id")==expected_id


def _recent_google_authentication():
    """Use Supabase's signed authentication time, never a refreshed token's iat."""
    claims=getattr(g,"auth_claims",{}) or {}
    methods=claims.get("amr") or []
    now=time.time()
    return any(isinstance(item,dict) and item.get("method")=="oauth"
               and isinstance(item.get("timestamp"),(int,float))
               and 0<=now-item["timestamp"]<=300 for item in methods)


def _delete_account(target_id, actor_id):
    # Acquire administrator row locks in a stable order before locking the
    # target; this also avoids deadlocks when two admins delete each other.
    active_admins=Profile.query.filter_by(role="admin",is_active=True).order_by(Profile.id).with_for_update().all()
    target=Profile.query.filter_by(id=target_id).with_for_update().first()
    if target is None:return jsonify(error="Аккаунт не найден"),404
    if target.role=="admin" and target.is_active:
        if len(active_admins)<=1:return jsonify(error="Нельзя удалить последнего администратора"),409
    avatar=storage_path(target.avatar_url,target_id) if target.avatar_url else None
    # Commit the access block before touching either external service.
    target.is_active=False
    target.deletion_started_at=target.deletion_started_at or datetime.now(timezone.utc)
    db.session.add(AuditLog(actor_id=actor_id,action="account_deletion_requested",target_type="profile",target_id=target_id))
    db.session.commit()
    db.session.remove()
    if avatar:
        try:storage_request("DELETE",avatar)
        except AvatarStorageError as error:
            if getattr(error.__cause__,"code",None)==404:
                pass  # A previous attempt already removed this exact object.
            else:
                current_app.logger.warning("account_deletion_pending step=storage")
                return jsonify(error="Удаление фотографии пока не завершено. Обратитесь к администратору."),503
    try:_auth_request("DELETE","admin/users/"+quote(target_id,safe=""),admin=True)
    except RuntimeError:
        current_app.logger.warning("account_deletion_pending step=auth")
        return jsonify(error="Удаление аккаунта пока не завершено. Обратитесь к администратору."),503
    try:
        # Delete only rows whose user_id belongs to this account. Reverse FK order
        # keeps dependent personal rows before their parent rows.
        for table in reversed(db.metadata.sorted_tables):
            if table.name in {"profiles","site_events","admin_notifications"} or "user_id" not in table.c:continue
            db.session.execute(delete(table).where(table.c.user_id==target_id))
        db.session.execute(delete(AdminNotification).where(
            AdminNotification.user_id==target_id,AdminNotification.actor_id.is_(None)))
        db.session.execute(update(AdminNotification).where(AdminNotification.user_id==target_id).values(user_id=None))
        # Keep aggregate site history while unlinking the account and its
        # browser identifier from those events.
        db.session.execute(update(SiteEvent).where(SiteEvent.user_id==target_id).values(
            user_id=None,visitor_id=str(uuid4())))
        target=db.session.get(Profile,target_id)
        target.email=None;target.username=None;target.avatar_url=None;target.birth_date=None;target.country_code=None
        target.education="";target.study_course="";target.onboarding_completed=False;target.is_active=False
        db.session.add(AuditLog(actor_id=actor_id,action="account_deleted",target_type="profile",target_id=target_id))
        db.session.commit()
    except Exception as error:
        db.session.rollback()
        current_app.logger.error("account_deletion_pending step=database type=%s",type(error).__name__)
        return jsonify(error="Удаление данных пока не завершено. Обратитесь к администратору."),503
    return jsonify(ok=True,status="deleted")


@api.post("/me/delete-account")
@require_user
@limiter.limit("3 per hour", key_func=lambda: f"account-delete:{g.user_id}")
def delete_own_account():
    data=request.get_json(silent=True)
    if not isinstance(data,dict) or data.get("confirmation")!="УДАЛИТЬ":
        return jsonify(error="Подтвердите удаление аккаунта"),400
    if data.get("oauth_reauthenticated") is True:
        verified=_recent_google_authentication()
        if not verified:return jsonify(error="Повторно войдите через Google перед удалением аккаунта"),403
    else:
        if not data.get("password"):return jsonify(error="Введите текущий пароль"),400
        account=db.session.get(Profile,g.user_id)
        email=account.email if account else None
        db.session.remove()
        try:verified=_verify_password(data["password"],g.user_id,email)
        except RuntimeError:return jsonify(error="Не удалось подтвердить пароль. Попробуйте позже"),503
    if not verified:
        return jsonify(error="Не удалось подтвердить пароль"),403
    return _delete_account(g.user_id,g.user_id)


@api.post("/admin/users/<user_id>/delete-account")
@require_admin
@limiter.limit("3 per hour", key_func=lambda: f"admin-account-delete:{g.user_id}")
def delete_admin_selected_account(user_id):
    data=request.get_json(silent=True)
    if not isinstance(data,dict) or data.get("confirmation")!="УДАЛИТЬ" or not data.get("password"):
        return jsonify(error="Подтвердите удаление и введите пароль администратора"),400
    actor=db.session.get(Profile,g.user_id)
    email=actor.email if actor else None
    db.session.remove()
    try:verified=_verify_password(data["password"],g.user_id,email)
    except RuntimeError:return jsonify(error="Не удалось подтвердить пароль администратора. Попробуйте позже"),503
    if not verified:
        return jsonify(error="Не удалось подтвердить пароль администратора"),403
    return _delete_account(user_id,g.user_id)
