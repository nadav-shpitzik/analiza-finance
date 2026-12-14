"""What is kept of the matches of the customers' cards, in Postgres (ADR-0211 in the docs repo; migrations/010).

A run (app/books/matches.py) replaces a company's whole reading in one transaction (`MatchStore.replace`): its rows are
deleted and the new ones inserted, and its row in books_match_readings is overwritten, with the references the rows dropped
with their cards carried (`dropped_refs`, rule 5). So a reading is always one run's, every year of it read whole. A month of
the years read that the reading held rows of and the new run read none of is never trusted (`EMPTIED`): the reading stays
as it was (the review of 14.12: a year is read in parts by months, and a part the vendor answers "not found" is no rows, so
a check by the year let a lost month through; B3's is by the month too). What is written is what the run read - never a
name, a detail or a transaction number.

A run of one company holds a transaction-scoped advisory lock on a connection of its own (its own lock id: it never waits for
a tick or a ledger run, nor they for it), so a second run finds it held and is skipped. Errors become MatchStoreError with
the class or SQLSTATE only, never the text: psycopg's can carry the URL, and a violation quotes the row.
"""

from __future__ import annotations

import hashlib
from contextlib import contextmanager
from typing import Iterator, Optional

CONNECT_TIMEOUT_S = 10
STATEMENT_TIMEOUT_MS = 15000
MIN_STATEMENT_MS = 500
# What the writes name, per table. app/migrate.py checks the live schema against it.
MATCH_TABLES = {
    "books_match_runs": ("run_id", "company", "trigger", "started_at", "finished_at", "years", "ok", "reasons", "note"),
    "books_match_readings": ("company", "run_id", "years", "sort_code", "row_count", "read_at", "dropped_refs"),
    "books_match_rows": ("company", "row_no", "account_key", "value_date", "entry_type", "reference", "debit", "credit",
                         "match_no", "run_id"),
}
EMPTIED = "emptied"  # a month the reading held rows of, read now with none: never trusted


class MatchStoreError(Exception):
    def __init__(self, detail: str):
        self.detail = detail
        super().__init__(detail)


@contextmanager
def _guard() -> Iterator[None]:
    import psycopg

    try:
        yield
    except psycopg.Error as exc:
        raise MatchStoreError(getattr(exc, "sqlstate", None) or type(exc).__name__) from None


def _connect(url: str, autocommit: bool = True, connect_timeout_s: int = CONNECT_TIMEOUT_S):
    import psycopg

    try:
        return psycopg.connect(url, autocommit=autocommit, connect_timeout=connect_timeout_s)
    except psycopg.Error:
        raise
    except Exception as exc:  # noqa: BLE001 - the class only: the text can carry the URL
        raise MatchStoreError(type(exc).__name__) from None


def _lock_id(company: str) -> int:
    digest = hashlib.sha256(f"analiza-finance:matches-run:{company}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big", signed=True)


def _statement_ms(budget_s: Optional[float]) -> int:
    if budget_s is None:
        return STATEMENT_TIMEOUT_MS
    return max(MIN_STATEMENT_MS, min(STATEMENT_TIMEOUT_MS, int(budget_s * 1000)))


class MatchStore:
    def __init__(self, url: str):
        self._url = url
        self._conn = None

    def __repr__(self) -> str:
        return "MatchStore()"

    @contextmanager
    def session(self, company: str) -> Iterator[Optional["MatchStore"]]:
        """The store for one run, or None when another run of this company holds the lock (skipped)."""
        with _guard():
            lock = _connect(self._url, autocommit=False)
            try:
                got = lock.execute("SELECT pg_try_advisory_xact_lock(%s)", (_lock_id(company),)).fetchone()[0]
                if not got:
                    yield None
                    return
                self._conn = _connect(self._url, autocommit=True)
                try:
                    yield self
                finally:
                    self._conn.close()
                    self._conn = None
            finally:
                lock.rollback()  # ends the transaction, and with it the lock
                lock.close()

    def start_run(self, company: str, trigger: str, years: list) -> int:
        with _guard():
            return self._conn.execute(
                "INSERT INTO books_match_runs (company, trigger, years) VALUES (%s, %s, %s) RETURNING run_id",
                (company, trigger, [int(y) for y in years])).fetchone()[0]

    def finish_run(self, run_id: int, ok: bool, reasons: list, note: Optional[str] = None) -> None:
        with _guard():
            self._conn.execute(
                "UPDATE books_match_runs SET finished_at = now(), ok = %s, reasons = %s, note = %s WHERE run_id = %s",
                (ok, list(reasons), note, run_id))

    def replace(self, company: str, run_id: int, years: list, sort_code: int, rows: list,
                budget_s: Optional[float] = None, dropped_refs: Optional[list] = None) -> Optional[str]:
        """Replace the company's reading with `rows` (matches.MatchRow, every year read whole) and `dropped_refs`, in one
        transaction. None when replaced; EMPTIED, the reading kept as it was, when a month of `years` it held rows of has
        none now."""
        now: dict = {}
        for r in rows:
            now[(r.day.year, r.day.month)] = now.get((r.day.year, r.day.month), 0) + 1
        with _guard(), self._conn.transaction():
            cur = self._conn.cursor()
            cur.execute(f"SET LOCAL statement_timeout = {_statement_ms(budget_s)}")
            cur.execute("SELECT run_id FROM books_match_readings WHERE company = %s FOR UPDATE", (company,))
            cur.execute("SELECT extract(year FROM value_date)::int, extract(month FROM value_date)::int, count(*) "
                        "FROM books_match_rows WHERE company = %s GROUP BY 1, 2", (company,))
            held = {(int(y), int(m)): count for y, m, count in cur.fetchall()}
            if any(count > 0 and year in years and not now.get((year, month)) for (year, month), count in held.items()):
                return EMPTIED
            cur.execute("DELETE FROM books_match_rows WHERE company = %s", (company,))
            if rows:
                cur.execute(
                    "INSERT INTO books_match_rows (company, row_no, account_key, value_date, entry_type, reference, debit, "
                    "credit, match_no, run_id) SELECT %s, t.row_no, t.account_key, t.value_date, t.entry_type, t.reference, "
                    "t.debit, t.credit, t.match_no, %s FROM unnest(%s::integer[], %s::text[], %s::date[], %s::text[], "
                    "%s::text[], %s::numeric[], %s::numeric[], %s::bigint[]) AS t(row_no, account_key, value_date, "
                    "entry_type, reference, debit, credit, match_no)",
                    (company, run_id, list(range(1, len(rows) + 1)), [r.key for r in rows], [r.day for r in rows],
                     [r.entry_type for r in rows], [r.reference for r in rows], [r.debit for r in rows],
                     [r.credit for r in rows], [r.match_no for r in rows]))
            cur.execute(
                "INSERT INTO books_match_readings (company, run_id, years, sort_code, row_count, dropped_refs) "
                "VALUES (%s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (company) DO UPDATE SET run_id = EXCLUDED.run_id, years = EXCLUDED.years, "
                "sort_code = EXCLUDED.sort_code, row_count = EXCLUDED.row_count, dropped_refs = EXCLUDED.dropped_refs, "
                "read_at = now()",
                (company, run_id, [int(y) for y in years], int(sort_code), len(rows), sorted(set(dropped_refs or ()))))
        return None


# ---- reads -------------------------------------------------------------------------------------------------------------

# The reading's mark (BooksStore.desk_marks): the run that read it and when, so a new reading is a new computation.
MATCHES_MARK_SQL = "SELECT run_id, read_at FROM books_match_readings WHERE company = %s"


def held_rows(conn, company: str) -> Optional[dict]:
    """The company's reading, on `conn` inside the caller's transaction (the desk reads it in its own snapshot): None when
    there is none; else its run, years, sort code and time, its rows as matches.MatchRow and the references the rows
    dropped with their cards carried (`dropped_refs`, rule 5)."""
    from .matches import MatchRow

    head = conn.execute("SELECT run_id, years, sort_code, read_at, dropped_refs FROM books_match_readings "
                        "WHERE company = %s", (company,)).fetchone()
    if head is None:
        return None
    rows = conn.execute(
        "SELECT account_key, value_date, entry_type, reference, debit, credit, match_no FROM books_match_rows "
        "WHERE company = %s ORDER BY row_no", (company,)).fetchall()
    return {"run_id": head[0], "years": sorted(head[1] or ()), "sort_code": head[2], "read_at": head[3],
            "dropped_refs": list(head[4] or ()),
            "rows": [MatchRow(key, day, entry_type, reference, debit, credit, match_no)
                     for key, day, entry_type, reference, debit, credit, match_no in rows]}


def glance(cur, company: str) -> dict:
    """For the public /health, on its cursor: the last run's times, whether it was ok and why not (closed words), and the
    reading held - its years and when it was read. Never a count of rows, never a row."""
    cur.execute("SELECT started_at, finished_at, ok, reasons FROM books_match_runs WHERE company = %s "
                "ORDER BY run_id DESC LIMIT 1", (company,))
    row = cur.fetchone()
    cur.execute("SELECT years, read_at FROM books_match_readings WHERE company = %s", (company,))
    held = cur.fetchone()
    last = None if row is None else {
        "started_at": row[0].isoformat(timespec="seconds") if row[0] else None,
        "finished_at": row[1].isoformat(timespec="seconds") if row[1] else None, "ok": row[2], "reasons": list(row[3] or [])}
    return {"last_run": last, "years": sorted(held[0] or ()) if held else [],
            "read_at": held[1].isoformat(timespec="seconds") if held and held[1] else None}
