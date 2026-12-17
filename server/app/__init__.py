import os
import re
import time
import requests
from pathlib import Path
from flask import Flask, jsonify, send_from_directory, redirect, make_response, request, Response, stream_with_context
from limits.errors import StorageError
from sqlalchemy.exc import SQLAlchemyError
import jwt
from core.runtime_environment import load_runtime_environment
# Read the repository environment before importing app modules or creating routes.
load_runtime_environment()
from .extensions import db, migrate, limiter
from . import models
from .routes import api, require_admin
from . import cms, question_admin, exam_admin, site_analytics, desktop_catalog, flashcard_admin, admin_notifications, account_deletion, support

WEBSITE_DIR=Path(__file__).resolve().parents[2]/"website"

def desktop_release_url():
    """Accept only direct GitHub release asset URLs."""
    value = (os.getenv("LRNMATH_INSTALLER_URL", "").strip() or
             "https://github.com/TheRunDirol/LrnMath-Online/releases/latest/download/LrnMath-Setup.exe")
    pattern = (r"https://github\.com/[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+/releases/"
               r"(?:download/[A-Za-z0-9_.-]+|latest/download)/[A-Za-z0-9_.-]+\.exe")
    return value if re.fullmatch(pattern, value, re.IGNORECASE) else ""


def public_supabase_key(value):
    if value.startswith("sb_publishable_"):
        return value
    try:
        claims = jwt.decode(value, options={"verify_signature": False})
    except jwt.PyJWTError:
        return ""
    return value if claims.get("role") == "anon" else ""


def create_app(test_config=None):
    app = Flask(__name__, static_folder=str(WEBSITE_DIR/"static"), static_url_path="/static")
    raw_database_url=os.getenv("DATABASE_URL", "").strip()
    uri = raw_database_url
    if uri.startswith(("postgres://", "postgresql://")):
        uri = "postgresql+psycopg://" + uri.partition("://")[2]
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
        engine_options={"pool_pre_ping":True,"pool_size":1,"max_overflow":0,"pool_recycle":1800,
                        "connect_args":{"connect_timeout":5},"hide_parameters":True}
    supabase_url=os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    publishable_key=public_supabase_key((os.getenv("SUPABASE_PUBLISHABLE_KEY") or os.getenv("SUPABASE_ANON_KEY") or "").strip())
    issuer=(os.getenv("SUPABASE_JWT_ISSUER") or (supabase_url+"/auth/v1" if supabase_url else "")).strip()
    jwks_url=(os.getenv("SUPABASE_JWKS_URL") or (supabase_url+"/auth/v1/.well-known/jwks.json" if supabase_url else "")).strip()
    app.config.update(SQLALCHEMY_DATABASE_URI=uri or "sqlite://",
                      MAX_CONTENT_LENGTH=5 * 1024 * 1024,
                      SQLALCHEMY_ENGINE_OPTIONS=engine_options,
                      SQLALCHEMY_TRACK_MODIFICATIONS=False,
                      SECRET_KEY=os.getenv("FLASK_SECRET_KEY") or None,
                      RATELIMIT_STORAGE_URI=limiter_storage_uri or "memory://",
                      RATELIMIT_HEADERS_ENABLED=True,
                      # Convert Redis ACL/network failures into a controlled storage
                      # error. The handler below returns 503; limits are never bypassed.
                      RATELIMIT_STORAGE_OPTIONS={"wrap_exceptions": True}
                          if limiter_storage_uri.lower().startswith(("redis://", "rediss://")) else {},
                      SUPABASE_URL=supabase_url,
                      SUPABASE_PUBLISHABLE_KEY=publishable_key,
                      # Legacy config alias retained for compatibility; only the public key reaches /config.js.
                      SUPABASE_ANON_KEY=publishable_key,
                      SUPABASE_SECRET_KEY=os.getenv("SUPABASE_SECRET_KEY", "").strip(),
                      SUPABASE_QUESTION_BUCKET=os.getenv("SUPABASE_QUESTION_BUCKET", "").strip(),
                      SUPABASE_QUESTION_BUCKET_PUBLIC=os.getenv("SUPABASE_QUESTION_BUCKET_PUBLIC", "false").strip().lower() in {"1", "true", "yes"},
                      SUPABASE_JWT_ISSUER=issuer,
                      SUPABASE_JWKS_URL=jwks_url,
                      RESEND_API_KEY=os.getenv("RESEND_API_KEY", "").strip(),
                      RESEND_FROM_EMAIL=os.getenv("RESEND_FROM_EMAIL", "").strip(),
                      RESEND_FROM_NAME=os.getenv("RESEND_FROM_NAME", "LrnMath").strip(),
                      SUPABASE_AUTH_CONFIGURED=all((supabase_url,publishable_key)),
                      ONLINE_AUTH_CONFIGURED=all((supabase_url,publishable_key,issuer,jwks_url,raw_database_url)))
    if test_config:
        app.config.update(test_config)
    if app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite:"):
        app.config["SQLALCHEMY_ENGINE_OPTIONS"]={k:v for k,v in app.config["SQLALCHEMY_ENGINE_OPTIONS"].items()
            if k not in {"pool_size","max_overflow","pool_timeout","connect_args"}}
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
    @app.get("/auth/desktop")
    @app.get("/auth/desktop-complete")
    @limiter.exempt
    def desktop_oauth_page():
        response = make_response(send_from_directory(WEBSITE_DIR, "desktop-oauth.html"))
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response
    @app.get("/admin")
    @limiter.exempt
    def admin_home():
        return send_from_directory(WEBSITE_DIR, "admin.html")
    @app.get("/cms")
    @limiter.exempt
    def theory_editor():
        # The page is a static shell; CMS data and mutations require admin auth.
        return send_from_directory(WEBSITE_DIR, "cms.html")
    @app.get("/admin/users/<user_id>")
    @limiter.exempt
    def admin_user_home(user_id):
        # This only serves a static shell; all profile data remains behind the
        # bearer-authenticated, server-side admin API.
        return send_from_directory(WEBSITE_DIR, "admin-user.html")
    @app.get("/admin/content")
    @limiter.exempt
    def content_editor():
        return redirect("/admin/questions", code=302)

    @app.get("/catalog/topics")
    @limiter.exempt
    def local_topic_catalog():
        # Website progress labels use the repository's local JSON catalogue;
        # lessons and theory remain local to Desktop and are never fetched here.
        from .question_admin import local_catalog
        return jsonify(items=[{"id":tid,"subject_id":sid,"name":name,"subject":subject}
                             for tid,(sid,subject,name,_,_) in local_catalog().items()])
    assessment_pages = {"questions": "questions-admin.html", "exams": "exams-admin.html", "flashcards": "flashcards-admin.html"}

    @app.get("/admin/questions", defaults={"kind": "questions"})
    @app.get("/admin/exams", defaults={"kind": "exams"})
    @app.get("/admin/flashcards", defaults={"kind": "flashcards"})
    @limiter.exempt
    def assessment_editor(kind):
        template = (WEBSITE_DIR / assessment_pages[kind]).read_text(encoding="utf-8")
        start = '<div id="workspace" hidden>'
        shell, _, protected = template.partition(start)
        _, _, footer = protected.partition("<!-- end admin workspace -->")
        return shell + start + '</div>' + footer

    @app.get("/api/v1/admin/assessment-page/<kind>")
    @require_admin
    def assessment_workspace(kind):
        filename = assessment_pages.get(kind)
        if not filename:
            return jsonify(error="Раздел не найден"), 404
        template = (WEBSITE_DIR / filename).read_text(encoding="utf-8")
        fragment = template.split('<div id="workspace" hidden>', 1)[1].split(
            '</div>\n    <!-- end admin workspace -->', 1)[0]
        from .question_admin import local_catalog
        topics=[{"id":tid,"subject_id":sid,"name":name,"subject":subject}
                for tid,(sid,subject,name,_,_) in local_catalog().items()]
        subjects=sorted({(item["subject_id"],item["subject"]) for item in topics})
        response = make_response(jsonify(html=fragment,items=topics,subjects=subjects))
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.get("/learn")
    @limiter.exempt
    def learn_home():
        return redirect("/dashboard", code=302)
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
    @app.get("/auth/callback")
    @limiter.exempt
    def oauth_callback_home():
        response=make_response(send_from_directory(WEBSITE_DIR, "oauth-callback.html"))
        response.headers["Cache-Control"]="no-store"
        response.headers["Referrer-Policy"]="no-referrer"
        return response
    @app.get("/dashboard")
    @limiter.exempt
    def dashboard_home():
        return send_from_directory(WEBSITE_DIR, "dashboard.html")
    @app.get("/forgot-password")
    @limiter.exempt
    def forgot_password_home():
        return redirect("/login#forgot-password", code=302)
    @app.get("/reset-password")
    @limiter.exempt
    def reset_password_home():
        return send_from_directory(WEBSITE_DIR, "reset-password.html")

    @app.get("/download/desktop")
    @limiter.limit("10 per hour")
    def download_desktop():
        release_url = desktop_release_url()
        if release_url:
            from flask import redirect
            from uuid import UUID, uuid4
            from .models import SiteEvent
            try:
                visitor_id = str(UUID(request.cookies.get("lrnm_visitor", "")))
                new_visitor = False
            except (ValueError, TypeError, AttributeError):
                visitor_id, new_visitor = str(uuid4()), True
            try:
                db.session.add(SiteEvent(event_key=str(uuid4()), event_type="download",
                                         visitor_id=visitor_id, path="/download/desktop"))
                db.session.commit()
            except SQLAlchemyError:
                db.session.rollback()
                app.logger.info("Download analytics unavailable")
            response = redirect(release_url, code=302)
            response.headers["Cache-Control"] = "no-store"
            if new_visitor:
                response.set_cookie("lrnm_visitor", visitor_id, max_age=31536000,
                                    httponly=True, secure=request.is_secure or request.headers.get("X-Forwarded-Proto", "").split(",", 1)[0].strip() == "https",
                                    samesite="Lax", path="/")
            return response
        configured=os.getenv("LRNMATH_INSTALLER_PATH","").strip()
        installer=Path(configured).expanduser() if configured else None
        if not installer or installer.suffix.lower()!=".exe" or not installer.is_file():
            return jsonify(error="Установщик Windows пока не опубликован"),404
        size=installer.stat().st_size
        if size<=0 or size>2_000_000_000:
            return jsonify(error="Файл установщика недоступен"),404
        from uuid import UUID, uuid4
        try:
            visitor_id=str(UUID(request.cookies.get("lrnm_visitor","")))
            new_visitor=False
        except (ValueError,TypeError,AttributeError):
            visitor_id=str(uuid4());new_visitor=True
        def stream_installer():
            from .models import SiteEvent
            with installer.open("rb") as source:
                started=False
                while chunk:=source.read(256*1024):
                    if not started:
                        try:
                            db.session.add(SiteEvent(event_key=str(uuid4()),event_type="download",
                                                     visitor_id=visitor_id,path="/download/desktop"))
                            db.session.commit()
                        except SQLAlchemyError:
                            db.session.rollback()
                            if not app.extensions.get("lrnmath_analytics_schema_warning"):
                                app.logger.info("Download analytics unavailable until its schema migration is deployed")
                                app.extensions["lrnmath_analytics_schema_warning"]=True
                        started=True
                    yield chunk
        response=Response(stream_with_context(stream_installer()),mimetype="application/octet-stream")
        response.headers["Content-Disposition"]='attachment; filename="LrnMath-Setup.exe"'
        response.headers["Content-Length"]=str(size)
        response.headers["Cache-Control"]="private, no-store"
        if new_visitor:
            response.set_cookie("lrnm_visitor",visitor_id,max_age=31536000,httponly=True,
                                secure=request.is_secure or request.headers.get("X-Forwarded-Proto","").split(",",1)[0].strip()=="https",
                                samesite="Lax",path="/")
        return response
    @app.get("/desktop-release")
    @limiter.exempt
    def desktop_release():
        release_url = desktop_release_url()
        if not release_url:
            return jsonify(published_at=None), 200
        cached = app.extensions.get("lrnmath_release_metadata")
        if cached and cached[0] > time.monotonic():
            return jsonify(published_at=cached[1])
        match = re.fullmatch(
            r"https://github\.com/([A-Za-z0-9_-]+)/([A-Za-z0-9_.-]+)/releases/"
            r"(?:download/([A-Za-z0-9_.-]+)|latest/download)/([A-Za-z0-9_.-]+\.exe)",
            release_url, re.IGNORECASE)
        if not match:
            return jsonify(published_at=None), 200
        owner, repo, tag, asset_name = match.groups()
        suffix = f"tags/{tag}" if tag else "latest"
        try:
            result = requests.get(f"https://api.github.com/repos/{owner}/{repo}/releases/{suffix}",
                                  headers={"Accept": "application/vnd.github+json"}, timeout=(2, 4))
            result.raise_for_status()
            release = result.json()
            published = release.get("published_at") if any(
                item.get("name") == asset_name for item in release.get("assets", [])) else None
            if published and not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", published):
                published = None
            app.extensions["lrnmath_release_metadata"] = (time.monotonic() + 900, published)
            return jsonify(published_at=published)
        except (requests.RequestException, ValueError, AttributeError):
            return jsonify(published_at=None), 200
    @app.get("/config.js")
    @limiter.exempt
    def website_config():
        from flask import Response
        import json
        # Only the public project URL and publishable key are exposed to the browser.
        key = public_supabase_key(app.config["SUPABASE_PUBLISHABLE_KEY"])
        installer_path = Path(os.getenv("LRNMATH_INSTALLER_PATH", "")).expanduser() if os.getenv("LRNMATH_INSTALLER_PATH") else None
        payload = {"supabaseUrl": app.config["SUPABASE_URL"],
                   "supabasePublishableKey": key,
                   "authConfigured": bool(key and app.config["SUPABASE_AUTH_CONFIGURED"]),
                   "backendConfigured": bool(key and app.config["ONLINE_AUTH_CONFIGURED"]),
                   "installerAvailable": bool(desktop_release_url() or (installer_path and installer_path.is_file() and installer_path.suffix.lower()==".exe"))}
        return Response("window.LRNMATH_CONFIG=" + json.dumps(payload) + ";", mimetype="application/javascript",
                        headers={"Cache-Control": "no-store"})
    @app.errorhandler(404)
    def not_found(_error):
        return jsonify(error="Ресурс не найден"), 404

    @app.after_request
    def record_page_view(response):
        tracked_pages={"/","/login","/register","/dashboard","/confirm-email","/forgot-password",
                       "/reset-password","/admin","/cms","/admin/questions","/admin/exams","/admin/flashcards"}
        if request.method != "GET" or request.path not in tracked_pages or response.status_code >= 400:
            return response
        from uuid import UUID, uuid4
        from .models import SiteEvent
        try:
            visitor_id=str(UUID(request.cookies.get("lrnm_visitor", "")))
            new_cookie=False
        except (ValueError, TypeError, AttributeError):
            visitor_id=str(uuid4());new_cookie=True
        try:
            db.session.add(SiteEvent(event_key=str(uuid4()),event_type="page_view",visitor_id=visitor_id,path=request.path))
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            if not app.extensions.get("lrnmath_analytics_schema_warning"):
                app.logger.info("Website analytics unavailable until its schema migration is deployed")
                app.extensions["lrnmath_analytics_schema_warning"]=True
        if new_cookie:
            response.set_cookie("lrnm_visitor",visitor_id,max_age=31536000,httponly=True,
                                secure=request.is_secure or request.headers.get("X-Forwarded-Proto","").split(",",1)[0].strip()=="https",
                                samesite="Lax",path="/")
        return response
    @app.errorhandler(500)
    def internal_error(_error):
        db.session.rollback()
        return jsonify(error="Внутренняя ошибка сервера"), 500
    @app.errorhandler(SQLAlchemyError)
    def database_error(error):
        db.session.rollback()
        original = getattr(error, "orig", None)
        sqlstate = getattr(original, "sqlstate", None)
        diagnostic = getattr(original, "diag", None)
        failed_table = getattr(diagnostic, "table_name", None)
        failed_column = getattr(diagnostic, "column_name", None)
        schema_missing = sqlstate in {"42P01", "42703"}
        message = ("Схема базы данных требует обновления. Проверьте миграции окружения."
                   if schema_missing else "База данных временно недоступна. Повторите попытку позже.")
        # Schema identifiers are useful for diagnosis; never log SQL, values,
        # credentials, or tokens from the failed request.
        app.logger.warning("Database request failed (type=%s sqlstate=%s table=%s column=%s endpoint=%s)",
                           type(error).__name__, sqlstate, failed_table or "unknown",
                           failed_column or "unknown", request.endpoint or "unknown")
        return jsonify(error=message, code="database_schema_outdated" if schema_missing else "database_unavailable"), 503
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
    @app.errorhandler(429)
    def too_many_requests(error):
        response=jsonify(error="Слишком много попыток. Подождите и повторите действие.",code="rate_limited")
        response.status_code=429
        retry=error.get_response().headers.get("Retry-After") if hasattr(error,"get_response") else None
        if retry:response.headers["Retry-After"]=retry
        return response
    import click
    @app.cli.command("check-rate-limit-storage")
    def check_rate_limit_storage_command():
        """Safely inspect Redis/Lua ACL needed by Flask-Limiter (no key writes)."""
        import hashlib
        from urllib.parse import urlsplit

        storage = limiter.storage
        scheme = urlsplit(str(app.config.get("RATELIMIT_STORAGE_URI", ""))).scheme or "unknown"
        click.echo(f"backend={type(storage).__name__} scheme={scheme}")
        connection_factory = getattr(storage, "get_connection", None)
        if not callable(connection_factory):
            click.echo("redis_connection=unsupported")
            raise click.exceptions.Exit(1)

        try:
            client = connection_factory()
        except Exception as error:
            click.echo(f"redis_connection=failed exception={type(error).__name__}")
            raise click.exceptions.Exit(1)

        checks = {}

        def check(name, operation):
            try:
                checks[name] = bool(operation())
                click.echo(f"{name}={'ok' if checks[name] else 'denied'}")
            except Exception as error:
                checks[name] = False
                click.echo(f"{name}=failed exception={type(error).__name__}")

        check("ping", client.ping)
        # These probes execute only `return 1`; they neither read nor write keys.
        script = "return 1"
        check("eval", lambda: client.eval(script, 0) == 1)
        script_sha = hashlib.sha1(script.encode("utf-8")).hexdigest()
        check("evalsha", lambda: client.evalsha(script_sha, 0) == 1)

        # Redis 7+ can check the script's command ACL without executing commands.
        # This matches the commands in the current fixed-window counter script.
        acl_probe = (
            "return {"
            "redis.acl_check_cmd('INCRBY', 'lrnmath:acl-check-probe', 1),"
            "redis.acl_check_cmd('EXPIRE', 'lrnmath:acl-check-probe', 1)"
            "}"
        )
        acl_result = None
        acl_check_supported = False
        if checks.get("eval"):
            try:
                acl_result = client.eval(acl_probe, 0)
                acl_check_supported = True
            except Exception as error:
                click.echo(f"script_command_acl=unknown exception={type(error).__name__}")
        else:
            click.echo("script_command_acl=unknown (EVAL unavailable)")
        if acl_result is not None:
            if isinstance(acl_result, (list, tuple)) and len(acl_result) == 2:
                allowed = [bool(value) for value in acl_result]
                checks["incrby_in_script"], checks["expire_in_script"] = allowed
                click.echo(f"incrby_in_script={'ok' if allowed[0] else 'denied'}")
                click.echo(f"expire_in_script={'ok' if allowed[1] else 'denied'}")
            else:
                click.echo("script_command_acl=unknown (unsupported response)")

        core_checks = ("ping", "eval", "evalsha")
        if not all(checks.get(name) for name in core_checks):
            readiness = "no"
        elif not acl_check_supported or "incrby_in_script" not in checks or "expire_in_script" not in checks:
            readiness = "unknown"
        else:
            readiness = "yes" if checks["incrby_in_script"] and checks["expire_in_script"] else "no"
        click.echo(f"limiter_ready={readiness}")
        if readiness != "yes":
            raise click.exceptions.Exit(1)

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
