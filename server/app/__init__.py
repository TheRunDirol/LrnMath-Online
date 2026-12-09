import os
from pathlib import Path
from flask import Flask, jsonify, send_from_directory
from dotenv import load_dotenv
from limits.errors import StorageError
# Read the repository environment before importing app modules or creating routes.
load_dotenv(Path(__file__).resolve().parents[2] / ".env")
from .extensions import db, migrate, limiter
from . import models
from .routes import api

WEBSITE_DIR=Path(__file__).resolve().parents[2]/"website"

def create_app(test_config=None):
    app = Flask(__name__, static_folder=str(WEBSITE_DIR/"static"), static_url_path="/static")
    raw_database_url=os.getenv("DATABASE_URL", "").strip()
    uri = raw_database_url.replace("postgres://", "postgresql+psycopg://", 1)
    if os.getenv("VERCEL") == "1" and not uri.startswith("postgresql"):
        raise RuntimeError("DATABASE_URL must point to PostgreSQL on Vercel; SQLite is local-only")
    limiter_storage_uri=(os.getenv("RATELIMIT_STORAGE_URI") or "").strip()
    # Vercel runs multiple short-lived function instances: memory:// would make
    # each instance enforce a different, resettable limit. Fail closed there.
    if os.getenv("VERCEL") == "1" and not limiter_storage_uri:
        raise RuntimeError("RATELIMIT_STORAGE_URI must point to shared Redis storage on Vercel")
    if os.getenv("VERCEL") == "1" and not limiter_storage_uri.lower().startswith(("redis://", "rediss://")):
        raise RuntimeError("RATELIMIT_STORAGE_URI must use a shared redis:// or rediss:// endpoint on Vercel")
    engine_options={}
    if uri.startswith("postgresql"):
        # Keep per-function connection use small; the shared pooler is the
        # connection manager across independently scaled Vercel instances.
        engine_options={"pool_pre_ping":True,"pool_size":1,"max_overflow":0,"pool_recycle":1800}
    supabase_url=os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    publishable_key=(os.getenv("SUPABASE_PUBLISHABLE_KEY") or os.getenv("SUPABASE_ANON_KEY") or "").strip()
    issuer=(os.getenv("SUPABASE_JWT_ISSUER") or (supabase_url+"/auth/v1" if supabase_url else "")).strip()
    jwks_url=(os.getenv("SUPABASE_JWKS_URL") or (supabase_url+"/auth/v1/.well-known/jwks.json" if supabase_url else "")).strip()
    app.config.update(SQLALCHEMY_DATABASE_URI=uri or "sqlite://",
                      SQLALCHEMY_ENGINE_OPTIONS=engine_options,
                      SQLALCHEMY_TRACK_MODIFICATIONS=False,
                      SECRET_KEY=os.getenv("FLASK_SECRET_KEY") or None,
                      RATELIMIT_STORAGE_URI=limiter_storage_uri or "memory://",
                      # Convert Redis ACL/network failures into a controlled storage
                      # error. The handler below returns 503; limits are never bypassed.
                      RATELIMIT_STORAGE_OPTIONS={"wrap_exceptions": True}
                          if limiter_storage_uri.lower().startswith(("redis://", "rediss://")) else {},
                      SUPABASE_URL=supabase_url,
                      SUPABASE_PUBLISHABLE_KEY=publishable_key,
                      # Legacy config alias retained for compatibility; only the public key reaches /config.js.
                      SUPABASE_ANON_KEY=publishable_key,
                      SUPABASE_SECRET_KEY=os.getenv("SUPABASE_SECRET_KEY", "").strip(),
                      SUPABASE_JWT_ISSUER=issuer,
                      SUPABASE_JWKS_URL=jwks_url,
                      RESEND_API_KEY=os.getenv("RESEND_API_KEY", "").strip(),
                      RESEND_FROM_EMAIL=os.getenv("RESEND_FROM_EMAIL", "").strip(),
                      RESEND_FROM_NAME=os.getenv("RESEND_FROM_NAME", "LrnMath").strip(),
                      SUPABASE_AUTH_CONFIGURED=all((supabase_url,publishable_key)),
                      ONLINE_AUTH_CONFIGURED=all((supabase_url,publishable_key,issuer,jwks_url,raw_database_url)))
    if test_config:
        app.config.update(test_config)
    db.init_app(app)
    migrate.init_app(app, db, directory=str(Path(__file__).resolve().parents[1]/"flask_migrations"))
    limiter.init_app(app)
    if "static" in app.view_functions:
        limiter.exempt(app.view_functions["static"])
    app.register_blueprint(api)
    @app.get("/")
    @limiter.exempt
    def website_home():
        return send_from_directory(WEBSITE_DIR, "index.html")
    @app.get("/admin")
    @limiter.exempt
    def admin_home():
        return send_from_directory(WEBSITE_DIR, "admin.html")
    @app.get("/register")
    @limiter.exempt
    def register_home():
        return send_from_directory(WEBSITE_DIR, "register.html")
    @app.get("/confirm-email")
    @limiter.exempt
    def confirm_email_home():
        return send_from_directory(WEBSITE_DIR, "confirm-email.html")
    @app.get("/login")
    @limiter.exempt
    def login_home():
        return send_from_directory(WEBSITE_DIR, "login.html")
    @app.get("/dashboard")
    @limiter.exempt
    def dashboard_home():
        return send_from_directory(WEBSITE_DIR, "dashboard.html")
    @app.get("/forgot-password")
    @limiter.exempt
    def forgot_password_home():
        return send_from_directory(WEBSITE_DIR, "forgot-password.html")
    @app.get("/reset-password")
    @limiter.exempt
    def reset_password_home():
        return send_from_directory(WEBSITE_DIR, "reset-password.html")
    @app.get("/config.js")
    @limiter.exempt
    def website_config():
        from flask import Response
        import json
        # Only the public project URL and publishable key are exposed to the browser.
        payload = {"supabaseUrl": app.config["SUPABASE_URL"],
                   "supabasePublishableKey": app.config["SUPABASE_PUBLISHABLE_KEY"],
                   "authConfigured": bool(app.config["SUPABASE_AUTH_CONFIGURED"]),
                   "backendConfigured": bool(app.config["ONLINE_AUTH_CONFIGURED"])}
        return Response("window.LRNMATH_CONFIG=" + json.dumps(payload) + ";", mimetype="application/javascript")
    @app.errorhandler(404)
    def not_found(_error):
        return jsonify(error="Ресурс не найден"), 404
    @app.errorhandler(500)
    def internal_error(_error):
        db.session.rollback()
        return jsonify(error="Внутренняя ошибка сервера"), 500
    @app.errorhandler(StorageError)
    def limiter_storage_unavailable(_error):
        # Do not log the wrapped Redis exception: provider messages can contain
        # infrastructure details. Do not swallow the failure and allow requests.
        app.logger.warning("Rate-limit storage unavailable (exception=%s)", type(_error).__name__)
        response = jsonify(
            error="Защита запросов временно недоступна. Повторите попытку позже.",
            code="rate_limit_storage_unavailable",
        )
        response.status_code = 503
        response.headers["Retry-After"] = "10"
        return response
    import click
    @app.cli.command("promote-admin")
    @click.argument("email")
    def promote_admin_command(email):
        """Promote one existing, email-confirmed profile (run locally, not over HTTP)."""
        from .models import Profile
        from .routes import _supabase_auth_users
        email=(email or "").strip().casefold()
        auth_users=_supabase_auth_users()
        if auth_users is None:
            click.echo("Невозможно подтвердить email через Supabase Auth Admin API. Проверь серверные настройки.")
            raise click.exceptions.Exit(1)
        auth_user=next((u for u in auth_users.values() if str(u.get("email","")).casefold()==email),None)
        if not auth_user or not auth_user.get("email_confirmed_at"):
            click.echo("Найденный аккаунт отсутствует или его email не подтверждён.")
            raise click.exceptions.Exit(1)
        profile=Profile.query.filter(db.func.lower(Profile.email)==email).with_for_update().first()
        if profile is None:
            click.echo("Профиль приложения не найден. Сначала пользователь должен войти после подтверждения email.")
            raise click.exceptions.Exit(1)
        if profile.role=="admin":
            click.echo("У этого пользователя уже есть роль администратора.")
            return
        if not click.confirm(f"Назначить {profile.email} администратором LrnMath?",default=False):
            click.echo("Отменено.")
            return
        profile.role="admin"
        db.session.commit()
        click.echo("Роль администратора назначена.")
    return app
