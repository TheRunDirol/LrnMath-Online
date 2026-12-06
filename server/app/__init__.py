import os
from pathlib import Path
from flask import Flask, jsonify, send_from_directory
from dotenv import load_dotenv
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
    supabase_url=os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    publishable_key=(os.getenv("SUPABASE_PUBLISHABLE_KEY") or os.getenv("SUPABASE_ANON_KEY") or "").strip()
    issuer=(os.getenv("SUPABASE_JWT_ISSUER") or (supabase_url+"/auth/v1" if supabase_url else "")).strip()
    jwks_url=(os.getenv("SUPABASE_JWKS_URL") or (supabase_url+"/auth/v1/.well-known/jwks.json" if supabase_url else "")).strip()
    app.config.update(SQLALCHEMY_DATABASE_URI=uri or "sqlite://",
                      SQLALCHEMY_TRACK_MODIFICATIONS=False,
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
    app.register_blueprint(api)
    @app.get("/")
    def website_home():
        return send_from_directory(WEBSITE_DIR, "index.html")
    @app.get("/admin")
    def admin_home():
        return send_from_directory(WEBSITE_DIR, "admin.html")
    @app.get("/register")
    def register_home():
        return send_from_directory(WEBSITE_DIR, "register.html")
    @app.get("/login")
    def login_home():
        return send_from_directory(WEBSITE_DIR, "index.html")
    @app.get("/reset-password")
    def reset_password_home():
        return send_from_directory(WEBSITE_DIR, "reset-password.html")
    @app.get("/config.js")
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
    return app
