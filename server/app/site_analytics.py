from datetime import datetime, time, timedelta, timezone
from uuid import UUID, uuid4

from flask import current_app, g, jsonify, request
from sqlalchemy import Integer, Numeric, String, and_, case, cast, func, inspect
from sqlalchemy.exc import SQLAlchemyError

from .extensions import db, limiter
from .models import (ExamResult, Profile, Question, SiteEvent, Subject, Topic, UserActivity,
                     UserAnswer)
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


@api.post("/me/learning-time")
@require_user
@limiter.limit("180 per hour")
def record_learning_time():
    body=request.get_json(silent=True)
    if not isinstance(body,dict):return jsonify(error="Ожидался JSON-объект"),400
    try:event_key=str(UUID(body.get("event_key","")))
    except (ValueError,TypeError,AttributeError):return jsonify(error="event_key должен быть UUID"),400
    seconds=body.get("seconds")
    if isinstance(seconds,bool) or not isinstance(seconds,int) or not 1<=seconds<=30:
        return jsonify(error="Временной сегмент должен составлять от 1 до 30 секунд"),400
    try:
        occurred_at=datetime.fromisoformat(str(body.get("occurred_at","")).replace("Z","+00:00"))
        if occurred_at.tzinfo is None:return jsonify(error="Временной сегмент должен содержать часовой пояс"),400
        occurred_at=occurred_at.astimezone(timezone.utc)
    except (TypeError,ValueError):return jsonify(error="Некорректное время сегмента"),400
    now=datetime.now(timezone.utc)
    if occurred_at>now+timedelta(minutes=5) or occurred_at<now-timedelta(days=180):
        return jsonify(error="Время сегмента выходит за допустимый период"),400
    key="web-time:"+event_key
    if UserActivity.query.filter_by(user_id=g.user_id,event_key=key).first():
        return jsonify(accepted=True,duplicate=True)
    hour_start=occurred_at.replace(minute=0,second=0,microsecond=0);hour_end=hour_start+timedelta(hours=1)
    recent=UserActivity.query.filter_by(user_id=g.user_id,event_type="learning_time").filter(
        UserActivity.occurred_at>=hour_start,UserActivity.occurred_at<hour_end).all()
    used=sum(int((row.payload or {}).get("seconds",0)) for row in recent)
    if used+seconds>3600:return jsonify(error="Достигнут предел учитываемого времени за час"),429
    db.session.add(UserActivity(user_id=g.user_id,event_key=key,event_type="learning_time",
        payload={"seconds":seconds,"source":"website"},occurred_at=occurred_at))
    try:db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        # Concurrent retries can race on the unique constraint. Treat the committed row as success.
        if UserActivity.query.filter_by(user_id=g.user_id,event_key=key).first():return jsonify(accepted=True,duplicate=True)
        current_app.logger.warning("Website learning time unavailable")
        return jsonify(error="Не удалось сохранить учебное время",code="learning_time_unavailable"),503
    return jsonify(accepted=True,duplicate=False)


@api.get("/me/learning-time")
@require_user
@limiter.limit("60 per minute")
def my_learning_time():
    now=datetime.now(timezone.utc);today=datetime.combine(now.date(),time.min,tzinfo=timezone.utc)
    week=now-timedelta(days=7);month=now-timedelta(days=30)
    dialect=db.engine.dialect.name
    raw=UserActivity.payload["seconds"].as_string()
    if dialect=="postgresql":
        value_type=func.json_typeof(UserActivity.payload["seconds"])
        valid_integer_text=raw.op("~")(r"^[[:space:]]*[+-]?[0-9]+[[:space:]]*$")
        numeric_value=cast(raw,Numeric())
        string_value=case((valid_integer_text,numeric_value),else_=0)
        value=case(
            (value_type=="boolean",case((raw=="true",1),else_=0)),
            (value_type=="number",numeric_value),
            (value_type=="string",string_value),
            else_=0,
        )
    elif dialect=="sqlite":
        value_type=func.json_type(UserActivity.payload,"$.seconds")
        raw=cast(func.json_extract(UserActivity.payload,"$.seconds"),String())
        trimmed=func.trim(raw)
        unsigned=case((func.substr(trimmed,1,1).in_(("+","-")),func.substr(trimmed,2)),else_=trimmed)
        valid_integer_text=and_(func.length(unsigned)>0,unsigned.op("NOT GLOB")("*[^0-9]*"))
        numeric_value=cast(raw,Numeric())
        string_value=case((valid_integer_text,numeric_value),else_=0)
        value=case(
            (value_type=="true",1),
            (value_type=="false",0),
            (value_type.in_(("integer","real")),numeric_value),
            (value_type=="text",string_value),
            else_=0,
        )
    else:
        # Keep the endpoint portable for uncommon development dialects; deployed
        # PostgreSQL and the SQLite test database both aggregate in SQL above.
        rows=UserActivity.query.with_entities(UserActivity.occurred_at,UserActivity.payload).filter_by(
            user_id=g.user_id,event_type="learning_time").all()
        totals={"today":0,"week":0,"month":0,"all":0}
        for occurred_at,payload in rows:
            try:seconds=max(0,min(30,int((payload or {}).get("seconds",0))))
            except (TypeError,ValueError):continue
            totals["all"]+=seconds
            if occurred_at>=today:totals["today"]+=seconds
            if occurred_at>=week:totals["week"]+=seconds
            if occurred_at>=month:totals["month"]+=seconds
        return jsonify(seconds=totals,has_data=bool(rows),updated_at=now.isoformat(),timezone="UTC")

    # Match the prior Python rule: int() truncates fractional JSON numbers toward
    # zero, then each event is clamped to [0, 30]. Clamp before integer conversion
    # to avoid overflow on unusually large but valid JSON numbers.
    seconds=cast(case((value<=0,0),(value>=30,30),else_=cast(value,Integer())),Integer())
    base=UserActivity.query.filter_by(user_id=g.user_id,event_type="learning_time")
    rows=base.with_entities(
        func.count(UserActivity.id),
        func.coalesce(func.sum(case((UserActivity.occurred_at>=today,seconds),else_=0)),0),
        func.coalesce(func.sum(case((UserActivity.occurred_at>=week,seconds),else_=0)),0),
        func.coalesce(func.sum(case((UserActivity.occurred_at>=month,seconds),else_=0)),0),
        func.coalesce(func.sum(seconds),0),
    ).one()
    count,today_total,week_total,month_total,all_total=rows
    totals={"today":int(today_total),"week":int(week_total),"month":int(month_total),"all":int(all_total)}
    return jsonify(seconds=totals,has_data=bool(count),updated_at=now.isoformat(),timezone="UTC")


@api.get("/me/ai-analytics")
@require_user
@limiter.limit("60 per minute")
def my_ai_analytics():
    query=UserActivity.query.filter_by(user_id=g.user_id,event_type="ai_diagnostic")
    total=query.count()
    summary_rows=query.with_entities(UserActivity.payload).all()
    rows=query.order_by(UserActivity.occurred_at.desc()).limit(200).all()
    records=[dict(occurred_at=row.occurred_at.isoformat(),**(row.payload or {})) for row in rows]
    durations=[int((row[0] or {}).get("duration_ms",0)) for row in summary_rows if isinstance((row[0] or {}).get("duration_ms"),int)]
    return jsonify(total=total,successes=sum((row[0] or {}).get("status")=="success" for row in summary_rows),
        failures=sum((row[0] or {}).get("status")=="failed" for row in summary_rows),
        average_duration_ms=round(sum(durations)/len(durations)) if durations else None,
        items=records,has_data=bool(total),note="Показываются только диагностики, синхронизированные в аккаунт Desktop.")


@api.get("/admin/ai-analytics")
@require_admin
@limiter.limit("60 per minute")
def admin_ai_analytics():
    period=request.args.get("period","7")
    operation=request.args.get("operation","").strip()
    status=request.args.get("status","").strip()
    if period not in {"today","7","30","all"}:
        return jsonify(error="Период должен быть today, 7, 30 или all"),400
    if status and status not in {"success","failed"}:
        return jsonify(error="Недопустимый статус диагностики"),400
    if len(operation)>80 or any(not (char.isalnum() or char in "_.:/ -") for char in operation):
        return jsonify(error="Недопустимый тип операции"),400
    now=datetime.now(timezone.utc)
    cutoff=(datetime.combine(now.date(),time.min,tzinfo=timezone.utc) if period=="today" else
            now-timedelta(days=int(period)) if period in {"7","30"} else None)
    query=UserActivity.query.filter_by(event_type="ai_diagnostic")
    if cutoff is not None:query=query.filter(UserActivity.occurred_at>=cutoff)
    operation_expr=UserActivity.payload["operation"].as_string()
    status_expr=UserActivity.payload["status"].as_string()
    duration_expr=cast(UserActivity.payload["duration_ms"].as_string(),Integer)
    if operation:query=query.filter(operation_expr==operation)
    if status:query=query.filter(status_expr==status)
    try:
        count,successes,failures,average=(query.with_entities(
            func.count(UserActivity.id),
            func.coalesce(func.sum(case((status_expr=="success",1),else_=0)),0),
            func.coalesce(func.sum(case((status_expr=="failed",1),else_=0)),0),
            func.avg(duration_expr)).one())
        operations=(UserActivity.query.filter_by(event_type="ai_diagnostic")
                    .with_entities(operation_expr).distinct().order_by(operation_expr).all())
        rows=(query.with_entities(UserActivity.occurred_at,UserActivity.payload)
              .order_by(UserActivity.occurred_at.desc(),UserActivity.id.desc()).limit(100).all())
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.warning("Admin AI diagnostics query failed",exc_info=True)
        return jsonify(error="Не удалось загрузить диагностику из базы данных",code="admin_ai_analytics_unavailable"),503
    items=[]
    for occurred_at,payload in rows:
        item=dict(payload or {})
        item["occurred_at"]=occurred_at.isoformat() if occurred_at else None
        items.append(item)
    return jsonify(period=period,operation=operation or None,status=status or None,total=int(count or 0),
        successes=int(successes or 0),failures=int(failures or 0),
        average_duration_ms=round(float(average)) if average is not None else None,
        operations=[row[0] for row in operations if row[0]],items=items,has_data=bool(count),
        refreshed_at=now.isoformat(),timezone="UTC")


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
    learning_types=("attempt","exam","progress","lesson_complete","learning_time")
    activity_query = db.session.query(UserActivity.user_id).filter(
        UserActivity.event_type.in_(learning_types),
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
    start_filter=() if period=="all" else (UserActivity.occurred_at>=cutoffs[period],)
    learning_rows=UserActivity.query.filter(UserActivity.event_type=="learning_time",*start_filter).all()
    learning_seconds=0
    seconds_by_user={}
    for row in learning_rows:
        try:seconds=max(0,min(30,int((row.payload or {}).get("seconds",0))))
        except (TypeError,ValueError):continue
        learning_seconds+=seconds;seconds_by_user[row.user_id]=seconds_by_user.get(row.user_id,0)+seconds
    answer_query=(UserAnswer.query.join(Question,UserAnswer.question_id==Question.id)
        .join(Topic,Question.topic_id==Topic.id).join(Subject,Topic.subject_id==Subject.id)
        .filter(Question.is_active.is_(True),Topic.is_active.is_(True),Subject.is_active.is_(True)))
    if period!="all":answer_query=answer_query.filter(UserAnswer.created_at>=cutoffs[period])
    learning_answers=answer_query.count()
    correct_answers=answer_query.filter(UserAnswer.is_correct.is_(True)).count()
    exam_query=ExamResult.query
    if period!="all":exam_query=exam_query.filter(ExamResult.completed_at>=cutoffs[period])
    exam_rows=exam_query.all()
    popular_query=(db.session.query(Topic.name,db.func.count(UserAnswer.id).label("attempts"))
        .join(Question,Question.topic_id==Topic.id).join(UserAnswer,UserAnswer.question_id==Question.id)
        .join(Subject,Subject.id==Topic.subject_id)
        .filter(Topic.is_active.is_(True),Subject.is_active.is_(True),Question.is_active.is_(True)))
    if period!="all":popular_query=popular_query.filter(UserAnswer.created_at>=cutoffs[period])
    popular=[dict(topic=name,attempts=int(count)) for name,count in popular_query.group_by(Topic.id,Topic.name).order_by(db.func.count(UserAnswer.id).desc()).limit(8).all()]
    metric.update(registrations_today=registrations_today, registrations_7d=registrations_7d,
                  registrations_30d=registrations_30d,active_users=len(active_ids),
                  learning_answers=learning_answers,correct_answers=correct_answers,incorrect_answers=learning_answers-correct_answers,
                  completed_exams=len(exam_rows),average_exam_score=round(sum(float(x.score or 0) for x in exam_rows)/len(exam_rows),1) if exam_rows else None,
                  learning_seconds=learning_seconds if learning_rows else None,
                  average_learning_seconds=round(learning_seconds/len(seconds_by_user)) if seconds_by_user else None)
    for row in Profile.query.filter(*((Profile.created_at>=cutoffs[period],) if period!="all" else ())).with_entities(db.func.date(Profile.created_at),db.func.count(Profile.id)).group_by(db.func.date(Profile.created_at)).all():
        key=row[0].isoformat() if hasattr(row[0],"isoformat") else str(row[0])
        point=next((item for item in days if item["date"]==key),None)
        if point is None:point={"date":key,"page_views":0,"registrations":0,"downloads":0};days.append(point)
        point["registrations"]=int(row[1])
    activity_chart=db.session.query(db.func.date(UserActivity.occurred_at),db.func.count(UserActivity.id)).filter(
        UserActivity.event_type.in_(("attempt","exam","lesson_complete")),
        *((UserActivity.occurred_at>=cutoffs[period],) if period!="all" else ())).group_by(db.func.date(UserActivity.occurred_at)).all()
    by_date={row["date"]:row for row in days}
    for date_value,count in activity_chart:
        key=date_value.isoformat() if hasattr(date_value,"isoformat") else str(date_value)
        point=by_date.setdefault(key,{"date":key,"page_views":0,"registrations":0,"downloads":0});point["learning_events"]=int(count)
    for row in learning_rows:
        key=row.occurred_at.date().isoformat();point=by_date.setdefault(key,{"date":key,"page_views":0,"registrations":0,"downloads":0})
        point["learning_seconds"]=point.get("learning_seconds",0)+int((row.payload or {}).get("seconds",0))
    days=sorted(by_date.values())[-365:]
    return jsonify(has_history=bool(has_events), period=period, metrics=metric, days=days,popular_topics=popular,
                   refreshed_at=now.isoformat(),timezone="UTC",
                   latest_registrations=latest_registrations, latest_downloads=latest_downloads)
