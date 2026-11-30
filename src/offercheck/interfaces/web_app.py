"""Web front door: FastAPI, one HTML page, no accounts and no storage.

Every request is handled in memory. Bodies are never written to disk or logged;
the only rate-limit state is an in-memory timestamp counter per IP.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from ..core import analyze as core_analyze
from ..core.env import load_dotenv
from ..core.extraction import extract_facts
from . import live

load_dotenv()

__all__ = ["app", "reset_rate_limits", "RATE_LIMIT", "WINDOW_SECONDS"]

RATE_LIMIT = 30
WINDOW_SECONDS = 3600
_HITS: dict[str, deque[float]] = defaultdict(deque)

app = FastAPI(title="OfferCheck", docs_url=None, redoc_url=None)


class ExtractRequest(BaseModel):
    text: str = ""
    overrides: dict = Field(default_factory=dict)


class AnalyzeRequest(BaseModel):
    text: str | None = None
    facts: dict | None = None
    search_results: list[dict] | None = None


def reset_rate_limits() -> None:
    """Test helper: clear all in-memory counters."""
    _HITS.clear()


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return (request.client.host if request.client else "unknown")[:64]


def _allowed(ip: str) -> bool:
    now = time.monotonic()
    bucket = _HITS[ip]
    while bucket and bucket[0] <= now - WINDOW_SECONDS:
        bucket.popleft()
    if len(bucket) >= RATE_LIMIT:
        return False
    bucket.append(now)
    return True


@app.get("/")
def index() -> FileResponse:
    page = Path(__file__).resolve().parent / "static" / "index.html"
    return FileResponse(page, media_type="text/html")


def _page() -> FileResponse:
    page = Path(__file__).resolve().parent / "static" / "index.html"
    return FileResponse(page, media_type="text/html")


@app.get("/live")
def live_page() -> FileResponse:
    return _page()


@app.get("/report/{report_id}")
def report_page(report_id: str) -> FileResponse:
    return _page()


@app.get("/api/report/{report_id}")
def report_json(report_id: str) -> JSONResponse:
    public = live.get_report(report_id)
    if public is None:
        return JSONResponse(status_code=404, content={"detail": "No such report, or it expired."})
    return JSONResponse(content=public)


@app.get("/events")
async def events(request: Request) -> StreamingResponse:
    queue = live.subscribe()

    async def stream():
        for item in live.recent_reports():
            yield f"event: report\ndata: {json.dumps(item)}\n\n"
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    message = await asyncio.wait_for(queue.get(), timeout=1.0)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                yield f"event: report\ndata: {message}\n\n"
        finally:
            live.unsubscribe(queue)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/health")
def health() -> dict:
    return {"ok": True, "server": "offercheck-web"}


@app.post("/extract")
def extract(payload: ExtractRequest) -> dict:
    """Return editable facts. No analysis runs yet, nothing is saved."""
    facts = extract_facts(payload.text, payload.overrides)
    return {
        "facts": facts.to_dict(),
        "note": "Edit anything that looks wrong before running the X-ray.",
    }


@app.post("/analyze")
def analyze(payload: AnalyzeRequest, request: Request):
    if not _allowed(_client_ip(request)):
        return JSONResponse(
            status_code=429,
            content={
                "detail": (
                    "You've run 30 checks this hour. Please try again later. "
                    "Nothing was saved."
                )
            },
        )
    report = core_analyze(
        text=payload.text,
        facts=payload.facts,
        search_results=payload.search_results,
    )
    return report


def run(host: str = "127.0.0.1", port: int = 8000) -> None:
    """Entry point for `offercheck-web`."""
    import uvicorn

    load_dotenv()
    uvicorn.run(app, host=host, port=port)
