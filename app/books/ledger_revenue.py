"""The ledger report's revenue accounts, per account and month (ADR-0206 in the docs repo; the summary-tab spec §12.4, slice
2; migrations/009_ledger_revenue.sql): what closes the month's revenue report to profit and loss.

The month's revenue report (app/desk/revenue.py, slice 1) is built from the documents, so its total is theirs. Profit and
loss is the books' revenue accounts, read here from the same report B3 reads ("כרטסת לאנליזה", WIZ_LEDGER_REPORT), and the
desk says the gap between the two on a line of its own (ADR-0206 §7).

What a run keeps, per company, month (by "תאריך", as B3) and account of a revenue code: the account's key, its name ("שם
חשבון", cleaned like any text from the books, spec §3.4), its sort code, its debit and credit totals and its rows. Never
kept: a row's details, a reference, a counter-account, a cost code, or a row - the rows live in the run's memory only
(ADR-0187 §3), read, summed and dropped.

1. **Which codes** (§1): LEDGER_REVENUE_CODES, an explicit comma list (a Replit Secret), never a name or a range
   (`ledger_totals.revenue_codes`). Until it is set nothing is read (`revenue_codes_not_set`). A code on the salary list
   too, or more than MAX_REVENUE_CODES of them, makes it bad (`revenue_codes_bad`), and a salary list that cannot be read
   stops the run too (`salary_codes_bad`): the overlap could not be checked. A salary list not set yet stops nothing (§2).
2. **How** (§2): each code alone (the report's sort-code cut from and to the same code, verified live on 29.11) and each
   month alone. No row of another code is asked for, so no salary row is read.
3. **The company's accounts only** (§4): a row whose key the copy's cleaning would not keep whole
   (`ledger_totals.storable_key`: a mask, six digits or more, nothing at all) may be a card keyed by an ID number: the
   month is refused (`personal_key`), nothing is stored, and the key is never said, only counted (`personal_keys`). The
   database refuses such a key too. The dry listing (`listing`) shows each code's accounts, key and name, never an amount,
   so a person checks before the first run that no one's card is among them.
4. **Whole or nothing** (§5): a month is replaced whole in one transaction (LedgerStore.replace_revenue_month), and only
   when every code was read whole: every row readable (`unreadable`), inside the month and the code asked (`outside`),
   the columns read carried (`columns`), and each code's answer under SPLIT_AT rows and the report's `limit` (`cut`: one
   code is not split further). A code that answers no row for a month the store holds rows of that code for is doubted,
   and the month with it (`emptied`, its codes in `emptied_codes`; the review of 09.12: each code is its own call, so a
   month of other codes would hide one lost); so is a month answering none at all, held by the same list. A code really
   emptied (its entries moved to another code) is let through by a run without it, then a run with it again. There is no
   balance test: these rows are one side of their transactions. Their check is the gap line against the documents. Rows
   finer than an agora are counted (`fine_rows`), so the first live run says whether the page's sums can round apart.
5. **Batch 9998** (the transfer at the end of a year or a quarter, which zeroes the revenue accounts) is counted apart, its
   rows and totals per month, and never enters an account's sums (ADR-0187 §5).
6. **B3's merged line** (§6): a month B3 holds without leaving out every code of the list, by its own run, is refused
   (`ledger_month_stale`, its codes said in `stale_codes`) until B3 computes it again, checked before the month is read
   and again inside the replacing transaction; B3 leaves out the list's codes and every code this table holds for the
   month (app/books/ledger_totals.py), and reads the latter again in its own transaction. A month refused so that holds a
   code the list no longer names is let go of (`dropped`): kept, a code moved to the salary list would hold B3 off the
   month and the run off it for good (the review of 09.12). Both runs take the same lock (LedgerStore.session), and each
   replacing transaction the month's own: one writes a month at a time.
7. **A list is listed before it is stored** (§4): a run stores nothing until one dry listing of exactly its codes, of
   every month it runs, ended whole (`revenue_codes_not_listed`; the listing's row in the run log, its months and codes
   only). So a code typed into the list by mistake - a salary code while LEDGER_SALARY_CODES is not set, which the overlap
   test cannot see - shows its accounts' names to a person before any of its sums is kept (the review of 09.12). A listing
   that named no account (a quiet or a future month) showed no name, and is not whole; nor does a listing of other months
   let a run store these (the review of 13.12).

The answers are counts and closed words, and the codes (categories); no message here carries a value of a row. The sums are
read behind the sync key (GET /api/books/revenue/accounts) and by the desk, to members of both charge boards only.
"""

from __future__ import annotations

import time
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Callable, Optional

from ..wizcloud import MIN_CALL_S, DeadlineReached, WizError
from .ledger import (CREDIT_CAPTION, DATE_CAPTION, DEBIT_CAPTION, SORT_CAPTION, Definition, _empty, _month_of, _vendor_in,
                     find_rows, month_bounds, month_parameters, vendor_word)
from .ledger_totals import (BATCH_CAPTION, KEY_CAPTION, MARGIN_S, MAX_REVENUE_CODES, SPLIT_AT, TRANSFER_BATCH, Batch,
                            _best, _caller, _definition, _Reader, identity, key_text, money_of, name_of, revenue_codes,
                            salary_codes, sort_of, storable_key, whole_of)

AGORA = Decimal("0.01")
# The columns read, by caption (the live answer's keys, 26.11). The name is optional: without it an account has none.
NAME_CAPTION = "שם חשבון"
NEEDED = (DATE_CAPTION, KEY_CAPTION, SORT_CAPTION, DEBIT_CAPTION, CREDIT_CAPTION, BATCH_CAPTION)
OPTIONAL = (NAME_CAPTION,)
# The fields a row is unreadable in, as closed words. A key that cannot be read is `personal_key`, not unreadable.
FIELDS = ("date", "sort_code", "debit", "credit", "batch")
CODES_STATES = ("set", "missing", "bad", "salary_bad")  # what /health says of LEDGER_REVENUE_CODES, never the list
MONTH_REASONS = ("ledger_month_stale", "personal_key", "cut", "out_of_time", "wizcloud", "bad_answer", "columns",
                 "unreadable", "outside", "emptied", "store")
LIST_REASONS = ("revenue_codes_not_set", "revenue_codes_bad", "salary_codes_bad")
RUN_REASONS = (("bad_request", "not_set", "bad_definition", "no_limit") + LIST_REASONS + ("revenue_codes_not_listed",
               "crashed") + MONTH_REASONS)
LISTED_WITH = ("personal_key",)  # a month refused only so still lists the accounts it read, in the dry listing


@dataclass(frozen=True)
class Account:
    """One account of a revenue code in one month: what is stored."""

    sort_code: int
    key: str
    name: Optional[str]
    debit: Decimal
    credit: Decimal
    rows: int

    def __repr__(self) -> str:  # never a key, a name or a total: a repr reaches tracebacks
        return f"Account(rows={self.rows})"


@dataclass(repr=False)
class RevenueMonth:
    """One month of a run: what is stored (the accounts, batch 9998) and what is said (`answer`, counts only)."""

    month: str
    codes: tuple = ()
    stored: bool = False
    reason: Optional[str] = None
    kind: Optional[str] = None  # WizCloud's KINDS word, with reason "wizcloud"
    vendor: Optional[str] = None  # the vendor's documented word, when it said one
    cut: bool = False
    parts: int = 0  # report calls: one per code asked, at most
    rows: int = 0  # every row read inside the month and its code, batch 9998's too
    personal_keys: int = 0  # distinct keys the map may not keep: counted, never said
    unreadable: Counter = field(default_factory=Counter)
    outside: int = 0
    stale_codes: list = field(default_factory=list)  # with ledger_month_stale: the codes B3's month did not leave out
    dropped: bool = False  # with ledger_month_stale: the month held was let go of, a code of it no longer listed
    emptied_codes: list = field(default_factory=list)  # with emptied: the codes held by rows that answered none
    fine_rows: int = 0  # rows whose debit or credit is finer than an agora: counted
    accounts: list = field(default_factory=list)  # Account, sorted by code and key
    batch: Batch = field(default_factory=Batch)
    computed: bool = False
    # In memory only, for the dry listing: per code, each storable key with its names, and the identities of the keys the
    # map may not keep (the class's repr says none of them)
    listed: dict = field(default_factory=dict)
    masked: dict = field(default_factory=dict)

    def __repr__(self) -> str:
        return f"RevenueMonth({self.month}, stored={self.stored}, reason={self.reason}, parts={self.parts})"

    def refuse(self, reason: str, **counts) -> "RevenueMonth":
        assert reason in MONTH_REASONS, reason
        self.reason = reason
        self.stored = False
        for name, value in counts.items():
            setattr(self, name, value)
        return self

    def drop(self) -> None:
        """Forget what was read (the accounts, their keys and names, the totals): the answer keeps its counts."""
        self.accounts, self.listed, self.masked, self.batch = [], {}, {}, Batch(rows=self.batch.rows)

    def answer(self) -> dict:
        out = {"stored": self.stored, "reason": self.reason, "cut": self.cut, "parts": self.parts, "rows": self.rows,
               "accounts": len(self.accounts) if self.computed else None, "personal_keys": self.personal_keys,
               "batch_9998_rows": self.batch.rows}
        if self.kind is not None:
            out["kind"] = self.kind
        if self.vendor is not None:
            out["vendor"] = self.vendor
        if self.unreadable:
            out["unreadable"] = {word: self.unreadable[word] for word in FIELDS if self.unreadable.get(word)}
        if self.outside:
            out["outside"] = self.outside
        if self.stale_codes:
            out["stale_codes"] = list(self.stale_codes)
        if self.dropped:
            out["dropped"] = True
        if self.emptied_codes:
            out["emptied_codes"] = list(self.emptied_codes)
        if self.fine_rows:
            out["fine_rows"] = self.fine_rows
        return out


Call = Callable[[list, float], object]


def read_month(call: Call, definition: Definition, month: str, codes: list, deadline: float,
               clock: Callable[[], float] = time.monotonic) -> RevenueMonth:
    """One month of the revenue codes, each code read alone and summed by account in memory: a RevenueMonth computed whole,
    or refused with its reason (MONTH_REASONS). `call(parameters, deadline)` runs the report. The rows are dropped as they
    come. A month refused only for a key that may not be kept is still computed (`computed`): the dry listing lists it,
    and a run never stores it."""
    result = RevenueMonth(month, tuple(codes))
    first = month_bounds(month)[0]
    asked = (first.year, first.month)
    sums: dict = {}  # (code, storable key) -> [Counter of names, debit, credit, rows]: batch 9998 apart
    storable: dict = {}  # raw key -> its storable form or None: the cleaning runs once a key
    cleaned: dict = {}  # a name as it came -> cleaned
    batch = [0, Decimal(0), Decimal(0)]
    for code in codes:
        if deadline - clock() <= MIN_CALL_S + MARGIN_S:
            return result.refuse("out_of_time")
        result.parts += 1
        try:
            answer = call(month_parameters(definition, month, code, code), deadline)
        except DeadlineReached:
            return result.refuse("out_of_time")
        except WizError as exc:
            word = vendor_word(exc.message)
            if word == "data_not_found":
                continue  # the code carried no row this month
            return result.refuse("wizcloud", kind=exc.kind, vendor=word)
        rows = find_rows(answer)[0]
        if rows is None:
            word = _vendor_in(answer)
            if word == "data_not_found":
                continue
            return result.refuse("bad_answer", vendor=word)
        del answer
        if not rows:
            continue
        reader = _Reader(rows, definition, NEEDED, OPTIONAL)
        if reader.missing():
            return result.refuse("columns")
        if len(rows) >= min(definition.limit, SPLIT_AT):  # at the limit, or at a cap of the vendor's own: may be cut
            return result.refuse("cut", cut=True)
        for row in rows:
            when = reader.get(DATE_CAPTION, row)
            month_of = _month_of(when)[1] if isinstance(when, str) else None
            row_code = sort_of(reader.get(SORT_CAPTION, row))
            debit = money_of(reader.get(DEBIT_CAPTION, row))
            credit = money_of(reader.get(CREDIT_CAPTION, row))
            cell = reader.get(BATCH_CAPTION, row)
            number = None if _empty(cell) else whole_of(cell)
            bad = [word for word, value in zip(FIELDS[:4], (month_of, row_code, debit, credit)) if value is None]
            if number is None and not _empty(cell):
                bad.append("batch")
            if bad:
                result.unreadable.update(bad)
                continue
            if month_of != asked or row_code != code:
                result.outside += 1
                continue
            result.rows += 1
            if debit != debit.quantize(AGORA) or credit != credit.quantize(AGORA):
                result.fine_rows += 1
            raw = key_text(reader.get(KEY_CAPTION, row))
            if raw is not None and raw not in storable:
                storable[raw] = storable_key(raw)
            kept = None if raw is None else storable[raw]
            if kept is None:  # may be a card keyed by an ID number: counted, never kept or said
                result.masked.setdefault(code, set()).add("" if raw is None else identity(raw))
                continue
            names = result.listed.setdefault(code, {}).setdefault(kept, Counter())
            name = reader.get(NAME_CAPTION, row)
            if not _empty(name):
                text = str(name)
                if text not in cleaned:
                    cleaned[text] = name_of(name)
                if cleaned[text]:
                    names[cleaned[text]] += 1
            if number == TRANSFER_BATCH:
                batch[0] += 1
                batch[1] += debit
                batch[2] += credit
                continue
            entry = sums.setdefault((code, kept), [names, Decimal(0), Decimal(0), 0])
            entry[1] += debit
            entry[2] += credit
            entry[3] += 1
        del rows, reader
    result.personal_keys = sum(len(who) for who in result.masked.values())
    if result.unreadable:
        return result.refuse("unreadable")
    if result.outside:
        return result.refuse("outside")
    result.accounts = [Account(code, key, _best(names) if names else None, debit, credit, rows)
                       for (code, key), (names, debit, credit, rows) in sorted(sums.items())]
    result.batch = Batch(*batch)
    result.computed = True
    if result.personal_keys:
        return result.refuse("personal_key")
    return result


# ---- the run -------------------------------------------------------------------------------------------------------------


def _reasons(words) -> list:
    words = set(words)
    return [word for word in RUN_REASONS if word in words]


def codes_state(revenue_text: Optional[str], salary_text: Optional[str]) -> str:
    """What /health says of LEDGER_REVENUE_CODES: "set", "missing", "bad" (a code on the salary list too is bad) or
    "salary_bad" (a salary list that cannot be read: every run refuses then, the review of 09.12) - the desk's state, so
    the two never differ. Never the list."""
    return desk_codes(revenue_text, salary_text)[0]


# what the desk calls a list a run refuses (app/desk/revenue_pl.py rule 1)
DESK_STATES = {"revenue_codes_not_set": "missing", "revenue_codes_bad": "bad", "salary_codes_bad": "salary_bad"}


def desk_codes(revenue_text: Optional[str], salary_text: Optional[str]) -> tuple:
    """(state, codes) for the desk: "set" and the codes, sorted, exactly as a run reads them; or "missing", "bad" or
    "salary_bad" and none - the run's own refusals (`_codes`), so the desk never shows a month by a list a run refuses."""
    codes, refused = _codes(revenue_text, salary_text)
    if refused is None:
        return "set", codes
    return DESK_STATES[refused["reasons"][0]], []


def _codes(revenue_text: Optional[str], salary_text: Optional[str]) -> tuple:
    """(the revenue codes, sorted; None), or (None, the answer of a run that cannot run)."""
    salary_state, salary = salary_codes(salary_text)
    if salary_state == "bad":
        return None, {"ok": False, "skipped": False, "reasons": ["salary_codes_bad"], "months": {},
                      "detail": "LEDGER_SALARY_CODES cannot be read, so a revenue code on it could not be told"}
    state, codes = revenue_codes(revenue_text, salary)
    if state == "missing":
        return None, {"ok": False, "skipped": False, "reasons": ["revenue_codes_not_set"], "months": {},
                      "detail": "LEDGER_REVENUE_CODES is not set (a Replit Secret: the revenue sort codes, a comma list)"}
    if state == "bad":
        return None, {"ok": False, "skipped": False, "reasons": ["revenue_codes_bad"], "months": {},
                      "detail": f"LEDGER_REVENUE_CODES is not a list of sort codes, names more than {MAX_REVENUE_CODES}, "
                                "or names a code of LEDGER_SALARY_CODES"}
    return sorted(codes), None


def _one_month(held, client, definition: Definition, company: str, run_id: int, month: str, codes: list, deadline: float,
               clock: Callable[[], float]) -> RevenueMonth:
    from .ledger_store import LedgerStoreError

    try:
        excluded = held.totals_excluded(company, month)
        if excluded is not None and not set(codes) <= excluded:  # B3 holds the month with one of the codes in its lines
            dropped = held.drop_unlisted_revenue(company, month, codes)
            return RevenueMonth(month, tuple(codes)).refuse("ledger_month_stale", stale_codes=sorted(set(codes) - excluded),
                                                            dropped=dropped)
    except LedgerStoreError:
        return RevenueMonth(month, tuple(codes)).refuse("store")
    result = read_month(_caller(client, definition), definition, month, codes, deadline, clock)
    if result.reason is not None:
        return result
    try:
        kept = held.replace_revenue_month(company, run_id, result, budget_s=deadline - clock())
    except LedgerStoreError:
        kept = ("store", [])
    if kept is None:
        result.stored = True
    elif kept[0] == "ledger_month_stale":
        result.refuse(kept[0], stale_codes=list(kept[1]))
    elif kept[0] == "emptied":
        result.refuse(kept[0], emptied_codes=list(kept[1]))
    else:
        result.refuse(kept[0])
    return result


def run(client, store, company: str, months: list, text: Optional[str], deadline: float, trigger: str = "http",
        clock: Callable[[], float] = time.monotonic, revenue_text: Optional[str] = None,
        salary_text: Optional[str] = None) -> dict:
    """One run: each month asked, its revenue codes read whole and its accounts replaced, in order, inside the box
    (`deadline`, time.monotonic). Always a dict with `ok`, `skipped`, `reasons` (RUN_REASONS), the codes read and per
    month its counts (RevenueMonth.answer). `store` is a LedgerStore: a run of the company's, B3's or this one's, holds its
    lock, and a second one is skipped. No session is opened for a run that cannot run."""
    definition, refused = _definition(text)
    if refused is not None:
        return refused
    codes, refused = _codes(revenue_text, salary_text)
    if refused is not None:
        return refused
    with store.session(company) as held:
        if held is None:
            return {"ok": True, "skipped": True, "reasons": [], "months": {},
                    "detail": "another ledger run of this company is in progress"}
        run_id = held.start_revenue_run(company, trigger, months, codes)
        out: dict = {}
        try:
            if not held.listed(company, codes, months):  # rule 7: no dry listing of these codes and months ended whole
                held.finish_revenue_run(run_id, False, ["revenue_codes_not_listed"])
                return {"ok": False, "skipped": False, "reasons": ["revenue_codes_not_listed"], "run_id": run_id,
                        "codes": codes, "months": {},
                        "detail": "no dry listing of these codes and months ended whole: run it with \"dry\": true for "
                                  "these months, read the names"}
            with client.connection():
                for month in months:
                    result = _one_month(held, client, definition, company, run_id, month, codes, deadline, clock)
                    out[month] = result.answer()
                    result.drop()
        except Exception as exc:
            try:
                held.finish_revenue_run(run_id, False, ["crashed"], f"the run stopped on {type(exc).__name__}")
            except Exception:  # noqa: BLE001 - the run's own error is the one said
                pass
            raise
        reasons = _reasons(answer["reason"] for answer in out.values() if answer["reason"])
        ok = not reasons
        held.finish_revenue_run(run_id, ok, reasons)
    return {"ok": ok, "skipped": False, "reasons": reasons, "run_id": run_id, "codes": codes, "months": out}


def listing(client, months: list, text: Optional[str], deadline: float, clock: Callable[[], float] = time.monotonic,
            revenue_text: Optional[str] = None, salary_text: Optional[str] = None, store_url: Optional[str] = None,
            company: Optional[str] = None) -> dict:
    """The dry listing (ADR-0206 §4): the revenue codes read for those months the way a run reads them, and nothing of
    them stored, logged or kept. Per code: its accounts, each by its key and its name - the company's accounts, which a
    person checks before the first run, so that no one's card is among them - and how many keys the map may not keep
    (counted, never said). Never an amount. A month that cannot be read whole says why and lists nothing; one refused only
    for a key that may not be kept lists the accounts it read beside that count. With a database (`store_url`), its row in
    the run log - months, codes, whether every month was listed and an account named (`whole`) - is what lets a run
    store this list for those months (rule 7); `recorded` says whether it was written."""
    definition, refused = _definition(text)
    if refused is not None:
        return {**refused, "dry": True}
    codes, refused = _codes(revenue_text, salary_text)
    if refused is not None:
        return {**refused, "dry": True}
    seen: dict = {code: {} for code in codes}  # code -> storable key -> Counter of names
    masked: dict = {code: set() for code in codes}
    out: dict = {}
    with client.connection():
        for month in months:
            result = read_month(_caller(client, definition), definition, month, codes, deadline, clock)
            if result.computed and result.reason in (None,) + LISTED_WITH:
                for code, keys in result.listed.items():
                    for key, names in keys.items():
                        seen[code].setdefault(key, Counter()).update(names)
                for code, who in result.masked.items():
                    masked[code].update(who)
            answer = result.answer()
            out[month] = {"read": result.reason is None, **{k: answer[k] for k in (
                "reason", "cut", "parts", "rows", "accounts", "personal_keys", "kind", "vendor", "unreadable", "outside")
                if k in answer}}
            result.drop()
    listed = [{"sort_code": code, "accounts": [{"key": key, "name": _best(names) if names else None}
                                               for key, names in sorted(seen[code].items())],
               "personal_keys": len(masked[code])} for code in codes]
    seen.clear()
    masked.clear()
    reasons = _reasons(answer["reason"] for answer in out.values() if answer["reason"])
    whole = (bool(out) and all(answer["reason"] in (None,) + LISTED_WITH for answer in out.values())
             and any(code["accounts"] for code in listed))  # rule 7: a listing that named no account showed no name
    answer = {"ok": not reasons, "dry": True, "reasons": reasons, "whole": whole, "codes": listed, "months": out}
    if store_url and company:
        from .ledger_store import LedgerStoreError, record_listing

        try:
            record_listing(store_url, company, months, codes, whole, reasons)
            answer["recorded"] = True
        except LedgerStoreError:
            answer["recorded"] = False
    return answer
