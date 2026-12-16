from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from uuid import UUID, uuid4

from flask import current_app, g, jsonify, request
from sqlalchemy import Integer, Numeric, String, and_, case, cast, func, inspect, literal_column, or_
from sqlalchemy.exc import SQLAlchemyError

from .extensions import db, limiter
from .models import (ExamResult, Profile, Question, SiteEvent, Subject, Topic, UserActivity,
                     UserAnswer)
from .routes import api, require_admin, require_user


# A bound zone gets different PostgreSQL parameter positions in SELECT and
# GROUP BY, yielding SQLSTATE 42803. This trusted constant compiles identically.
_ALMATY_SQL_ZONE=literal_column("'Asia/Almaty'")


def _local_date(column, dialect):
    if dialect=="postgresql":
        return func.date(func.timezone(_ALMATY_SQL_ZONE,column))
    return func.date(func.datetime(column,"+5 hours"))


def _local_hour(column, dialect):
    if dialect=="postgresql":
        return func.extract("hour",func.timezone(_ALMATY_SQL_ZONE,column))
    return func.strftime("%H",func.datetime(column,"+5 hours"))


def _local_month(column, dialect):
    if dialect=="postgresql":
        return func.date(func.date_trunc(literal_column("'month'"),func.timezone(_ALMATY_SQL_ZONE,column)))
    return func.strftime("%Y-%m-01",func.datetime(column,"+5 hours"))


def _learning_seconds_expressions():
    """Return safe SQL expressions matching the per-event learning-time rules."""
    raw=UserActivity.payload["seconds"].as_string()
    dialect=db.engine.dialect.name
    if dialect=="postgresql":
        value_type=func.json_typeof(UserActivity.payload["seconds"])
        numeric=cast(raw,Numeric())
        valid_integer_text=raw.op("~")(r"^[[:space:]]*[+-]?[0-9]+[[:space:]]*$")
        value=case(
            (value_type=="boolean",case((raw=="true",1),else_=0)),
            (value_type=="number",numeric),
            (value_type=="string",case((valid_integer_text,numeric),else_=0)),
            else_=0,
        )
        valid=or_(value_type.in_(("boolean","number")),and_(value_type=="string",valid_integer_text))
        integer_value=func.trunc(value)
        raw_integer=case((value_type=="number",integer_value),else_=value)
    elif dialect=="sqlite":
        value_type=func.json_type(UserActivity.payload,"$.seconds")
        raw=cast(func.json_extract(UserActivity.payload,"$.seconds"),String())
        trimmed=func.trim(raw)
        unsigned=case((func.substr(trimmed,1,1).in_(("+","-")),func.substr(trimmed,2)),else_=trimmed)
        valid_integer_text=and_(func.length(unsigned)>0,unsigned.op("NOT GLOB")("*[^0-9]*"))
        numeric=cast(raw,Numeric())
        value=case(
            (value_type=="true",1),
            (value_type=="false",0),
            (value_type.in_(("integer","real")),numeric),
            (value_type=="text",case((valid_integer_text,numeric),else_=0)),
            else_=0,
        )
        valid=or_(value_type.in_(("true","false","integer","real")),
                  and_(value_type=="text",valid_integer_text))
        integer_value=cast(value,Integer())
        raw_integer=integer_value
    else:
        return None
    clamped=cast(case((value<=0,0),(value>=30,30),else_=integer_value),Integer())
    return raw_integer,clamped,valid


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
    if period not in {"today","7","30","90","all"}:
        return jsonify(error="Период должен быть today, 7, 30, 90 или all"),400
    if status and status not in {"success","failed"}:
        return jsonify(error="Недопустимый статус диагностики"),400
    if len(operation)>80 or any(not (char.isalnum() or char in "_.:/ -") for char in operation):
        return jsonify(error="Недопустимый тип операции"),400
    now=datetime.now(timezone.utc)
    cutoff=(datetime.combine(now.astimezone(ZoneInfo("Asia/Almaty")).date(),time.min,
                             tzinfo=ZoneInfo("Asia/Almaty")).astimezone(timezone.utc) if period=="today" else
            now-timedelta(days=int(period)) if period in {"7","30","90"} else None)
    query=UserActivity.query.filter_by(event_type="ai_diagnostic")
    if cutoff is not None:query=query.filter(UserActivity.occurred_at>=cutoff)
    operation_expr=UserActivity.payload["operation"].as_string()
    status_expr=UserActivity.payload["status"].as_string()
    duration_expr=cast(UserActivity.payload["duration_ms"].as_string(),Integer)
    if operation:query=query.filter(operation_expr==operation)
    if status:query=query.filter(status_expr==status)
    before=request.args.get("before")
    rows_query=query
    if before:
        try:
            stamp_text,event_id=before.rsplit("|",1)
            stamp=datetime.fromisoformat(stamp_text.replace("Z","+00:00"));event_id=int(event_id)
            if event_id<1:raise ValueError()
            if stamp.tzinfo is None:stamp=stamp.replace(tzinfo=timezone.utc)
        except (TypeError,ValueError):return jsonify(error="Некорректный курсор диагностики"),400
        rows_query=query.filter(or_(UserActivity.occurred_at<stamp,
            and_(UserActivity.occurred_at==stamp,UserActivity.id<event_id)))
    try:
        count,successes,failures,average=(query.with_entities(
            func.count(UserActivity.id),
            func.coalesce(func.sum(case((status_expr=="success",1),else_=0)),0),
            func.coalesce(func.sum(case((status_expr=="failed",1),else_=0)),0),
            func.avg(duration_expr)).one())
        operations=(UserActivity.query.filter_by(event_type="ai_diagnostic")
                    .with_entities(operation_expr).distinct().order_by(operation_expr).all())
        rows=(rows_query.with_entities(UserActivity.id,UserActivity.occurred_at,UserActivity.payload)
              .order_by(UserActivity.occurred_at.desc(),UserActivity.id.desc()).limit(11).all())
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.warning("Admin AI diagnostics query failed",exc_info=True)
        return jsonify(error="Не удалось загрузить диагностику из базы данных",code="admin_ai_analytics_unavailable"),503
    items=[]
    for _,occurred_at,payload in rows[:10]:
        item=dict(payload or {})
        item["occurred_at"]=occurred_at.isoformat() if occurred_at else None
        items.append(item)
    return jsonify(period=period,operation=operation or None,status=status or None,total=int(count or 0),
        successes=int(successes or 0),failures=int(failures or 0),
        average_duration_ms=round(float(average)) if average is not None else None,
        operations=[row[0] for row in operations if row[0]],items=items,has_data=bool(count),
        next=f"{rows[9][1].isoformat()}|{rows[9][0]}" if len(rows)>10 else None,
        refreshed_at=now.isoformat(),timezone="UTC")


@api.get("/admin/site-analytics")
@require_admin
@limiter.limit("60 per minute")
def site_analytics():
    period = request.args.get("period", "7")
    now = datetime.now(timezone.utc)
    reporting_zone="Asia/Almaty"
    today_start=datetime.combine(now.astimezone(ZoneInfo(reporting_zone)).date(),time.min,
                                 tzinfo=ZoneInfo(reporting_zone)).astimezone(timezone.utc)
    dialect=db.engine.dialect.name
    def local_date(column):return _local_date(column,dialect)
    def local_hour(column):return _local_hour(column,dialect)
    cutoffs = {"today": today_start, "7": now - timedelta(days=7), "30": now - timedelta(days=30),
               "90": now - timedelta(days=90)}
    if period not in {"today", "7", "30", "90", "all"}:
        return jsonify(error="Период должен быть today, 7, 30, 90 или all"), 400
    has_events = inspect(db.session.connection()).has_table("site_events")
    metric = {"page_views": None, "unique_visitors": None, "active_users": None,
              "downloads": None, "logins":None,"registration_events":None,
              "desktop_activity":None,"profiles_total": Profile.query.count()}
    days, latest_downloads, popular_pages, hourly_activity, latest_events = [], [], [], [], []
    hourly_series = []
    learning_types=("attempt","exam","progress","lesson_complete","learning_time")
    activity_query = db.session.query(UserActivity.user_id.label("user_id")).filter(
        UserActivity.event_type.in_(learning_types),
        UserActivity.user_id.isnot(None),
        *((UserActivity.occurred_at >= cutoffs[period],) if period != "all" else ())).distinct()
    active_users_query=activity_query
    if has_events:
        query = SiteEvent.query
        if period != "all":
            query = query.filter(SiteEvent.created_at >= cutoffs[period])
        event_counts=dict(query.with_entities(SiteEvent.event_type,func.count(SiteEvent.id))
                          .group_by(SiteEvent.event_type).all())
        metric["page_views"] = int(event_counts.get("page_view",0))
        metric["unique_visitors"] = db.session.query(func.count(func.distinct(SiteEvent.visitor_id))).filter(
            SiteEvent.event_type == "page_view",
            *((SiteEvent.created_at >= cutoffs[period],) if period != "all" else ())).scalar() or 0
        metric["downloads"] = int(event_counts.get("download",0))
        metric["logins"] = int(event_counts.get("login",0))
        metric["registration_events"] = int(event_counts.get("registration",0))
        site_active_query=db.session.query(SiteEvent.user_id.label("user_id")).filter(
            SiteEvent.user_id.isnot(None),SiteEvent.event_type=="login",
            *((SiteEvent.created_at>=cutoffs[period],) if period!="all" else ())).distinct()
        active_users_query=active_users_query.union(site_active_query)
        chart_query = db.session.query(local_date(SiteEvent.created_at), SiteEvent.event_type,
                                       func.count(SiteEvent.id),func.count(func.distinct(SiteEvent.visitor_id))).filter(
            *((SiteEvent.created_at >= cutoffs[period],) if period != "all" else ())).group_by(
                local_date(SiteEvent.created_at), SiteEvent.event_type).order_by(
                local_date(SiteEvent.created_at).desc()).limit(365).all()
        by_day = {}
        for day, kind, count, visitors in chart_query:
            key = day.isoformat() if hasattr(day, "isoformat") else str(day)
            by_day.setdefault(key, {"date": key, "page_views": 0, "registrations": 0, "downloads": 0})
            if kind == "page_view":
                by_day[key]["page_views"] = int(count)
                by_day[key]["unique_visitors"] = int(visitors)
            elif kind == "registration": by_day[key]["registrations"] = int(count)
            elif kind == "download": by_day[key]["downloads"] = int(count)
        days = [by_day[key] for key in sorted(by_day)][-365:]
        latest_downloads = [dict(created_at=row.created_at.isoformat()) for row in
                            SiteEvent.query.filter_by(event_type="download").order_by(SiteEvent.created_at.desc()).limit(8)]
        popular_pages=[dict(path=path,views=int(count)) for path,count in query.filter(
            SiteEvent.event_type=="page_view",SiteEvent.path.isnot(None)
        ).with_entities(SiteEvent.path,func.count(SiteEvent.id)).group_by(SiteEvent.path)
         .order_by(func.count(SiteEvent.id).desc(),SiteEvent.path).limit(10).all()]
        hour_expr=local_hour(SiteEvent.created_at)
        hourly_activity=[dict(hour=int(hour),events=int(count),unique_visitors=int(visitors)) for hour,count,visitors in db.session.query(
            hour_expr,func.count(SiteEvent.id),func.count(func.distinct(SiteEvent.visitor_id))).filter(
                SiteEvent.event_type=="page_view",
                *((SiteEvent.created_at>=cutoffs[period],) if period!="all" else ()))
            .group_by(hour_expr).order_by(hour_expr).all() if hour is not None]
        latest_events=[dict(event_type=row[0],path=row[1],created_at=row[2].isoformat()) for row in
            db.session.query(SiteEvent.event_type,SiteEvent.path,SiteEvent.created_at)
            .order_by(SiteEvent.created_at.desc()).limit(30).all()]
    registration_counts=db.session.query(
        func.coalesce(func.sum(case((Profile.created_at>=today_start,1),else_=0)),0),
        func.coalesce(func.sum(case((Profile.created_at>=now-timedelta(days=7),1),else_=0)),0),
        func.coalesce(func.sum(case((Profile.created_at>=now-timedelta(days=30),1),else_=0)),0),
        func.count(Profile.id) if period=="all" else func.coalesce(func.sum(case((Profile.created_at>=cutoffs[period],1),else_=0)),0),
    ).one()
    registrations_today,registrations_7d,registrations_30d,registrations_period=(int(value) for value in registration_counts)
    latest_registrations = [dict(username=row.username, created_at=row.created_at.isoformat() if row.created_at else None)
                            for row in Profile.query.order_by(Profile.created_at.desc()).limit(8)]
    start_filter=() if period=="all" else (UserActivity.occurred_at>=cutoffs[period],)
    learning_query=UserActivity.query.filter(UserActivity.event_type=="learning_time",*start_filter)
    learning_expressions=_learning_seconds_expressions()
    if learning_expressions:
        raw_seconds,clamped_seconds,valid_seconds=learning_expressions
        learning_row_count,learning_seconds,active_time_users=learning_query.with_entities(
            func.count(UserActivity.id),func.coalesce(func.sum(clamped_seconds),0),
            func.count(func.distinct(case((valid_seconds,UserActivity.user_id),else_=None))),
        ).one()
        learning_seconds=int(learning_seconds or 0)
        learning_row_count=int(learning_row_count or 0)
        active_time_users=int(active_time_users or 0)
        learning_daily=learning_query.with_entities(local_date(UserActivity.occurred_at),
            func.coalesce(func.sum(raw_seconds),0)).group_by(local_date(UserActivity.occurred_at)).order_by(
                local_date(UserActivity.occurred_at).desc()).limit(365).all()
    else:
        # Keep support for uncommon development SQL dialects without transferring
        # full ORM entities or allowing one malformed event to break analytics.
        rows=learning_query.with_entities(UserActivity.user_id,UserActivity.occurred_at,UserActivity.payload).all()
        learning_row_count=len(rows);learning_seconds=0;seconds_by_user={};daily_seconds={}
        for user_id,occurred_at,payload in rows:
            try:raw=int((payload or {}).get("seconds",0))
            except (TypeError,ValueError,OverflowError):continue
            seconds_by_user[user_id]=seconds_by_user.get(user_id,0)+max(0,min(30,raw))
            learning_seconds+=max(0,min(30,raw))
            utc_time=occurred_at if occurred_at.tzinfo else occurred_at.replace(tzinfo=timezone.utc)
            key=utc_time.astimezone(ZoneInfo(reporting_zone)).date().isoformat();daily_seconds[key]=daily_seconds.get(key,0)+raw
        active_time_users=len(seconds_by_user)
        learning_daily=list(daily_seconds.items())
    answer_query=(UserAnswer.query.join(Question,UserAnswer.question_id==Question.id)
        .join(Topic,Question.topic_id==Topic.id).join(Subject,Topic.subject_id==Subject.id)
        .filter(Question.is_active.is_(True),Topic.is_active.is_(True),Subject.is_active.is_(True)))
    if period!="all":answer_query=answer_query.filter(UserAnswer.created_at>=cutoffs[period])
    learning_answers,correct_answers=answer_query.with_entities(
        func.count(UserAnswer.id),
        func.coalesce(func.sum(case((UserAnswer.is_correct.is_(True),1),else_=0)),0),
    ).one()
    learning_answers,correct_answers=int(learning_answers or 0),int(correct_answers or 0)
    exam_query=ExamResult.query
    if period!="all":exam_query=exam_query.filter(ExamResult.completed_at>=cutoffs[period])
    completed_exams,average_exam_score=exam_query.with_entities(
        func.count(ExamResult.id),func.avg(ExamResult.score)
    ).one()
    popular_query=(db.session.query(Topic.name,db.func.count(UserAnswer.id).label("attempts"))
        .join(Question,Question.topic_id==Topic.id).join(UserAnswer,UserAnswer.question_id==Question.id)
        .join(Subject,Subject.id==Topic.subject_id)
        .filter(Topic.is_active.is_(True),Subject.is_active.is_(True),Question.is_active.is_(True)))
    if period!="all":popular_query=popular_query.filter(UserAnswer.created_at>=cutoffs[period])
    popular=[dict(topic=name,attempts=int(count)) for name,count in popular_query.group_by(Topic.id,Topic.name).order_by(db.func.count(UserAnswer.id).desc()).limit(8).all()]
    active_user_count=db.session.query(func.count()).select_from(active_users_query.subquery()).scalar() or 0
    metric.update(registrations_today=registrations_today, registrations_7d=registrations_7d,
                  registrations_period=registrations_period,
                  registrations_30d=registrations_30d,active_users=int(active_user_count),
                  learning_answers=learning_answers,correct_answers=correct_answers,incorrect_answers=learning_answers-correct_answers,
                  completed_exams=int(completed_exams or 0),average_exam_score=round(float(average_exam_score),1) if average_exam_score is not None else None,
                  learning_seconds=learning_seconds if learning_row_count else None,
                  average_learning_seconds=round(learning_seconds/active_time_users) if active_time_users else None)
    for row in Profile.query.filter(*((Profile.created_at>=cutoffs[period],) if period!="all" else ())).with_entities(local_date(Profile.created_at),db.func.count(Profile.id)).group_by(local_date(Profile.created_at)).order_by(local_date(Profile.created_at).desc()).limit(365).all():
        key=row[0].isoformat() if hasattr(row[0],"isoformat") else str(row[0])
        point=next((item for item in days if item["date"]==key),None)
        if point is None:point={"date":key,"page_views":0,"registrations":0,"downloads":0};days.append(point)
        point["registrations"]=int(row[1])
    activity_chart=db.session.query(local_date(UserActivity.occurred_at),db.func.count(UserActivity.id)).filter(
        UserActivity.event_type.in_(("attempt","exam","lesson_complete")),
        *((UserActivity.occurred_at>=cutoffs[period],) if period!="all" else ())).group_by(local_date(UserActivity.occurred_at)).order_by(local_date(UserActivity.occurred_at).desc()).limit(365).all()
    by_date={row["date"]:row for row in days}
    for date_value,count in activity_chart:
        key=date_value.isoformat() if hasattr(date_value,"isoformat") else str(date_value)
        point=by_date.setdefault(key,{"date":key,"page_views":0,"registrations":0,"downloads":0});point["learning_events"]=int(count)
    activity_users_chart=db.session.query(local_date(UserActivity.occurred_at),
        db.func.count(db.func.distinct(UserActivity.user_id))).filter(
            UserActivity.event_type.in_(learning_types),UserActivity.user_id.isnot(None),
            *((UserActivity.occurred_at>=cutoffs[period],) if period!="all" else ()))\
        .group_by(local_date(UserActivity.occurred_at)).order_by(local_date(UserActivity.occurred_at).desc()).limit(365).all()
    for date_value,count in activity_users_chart:
        key=date_value.isoformat() if hasattr(date_value,"isoformat") else str(date_value)
        point=by_date.setdefault(key,{"date":key,"page_views":0,"registrations":0,"downloads":0});point["active_users"]=int(count)
    exams_by_day=exam_query.with_entities(local_date(ExamResult.completed_at),db.func.count(ExamResult.id)).group_by(
        local_date(ExamResult.completed_at)).order_by(local_date(ExamResult.completed_at).desc()).limit(365).all()
    for date_value,count in exams_by_day:
        key=date_value.isoformat() if hasattr(date_value,"isoformat") else str(date_value)
        point=by_date.setdefault(key,{"date":key,"page_views":0,"registrations":0,"downloads":0});point["exams"]=int(count)
    if period=="today":
        current_hour=now.astimezone(ZoneInfo(reporting_zone)).hour
        hourly_series=[{"hour":hour,"page_views":0,"unique_visitors":0,
                        "registrations":0,"exams":0,"downloads":0} for hour in range(current_hour+1)]
        for item in hourly_activity:
            if 0<=item["hour"]<=current_hour:
                hourly_series[item["hour"]].update(page_views=item["events"],unique_visitors=item["unique_visitors"])
        for hour,count in db.session.query(local_hour(Profile.created_at),func.count(Profile.id)).filter(
                Profile.created_at>=today_start).group_by(local_hour(Profile.created_at)).all():
            if 0<=int(hour)<=current_hour:hourly_series[int(hour)]["registrations"]=int(count)
        for hour,count in exam_query.with_entities(local_hour(ExamResult.completed_at),func.count(ExamResult.id)).group_by(
                local_hour(ExamResult.completed_at)).all():
            if 0<=int(hour)<=current_hour:hourly_series[int(hour)]["exams"]=int(count)
        if has_events:
            for hour,count in db.session.query(local_hour(SiteEvent.created_at),func.count(SiteEvent.id)).filter(
                    SiteEvent.event_type=="download",SiteEvent.created_at>=today_start).group_by(
                    local_hour(SiteEvent.created_at)).all():
                if 0<=int(hour)<=current_hour:hourly_series[int(hour)]["downloads"]=int(count)
    for date_value,seconds in learning_daily:
        key=date_value.isoformat() if hasattr(date_value,"isoformat") else str(date_value)
        point=by_date.setdefault(key,{"date":key,"page_views":0,"registrations":0,"downloads":0})
        point["learning_seconds"]=int(seconds or 0)
    days=sorted(by_date.values(),key=lambda row:row["date"])[-365:]
    comparison=None
    if period!="all":
        period_start=cutoffs[period]
        interval=now-period_start
        previous_start=period_start-interval
        previous_end=period_start
        event_row=db.session.query(
            func.coalesce(func.sum(case((SiteEvent.event_type=="page_view",1),else_=0)),0),
            func.count(func.distinct(case((SiteEvent.event_type=="page_view",SiteEvent.visitor_id),else_=None))),
            func.coalesce(func.sum(case((SiteEvent.event_type=="download",1),else_=0)),0),
        ).filter(SiteEvent.created_at>=previous_start,SiteEvent.created_at<previous_end).one() if has_events else (0,0,0)
        registration_previous=Profile.query.filter(Profile.created_at>=previous_start,Profile.created_at<previous_end).count()
        registration_current=Profile.query.filter(Profile.created_at>=period_start,Profile.created_at<now).count()
        activity_previous=db.session.query(UserActivity.user_id).filter(
            UserActivity.occurred_at>=previous_start,UserActivity.occurred_at<previous_end,
            UserActivity.event_type.in_(learning_types),UserActivity.user_id.isnot(None)).distinct()
        if has_events:
            login_previous=db.session.query(SiteEvent.user_id.label("user_id")).filter(
                SiteEvent.event_type=="login",SiteEvent.user_id.isnot(None),
                SiteEvent.created_at>=previous_start,SiteEvent.created_at<previous_end).distinct()
            activity_previous=activity_previous.union(login_previous)
        active_previous=int(db.session.query(func.count()).select_from(activity_previous.subquery()).scalar() or 0)
        previous_answers=(UserAnswer.query.join(Question,UserAnswer.question_id==Question.id)
            .join(Topic,Question.topic_id==Topic.id).join(Subject,Topic.subject_id==Subject.id)
            .filter(Question.is_active.is_(True),Topic.is_active.is_(True),Subject.is_active.is_(True),
                    UserAnswer.created_at>=previous_start,UserAnswer.created_at<previous_end))
        answers_previous=previous_answers.count()
        exams_previous=ExamResult.query.filter(ExamResult.completed_at>=previous_start,ExamResult.completed_at<previous_end).count()
        previous_metrics={"page_views":int(event_row[0] or 0),"unique_visitors":int(event_row[1] or 0),
                          "downloads":int(event_row[2] or 0),"registrations":int(registration_previous),
                          "active_users":active_previous,"learning_answers":int(answers_previous),
                          "completed_exams":int(exams_previous)}
        for key,current_value in (("page_views",metric["page_views"]),("unique_visitors",metric["unique_visitors"]),
                                  ("downloads",metric["downloads"]),("registrations",registration_current),
                                  ("active_users",active_user_count),("learning_answers",learning_answers),
                                  ("completed_exams",completed_exams)):
            previous_value=previous_metrics[key]
            current_numeric=int(current_value or 0)
            comparison_value={"current":current_numeric,"previous":previous_value,"delta":current_numeric-previous_value,
                              "change_percent":round((current_numeric-previous_value)*100/previous_value,1) if previous_value else None}
            if comparison is None:comparison={}
            comparison[key]=comparison_value
    chart_months=[]
    if period=="all":
        months={}
        def month_point(value):
            key=value.isoformat() if hasattr(value,"isoformat") else str(value)
            return months.setdefault(key,{"date":key,"page_views":0,"unique_visitors":0,
                                          "registrations":0,"exams":0,"downloads":0})
        if has_events:
            month=_local_month(SiteEvent.created_at,dialect)
            for date_value,kind,count,visitors in db.session.query(
                    month,SiteEvent.event_type,func.count(SiteEvent.id),
                    func.count(func.distinct(SiteEvent.visitor_id))).filter(
                    SiteEvent.event_type.in_(("page_view","download"))).group_by(month,SiteEvent.event_type).all():
                point=month_point(date_value)
                if kind=="page_view":
                    point["page_views"]=int(count);point["unique_visitors"]=int(visitors)
                else:point["downloads"]=int(count)
        month=_local_month(Profile.created_at,dialect)
        for date_value,count in db.session.query(month,func.count(Profile.id)).group_by(month).all():
            month_point(date_value)["registrations"]=int(count)
        month=_local_month(ExamResult.completed_at,dialect)
        for date_value,count in db.session.query(month,func.count(ExamResult.id)).group_by(month).all():
            month_point(date_value)["exams"]=int(count)
        chart_months=[months[key] for key in sorted(months)]
    return jsonify(has_history=bool(has_events), period=period, metrics=metric, days=days,chart_months=chart_months,popular_topics=popular,
                   popular_pages=popular_pages,hourly_activity=hourly_activity,hourly_series=hourly_series,latest_events=latest_events,
                   comparison=comparison,comparison_window="предыдущий равный период" if comparison is not None else None,
                   refreshed_at=now.isoformat(),timezone=reporting_zone,
                   latest_registrations=latest_registrations, latest_downloads=latest_downloads)
