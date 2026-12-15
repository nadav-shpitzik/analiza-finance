"""analiza-finance: the home of finance at Analiza (ADR-0185 in the docs repo; was finance-sync).

Today (slice S0 of backlog 0301) it proves the connection and keeps it:
- GET /health - no call to WizCloud. The build (GitHub main's commit, scripts/deploy_source.py), the
                config (never a secret), the store (its schema as the publish left it, and the saved
                session's age; read at most every STORE_TTL_S), and the last check.
- GET /check  - one live, read-only round: the session (reused from memory or from the store, opened
                only when neither holds one), the companies the token reaches, the webhooks already
                registered. Cached 60 s, so a public link cannot hammer the vendor. 200 when everything
                answered, 503 otherwise, with the reason in a closed vocabulary.
Neither endpoint returns a value from the books: names of companies, and for webhooks only the table
and the receiving host. Neither returns the key, a session string or the database URL.

Since D1 of backlog 0301 (24.11) it also serves Chava's finance desk as it moves here (app/desk/): the page /desk/ of the
monday Board View "כספים", and /api/desk behind the monday sessionToken and the charge boards' membership; since D2 the
desk itself there, its refresh, its totals and its Excel files, and POST /api/usage, how the desk is used, kept in
`desk_events` (app/desk/routes.py).
"""

from __future__ import annotations

import hashlib
import hmac
import importlib.util
import json
import logging
import re
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

from fastapi import Body, FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.gzip import DEFAULT_EXCLUDED_CONTENT_TYPES, GZipMiddleware

from . import config
from .books.ledger import definition_state as ledger_state
# A1's rule for a whole copy is the books copy's own since D3 (app/books/store.py `not_ready`): the desk judges by it too
from .books.store import NOT_READY as BOOKS_NOT_READY  # noqa: F401 - the name A1's code and tests know
from .books.store import not_ready as books_not_ready
from .desk.routes import health_block as desk_health
from .desk.routes import router as desk_router
from .wizcloud import READ_PATHS, Session, WizClient, WizError

SERVICE = "analiza-finance"
CHECK_TTL_S = 60
STARTED = time.time()
ROOT = Path(__file__).resolve().parent.parent


def deploy_build(root: Path = ROOT) -> dict:
    """What the deployment build recorded in build_info.json, through scripts/deploy_source.py's own
    reader, as analiza-metrics does. Never raises: an absent file is source None with the reason."""
    try:
        spec = importlib.util.spec_from_file_location("deploy_source", root / "scripts" / "deploy_source.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.load_build_info(root / module.BUILD_INFO_NAME)
    except Exception as exc:  # noqa: BLE001 - a broken reader must not stop the service
        return {"source": None, "sha": None, "reason": f"scripts/deploy_source.py unreadable: {type(exc).__name__}"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    # No migration here, by design: production's schema comes only from a Republish (app/migrate.py).
    app.state.build = deploy_build()
    yield


app = FastAPI(title=SERVICE, docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

# QA of 26.11 (B): the desk's answer is about 1 MB of JSON (58 KB in analiza-metrics' desk, which read less), and a refresh
# took 7-8 s against 3-4 s. Every answer of 1,000 bytes or more is sent gzipped to a client that asks for it (the page's
# fetch always does; one that does not gets it as before). Never the Excel file: an xlsx is a zip already, and it goes out
# byte for byte as before, as do the types Starlette leaves alone (images, zips, a stream). Registered before
# `security_headers`, so it sits inside it and sees each answer whole - outside it, every answer arrives streamed and would
# be compressed whatever its size - and the security headers are set on what it sends.
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
GZIP_MINIMUM = 1000


def gzip_answers(target: FastAPI) -> None:
    """The compression, once: this app's, and the page's test stub's (tests/test_desk_browser.py), so the page's fetches are
    tested as they are served."""
    target.add_middleware(GZipMiddleware, minimum_size=GZIP_MINIMUM,
                          exclude_content_types=DEFAULT_EXCLUDED_CONTENT_TYPES + (XLSX,))


gzip_answers(app)


class NoQueryInAccessLog(logging.Filter):
    """uvicorn's access line carries the path with its query string, and on this service a query can carry what no log may
    keep: the sessionToken monday may load the page with, a search's text (a student's name, `/api/desk/totals?q=`, sent at
    every pause in typing), or a signed export link (a two-minute key to a file of names and money). So the whole query is
    replaced before the line is written, whatever it holds (D2's review: hiding `sessionToken=` alone left the other two).
    The path stays: which route was asked is what the line is for."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str) and "?" in args[2]:
            record.args = args[:2] + (args[2].split("?", 1)[0] + "?[redacted]",) + args[3:]
        return True


# uvicorn configures its loggers before it imports the app, so a filter added here stays
logging.getLogger("uvicorn.access").addFilter(NoQueryInAccessLog())

# frame-ancestors is what lets monday embed the desk's page at all, and it must be a real header (a <meta> tag is ignored
# for it); the page loads no plugin and sets no base. An /api answer is one person's and is never kept by a cache.
CSP = "frame-ancestors 'self' https://*.monday.com; object-src 'none'; base-uri 'none'"


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["Content-Security-Policy"] = CSP
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api"):
        resp.headers["Cache-Control"] = "no-store"
    return resp



@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError):
    """The desk's routes speak a closed vocabulary (analiza-metrics, the same handler for its /api): a body or a query that
    does not fit them - a user id that is not a number in a file's link, a `fresh` that is not one - is 400
    `invalid_filter`, never FastAPI's 422, which says back what was sent. The two bodies (the export link's, a usage
    batch's) are read in their routes after the sessionToken, with the same answer (app/desk/routes.py `_body_of`). Every
    other route keeps FastAPI's own answer."""
    if request.url.path.startswith("/api/desk") or request.url.path == "/api/usage":
        return JSONResponse({"error": "invalid_filter"}, status_code=400)
    return await request_validation_exception_handler(request, exc)


app.state.transport = None  # tests put an httpx.MockTransport here
app.state.clock = time.time
app.state.store_factory = None  # tests put a fake here; None is Postgres when DATABASE_URL is set
app.state.monday_transport = None  # tests put an httpx.MockTransport for monday here
app.state.desk_store = None  # tests put the desk's stored reading here; None is Postgres when DATABASE_URL is set
app.state.client = None
app.state.client_ident = None
app.state.build = None

STORE_TTL_S = 15  # /health is open: at most one database connection per this many seconds, however often it is hit
# One live round at a time, and one store read at a time: a request that finds one running gets the
# last answer marked in_progress (or stale) instead of waiting in the threadpool (review 19.11).
_lock = threading.Lock()
_client_lock = threading.Lock()
_store_lock = threading.Lock()  # guards _store_cache only, never held across the read
_store_read = threading.Lock()  # held by the one request that reads the store
_cache: dict = {"at": 0.0, "result": None}
_store_cache: dict = {"at": 0.0, "key": None, "value": None}


def _now_iso(ts: Optional[float] = None) -> str:
    return datetime.fromtimestamp(ts if ts is not None else time.time(), tz=timezone.utc).isoformat(timespec="seconds")


def _store_for(cfg: config.Config, state: Any) -> Any:
    if state.store_factory is not None:
        return state.store_factory(cfg)
    if cfg.database_url and cfg.private_key:
        from .store import PgSessionStore

        return PgSessionStore(cfg.database_url, cfg.private_key)
    return None


def get_client(state: Any, cfg: config.Config) -> WizClient:
    """One client per process, so its session outlives a request. A new one when the config changes."""
    secrets = hashlib.sha256(f"{cfg.private_key}\0{cfg.database_url}".encode("utf-8")).hexdigest()
    ident = (cfg.server, cfg.db, secrets, id(state.transport), id(state.clock), id(state.store_factory))
    with _client_lock:
        if state.client is None or state.client_ident != ident:
            state.client = WizClient(
                cfg.server, cfg.db or "", cfg.private_key, transport=state.transport, clock=state.clock,
                store=_store_for(cfg, state),
            )
            state.client_ident = ident
        return state.client


@app.get("/")
def root() -> dict:
    return {"service": SERVICE, "endpoints": ["/health", "/check", "/desk/"]}


@app.get("/health")
def health(request: Request) -> dict:
    cfg = config.load()
    state = request.app.state
    last = _cache["result"]
    now = state.clock()
    store = store_health(cfg, now)
    books = store.pop("books_glance", None)
    recon = store.pop("recon_glance", None)
    desk_stored = store.pop("desk_glance", None)
    ledger = store.pop("ledger_glance", None)
    revenue = store.pop("revenue_glance", None)
    matched = store.pop("matches_glance", None)
    return {
        "service": SERVICE,
        "ok": True,
        "uptime_s": int(time.time() - STARTED),
        "build": state.build if state.build is not None else deploy_build(),
        "read_only": True,
        "read_paths": sorted(READ_PATHS),
        "config": {
            "private_key_set": bool(cfg.private_key),
            "server": cfg.server,
            "company": cfg.company,
            "db": cfg.db,
            "database_url_set": bool(cfg.database_url),
            "problems": list(cfg.problems),
        },
        "store": store,
        "books": {"sync_key": sync_key_state(cfg), "ledger_report": ledger_state(cfg.ledger_report), **(books or {}),
                  "ledger": {"salary_codes": salary_state(cfg.ledger_salary_codes), **(ledger or {})},
                  "revenue": {"revenue_codes": revenue_codes_state(cfg), **(revenue or {})},
                  "matches": {"report": matches_report_state(cfg), **(matched or {})}},
        "recon": {"monday_token_set": bool(cfg.monday_token), "last_reading": recon},
        "desk": desk_health(state, cfg, desk_stored, now),
        "last_check": None
        if last is None
        else {"ok": last["ok"], "checked_at": last["checked_at"], "error": last.get("error")},
    }


def _read_store(cfg: config.Config) -> dict:
    """One connection: the schema as it stands and the saved session's times. Raises on failure."""
    import psycopg

    from .migrate import CONNECT_TIMEOUT_S, schema_state
    from .store import READ_LOCK_TIMEOUT, READ_STATEMENT_TIMEOUT, TABLE, saved_times

    with psycopg.connect(cfg.database_url, connect_timeout=CONNECT_TIMEOUT_S) as conn, conn.cursor() as cur:
        # A table locked by someone else ends this read instead of hanging it (transaction-scoped, so a
        # pooled connection keeps nothing).
        cur.execute(f"SET LOCAL lock_timeout = '{READ_LOCK_TIMEOUT}'")
        cur.execute(f"SET LOCAL statement_timeout = '{READ_STATEMENT_TIMEOUT}'")
        state = schema_state(cur)
        times = saved_times(cur, cfg.server, cfg.db) if state["tables"].get(TABLE) == "present" and cfg.db else None
        books = None
        # each glance in a savepoint of its own: a statement that fails aborts the transaction, and the next glance
        # would read nothing (review 22.11: a books error blanked the recon block)
        if state["tables"].get("books_sync_runs") == "present" and cfg.db:
            try:  # its own try: a books problem never blanks the store block (review 22.11)
                with conn.transaction():
                    books = _books_glance(cur, cfg.db)
            except Exception as exc:  # noqa: BLE001 - the class only
                books = {"error": type(exc).__name__}
        recon = None
        if state["tables"].get("recon_readings") == "present":
            try:  # its own try, like the books: a reading problem never blanks the store block
                from .recon.store import reading_glance

                with conn.transaction():
                    recon = reading_glance(cur)
            except Exception as exc:  # noqa: BLE001 - the class only
                recon = {"error": type(exc).__name__}
        desk = None
        if state["tables"].get("desk_readings") == "present":
            try:  # its own try too: the desk's stored reading (D2), its times only
                from .desk.store import glance as desk_glance

                with conn.transaction():
                    desk = desk_glance(cur)
            except Exception as exc:  # noqa: BLE001 - the class only
                desk = {"error": type(exc).__name__}
        ledger = None
        if state["tables"].get("ledger_runs") == "present" and state["tables"].get("ledger_months") == "present" and cfg.db:
            try:  # its own try too: the ledger's last run and the months held (B3), never a total
                from .books.ledger_store import glance as ledger_glance

                with conn.transaction():
                    ledger = ledger_glance(cur, cfg.db)
            except Exception as exc:  # noqa: BLE001 - the class only
                ledger = {"error": type(exc).__name__}
        revenue = None
        if (state["tables"].get("ledger_revenue_runs") == "present"
                and state["tables"].get("ledger_revenue_months") == "present" and cfg.db):
            try:  # its own try too: the revenue run's last run and the months held (ADR-0206), never a total
                from .books.ledger_store import revenue_glance

                with conn.transaction():
                    revenue = revenue_glance(cur, cfg.db)
            except Exception as exc:  # noqa: BLE001 - the class only
                revenue = {"error": type(exc).__name__}
        matched = None
        if (state["tables"].get("books_match_runs") == "present"
                and state["tables"].get("books_match_readings") == "present" and cfg.db):
            try:  # its own try too: the matches' last run and the reading held (ADR-0211), never a count
                from .books.matches_store import glance as matches_glance

                with conn.transaction():
                    matched = matches_glance(cur, cfg.db)
            except Exception as exc:  # noqa: BLE001 - the class only
                matched = {"error": type(exc).__name__}
    return {**state, "times": times, "books": books, "recon": recon, "desk": desk, "ledger": ledger, "revenue": revenue,
            "matches": matched}


def _books_glance(cur, company: str) -> dict:
    """For the public /health: whether the last run worked and why not (a closed vocabulary), and how many numbers
    are missing - no count of documents and no number (Nadav 19.11: the deployment is public; the detail is behind
    the sync key)."""
    from .books.store import reparse_glance, summarize_series
    from .books.sync import PARSE_SINCE

    cur.execute(
        "SELECT finished_at, ok, complete, reasons FROM books_sync_runs WHERE company = %s ORDER BY run_id DESC LIMIT 1",
        (company,),
    )
    row = cur.fetchone()
    cur.execute("SELECT doc_type, doc_number, status FROM books_documents WHERE company = %s AND gone_at IS NULL", (company,))
    series = summarize_series(cur.fetchall())
    last = None if row is None else {
        "finished_at": row[0].isoformat(timespec="seconds") if row[0] else None, "ok": row[1], "complete": row[2],
        "reasons": list(row[3] or [])}
    # whether the documents an older rule of the parse read were all read again (the tick's phases 8 and 10), in a word
    reparse = {"since": PARSE_SINCE.isoformat(timespec="seconds"), "state": reparse_glance(cur, company, PARSE_SINCE)}
    return {"last_run": last, "holes": sum(x["holes"] for x in series), "series": len(series), "reparse": reparse}


def store_health(cfg: config.Config, now: float) -> dict:
    """The tables, what the writes need and the database lacks, and the saved session's age. Never
    the session, never the URL; a failure is a class name. Read at most once every STORE_TTL_S, by
    one request at a time: the others meanwhile get the last read marked stale."""
    if not cfg.database_url:
        return {"configured": False, "reason": "DATABASE_URL is not set: the session is kept in memory only"}
    key = (hashlib.sha256(cfg.database_url.encode("utf-8")).hexdigest(), cfg.server, cfg.db)
    stale = False
    with _store_lock:
        mine = _store_cache["key"] == key and _store_cache["value"] is not None
        fresh = mine and 0 <= now - _store_cache["at"] < STORE_TTL_S
        value, read_at = (_store_cache["value"], _store_cache["at"]) if mine else (None, now)
    if not fresh:
        if _store_read.acquire(blocking=False):
            try:
                try:
                    value = {"read": _read_store(cfg)}
                except Exception as exc:  # noqa: BLE001 - said, never raised past /health, never the text
                    value = {"error": type(exc).__name__}
                read_at = now
                with _store_lock:
                    _store_cache.update(at=now, key=key, value=value)
            finally:
                _store_read.release()
        elif value is None:
            return {"configured": True, "ok": None, "reason": "another request is reading the store"}
        else:
            stale = True
    try:
        from .store import describe

        if "error" in value:
            out = {"configured": True, "ok": False, "error": value["error"], "read_at": _now_iso(read_at)}
        else:
            read = value["read"]
            out = {
                "configured": True,
                "ok": not read["missing_columns"],
                "tables": read["tables"],
                "missing_columns": read["missing_columns"],
                "migrations": read["migrations"],
                "session": describe(read["times"], now),
                "read_at": _now_iso(read_at),
                "books_glance": read.get("books"),
                "recon_glance": read.get("recon"),
                "desk_glance": read.get("desk"),
                "ledger_glance": read.get("ledger"),
                "revenue_glance": read.get("revenue"),
                "matches_glance": read.get("matches"),
            }
    except Exception as exc:  # noqa: BLE001 - /health never raises
        out = {"configured": True, "ok": False, "error": type(exc).__name__}
    if stale:
        out["stale"] = True
    return out


# ---- the books copy (backlog 0301 B1): behind the sync key ----------------------------------------

# The whole request is boxed at REQUEST_BOX_S, the session included (spec §2.3; Make's window is 300 s): the run gets
# what is left after the database's connection and lock, less FINISH_RESERVE_S for its log row, the verdict's
# queries and the answer.
REQUEST_BOX_S = 60
FINISH_RESERVE_S = 4
# The line an alert says (in `message` and in the email): counts only, never a number or a name from the books.
REASON_TEXT = {
    "wizcloud_failing": "WizCloud לא עונה: שלוש קריאות נכשלו ברצף",
    "canary": "מסמך הביקורת לא נקרא, אז שום 'לא נמצא' לא נרשם בסבב",
    "holes": "חסרים {holes} מספרים בסדרות המסמכים",
    "missing_valid": "{missing_valid} מסמכים תקפים לא נמצאים בספרים (נשארים בכל חישוב עד שאדם מאשר)",
    "stuck": "{stuck_day} מזהים נכשלים בקריאה כבר יותר מיממה",
    "sweep_late": "הסריקה השבועית לא עברה על כל המסמכים בתוך שבוע, אז שינוי או מחיקה של מסמך ישן אולי לא נראו",
    "crashed": "הסבב נפל באמצע",
}


SYNC_KEY_MIN = 24


def sync_key_state(cfg: config.Config) -> str:
    """'missing', 'too_short' or 'ok': what /health says, and what the routes act on (review 22.11: /health
    said 'set' for a key the routes refused)."""
    if not cfg.books_sync_key:
        return "missing"
    return "too_short" if len(cfg.books_sync_key) < SYNC_KEY_MIN else "ok"


def _sync_key_refusal(request: Request, cfg: config.Config) -> Optional[JSONResponse]:
    state = sync_key_state(cfg)
    if state == "missing":
        return JSONResponse({"ok": False, "error": "BOOKS_SYNC_KEY is not set"}, status_code=503)
    if state == "too_short":
        return JSONResponse({"ok": False, "error": f"BOOKS_SYNC_KEY is too short (at least {SYNC_KEY_MIN} characters)"}, status_code=503)
    sent = request.headers.get("authorization", "")
    expected = f"Bearer {cfg.books_sync_key}"
    if not hmac.compare_digest(sent.encode("utf-8"), expected.encode("utf-8")):
        return JSONResponse({"ok": False, "error": "unauthorized"}, status_code=401)
    if not cfg.database_url:
        return JSONResponse({"ok": False, "error": "DATABASE_URL is not set"}, status_code=503)
    if not cfg.ok:
        return JSONResponse({"ok": False, "error": "config: " + "; ".join(cfg.problems)}, status_code=503)
    return None


def _books_store(cfg: config.Config):
    from .books.store import BooksStore

    return BooksStore(cfg.database_url)


# The email's subject names the reasons in a few words; the body carries the message line (ADR-0178's shape: the service
# composes, Make only sends; Nadav 22.11: by email, to him, while the Discord server is out of use).
SUBJECT_TEXT = {
    "wizcloud_failing": "WizCloud לא עונה",
    "canary": "מסמך הביקורת לא נמצא",
    "holes": "חור במספור",
    "missing_valid": "מסמך תקף חסר",
    "stuck": "קריאה תקועה יממה",
    "sweep_late": "הסריקה השבועית מאחרת",
    "crashed": "הסבב נפל",
}


def tick_email(company: str, summary: dict, message: str, base_url: str) -> dict:
    """The alert email: a subject and an RTL body. Counts and a closed vocabulary only, never a value from the books."""
    from html import escape

    head = f"ספרי חשבשבת ({company})"
    reasons = summary.get("reasons") or []
    if summary.get("test"):
        subject = f"{head}: בדיקת התראה"
    elif reasons:
        subject = f"{head}: " + ", ".join(SUBJECT_TEXT.get(r, r) for r in reasons)
    else:
        subject = f"{head}: חזר לתקין" if summary.get("alert") else f"{head}: תקין"
    items = []
    if summary.get("run_id") is not None:
        items.append(f"סבב {summary['run_id']}: {summary.get('probed', 0)} קריאות ב-{summary.get('elapsed_s', 0)} שניות")
    abandoned = summary.get("abandoned") or []
    if abandoned:  # a run killed mid-way (08.12): Make got an error page, and this tick closed its row as a crash
        ids = ", ".join(str(i) for i in abandoned)
        one = len(abandoned) == 1
        said = f"סבב {ids} לא הסתיים" if one else f"הסבבים {ids} לא הסתיימו"
        items.append(f"{said}: השירות נעצר באמצע, ומייק קיבל שגיאה במקום תשובה. הסבב הזה רשם "
                     + ("אותו" if one else "אותם") + " כנפילה")
    if summary.get("catching_up"):
        items.append("העותק עוד משלים את ההעתקה: חור במספור לא נבדק עד שהחזית מגיעה לסוף")
    health = base_url.rstrip("/") + "/health"
    body = f"<p>{escape(message)}</p>"
    if items:
        body += "<ul>" + "".join(f"<li>{escape(i)}</li>" for i in items) + "</ul>"
    body += (f'<p>המצב בכל רגע: <a href="{escape(health)}">{escape(health)}</a>. '
             "הפירוט, מאחורי המפתח: <code>/api/books/status</code>.</p>")
    return {"subject": subject, "html": f'<div dir="rtl">{body}</div>'}


def _base_url(request: Request) -> str:
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    return f"{proto}://{request.url.netloc}"


def tick_message(company: str, summary: dict) -> str:
    """The alert's line: the reasons in Hebrew, or the way back to ok (only when it is one: an alert)."""
    head = f"ספרי חשבשבת ({company})"
    if not summary.get("reasons"):
        return f"{head}: חזר לתקין." if summary.get("alert") else f"{head}: תקין."
    parts = [REASON_TEXT.get(r, r).format(**{k: summary.get(k) for k in ("holes", "missing_valid", "stuck_day")})
             for r in summary["reasons"]]
    return f"{head}: " + "; ".join(parts) + "."


@app.post("/api/books/tick")
def books_tick(request: Request) -> JSONResponse:
    """One tick of the books copy for the configured company, boxed at REQUEST_BOX_S from the request's arrival. Always
    200, as Make needs (spec §2.3): ok false with `reasons` when WizCloud fails or the copy has a problem, `skipped`
    when another tick of the company holds the lock, and `alert` when the reasons changed since the last tick, with
    `message` (one Hebrew line) and `email` (subject and body) - what Make sends to Nadav (22.11; ADR-0178's shape).
    `?alert_test=1` answers a test alert and reads and writes nothing. Counts only, no values."""
    started = time.monotonic()
    cfg = config.load()
    refusal = _sync_key_refusal(request, cfg)
    if refusal is not None:
        return refusal
    base = _base_url(request)
    if request.query_params.get("alert_test") == "1":  # the email path, seen live: nothing read, nothing written
        test = {"ok": True, "skipped": False, "test": True, "alert": True, "reasons": []}
        message = f"ספרי חשבשבת ({cfg.company}): בדיקה של התראות הספרים, אפשר להתעלם."
        return JSONResponse({**test, "message": message, "email": tick_email(cfg.company, test, message, base)})
    from .books.sync import run_once

    state = request.app.state
    try:
        with _books_store(cfg).session(cfg.db) as store:
            if store is None:
                return JSONResponse({"ok": True, "skipped": True, "alert": False,
                                     "reason": "another run of this company is in progress"})
            box = REQUEST_BOX_S - FINISH_RESERVE_S - (time.monotonic() - started)
            summary = run_once(get_client(state, cfg), store, cfg.db, trigger="http", box_s=box)
    except Exception as exc:  # noqa: BLE001 - a 200 with the class, never the text; Make reruns a 5xx
        alert = getattr(exc, "books_alert", None)
        if alert is None:  # before the run's own row: say it in a row of its own, so the way back is said too
            from .books.store import record_crash

            alert = record_crash(cfg.database_url, cfg.db, "http", f"the tick stopped on {type(exc).__name__}")
            if alert is None:  # the database is not there either: remembered by this process
                state.books_unrecorded_crash = True
                alert = True
        crashed = {"ok": False, "skipped": False, "alert": alert, "reasons": ["crashed"]}
        message = f"ספרי חשבשבת ({cfg.company}): הסבב נפל ({type(exc).__name__})."
        return JSONResponse({**crashed, "error": type(exc).__name__, "detail": getattr(exc, "detail", None),
                             "message": message, "email": tick_email(cfg.company, crashed, message, base)})
    if getattr(state, "books_unrecorded_crash", False):
        state.books_unrecorded_crash = False
        summary["alert"] = True  # the crash was said and no row remembers it: say what came after
    message = tick_message(cfg.company, summary)
    return JSONResponse({"skipped": False, **summary, "message": message,
                         "email": tick_email(cfg.company, summary, message, base),
                         "request_s": round(time.monotonic() - started, 1)})


@app.get("/api/books/status")
def books_status(request: Request) -> JSONResponse:
    """The last run, the series - documents held, first and last number, holes - books_retry - how many ids wait, by
    kind, and the ids that keep failing - and how many documents an older rule of the parse read wait to be read again,
    behind the sync key: document numbers and counts are no one's business on a public URL."""
    cfg = config.load()
    refusal = _sync_key_refusal(request, cfg)
    if refusal is not None:
        return refusal
    try:
        store = _books_store(cfg)
        with store.session(cfg.db + ":status") as s:  # its own lock id: reading never waits for a run
            if s is None:
                return JSONResponse({"ok": False, "error": "busy"})
            from .books.sync import MISSING_CONFIRM_S, PARSE_SINCE

            return JSONResponse({"ok": True, "company": cfg.company, "last_run": s.last_run(cfg.db), "series": s.series(cfg.db),
                                 "retry": s.retry_summary(cfg.db), "missing": s.missing_summary(cfg.db, MISSING_CONFIRM_S),
                                 "sweep": s.sweep_summary(cfg.db), "reparse": s.reparse_summary(cfg.db, PARSE_SINCE)})
    except Exception as exc:  # noqa: BLE001
        return JSONResponse({"ok": False, "error": type(exc).__name__, "detail": getattr(exc, "detail", None)})


# ---- the ledger report (backlog 0301 B3; ADR-0187): a probe of its shape, behind the sync key ----------------------------


def _probe_input(payload: Any, cfg: config.Config) -> tuple:
    """(the month, None) to run, or (the month or None, the answer) not to. A body that is not `{"month": "YYYY-MM"}`, with
    an optional company of config.COMPANIES, is `bad_request`; a company other than this deployment's is `other_company`.
    Neither says back what was sent."""
    from .books.ledger import month_bounds

    if not isinstance(payload, dict):
        return None, {"ok": False, "error": "bad_request",
                      "detail": 'the body is {"month": "YYYY-MM"}, and "company" may be added'}
    month = payload.get("month")
    try:
        month_bounds(month if isinstance(month, str) else "")
    except ValueError:
        return None, {"ok": False, "error": "bad_request", "detail": "month must be YYYY-MM"}
    company = payload.get("company")
    company = cfg.company if company in (None, "") else company
    if not isinstance(company, str) or company not in config.COMPANIES:
        return None, {"ok": False, "error": "bad_request", "detail": f"company must be one of {sorted(config.COMPANIES)}"}
    if company != cfg.company:
        return month.strip(), {"ok": False, "error": "other_company", "asked": company,
                               "detail": "this deployment reaches only its own company (WIZ_COMPANY): its one session is "
                                         "that company's. Another company is probed from the Repl's Shell (README)"}
    return month.strip(), None


@app.post("/api/books/ledger/probe")
async def ledger_probe(request: Request) -> JSONResponse:
    """B3's probe (backlog 0301; ADR-0187 §3): the ledger report run once for one month through exportData, and only its
    shape - the column names and counts of app/books/ledger.py `describe`, never a value from a row. Behind the sync key,
    checked before the body is read (D2's review: a body FastAPI parsed first was answered before the key). The body is
    `{"month": "YYYY-MM", "company": "demo" | "analiza"}`, the company optional. Always 200 after the key: `ok`, `error`
    (ledger.PROBE_ERRORS), `describe`, `company`, `month` and `request_s`. The deployment reaches only its own company
    (WIZ_COMPANY, `other_company`), with the session the tick uses: no second session path. The call is boxed like a
    tick (REQUEST_BOX_S from the request's arrival). Nothing of the answer is kept or logged."""
    started = time.monotonic()
    cfg = config.load()
    refusal = _sync_key_refusal(request, cfg)
    if refusal is not None:
        return refusal
    try:
        payload = json.loads(await request.body() or b"null")
    except (ValueError, RecursionError):  # not JSON, or not UTF-8
        payload = None
    month, answer = _probe_input(payload, cfg)
    if answer is None:
        state = request.app.state
        deadline = started + REQUEST_BOX_S - FINISH_RESERVE_S

        def work() -> dict:
            from .books.ledger import run_probe

            try:
                return run_probe(lambda: get_client(state, cfg), cfg.ledger_report, month, deadline)
            except Exception as exc:  # noqa: BLE001 - by class, never the text: a message could carry what the answer held
                return {"ok": False, "error": "crashed", "detail": type(exc).__name__}

        answer = await run_in_threadpool(work)
    return JSONResponse({**answer, "company": cfg.company, "month": month,
                         "request_s": round(time.monotonic() - started, 1)})


# Israel's months: a run with no months asked recomputes the current one and the one before, as the books' people count them
LEDGER_TZ = "Asia/Jerusalem"
LEDGER_MAX_SPAN = 60  # months a totals read may cover
_NOT_JSON = object()  # a body that is not JSON: refused as a bad request, never defaulted


def default_months(now_ts: float) -> list:
    """The previous and the current month in Israel time, "YYYY-MM"."""
    from zoneinfo import ZoneInfo

    local = datetime.fromtimestamp(now_ts, tz=ZoneInfo(LEDGER_TZ))
    year, month = (local.year - 1, 12) if local.month == 1 else (local.year, local.month - 1)
    return [f"{year:04d}-{month:02d}", f"{local.year:04d}-{local.month:02d}"]


def _month_text(value: Any) -> Optional[str]:
    """"YYYY-MM" as asked, or None: never said back (a body is not echoed)."""
    from .books.ledger import month_bounds

    if not isinstance(value, str):
        return None
    try:
        month_bounds(value)
    except ValueError:
        return None
    return value.strip()


def _run_input(payload: Any, now_ts: float) -> tuple:
    """(the months to run, dry, None), or (None, None, a fixed detail) for a bad request. No body, or a body without
    `months`, is the previous and the current month (Israel time); otherwise `months` is 1 to MAX_MONTHS distinct
    "YYYY-MM", run oldest first. `dry` (true or false, false by default) asks for the dry listing. Any other key is
    refused: a body that names a company is never run on this deployment's instead."""
    from .books.ledger_totals import MAX_MONTHS

    shape = (f'the body is {{"months": ["YYYY-MM", ...], "dry": true|false}} with 1 to {MAX_MONTHS} months, both '
             'optional: the last two months, stored')
    if payload is None:
        return default_months(now_ts), False, None
    if not isinstance(payload, dict) or set(payload) - {"months", "dry"}:
        return None, None, shape
    dry = payload.get("dry", False)
    if not isinstance(dry, bool):
        return None, None, shape
    if "months" not in payload:
        return default_months(now_ts), dry, None
    asked = payload["months"]
    if not isinstance(asked, list) or not 1 <= len(asked) <= MAX_MONTHS:
        return None, None, shape
    months = [_month_text(m) for m in asked]
    if None in months or len(set(months)) != len(months):
        return None, None, shape
    return sorted(months), dry, None


def salary_state(text: str) -> str:
    """What /health says of LEDGER_SALARY_CODES: "set", "missing" or "bad". Never the list."""
    from .books.ledger_totals import salary_codes

    return salary_codes(text)[0]


def matches_report_state(cfg: config.Config) -> str:
    """What /health says of WIZ_MATCHES_REPORT (ADR-0211): "set", "missing" or "bad". Never a field of it."""
    from .books.matches import definition_state

    return definition_state(cfg.matches_report)


def revenue_codes_state(cfg: config.Config) -> str:
    """What /health says of LEDGER_REVENUE_CODES (ADR-0206 §7): "set", "missing" or "bad" (a code on the salary list too
    is bad). Never the list."""
    from .books.ledger_revenue import codes_state

    return codes_state(cfg.ledger_revenue_codes, cfg.ledger_salary_codes)


@app.post("/api/books/ledger/run")
async def ledger_run(request: Request) -> JSONResponse:
    """B3 (backlog 0301; ADR-0187 §2-§5): the ledger report run for whole months, each summed by sort code, its salary codes
    and its thin lines (fewer than three accounts, or a side one or two accounts hold to within a tenth) merged into one
    line, that line grown by the fewest-account lines until it stands too or the month keeps none (the review of 26.11),
    and replaced in one transaction (app/books/ledger_totals.py). Behind the sync
    key, checked before the body is read. The body is `{"months": ["YYYY-MM", ...], "dry": false}` (1 to 12 months), or
    nothing for the previous and the current month in Israel time. Always 200 after the key, boxed like a tick
    (REQUEST_BOX_S from the request's arrival): `ok`, `skipped`, `reasons` (closed: ledger_totals.RUN_REASONS), and per
    month its counts - rows, sort_codes, kept_lines, merged_codes, merged, merged_by, masked_keys, batch_9998_rows, cut,
    parts, stored and why not, and the revenue codes it left out (`excluded_codes`: LEDGER_REVENUE_CODES and the codes the
    revenue table holds for the month, ADR-0206 §6). Without LEDGER_SALARY_CODES nothing is stored (`salary_codes_not_set`). `"dry": true` is
    the dry listing instead: per sort code its name and its distinct accounts in those months, nothing stored - how the
    salary codes are chosen. Never a value of a row, never a total: the totals are read behind the same key
    (GET /api/books/ledger/totals). Make will call it nightly."""
    started = time.monotonic()
    cfg = config.load()
    refusal = _sync_key_refusal(request, cfg)
    if refusal is not None:
        return refusal
    state = request.app.state
    raw = await request.body()
    try:
        payload = json.loads(raw) if raw.strip() else None
    except (ValueError, RecursionError):  # not JSON, or not UTF-8
        payload = _NOT_JSON
    months, dry, problem = _run_input(payload, state.clock())
    if problem is not None:
        answer = {"ok": False, "skipped": False, "reasons": ["bad_request"], "months": {}, "detail": problem}
    else:
        deadline = started + REQUEST_BOX_S - FINISH_RESERVE_S

        def work() -> dict:
            from .books import ledger_totals
            from .books.ledger_store import LedgerStore

            try:
                if dry:
                    return ledger_totals.listing(get_client(state, cfg), months, cfg.ledger_report, deadline,
                                                 salary_text=cfg.ledger_salary_codes,
                                                 revenue_text=cfg.ledger_revenue_codes)
                return ledger_totals.run(get_client(state, cfg), LedgerStore(cfg.database_url), cfg.db, months,
                                         cfg.ledger_report, deadline, salary_text=cfg.ledger_salary_codes,
                                         revenue_text=cfg.ledger_revenue_codes)
            except Exception as exc:  # noqa: BLE001 - by class, never the text: a message could carry what a row held
                return {"ok": False, "skipped": False, "reasons": ["crashed"], "months": {}, "error": type(exc).__name__,
                        "detail": getattr(exc, "detail", None)}

        answer = await run_in_threadpool(work)
    return JSONResponse({**answer, "company": cfg.company, "request_s": round(time.monotonic() - started, 1)})


@app.get("/api/books/ledger/totals")
def ledger_totals_read(request: Request) -> JSONResponse:
    """The kept lines of the ledger (B3; ADR-0187 §2), `?from=YYYY-MM&to=YYYY-MM` (`to` defaults to `from`, at most
    LEDGER_MAX_SPAN months): per month and sort code its name, debit, credit, rows, accounts and masked keys - category
    totals, never a person's: the salary codes and every line fewer than three accounts fill are the month's one merged
    line (sort code -1, `merged: true`), itself never stored with fewer. And per month its counts and batch 9998 apart.
    Money as exact text. Behind the sync key: no total is anyone's business on a public URL."""
    cfg = config.load()
    refusal = _sync_key_refusal(request, cfg)
    if refusal is not None:
        return refusal
    first = _month_text(request.query_params.get("from"))
    last = _month_text(request.query_params.get("to") or request.query_params.get("from"))
    span = None
    if first and last:
        span = (int(last[:4]) * 12 + int(last[5:])) - (int(first[:4]) * 12 + int(first[5:])) + 1
    if span is None or not 1 <= span <= LEDGER_MAX_SPAN:
        return JSONResponse({"ok": False, "error": "bad_request",
                             "detail": f"from=YYYY-MM, and to=YYYY-MM at or after it, {LEDGER_MAX_SPAN} months at most"})
    try:
        from .books.ledger_store import read_totals

        totals = read_totals(cfg.database_url, cfg.db, first, last)
    except Exception as exc:  # noqa: BLE001
        return JSONResponse({"ok": False, "error": type(exc).__name__, "detail": getattr(exc, "detail", None)})
    return JSONResponse({"ok": True, "company": cfg.company, "from": first, "to": last, **totals})


# ---- the revenue accounts (ADR-0206; the summary-tab spec §12.4, slice 2): behind the sync key ---------------------------


@app.post("/api/books/revenue/run")
async def revenue_run(request: Request) -> JSONResponse:
    """The revenue accounts (ADR-0206): each code of LEDGER_REVENUE_CODES read alone from the ledger report for whole months,
    summed by account and replaced in one transaction (app/books/ledger_revenue.py). Behind the sync key, checked before
    the body is read. The body is B3's, `{"months": ["YYYY-MM", ...], "dry": false}` (1 to 12 months), or nothing for the
    previous and the current month in Israel time. Always 200 after the key, boxed like a tick: `ok`, `skipped`, `reasons`
    (closed: ledger_revenue.RUN_REASONS), the codes read and per month its counts - rows, accounts, keys that may not be
    kept (counted), batch 9998's rows, parts, stored and why not. A month B3 holds with a revenue code still in its lines is
    `ledger_month_stale` until B3 runs it again. `"dry": true` is the dry listing: per code its accounts, key and name,
    never an amount, nothing of them stored - what a person checks before the first run; its row in the run log (months
    and codes) is what lets a run store that list, once it named an account (`revenue_codes_not_listed`
    until then). B3's run and this one share a lock."""
    started = time.monotonic()
    cfg = config.load()
    refusal = _sync_key_refusal(request, cfg)
    if refusal is not None:
        return refusal
    state = request.app.state
    raw = await request.body()
    try:
        payload = json.loads(raw) if raw.strip() else None
    except (ValueError, RecursionError):  # not JSON, or not UTF-8
        payload = _NOT_JSON
    months, dry, problem = _run_input(payload, state.clock())
    if problem is not None:
        answer = {"ok": False, "skipped": False, "reasons": ["bad_request"], "months": {}, "detail": problem}
    else:
        deadline = started + REQUEST_BOX_S - FINISH_RESERVE_S

        def work() -> dict:
            from .books import ledger_revenue
            from .books.ledger_store import LedgerStore

            try:
                if dry:
                    return ledger_revenue.listing(get_client(state, cfg), months, cfg.ledger_report, deadline,
                                                  revenue_text=cfg.ledger_revenue_codes,
                                                  salary_text=cfg.ledger_salary_codes,
                                                  store_url=cfg.database_url or None, company=cfg.db)
                return ledger_revenue.run(get_client(state, cfg), LedgerStore(cfg.database_url), cfg.db, months,
                                          cfg.ledger_report, deadline, revenue_text=cfg.ledger_revenue_codes,
                                          salary_text=cfg.ledger_salary_codes)
            except Exception as exc:  # noqa: BLE001 - by class, never the text: a message could carry what a row held
                return {"ok": False, "skipped": False, "reasons": ["crashed"], "months": {}, "error": type(exc).__name__,
                        "detail": getattr(exc, "detail", None)}

        answer = await run_in_threadpool(work)
    return JSONResponse({**answer, "company": cfg.company, "request_s": round(time.monotonic() - started, 1)})


@app.get("/api/books/revenue/accounts")
def revenue_accounts_read(request: Request) -> JSONResponse:
    """The revenue accounts kept (ADR-0206), `?from=YYYY-MM&to=YYYY-MM` (`to` defaults to `from`, at most LEDGER_MAX_SPAN
    months): per month the codes read whole, its counts and batch 9998 apart, and per account its sort code, key, name,
    debit, credit and rows. A month not read is absent, never zero. Money as exact text. Behind the sync key."""
    cfg = config.load()
    refusal = _sync_key_refusal(request, cfg)
    if refusal is not None:
        return refusal
    first = _month_text(request.query_params.get("from"))
    last = _month_text(request.query_params.get("to") or request.query_params.get("from"))
    span = None
    if first and last:
        span = (int(last[:4]) * 12 + int(last[5:])) - (int(first[:4]) * 12 + int(first[5:])) + 1
    if span is None or not 1 <= span <= LEDGER_MAX_SPAN:
        return JSONResponse({"ok": False, "error": "bad_request",
                             "detail": f"from=YYYY-MM, and to=YYYY-MM at or after it, {LEDGER_MAX_SPAN} months at most"})
    try:
        from .books.ledger_store import read_revenue

        held = read_revenue(cfg.database_url, cfg.db, first, last)
    except Exception as exc:  # noqa: BLE001
        return JSONResponse({"ok": False, "error": type(exc).__name__, "detail": getattr(exc, "detail", None)})
    return JSONResponse({"ok": True, "company": cfg.company, "from": first, "to": last, **held})


# ---- the matches of the customers' cards (FR-L9 restated, 14.12; ADR-0211 in the docs repo): behind the sync key ----------


def israel_today(now_ts: float):
    """Today's date in Israel's time (LEDGER_TZ)."""
    from zoneinfo import ZoneInfo

    return datetime.fromtimestamp(now_ts, tz=ZoneInfo(LEDGER_TZ)).date()


def _matches_input(payload: Any) -> tuple:
    """(dry, None), or (None, a fixed detail) for a bad request: no body, or {"dry": true|false}. Any other key is refused:
    the years are the service's (MATCHES_FIRST_YEAR to this year, Israel's time) and the card's code is fixed in code."""
    shape = 'the body is {"dry": true|false}, optional: a run that stores'
    if payload is None:
        return False, None
    if not isinstance(payload, dict) or set(payload) - {"dry"}:
        return None, shape
    dry = payload.get("dry", False)
    if not isinstance(dry, bool):
        return None, shape
    return dry, None


@app.post("/api/books/matches/run")
async def matches_run(request: Request) -> JSONResponse:
    """The matches of the customers' cards (ADR-0211; app/books/matches.py, its docstring the rule): R-B's rows of
    MATCHES_SORT_CODE from MATCHES_FIRST_YEAR to this year, each year read whole and kept as rows in one transaction
    (app/books/matches_store.py) - invoices, receipts, credits and journal lines with their match numbers - from which the
    desk says an invoice a match pays. Behind the sync key, checked before the body is read. `{"dry": true}` reads and
    counts and keeps nothing. Always 200 after the key, boxed like a tick: `ok`, `skipped`, `stored`, `reasons` (closed:
    matches.RUN_REASONS), per year its counts and the rule's (`rule`): never a row, a key or an amount."""
    started = time.monotonic()
    cfg = config.load()
    refusal = _sync_key_refusal(request, cfg)
    if refusal is not None:
        return refusal
    state = request.app.state
    raw = await request.body()
    try:
        payload = json.loads(raw) if raw.strip() else None
    except (ValueError, RecursionError):  # not JSON, or not UTF-8
        payload = _NOT_JSON
    dry, problem = _matches_input(payload)
    if problem is not None:
        answer = {"ok": False, "skipped": False, "reasons": ["bad_request"], "years": {}, "detail": problem}
    else:
        deadline = started + REQUEST_BOX_S - FINISH_RESERVE_S
        today = israel_today(state.clock())

        def work() -> dict:
            from .books import matches
            from .books.matches_store import MatchStore

            years = matches.years_of(today, config.MATCHES_FIRST_YEAR)
            try:
                return matches.run(get_client(state, cfg), None if dry else MatchStore(cfg.database_url), cfg.db,
                                   cfg.matches_report, years, config.MATCHES_SORT_CODE, deadline, dry=dry)
            except Exception as exc:  # noqa: BLE001 - by class, never the text: a message could carry what a row held
                return {"ok": False, "skipped": False, "reasons": ["crashed"], "years": {}, "error": type(exc).__name__,
                        "detail": getattr(exc, "detail", None)}

        answer = await run_in_threadpool(work)
    return JSONResponse({**answer, "company": cfg.company, "request_s": round(time.monotonic() - started, 1)})


# ---- the reconciliation's reading of monday (backlog 0301 R0): behind the sync key --------------------------------

def _monday_reader(state: Any, cfg: config.Config):
    from .monday.client import MondayReader

    if state.monday_transport is not None:  # tests
        import httpx

        return MondayReader(cfg.monday_token, client=httpx.Client(transport=state.monday_transport))
    return MondayReader(cfg.monday_token)


def _reading_answer(reading: dict) -> dict:
    """Counts only: per board its items_count, the rows read and the distinct ids. Never a row, never a name."""
    return {"ok": bool(reading.get("complete")), "skipped": False, "complete": bool(reading.get("complete")),
            "error": reading.get("error"), "detail": reading.get("detail"), "read_at": reading.get("read_at"),
            "checks": reading.get("checks") or {}, "calls": reading.get("calls"), "seconds": reading.get("seconds"),
            "rules": None}


def _read_and_keep(request: Request, cfg: config.Config, box_end: float) -> tuple:
    """R0's reading of the profile, read now and kept in recon_readings: (the reading, None), or (None, the answer) when
    another reading is running. A reading the store refused is kept as failed in its place, so no rule ever runs on the
    one before (review 22.11: a NUL in one cell, refused by jsonb, left the earlier complete reading in force)."""
    from .recon.reading import read_profile
    from .recon.store import ReconStoreError, UnsafeBody, reading_lock, save_reading

    with reading_lock(cfg.database_url) as held:
        if not held:
            return None, JSONResponse({"ok": True, "skipped": True, "detail": "another reading is running"})
        reader = _monday_reader(request.app.state, cfg)
        reader.deadline = box_end - FINISH_RESERVE_S
        try:
            reading = read_profile(reader)
        finally:
            reader.close()
        try:
            save_reading(cfg.database_url, reading, budget_s=box_end - time.monotonic())
        except (ReconStoreError, UnsafeBody) as exc:
            code = "unsafe_body" if isinstance(exc, UnsafeBody) else "store"
            reading = {**reading, "complete": False, "error": code,
                       "detail": getattr(exc, "detail", None), "boards": {}}
            save_reading(cfg.database_url, reading, budget_s=max(1.0, box_end - time.monotonic()))
    return reading, None


def _recon_refusal(request: Request, cfg: config.Config) -> Optional[JSONResponse]:
    refusal = _sync_key_refusal(request, cfg)
    if refusal is not None:
        return refusal
    missing = [name for name, value in (("MONDAY_TOKEN", cfg.monday_token), ("DATABASE_URL", cfg.database_url)) if not value]
    if missing:
        return JSONResponse({"ok": False, "skipped": False, "error": "not_configured", "detail": f"{', '.join(missing)} not set"})
    return None


@app.post("/api/recon/run")
def recon_run(request: Request) -> JSONResponse:
    """R0: reads the reconciliation's profile of monday whole (app/recon/reading.py), checks every board against its
    items_count, and keeps the reading (recon_readings). The rules (R1-R5) come later, on this route. Boxed like the
    tick; always 200, with ok false and a closed code when it did not read every board."""
    started = time.monotonic()
    cfg = config.load()
    refusal = _recon_refusal(request, cfg)
    if refusal is not None:
        return refusal
    from .recon.store import ReconStoreError

    try:
        reading, answer = _read_and_keep(request, cfg, started + REQUEST_BOX_S)
    except ReconStoreError as exc:
        return JSONResponse({"ok": False, "skipped": False, "error": "store", "detail": exc.detail})
    except Exception as exc:  # noqa: BLE001 - said by class, never past the route
        return JSONResponse({"ok": False, "skipped": False, "error": "crashed", "detail": type(exc).__name__})
    if answer is not None:
        return answer
    return JSONResponse({**_reading_answer(reading), "request_s": round(time.monotonic() - started, 1)})


@app.get("/api/recon/status")
def recon_status(request: Request) -> JSONResponse:
    """The last reading's counts and when it was, behind the sync key. Never its rows."""
    cfg = config.load()
    refusal = _sync_key_refusal(request, cfg)
    if refusal is not None:
        return refusal
    if not cfg.database_url:
        return JSONResponse({"ok": False, "error": "not_configured", "detail": "DATABASE_URL not set"})
    from .recon.store import ReconStoreError, load_reading

    try:
        reading = load_reading(cfg.database_url, body=False)
    except ReconStoreError as exc:
        return JSONResponse({"ok": False, "error": "store", "detail": exc.detail})
    return JSONResponse({"ok": True, "monday_token_set": bool(cfg.monday_token),
                         "reading": None if reading is None else _reading_answer(reading)})


# ---- actions (backlog 0301 A1, D3a; spec §7): the dry run and the read-back of a class-A fill, behind the sync key ---
# The service plans and reads back; it never writes the charge boards (spec §7.3). A Claude session shows the plan in
# chat, writes through the monday connector after Nadav's go, and asks /api/actions/verify. Each kind is one rule:
# `b2c_receipt_date_fill` A1's (app/recon/receipt_dates.py), `b2c_ref_fill` FR-C2's (app/recon/ref_fill.py).
ACTION_KINDS = ("b2c_receipt_date_fill", "b2c_ref_fill")
VERIFY_MAX_IDS = 1000
_ITEM_ID_RE = re.compile(r"\d{1,20}")


def _action_input(payload: Any, verify: bool) -> tuple:
    """(kind, item ids) from the request's body, or (None, the refusal)."""
    if not isinstance(payload, dict) or payload.get("kind") not in ACTION_KINDS:
        return None, JSONResponse({"ok": False, "error": "bad_request", "detail": f"kind must be one of {list(ACTION_KINDS)}"},
                                  status_code=400)
    if not verify:
        return (payload["kind"], None), None
    ids = payload.get("item_ids")
    if (not isinstance(ids, list) or not ids or len(ids) > VERIFY_MAX_IDS
            or any(not isinstance(i, (str, int)) or isinstance(i, bool) or not _ITEM_ID_RE.fullmatch(str(i)) for i in ids)):
        return None, JSONResponse({"ok": False, "error": "bad_request",
                                   "detail": f"item_ids must be 1 to {VERIFY_MAX_IDS} monday item ids"}, status_code=400)
    return (payload["kind"], list(dict.fromkeys(str(i) for i in ids))), None  # once each (review 23.11)


def _run_action(request: Request, payload: Any, verify: bool) -> JSONResponse:
    started = time.monotonic()
    cfg = config.load()
    refusal = _recon_refusal(request, cfg)
    if refusal is not None:
        return refusal
    parsed, refusal = _action_input(payload, verify)
    if refusal is not None:
        return refusal
    kind, item_ids = parsed
    if cfg.company != "analiza":  # the guard would refuse after a whole reading; say it before one (rules' contract §0.6)
        return JSONResponse({"ok": False, "error": "not_ready", "reason": "demo" if cfg.company == "demo" else "company"})
    from .books.store import BooksStoreError
    from .recon import receipt_dates, ref_fill
    from .recon.reading import NotReady
    from .recon.store import ReconStoreError, load_reading

    rule = ref_fill if kind == ref_fill.KIND else receipt_dates
    reading = None
    try:
        reading, answer = _read_and_keep(request, cfg, started + REQUEST_BOX_S)
        if answer is not None:  # another reading is running: no plan from this request
            return JSONResponse({"ok": False, "error": "busy", "detail": "another reading is running"})
        kept = load_reading(cfg.database_url)  # the rule runs on what recon_readings holds, not on the request's copy
        with _books_store(cfg).session(cfg.db + ":actions") as s:  # its own lock id: never waits for a tick
            if s is None:
                return JSONResponse({"ok": False, "error": "busy"})
            # FR-C2 judges each document's card (its key and name), in the same one snapshot; A1 never reads a card, so
            # its snapshot is the narrow one, key for key
            snapshot = s.matching_snapshot(cfg.db, wide=True) if rule is ref_fill else s.matching_snapshot(cfg.db)
        reason = books_not_ready(snapshot)
        documents = snapshot["documents"] if reason is None else []
        if reason is not None:
            return JSONResponse({"ok": False, "error": "books_not_ready", "reason": reason,
                                 "last_run_reasons": snapshot["last_run_reasons"]})
        if verify:
            body = rule.verify(cfg.company, kept, documents, item_ids)
        else:
            body = rule.plan(cfg.company, kept, documents)
    except NotReady as exc:
        return JSONResponse({"ok": False, "error": "not_ready", "reason": exc.reason,
                             "reading": _reading_answer(reading) if reading else None})
    except ReconStoreError as exc:
        return JSONResponse({"ok": False, "error": "store", "detail": exc.detail})
    except BooksStoreError as exc:
        return JSONResponse({"ok": False, "error": "books_store", "detail": exc.detail})
    except Exception as exc:  # noqa: BLE001 - said by class, never past the route
        return JSONResponse({"ok": False, "error": "crashed", "detail": type(exc).__name__})
    return JSONResponse({"ok": True, "company": cfg.company, "read_at": kept.get("read_at"),
                         "reading": {"calls": reading.get("calls"), "seconds": reading.get("seconds")},
                         "books": {"documents": len(documents)}, **body,
                         "request_s": round(time.monotonic() - started, 1)})


@app.post("/api/actions/plan")
def actions_plan(request: Request, payload: Any = Body(default=None)) -> JSONResponse:
    """The dry run of a class-A fill (spec §7.1.1), `{"kind": "b2c_receipt_date_fill"}` (A1, app/recon/receipt_dates.py)
    or `{"kind": "b2c_ref_fill"}` (FR-C2, app/recon/ref_fill.py): monday read now through R0 and kept, the rule run on the
    reading recon_readings holds and on the books copy, and the answer - every bucket's count, and per row to fill its
    link, the value now and the value proposed. Never a name or an amount; writes nothing."""
    return _run_action(request, payload, verify=False)


@app.post("/api/actions/verify")
def actions_verify(request: Request, payload: Any = Body(default=None)) -> JSONResponse:
    """The read-back (spec §7.1.4), `{"kind": ..., "item_ids": [...]}`: monday read again with the service's own token,
    and each row `verified` when its value is the one the books give, else what it is."""
    return _run_action(request, payload, verify=True)


@app.get("/check")
def check(request: Request) -> JSONResponse:
    state = request.app.state
    clock = state.clock
    if not _lock.acquire(blocking=False):
        # A round is running: the last answer, marked, rather than a thread parked on the lock.
        last = _cache["result"]
        if last is None:
            return JSONResponse({"ok": False, "in_progress": True, "message": "a check is running; ask again in a minute"}, status_code=503)
        return JSONResponse(dict(last, cached=True, in_progress=True), status_code=200 if last["ok"] else 503)
    try:
        cached = _cache["result"]
        if cached is not None and clock() - _cache["at"] < CHECK_TTL_S:
            result = dict(cached, cached=True)
        else:
            cfg = config.load()
            client = get_client(state, cfg) if cfg.ok else None
            result = run_check(cfg, transport=state.transport, clock=clock, client=client)
            _cache.update(at=clock(), result=result)
            result = dict(result, cached=False)
    finally:
        _lock.release()
    return JSONResponse(result, status_code=200 if result["ok"] else 503)


def session_report(sess: Session, held: bool, store_kind: Optional[str], now: float) -> dict:
    """How the round's session came to be, never the session: `source` is memory (this process held
    it), saved (read from the store) or new (opened now); `saved` is whether the store holds it."""
    out = {
        "ok": True,
        "shape": sess.shape,
        "length": len(sess.token),
        "source": "memory" if held else sess.origin,
        "issued_at": _now_iso(sess.issued_at),
        "age_s": int(now - sess.issued_at),
        "store": store_kind or "none",
        "saved": bool(sess.saved),
    }
    if sess.store_error:
        out["store_error"] = sess.store_error
    if sess.note:
        out["note"] = sess.note
    return out


def run_check(cfg: config.Config, transport=None, clock=time.time, client: Optional[WizClient] = None,
              others_named: bool = False) -> dict:
    out: dict = {
        "ok": False,
        "checked_at": _now_iso(clock()),
        "server": cfg.server,
        "company": {"key": cfg.company, "db": cfg.db},
    }
    if not cfg.ok:
        out["error"] = {"ok": False, "kind": "config_missing", "message": "; ".join(cfg.problems)}
        return out
    client = client or WizClient(cfg.server, cfg.db, cfg.private_key, transport=transport, clock=clock)
    try:
        held = client.holds_session()
        first = client.session()
    except WizError as exc:
        out["session"] = out["error"] = exc.as_dict()
        return out
    for name, fetch, summarize in (
        ("companies", client.companies, lambda d: summarize_companies(d, cfg.db, others_named)),
        ("triggers", client.triggers, summarize_triggers),
    ):
        try:
            out[name] = summarize(fetch())
        except WizError as exc:
            out[name] = exc.as_dict()
            out.setdefault("error", exc.as_dict())
    # The session as the round ended, not as it began: a read may have renewed it, and that renewal's
    # store_error or note belongs in the answer (review 19.11).
    last = client.current()
    store_kind = getattr(client.store, "kind", None)
    if last is None:  # the session was refused and the renewal failed: the reads above say why
        # ok False: the round ended with no session, and live-check reads documents only after an ok one.
        out["session"] = dict(session_report(first, held, store_kind, clock()), ok=False, renewal_failed=True)
    else:
        out["session"] = session_report(last, held and last is first, store_kind, clock())
        if last is not first:
            out["session"]["renewed"] = True
    out["ok"] = all(out[n].get("ok") is True for n in ("companies", "triggers"))
    return out


# ---- summaries: shapes and names only, never a value from the books --------------

_WIZDB = re.compile(r"^wizdb\w+$", re.IGNORECASE)


def _maybe_json(value: Any) -> Any:
    """WizCloud sometimes nests JSON inside a string field; open it if so."""
    if isinstance(value, str) and value.strip()[:1] in ("[", "{"):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def _items(data: Any, depth: int = 3) -> Optional[list]:
    """The first list inside an answer, searched breadth-first a few levels down."""
    data = _maybe_json(data)
    if isinstance(data, list):
        return data
    if not isinstance(data, dict) or depth == 0:
        return None
    for key in ("repdata", "data", "companies", "rows", "result", "items", "status"):
        inner = _maybe_json(data.get(key))
        if isinstance(inner, list):
            return inner
    for value in data.values():
        value = _maybe_json(value)
        if isinstance(value, list):
            return value
    for value in data.values():
        found = _items(value, depth - 1)
        if found is not None:
            return found
    return None


def shape_tree(data: Any, depth: int = 3) -> Any:
    """Keys and types only, for an answer whose layout is not known yet. No values."""
    data = _maybe_json(data)
    if isinstance(data, dict):
        if depth == 0:
            return f"dict({len(data)})"
        return {str(k): shape_tree(v, depth - 1) for k, v in list(data.items())[:30]}
    if isinstance(data, list):
        first = shape_tree(data[0], depth - 1) if data and depth else None
        return {"list": len(data), "first": first}
    if isinstance(data, str):
        return f"str({len(data)})"
    return type(data).__name__


def _fields(items: list) -> list:
    keys: set = set()
    for item in items[:5]:
        if isinstance(item, dict):
            keys.update(map(str, item.keys()))
    return sorted(keys)


def summarize_companies(data: Any, our_db: Optional[str], others_named: bool = False) -> dict:
    """The companies the token reaches. The public /check names only the configured one and counts the
    rest (Nadav 19.11: the deployment is public, for monday and Make, and another company's name or a
    subscription number has no reason to be); live-check, whose log is the private repo's, names all."""
    items = _items(data)
    if items is None:
        return {"ok": True, "shape": type(data).__name__, "tree": shape_tree(data)}
    found = []
    for item in items:
        if not isinstance(item, dict):
            continue
        db = next((str(v) for v in item.values() if isinstance(v, str) and _WIZDB.match(v.strip())), None)
        name = next(
            (str(v) for k, v in item.items() if isinstance(v, str) and v.strip() and re.search(r"name|desc|company", str(k), re.I)
             and not _WIZDB.match(v.strip())),
            None,
        )
        found.append({"db": db, "name": name})
    shown = found if others_named else [f for f in found if f["db"] == our_db]
    out = {
        "ok": True,
        "count": len(items),
        "fields": _fields(items),
        "items": shown,
        "includes_configured_db": any(f["db"] == our_db for f in found) if found else None,
    }
    if len(shown) < len(found):
        out["others_not_named"] = len(found) - len(shown)
    return out


def summarize_triggers(data: Any) -> dict:
    items = _items(data)
    if items is None:
        if data in (None, "", {}):
            return {"ok": True, "count": 0, "items": []}
        return {"ok": True, "shape": type(data).__name__, "tree": shape_tree(data)}
    found = []
    for item in items:
        if not isinstance(item, dict):
            continue
        url = next((v for k, v in item.items() if str(k).lower() == "url" and isinstance(v, str)), None)
        table = next((v for k, v in item.items() if str(k).lower() == "table" and isinstance(v, str)), None)
        found.append({"table": table, "host": urlparse(url).hostname if url else None})
    return {"ok": True, "count": len(items), "fields": _fields(items), "items": found}


# ---- the finance desk (backlog 0301 D1): its page and /api/desk ------------------------------------------------------
app.include_router(desk_router)
