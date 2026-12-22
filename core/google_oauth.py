"""Desktop Supabase OAuth with a single-use localhost PKCE callback."""
import base64
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import secrets
import time
from urllib.parse import parse_qs, urlencode, urlsplit


CALLBACK_HOST = "127.0.0.1"
CALLBACK_PORT = 8765
CALLBACK_PATH = "/auth/callback"
TIMEOUT_SECONDS = 180


def callback_page(success, website_url):
    from html import escape
    target = urlsplit(website_url)
    home = escape(website_url if target.scheme == "https" and target.hostname else "https://lrn-math-ai-online.vercel.app", quote=True)
    title = "Вход завершён" if success else "Не удалось завершить вход"
    description = ("Вернитесь в приложение LrnMath. Эту вкладку можно закрыть." if success
                   else "Вернитесь в LrnMath и повторите вход.")
    return f"""<!doctype html><html lang="ru"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1"><title>LrnMath · {title}</title>
    <style>
    *{{box-sizing:border-box}}body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#071421;
    color:#eaf5ff;font:16px/1.6 'Segoe UI',sans-serif}}main{{width:min(440px,92vw);padding:32px;
    border:1px solid #214761;border-radius:22px;background:#0c2235;box-shadow:0 20px 60px #0006}}
    .brand{{display:flex;align-items:center;gap:10px;font-size:23px;font-weight:700;color:#39d9ee}}
    .mark{{display:grid;place-items:center;width:38px;height:38px;border-radius:10px;background:#078cff;color:white}}
    p{{color:#b0c8da}}a{{color:#39d9ee}}h1{{font-size:25px;margin:25px 0 0}}
    </style></head><body><main><div class="brand"><span class="mark">M</span>LrnMath</div>
    <h1>{title}</h1><p>{description}</p><a href="{home}">Открыть сайт LrnMath</a></main>
    <script>history.replaceState(null, "", location.pathname);</script></body></html>""".encode("utf-8")


class OAuthCancelled(Exception):
    pass


class OAuthTimeout(Exception):
    pass


def google_sign_in(client, open_browser, cancelled):
    """Bind before opening the browser; accept only this attempt's callback."""
    if not client.auth_configured:
        raise RuntimeError("Вход через Google пока не настроен.")
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).decode("ascii").rstrip("=")
    attempt = secrets.token_urlsafe(24)
    callback = f"{client.website_url.rstrip('/')}/auth/desktop?attempt={attempt}"
    params = urlencode({"provider": "google", "redirect_to": callback,
                        "code_challenge": challenge, "code_challenge_method": "s256"})
    auth_url = f"{client.supabase_url}/auth/v1/authorize?{params}"
    received = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_GET(self):
            parsed = urlsplit(self.path)
            query = parse_qs(parsed.query)
            valid = (parsed.path == CALLBACK_PATH
                     and self.headers.get("Host") == f"{CALLBACK_HOST}:{CALLBACK_PORT}"
                     and query.get("attempt") == [attempt]
                     and not cancelled.is_set() and not received)
            if not valid:
                self.send_error(400)
                return
            if query.get("error"):
                received["error"] = "Вход через Google отменён или отклонён. Попробуйте ещё раз."
            elif len(query.get("code", [])) == 1 and query["code"][0]:
                try:
                    received["result"] = client.sign_in_with_oauth_code(query["code"][0], verifier)
                except Exception as error:
                    if not getattr(error, "oauth_stage", None):
                        error.oauth_stage = "code_exchange"
                    received["exception"] = error
            else:
                self.send_error(400)
                return
            destination = client.website_url.rstrip("/") + "/auth/desktop-complete"
            if "result" not in received:
                destination += "?status=failed"
            self.send_response(303)
            self.send_header("Location", destination)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Length", "0")
            self.end_headers()

    class LoopbackServer(HTTPServer):
        def get_request(self):
            connection, address = super().get_request()
            connection.settimeout(2)
            return connection, address

    try:
        server = LoopbackServer((CALLBACK_HOST, CALLBACK_PORT), Handler)
    except OSError as error:
        raise RuntimeError("Локальный порт входа занят. Закройте другой экземпляр LrnMath и повторите попытку.") from error
    server.timeout = 0.25
    try:
        open_browser(auth_url)
        deadline = time.monotonic() + TIMEOUT_SECONDS
        while not received and not cancelled.is_set() and time.monotonic() < deadline:
            server.handle_request()
        if cancelled.is_set():
            raise OAuthCancelled()
        if not received:
            raise OAuthTimeout()
        if received.get("error"):
            raise RuntimeError(received["error"])
        if received.get("exception"):
            raise received["exception"]
        result = received["result"]
        if cancelled.is_set():
            client._clear_session()
            raise OAuthCancelled()
        return result
    finally:
        server.server_close()
