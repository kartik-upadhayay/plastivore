"""Server-sent events. `write(); flush()`, and nothing else.

No framework, no async, no event loop. With threads, a long-running handler is
simply fine, which is the whole reason the HTTP layer is the standard library
(D-009).

SSE rather than WebSockets because the stream is one-way -- server to browser
-- and because a browser reconnects to an SSE stream by itself, sending
`Last-Event-ID` so the server can replay. That reconnect behaviour is free
here and would have to be written by hand over WebSockets.
"""

from __future__ import annotations

import json
from typing import Any

#: Sent periodically so proxies and browsers do not time the stream out. A
#: comment line is valid SSE and is ignored by the client.
KEEPALIVE = b": keep-alive\n\n"

#: Tells the browser how long to wait before reconnecting, in milliseconds.
RETRY_MS = 2000


def format_event(event_id: int, event: str, data: dict[str, Any]) -> bytes:
    """One SSE frame.

    `data` is JSON on a single line: a raw newline inside a `data:` field
    would silently split the frame, which is the classic way to lose events.
    """
    payload = json.dumps(data, separators=(",", ":"), default=str)
    return (
        f"id: {event_id}\nevent: {event}\ndata: {payload}\n\n"
    ).encode("utf-8")


def format_retry(ms: int = RETRY_MS) -> bytes:
    return f"retry: {ms}\n\n".encode("utf-8")


def parse_last_event_id(value: str | None) -> int:
    """`Last-Event-ID` header, or 0 if absent or malformed.

    Malformed means start from the beginning rather than erroring: a client
    reconnecting with a bad header should still get the stream.
    """
    if not value:
        return 0
    try:
        return max(0, int(value.strip()))
    except (TypeError, ValueError):
        return 0
