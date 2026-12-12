"""Desktop Memory Cards queue tests using isolated SQLite databases and a fake API."""
from datetime import datetime, timezone

import pytest


def _client(path):
    from core.online_client import OnlineClient
    from database.db import Database

    database = Database(path)
    return OnlineClient(database, api_base="https://test.invalid/api/v1",
                        supabase_url="https://test.invalid", anon_key="sb_publishable_test")


def _confirmed(event, received_at="2026-12-12T12:00:00+00:00"):
    return {"event_id": event["event_id"], "card_id": event["card_id"],
            "result": event["result"], "reviewed_at": event["reviewed_at"],
            "received_at": received_at}


def test_offline_review_syncs_to_a_separate_device_with_both_timestamps(tmp_path, monkeypatch):
    first = _client(tmp_path / "device-a.sqlite3")
    event_id = first.catalog.record_flashcard_review("card-1", "known")
    local_event = first.catalog.pending_flashcard_reviews()[0]
    server_events = {}
    server_received_at = "2026-12-12T12:30:00+00:00"

    def first_device_api(method, route, payload=None, **kwargs):
        if method == "GET" and route == "/flashcards/progress":
            return {"events": list(server_events.values())}
        assert method == "POST" and route == "/flashcards/progress"
        confirmed = []
        for item in payload["events"]:
            canonical = {**item, "received_at": server_received_at}
            server_events[item["event_id"]] = canonical
            confirmed.append(_confirmed(canonical, server_received_at))
        return {"accepted": len(confirmed),
                "accepted_event_ids": [item["event_id"] for item in confirmed],
                "confirmed_events": confirmed, "rejected_events": []}

    monkeypatch.setattr(first, "api_request", first_device_api)
    result = first._sync_flashcard_reviews()
    assert result["pending"] == 0
    assert first.catalog.pending_flashcard_reviews() == []
    stored = first.conn.execute(
        "SELECT reviewed_at,received_at,synced FROM flashcard_reviews WHERE event_id=?", (event_id,)
    ).fetchone()
    assert stored[0] == local_event["reviewed_at"]
    assert stored[1] == server_received_at
    assert stored[2] == 1

    second = _client(tmp_path / "device-b.sqlite3")
    monkeypatch.setattr(second, "api_request", lambda method, route, payload=None, **kwargs:
                        {"events": list(server_events.values())})
    second._sync_flashcard_reviews()
    second_state = second.catalog.flashcard_review_state(["card-1"])["card-1"]
    assert second_state["result"] == "known"
    assert second_state["reviewed_at"] == local_event["reviewed_at"]
    remote = second.conn.execute(
        "SELECT received_at,synced FROM flashcard_reviews WHERE event_id=?", (event_id,)
    ).fetchone()
    assert remote[0] == server_received_at
    assert remote[1] == 1
    first.database.conn.close()
    second.database.conn.close()


def test_partial_batch_marks_only_confirmed_event_ids(tmp_path, monkeypatch):
    from core.online_client import OnlineAPIError

    client = _client(tmp_path / "partial.sqlite3")
    first_id = client.catalog.record_flashcard_review("card-a", "known")
    second_id = client.catalog.record_flashcard_review("card-b", "repeat")
    events = client.catalog.pending_flashcard_reviews()
    by_id = {item["event_id"]: item for item in events}
    calls = []

    def partial_api(method, route, payload=None, **kwargs):
        if method == "GET":
            return {"events": []}
        calls.append([item["event_id"] for item in payload["events"]])
        if len(calls) == 1:
            event = by_id[first_id]
            raise OnlineAPIError(
                "Частичное подтверждение", 409, "partial_review_batch",
                payload={"accepted": 1, "accepted_event_ids": [first_id],
                         "confirmed_events": [_confirmed(event)],
                         "rejected_events": [{"event_id": second_id, "reason": "event_id_conflict"}]},
            )
        raise OnlineAPIError(
            "Конфликт события", 409, "partial_review_batch",
            payload={"accepted": 0, "accepted_event_ids": [], "confirmed_events": [],
                     "rejected_events": [{"event_id": second_id, "reason": "event_id_conflict"}]},
        )

    monkeypatch.setattr(client, "api_request", partial_api)
    result = client._sync_flashcard_reviews()
    remaining = client.catalog.pending_flashcard_reviews()
    assert result["accepted"] == 1
    assert result["rejected"] == 1
    assert [item["event_id"] for item in remaining] == [second_id]
    assert calls == [[item["event_id"] for item in events], [second_id]]
    synced = client.conn.execute(
        "SELECT synced FROM flashcard_reviews WHERE event_id=?", (first_id,)
    ).fetchone()[0]
    assert synced == 1
    client.database.conn.close()


def test_sync_automatically_drains_remaining_batches(tmp_path, monkeypatch):
    client = _client(tmp_path / "batches.sqlite3")
    for index in range(205):
        client.catalog.record_flashcard_review(f"card-{index}", "known")
    calls = []

    def api(method, route, payload=None, **kwargs):
        if method == "GET":
            return {"events": []}
        batch = payload["events"]
        calls.append(len(batch))
        confirmed = [_confirmed(item) for item in batch]
        return {"accepted": len(batch),
                "accepted_event_ids": [item["event_id"] for item in batch],
                "confirmed_events": confirmed, "rejected_events": []}

    client.api_request = api
    result = client._sync_flashcard_reviews()
    assert calls == [100, 100, 5]
    assert result["pending"] == 0
    assert client.catalog.pending_flashcard_reviews() == []
    client.database.conn.close()


def test_network_error_leaves_local_reviews_pending(tmp_path, monkeypatch):
    from core.online_client import OnlineNetworkError

    client = _client(tmp_path / "offline.sqlite3")
    event_id = client.catalog.record_flashcard_review("card-offline", "known")

    def api(method, route, payload=None, **kwargs):
        if method == "GET":
            return {"events": []}
        raise OnlineNetworkError("test network unavailable")

    monkeypatch.setattr(client, "api_request", api)
    with pytest.raises(OnlineNetworkError):
        client._sync_flashcard_reviews()
    pending = client.catalog.pending_flashcard_reviews()
    assert [item["event_id"] for item in pending] == [event_id]
    synced = client.conn.execute(
        "SELECT synced FROM flashcard_reviews WHERE event_id=?", (event_id,)
    ).fetchone()[0]
    assert synced == 0
    client.database.conn.close()


def test_old_count_only_api_response_does_not_clear_queue(tmp_path, monkeypatch):
    client = _client(tmp_path / "old-api.sqlite3")
    event_id = client.catalog.record_flashcard_review("card-old-api", "known")

    def api(method, route, payload=None, **kwargs):
        if method == "GET":
            return {"events": []}
        return {"accepted": 1}

    monkeypatch.setattr(client, "api_request", api)
    with pytest.raises(ValueError, match="список подтверждённых"):
        client._sync_flashcard_reviews()
    assert [item["event_id"] for item in client.catalog.pending_flashcard_reviews()] == [event_id]
    client.database.conn.close()


def test_remote_review_timestamps_are_normalized_before_sorting(tmp_path):
    client = _client(tmp_path / "ordering.sqlite3")
    client.catalog.apply_flashcard_review_events([
        {"event_id": "later-in-utc", "card_id": "card-time", "result": "known",
         "reviewed_at": "2024-01-01T01:30:00+00:00", "received_at": "2024-01-03T00:00:00Z"},
        {"event_id": "earlier-in-utc", "card_id": "card-time", "result": "repeat",
         "reviewed_at": "2024-01-01T00:00:00-02:00", "received_at": "2024-01-03T00:01:00Z"},
    ])
    latest = client.catalog.flashcard_review_state(["card-time"])["card-time"]
    assert latest["result"] == "repeat"
    assert latest["reviewed_at"] == datetime(2024, 1, 1, 2, 0, tzinfo=timezone.utc).isoformat()
    client.database.conn.close()
