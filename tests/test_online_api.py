import pytest
from urllib.error import URLError

from server.app import create_app
from server.app.extensions import db


@pytest.fixture()
def app(monkeypatch):
    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite://",
        "SUPABASE_JWT_ISSUER": "https://example.supabase.co/auth/v1",
        "SUPABASE_JWKS_URL": "",
        "RATELIMIT_ENABLED": False,
    })
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def test_health_is_public(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json == {"status": "ok"}


def test_admin_user_profile_route_serves_only_static_shell(client):
    response=client.get("/admin/users/example-user")
    assert response.status_code==200
    assert b"user-profile" in response.data
    assert b"Bearer" not in response.data


def test_profile_requires_a_bearer_token(client):
    assert client.get("/api/v1/me").status_code == 401


def test_notes_require_a_bearer_token(client):
    assert client.get("/api/v1/me/notes").status_code == 401
    assert client.post("/api/v1/me/notes", json={"title": "Test"}).status_code == 401


def test_protected_route_returns_service_unavailable_without_jwks(client):
    response = client.get("/api/v1/me", headers={"Authorization": "Bearer token"})
    assert response.status_code == 503


def test_admin_and_offline_catalog_reject_unauthenticated_requests(client):
    for path in ("/api/v1/admin/overview", "/api/v1/admin/site-analytics",
                 "/api/v1/admin/ai-analytics", "/api/v1/admin/system-health",
                 "/api/v1/admin/achievements", "/api/v1/admin/xp",
                 "/api/v1/admin/notifications", "/api/v1/me/notifications",
                 "/api/v1/admin/users/some-user", "/api/v1/admin/users/some-user/avatar",
                 "/api/v1/admin/questions", "/api/v1/admin/exams", "/api/v1/desktop/catalog"):
        assert client.get(path).status_code == 401


def test_supabase_confirmation_distinguishes_auth_and_network_errors(app,monkeypatch):
    from urllib.error import HTTPError, URLError
    from server.app import routes
    app.config.update(SUPABASE_URL="https://example.supabase.co",SUPABASE_PUBLISHABLE_KEY="sb_publishable_test")
    def rejected(request,timeout):
        raise HTTPError(request.full_url,401,"rejected",{},None)
    with app.app_context():
        monkeypatch.setattr(routes,"urlopen",rejected)
        assert routes._confirmed_supabase_session("rejected-token")== (None,"auth_session_rejected")
        monkeypatch.setattr(routes,"urlopen",lambda request,timeout: (_ for _ in ()).throw(URLError("offline")))
        assert routes._confirmed_supabase_session("offline-token")== (None,"auth_network_unavailable")


def test_supabase_user_request_headers_and_email_confirmation(app,monkeypatch):
    import io
    import json
    from server.app import routes
    app.config.update(SUPABASE_URL="https://example.supabase.co",SUPABASE_PUBLISHABLE_KEY="sb_publishable_test")
    seen=[]
    def respond(req,timeout):
        seen.append((req,timeout))
        return io.BytesIO(json.dumps({"id":"user-1","email_confirmed_at":"2026-01-01T00:00:00Z"}).encode())
    monkeypatch.setattr(routes,"urlopen",respond)
    with app.app_context():
        assert routes._confirmed_supabase_session("test-access-jwt","user-1")== (True,None)
        req,timeout=seen[0]
        assert req.full_url=="https://example.supabase.co/auth/v1/user"
        assert req.get_header("Apikey")=="sb_publishable_test"
        assert req.get_header("Authorization")=="Bearer test-access-jwt"
        assert req.get_header("Accept")=="application/json"
        assert timeout==5
        assert routes._confirmed_supabase_session("test-access-jwt","other-user")== (None,"auth_session_rejected")
        monkeypatch.setattr(routes,"urlopen",lambda req,timeout:io.BytesIO(b'{"id":"user-1","email_confirmed_at":null}'))
        assert routes._confirmed_supabase_session("another-jwt","user-1")== (False,None)


@pytest.mark.parametrize("status,code,expected",[
    (401,"bad_jwt","auth_session_rejected"),
    (401,"session_not_found","auth_session_rejected"),
    (401,"request_timeout","auth_session_rejected"),
    (401,"unauthorized_invalid_api_key","auth_api_key_invalid"),
    (403,"user_banned","auth_access_denied"),
    (403,"email_not_confirmed","email_not_confirmed"),
    (404,"unknown","auth_configuration_invalid"),
    (408,"request_timeout","auth_timeout"),
    (429,"over_request_rate_limit","auth_rate_limited"),
    (500,"unexpected_failure","auth_service_unavailable"),
])
def test_supabase_http_failures_are_classified(app,monkeypatch,caplog,status,code,expected):
    import io
    import json
    import logging
    from urllib.error import HTTPError
    from server.app import routes
    app.config.update(SUPABASE_URL="https://example.supabase.co",SUPABASE_PUBLISHABLE_KEY="sb_publishable_test")
    body=json.dumps({"code":code,"message":"secret-message"}).encode()
    def reject(req,timeout):
        raise HTTPError(req.full_url,status,"untrusted-message",{"sb-error-code":code},io.BytesIO(body))
    monkeypatch.setattr(routes,"urlopen",reject)
    with app.app_context(),caplog.at_level(logging.WARNING):
        assert routes._confirmed_supabase_session("secret-jwt")== (None,expected)
    assert f"status={status}" in caplog.text
    assert f"category={expected}" in caplog.text
    assert "secret-jwt" not in caplog.text
    assert "secret-message" not in caplog.text
    assert "sb_publishable_test" not in caplog.text


def test_unknown_supabase_code_is_not_logged(app,monkeypatch,caplog):
    import io
    import logging
    from urllib.error import HTTPError
    from server.app import routes
    app.config.update(SUPABASE_URL="https://example.supabase.co",SUPABASE_PUBLISHABLE_KEY="sb_publishable_test")
    def reject(req,timeout):
        raise HTTPError(req.full_url,401,"",{},io.BytesIO(b'{"code":"person_private_value"}'))
    monkeypatch.setattr(routes,"urlopen",reject)
    with app.app_context(),caplog.at_level(logging.WARNING):
        assert routes._confirmed_supabase_session("test-jwt")== (None,"auth_session_rejected")
    assert "code=unknown" in caplog.text
    assert "person_private_value" not in caplog.text


@pytest.mark.parametrize("failure,expected",[
    (TimeoutError(),"auth_timeout"),
    (URLError(TimeoutError()),"auth_timeout"),
    (URLError(OSError()),"auth_network_unavailable"),
])
def test_supabase_transport_failures_are_classified(app,monkeypatch,failure,expected):
    from server.app import routes
    app.config.update(SUPABASE_URL="https://example.supabase.co",SUPABASE_PUBLISHABLE_KEY="sb_publishable_test")
    monkeypatch.setattr(routes,"urlopen",lambda req,timeout:(_ for _ in ()).throw(failure))
    with app.app_context():
        assert routes._confirmed_supabase_session("test-jwt")== (None,expected)


def test_exam_route_returns_401_for_rejected_session_and_503_for_bad_api_key(app,monkeypatch):
    import io
    import json
    from types import SimpleNamespace
    from urllib.error import HTTPError
    from server.app import routes
    app.config.update(SUPABASE_URL="https://example.supabase.co",SUPABASE_PUBLISHABLE_KEY="sb_publishable_test")
    app.extensions["supabase_jwks"]=SimpleNamespace(get_signing_key_from_jwt=lambda token:SimpleNamespace(key="test-key"))
    monkeypatch.setattr(routes.jwt,"decode",lambda *args,**kwargs:{"sub":"user-1","iss":"test-issuer","aud":"authenticated"})
    def rejected(code):
        def respond(req,timeout):
            raise HTTPError(req.full_url,401,"",{"sb-error-code":code},io.BytesIO(json.dumps({"code":code}).encode()))
        return respond
    http=app.test_client()
    monkeypatch.setattr(routes,"urlopen",rejected("bad_jwt"))
    response=http.get("/api/v1/me/exams",headers={"Authorization":"Bearer test-jwt"})
    assert (response.status_code,response.json["code"])==(401,"auth_session_rejected")
    monkeypatch.setattr(routes,"urlopen",rejected("unauthorized_invalid_api_key"))
    response=http.get("/api/v1/me/exams",headers={"Authorization":"Bearer test-jwt"})
    assert (response.status_code,response.json["code"])==(503,"auth_api_key_invalid")


def test_jwks_connection_failure_differs_from_unknown_signing_key(app,monkeypatch):
    from types import SimpleNamespace
    from jwt.exceptions import PyJWKClientConnectionError,PyJWKClientError
    http=app.test_client()
    headers={"Authorization":"Bearer test-jwt"}
    app.extensions["supabase_jwks"]=SimpleNamespace(get_signing_key_from_jwt=lambda token:(_ for _ in ()).throw(PyJWKClientConnectionError("offline")))
    response=http.get("/api/v1/me/exams",headers=headers)
    assert (response.status_code,response.json["code"])==(503,"jwt_key_service_unavailable")
    app.extensions["supabase_jwks"]=SimpleNamespace(get_signing_key_from_jwt=lambda token:(_ for _ in ()).throw(PyJWKClientError("unknown")))
    response=http.get("/api/v1/me/exams",headers=headers)
    assert (response.status_code,response.json["code"])==(401,"jwt_invalid_or_expired")


def test_expired_local_jwt_returns_401_before_auth_lookup(app,monkeypatch):
    from types import SimpleNamespace
    import jwt
    from server.app import routes
    app.extensions["supabase_jwks"]=SimpleNamespace(get_signing_key_from_jwt=lambda token:SimpleNamespace(key="test-key"))
    monkeypatch.setattr(routes.jwt,"decode",lambda *args,**kwargs:(_ for _ in ()).throw(jwt.ExpiredSignatureError()))
    monkeypatch.setattr(routes,"urlopen",lambda *args,**kwargs:(_ for _ in ()).throw(AssertionError("Auth should not be called")))
    response=app.test_client().get("/api/v1/me/exams",headers={"Authorization":"Bearer expired-jwt"})
    assert (response.status_code,response.json["code"])==(401,"jwt_invalid_or_expired")


def test_unconfirmed_email_still_blocks_exam_route(app,monkeypatch):
    import io
    from types import SimpleNamespace
    from server.app import routes
    app.config.update(SUPABASE_URL="https://example.supabase.co",SUPABASE_PUBLISHABLE_KEY="sb_publishable_test")
    app.extensions["supabase_jwks"]=SimpleNamespace(get_signing_key_from_jwt=lambda token:SimpleNamespace(key="test-key"))
    monkeypatch.setattr(routes.jwt,"decode",lambda *args,**kwargs:{"sub":"user-1","iss":"test-issuer","aud":"authenticated"})
    monkeypatch.setattr(routes,"urlopen",lambda req,timeout:io.BytesIO(b'{"id":"user-1","email_confirmed_at":null,"confirmed_at":null}'))
    response=app.test_client().get("/api/v1/me/exams",headers={"Authorization":"Bearer unconfirmed-jwt"})
    assert (response.status_code,response.json["code"])==(403,"email_not_confirmed")


def test_admin_metrics_come_from_empty_tables_without_fabricated_activity(app,monkeypatch):
    from inspect import unwrap
    from server.app import routes
    from server.app.routes import admin_overview
    from server.app.site_analytics import site_analytics
    monkeypatch.setattr(routes,"_supabase_auth_users",lambda:None)
    with app.test_request_context("/api/v1/admin/site-analytics?period=7"):
        overview=unwrap(admin_overview)().get_json()
        analytics=unwrap(site_analytics)().get_json()
    assert overview["subjects_count"]==0
    assert overview["questions_count"]==0
    assert overview["exam_definitions_count"]==0
    assert overview["practice_attempts"]==0
    assert overview["practice_accuracy"] is None
    assert analytics["metrics"]["page_views"]==0
    assert analytics["metrics"]["active_users"]==0
    assert analytics["metrics"]["desktop_activity"] is None


def test_admin_site_analytics_aggregates_real_events_and_ignores_malformed_time(app):
    from datetime import datetime, timezone
    from inspect import unwrap
    from server.app.models import ExamResult, Profile, SiteEvent, UserActivity
    from server.app.site_analytics import site_analytics

    now=datetime.now(timezone.utc)
    with app.app_context():
        db.session.add(Profile(id="analytics-user",email="analytics@example.test",role="admin",created_at=now))
        db.session.add_all([
            SiteEvent(event_key="page-view-1",event_type="page_view",visitor_id="visitor-1",
                      user_id="analytics-user",path="/" ,created_at=now),
            SiteEvent(event_key="login-1",event_type="login",visitor_id="visitor-1",
                      user_id="analytics-user",path="/login",created_at=now),
            UserActivity(user_id="analytics-user",event_key="learning-time-1",event_type="learning_time",
                         payload={"seconds":45},occurred_at=now),
            UserActivity(user_id="analytics-user",event_key="learning-time-invalid",event_type="learning_time",
                         payload={"seconds":"not-a-number"},occurred_at=now),
            UserActivity(user_id="analytics-user",event_key="learning-time-fractional",event_type="learning_time",
                         payload={"seconds":1.9},occurred_at=now),
            ExamResult(user_id="analytics-user",score=80,total_questions=10,correct_answers=8,
                       completed_at=now,details=[]),
        ])
        db.session.commit()
    with app.test_request_context("/api/v1/admin/site-analytics?period=all"):
        result=unwrap(site_analytics)().get_json()
    assert result["metrics"]["page_views"]==1
    assert result["metrics"]["unique_visitors"]==1
    assert result["metrics"]["active_users"]==1
    assert result["metrics"]["registrations_period"]==1
    assert result["metrics"]["learning_seconds"]==31
    assert result["metrics"]["average_learning_seconds"]==31
    assert result["metrics"]["completed_exams"]==1
    assert result["metrics"]["average_exam_score"]==80
    assert result["days"][-1]["learning_seconds"]==46


def test_admin_analytics_groups_utc_events_in_almaty_calendar(app):
    from datetime import datetime, timezone
    from flask import g
    from inspect import unwrap
    from server.app.models import Profile, SiteEvent
    from server.app.site_analytics import site_analytics

    with app.app_context():
        db.session.add(Profile(id="tz-admin",email="tz@example.test",role="admin"))
        db.session.add(SiteEvent(event_key="tz-view",event_type="page_view",visitor_id="tz-visitor",
                                 user_id="tz-admin",path="/",created_at=datetime(2026,1,1,20,30,tzinfo=timezone.utc)))
        db.session.commit()
    with app.test_request_context("/api/v1/admin/site-analytics?period=all"):
        g.user_id="tz-admin"
        result=unwrap(site_analytics)().get_json()
    assert result["timezone"]=="Asia/Almaty"
    assert next(row for row in result["days"] if row["page_views"]==1)["date"]=="2026-01-02"
    assert next(row for row in result["hourly_activity"] if row["events"]==1)["hour"]==1


def test_admin_analytics_schema_checks_reuse_authenticated_session_connection(app, monkeypatch):
    from inspect import unwrap
    from sqlalchemy import inspect as sqlalchemy_inspect
    from server.app import routes, site_analytics as analytics_module

    checked=[]
    def inspect_connection(connection):
        assert connection is db.session.connection()
        checked.append(connection)
        return sqlalchemy_inspect(connection)

    monkeypatch.setattr(routes, "sa_inspect", inspect_connection)
    monkeypatch.setattr(routes, "_supabase_auth_users", lambda: None)
    monkeypatch.setattr(analytics_module, "inspect", inspect_connection)
    with app.test_request_context("/api/v1/admin/overview"):
        db.session.connection()  # require_user has already checked out the pool's only connection.
        assert unwrap(routes.admin_overview)().status_code==200
    with app.test_request_context("/api/v1/admin/site-analytics?period=7"):
        db.session.connection()
        assert unwrap(analytics_module.site_analytics)().status_code==200
    assert len(checked)==2


def test_postgres_analytics_grouping_uses_one_literal_timezone():
    from sqlalchemy import func, select
    from sqlalchemy.dialects import postgresql
    from server.app.models import SiteEvent
    from server.app.site_analytics import _local_date, _local_hour

    for expression in (_local_date(SiteEvent.created_at,"postgresql"),
                       _local_hour(SiteEvent.created_at,"postgresql")):
        statement=(select(expression,func.count(SiteEvent.id))
                   .group_by(expression).order_by(expression.desc()))
        compiled=statement.compile(dialect=postgresql.dialect(paramstyle="numeric"))
        sql=str(compiled)
        assert "timezone('Asia/Almaty'," in sql
        assert sql.count("timezone('Asia/Almaty',") == 3
        assert "Asia/Almaty" not in compiled.params.values()


def test_admin_audit_and_ai_diagnostics_page_ten_records(app):
    from datetime import datetime, timedelta, timezone
    from flask import g
    from inspect import unwrap
    from server.app.cms import cms_audit
    from server.app.models import AuditLog, Profile, UserActivity
    from server.app.site_analytics import admin_ai_analytics

    stamp=datetime.now(timezone.utc)
    with app.app_context():
        db.session.add(Profile(id="paging-admin",email="paging@example.test",role="admin"))
        db.session.flush()
        for index in range(12):
            db.session.add(AuditLog(actor_id="paging-admin",action="view",target_type="page",
                                    target_id=str(index),created_at=stamp+timedelta(seconds=index)))
            db.session.add(UserActivity(user_id="paging-admin",event_key=f"ai-{index}",
                event_type="ai_diagnostic",payload={"operation":"generate","status":"success","duration_ms":10},
                occurred_at=stamp+timedelta(seconds=index)))
        db.session.commit()
    with app.test_request_context("/api/v1/admin/audit"):
        g.user_id="paging-admin";first=unwrap(cms_audit)().json
    with app.test_request_context(f"/api/v1/admin/audit?before={first['next']}"):
        g.user_id="paging-admin";second=unwrap(cms_audit)().json
    assert len(first["items"])==10 and len(second["items"])==2
    assert {item["id"] for item in first["items"]}.isdisjoint(item["id"] for item in second["items"])
    with app.test_request_context("/api/v1/admin/ai-analytics?period=all"):
        g.user_id="paging-admin";first_ai=unwrap(admin_ai_analytics)().json
    with app.test_request_context(f"/api/v1/admin/ai-analytics?period=all&before={first_ai['next']}"):
        g.user_id="paging-admin";second_ai=unwrap(admin_ai_analytics)().json
    assert first_ai["total"]==second_ai["total"]==12
    assert len(first_ai["items"])==10 and len(second_ai["items"])==2


def test_xp_and_attempt_pages_preserve_account_isolation_and_question_text(app):
    from datetime import datetime, timedelta, timezone
    from flask import g
    from inspect import unwrap
    from server.app.models import (HistoricalAttempt, Profile, Question, Subject, Topic,
                                   UserAnswer, XpEvent)
    from server.app.routes import admin_xp_ledger, admin_user_xp_history, my_attempts_page

    stamp=datetime.now(timezone.utc)
    with app.app_context():
        db.session.add_all([Profile(id="paging-user",email="user@example.test"),
                            Profile(id="other-user",email="other@example.test")])
        db.session.add(Subject(id="paging-subject",name="Алгебра"))
        db.session.add(Topic(id="paging-topic",subject_id="paging-subject",name="Матрицы"))
        db.session.add(Question(id="paging-question",topic_id="paging-topic",question_text="Найдите определитель"))
        db.session.flush()
        for index in range(12):
            db.session.add(XpEvent(user_id="paging-user",amount=1,reason="practice",
                                   idempotency_key=f"xp-{index}",created_at=stamp+timedelta(seconds=index)))
            if index%2:
                db.session.add(UserAnswer(user_id="paging-user",question_id="paging-question",
                    selected_answer=index,is_correct=True,created_at=stamp+timedelta(seconds=index)))
            else:
                db.session.add(HistoricalAttempt(user_id="paging-user",source_id=f"old-{index}",
                    prompt=f"Импорт {index}",answer="1",created_at=stamp+timedelta(seconds=index)))
        db.session.add(HistoricalAttempt(user_id="other-user",source_id="private",
            prompt="Чужое задание",answer="2",created_at=stamp+timedelta(seconds=30)))
        db.session.commit()
    with app.test_request_context("/api/v1/admin/xp"):
        g.user_id="paging-user";first_xp=unwrap(admin_xp_ledger)().json
    with app.test_request_context("/api/v1/admin/xp?events_before="+first_xp["events_next"]):
        g.user_id="paging-user";second_xp=unwrap(admin_xp_ledger)().json
    assert len(first_xp["events"])==10 and len(second_xp["events"])==2
    with app.test_request_context("/api/v1/admin/users/paging-user/xp-history"):
        g.user_id="paging-user";user_xp=unwrap(admin_user_xp_history)("paging-user").json
    with app.test_request_context("/api/v1/admin/users/paging-user/xp-history?before="+user_xp["next"]):
        g.user_id="paging-user";more_xp=unwrap(admin_user_xp_history)("paging-user").json
    assert len(user_xp["items"])==10 and len(more_xp["items"])==2
    with app.test_request_context("/api/v1/me/attempts-page"):
        g.user_id="paging-user";first=unwrap(my_attempts_page)().json
    with app.test_request_context("/api/v1/me/attempts-page?before="+first["next"]):
        g.user_id="paging-user";second=unwrap(my_attempts_page)().json
    assert len(first["items"])==10 and len(second["items"])==2
    assert all(item["prompt"]!="Чужое задание" for item in first["items"]+second["items"])
    assert any(item["prompt"]=="Найдите определитель" for item in first["items"]+second["items"])


def test_admin_site_analytics_compares_equal_utc_periods(app):
    from datetime import datetime, timedelta, timezone
    from inspect import unwrap
    from server.app.models import Profile, SiteEvent
    from server.app.site_analytics import site_analytics

    now=datetime.now(timezone.utc)
    with app.app_context():
        db.session.add(Profile(id="comparison-user",email="compare@example.test",role="admin",created_at=now))
        db.session.add_all([
            SiteEvent(event_key="page-current",event_type="page_view",visitor_id="visitor-current",path="/",created_at=now),
            SiteEvent(event_key="page-previous",event_type="page_view",visitor_id="visitor-previous",path="/",created_at=now-timedelta(days=8)),
        ])
        db.session.commit()
    with app.test_request_context("/api/v1/admin/site-analytics?period=7"):
        result=unwrap(site_analytics)().get_json()
    assert result["comparison_window"]=="предыдущий равный период"
    assert result["comparison"]["page_views"]=={"current":1,"previous":1,"delta":0,"change_percent":0.0}
    assert result["comparison"]["unique_visitors"]["current"]==1


def test_admin_users_can_sort_by_xp_and_recent_activity(app):
    from datetime import datetime, timedelta, timezone
    from inspect import unwrap
    from server.app.models import Profile, UserActivity, XpEvent
    from server.app.routes import admin_users

    now=datetime.now(timezone.utc)
    with app.app_context():
        db.session.add_all([
            Profile(id="admin-sort",email="admin-sort@example.test",role="admin"),
            Profile(id="user-sort-a",email="a@example.test",role="student"),
            Profile(id="user-sort-b",email="b@example.test",role="student"),
        ])
        db.session.add_all([
            XpEvent(user_id="user-sort-a",amount=20,reason="test",idempotency_key="xp-a"),
            XpEvent(user_id="user-sort-b",amount=50,reason="test",idempotency_key="xp-b"),
            UserActivity(user_id="user-sort-a",event_key="activity-a",event_type="attempt",payload={},occurred_at=now-timedelta(days=2)),
            UserActivity(user_id="user-sort-b",event_key="activity-b",event_type="attempt",payload={},occurred_at=now),
        ])
        db.session.commit()
    with app.test_request_context("/api/v1/admin/users?role=user&sort=xp&direction=desc"):
        by_xp=unwrap(admin_users)().get_json()
    with app.test_request_context("/api/v1/admin/users?role=user&sort=activity&direction=desc"):
        by_activity=unwrap(admin_users)().get_json()
    assert [item["id"] for item in by_xp["items"]]==["user-sort-b","user-sort-a"]
    assert [item["id"] for item in by_activity["items"]]==["user-sort-b","user-sort-a"]


def test_admin_system_health_reports_real_database_check(app):
    from inspect import unwrap
    from server.app.cms import cms_system_health

    with app.test_request_context("/api/v1/admin/system-health"):
        response=unwrap(cms_system_health)()
    assert response.status_code==200
    assert response.json["api"]=="available"
    assert response.json["database"]=="available"
    assert response.json["supabase_auth"]=="not_checked"
    assert response.json["database_latency_ms"]>=0
    assert "checked_at" in response.json


def test_admin_system_health_returns_controlled_error_when_database_fails(app,monkeypatch):
    from inspect import unwrap
    from sqlalchemy.exc import OperationalError
    from server.app.cms import cms_system_health

    def fail_query(*args,**kwargs):
        raise OperationalError("SELECT 1",{},RuntimeError("private connection detail"))

    monkeypatch.setattr(db.session,"execute",fail_query)
    with app.test_request_context("/api/v1/admin/system-health"):
        response,status=unwrap(cms_system_health)()
    assert status==503
    assert response.json["database"]=="unavailable"
    assert response.json["error"]=="Проверка подключения к базе данных не прошла"
    assert "private connection detail" not in response.get_data(as_text=True)


def test_admin_read_only_user_profile_contains_avatar_xp_and_learning_totals(app):
    from datetime import datetime, timezone
    from flask import g
    from inspect import unwrap
    from server.app.models import Profile, Question, Subject, Topic, UserAnswer, XpEvent
    from server.app.routes import admin_user_detail

    with app.app_context():
        db.session.add_all([Profile(id="profile-admin",email="admin@example.test",role="admin"),
                            Profile(id="profile-target",email="target@example.test",username="Target",
                                    avatar_url="https://images.example.test/avatar.jpg",role="student"),
                            Subject(id="subject-detail",name="Subject"),
                            Topic(id="topic-detail",subject_id="subject-detail",name="Topic"),
                            Question(id="question-detail",topic_id="topic-detail",question_text="Question")])
        db.session.flush()
        db.session.add(XpEvent(user_id="profile-target",amount=125,reason="lesson",idempotency_key="xp-detail"))
        db.session.add(UserAnswer(user_id="profile-target",question_id="question-detail",selected_answer="A",
                                  is_correct=True,created_at=datetime.now(timezone.utc)))
        db.session.commit()
    with app.test_request_context("/api/v1/admin/users/profile-target"):
        g.user_id="profile-admin"
        result=unwrap(admin_user_detail)("profile-target").get_json()
    assert result["profile"]["avatar_url"]=="https://images.example.test/avatar.jpg"
    assert result["xp"]==125 and result["level"]==2
    assert result["solved_answers"]==1 and result["correct_answers"]==1
    assert result["xp_history"][0]["reason"]=="lesson"


def test_admin_achievement_crud_and_xp_leaderboard_use_real_database_rows(app):
    from flask import g
    from inspect import unwrap
    from server.app.models import Achievement, AuditLog, Profile, XpEvent
    from server.app.routes import (admin_achievements,admin_create_achievement,admin_overview,
                                   admin_delete_achievement,admin_update_achievement,admin_xp_ledger)

    with app.app_context():
        db.session.add_all([Profile(id="crud-admin",email="admin@example.test",role="admin"),
                            Profile(id="crud-user",email="learner@example.test",username="Learner",role="student")])
        db.session.add(XpEvent(user_id="crud-user",amount=240,reason="practice",idempotency_key="xp-ledger"))
        db.session.commit()
    with app.test_request_context("/api/v1/admin/achievements",method="POST",json={
        "condition_type":"correct_answers","condition_target":5,"name":"Рецензент","description":"Проверяемое условие","icon":"✦","xp_reward":15}):
        g.user_id="crud-admin";created,status=unwrap(admin_create_achievement)()
    assert status==201
    key=created.json["id"]
    assert key.startswith("custom-")
    with app.test_request_context(f"/api/v1/admin/achievements/{key}",method="PATCH",json={"name":"Рецензент 2"}):
        g.user_id="crud-admin";assert unwrap(admin_update_achievement)(key).json["ok"]
    with app.test_request_context("/api/v1/admin/achievements"):
        g.user_id="crud-admin";items=unwrap(admin_achievements)().json["items"]
    assert next(item for item in items if item["id"]==key)["name"]=="Рецензент 2"
    with app.test_request_context("/api/v1/admin/xp?q=Learner"):
        g.user_id="crud-admin";ledger=unwrap(admin_xp_ledger)().json
    assert ledger["total"]==1 and ledger["leaders"][0]["xp"]==240
    assert ledger["events"][0]["reason"]=="practice"
    with app.test_request_context("/api/v1/admin/overview"):
        g.user_id="crud-admin";overview=unwrap(admin_overview)().json
    assert {item["range"]:item["users"] for item in overview["xp_distribution"]}["100–499"]==1
    assert {item["level"]:item["users"] for item in overview["level_distribution"]}[3]==1
    with app.test_request_context(f"/api/v1/admin/achievements/{key}",method="DELETE"):
        g.user_id="crud-admin";removed=unwrap(admin_delete_achievement)(key)
    assert removed.json["ok"]
    with app.app_context():
        assert db.session.get(Achievement,key) is None
        assert AuditLog.query.filter_by(target_id=key).count()==3


def test_admin_notifications_are_persisted_and_isolated_per_recipient(app):
    from flask import g
    from inspect import unwrap
    from server.app.admin_notifications import (admin_notification_history,create_admin_notification,
        mark_all_my_notifications_read,mark_my_notification_read,my_notifications)
    from server.app.models import AdminNotification,Profile

    with app.app_context():
        db.session.add_all([Profile(id="notify-admin",email="admin@example.test",role="admin"),
                            Profile(id="notify-a",email="a@example.test",role="student"),
                            Profile(id="notify-b",email="b@example.test",role="student")])
        db.session.commit()
    with app.test_request_context("/api/v1/admin/notifications",method="POST",json={
        "title":"Обновление","body":"Новый материал опубликован","recipient":"all"}):
        g.user_id="notify-admin";sent,status=unwrap(create_admin_notification)()
    assert status==201 and sent.json["recipient_count"]==3
    with app.app_context():
        notifications=AdminNotification.query.order_by(AdminNotification.id).all()
        assert {row.user_id for row in notifications}=={"notify-admin","notify-a","notify-b"}
        id_a=next(row.id for row in notifications if row.user_id=="notify-a")
        id_b=next(row.id for row in notifications if row.user_id=="notify-b")
    with app.test_request_context("/api/v1/me/notifications"):
        g.user_id="notify-a";mine=unwrap(my_notifications)().json["items"]
    assert [row["id"] for row in mine]==[id_a]
    with app.test_request_context(f"/api/v1/me/notifications/{id_b}/read",method="POST"):
        g.user_id="notify-a";response,status=unwrap(mark_my_notification_read)(id_b)
    assert status==404 and "error" in response.json
    with app.test_request_context(f"/api/v1/me/notifications/{id_a}/read",method="POST"):
        g.user_id="notify-a";assert unwrap(mark_my_notification_read)(id_a).json["ok"]
    with app.test_request_context("/api/v1/me/notifications/read-all",method="POST"):
        g.user_id="notify-b";assert unwrap(mark_all_my_notifications_read)().json["updated"]==1
    with app.app_context():
        assert AdminNotification.query.filter_by(user_id="notify-a").one().read_at is not None
        assert AdminNotification.query.filter_by(user_id="notify-b").one().read_at is not None
        assert AdminNotification.query.filter_by(user_id="notify-admin").one().read_at is None
    with app.test_request_context("/api/v1/admin/notifications"):
        g.user_id="notify-admin";history=unwrap(admin_notification_history)().json["items"]
    assert len(history)==1 and history[0]["recipient_count"]==3


def test_official_exam_submission_requires_server_started_session(app):
    from flask import g
    from inspect import unwrap
    from server.app.models import (ExamResult, Profile, Question,
                                   QuestionAnswerKey, Subject, Topic, XpEvent)
    from server.app.routes import submit_exam

    with app.app_context():
        db.session.add(Profile(id="exam-security-user", email="exam@example.test", role="student"))
        db.session.add(Subject(id="exam-security-subject", name="Математика"))
        db.session.add(Topic(id="exam-security-topic", subject_id="exam-security-subject", name="Алгебра"))
        db.session.add(Question(id="exam-security-question", topic_id="exam-security-topic",
                                question_text="Сколько будет 2 + 2?", question_type="numeric",
                                is_active=True, points=10))
        db.session.flush()
        db.session.add(QuestionAnswerKey(question_id="exam-security-question", answer="4"))
        db.session.commit()

    with app.test_request_context("/api/v1/exams/submit", method="POST",
                                  json={"answers": [{"question_id": "exam-security-question", "answer": "4"}]},
                                  headers={"Idempotency-Key": "forged-exam"}):
        g.user_id = "exam-security-user"
        response, status = unwrap(submit_exam)()
    assert status in (400, 409)
    with app.app_context():
        assert ExamResult.query.filter_by(user_id="exam-security-user").count() == 0
        assert XpEvent.query.filter_by(user_id="exam-security-user").count() == 0


def test_exam_questions_are_not_available_to_practice_or_offline_xp(app):
    from flask import g
    from inspect import unwrap
    from server.app.models import (ExamDefinition, ExamQuestion, HistoricalAttempt, Profile, Question,
                                   QuestionAnswerKey, Subject, SyncEvent, Topic, UserAnswer, XpEvent)
    from server.app.routes import catalog_changes, submit_attempt, sync_push, topic_questions

    with app.app_context():
        db.session.add(Profile(id="exam-isolation-user", email="isolation@example.test", role="student"))
        db.session.add(Subject(id="exam-isolation-subject", name="Математика"))
        db.session.add(Topic(id="exam-isolation-topic", subject_id="exam-isolation-subject", name="Алгебра"))
        db.session.add_all([
            Question(id="reserved-q", topic_id="exam-isolation-topic", question_text="Экзаменационный вопрос",
                     question_type="numeric", is_active=True, points=10),
            Question(id="practice-q", topic_id="exam-isolation-topic", question_text="Вопрос практики",
                     question_type="numeric", is_active=True, points=2),
        ])
        db.session.flush()
        db.session.add(ExamDefinition(id="exam-definition", title="Контрольная", description="",
            subject_id="exam-isolation-subject", topic_ids=["exam-isolation-topic"], question_count=1,
            duration_minutes=10, pass_points=1, max_points=10, shuffle=False))
        db.session.flush()
        db.session.add_all([QuestionAnswerKey(question_id="reserved-q", answer="4"),
                            QuestionAnswerKey(question_id="practice-q", answer="4"),
                            ExamQuestion(exam_id="exam-definition", question_id="reserved-q", position=0)])
        db.session.commit()

    with app.test_request_context("/api/v1/topics/exam-isolation-topic/questions"):
        listed = unwrap(topic_questions)("exam-isolation-topic").get_json()["items"]
    assert {item["id"] for item in listed} == {"practice-q"}
    with app.test_request_context("/api/v1/catalog/changes", method="POST", json={"versions": {}}):
        g.user_id = "exam-isolation-user"
        changes = unwrap(catalog_changes)().get_json()["changes"]
    assert "questions:practice-q" in changes
    assert "questions:reserved-q" not in changes

    with app.test_request_context("/api/v1/attempts", method="POST",
                                  json={"question_id": "reserved-q", "answer": "4"},
                                  headers={"Idempotency-Key": "reserved-attempt"}):
        g.user_id = "exam-isolation-user"
        response, status = unwrap(submit_attempt)()
    assert status == 404

    with app.test_request_context("/api/v1/sync/push", method="POST", json={"events": [{
        "id": "offline-reserved-attempt", "type": "attempt", "payload": {
            "question_id": "reserved-q", "prompt": "Экзаменационный вопрос", "answer": "4",
            "is_correct": True, "xp_awarded": 10}}]}):
        g.user_id = "exam-isolation-user"
        unwrap(sync_push)()
    with app.app_context():
        assert UserAnswer.query.filter_by(user_id="exam-isolation-user", question_id="reserved-q").count() == 0
        assert XpEvent.query.filter_by(user_id="exam-isolation-user").count() == 0
        history = HistoricalAttempt.query.filter_by(user_id="exam-isolation-user").one()
        assert history.expected == "" and history.locally_correct is False
        assert SyncEvent.query.filter_by(user_id="exam-isolation-user", event_key="offline-reserved-attempt").count() == 1


def test_malformed_admin_notification_json_returns_400(app):
    from flask import g
    from inspect import unwrap
    from server.app.admin_notifications import create_admin_notification

    for payload in (["not", "an", "object"], "not an object"):
        with app.test_request_context("/api/v1/admin/notifications", method="POST", json=payload):
            g.user_id = "admin-user"
            response, status = unwrap(create_admin_notification)()
        assert status == 400
        assert "error" in response.get_json()


def test_admin_ai_analytics_filters_real_synced_events_and_requires_admin(app):
    from datetime import datetime, timezone
    from flask import g
    from inspect import unwrap
    from server.app.models import Profile, UserActivity
    from server.app.site_analytics import admin_ai_analytics

    with app.app_context():
        db.session.add(Profile(id="admin-user",email="admin@example.test",role="admin"))
        db.session.add_all([
            UserActivity(user_id="admin-user",event_key="diagnostic-1",event_type="ai_diagnostic",
                         payload={"operation":"chat","model":"deepseek:test","status":"success","duration_ms":1200},
                         occurred_at=datetime.now(timezone.utc)),
            UserActivity(user_id="admin-user",event_key="diagnostic-2",event_type="ai_diagnostic",
                         payload={"operation":"practice","model":"gemini:test","status":"failed","duration_ms":2400,"error_type":"timeout"},
                         occurred_at=datetime.now(timezone.utc)),
        ])
        db.session.commit()
    response=app.test_client().get("/api/v1/admin/ai-analytics")
    assert response.status_code==401
    with app.test_request_context("/api/v1/admin/ai-analytics?period=all&operation=practice"):
        g.user_id="admin-user"
        result=unwrap(admin_ai_analytics)().get_json()
    assert (result["total"],result["successes"],result["failures"])==(1,0,1)
    assert result["average_duration_ms"]==2400
    assert result["operations"]==["chat","practice"]
    assert result["items"][0]["error_type"]=="timeout"
