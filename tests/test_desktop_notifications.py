from core import notifications
from types import SimpleNamespace


class SettingsDatabase:
    def __init__(self):
        self.values = {}

    def get_json_setting(self, key, default=None):
        return self.values.get(key, default)

    def set_json_setting(self, key, value):
        self.values[key] = value


def test_account_isolation_deduplication_and_server_read_receipt():
    database = SettingsDatabase()
    entry = {"id": 42, "title": "Обновление", "body": "Новый урок", "created_at": "2026-12-14T10:00:00Z"}
    assert notifications.merge_server(database, "account-a", [entry, entry]) == [
        {"title": "Обновление", "body": "Новый урок"}]
    assert len(notifications.items(database, "account-a")) == 1
    assert notifications.items(database, "account-b") == []
    notifications.mark_read(database, "account-a", "admin:42")
    assert notifications.pending_reads(database, "account-a") == [42]
    assert notifications.merge_server(database, "account-a", [entry]) == []
    assert notifications.items(database, "account-a")[0]["read_at"] is not None
    notifications.confirm_read(database, "account-a", 42)
    assert notifications.pending_reads(database, "account-a") == []


def test_catalog_refresh_loads_lesson_with_subject_and_topic():
    from ui.main_window import MainWindow

    loaded = []
    widgets = []
    layout = SimpleNamespace(count=lambda: 0, addWidget=widgets.append)
    subject, topic = "Линейная и высшая алгебра", "Матрицы и определители"
    stub = SimpleNamespace(
        topic_tabs={(subject, topic): (None, {"memory": {"label": "Запоминание", "loaded": True, "layout": layout}})},
        catalog=SimpleNamespace(questions_for_topic=lambda *_: []),
        db=SimpleNamespace(set_json_setting=lambda *_: None),
        lesson_loader=SimpleNamespace(load=lambda s, t: loaded.append((s, t)) or {"title": "Матрицы"}),
        _memory_widget=lambda t, lesson, index: (t, lesson, index),
        exam_pages={},
    )
    MainWindow._refresh_catalog_views(stub)
    assert loaded == [(subject, topic)]
    assert widgets == [(topic, {"title": "Матрицы"}, 0)]
