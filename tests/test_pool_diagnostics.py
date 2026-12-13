import logging

import pytest
from sqlalchemy import text

from server.app import create_app
from server.app.extensions import db
from server.app.pool_diagnostics import measure_session_connection


@pytest.fixture()
def app():
    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite://",
        "RATELIMIT_ENABLED": False,
    })
    @app.get("/_test/pool-query")
    def pool_query():
        db.session.execute(text("SELECT 1"))
        return {"ok": True}

    yield app
    with app.app_context():
        db.session.remove()
        db.engine.dispose()


def test_pool_and_query_diagnostics_record_timings_without_sql_or_secrets(app, caplog):
    caplog.set_level(logging.DEBUG, logger=app.logger.name)
    with app.app_context():
        connection = measure_session_connection(db.session, endpoint="pool_probe")
        connection.exec_driver_sql("SELECT 1")
        db.session.remove()

        pool = db.engine.pool
        checked_out = getattr(pool, "checkedout", None)
        if callable(checked_out):
            assert checked_out() == 0

    output = caplog.text
    assert "db_pool acquired endpoint=pool_probe duration_ms=" in output
    assert "db_pool checkout endpoint=background checked_out=" in output
    assert "db_query endpoint=background duration_ms=" in output
    assert "db_pool checkin endpoint=background hold_ms=" in output
    assert "SELECT 1" not in output
    assert "DATABASE_URL" not in output
    assert "password" not in output.lower()


def test_pool_acquisition_failure_is_timed_and_propagated(app, caplog):
    caplog.set_level(logging.WARNING, logger=app.logger.name)

    class TimedOutSession:
        def get_bind(self):
            return db.engine

        def connection(self):
            raise TimeoutError("pool exhausted")

    with app.app_context(), pytest.raises(TimeoutError, match="pool exhausted"):
        measure_session_connection(TimedOutSession(), endpoint="profile_lookup")

    assert "db_pool acquire_failed endpoint=profile_lookup duration_ms=" in caplog.text
    assert "exception=TimeoutError" in caplog.text
    assert "pool exhausted" not in caplog.text
    assert "DATABASE_URL" not in caplog.text


def test_flask_request_teardown_returns_connection_to_test_pool(app):
    response = app.test_client().get("/_test/pool-query")
    assert response.status_code == 200
    assert response.json == {"ok": True}
    with app.app_context():
        checked_out = getattr(db.engine.pool, "checkedout", None)
        if callable(checked_out):
            assert checked_out() == 0
