"""Low-cardinality SQLAlchemy pool/query diagnostics without SQL or user data."""

from time import perf_counter

from flask import has_request_context, request
from sqlalchemy import event


def _endpoint():
    return request.endpoint or "unknown" if has_request_context() else "background"


def _checked_out(pool):
    getter = getattr(pool, "checkedout", None)
    if not callable(getter):
        return "unknown"
    try:
        return int(getter())
    except Exception:
        return "unknown"


def _pool_counts(pool):
    try:
        size = pool.size()
    except Exception:
        size = "unknown"
    try:
        overflow = pool.overflow()
    except Exception:
        overflow = "unknown"
    return size, overflow


def install_pool_diagnostics(app, engine):
    """Attach safe timing diagnostics to one Flask-SQLAlchemy engine."""
    pool = engine.pool

    @event.listens_for(pool, "checkout")
    def on_checkout(_dbapi_connection, record, _proxy):
        record.info["lrnmath_checkout_at"] = perf_counter()
        size, overflow = _pool_counts(pool)
        app.logger.info(
            "db_pool checkout endpoint=%s checked_out=%s pool_size=%s overflow=%s",
            _endpoint(), _checked_out(pool), size, overflow,
        )

    @event.listens_for(pool, "checkin")
    def on_checkin(_dbapi_connection, record):
        started = record.info.pop("lrnmath_checkout_at", None)
        hold_ms = round((perf_counter() - started) * 1000, 2) if started is not None else "unknown"
        app.logger.info(
            "db_pool checkin endpoint=%s hold_ms=%s checked_out=%s",
            _endpoint(), hold_ms, _checked_out(pool),
        )

    @event.listens_for(engine, "before_cursor_execute")
    def before_query(_connection, _cursor, _statement, _parameters, context, _many):
        context._lrnmath_query_started = perf_counter()

    @event.listens_for(engine, "after_cursor_execute")
    def after_query(_connection, _cursor, _statement, _parameters, context, _many):
        started = getattr(context, "_lrnmath_query_started", None)
        if started is None:
            return
        app.logger.debug(
            "db_query endpoint=%s duration_ms=%s",
            _endpoint(), round((perf_counter() - started) * 1000, 2),
        )

    @event.listens_for(engine, "handle_error")
    def failed_query(exception_context):
        context = exception_context.execution_context
        started = getattr(context, "_lrnmath_query_started", None) if context is not None else None
        if started is not None:
            app.logger.warning(
                "db_query failed endpoint=%s duration_ms=%s exception=%s",
                _endpoint(), round((perf_counter() - started) * 1000, 2),
                type(exception_context.sqlalchemy_exception).__name__,
            )


def measure_session_connection(session, *, endpoint=None):
    """Acquire the request's ORM connection explicitly and time the pool wait."""
    started = perf_counter()
    try:
        connection = session.connection()
    except Exception as error:
        elapsed = round((perf_counter() - started) * 1000, 2)
        from flask import current_app
        pool = session.get_bind().pool
        current_app.logger.warning(
            "db_pool acquire_failed endpoint=%s duration_ms=%s exception=%s checked_out=%s",
            endpoint or _endpoint(), elapsed, type(error).__name__, _checked_out(pool),
        )
        raise
    elapsed = round((perf_counter() - started) * 1000, 2)
    from flask import current_app
    pool = session.get_bind().pool
    current_app.logger.info(
        "db_pool acquired endpoint=%s duration_ms=%s checked_out=%s",
        endpoint or _endpoint(), elapsed, _checked_out(pool),
    )
    return connection
