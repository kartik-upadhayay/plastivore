"""`ThreadingHTTPServer` and the request handler.

One thread per request, so a blocking 7-second GPU scan in a handler is simply
fine and an SSE stream is `write(); flush()`.
"""

from __future__ import annotations

import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from plastivore.api import sse
from plastivore.api.routes import Router
from plastivore.api.state import AppState
from plastivore.config import PATHS, SERVER

MAX_BODY = 8 * 1024 * 1024  # 8 MiB; a pasted sequence is never near this

STATIC_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".woff2": "font/woff2",
    ".png": "image/png",
    ".txt": "text/plain; charset=utf-8",
    ".md": "text/plain; charset=utf-8",
    ".pdb": "chemical/x-pdb",
}

PLACEHOLDER = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>PLASTIVORE</title>
<style>
 body{font:15px/1.6 "Segoe UI",system-ui,sans-serif;color:#14201c;
      background:#fff;margin:0;padding:48px;max-width:760px}
 h1{font-size:22px;letter-spacing:.14em;font-weight:600;margin:0 0 4px}
 .sub{color:#4a5b55;margin:0 0 32px}
 code{font-family:ui-monospace,Consolas,monospace;background:#e6f2ee;
      padding:1px 5px;border-radius:2px}
 li{margin:3px 0}
 .note{border-left:3px solid #bcd9d0;padding:10px 16px;background:#e6f2ee;
       margin:28px 0}
</style></head><body>
<h1>PLASTIVORE</h1>
<p class="sub">AI enzyme design for the textile waste that cannot be recycled
&nbsp;&middot;&nbsp; Team Argus</p>
<div class="note"><strong>The interface is Phase 6 and is not built yet.</strong>
The API below is live and serving real computed results.</div>
<p>Read-only:</p>
<ul>
<li><code>GET /api/health</code></li>
<li><code>GET /api/scaffolds</code> &middot; <code>/api/scaffolds/ispetase_wt</code></li>
<li><code>GET /api/benchmark</code> &mdash; hash and freeze proof</li>
<li><code>GET /api/gate</code> &middot; <code>GET /api/lca/params</code></li>
<li><code>GET /api/provenance</code></li>
</ul>
<p>Computational:</p>
<ul>
<li><code>POST /api/gate/run</code> &mdash; mints a token on PASS</li>
<li><code>POST /api/design</code> &mdash; <strong>409 without a valid token</strong></li>
<li><code>POST /api/sequence/ingest</code> &mdash; 202 + job, then SSE</li>
<li><code>POST /api/recompute</code> &middot; <code>POST /api/provenance/verify</code></li>
<li><code>GET /api/jobs/{id}/events</code> &mdash; SSE progress</li>
</ul>
</body></html>
"""


class Handler(BaseHTTPRequestHandler):
    server_version = "plastivore"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    router: Router  # injected on the server instance

    # Quieter, and timestamped the way the rest of the app logs.
    def log_message(self, fmt: str, *args: Any) -> None:
        print(f"  {self.address_string()} {fmt % args}", flush=True)

    # ------------------------------------------------------------------

    def do_GET(self) -> None:  # noqa: N802
        self._handle("GET")

    def do_POST(self) -> None:  # noqa: N802
        self._handle("POST")

    def _handle(self, method: str) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path).rstrip("/") or "/"

        if method == "GET" and not path.startswith("/api/"):
            self._serve_static(path)
            return

        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            self._send(413, b'{"error":"request body too large"}')
            return
        body = self.rfile.read(length) if length else b""

        router: Router = self.server.router  # type: ignore[attr-defined]
        resp = router.dispatch(method, path, body, dict(self.headers))

        if resp.sse_job is not None:
            self._stream(resp.sse_job)
            return

        self._send(
            resp.status,
            resp.body,
            content_type=resp.content_type,
            extra=resp.headers,
        )

    # ------------------------------------------------------------------

    def _send(
        self,
        status: int,
        body: bytes,
        *,
        content_type: str = "application/json; charset=utf-8",
        extra: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _serve_static(self, path: str) -> None:
        web = PATHS.web
        if path == "/":
            index = web / "index.html"
            if index.exists():
                self._send(200, index.read_bytes(), content_type=STATIC_TYPES[".html"])
            else:
                self._send(
                    200, PLACEHOLDER.encode("utf-8"),
                    content_type=STATIC_TYPES[".html"],
                )
            return

        rel = path.lstrip("/")
        target = (web / rel).resolve()
        try:
            # Directory traversal guard: the resolved path must stay inside web/.
            target.relative_to(web.resolve())
        except ValueError:
            self._send(403, b'{"error":"path outside the web root"}')
            return
        if not target.is_file():
            self._send(404, b'{"error":"not found"}')
            return
        self._send(
            200,
            target.read_bytes(),
            content_type=STATIC_TYPES.get(target.suffix, "application/octet-stream"),
        )

    # ------------------------------------------------------------------

    def _stream(self, job: Any) -> None:
        """SSE: write, flush, repeat. No framework, no event loop."""
        last_id = sse.parse_last_event_id(self.headers.get("Last-Event-ID"))

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()

        try:
            self.wfile.write(sse.format_retry())
            self.wfile.flush()

            # Replay anything the client missed, then follow live.
            for ev in job.events_since(last_id):
                self.wfile.write(sse.format_event(ev.id, ev.event, ev.data))
                last_id = ev.id
            self.wfile.flush()

            deadline = time.monotonic() + 600.0
            while time.monotonic() < deadline:
                pending = job.wait_for_event(last_id, timeout=10.0)
                if pending:
                    for ev in pending:
                        self.wfile.write(sse.format_event(ev.id, ev.event, ev.data))
                        last_id = ev.id
                else:
                    self.wfile.write(sse.KEEPALIVE)
                self.wfile.flush()
                if job.finished and not job.events_since(last_id):
                    self.wfile.write(
                        sse.format_event(last_id + 1, "close", job.as_dict())
                    )
                    self.wfile.flush()
                    return
        except (BrokenPipeError, ConnectionResetError):
            # The browser went away. Normal; the ring buffer lets it resume.
            return


class Server(ThreadingHTTPServer):
    """`allow_reuse_address` is DELIBERATELY off.

    On Windows SO_REUSEADDR lets a second process bind a port that is already
    bound, and the OS keeps delivering connections to the FIRST listener. The
    second server then starts cleanly, prints "Listening on ...", and serves
    nothing - which at the venue means starting `run.ps1` twice, talking to a
    stale process, and having no way to tell.

    This cost real time once already: with a server left running on the default
    port, the test suite's own server bound the same port and its requests were
    answered by the other process.
    """

    allow_reuse_address = False


def make_server(state: AppState, *, host: str | None = None, port: int | None = None):
    # `port or SERVER.port` turned an explicit request for an EPHEMERAL port
    # (0) into the default port, because `0 or 8765` is 8765. Ephemeral ports
    # are how the tests avoid colliding with a running demo.
    server = Server(
        (SERVER.host if host is None else host,
         SERVER.port if port is None else port),
        Handler,
    )
    server.daemon_threads = True
    server.router = Router(state)  # type: ignore[attr-defined]
    server.state = state  # type: ignore[attr-defined]
    return server
