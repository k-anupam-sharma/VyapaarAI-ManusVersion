"""Serve the Vyapaar static UI and its private same-origin calling API."""
from http.cookies import SimpleCookie
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
import json
import os
from urllib.parse import parse_qs, unquote, urlsplit

import call_backend

ROOT = (Path(__file__).resolve().parent.parent / "public").resolve()
PAGE_ROUTES = {"/", "/sales", "/inventory", "/collections", "/advisor", "/pricing", "/growth", "/suppliers", "/merchant-box", "/settings", "/help"}
API_PREFIX = "/api/"
SESSION_COOKIE = "webdev_app_session"
OAUTH_STATE_COOKIE = "vyapaar_oauth_state"


def safe_public_path(path: str, root: Path = ROOT) -> Path | None:
    """Return a resolved file path only when it remains inside the public root."""
    try:
        parsed = urlsplit(path)
        decoded = unquote(parsed.path, errors="strict")
        if "\x00" in decoded or "\\" in decoded:
            return None
        parts = decoded.split("/")
        if any(part in ("..", ".") for part in parts) or any(part.startswith(".") for part in parts if part):
            return None
        candidate = root.joinpath(*(part for part in parts if part))
        resolved_root = root.resolve()
        resolved = candidate.resolve(strict=False)
        if os.path.commonpath((str(resolved_root), str(resolved))) != str(resolved_root):
            return None
        return resolved
    except (OSError, ValueError, UnicodeError):
        return None


class Handler(SimpleHTTPRequestHandler):
    server_version = "VyapaarStatic"
    sys_version = ""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def log_message(self, format, *args):
        # In particular, never log self.path/requestline (OAuth callback carries code/state).
        import sys
        print("HTTP request handled", file=sys.stderr)

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        super().end_headers()

    def translate_path(self, path):
        resolved = safe_public_path(path)
        return str(resolved if resolved is not None else ROOT / "__invalid_public_path__")

    def send_head(self):
        # Static directory listing is disabled. SPA routes are handled explicitly in do_GET.
        path = Path(self.translate_path(self.path))
        if not path.is_file():
            self.send_error(404, "Not found")
            return None
        try:
            file = path.open("rb")
        except OSError:
            self.send_error(404, "Not found")
            return None
        fs = os.fstat(file.fileno())
        content_type = self.guess_type(str(path))
        self.send_response(200)
        self.send_header("Content-type", content_type)
        self.send_header("Content-Length", str(fs.st_size))
        self.send_header("Last-Modified", self.date_time_string(fs.st_mtime))
        self.end_headers()
        return file

    def _json(self, status, payload, extra_headers=()):
        raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store, private")
        self.send_header("Pragma", "no-cache")
        for name, value in extra_headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(raw)

    def _read_json_body(self):
        content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            raise call_backend.ApiError(415, "Content-Type must be application/json.")
        if self.headers.get("Transfer-Encoding"):
            raise call_backend.ApiError(400, "Transfer-encoded request bodies are not supported.")
        raw_length = self.headers.get("Content-Length")
        if raw_length is None or not raw_length.isdecimal():
            raise call_backend.ApiError(411, "Content-Length is required.")
        length = int(raw_length)
        if length > call_backend.MAX_BODY:
            raise call_backend.ApiError(413, "Request body is too large.")
        if length == 0:
            raise call_backend.ApiError(400, "Request body is required.")
        body = self.rfile.read(length)
        if len(body) != length:
            raise call_backend.ApiError(400, "Request body is incomplete.")
        return body

    def _cookie(self, name):
        try:
            cookies = SimpleCookie()
            cookies.load(self.headers.get("Cookie", ""))
            morsel = cookies.get(name)
            return morsel.value if morsel else None
        except Exception:
            return None

    def _api_error(self, exc):
        if isinstance(exc, call_backend.ApiError):
            self._json(exc.status, {"error": exc.message})
        else:
            self._json(500, {"error": "The request could not be completed."})

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/health":
            self._json(200, {"status": "ok"})
            return
        if path == "/api/calls/session":
            self._json(200, call_backend.session_info(self._cookie(SESSION_COOKIE)))
            return
        if path.startswith("/api/calls/"):
            execution_id = path[len("/api/calls/"):]
            if "/" in execution_id:
                self._json(404, {"error": "Call execution was not found."})
                return
            try:
                self._json(200, call_backend.get_call_status(self._cookie(SESSION_COOKIE), execution_id))
            except Exception as exc:
                self._api_error(exc)
            return
        if path == "/api/oauth/callback":
            self._oauth_callback()
            return
        if path.startswith(API_PREFIX):
            self._json(404, {"error": "Not found."})
            return
        normalized = path.rstrip("/") or "/"
        if normalized in PAGE_ROUTES:
            self.path = "/index.html"
        super().do_GET()

    def do_HEAD(self):
        path = urlsplit(self.path).path
        if path.startswith(API_PREFIX):
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.send_header("Cache-Control", "no-store, private")
            self.end_headers()
            return
        if path == "/health":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", "15")
            self.send_header("Cache-Control", "no-store, private")
            self.end_headers()
            return
        normalized = path.rstrip("/") or "/"
        if normalized in PAGE_ROUTES:
            self.path = "/index.html"
        super().do_HEAD()

    def do_POST(self):
        path = urlsplit(self.path).path
        if not path.startswith(API_PREFIX):
            self._json(404, {"error": "Not found."})
            return
        try:
            body = self._read_json_body()
            value = call_backend._strict_body(body)
            if path == "/api/calls":
                result = call_backend.start_call(self._cookie(SESSION_COOKIE), self.headers.get("X-Vyapaar-CSRF"), body)
                self._json(200, result)
                return
            if path == "/api/oauth/start":
                if set(value) != {"origin"} or not isinstance(value.get("origin"), str):
                    raise call_backend.ApiError(400, "Request body must contain only the browser origin.")
                result = call_backend.oauth_start(value["origin"], self.headers.get("Host", ""), self.headers.get("Origin"))
                cookie = self._cookie_header(OAUTH_STATE_COOKIE, result["stateCookie"], "/api/oauth/callback", 600, result["secure"], result["localHttp"])
                self._json(200, {"url": result["url"]}, (("Set-Cookie", cookie),))
                return
            self._json(404, {"error": "Not found."})
        except Exception as exc:
            self._api_error(exc)

    def _cookie_header(self, name, value, path, max_age, secure, local_http=False):
        parts = [f"{name}={value}", f"Path={path}", "HttpOnly", "SameSite=Lax" if local_http else "SameSite=None", f"Max-Age={max_age}"]
        if secure:
            parts.append("Secure")
        return "; ".join(parts)

    def _oauth_callback(self):
        query = parse_qs(urlsplit(self.path).query, keep_blank_values=True, strict_parsing=False)
        code_values = query.get("code", [])
        state_values = query.get("state", [])
        code = code_values[0] if len(code_values) == 1 else None
        state = state_values[0] if len(state_values) == 1 else None
        state_cookie = self._cookie(OAUTH_STATE_COOKIE)
        try:
            token, secure = call_backend.oauth_callback(code, state, state_cookie)
            session_cookie = self._cookie_header(SESSION_COOKIE, token, "/", 12 * 3600, secure, not secure)
            clear_state = self._cookie_header(OAUTH_STATE_COOKIE, "", "/api/oauth/callback", 0, secure, not secure)
            self.send_response(303)
            self.send_header("Location", "/settings")
            self.send_header("Cache-Control", "no-store, private")
            self.send_header("Pragma", "no-cache")
            self.send_header("Set-Cookie", session_cookie)
            self.send_header("Set-Cookie", clear_state)
            self.send_header("Content-Length", "0")
            self.end_headers()
        except Exception as exc:
            clear_state = self._cookie_header(OAUTH_STATE_COOKIE, "", "/api/oauth/callback", 0, False, True)
            if isinstance(exc, call_backend.ApiError):
                self._json(exc.status, {"error": exc.message}, (("Set-Cookie", clear_state),))
            else:
                self._json(500, {"error": "Sign-in could not be completed."}, (("Set-Cookie", clear_state),))

    def do_OPTIONS(self):
        # No CORS preflight support: the API is same-origin only.
        self._json(405, {"error": "Method not allowed."})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "3000"))
    print(f"Vyapaar AI serving on 0.0.0.0:{port}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
