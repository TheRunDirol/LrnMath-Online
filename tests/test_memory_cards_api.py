"""Memory Cards API authorization and idempotency tests (SQLite only)."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from datetime import datetime, timedelta, timezone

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


def _prepare_avatar_profile(app,monkeypatch):
    from server.app import routes
    from server.app.extensions import db
    from server.app.models import Profile

    user_id="11111111-1111-4111-8111-111111111111"
    old_object="a"*32+".jpg"
    old_url=f"storage:lrnmath-avatars/{user_id}/{old_object}"
    monkeypatch.setattr(routes.jwt,"decode",lambda *args,**kwargs:{
        "sub":user_id,"email":"avatar@example.invalid","iss":"test-issuer","aud":"authenticated"})
    with app.app_context():
        db.session.add(Profile(id=user_id,email="avatar@example.invalid",role="student",avatar_url=old_url))
        db.session.commit()
    return user_id,old_url,f"{user_id}/{old_object}"


def test_avatar_upload_cleans_only_new_storage_object_when_profile_reload_fails(memory_cards_api,monkeypatch):
    from sqlalchemy.exc import SQLAlchemyError
    from sqlalchemy.orm import Session
    from server.app import routes
    from server.app.extensions import db
    from server.app.models import Profile
    from io import BytesIO

    app=memory_cards_api
    user_id,old_url,old_path=_prepare_avatar_profile(app,monkeypatch)
    calls=[]
    monkeypatch.setattr(routes,"process_image",lambda _raw:b"processed-jpeg")
    monkeypatch.setattr(routes,"storage_request",lambda method,path,data=None:calls.append((method,path,data)) or b"")
    original_get=Session.get
    profile_reads=0

    def fail_second_profile_read(session,entity,ident,*args,**kwargs):
        nonlocal profile_reads
        if entity is Profile and ident==user_id:
            profile_reads+=1
            if profile_reads==2:
                raise SQLAlchemyError("injected profile reload failure")
        return original_get(session,entity,ident,*args,**kwargs)

    monkeypatch.setattr(Session,"get",fail_second_profile_read)
    with app.test_client() as client:
        response=client.post("/api/v1/me/avatar",headers=_headers("token-user-a"),
            data={"avatar":(BytesIO(b"image-bytes"),"avatar.jpg")},content_type="multipart/form-data")

    assert response.status_code==503
    assert response.json["code"]=="database_unavailable"
    assert len(calls)==2
    assert calls[0][0]=="POST"
    new_path=calls[0][1]
    assert new_path.startswith(user_id+"/") and new_path!=old_path
    assert calls[0][2]==b"processed-jpeg"
    assert calls[1]==("DELETE",new_path,None)
    assert all(path!=old_path for _method,path,_data in calls)
    with app.app_context():
        assert db.session.get(Profile,user_id).avatar_url==old_url


def test_avatar_cleanup_failure_preserves_database_error_and_logs_safely(memory_cards_api,monkeypatch,caplog):
    import logging
    from io import BytesIO
    from sqlalchemy.exc import SQLAlchemyError
    from sqlalchemy.orm import Session
    from server.app import routes
    from server.app.avatar_storage import AvatarStorageError
    from server.app.extensions import db
    from server.app.models import Profile

    app=memory_cards_api
    user_id,old_url,old_path=_prepare_avatar_profile(app,monkeypatch)
    calls=[]
    monkeypatch.setattr(routes,"process_image",lambda _raw:b"processed-jpeg")

    def storage(method,path,data=None):
        calls.append((method,path,data))
        if method=="DELETE":raise AvatarStorageError("cleanup failed")
        return b""

    monkeypatch.setattr(routes,"storage_request",storage)
    original_get=Session.get
    profile_reads=0

    def fail_second_profile_read(session,entity,ident,*args,**kwargs):
        nonlocal profile_reads
        if entity is Profile and ident==user_id:
            profile_reads+=1
            if profile_reads==2:
                raise SQLAlchemyError("injected profile reload failure")
        return original_get(session,entity,ident,*args,**kwargs)

    monkeypatch.setattr(Session,"get",fail_second_profile_read)
    with caplog.at_level(logging.WARNING),app.test_client() as client:
        response=client.post("/api/v1/me/avatar",headers=_headers("token-user-a"),
            data={"avatar":(BytesIO(b"image-bytes"),"avatar.jpg")},content_type="multipart/form-data")

    assert response.status_code==503
    assert response.json["code"]=="database_unavailable"
    assert [method for method,_,_ in calls]==["POST","DELETE"]
    new_path=calls[0][1]
    assert calls[1]==("DELETE",new_path,None)
    assert all(path!=old_path for _method,path,_data in calls)
    assert "New avatar cleanup failed after profile reload failure" in caplog.text
    assert "AvatarStorageError" in caplog.text
    assert "injected profile reload failure" not in caplog.text
    assert "token-user-a" not in caplog.text and user_id not in caplog.text
    with app.app_context():
        assert db.session.get(Profile,user_id).avatar_url==old_url


def test_avatar_upload_success_replaces_photo_and_keeps_existing_flow(memory_cards_api,monkeypatch):
    from io import BytesIO
    from server.app import routes
    from server.app.extensions import db
    from server.app.models import Profile

    app=memory_cards_api
    user_id,old_url,old_path=_prepare_avatar_profile(app,monkeypatch)
    calls=[]
    monkeypatch.setattr(routes,"process_image",lambda _raw:b"processed-jpeg")
    monkeypatch.setattr(routes,"storage_request",lambda method,path,data=None:calls.append((method,path,data)) or b"")
    with app.test_client() as client:
        response=client.post("/api/v1/me/avatar",headers=_headers("token-user-a"),
            data={"avatar":(BytesIO(b"image-bytes"),"avatar.jpg")},content_type="multipart/form-data")

    assert response.status_code==200
    assert response.json["avatar_url"].startswith(f"storage:lrnmath-avatars/{user_id}/")
    new_path=calls[0][1]
    assert calls[0]==("POST",new_path,b"processed-jpeg")
    assert calls[1]==("DELETE",old_path,None)
    with app.app_context():
        assert db.session.get(Profile,user_id).avatar_url==response.json["avatar_url"]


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


def test_learning_time_aggregation_preserves_clamping_and_period_semantics(memory_cards_api):
    from server.app.extensions import db
    from server.app.models import UserActivity

    now=datetime.now(timezone.utc)
    values=[25,50,-5,"9","invalid",True,3.7]
    with memory_cards_api.app_context():
        for index,value in enumerate(values):
            db.session.add(UserActivity(user_id="user-a",event_key=f"learning-{index}",
                event_type="learning_time",payload={"seconds":value},occurred_at=now-timedelta(minutes=index)))
        db.session.add_all([
            UserActivity(user_id="user-a",event_key="learning-month",event_type="learning_time",
                         payload={"seconds":10},occurred_at=now-timedelta(days=12)),
            UserActivity(user_id="user-a",event_key="learning-all",event_type="learning_time",
                         payload={"seconds":20},occurred_at=now-timedelta(days=40)),
            UserActivity(user_id="user-b",event_key="learning-other-user",event_type="learning_time",
                         payload={"seconds":100},occurred_at=now),
        ])
        db.session.commit()

    with memory_cards_api.test_client() as client:
        response=client.get("/api/v1/me/learning-time",headers=_headers("token-user-a"))

    assert response.status_code==200
    assert response.json["seconds"]=={"today":68,"week":68,"month":78,"all":98}
    assert response.json["has_data"] is True
    assert response.json["timezone"]=="UTC"


def test_dashboard_reads_handle_parallel_requests_and_return_connections(memory_cards_api):
    from server.app.extensions import db

    paths=["/api/v1/me/history","/api/v1/me/settings","/api/v1/me/activity-days",
           "/api/v1/me/learning-time"]*3
    barrier=Barrier(len(paths))

    def request_path(path):
        barrier.wait(timeout=5)
        with memory_cards_api.test_client() as client:
            return client.get(path,headers=_headers("token-user-a"))

    with ThreadPoolExecutor(max_workers=len(paths)) as executor:
        responses=list(executor.map(request_path,paths))

    assert [response.status_code for response in responses]==[200]*len(paths)
    with memory_cards_api.app_context():
        db.session.remove()
        checked_out=getattr(db.engine.pool,"checkedout",None)
        if callable(checked_out):
            assert checked_out()==0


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
