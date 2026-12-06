import pytest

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
