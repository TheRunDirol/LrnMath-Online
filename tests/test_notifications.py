from database.db import Database
from core.notifications import NotificationStore


def test_notifications_persist_deduplicate_and_mark_read(tmp_path):
    path=tmp_path/"notifications.sqlite3"
    db = Database(path)
    store = NotificationStore(db)
    notification, created = store.add("practice:session-1", "practice_complete", "Практика завершена", "3 из 5")
    assert created is True
    assert store.unread_count() == 1
    duplicate, created = store.add("practice:session-1", "practice_complete", "Дубль", "Не должен заменить")
    assert created is False
    assert duplicate["title"] == "Практика завершена"
    assert store.mark_read(notification["id"]) is True
    assert store.mark_read(notification["id"]) is False
    assert store.unread_count() == 0
    db.conn.close()
    reopened=Database(path)
    assert NotificationStore(reopened).list()[0]["id"] == notification["id"]
    reopened.conn.close()


def test_notification_data_is_separated_by_active_account():
    db = Database(":memory:")
    store = NotificationStore(db)
    store.add("achievement:alpha", "achievement", "Получено достижение", "A")
    db.set_json_setting("online:active_user_id", "account-A")
    store.add("achievement:alpha", "achievement", "Получено достижение", "A cloud")
    db.set_json_setting("online:active_user_id", "account-B")
    assert store.list() == []
    store.add("achievement:alpha", "achievement", "Получено достижение", "B")
    assert store.list()[0]["body"] == "B"
    db.set_json_setting("online:active_user_id", "account-A")
    assert store.list()[0]["body"] == "A cloud"


def test_remote_notification_import_is_authenticated_feed_only_and_idempotent():
    db = Database(":memory:")
    store = NotificationStore(db)
    activity = {"id": "notification:remote-1", "type": "activity", "payload": {
        "notification": {"id": "remote-1", "type": "exam_complete", "title": "Экзамен", "body": "Результат сохранён"}}}
    assert store.import_activity([activity]) == 1
    assert store.import_activity([activity]) == 0
    assert store.import_activity([{"id": "fake", "type": "attempt", "payload": {}}]) == 0
    assert store.list()[0]["id"] == "remote-1"


def test_mark_all_read_only_changes_unread_items():
    db = Database(":memory:")
    store = NotificationStore(db)
    store.add("sys:1", "system", "Система", "Первое")
    store.add("sys:2", "system", "Система", "Второе")
    assert store.mark_all_read() == 2
    assert store.mark_all_read() == 0
    assert store.unread_count() == 0
