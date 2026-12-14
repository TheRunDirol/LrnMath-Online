"""Admin-authored, server-persisted Website notifications."""
from uuid import uuid4

from flask import g, jsonify, request
from sqlalchemy import func, insert, literal, select, update

from .extensions import db
from .models import AdminNotification, AuditLog, Profile
from .routes import api, require_admin, require_user


@api.get("/admin/notifications")
@require_admin
def admin_notification_history():
    rows=(db.session.query(AdminNotification.campaign_id,AdminNotification.title,AdminNotification.body,
                           AdminNotification.actor_id,func.min(AdminNotification.created_at),
                           func.count(AdminNotification.id))
          .filter(AdminNotification.actor_id.isnot(None))
          .group_by(AdminNotification.campaign_id,AdminNotification.title,AdminNotification.body,
                    AdminNotification.actor_id)
          .order_by(func.min(AdminNotification.created_at).desc()).limit(100).all())
    return jsonify(items=[dict(campaign_id=campaign,title=title,body=body,actor_id=actor,
                               created_at=created.isoformat(),recipient_count=int(count))
                          for campaign,title,body,actor,created,count in rows])


@api.post("/admin/notifications")
@require_admin
def create_admin_notification():
    data=request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="Передайте уведомление в формате JSON-объекта"),400
    title=data.get("title");body=data.get("body");recipient=data.get("recipient","all")
    if not isinstance(title,str) or not title.strip() or len(title.strip())>140:
        return jsonify(error="Укажите заголовок уведомления длиной до 140 символов"),400
    if not isinstance(body,str) or not body.strip() or len(body.strip())>4000:
        return jsonify(error="Укажите текст уведомления длиной до 4000 символов"),400
    if recipient!="all" and not isinstance(recipient,str):
        return jsonify(error="Получатель должен быть all или идентификатором пользователя"),400
    campaign=str(uuid4());created_at=func.now()
    recipients=select(Profile.id).where(Profile.is_active.is_(True))
    if recipient!="all":
        account=db.session.get(Profile,recipient)
        if account is None:return jsonify(error="Пользователь не найден"),404
        if not account.is_active:return jsonify(error="Получатель заблокирован"),409
        recipients=select(Profile.id).where(Profile.id==recipient,Profile.is_active.is_(True))
    source=select(literal(campaign),literal(g.user_id),Profile.id,literal(title.strip()),literal(body.strip()),created_at).where(
        Profile.id.in_(recipients.with_only_columns(Profile.id)))
    insert_statement=insert(AdminNotification).from_select(
        ["campaign_id","actor_id","user_id","title","body","created_at"],source).returning(AdminNotification.id)
    delivered=len(db.session.execute(insert_statement).all())
    if delivered==0:
        db.session.rollback()
        return jsonify(error="Не найдено активных получателей"),409
    db.session.add(AuditLog(actor_id=g.user_id,action="send_notification",target_type="notification",target_id=campaign))
    db.session.commit()
    return jsonify(campaign_id=campaign,recipient_count=delivered),201


@api.get("/me/notifications")
@require_user
def my_notifications():
    rows=(AdminNotification.query.filter_by(user_id=g.user_id)
          .order_by(AdminNotification.created_at.desc(),AdminNotification.id.desc()).limit(100).all())
    return jsonify(items=[dict(id=row.id,campaign_id=row.campaign_id,title=row.title,body=row.body,
                               created_at=row.created_at.isoformat(),read_at=row.read_at.isoformat() if row.read_at else None,
                               dismissed_at=row.dismissed_at.isoformat() if row.dismissed_at else None)
                          for row in rows])


@api.post("/me/notifications/<int:notification_id>/read")
@require_user
def mark_my_notification_read(notification_id):
    result=db.session.execute(update(AdminNotification).where(
        AdminNotification.id==notification_id,AdminNotification.user_id==g.user_id,
        AdminNotification.read_at.is_(None),AdminNotification.dismissed_at.is_(None)).values(read_at=func.now()))
    if not result.rowcount:
        exists=db.session.query(AdminNotification.id).filter_by(id=notification_id,user_id=g.user_id).first()
        if not exists:return jsonify(error="Уведомление не найдено"),404
    db.session.commit()
    return jsonify(ok=True)


@api.post("/me/notifications/read-all")
@require_user
def mark_all_my_notifications_read():
    result=db.session.execute(update(AdminNotification).where(
        AdminNotification.user_id==g.user_id,AdminNotification.read_at.is_(None),AdminNotification.dismissed_at.is_(None)
    ).values(read_at=func.now()))
    db.session.commit()
    return jsonify(updated=int(result.rowcount or 0))


@api.delete("/me/notifications/<int:notification_id>")
@require_user
def dismiss_my_notification(notification_id):
    exists=db.session.query(AdminNotification.id).filter_by(id=notification_id,user_id=g.user_id).first()
    if not exists:return jsonify(error="Уведомление не найдено"),404
    db.session.execute(update(AdminNotification).where(
        AdminNotification.id==notification_id,AdminNotification.user_id==g.user_id,
        AdminNotification.dismissed_at.is_(None)).values(dismissed_at=func.now(),read_at=func.now()))
    db.session.commit()
    return jsonify(ok=True)


@api.delete("/me/notifications")
@require_user
def dismiss_all_my_notifications():
    db.session.execute(update(AdminNotification).where(
        AdminNotification.user_id==g.user_id,AdminNotification.dismissed_at.is_(None)
    ).values(dismissed_at=func.now(),read_at=func.now()))
    db.session.commit()
    return jsonify(ok=True)
