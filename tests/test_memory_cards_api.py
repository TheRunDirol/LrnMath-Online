"""Memory Cards API authorization and idempotency tests (SQLite only)."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest


@pytest.fixture
def memory_cards_api(monkeypatch, tmp_path):
    from server.app import create_app, routes
    from server.app.extensions import db
    from server.app.models import MemoryCard, Profile, Subject, Topic
    from server.app.question_admin import local_catalog

    database_path = tmp_path / "memory-cards-test.sqlite3"
    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{database_path.as_posix()}",
        "RATELIMIT_ENABLED": False,
        "SUPABASE_JWKS_URL": "test-only-jwks",
    })
    users = {
        "token-user-a": ("user-a", "student"),
        "token-user-b": ("user-b", "student"),
        "token-admin": ("admin-user", "admin"),
    }
    app.extensions["supabase_jwks"] = type("TestJwks", (), {
        "get_signing_key_from_jwt": staticmethod(lambda token: type("Key", (), {"key": "test"})())
    })()
    monkeypatch.setattr(
        routes.jwt,
        "decode",
        lambda token, *args, **kwargs: {
            "sub": users[token][0],
            "email": f"{users[token][0]}@example.invalid",
            "iss": "test-issuer",
            "aud": "authenticated",
        },
    )
    monkeypatch.setattr(routes, "_confirmed_supabase_session", lambda token, user_id: (True, None))

    topic_id, (subject_id, subject_name, topic_name, subject_position, topic_position) = next(
        iter(local_catalog().items())
    )
    with app.app_context():
        db.create_all()
        db.session.add(Subject(id=subject_id, name=subject_name, position=subject_position))
        db.session.add(Topic(
            id=topic_id, subject_id=subject_id, name=topic_name,
            position=topic_position, is_active=True,
        ))
        for token, (user_id, role) in users.items():
            db.session.add(Profile(id=user_id, email=f"{user_id}@example.invalid", role=role))
        db.session.add_all([
            MemoryCard(id="published-card", topic_id=topic_id, front="Front", back="Back",
                       created_by="admin-user", is_published=True, is_archived=False),
            MemoryCard(id="draft-card", topic_id=topic_id, front="Draft", back="Hidden",
                       created_by="admin-user", is_published=False, is_archived=False),
            MemoryCard(id="archived-card", topic_id=topic_id, front="Archived", back="Hidden",
                       created_by="admin-user", is_published=False, is_archived=True),
        ])
        db.session.commit()

    app.extensions["memory_cards_test_topic"] = topic_id
    app.extensions["memory_cards_test_subject"] = subject_id
    try:
        yield app
    finally:
        with app.app_context():
            db.session.remove()
            db.drop_all()


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


def _review(event_id, card_id="published-card", result="known", **extra):
    return {"event_id": event_id, "card_id": card_id, "result": result, **extra}


def test_each_user_reads_only_their_own_review_history(memory_cards_api):
    app = memory_cards_api
    with app.test_client() as client:
        saved_a = client.post("/api/v1/flashcards/progress",
                              json={"events": [_review("event-a")]},
                              headers=_headers("token-user-a"))
        saved_b = client.post("/api/v1/flashcards/progress",
                              json={"events": [_review("event-b")]},
                              headers=_headers("token-user-b"))
        assert saved_a.status_code == 200
        assert saved_b.status_code == 200

        history_a = client.get("/api/v1/flashcards/progress", headers=_headers("token-user-a"))
        history_b = client.get("/api/v1/flashcards/progress", headers=_headers("token-user-b"))

    assert {item["event_id"] for item in history_a.json["events"]} == {"event-a"}
    assert {item["event_id"] for item in history_b.json["events"]} == {"event-b"}


def test_user_cannot_change_another_users_event(memory_cards_api):
    from server.app.extensions import db
    from server.app.models import UserMemoryCardReview

    app = memory_cards_api
    with app.test_client() as client:
        first = client.post("/api/v1/flashcards/progress",
                            json={"events": [_review("shared-event", result="known")]},
                            headers=_headers("token-user-a"))
        conflict = client.post("/api/v1/flashcards/progress",
                               json={"events": [_review("shared-event", result="repeat")]},
                               headers=_headers("token-user-b"))
    assert first.status_code == 200
    assert conflict.status_code == 409
    with app.app_context():
        saved = db.session.get(UserMemoryCardReview, "shared-event")
        assert saved.user_id == "user-a"
        assert saved.result == "known"


def test_api_ignores_spoofed_user_id_and_uses_authenticated_identity(memory_cards_api):
    from server.app.extensions import db
    from server.app.models import UserMemoryCardReview

    app = memory_cards_api
    with app.test_client() as client:
        response = client.post(
            "/api/v1/flashcards/progress",
            json={"events": [_review("spoof-attempt", user_id="user-b")]},
            headers=_headers("token-user-a"),
        )
    assert response.status_code == 200
    with app.app_context():
        saved = db.session.get(UserMemoryCardReview, "spoof-attempt")
        assert saved.user_id == "user-a"


def test_regular_user_cannot_create_edit_or_delete_admin_cards(memory_cards_api):
    from server.app.extensions import db
    from server.app.models import MemoryCard

    app = memory_cards_api
    actual_topic_id = app.extensions["memory_cards_test_topic"]
    actual_subject_id = app.extensions["memory_cards_test_subject"]
    with app.test_client() as client:
        create = client.post(
            "/api/v1/admin/flashcards",
            json={"id": "student-card", "topic_id": actual_topic_id,
                  "subject_id": actual_subject_id, "front": "Question", "back": "Answer"},
            headers=_headers("token-user-a"),
        )
        edit = client.patch("/api/v1/admin/flashcards/published-card",
                            json={"front": "Changed"}, headers=_headers("token-user-a"))
        delete = client.delete("/api/v1/admin/flashcards/published-card",
                               headers=_headers("token-user-a"))
    assert create.status_code == 403
    assert edit.status_code == 403
    assert delete.status_code == 403
    with app.app_context():
        saved = db.session.get(MemoryCard, "published-card")
        assert saved.front == "Front"
        assert db.session.get(MemoryCard, "student-card") is None


def test_unpublished_and_archived_cards_are_not_in_user_catalog(memory_cards_api):
    app = memory_cards_api
    with app.test_client() as client:
        response = client.get("/api/v1/desktop/flashcards", headers=_headers("token-user-a"))
    assert response.status_code == 200
    returned_ids = {card["id"] for card in response.json["items"]}
    assert returned_ids == {"published-card"}
    assert "draft-card" not in returned_ids
    assert "archived-card" not in returned_ids


def test_replaying_same_event_id_is_idempotent(memory_cards_api):
    from server.app.extensions import db
    from server.app.models import UserMemoryCardReview

    app = memory_cards_api
    event = _review("replayed-event", result="known")
    with app.test_client() as client:
        first = client.post("/api/v1/flashcards/progress", json={"events": [event]},
                            headers=_headers("token-user-a"))
        replay = client.post("/api/v1/flashcards/progress", json={"events": [event]},
                             headers=_headers("token-user-a"))
    assert first.status_code == 200
    assert first.json["accepted"] == 1
    assert first.json["accepted_event_ids"] == ["replayed-event"]
    assert replay.status_code == 200
    assert replay.json["accepted"] == 0
    assert replay.json["accepted_event_ids"] == ["replayed-event"]
    with app.app_context():
        assert UserMemoryCardReview.query.filter_by(event_id="replayed-event").count() == 1


def test_reviewed_at_is_preserved_as_utc_and_received_at_is_server_time(memory_cards_api):
    from datetime import datetime, timezone
    from server.app.extensions import db
    from server.app.models import UserMemoryCardReview

    app = memory_cards_api
    source_time = "2024-04-03T08:30:00+05:00"
    before = datetime.now(timezone.utc)
    with app.test_client() as client:
        saved = client.post("/api/v1/flashcards/progress",
                            json={"events": [_review("timed-event", reviewed_at=source_time)]},
                            headers=_headers("token-user-a"))
        history = client.get("/api/v1/flashcards/progress", headers=_headers("token-user-a"))
    after = datetime.now(timezone.utc)

    assert saved.status_code == 200
    assert saved.json["confirmed_events"][0]["reviewed_at"] == "2024-04-03T03:30:00+00:00"
    event = next(item for item in history.json["events"] if item["event_id"] == "timed-event")
    assert event["reviewed_at"] == "2024-04-03T03:30:00+00:00"
    received_at = datetime.fromisoformat(event["received_at"])
    assert received_at.tzinfo is not None and received_at.utcoffset() == timezone.utc.utcoffset(received_at)
    assert before <= received_at <= after
    with app.app_context():
        stored = db.session.get(UserMemoryCardReview, "timed-event")
        assert stored.reviewed_at.replace(tzinfo=timezone.utc).isoformat() == "2024-04-03T03:30:00+00:00"
        assert stored.received_at is not None


def test_partial_batch_acknowledges_valid_ids_and_preserves_foreign_collision(memory_cards_api):
    from server.app.extensions import db
    from server.app.models import UserMemoryCardReview

    app = memory_cards_api
    with app.test_client() as client:
        seeded = client.post("/api/v1/flashcards/progress",
                             json={"events": [_review("foreign-collision")]},
                             headers=_headers("token-user-b"))
        assert seeded.status_code == 200
        partial = client.post(
            "/api/v1/flashcards/progress",
            json={"events": [_review("foreign-collision"), _review("valid-next-event", result="repeat")]},
            headers=_headers("token-user-a"),
        )

    assert partial.status_code == 409
    assert partial.json["accepted_event_ids"] == ["valid-next-event"]
    assert partial.json["rejected_events"] == [
        {"event_id": "foreign-collision", "reason": "event_id_conflict"}
    ]
    with app.app_context():
        assert db.session.get(UserMemoryCardReview, "foreign-collision").user_id == "user-b"
        assert db.session.get(UserMemoryCardReview, "valid-next-event").user_id == "user-a"


def test_concurrent_replay_keeps_one_consistent_event(memory_cards_api):
    from server.app.extensions import db
    from server.app.models import UserMemoryCardReview

    app = memory_cards_api
    gate = Barrier(2)
    payload = {"events": [_review("concurrent-event", result="known")]}

    def submit():
        with app.test_client() as client:
            gate.wait(timeout=5)
            response = client.post("/api/v1/flashcards/progress", json=payload,
                                   headers=_headers("token-user-a"))
            return response.status_code, response.get_json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: submit(), range(2)))

    assert all(status in {200, 409} for status, _ in responses)
    assert any(status == 200 for status, _ in responses)
    with app.app_context():
        rows = UserMemoryCardReview.query.filter_by(event_id="concurrent-event").all()
        assert len(rows) == 1
        assert rows[0].user_id == "user-a"
        assert rows[0].card_id == "published-card"
        assert rows[0].result == "known"
        db.session.remove()
