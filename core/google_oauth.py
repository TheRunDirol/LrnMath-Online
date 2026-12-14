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
    callback = f"http://{CALLBACK_HOST}:{CALLBACK_PORT}{CALLBACK_PATH}?attempt={attempt}"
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
                received["code"] = query["code"][0]
            else:
                self.send_error(400)
                return
            body = "<html><meta charset='utf-8'><body>Вернитесь в LrnMath. Это окно можно закрыть.</body></html>".encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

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
        result = client.sign_in_with_oauth_code(received["code"], verifier)
        if cancelled.is_set():
            client._clear_session()
            raise OAuthCancelled()
        return result
    finally:
        server.server_close()
