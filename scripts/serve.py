"""Serve the Vyapaar AI static website with safe SPA page fallback."""
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
import os
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent / "public"
PAGE_ROUTES = {"/", "/sales", "/inventory", "/collections", "/advisor", "/pricing", "/growth", "/suppliers", "/merchant-box", "/settings", "/help"}

class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def do_GET(self):
        path = urlsplit(self.path).path.rstrip("/") or "/"
        if path == "/health":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"status":"ok"}')
            return
        if path in PAGE_ROUTES:
            self.path = "/index.html"
        super().do_GET()

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "3000"))
    print(f"Vyapaar AI serving on 0.0.0.0:{port}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
