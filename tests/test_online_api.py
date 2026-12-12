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
                 "/api/v1/admin/ai-analytics", "/api/v1/admin/questions", "/api/v1/admin/exams", "/api/v1/desktop/catalog"):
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
