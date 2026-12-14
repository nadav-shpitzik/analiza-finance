"""The matches of the customers' cards (FR-L9 restated, ADR-0211 in the docs repo; backlog 0301 R-B): what the books say
paid an invoice when its receipt names no invoice.

"התאמות לקוחות לאנליזה" (R-B) is a ledger report Chava built (14.12) of the customers' cards, sort code 106
(MATCHES_SORT_CODE), with the column "מספר התאמה - ניתוח כרטיסים". Rows of one account that share that number are one match,
recorded in Hashavshevet by the bookkeeper or by its own pairing: the books' assertion (`books_asserted`) that those rows
settle one another. Its External file is the Replit Secret WIZ_MATCHES_REPORT (never in git: this repository is public),
read by app/books/ledger.py's `load_definition` - the same four parameters as B3's report.

THE READING (`read_year`, `run`): each year alone, from MATCHES_FIRST_YEAR (2025: a match of a 2026 invoice is read whole)
to the current year in Israel's time, the sort-code cut from and to 106. A part of SPLIT_AT rows or more, or at the report's
limit, may be cut by a cap of the vendor's own (B3's rule, ledger_totals): it is split by months at its middle, down to one
month (`cut` past that, or past MAX_PARTS calls). A year is read whole or the run stores nothing: every row readable
(`unreadable`, by field), inside its period and sort code (`outside`), the columns carried (`columns`). What is kept per row
(app/books/matches_store.py, migrations/010): the account's key, the day, the movement type as it came - NULL, which is how
the report says a receipt (read live 14.12: 261 rows, every one a credit; the journal's rows come as '' and with a
reference), kept apart from '' - the reference (a document number up to five digits; REF_MASK for a longer one, which the
copy's cleaning would mask too and may be an ID number: never stored; the review of 14.12), the debit, the credit and the
match number. A card whose key the copy's cleaning would not keep whole (`ledger_totals.storable_key`: masked, six digits or
more, empty) may be a person's: its rows are dropped, counted (`personal_keys`, distinct, never said) and never kept - no
match spans two accounts (read live 14.12: none of 295), so no match is cut by it - and only the references they carried are
kept, apart (`dropped_refs`), for rule 5. A month the store holds rows of that answers none is doubted (`emptied`, the
store's check: a part of a split year answered "not found" is no rows, so a year with rows proves nothing of its months;
the review of 14.12).

THE RULE (`kind_of`, `Match`, `MatchBook`), FR-L9 restated:
1. A row is an **invoice** when its type is "חל", it is a debit above zero and its reference is a document number; a
   **receipt** when its type and its reference are both empty (null) and it is a credit above zero; a **credit** when its
   type is "חז"; a **journal** row when its type is '' (an empty word); anything else is **other**. Nothing is guessed:
   a negative invoice row, an invoice-receipt's receipt half (it carries the number) or a type the rule does not know is
   "other".
2. A match is used only when it **balances**: its debits and credits net to zero, to the agora. One that does not (a part
   of it before the first year read, or cut) is counted and says nothing.
3. A balanced match of invoices and receipts only, at least one of each, **pays** each of its invoices in full.
4. A balanced match with an invoice, no receipt and a row that is no journal line (a credit note, a negative invoice row,
   an invoice-receipt's receipt half, a type the rule does not know) **closes** its invoices without money: nothing marks
   them paid, whatever a receipt names (app/desk/b2b_paid.py). An invoice row whose reference is no document number is
   such a row too, so with one a match of invoices and journal lines closes rather than moves: a mark missed, never one
   made (the review of 14.12, finding 8; `test_review_*` pins it).
4b. A balanced match of invoices and journal lines only **moves** its invoices: it says neither paid nor cancelled, so it
   marks nothing and blocks nothing (a receipt that names such an invoice reads as if the match were not there). Read live
   14.12 (ADR-0211): of the 21 journal lines that closed an invoice from 27.11.2025, 19 moved it whole to another
   customer's card, 13 of them matched there with a receipt, and 2 were against a bank. A known limit: an invoice cancelled
   by a journal line, its refund a journal line too, reads as a move, and a receipt that names it marks it; none was read
   live (14.12); one read would be a question for Chava, not yet asked (ADR-0211).
4c. A balanced match that holds an invoice-receipt's invoice row with a credit note, or with a row that is no invoice
   row and carries no number of an invoice row in it, **credits** it: settled without money, so it does not pay itself
   (`credited`; the review of 14.12, finding 1). Its own receipt half carries its number, so its own halves never credit it
   (read live 14.12: three invoice-receipts matched with their halves in one match, which closes).
5. An invoice is judged by a match only when its number is on one row of the whole reading: a number two rows carry, of
   any type, is not certain - a row dropped with its card included (`dropped_refs`; the review of 14.12, finding 6).
6. A receipt is found in the reading by its card, its amount to the agora and its day (`receipt_rows`): R-B's receipt
   rows carry no number, and a receipt's value date is the day of its row (read live 14.12: 163 of 163 receipts whose
   card holds a receipt row of their amount); with no row of it on its day, any of its card and amount within
   RECEIPT_NEAR_DAYS. app/desk/b2b_paid.py rule 3c uses it so that one receipt never pays two invoices, once by its text
   and once by a match.

Nothing here keeps or says a value of a row: the run's answers are counts and closed words (and the years); the rows are
read by the desk (app/desk/b2b_paid.py, to B2B Charge's members only) and by nothing else.
"""

from __future__ import annotations

import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Callable, Iterable, Optional

from ..wizcloud import MIN_CALL_S, DeadlineReached, WizError
from .clean import MASK_DIGITS, clean
from .ledger import (_ABSENT, CREDIT_CAPTION, DATE_CAPTION, DATE_FORMS, DEBIT_CAPTION, SORT_CAPTION, Definition,
                     DefinitionError, _empty, _vendor_in, find_rows, load_definition, period_parameters, vendor_word)
from .ledger_totals import (KEY_CAPTION, MARGIN_S, MAX_PARTS, SPLIT_AT, _Reader, identity, key_text, money_of, sort_of,
                            storable_key, whole_of)

# The columns read, by caption (Chava's file, 14.12). The bank's match ("מספר התאמה - התאמות בנקים") and the transaction
# number are not read.
REF_CAPTION = "אסמכתא 1"
TYPE_CAPTION = "סוג תנועה"
MATCH_CAPTION = "מספר התאמה - ניתוח כרטיסים"
NEEDED = (DATE_CAPTION, KEY_CAPTION, SORT_CAPTION, TYPE_CAPTION, DEBIT_CAPTION, CREDIT_CAPTION, REF_CAPTION, MATCH_CAPTION)
# The fields a row is unreadable in, as closed words
FIELDS = ("date", "sort_code", "key", "type", "debit", "credit", "reference", "match")
# A reference of more digits is never kept (REF_MASK): the copy's cleaning keeps a number of six digits or more only in a
# known shape, and a reference has none to judge (the review of 14.12: R-B carries references of six to nine digits on
# rows of other sort codes, and of eight and nine on journal rows of the customers' cards). Judged by the digits as they
# came, so a reference that leads with a zero is not cut short into one that fits.
REF_DIGITS_MAX = MASK_DIGITS - 1
REF_MASK = "#"
AGORA = Decimal("0.01")
# Rule 6: a receipt whose own row is not on its day is looked for this many days either side of it
RECEIPT_NEAR_DAYS = 31
TYPE_MAX = 16
HALF_AGORA = Decimal("0.005")

YEAR_REASONS = ("cut", "out_of_time", "wizcloud", "bad_answer", "columns", "unreadable", "outside")
RUN_REASONS = ("bad_request", "not_set", "bad_definition", "no_limit", "crashed", "emptied", "store") + YEAR_REASONS

# The rule's words (the module's docstring, rule 1)
INVOICE_TYPE, CREDIT_TYPE, JOURNAL_TYPE = "חל", "חז", ""
INVOICE, RECEIPT, CREDIT, JOURNAL, OTHER = "invoice", "receipt", "credit", "journal", "other"
KINDS = (INVOICE, RECEIPT, CREDIT, JOURNAL, OTHER)

# What the desk may take of the reading held (rule 5): a reading is made nightly, so one night missed still counts and two
# do not. Older, the desk marks nothing by a match and blocks nothing by one, and says so in /health (`desk_state`).
STALE_S = 36 * 3600
DESK_STATES = ("absent", "error", "stale", "ok")


@dataclass(frozen=True)
class MatchRow:
    """One row of the reading, as it is kept."""

    key: str
    day: date
    entry_type: Optional[str]
    reference: Optional[str]
    debit: Decimal
    credit: Decimal
    match_no: Optional[int]

    def __repr__(self) -> str:  # never a key, a number or an amount: a repr reaches tracebacks
        return "MatchRow()"


# ---- one cell ------------------------------------------------------------------------------------------------------------


def day_of(value: Any) -> Optional[date]:
    """A row's "תאריך" as a day, in any of the forms ledger.py reads (live: "2026-01-05T00:00:00.000Z"), or None."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    for _word, pattern, order in DATE_FORMS:
        m = pattern.fullmatch(text)
        if not m:
            continue
        a, b, c = (int(m.group(i)) for i in (1, 2, 3))
        year, mon, day = (a, b, c) if order == "ymd" else (c, b, a)
        if year < 100:
            year += 2000
        try:
            return date(year, mon, day)
        except ValueError:
            return None
    return None


def type_of(value: Any) -> tuple:
    """(readable, the movement type): None as it came (a receipt's, rule 1), '' for an empty word (a journal's), or the
    word trimmed; unreadable when the row lacks the column, or the word is not one the cleaning keeps as it is."""
    if value is _ABSENT or isinstance(value, bool):
        return False, None
    if value is None:
        return True, None
    if isinstance(value, int):
        text = str(value)
    elif isinstance(value, str):
        text = value.strip()
    else:
        return False, None
    if len(text) > TYPE_MAX or (text and clean(text)[0] != text):
        return False, None
    return True, text


def reference_of(value: Any) -> tuple:
    """(readable, the reference): None when there is none (empty), the number of up to REF_DIGITS_MAX digits as they came,
    REF_MASK for a longer one (never kept: it may be an ID number); unreadable when the row lacks the column or it is not
    a number."""
    if value is _ABSENT:
        return False, None
    if _empty(value):
        return True, None
    number = whole_of(value)
    if number is None:
        return False, None
    digits = value.strip().lstrip("-") if isinstance(value, str) else str(abs(number))
    return True, (str(number) if len(digits) <= REF_DIGITS_MAX else REF_MASK)


def match_of(value: Any) -> tuple:
    """(readable, the match number): None for none (empty or 0); unreadable when the row lacks the column, or it is not
    a whole number at or above zero."""
    if value is _ABSENT:
        return False, None
    if _empty(value):
        return True, None
    number = whole_of(value)
    if number is None or number < 0:
        return False, None
    return True, (number or None)


# ---- one year ------------------------------------------------------------------------------------------------------------


@dataclass(repr=False)
class YearRead:
    """One year of a run: its rows (in memory until stored) and what is said of it (`answer`, counts only)."""

    year: int
    reason: Optional[str] = None
    kind: Optional[str] = None  # WizCloud's KINDS word, with reason "wizcloud"
    vendor: Optional[str] = None
    cut: bool = False
    parts: int = 0
    rows: list = field(default_factory=list)
    personal: set = field(default_factory=set)  # identities of the cards that may not be kept: counted, never said
    dropped_refs: set = field(default_factory=set)  # the references their rows carried (rule 5), each as a row keeps one
    unreadable: Counter = field(default_factory=Counter)
    outside: int = 0

    def __repr__(self) -> str:
        return f"YearRead({self.year}, reason={self.reason}, parts={self.parts})"

    def refuse(self, reason: str, **counts) -> "YearRead":
        assert reason in YEAR_REASONS, reason
        self.reason = reason
        for name, value in counts.items():
            setattr(self, name, value)
        return self

    def answer(self) -> dict:
        out = {"read": self.reason is None, "reason": self.reason, "cut": self.cut, "parts": self.parts,
               "rows": len(self.rows), "matched_rows": sum(1 for r in self.rows if r.match_no is not None),
               "personal_keys": len(self.personal)}
        if self.kind is not None:
            out["kind"] = self.kind
        if self.vendor is not None:
            out["vendor"] = self.vendor
        if self.unreadable:
            out["unreadable"] = {word: self.unreadable[word] for word in FIELDS if self.unreadable.get(word)}
        if self.outside:
            out["outside"] = self.outside
        return out


def _halves(first: date, last: date) -> Optional[list]:
    """A period of whole months split at a month near its middle, or None for one month (it cannot be split further)."""
    months = []
    y, m = first.year, first.month
    while (y, m) <= (last.year, last.month):
        months.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    if len(months) < 2:
        return None
    y, m = months[len(months) // 2]
    middle = date(y, m, 1)
    return [(first, middle - timedelta(days=1)), (middle, last)]


Call = Callable[[list, float], Any]


def read_year(call: Call, definition: Definition, year: int, sort_code: int, deadline: float,
              clock: Callable[[], float] = time.monotonic) -> YearRead:
    """One year of the customers' cards, read whole (the module's docstring), or refused with its reason (YEAR_REASONS).
    `call(parameters, deadline)` runs the report. A part that may be cut is split by months and its rows dropped."""
    result = YearRead(year)
    storable: dict = {}  # a raw key -> its kept form, or None: the cleaning runs once a key
    pending = [(date(year, 1, 1), date(year, 12, 31))]
    while pending:
        low, high = pending.pop(0)
        if result.parts >= MAX_PARTS:
            return result.refuse("cut", cut=True)
        if deadline - clock() <= MIN_CALL_S + MARGIN_S:
            return result.refuse("out_of_time")
        result.parts += 1
        try:
            answer = call(period_parameters(definition, low, high, sort_code, sort_code), deadline)
        except DeadlineReached:
            return result.refuse("out_of_time")
        except WizError as exc:
            word = vendor_word(exc.message)
            if word == "data_not_found":
                continue  # no row in the period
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
        reader = _Reader(rows, definition, NEEDED, ())
        if reader.missing():
            return result.refuse("columns")
        if len(rows) >= min(definition.limit, SPLIT_AT):  # at the limit, or at a cap of the vendor's own: may be cut
            halves = _halves(low, high)
            if halves is None:
                return result.refuse("cut", cut=True)
            pending[:0] = halves
            continue
        for row in rows:
            day = day_of(reader.get(DATE_CAPTION, row))
            code = sort_of(reader.get(SORT_CAPTION, row))
            debit = money_of(reader.get(DEBIT_CAPTION, row))
            credit = money_of(reader.get(CREDIT_CAPTION, row))
            type_ok, entry_type = type_of(reader.get(TYPE_CAPTION, row))
            ref_ok, reference = reference_of(reader.get(REF_CAPTION, row))
            match_ok, match_no = match_of(reader.get(MATCH_CAPTION, row))
            raw = reader.get(KEY_CAPTION, row)
            raw_key = None if raw is _ABSENT else key_text(raw)
            bad = [word for word, ok in zip(FIELDS, (day is not None, code is not None, raw_key is not None, type_ok,
                                                     debit is not None, credit is not None, ref_ok, match_ok)) if not ok]
            if bad:
                result.unreadable.update(bad)
                continue
            if not low <= day <= high or code != sort_code:
                result.outside += 1
                continue
            if raw_key not in storable:
                storable[raw_key] = storable_key(raw_key)
            kept = storable[raw_key]
            if kept is None:  # may be a person's card: counted, never kept or said - only its row's reference, for rule 5
                result.personal.add(identity(raw_key))
                if reference not in (None, REF_MASK):
                    result.dropped_refs.add(reference)
                continue
            result.rows.append(MatchRow(kept, day, entry_type, reference, debit, credit, match_no))
        del rows, reader
    if result.unreadable:
        return result.refuse("unreadable", rows=[], dropped_refs=set())
    if result.outside:
        return result.refuse("outside", rows=[], dropped_refs=set())
    return result


# ---- the rule (FR-L9 restated) -------------------------------------------------------------------------------------------


def _document_number(reference: Optional[str]) -> bool:
    return reference is not None and reference.isdigit() and int(reference) > 0


def kind_of(row: MatchRow) -> str:
    """The row's kind (the module's docstring, rule 1): one of KINDS."""
    if row.entry_type == INVOICE_TYPE and row.debit > 0 and row.credit == 0 and _document_number(row.reference):
        return INVOICE
    if row.entry_type is None and row.reference is None and row.credit > 0 and row.debit == 0:
        return RECEIPT
    if row.entry_type == CREDIT_TYPE:
        return CREDIT
    if row.entry_type == JOURNAL_TYPE:
        return JOURNAL
    return OTHER


@dataclass(repr=False)
class Match:
    """The rows of one account that share a match number (rules 2-4c)."""

    key: str
    number: int
    rows: list

    def __post_init__(self) -> None:
        self.kinds = Counter(kind_of(r) for r in self.rows)
        self.balanced = abs(sum((r.debit - r.credit for r in self.rows), Decimal(0))) < HALF_AGORA
        self.pays = self.balanced and set(self.kinds) == {INVOICE, RECEIPT}
        self.moves = self.balanced and set(self.kinds) == {INVOICE, JOURNAL}
        self.closes = self.balanced and INVOICE in self.kinds and RECEIPT not in self.kinds and not self.moves

    def __repr__(self) -> str:
        return f"Match(rows={len(self.rows)})"

    def invoices(self) -> list:
        return sorted((r.reference for r in self.rows if kind_of(r) == INVOICE), key=lambda n: (len(n), n))

    def receipts(self) -> list:
        return sorted((r for r in self.rows if kind_of(r) == RECEIPT), key=lambda r: (r.day, r.credit))

    def credits(self) -> bool:
        """Rule 4c: whether it settles an invoice row in it without money - balanced, with a credit note's row, or a row that
        is no invoice row and carries no number of one of its invoice rows (an invoice-receipt's own half carries its)."""
        if not self.balanced:
            return False
        own = set(self.invoices())
        return any(kind_of(r) == CREDIT or (kind_of(r) not in (INVOICE, RECEIPT, JOURNAL) and r.reference not in own)
                   for r in self.rows)


class MatchBook:
    """The reading as the rule reads it, once per computation: every match, every row by its reference (rule 5) - with the
    references the rows dropped with their cards carried (`dropped_refs`) - and every receipt row in a match by its card,
    amount and day (rule 6)."""

    def __init__(self, rows: Iterable[MatchRow], dropped_refs: Iterable[str] = ()):
        self.by_reference: dict = defaultdict(list)
        self.dropped_refs = frozenset(dropped_refs or ())
        self._receipt_rows: dict = defaultdict(list)
        groups: dict = defaultdict(list)
        for r in rows:
            if r.reference is not None and r.reference != REF_MASK:
                self.by_reference[r.reference].append(r)
            if r.match_no is not None:
                groups[(r.key, r.match_no)].append(r)
            if kind_of(r) == RECEIPT:
                self._receipt_rows[(identity(r.key), r.credit.quantize(AGORA))].append(r)
        self.matches = {k: Match(k[0], k[1], v) for k, v in groups.items()}

    def __repr__(self) -> str:
        return f"MatchBook(matches={len(self.matches)})"

    def _invoice_row(self, number: str, cards: set) -> Optional[MatchRow]:
        """The one row carrying `number` (rule 5), when it is an invoice row in a match on one of these cards."""
        held = self.by_reference.get(number) or []
        if len(held) != 1 or number in self.dropped_refs:
            return None
        row = held[0]
        if kind_of(row) != INVOICE or row.match_no is None or identity(row.key) not in cards:
            return None
        return row

    def paid(self, number: str, cards: set) -> Optional[tuple]:
        """(the invoice's row, its match) when a match on these cards pays it in full (rules 3 and 5); else None."""
        row = self._invoice_row(number, cards)
        if row is None:
            return None
        match = self.matches[(row.key, row.match_no)]
        return (row, match) if match.pays else None

    def closed(self, cards: set) -> set:
        """The numbers of every invoice row on these cards whose match closes it without money (rule 4) - any row, so a
        number on two rows is closed when either is."""
        return {r.reference for m in self.matches.values() if m.closes and identity(m.key) in cards
                for r in m.rows if kind_of(r) == INVOICE}

    def credited(self, cards: set) -> set:
        """The numbers of every invoice row on these cards whose match credits it (rule 4c) - any row, as `closed`. What an
        invoice-receipt in it may not say: that it paid itself (app/desk/b2b_paid.py rule 2)."""
        return {r.reference for m in self.matches.values() if identity(m.key) in cards and m.credits()
                for r in m.rows if kind_of(r) == INVOICE}

    def invoices(self, cards: set) -> list:
        """The numbers of the invoice rows on these cards that a match may pay."""
        return sorted({r.reference for (key, _), m in self.matches.items() if m.pays and identity(key) in cards
                       for r in m.rows if kind_of(r) == INVOICE}, key=lambda n: (len(n), n))

    def receipt_rows(self, card: Optional[str], amount: Any, day: Any) -> list:
        """Rule 6: the receipt rows on `card` of this amount, to the agora, on this day - where receipts of the books with
        them sit in the reading - in a match or not; and when none is on that day, every one within RECEIPT_NEAR_DAYS of it
        (never seen live: a receipt's own row was on its day 163 times of 163, 14.12 - a value date and an entry's day may
        yet differ, and a payment is never counted twice for it)."""
        if card is None or not isinstance(amount, Decimal) or not amount.is_finite() or not isinstance(day, date):
            return []
        rows = self._receipt_rows.get((card, amount.quantize(AGORA))) or []
        return [r for r in rows if r.day == day] or [r for r in rows if abs((r.day - day).days) <= RECEIPT_NEAR_DAYS]

    def match_of(self, row: MatchRow) -> Optional[Match]:
        """The match a row is in, or None."""
        return None if row.match_no is None else self.matches.get((row.key, row.match_no))


def counts(rows: list, dropped_refs: Iterable[str] = ()) -> dict:
    """What the rule makes of a reading, in counts only (the run's answer, for the first live read and /check): rows by
    kind, matches, balanced, paying, closing, moving and crediting, and the invoices a match pays, of one row (rule 5) or
    not."""
    book = MatchBook(rows, dropped_refs)
    paying = [m for m in book.matches.values() if m.pays]
    numbers = [n for m in paying for n in m.invoices()]
    one = [n for n in numbers if len(book.by_reference.get(n) or []) == 1 and n not in book.dropped_refs]
    return {"rows": len(rows), "by_kind": {k: v for k, v in Counter(kind_of(r) for r in rows).items()},
            "matches": len(book.matches), "balanced": sum(1 for m in book.matches.values() if m.balanced),
            "paying": len(paying), "closing": sum(1 for m in book.matches.values() if m.closes),
            "moving": sum(1 for m in book.matches.values() if m.moves),
            "crediting": sum(1 for m in book.matches.values() if m.credits()),
            "invoices_paid": len(one), "invoices_on_two_rows": len(numbers) - len(one)}


# ---- the run -------------------------------------------------------------------------------------------------------------


def _definition(text: Optional[str]) -> tuple:
    """(Definition, None), or (None, the answer of a run that cannot run): not_set, bad_definition, no_limit."""
    if not (text or "").strip():
        return None, {"ok": False, "skipped": False, "reasons": ["not_set"], "years": {},
                      "detail": "WIZ_MATCHES_REPORT is not set (a Replit Secret: the External file of R-B, whole)"}
    try:
        definition = load_definition(text)
    except DefinitionError as exc:
        return None, {"ok": False, "skipped": False, "reasons": ["bad_definition"], "definition": exc.reason, "years": {}}
    if definition.limit is None:
        return None, {"ok": False, "skipped": False, "reasons": ["no_limit"], "years": {},
                      "detail": "the report's External file names no limit: an answer cut short could not be told"}
    return definition, None


def definition_state(text: Optional[str]) -> str:
    """What /health says of WIZ_MATCHES_REPORT: "set", "missing" or "bad" (it cannot be read, or names no limit). Never a
    field of it; a run says why (`bad_definition`, `no_limit`)."""
    if not (text or "").strip():
        return "missing"
    return "set" if _definition(text)[1] is None else "bad"


def _reasons(words) -> list:
    words = set(words)
    return [word for word in RUN_REASONS if word in words]


def _caller(client, definition: Definition) -> Call:
    return lambda parameters, until: client.export_report(definition.datafile, parameters, deadline=until)


def desk_state(held: Optional[dict], now: datetime) -> str:
    """What the desk may take of the matches its snapshot read (store._matches_held): `absent` (no tables, or no reading),
    `error` (they could not be read), `stale` (read STALE_S ago or more, or with no time that is one), `ok`."""
    if held is None:
        return "absent"
    if "error" in held:
        return "error"
    return _fresh(held.get("read_at"), now)


def mark_state(mark: Optional[tuple], now: datetime) -> str:
    """The same word from the mark the desk asks for before it computes (store.desk_marks: (run, read_at), ("error",
    code) or None), so a reading that grows stale under the same mark is a new computation."""
    if mark is None:
        return "absent"
    if mark[0] == "error":
        return "error"
    return _fresh(mark[1] if len(mark) > 1 else None, now)


def _fresh(read_at: Any, now: datetime) -> str:
    if not isinstance(read_at, datetime) or read_at.tzinfo is None:
        return "stale"
    return "ok" if (now - read_at).total_seconds() < STALE_S else "stale"


def years_of(today: date, first_year: int) -> list:
    """The years a run reads: from `first_year` to `today`'s (Israel's time, the caller's)."""
    return list(range(first_year, max(first_year, today.year) + 1))


def read(client, definition: Definition, years: list, sort_code: int, deadline: float,
         clock: Callable[[], float] = time.monotonic) -> list:
    """Every year asked, in order (YearRead each); after a year refused for time, the rest are not asked."""
    out = []
    call = _caller(client, definition)
    with client.connection():
        for year in years:
            if out and out[-1].reason == "out_of_time":
                out.append(YearRead(year).refuse("out_of_time"))
                continue
            out.append(read_year(call, definition, year, sort_code, deadline, clock))
    return out


def run(client, store, company: str, text: Optional[str], years: list, sort_code: int, deadline: float,
        trigger: str = "http", clock: Callable[[], float] = time.monotonic, dry: bool = False) -> dict:
    """One run: every year read whole, and the company's reading replaced with them in one transaction - or, when a year
    was not read whole, nothing stored and the reading held stays. Always a dict with `ok`, `skipped`, `reasons`
    (RUN_REASONS), `stored`, per year its counts (YearRead.answer) and `rule` (`counts`, of the rows read). `dry`: read and
    counted, nothing stored and no lock taken. `store` is a MatchStore: a second run of the company is skipped."""
    definition, refused = _definition(text)
    if refused is not None:
        return {**refused, "dry": dry, "stored": False}
    if dry:
        reads = read(client, definition, years, sort_code, deadline, clock)
        rows = [r for y in reads for r in y.rows]
        dropped = sorted({n for y in reads for n in y.dropped_refs})
        reasons = _reasons(y.reason for y in reads if y.reason)
        return {"ok": not reasons, "skipped": False, "dry": True, "stored": False, "reasons": reasons,
                "years": {str(y.year): y.answer() for y in reads}, "rule": counts(rows, dropped)}
    from .matches_store import MatchStoreError

    run_id, stored, rule, reads = None, False, None, []
    try:
        with store.session(company) as held:
            if held is None:
                return {"ok": True, "skipped": True, "dry": False, "stored": False, "reasons": [], "years": {},
                        "detail": "another matches run of this company is in progress"}
            run_id = held.start_run(company, trigger, years)
            try:
                reads = read(client, definition, years, sort_code, deadline, clock)
                reasons = _reasons(y.reason for y in reads if y.reason)
                if not reasons:
                    rows = [r for y in reads for r in y.rows]
                    dropped = sorted({n for y in reads for n in y.dropped_refs})
                    rule = counts(rows, dropped)
                    try:
                        kept = held.replace(company, run_id, years, sort_code, rows, budget_s=deadline - clock(),
                                            dropped_refs=dropped)
                    except MatchStoreError:
                        kept = "store"
                    if kept is None:
                        stored = True
                    else:
                        reasons = [kept]
            except Exception as exc:
                try:
                    held.finish_run(run_id, False, ["crashed"], f"the run stopped on {type(exc).__name__}")
                except Exception:  # noqa: BLE001 - the run's own error is the one said
                    pass
                raise
            held.finish_run(run_id, not reasons, reasons)
    except MatchStoreError as exc:
        # the database was not reached, or the run's own row was not written: `stored` says whether the reading was
        # replaced before that (its transaction is whole either way), the detail a SQLSTATE or a class, never a text
        return {"ok": False, "skipped": False, "dry": False, "stored": stored, "reasons": ["store"], "run_id": run_id,
                "years": {str(y.year): y.answer() for y in reads}, "detail": exc.detail}
    out = {"ok": not reasons, "skipped": False, "dry": False, "stored": stored, "reasons": reasons, "run_id": run_id,
           "years": {str(y.year): y.answer() for y in reads}}
    if rule is not None:
        out["rule"] = rule
    return out
