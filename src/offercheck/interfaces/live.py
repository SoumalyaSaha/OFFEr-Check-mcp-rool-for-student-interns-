"""STEP I: live link between the MCP server and the web UI.

A tiny in-memory store plus a share link. No disk, no accounts, no LLM. The
MCP process lazily starts the same FastAPI app on 127.0.0.1 only; a separate
``WEB_BASE_URL`` enables client-side share links that store nothing server-side.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import re
import socket
import threading
import time
import zlib
from collections import deque
from dataclasses import dataclass
from typing import Any

__all__ = [
    "PUBLIC_KEYS",
    "STORE_MAX",
    "TTL_SECONDS",
    "add_report",
    "get_report",
    "recent_reports",
    "clear",
    "to_public_report",
    "make_share_url",
    "decode_share",
    "ensure_live_server",
    "live_base_url",
    "stop_live_server",
    "subscribe",
    "unsubscribe",
]

PUBLIC_KEYS = (
    "trust_score",
    "verdict",
    "conclusion",
    "votes",
    "tally",
    "flags",
    "passed_checks",
    "unverified_checks",
    "sources_checked",
    "verify_links",
    "disclaimer",
    "facts_used",
    "xray_report",
    "summary",
    "text_meter",
)

STORE_MAX = 20
TTL_SECONDS = 1800

_ID_LIKE = re.compile(r"(?:\d[\s-]*){9,}")
_BANNED_FACT_KEYS = {"aadhaar", "aadhar", "pan", "passport", "card", "account", "cvv", "otp", "pin"}


def _banned_key(key: str) -> bool:
    return bool(set(re.split(r"[^a-z0-9]+", key.lower())) & _BANNED_FACT_KEYS)


def _email_domain(value: str) -> str | None:
    match = re.search(r"@([\w-]+(?:\.[\w-]+)+)", value or "")
    return match.group(1).lower() if match else None


def _scrub(value: Any) -> Any:
    if isinstance(value, str):
        return _ID_LIKE.sub("[redacted]", value)
    if isinstance(value, list):
        return [_scrub(item) for item in value]
    if isinstance(value, dict):
        return {key: _scrub(item) for key, item in value.items()}
    return value


def to_public_report(report: dict) -> dict:
    """Scrubbed subset: no raw offer text, no full email, no ID-like numbers."""
    public = {key: _scrub(report[key]) for key in PUBLIC_KEYS if key in report}
    facts = {k: v for k, v in (public.get("facts_used") or {}).items() if not _banned_key(k)}
    email = facts.pop("sender_email", None)
    facts.pop("raw_text", None)
    facts.pop("text", None)
    if email:
        domain = _email_domain(str(email))
        facts["sender_domain"] = domain
        facts["sender_email_domain_only"] = domain
    public["facts_used"] = _scrub(facts)
    return public


@dataclass
class _Entry:
    id: str
    public: dict
    created_at: float


_lock = threading.Lock()
_store: deque[_Entry] = deque(maxlen=STORE_MAX)
_counter = [0]

# SSE subscribers: list of (loop, queue)
_subscribers: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = []


def _prune(now: float | None = None) -> None:
    now = time.monotonic() if now is None else now
    with _lock:
        kept = [e for e in _store if now - e.created_at <= TTL_SECONDS]
        _store.clear()
        _store.extend(kept)


def add_report(report: dict) -> str:
    """Store a scrubbed report and broadcast it. Returns the report id."""
    _prune()
    public = to_public_report(report)
    with _lock:
        _counter[0] += 1
        report_id = f"r{_counter[0]:06d}"
        _store.append(_Entry(report_id, public, time.monotonic()))
        targets = list(_subscribers)

    message = json.dumps({"id": report_id, "report": public})
    for loop, queue in targets:
        try:
            loop.call_soon_threadsafe(queue.put_nowait, message)
        except Exception:
            continue
    return report_id


def get_report(report_id: str) -> dict | None:
    _prune()
    with _lock:
        for entry in _store:
            if entry.id == report_id:
                return entry.public
    return None


def recent_reports() -> list[dict]:
    _prune()
    with _lock:
        return [{"id": e.id, "report": e.public} for e in list(_store)]


def clear() -> None:
    with _lock:
        _store.clear()


def subscribe() -> asyncio.Queue:
    queue: asyncio.Queue = asyncio.Queue()
    loop = asyncio.get_running_loop()
    with _lock:
        _subscribers.append((loop, queue))
    return queue


def unsubscribe(queue: asyncio.Queue) -> None:
    with _lock:
        _subscribers[:] = [(loop, q) for (loop, q) in _subscribers if q is not queue]


def make_share_url(web_base_url: str, public: dict) -> str:
    raw = json.dumps(public, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    token = base64.urlsafe_b64encode(zlib.compress(raw)).rstrip(b"=").decode("ascii")
    return web_base_url.rstrip("/") + "/#r=" + token


def decode_share(token: str) -> dict:
    token = token.strip().rstrip("=")
    token += "=" * (-len(token) % 4)
    raw = zlib.decompress(base64.urlsafe_b64decode(token.encode("ascii")))
    return json.loads(raw.decode("utf-8"))


# ---- lazy local web server -------------------------------------------------

@dataclass
class _LiveServer:
    base_url: str
    port: int
    thread: threading.Thread
    server: Any
    started: bool = False


_live: _LiveServer | None = None


def live_base_url() -> str | None:
    return _live.base_url if _live and _live.started else None


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def ensure_live_server() -> str | None:
    """Lazily start FastAPI on 127.0.0.1 only. Returns base URL or None."""
    global _live
    if _live and _live.started:
        return _live.base_url

    try:
        import uvicorn

        from .web_app import app

        port_env = os.environ.get("OFFERCHECK_PORT")
        port = int(port_env) if port_env else _free_port()

        config = uvicorn.Config(
            app, host="127.0.0.1", port=port, log_level="warning", lifespan="off"
        )
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()

        deadline = time.time() + 5.0
        while time.time() < deadline and not server.started:
            time.sleep(0.02)

        _live = _LiveServer(
            base_url=f"http://127.0.0.1:{port}",
            port=port,
            thread=thread,
            server=server,
            started=bool(server.started),
        )
        return _live.base_url if _live.started else None
    except Exception:
        _live = None
        return None


def stop_live_server() -> None:
    global _live
    if _live and _live.server is not None:
        try:
            _live.server.should_exit = True
        except Exception:
            pass
    _live = None
