from datetime import datetime, time, timedelta, timezone
from uuid import UUID, uuid4

from flask import current_app, g, jsonify, request
from sqlalchemy import func, inspect
from sqlalchemy.exc import SQLAlchemyError

from .extensions import db, limiter
from .models import Profile, SiteEvent, UserActivity
from .routes import api, require_admin, require_user


def _visitor_id():
    raw = request.cookies.get("lrnm_visitor", "")
    try:
        return str(UUID(raw)), False
    except (ValueError, TypeError, AttributeError):
        return str(uuid4()), True


@api.post("/analytics/event")
@require_user
@limiter.limit("20 per hour")
def record_auth_event():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify(error="Ожидался JSON-объект"), 400
    event_type = body.get("event_type")
    event_key = body.get("event_key")
    if event_type not in {"login", "registration"}:
        return jsonify(error="Недопустимый тип события"), 400
    try:
        event_key = str(UUID(event_key))
    except (ValueError, TypeError, AttributeError):
        return jsonify(error="event_key должен быть UUID"), 400
    if event_type == "registration" and SiteEvent.query.filter_by(user_id=g.user_id, event_type="registration").first():
        return jsonify(accepted=True, duplicate=True)
    visitor_id, _ = _visitor_id()
    exists = SiteEvent.query.filter_by(event_key=event_key).first()
    if exists:
        return jsonify(accepted=True, duplicate=True)
    db.session.add(SiteEvent(event_key=event_key, event_type=event_type, visitor_id=visitor_id,
                             user_id=g.user_id, path="/register" if event_type == "registration" else "/login"))
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.warning("Website analytics event unavailable (event=%s)", event_type)
        return jsonify(error="Учёт события временно недоступен", code="analytics_unavailable"), 503
    response = jsonify(accepted=True, duplicate=False)
    response.set_cookie("lrnm_visitor", visitor_id, max_age=31536000, httponly=True,
                        secure=request.is_secure or request.headers.get("X-Forwarded-Proto","").split(",",1)[0].strip()=="https",
                        samesite="Lax", path="/")
    return response


@api.get("/admin/site-analytics")
@require_admin
@limiter.limit("60 per minute")
def site_analytics():
    period = request.args.get("period", "7")
    now = datetime.now(timezone.utc)
    today_start = datetime.combine(now.date(), time.min, tzinfo=timezone.utc)
    cutoffs = {"today": today_start, "7": now - timedelta(days=7), "30": now - timedelta(days=30)}
    if period not in {"today", "7", "30", "all"}:
        return jsonify(error="Период должен быть today, 7, 30 или all"), 400
    has_events = inspect(db.engine).has_table("site_events")
    metric = {"page_views": None, "unique_visitors": None, "active_users": None,
              "downloads": None, "logins":None,"registration_events":None,
              "desktop_activity":None,"profiles_total": Profile.query.count()}
    days, latest_downloads = [], []
    activity_query = db.session.query(UserActivity.user_id).filter(
        *((UserActivity.occurred_at >= cutoffs[period],) if period != "all" else ())).distinct()
    active_ids={row[0] for row in activity_query}
    if has_events:
        query = SiteEvent.query
        if period != "all":
            query = query.filter(SiteEvent.created_at >= cutoffs[period])
        metric["page_views"] = query.filter_by(event_type="page_view").count()
        metric["unique_visitors"] = db.session.query(func.count(func.distinct(SiteEvent.visitor_id))).filter(
            SiteEvent.event_type == "page_view",
            *((SiteEvent.created_at >= cutoffs[period],) if period != "all" else ())).scalar() or 0
        metric["downloads"] = query.filter_by(event_type="download").count()
        metric["logins"] = query.filter_by(event_type="login").count()
        metric["registration_events"] = query.filter_by(event_type="registration").count()
        active_ids.update(x[0] for x in db.session.query(SiteEvent.user_id).filter(
            SiteEvent.user_id.isnot(None), SiteEvent.event_type == "login",
            *((SiteEvent.created_at >= cutoffs[period],) if period != "all" else ())).distinct())
        chart_query = db.session.query(func.date(SiteEvent.created_at), SiteEvent.event_type,
                                       func.count(SiteEvent.id)).filter(
            *((SiteEvent.created_at >= cutoffs[period],) if period != "all" else ())).group_by(
                func.date(SiteEvent.created_at), SiteEvent.event_type).all()
        by_day = {}
        for day, kind, count in chart_query:
            key = day.isoformat() if hasattr(day, "isoformat") else str(day)
            by_day.setdefault(key, {"date": key, "page_views": 0, "registrations": 0, "downloads": 0})
            if kind == "page_view": by_day[key]["page_views"] = int(count)
            elif kind == "registration": by_day[key]["registrations"] = int(count)
            elif kind == "download": by_day[key]["downloads"] = int(count)
        days = [by_day[key] for key in sorted(by_day)][-365:]
        latest_downloads = [dict(created_at=row.created_at.isoformat()) for row in
                            SiteEvent.query.filter_by(event_type="download").order_by(SiteEvent.created_at.desc()).limit(8)]
    registrations_today = Profile.query.filter(Profile.created_at >= today_start).count()
    registrations_7d = Profile.query.filter(Profile.created_at >= now - timedelta(days=7)).count()
    registrations_30d = Profile.query.filter(Profile.created_at >= now - timedelta(days=30)).count()
    latest_registrations = [dict(username=row.username, created_at=row.created_at.isoformat() if row.created_at else None)
                            for row in Profile.query.order_by(Profile.created_at.desc()).limit(8)]
    metric.update(registrations_today=registrations_today, registrations_7d=registrations_7d,
                  registrations_30d=registrations_30d,active_users=len(active_ids))
    return jsonify(has_history=bool(has_events), period=period, metrics=metric, days=days,
                   refreshed_at=now.isoformat(),timezone="UTC",
                   latest_registrations=latest_registrations, latest_downloads=latest_downloads)
