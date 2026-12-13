"""What is kept of the ledger report, in Postgres (backlog 0301 B3; ADR-0187; migrations/007_ledger_totals.sql), and of its
revenue accounts (ADR-0206; migrations/009_ledger_revenue.sql, which also adds ledger_months.excluded_codes and
excluded_run).

A month is replaced whole, in one transaction (ADR-0187 §4): its lines are deleted and the new ones inserted, its row in
ledger_months is overwritten, and the sort codes' names and the account keys' sort codes it carried are upserted. So a
rerun never doubles a line, and a line that left the books leaves the store. What is written is what
app/books/ledger_totals.py computed: lines of three accounts or more and the month's merged line (MERGED_CODE), keys the
copy's cleaning keeps whole - never a row.

A run of one company holds a transaction-scoped advisory lock on a connection of its own (its own lock id: a ledger run
never waits for a tick, nor a tick for it), so a second run finds it held and is skipped. A revenue run
(app/books/ledger_revenue.py) takes the same lock: what B3 leaves out of its lines and what the revenue table holds are
read and written by one run at a time (ADR-0206 §6).

The revenue accounts are replaced the same way, a month whole in one transaction (`replace_revenue_month`): only a key the
copy's cleaning keeps whole (the CHECK in migrations/009 too), and never a month B3 holds without leaving out every code
the month carries (`STALE`, checked again in the transaction). What B3 left out counts only when this code wrote it with
its run (`excluded_run`): a B3 of before 009 overwrites the month and keeps the column as it was (the review of 09.12).
Each replacing transaction, B3's and the revenue run's, takes the month's own advisory lock first (`_month_lock`), so the
two never write one month at once even if the run's lock was lost; and B3 reads again, inside its transaction, the codes
the revenue table holds for the month (`REVENUE_CHANGED`). Errors become LedgerStoreError
with the class or SQLSTATE only, never the text: psycopg's can carry the URL, and a unique violation quotes the key.
"""

from __future__ import annotations

import hashlib
from contextlib import contextmanager
from datetime import date
from typing import Iterator, Optional

from .ledger_totals import MERGED_CODE, MERGED_NAME

CONNECT_TIMEOUT_S = 10
STATEMENT_TIMEOUT_MS = 15000
MIN_STATEMENT_MS = 500
# What the writes name, per table. app/migrate.py checks the live schema against it.
LEDGER_TABLES = {
    "ledger_runs": ("run_id", "company", "trigger", "started_at", "finished_at", "months", "ok", "reasons", "note"),
    "ledger_months": ("company", "month", "row_count", "sort_codes", "kept_lines", "merged_codes", "merged_state",
                      "masked_keys", "batch_9998_rows", "batch_9998_debit", "batch_9998_credit", "parts", "run_id",
                      "computed_at", "excluded_codes", "excluded_run"),  # the last two added by migrations/009
    "ledger_totals": ("company", "month", "sort_code", "debit", "credit", "row_count", "account_count", "masked_keys",
                      "run_id"),
    "ledger_sort_codes": ("company", "sort_code", "name", "run_id", "seen_at"),
    "ledger_accounts": ("company", "account_key", "sort_code", "run_id", "seen_at"),
}
ADDED_BY_009 = {"ledger_months": ("excluded_codes", "excluded_run")}
# The revenue accounts (ADR-0206; migrations/009). app/migrate.py checks them as it checks the ledger's.
REVENUE_TABLES = {
    "ledger_revenue_runs": ("run_id", "company", "trigger", "started_at", "finished_at", "months", "codes", "ok", "reasons",
                            "note"),
    "ledger_revenue_months": ("company", "month", "codes", "row_count", "account_count", "batch_9998_rows",
                              "batch_9998_debit", "batch_9998_credit", "parts", "run_id", "computed_at"),
    "ledger_revenue_accounts": ("company", "month", "sort_code", "account_key", "name", "debit", "credit", "row_count",
                                "run_id"),
}
# The words replace_month answers when it keeps the month as it was.
EMPTIED = "emptied"  # the store holds rows for the month (or for a code of it) and the books answered none: never trusted
STALE = "ledger_month_stale"  # B3 holds the month without leaving out one of the revenue codes (ADR-0206 §6)
REVENUE_CHANGED = "revenue_changed"  # B3's: the revenue table holds a code for the month that B3's lines did not leave out
DRY = "dry"  # the trigger of a dry listing's row in ledger_revenue_runs (ADR-0206 §4): a run stores only a list listed


class LedgerStoreError(Exception):
    def __init__(self, detail: str):
        self.detail = detail
        super().__init__(detail)


@contextmanager
def _guard() -> Iterator[None]:
    import psycopg

    try:
        yield
    except psycopg.Error as exc:
        raise LedgerStoreError(getattr(exc, "sqlstate", None) or type(exc).__name__) from None


def _connect(url: str, autocommit: bool = True, connect_timeout_s: int = CONNECT_TIMEOUT_S):
    import psycopg

    try:
        return psycopg.connect(url, autocommit=autocommit, connect_timeout=connect_timeout_s)
    except psycopg.Error:
        raise
    except Exception as exc:  # noqa: BLE001 - the class only: the text can carry the URL
        raise LedgerStoreError(type(exc).__name__) from None


def _lock_id(company: str) -> int:
    digest = hashlib.sha256(f"analiza-finance:ledger-run:{company}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big", signed=True)


def _month_lock(cur, company: str, day: date) -> None:
    """The month's own advisory lock, for the rest of the transaction: B3's replacing transaction and the revenue run's
    take it first, so they never write one month at once, whatever became of the run's lock (the review of 09.12: an idle
    transaction can be ended by the server, and with it that lock). Two int4 keys: never the run lock's space."""
    digest = hashlib.sha256(f"analiza-finance:ledger-month:{company}".encode("utf-8")).digest()
    cur.execute("SELECT pg_advisory_xact_lock(%s, %s)",
                (int.from_bytes(digest[:4], "big", signed=True), day.year * 100 + day.month))


def first_day(month: str) -> date:
    """"YYYY-MM" as the first day of the month, the form every table keys a month by."""
    year, mon = month.split("-")
    return date(int(year), int(mon), 1)


def _statement_ms(budget_s: Optional[float]) -> int:
    if budget_s is None:
        return STATEMENT_TIMEOUT_MS
    return max(MIN_STATEMENT_MS, min(STATEMENT_TIMEOUT_MS, int(budget_s * 1000)))


class LedgerStore:
    def __init__(self, url: str):
        self._url = url
        self._conn = None

    def __repr__(self) -> str:
        return "LedgerStore()"

    @contextmanager
    def session(self, company: str) -> Iterator[Optional["LedgerStore"]]:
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

    # ---- the run log ------------------------------------------------------------------------------
    def start_run(self, company: str, trigger: str, months: list) -> int:
        with _guard():
            return self._conn.execute(
                "INSERT INTO ledger_runs (company, trigger, months) VALUES (%s, %s, %s) RETURNING run_id",
                (company, trigger, list(months))).fetchone()[0]

    def finish_run(self, run_id: int, ok: bool, reasons: list, note: Optional[str] = None) -> None:
        with _guard():
            self._conn.execute(
                "UPDATE ledger_runs SET finished_at = now(), ok = %s, reasons = %s, note = %s WHERE run_id = %s",
                (ok, list(reasons), note, run_id))

    # ---- one month, replaced whole ----------------------------------------------------------------
    def replace_month(self, company: str, run_id: int, month, budget_s: Optional[float] = None) -> Optional[str]:
        """Replace one month with `month` (ledger_totals.MonthResult, computed whole), in one transaction. None when it was
        replaced; EMPTIED when it was kept as it was: the store holds rows for the month and the answer had none - a
        whole month does not leave the books, so an empty answer then is a reading to doubt, not a fact (the canary's
        lesson, spec §4.2.4)."""
        day = first_day(month.month)
        lines = month.lines
        names = sorted(month.names.items())
        keys = sorted(month.keys.items())
        with _guard(), self._conn.transaction():
            cur = self._conn.cursor()
            cur.execute(f"SET LOCAL statement_timeout = {_statement_ms(budget_s)}")
            _month_lock(cur, company, day)
            cur.execute("SELECT row_count FROM ledger_months WHERE company = %s AND month = %s FOR UPDATE", (company, day))
            held = cur.fetchone()
            if month.rows == 0 and held is not None and held[0] > 0:
                return EMPTIED
            # what the revenue table holds now, read again under the month's lock: a code held by account must be one the
            # lines left out (ADR-0206 §6), even if a revenue run wrote it since the run read it
            cur.execute("SELECT DISTINCT sort_code FROM ledger_revenue_accounts WHERE company = %s AND month = %s",
                        (company, day))
            if not {row[0] for row in cur.fetchall()} <= set(month.excluded):
                return REVENUE_CHANGED
            cur.execute("DELETE FROM ledger_totals WHERE company = %s AND month = %s", (company, day))
            if lines:
                cur.execute(
                    "INSERT INTO ledger_totals (company, month, sort_code, debit, credit, row_count, account_count, "
                    "masked_keys, run_id) SELECT %s, %s, t.sort_code, t.debit, t.credit, t.row_count, t.account_count, "
                    "t.masked_keys, %s FROM unnest(%s::integer[], %s::numeric[], %s::numeric[], %s::integer[], "
                    "%s::integer[], %s::integer[]) AS t(sort_code, debit, credit, row_count, account_count, masked_keys)",
                    (company, day, run_id, [x.sort_code for x in lines], [x.debit for x in lines],
                     [x.credit for x in lines], [x.rows for x in lines], [x.accounts for x in lines],
                     [x.masked_keys for x in lines]))
            batch = month.batch
            cur.execute(
                "INSERT INTO ledger_months (company, month, row_count, sort_codes, kept_lines, merged_codes, merged_state, "
                "masked_keys, batch_9998_rows, batch_9998_debit, batch_9998_credit, parts, run_id, excluded_codes, "
                "excluded_run) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (company, month) DO UPDATE SET "
                "row_count = EXCLUDED.row_count, sort_codes = EXCLUDED.sort_codes, kept_lines = EXCLUDED.kept_lines, "
                "merged_codes = EXCLUDED.merged_codes, merged_state = EXCLUDED.merged_state, "
                "masked_keys = EXCLUDED.masked_keys, batch_9998_rows = EXCLUDED.batch_9998_rows, "
                "batch_9998_debit = EXCLUDED.batch_9998_debit, batch_9998_credit = EXCLUDED.batch_9998_credit, "
                "parts = EXCLUDED.parts, run_id = EXCLUDED.run_id, computed_at = now(), "
                "excluded_codes = EXCLUDED.excluded_codes, excluded_run = EXCLUDED.excluded_run",
                (company, day, month.rows, month.sort_codes, len(lines), month.merged_codes, month.merged,
                 month.masked_keys, batch.rows, batch.debit, batch.credit, month.parts, run_id, list(month.excluded),
                 run_id))
            if names:
                cur.execute(
                    "INSERT INTO ledger_sort_codes (company, sort_code, name, run_id) SELECT %s, t.sort_code, t.name, %s "
                    "FROM unnest(%s::integer[], %s::text[]) AS t(sort_code, name) ON CONFLICT (company, sort_code) DO UPDATE "
                    "SET name = COALESCE(EXCLUDED.name, ledger_sort_codes.name), run_id = EXCLUDED.run_id, seen_at = now()",
                    (company, run_id, [c for c, _ in names], [n for _, n in names]))
            if keys:
                cur.execute(
                    "INSERT INTO ledger_accounts (company, account_key, sort_code, run_id) SELECT %s, t.account_key, "
                    "t.sort_code, %s FROM unnest(%s::text[], %s::integer[]) AS t(account_key, sort_code) "
                    "ON CONFLICT (company, account_key) DO UPDATE SET sort_code = EXCLUDED.sort_code, "
                    "run_id = EXCLUDED.run_id, seen_at = now()",
                    (company, run_id, [k for k, _ in keys], [c for _, c in keys]))
        return None


    # ---- the revenue accounts (ADR-0206) -----------------------------------------------------------
    def revenue_held(self, company: str, month: str) -> frozenset:
        """The sort codes the revenue table holds accounts of for the month: B3 leaves them out of its lines."""
        with _guard():
            rows = self._conn.execute(
                "SELECT DISTINCT sort_code FROM ledger_revenue_accounts WHERE company = %s AND month = %s",
                (company, first_day(month))).fetchall()
        return frozenset(row[0] for row in rows)

    def totals_excluded(self, company: str, month: str) -> Optional[frozenset]:
        """The codes B3's month left out of its lines, or None when B3 holds no such month: none at all when its row was
        written without them by its own run (`excluded_run`), as a B3 of before 009 writes it (the review of 09.12)."""
        with _guard():
            row = self._conn.execute(_EXCLUDED_SQL, (company, first_day(month))).fetchone()
        return None if row is None else _excluded(row)

    def drop_unlisted_revenue(self, company: str, month: str, codes: list) -> bool:
        """A month the run cannot store (B3 holds it stale) is let go of when it holds a code the list no longer names: kept,
        it would hold B3 off the month for good - B3 refuses a month the revenue table holds a salary code of - while the
        run waits for B3 (the review of 09.12). True when it was dropped. Letting go never exposes: it keeps less."""
        with _guard(), self._conn.transaction():
            cur = self._conn.cursor()
            cur.execute(f"SET LOCAL statement_timeout = {STATEMENT_TIMEOUT_MS}")
            return _drop_unlisted(cur, company, first_day(month), codes)

    def listed(self, company: str, codes: list, months: list) -> bool:
        """Whether one dry listing of exactly these codes, of every one of these months, ended whole (ADR-0206 §4): a run
        stores only a list a person could have read the accounts of, in the months it stores, so a code typed into the
        list by mistake - a salary code, while the salary list is not set - never reaches the table unlisted (the review
        of 09.12), nor by a listing of other months."""
        with _guard():
            row = self._conn.execute(
                "SELECT 1 FROM ledger_revenue_runs WHERE company = %s AND trigger = %s AND ok AND codes = %s::integer[] "
                "AND months @> %s::text[] LIMIT 1",
                (company, DRY, sorted(int(c) for c in codes), list(months))).fetchone()
        return row is not None

    def start_revenue_run(self, company: str, trigger: str, months: list, codes: list) -> int:
        with _guard():
            return self._conn.execute(
                "INSERT INTO ledger_revenue_runs (company, trigger, months, codes) VALUES (%s, %s, %s, %s) RETURNING run_id",
                (company, trigger, list(months), list(codes))).fetchone()[0]

    def finish_revenue_run(self, run_id: int, ok: bool, reasons: list, note: Optional[str] = None) -> None:
        with _guard():
            self._conn.execute(
                "UPDATE ledger_revenue_runs SET finished_at = now(), ok = %s, reasons = %s, note = %s WHERE run_id = %s",
                (ok, list(reasons), note, run_id))

    def replace_revenue_month(self, company: str, run_id: int, month,
                              budget_s: Optional[float] = None) -> Optional[tuple]:
        """Replace one month's revenue accounts with `month` (ledger_revenue.RevenueMonth, read whole), in one transaction,
        under the month's lock. None when replaced; else (word, codes), the month kept as it was:
        - STALE when B3 holds the month without leaving out one of the codes read, by its own run (`totals_excluded`); a
          month held that a list no longer names a code of is let go of then (`drop_unlisted_revenue`, `dropped`);
        - EMPTIED when a code the month is held with, by rows, answered none (the review of 09.12: each code is its own
          call, and a month of other codes would hide one lost) - or the whole month answered none, held by the same list."""
        day = first_day(month.month)
        accounts = month.accounts
        codes = sorted(month.codes)
        with _guard(), self._conn.transaction():
            cur = self._conn.cursor()
            cur.execute(f"SET LOCAL statement_timeout = {_statement_ms(budget_s)}")
            _month_lock(cur, company, day)
            cur.execute(_EXCLUDED_SQL + " FOR SHARE", (company, day))
            totals = cur.fetchone()
            if totals is not None and not set(codes) <= _excluded(totals):
                _drop_unlisted(cur, company, day, codes)
                return STALE, sorted(set(codes) - _excluded(totals))
            cur.execute("SELECT codes, row_count FROM ledger_revenue_months WHERE company = %s AND month = %s FOR UPDATE",
                        (company, day))
            held = cur.fetchone()
            if held is not None:
                cur.execute("SELECT sort_code, sum(row_count) FROM ledger_revenue_accounts WHERE company = %s AND month = %s "
                            "GROUP BY sort_code", (company, day))
                had = {code: rows for code, rows in cur.fetchall()}
                now = {}
                for a in accounts:
                    now[a.sort_code] = now.get(a.sort_code, 0) + a.rows
                lost = sorted(code for code in set(codes) & set(held[0] or ()) if had.get(code, 0) > 0 and not now.get(code))
                if lost:
                    return EMPTIED, lost
                if month.rows == 0 and held[1] > 0 and sorted(held[0] or ()) == codes:
                    return EMPTIED, codes
            cur.execute("DELETE FROM ledger_revenue_accounts WHERE company = %s AND month = %s", (company, day))
            if accounts:
                cur.execute(
                    "INSERT INTO ledger_revenue_accounts (company, month, sort_code, account_key, name, debit, credit, "
                    "row_count, run_id) SELECT %s, %s, t.sort_code, t.account_key, t.name, t.debit, t.credit, t.row_count, %s "
                    "FROM unnest(%s::integer[], %s::text[], %s::text[], %s::numeric[], %s::numeric[], %s::integer[]) "
                    "AS t(sort_code, account_key, name, debit, credit, row_count)",
                    (company, day, run_id, [a.sort_code for a in accounts], [a.key for a in accounts],
                     [a.name for a in accounts], [a.debit for a in accounts], [a.credit for a in accounts],
                     [a.rows for a in accounts]))
            batch = month.batch
            cur.execute(
                "INSERT INTO ledger_revenue_months (company, month, codes, row_count, account_count, batch_9998_rows, "
                "batch_9998_debit, batch_9998_credit, parts, run_id) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (company, month) DO UPDATE SET codes = EXCLUDED.codes, row_count = EXCLUDED.row_count, "
                "account_count = EXCLUDED.account_count, batch_9998_rows = EXCLUDED.batch_9998_rows, "
                "batch_9998_debit = EXCLUDED.batch_9998_debit, batch_9998_credit = EXCLUDED.batch_9998_credit, "
                "parts = EXCLUDED.parts, run_id = EXCLUDED.run_id, computed_at = now()",
                (company, day, codes, month.rows, len(accounts), batch.rows, batch.debit, batch.credit,
                 month.parts, run_id))
        return None


# B3's month as the revenue run reads it: what it left out counts only when its own run wrote it (`excluded_run`)
_EXCLUDED_SQL = ("SELECT excluded_codes, excluded_run IS NOT DISTINCT FROM run_id FROM ledger_months "
                 "WHERE company = %s AND month = %s")


def _excluded(row) -> frozenset:
    return frozenset(row[0] or ()) if row[1] else frozenset()


def _drop_unlisted(cur, company: str, day: date, codes: list) -> bool:
    """Inside the caller's transaction: the month's revenue accounts and its row deleted when the row holds a code `codes`
    does not name (LedgerStore.drop_unlisted_revenue)."""
    cur.execute("SELECT codes FROM ledger_revenue_months WHERE company = %s AND month = %s FOR UPDATE", (company, day))
    row = cur.fetchone()
    if row is None or set(row[0] or ()) <= set(codes):
        return False
    cur.execute("DELETE FROM ledger_revenue_accounts WHERE company = %s AND month = %s", (company, day))
    cur.execute("DELETE FROM ledger_revenue_months WHERE company = %s AND month = %s", (company, day))
    return True


def record_listing(url: str, company: str, months: list, codes: list, ok: bool, reasons: list,
                   connect_timeout_s: int = CONNECT_TIMEOUT_S) -> None:
    """A dry listing's row in the run log (`DRY`): its months and codes, whether it listed every month asked and named an
    account (`ok`, the listing's `whole`) and why not - never an account, a key or a name. What `LedgerStore.listed` asks
    before a run stores."""
    with _guard():
        conn = _connect(url, autocommit=True, connect_timeout_s=connect_timeout_s)
        try:
            conn.execute(
                "INSERT INTO ledger_revenue_runs (company, trigger, months, codes, ok, reasons, finished_at, note) "
                "VALUES (%s, %s, %s, %s, %s, %s, now(), %s)",
                (company, DRY, list(months), sorted(int(c) for c in codes), ok, list(reasons), "dry listing"))
        finally:
            conn.close()


def _money(value) -> Optional[str]:
    """A total as exact text ("48213.77"), never a float (spec §2.1)."""
    return None if value is None else format(value, "f")


def read_totals(url: str, company: str, first: str, last: str, connect_timeout_s: int = CONNECT_TIMEOUT_S) -> dict:
    """The kept lines of the months from `first` to `last` ("YYYY-MM"), each with its sort code's name, and each month's
    counts and batch 9998 - in ONE repeatable-read transaction, on a connection of its own (a read never waits for a run's
    lock). Category totals only: a line of fewer than three accounts, or with a side one or two accounts hold, was folded
    into the merged line (MERGED_CODE, named MERGED_NAME), and a month whose merged line could not stand, even with the
    other lines folded into it, kept no line at all."""
    with _guard():
        conn = _connect(url, autocommit=True, connect_timeout_s=connect_timeout_s)
        try:
            with conn.transaction():
                conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
                conn.execute(f"SET LOCAL statement_timeout = {STATEMENT_TIMEOUT_MS}")
                lines = conn.execute(
                    "SELECT to_char(t.month, 'YYYY-MM'), t.sort_code, s.name, t.debit, t.credit, t.row_count, "
                    "t.account_count, t.masked_keys FROM ledger_totals t LEFT JOIN ledger_sort_codes s "
                    "ON s.company = t.company AND s.sort_code = t.sort_code WHERE t.company = %s AND t.month BETWEEN %s AND %s "
                    "ORDER BY t.month, t.sort_code", (company, first_day(first), first_day(last))).fetchall()
                months = conn.execute(
                    "SELECT to_char(month, 'YYYY-MM'), row_count, sort_codes, kept_lines, merged_codes, merged_state, "
                    "masked_keys, batch_9998_rows, batch_9998_debit, batch_9998_credit, parts, run_id, computed_at, "
                    "excluded_codes FROM ledger_months WHERE company = %s AND month BETWEEN %s AND %s ORDER BY month",
                    (company, first_day(first), first_day(last))).fetchall()
        finally:
            conn.close()
    return {
        "lines": [{"month": m, "sort_code": code, "name": MERGED_NAME if code == MERGED_CODE else name,
                   "merged": code == MERGED_CODE, "debit": _money(debit), "credit": _money(credit), "rows": rows,
                   "accounts": accounts, "masked_keys": masked}
                  for m, code, name, debit, credit, rows, accounts, masked in lines],
        "months": {m: {"rows": rows, "sort_codes": codes, "kept_lines": kept, "merged_codes": merged_codes,
                       "merged": merged, "masked_keys": masked, "batch_9998_rows": b_rows,
                       "batch_9998_debit": _money(b_debit), "batch_9998_credit": _money(b_credit), "parts": parts,
                       "run_id": run_id, "computed_at": at.isoformat(timespec="seconds") if at else None,
                       "excluded_codes": sorted(excluded or ())}
                   for m, rows, codes, kept, merged_codes, merged, masked, b_rows, b_debit, b_credit, parts, run_id, at,
                   excluded in months},
    }


def glance(cur, company: str) -> dict:
    """For the public /health, on its cursor: the last run's times, whether it was ok and why not (closed words), and the
    months held. Never a total, never a count of rows or lines."""
    cur.execute("SELECT started_at, finished_at, ok, reasons FROM ledger_runs WHERE company = %s ORDER BY run_id DESC LIMIT 1",
                (company,))
    row = cur.fetchone()
    cur.execute("SELECT to_char(month, 'YYYY-MM') FROM ledger_months WHERE company = %s ORDER BY month", (company,))
    months = [r[0] for r in cur.fetchall()]
    last = None if row is None else {
        "started_at": row[0].isoformat(timespec="seconds") if row[0] else None,
        "finished_at": row[1].isoformat(timespec="seconds") if row[1] else None, "ok": row[2], "reasons": list(row[3] or [])}
    return {"last_run": last, "months": months}


def read_revenue(url: str, company: str, first: str, last: str, connect_timeout_s: int = CONNECT_TIMEOUT_S) -> dict:
    """The revenue accounts of the months from `first` to `last` ("YYYY-MM"), in ONE repeatable-read transaction on a
    connection of its own: per month the codes read whole, its counts and batch 9998 apart, and per account its sort code,
    key, name, debit, credit and rows. A month the table does not hold is absent: never read, never zero. Money as text."""
    with _guard():
        conn = _connect(url, autocommit=True, connect_timeout_s=connect_timeout_s)
        try:
            with conn.transaction():
                conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
                conn.execute(f"SET LOCAL statement_timeout = {STATEMENT_TIMEOUT_MS}")
                held = revenue_rows(conn, company, first_day(first), first_day(last))
        finally:
            conn.close()
    return held


def revenue_rows(conn, company: str, first: date, last: date) -> dict:
    """The revenue table's months and accounts from `first` to `last` (first days), on `conn` inside the caller's
    transaction (the desk reads them in its own snapshot): see read_revenue."""
    accounts = conn.execute(
        "SELECT to_char(month, 'YYYY-MM'), sort_code, account_key, name, debit, credit, row_count FROM "
        "ledger_revenue_accounts WHERE company = %s AND month BETWEEN %s AND %s ORDER BY month, sort_code, account_key",
        (company, first, last)).fetchall()
    months = conn.execute(
        "SELECT to_char(month, 'YYYY-MM'), codes, row_count, account_count, batch_9998_rows, batch_9998_debit, "
        "batch_9998_credit, parts, run_id, computed_at FROM ledger_revenue_months WHERE company = %s AND month BETWEEN %s "
        "AND %s ORDER BY month", (company, first, last)).fetchall()
    return {
        "months": {m: {"codes": sorted(codes or ()), "rows": rows, "accounts": count, "batch_9998_rows": b_rows,
                       "batch_9998_debit": _money(b_debit), "batch_9998_credit": _money(b_credit), "parts": parts,
                       "run_id": run_id, "computed_at": at.isoformat(timespec="seconds") if at else None}
                   for m, codes, rows, count, b_rows, b_debit, b_credit, parts, run_id, at in months},
        "accounts": [{"month": m, "sort_code": code, "key": key, "name": name, "debit": _money(debit),
                      "credit": _money(credit), "rows": rows}
                     for m, code, key, name, debit, credit, rows in accounts],
    }


def revenue_glance(cur, company: str) -> dict:
    """For the public /health, on its cursor: the last revenue run's times, whether it was ok and why not (closed words),
    and the months held. Never a total, never an account."""
    cur.execute("SELECT started_at, finished_at, ok, reasons FROM ledger_revenue_runs WHERE company = %s AND trigger <> %s "
                "ORDER BY run_id DESC LIMIT 1", (company, DRY))
    row = cur.fetchone()
    cur.execute("SELECT to_char(month, 'YYYY-MM') FROM ledger_revenue_months WHERE company = %s ORDER BY month", (company,))
    months = [r[0] for r in cur.fetchall()]
    last = None if row is None else {
        "started_at": row[0].isoformat(timespec="seconds") if row[0] else None,
        "finished_at": row[1].isoformat(timespec="seconds") if row[1] else None, "ok": row[2], "reasons": list(row[3] or [])}
    return {"last_run": last, "months": months}
