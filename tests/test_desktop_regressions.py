import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget, QPushButton

from core.assessment_store import AssessmentStore
from core.catalog import CatalogStore
from core.questions import Question
from database.db import Database
from ui.assessment import AssessmentSessionWidget
from ui.main_window import MainWindow


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def make_question():
    return Question(id="timer-test-q", subject="Algebra", topic="Matrices", prompt="2+2?",
                    answer_type="numeric", expected_answer="4", explanation="Сложение.")


def finished_practice(db):
    question = make_question()
    session = AssessmentSessionWidget(db, [question], mode="practice", subject=question.subject,
                                      topic=question.topic, shuffle=False)
    session.answers[question.id] = "4"
    session.finish_session()
    return session


@pytest.mark.parametrize("elapsed_seconds", [15, 30, 60])
def test_completed_practice_does_not_restart_at_later_timer_ticks(app, elapsed_seconds):
    db = Database(":memory:")
    session = finished_practice(db)
    session_id = session.session["session_id"]
    for _ in range(elapsed_seconds):
        session._tick()
        app.processEvents()
    assert session.session["session_id"] == session_id
    assert session.session["status"] == "completed"
    assert not session.timer.isActive()
    assert not session.autosave_timer.isActive()
    session.shutdown()
    db.conn.close()


def test_repeat_starts_only_after_explicit_result_button(app):
    db = Database(":memory:")
    session = finished_practice(db)
    old_id = session.session["session_id"]
    result = session.pages.currentWidget()
    repeat = next(button for button in result.findChildren(QPushButton) if button.text().endswith("Повторить тест"))
    repeat.click()
    assert session.session["session_id"] != old_id
    assert session.session["status"] == "in_progress"
    assert session.pages.currentWidget() is session.attempt_page
    session.shutdown()
    db.conn.close()


@pytest.mark.parametrize("elapsed_seconds", [15, 30, 60])
def test_catalog_sync_keeps_completed_result_page(app, elapsed_seconds):
    db = Database(":memory:")
    session = finished_practice(db)
    question = make_question()
    session.source_questions = [question]
    result_page = session.pages.currentWidget()
    host = QWidget()
    layout = QVBoxLayout(host)
    layout.addWidget(session)
    lazy = {"practice": {"label": "Практика", "loaded": True, "layout": layout}}
    subject_topic = (question.subject, question.topic)
    stub = SimpleNamespace(
        topic_tabs={subject_topic: (None, lazy)}, catalog=CatalogStore(db.conn), db=db,
        exam_pages={}, topic_completion_controls={},
    )
    stub.catalog.questions_for_topic = lambda subject, topic: [question]
    for _ in range(elapsed_seconds):
        MainWindow._refresh_catalog_views(stub)
        session._tick()
        app.processEvents()
    assert layout.itemAt(0).widget() is session
    assert session.pages.currentWidget() is result_page
    assert session.session["status"] == "completed"
    assert len(AssessmentStore(db).history(mode="practice", subject=question.subject)) == 1
    session.shutdown()
    host.close()
    db.conn.close()


def test_ai_ssl_url_and_auth_diagnostics_are_distinct():
    import http.client
    import ssl
    from core.ai_gateway import OpenAICompatibleGateway, _safe_compatible_error

    key = "synthetic-never-logged-key"
    tls = _safe_compatible_error(ssl.SSLError("[SSL: WRONG_VERSION_NUMBER] wrong version number"), key)
    auth = _safe_compatible_error(http.client.HTTPException("HTTP 401"), key)
    assert "защитить соединение" in tls
    assert "доступ" in auth or "ключ" in auth
    assert tls != auth
    assert key not in tls + auth

    bad_url = OpenAICompatibleGateway(key, "model", "https://", 10000)
    with pytest.raises(RuntimeError, match="Адрес сервиса ИИ указан неверно"):
        bad_url._request([], max_tokens=1)


def test_http_connection_default_ports_and_deepseek_endpoint():
    from core.ai_gateway import (
        PROVIDERS,
        OpenAICompatibleGateway,
        _CancelableHTTPConnection,
        _CancelableHTTPSConnection,
    )

    assert _CancelableHTTPSConnection("api.deepseek.com").port == 443
    assert _CancelableHTTPSConnection("api.deepseek.com", 8443).port == 8443
    assert _CancelableHTTPConnection("localhost").port == 80

    deepseek = OpenAICompatibleGateway(
        "synthetic-key", "deepseek-flash", PROVIDERS["deepseek"]["default_url"], provider="deepseek"
    )
    assert deepseek.endpoint == "https://api.deepseek.com/chat/completions"


def test_ai_ssl_error_is_emitted_from_worker_without_blocking_gui(app):
    import time
    from ui.pet_chat import GeminiWorker

    class FailingGateway:
        def chat(self, *args):
            time.sleep(0.08)
            raise RuntimeError("Ошибка TLS при подключении к сервису ИИ")
        def close(self):
            pass

    worker = GeminiWorker("test", [], "system", gateway_factory=FailingGateway)
    errors = []
    timer_fired = []
    worker.failed.connect(errors.append)
    QTimer.singleShot(5, lambda: timer_fired.append(True))
    worker.start()
    deadline = __import__("time").monotonic() + 2
    while worker.isRunning() and __import__("time").monotonic() < deadline:
        app.processEvents()
        time.sleep(0.005)
    worker.wait(1000)
    app.processEvents()
    assert timer_fired
    assert errors and "защитить соединение" in errors[0]
    assert "TLS" not in errors[0]


def test_shared_brand_icon_assets_have_expected_sizes_and_build_links():
    import json
    from pathlib import Path
    from PIL import Image

    root = Path(__file__).resolve().parents[1]
    icons = root / "website" / "static" / "icons"
    expected = {"favicon-16.png": (16, 16), "favicon-32.png": (32, 32),
                "apple-touch-icon.png": (180, 180), "icon-192.png": (192, 192),
                "icon-512.png": (512, 512)}
    for name, size in expected.items():
        assert Image.open(icons / name).size == size
    assert sorted(Image.open(icons / "favicon.ico").ico.sizes()) == [(16, 16), (32, 32)]
    assert sorted(Image.open(root / "assets" / "lrnmath.ico").ico.sizes())[-1] == (256, 256)
    assert (root / "assets" / "lrnmath.svg").read_bytes() == (icons / "lrnmath.svg").read_bytes()
    assert [item["sizes"] for item in json.loads((icons / "lrnmath.webmanifest").read_text())["icons"]] == ["192x192", "512x512"]
    assert "static/icons/favicon.ico" in (root / "website" / "index.html").read_text(encoding="utf-8-sig")
    spec = (root / "LrnMath.spec").read_text()
    assert '"lrnmath.ico"' in spec and '"assets"' in spec
