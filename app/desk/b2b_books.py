"""The companies' charges against the books, month by month, read only (Nadav 02.12: "'חשבוניות לפי חודש' נבנית רק
מחשבשבת - זה לא נשמע משהו נכון או משהו שאני הייתי מחליט"; then the deep check of that day, the docs repo's
docs/reconciliation/2026-12-02-b2b-invoices-by-month-deep-check.md, and his GO on its three adjustments). The view of
30.11 counted the books alone (app/desk/invoices.py); a charge monday says was billed, with no invoice behind it, was said
nowhere. This module sets monday's side beside the books', and names every gap between them. The server writes nothing
(ADR-0188): a proposal is written by a person, in the browser.

1. THE CUSTOMER'S CARDS BY EVIDENCE (`evidence`; ADR-0086 §1-§3). An Account's cards are the cards its "מפתח חשבשבת" names
   (b2b_paid.account_cards) and, beside them, every card a document sits on that the Account's own charges cite, when the
   citation is evidence: the charges citing those documents (joined through the numbers they share) are all the Account's,
   each number is the one valid document carrying it (FR-3), and their "סכום לחיוב (ללא מע\"מ)" sums to the documents'
   total before VAT within the tolerance per document (FR-D1) - ADR-0086 §1's "charges for which an invoice of the same
   amount was found". Never by a name. A card another Account's key names is never taken (ADR-0086 §3: the charge is what
   is corrected): its charge is a gap, `ref_other_company`. Nor a student's: a card a Student Charge row's reference sits
   on, or one its documents alone call a student's with no tax invoice cited on it (`evidence`'s two guards); and a card
   found so is shown by its Account's name, never its own (`named_by_account`). Nothing is written to the Account: ADR-0086 §2 (MON-43) keeps a
   company of several cards (one customer has five) with no key, since one column cannot hold them. The deep check of
   02.12 (the docs repo) found invoices of 2026 on such cards out of the companies' table, and one counted as a student's
   (its card holds invoice-receipts and no proforma). `keys_with` lays the evidenced cards
   over the Accounts' keys, so every side the desk judges (cards.card_sides) sees them.

2. FR-D2, A NUMBER FOR A BILLED CHARGE WITH NONE (`proposals`; the rules' §5.2). A charge whose "מצב חיוב" is "חויב", whose
   "אסמכתת חשבונית" is empty and whose amount is typed and above zero is proposed one number: the one document of its
   Account's cards (1) that counts (b2b_paid.Books.counts: the one valid document of its number, a tax invoice or an
   invoice-receipt, not "not found", from 27.11.2025, named by no cancellation), (2) that no row of either charge board
   cites, (3) whose total before VAT equals the charge's amount within 1 ₪, (4) dated within WINDOW_DAYS of the charge's
   "מועד דרישת תשלום" - or, with none, in its "B2B2C Month" - since prices repeat (one customer holds several uncited
   invoices of one price a year back, each a false link to a new charge without the window), and (5) whose cohort codes (A and three
   digits, in its remarks, details, reference or lines: `codes`, read by the copy's snapshot) do not contradict the
   charge's: a document carrying a code goes only to a charge carrying it, and when some candidates carry the charge's own
   code, only they remain (three invoices of one price, each its course's code: the code is the link the amount cannot
   be). A charge with
   one candidate, a candidate no other charge holds: proposed. Anything else is left to a person, never guessed.

2b. FR-D4, THE DEMAND DAY FROM ITS INVOICE (`date_fills`; 03.12, the email to Chava of that day: "מועד דרישת תשלום:
   מקלידים בשורה את תאריך החשבונית. בקרוב "פיננסים" יציע אותו לבד"). A charge "חויב" with an empty "מועד דרישת תשלום", its
   amount typed and above zero, on an Account, is proposed the day of its invoice: with FR-D2's number, the day of that
   document (the same proposal writes both, as D4's does on a student's payment); else, when every number it cites is its
   invoice beyond doubt (`invoices_cited`: a readable cell; the charges citing its numbers, joined through the numbers they
   share, all of its Account with their amounts typed; every number among them a document that counts on the Account's
   cards as FR-D2's candidates must; and the charges billing their total before VAT within the tolerance, FR-D1), the
   earliest of their days, a proposal of its own (DATE_KIND, "זה לא התאריך"). Never a day after today: a demand day after
   the day a charge was billed is a contradiction the desk says (`billed_before_demand`). A charge not billed yet is never
   proposed a day: "סימון חויב" gives it today (MON-92). Laid only on a charge that still reads so (`still_proposed`).

3. THE MONTHS IN TWO SIDES (`months`). For each month of the view (invoices.months_back): what monday billed - the charges
   "חויב" above zero, each in the month of the earliest document it cites, else of its "מועד דרישת תשלום", else of its
   "B2B2C Month" (a charge with none is in `no_month`, said under the table, never lost) - and what the books issued on the
   companies' cards: the invoices standing, the ones a credit cancelled whole (a pair, `cancelled`: said apart, never in
   the month's issued sum, so a mistaken invoice and its credit say nothing of the month; a credit of part stays a credit),
   and the credits that are no such pair. Then every gap of the month, each in one closed word (GAPS) with its words:
   a charge billed with no number (with its proposal, `offer`, when FR-D2 has one), a number the books do not hold (a
   number just past the end of its series is not yet in the copy, read hourly, and is no gap), held twice, a draft, a
   document that is no invoice, an invoice a credit cancelled, an invoice on another company's card or on a card that is
   not the customer's, charges typed with VAT (their sum is their invoices' with it), charges whose sum is not their
   invoices', an invoice no charge cites (or one the books hold for a charge not billed yet, `offered_to`), a credit that
   names no invoice (with the one uncited invoice of its card and amount, if there is one, as a candidate only), and a
   document of cards.OUTLIER or more (the deep check found one of a quantity typed a thousand times over), counted where
   it belongs and said.

Nothing is stored or logged. Money is Decimal (view.json_safe sends it as text). What leaves goes to B2B Charge's members
only (app/desk/view.py visible_part drops `b2b`).
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
from typing import Any, Callable, Iterable, Optional

from ..books.doctypes import VALID_STATUS, role
from ..recon import receipt_dates as a1
from ..recon.cards import INVOICE, INVOICE_RECEIPT, card_of, day_of, money_of, money_text, number_of, outlier, type_name
from .b2b_paid import Books, account_cards, numbers_named
from .invoices import kind_of, label_of, month_of, months_back
from .view import _GAPS_SAID, B_BILLED, B_CANCELLED, BILLABLE, BILLING, BOOKS_FILL_BUTTON, LEGEND_FLAGS, NO_ACCOUNT

TOL = a1.TOLERANCE_PER_DOC        # 1 ₪ a document, the contract's §0.3
WINDOW_DAYS = 45                  # FR-D2 (4): the deep check, 66 charges citing one invoice: 58 within 45 days of the demand
ZERO = Decimal("0")
CODE = re.compile(r"(?<![A-Za-z0-9])A[0-9]{3}(?![0-9])")   # app/books/store.py CODE_SQL, the same
MONTH = re.compile(r"20\d{2}-(?:0[1-9]|1[0-2])")

# The kinds of a gap, in the order a month lists them, with the words the page says (frontend/finance.js draws them as sent).
# `row` gaps are a charge's; `doc` gaps a document's.
GAPS = _GAPS_SAID   # their words are the legend's (app/desk/view.py), one list
GAP_WORDS = {k: w for k, _who, w in GAPS}
FILL_KIND = "books_b2b_ref_fill"   # FR-D2's chip on a charge (app/desk/view.py LEGEND_FLAGS, DESK_ACTIONS b2b_ref_fill)
DATE_KIND = "books_b2b_date_fill"  # FR-D4's chip: the demand day alone, the charge citing its invoice already (03.12)
FILL_ACTION = "b2b_ref_fill"       # writes both: each value proposed, only into an empty cell
GAP_ORDER = {k: i for i, (k, _who, _w) in enumerate(GAPS)}


# ---- small readers ---------------------------------------------------------------------------------------------------
def codes_of(text: Any) -> set:
    """The cohort codes a text names: "A123" in "A123 קורס בדוי" or "פתיחת קורס 01.01.26 A124"."""
    return set(CODE.findall(str(text or "")))


def row_codes(r: dict) -> set:
    return codes_of(r.get("name")) | codes_of(r.get("course"))


def refs_of(r: dict) -> tuple:
    """(the numbers a charge cites, readable): A1's reading of "אסמכתת חשבונית" - a readable list, or for an unreadable cell
    every number it may name (it holds them, and is never resolved)."""
    refs = a1.parse_refs(r.get("invoice"))
    return (refs, True) if refs is not None else (a1.loose_numbers(r.get("invoice")), False)


def signed_excl(d: dict) -> Optional[Decimal]:
    """A document's total before VAT as a charge bills it: an invoice above zero, a credit below (FR-4's kind)."""
    k, total = kind_of(d), money_of(d.get("total_excl"))
    if k is None or total is None:
        return None
    return abs(total) if k == "invoice" else -abs(total)


def signed_incl(d: dict) -> Optional[Decimal]:
    """The same with VAT: a charge typed with VAT (FR-D5; the deep check found two) bills this."""
    k, total = kind_of(d), money_of(d.get("total_incl"))
    if k is None or total is None:
        return None
    return abs(total) if k == "invoice" else -abs(total)


def _iso(d: Optional[date]) -> str:
    return d.isoformat() if d else ""


def _one(books: Books, n: str) -> Optional[dict]:
    """The one valid document carrying a number (FR-3), or None."""
    held = books.holders.get(n) or []
    return held[0] if len(held) == 1 and held[0].get("status") == VALID_STATUS else None


def _real_account(r: dict) -> bool:
    return bool(r.get("account_id")) and r.get("account_id") != NO_ACCOUNT


# ---- 1. the customer's cards by evidence ---------------------------------------------------------------------------------
def _live(r: dict) -> bool:
    """A charge that bills: not "בוטל" (as b2b_paid's groups: a cancelled row bills nothing, and is no evidence - the
    hostile review of 02.12, 3)."""
    return str(r.get("billing_idx") or "") != str(B_CANCELLED)


def _groups(rows: list, every: bool = False) -> list:
    """The live charges with a readable citation, joined through the numbers they share: [(rows, numbers)]. `every`: the
    cancelled ones too - a cancelled row bills nothing and is no evidence, but it still cites, and `months` says its line."""
    parent: dict = {}

    def find(x: tuple) -> tuple:
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    cited = [(r, refs_of(r)) for r in rows if every or _live(r)]
    for r, (nums, readable) in cited:
        if readable:
            for n in nums:
                parent[find(("r", r["id"]))] = find(("n", n))
    out: dict = defaultdict(lambda: ([], set()))
    for r, (nums, readable) in cited:
        if readable and nums:
            key = find(("r", r["id"]))
            out[key][0].append(r)
            out[key][1].update(nums)
    return list(out.values())


def _balanced(billed: Decimal, signed: list) -> bool:
    """Whether charges billing `billed` bill these documents (each signed): within the tolerance per document."""
    return bool(signed) and all(s is not None for s in signed) and abs(billed - sum(signed, ZERO)) <= TOL * len(signed)


def evidence(rows: list, books: Books, accounts: list, all_keys: Optional[dict] = None,
             student_cited: Iterable = ()) -> dict:
    """{"cards": {Account id: its cards}, "extra": {Account id: the cards evidence adds}, "names": {Account id: name}} -
    rule 1 of the docstring. `rows`: the view's B2B Charge rows (app/desk/view.py); `accounts`: the reading's Accounts
    (the charges' own, with their keys); `all_keys`: every Account's key on the whole board ({card: [names]},
    books.AccountKeys), since the reading holds only the Accounts its rows name (the hostile review of 02.12, 1: another
    company's keyed card was taken). A card is the Account's by evidence only when all of these hold:
    1. a group of live charges citing documents on it (`_groups`: a cancelled charge bills nothing) is the Account's alone,
       and no other Account's charge cites or may cite (an unreadable cell's numbers) one of its numbers;
    2. each number is the one valid document carrying it (FR-3), and the charges bill them: their amounts sum to the
       documents' totals before VAT, or with VAT, within the tolerance per document;
    3. the card is no Account's key on the whole board, no Student Charge row's reference sits on it, and a TAX INVOICE
       among the cited documents sits on it: a company is issued tax invoices, and a card of invoice-receipts alone may be
       a person's (the same review, 2: one invoice-receipt cited at its amount took a person's card, and the person's own
       payment moved into the companies' tab);
    4. no other Account's evidence names the same card (5: one card made two Accounts', its documents shown by the last).
    A card found so is shown by its Account's name (`named_by_account`), never by the name in the books."""
    own = account_cards(accounts)
    keyed = set(all_keys or {}) | {c for cs in own.values() for c in cs}
    student_cards = {card_of(d) for n in student_cited for d in books.holders.get(str(n), []) if card_of(d)}
    may_cite: dict = defaultdict(set)          # number -> the Accounts whose live charges cite or may cite it
    for r in rows:
        if _live(r) and _real_account(r):
            for n in refs_of(r)[0]:
                may_cite[n].add(r.get("account_id"))
    claims: dict = defaultdict(set)            # card -> the Accounts whose evidence names it
    for g_rows, g_nums in _groups(rows):
        aids = {r.get("account_id") for r in g_rows}
        if len(aids) != 1 or not all(_real_account(r) and r.get("amount_known") for r in g_rows):
            continue
        aid = next(iter(aids))
        if any(may_cite.get(n, set()) - {aid} for n in g_nums):
            continue
        docs = {n: _one(books, n) for n in g_nums}
        if any(d is None for d in docs.values()):
            continue
        billed = sum((money_of(r.get("amount")) or ZERO for r in g_rows), ZERO)
        if not any(_balanced(billed, [f(d) for d in docs.values()]) for f in (signed_excl, signed_incl)):
            continue
        for d in docs.values():
            c = card_of(d)
            if not c or c in keyed or c in student_cards:
                continue
            if any(card_of(x) == c and role(x.get("doc_type")) == INVOICE for x in docs.values()):
                claims[c].add(aid)
    extra: dict = defaultdict(set)
    for c, aids in claims.items():
        if len(aids) == 1:
            extra[next(iter(aids))].add(c)
    names = {str(a.get("id")): str(a.get("name") or "") for a in accounts or ()}
    cards = {aid: set(own.get(aid, set())) | extra.get(aid, set()) for aid in set(own) | set(extra)}
    return {"cards": cards, "extra": {a: set(c) for a, c in extra.items()}, "names": names}


def keys_with(keys: dict, ev: dict) -> dict:
    """The Accounts' keys ({card: [Account names]}, books.AccountKeys) with the cards evidence adds, under their Account's
    name: what every side of a card the desk judges reads (cards.card_sides)."""
    out = {k: list(v) for k, v in (keys or {}).items()}
    for aid, cs in (ev.get("extra") or {}).items():
        name = (ev.get("names") or {}).get(aid, "")
        for c in cs:
            if name not in out.setdefault(c, []):
                out[c].append(name)
    return out


def owners_of(ev: dict) -> dict:
    """{card: {Account ids}} of every Account's cards, its key's and its evidence's."""
    out: dict = defaultdict(set)
    for aid, cs in (ev.get("cards") or {}).items():
        for c in cs:
            out[c].add(aid)
    return out


# ---- 2. FR-D2 --------------------------------------------------------------------------------------------------------
def in_window(r: dict, d: dict, days: int = WINDOW_DAYS) -> bool:
    """FR-D2 (4): the document's date within `days` of the charge's "מועד דרישת תשלום", or with none, in its "B2B2C Month"."""
    day = day_of(d.get("value_date"))
    if day is None:
        return False
    demand = day_of(r.get("demand"))
    if demand is not None:
        return abs((day - demand).days) <= days
    month = str(r.get("month") or "").strip()
    return bool(MONTH.fullmatch(month)) and month_of(day) == month


def _open_cell(r: dict) -> bool:
    """Its cell empty, its amount typed and above zero, on an Account: what FR-D2 asks of any charge it proposes to."""
    amount = money_of(r.get("amount"))
    return (not str(r.get("invoice") or "").strip() and bool(r.get("amount_known")) and amount is not None and amount > 0
            and _real_account(r))


def wants_number(r: dict) -> bool:
    """A charge FR-D2 may propose a number to: billed, its cell empty, its amount typed and above zero, on an Account."""
    return str(r.get("billing_idx") or "") == str(B_BILLED) and _open_cell(r)


def wants_offer(r: dict) -> bool:
    """A charge not billed yet that "סימון חויב" is offered on (view.BILLABLE, Nadav 02.12), its cell empty: the books may
    hold its invoice already (issued, and monday not told). Its number is the reference box's (`bill_offer`), by the same
    rule as FR-D2's, never written but by the person's "סימון חויב"."""
    return str(r.get("billing_idx") or "") in BILLABLE and _open_cell(r)


def candidates(r: dict, by_card: dict, books: Books, cards: set, cited: set) -> list:
    """FR-D2 (1)-(5) for one charge: the documents it may be proposed, codes applied. `by_card`: the documents by card
    (`proposals`; the review of 02.12: rows times documents grew to seconds a computation)."""
    amount = money_of(r.get("amount"))
    mine = row_codes(r)
    out = []
    for c in cards:
        for d in by_card.get(c, ()):
            n = number_of(d)
            if n is None or n in cited or books.counts(n, cards, (INVOICE, INVOICE_RECEIPT)) is not d:
                continue
            excl = money_of(d.get("total_excl"))
            if excl is None or abs(excl - amount) > TOL or not in_window(r, d):
                continue
            theirs = set(d.get("codes") or ())
            if theirs and not (theirs & mine):
                continue
            out.append(d)
    out.sort(key=lambda d: int(number_of(d) or 0))
    coded = [d for d in out if set(d.get("codes") or ()) & mine]
    return coded or out


def proposals(rows: list, documents: list, books: Books, ev: dict, cited: set, elsewhere: Iterable = ()) -> dict:
    """{item id: {"values": {"number"}, "documents": [number], "doc": the document, "billed": bool}} - rule 2: one
    candidate, held by no other charge. `cited`: every number a row of either charge board cites (loose numbers of an
    unreadable cell too: a document a row may cite is never proposed). `elsewhere`: the numbers D4 proposes to the
    students' payments - one of them a charge could take is held by two, and is proposed to neither (app/desk/books.py
    drops it from D4 too: `collisions`). A billed charge claims first (monday says its invoice was issued): the charges
    not billed yet are offered only what no billed charge could take - the live copy of 02.12 showed why, a monthly
    charge's next month, not billed yet and of the same amount, took the billed month's invoice, and neither was
    proposed. Returns the proposals and, under the key None, the numbers held with D4's (`collisions`)."""
    cards = ev.get("cards") or {}
    by_card: dict = defaultdict(list)
    for d in documents:
        c = card_of(d)
        if c:
            by_card[c].append(d)
    elsewhere = set(elsewhere)
    out: dict = {}
    taken: set = set()
    collide: set = set()
    for billed, wants in ((True, wants_number), (False, wants_offer)):
        found = {}
        for r in rows:
            if wants(r):
                ds = candidates(r, by_card, books, cards.get(r["account_id"], set()), cited)
                collide |= {number_of(d) for d in ds if number_of(d) in elsewhere}
                found[r["id"]] = [d for d in ds if number_of(d) not in taken and number_of(d) not in elsewhere]
        held = Counter(number_of(d) for ds in found.values() for d in ds)
        for item_id, ds in found.items():
            if len(ds) == 1 and held[number_of(ds[0])] == 1:
                n = number_of(ds[0])
                out[item_id] = {"values": {"number": n}, "documents": [n], "doc": ds[0], "billed": billed}
        taken |= set(held)       # every candidate of a billed charge, proposed or not: never offered to one not billed
    out[None] = collide
    return out


# ---- 2b. FR-D4, the demand day from its invoice ------------------------------------------------------------------------
def _demand_empty(r: dict) -> bool:
    return not str(r.get("demand") or "").strip()


def wants_date(r: dict) -> bool:
    """A charge FR-D4 may propose a day to: billed, its "מועד דרישת תשלום" empty, its amount typed and above zero, on an
    Account."""
    amount = money_of(r.get("amount"))
    return (str(r.get("billing_idx") or "") == str(B_BILLED) and _demand_empty(r) and bool(r.get("amount_known"))
            and amount is not None and amount > 0 and _real_account(r))


def invoices_cited(r: dict, group: Optional[tuple], books: Books, cards: set) -> Optional[list]:
    """The documents a billed charge cites when they are its invoices beyond doubt, else None (the months say why, as a
    gap): a readable cell naming numbers, and the charges citing them, joined through the numbers they share (`group`),
    all of this Account with their amounts typed; every number of the group the document that counts on the Account's
    cards as FR-D2's candidates must (b2b_paid.Books.counts: the one valid document of its number, a tax invoice or an
    invoice-receipt above zero, not "not found", from 27.11.2025, named by no cancellation); and the group billing their
    total before VAT within the tolerance per document (FR-D1: a sum typed with VAT, or another sum, is a gap a person
    reads - no day is proposed from it)."""
    nums, readable = refs_of(r)
    if not readable or not nums or group is None:
        return None
    g_rows, g_nums = group
    if any(x.get("account_id") != r.get("account_id") or not x.get("amount_known") for x in g_rows):
        return None
    docs = {n: books.counts(n, cards, (INVOICE, INVOICE_RECEIPT)) for n in g_nums}
    if any(d is None for d in docs.values()):
        return None
    billed = sum((money_of(x.get("amount")) or ZERO for x in g_rows), ZERO)
    return [docs[n] for n in nums] if _balanced(billed, [signed_excl(d) for d in docs.values()]) else None


def date_fills(rows: list, books: Books, ev: dict, fills: dict, today: date) -> dict:
    """FR-D4 (03.12): the day a billed charge with no "מועד דרישת תשלום" is proposed. FR-D2's proposals to billed charges
    (`fills`) gain the day of their document in place (`values["date"]`); the others are returned, {item id: {"values":
    {"date"}, "documents": the numbers the charge cites, "doc": the earliest of them, "billed": True}}. Never a day after
    `today` (the desk's, Israel's)."""
    by_id = {str(r["id"]): r for r in rows}
    for item_id, fill in fills.items():
        r = by_id.get(str(item_id))
        day = day_of(fill["doc"].get("value_date")) if fill.get("doc") else None
        if fill.get("billed") and r is not None and wants_date(r) and day is not None and day <= today:
            fill["values"]["date"] = day.isoformat()
    cards = ev.get("cards") or {}
    group_of = {x["id"]: g for g in _groups(rows) for x in g[0]}
    out: dict = {}
    for r in rows:
        item_id = str(r["id"])
        if item_id in fills or not wants_date(r):
            continue
        docs = invoices_cited(r, group_of.get(r["id"]), books, cards.get(r.get("account_id"), set()))
        if not docs:
            continue
        first = min(docs, key=lambda d: (day_of(d.get("value_date")), int(number_of(d) or 0)))
        day = day_of(first.get("value_date"))
        if day is None or day > today:
            continue
        out[item_id] = {"values": {"date": day.isoformat()}, "documents": sorted({number_of(d) for d in docs}, key=int),
                        "doc": first, "billed": True}
    return out


def still_proposed(fill: dict, r: dict) -> bool:
    """Whether a charge on the reading shown still reads as its proposal was made for (app/desk/books.py `merge` lays it
    only then): FR-D2's, billed with its cell empty - and, carrying a day, with no "מועד דרישת תשלום"; FR-D4's alone,
    billed with no "מועד דרישת תשלום", citing the very numbers it rests on."""
    values = fill.get("values") or {}
    if "number" in values:
        return wants_number(r) and ("date" not in values or wants_date(r))
    nums, readable = refs_of(r)
    return ("date" in values and wants_date(r) and readable
            and sorted(set(nums), key=int) == list(fill.get("documents") or []))


# ---- 3. the months in two sides -----------------------------------------------------------------------------------------
def cancelled_pairs(documents: list, books: Books) -> dict:
    """{invoice number: the credit's number} of every invoice a credit cancels whole: a valid credit (a credit note, or an
    invoice below zero: FR-4's kind) that names numbers, each the one valid invoice carrying it, whose total before VAT is
    theirs together within the tolerance per invoice. A credit of part cancels nothing here: it stays a credit. An invoice
    two such credits name is cancelled by neither, and a credit one of whose invoices is so is no pair (the review of
    02.12, 7c: the answer depended on the documents' order, and one invoice was counted twice)."""
    whole: dict = {}             # credit number -> the invoices it cancels whole
    claims: dict = defaultdict(set)
    for c in documents:
        if c.get("status") != VALID_STATUS or kind_of(c) != "credit":
            continue
        named = numbers_named(c.get("refs_in_text")) or []
        invoices = [(n, _one(books, n)) for n in named]
        if not invoices or any(d is None or kind_of(d) != "invoice" for _n, d in invoices):
            continue
        totals = [money_of(d.get("total_excl")) for _n, d in invoices]
        size = money_of(c.get("total_excl"))
        if size is None or any(t is None for t in totals) or number_of(c) is None:
            continue
        if abs(abs(size) - sum((abs(t) for t in totals), ZERO)) <= TOL * len(totals):
            whole[number_of(c)] = [n for n, _d in invoices]
            for n, _d in invoices:
                claims[n].add(number_of(c))
    out = {}
    for credit, invoices in whole.items():
        if all(claims[n] == {credit} for n in invoices):
            for n in invoices:
                out[n] = credit
    return out


def row_month(r: dict, nums: list, books: Books, fill: Optional[dict] = None) -> Optional[str]:
    """A charge's month: the earliest of the documents it cites, else the one FR-D2 proposes it (the review of 02.12,
    7a: a charge billed with a demand day after its invoice's month was in no month while its invoice was said under it),
    else its demand day's, else its "B2B2C Month"."""
    days = [day_of(d.get("value_date")) for d in (_one(books, n) for n in nums) if d is not None]
    if fill and fill.get("doc"):
        days.append(day_of(fill["doc"].get("value_date")))
    days = [x for x in days if x is not None]
    if days:
        return month_of(min(days))
    demand = day_of(r.get("demand"))
    if demand is not None:
        return month_of(demand)
    month = str(r.get("month") or "").strip()
    return month if MONTH.fullmatch(month) else None


def _gap(kind: str, **more: Any) -> dict:
    return dict({"kind": kind, "words": GAP_WORDS[kind]}, **more)


def _row_ref(r: dict) -> dict:
    return {"id": str(r["id"]), "name": str(r.get("name") or ""), "account": str(r.get("account") or ""),
            "amount": money_of(r.get("amount")) if r.get("amount_known") else None, "billing": str(r.get("billing") or "")}


def _doc_ref(d: dict, company: bool = True) -> dict:
    """A document as a gap says it. A document the desk does not count as a company's (a student's, an unclear card's) is
    said by its number alone - the number the charge itself cites - never its kind, day, amount or card (the hostile
    review of 02.12, 2a: a member of B2B Charge alone was sent a student's payment's day and amount)."""
    if not company:
        return {"number": number_of(d) or ""}
    return {"number": number_of(d) or "", "type": d.get("doc_type"), "type_name": type_name(d.get("doc_type")),
            "date": _iso(day_of(d.get("value_date"))), "card": str(d.get("account_name") or ""),
            "amount": money_of(d.get("total_excl"))}


def row_gap(r: dict, nums: list, readable: bool, books: Books, keys: dict, cards: set, pairs: dict,
            not_yet: Callable[[str], bool], company_doc: Callable[[dict], bool], undone: Iterable = ()) -> Optional[dict]:
    """The first gap of a billed charge, in GAPS' order, or None when its numbers are its invoices. A number not yet in the
    copy (`not_yet`: just past the end of its series) is no gap, and the numbers after it are judged all the same (the
    review of 02.12, 6). `keys`: every company's cards ({card: [Account names]}, the Accounts' keys with evidence's);
    `company_doc(d)`: whether the desk counts the document as a company's - only then is more than its number said. A
    document on a card the copy masked ("#": a key of six digits or more) names no card, and its card is not judged: the
    desk cannot know whose it is (9). `undone`: the credits a live credit row of monday cites - an invoice cancelled whole
    by one of them was cancelled on both sides, so its charge is no gap (the review of 02.12, "less text", 3)."""
    if not readable:
        return _gap("ref_unreadable", row=_row_ref(r), cell=str(r.get("invoice") or ""))
    negative = (money_of(r.get("amount")) or ZERO) < 0
    for n in nums:
        held = books.holders.get(n) or []
        valid = [d for d in held if d.get("status") == VALID_STATUS]
        if not held:
            if not_yet(n):
                continue
            return _gap("ref_not_found", row=_row_ref(r), number=n)
        if len(held) > 1:
            return _gap("ref_twice", row=_row_ref(r), number=n)
        if not valid:
            return _gap("ref_draft", row=_row_ref(r), number=n)
        d = valid[0]
        k, c = kind_of(d), card_of(d)
        ref = _doc_ref(d, company=company_doc(d))
        if k is None or (k == "credit") != negative:
            return _gap("ref_not_invoice", row=_row_ref(r), number=n, document=ref)
        if k == "invoice" and n in pairs and pairs[n] not in undone:
            return _gap("ref_cancelled", row=_row_ref(r), number=n, credit=pairs[n], document=ref)
        if _real_account(r) and c and c not in cards:
            others = sorted(set((keys or {}).get(c) or []) - {"", str(r.get("account") or "")})
            if others:
                return _gap("ref_other_company", row=_row_ref(r), number=n, document=ref, accounts=others)
            return _gap("ref_other_card", row=_row_ref(r), number=n, document=ref)
    return None


def months(rows: list, documents: list, books: Books, ev: dict, sides_where: Callable[[dict], Optional[str]],
           fills: dict, cited: set, today: date, not_yet: Callable[[str], bool], keys: Optional[dict] = None) -> dict:
    """Rule 3: {"months": {month: {"billed", "standing", "cancelled", "credits", "gaps", "difference"}}, "totals": the same
    over the months, "no_month": the billed charges with no month, "later": those dated after the desk's month}. A month's
    "difference" (Nadav 02.12, "הפרש") is its gaps' shares (`said`): what no gap says - rounding within a shekel, a number
    not yet read, a charge billing invoices of two months that balance - is in none; the totals' is the months'. `sides_where(doc)`:
    where the desk counts a document (invoices.where_of on the sides with evidence); `cited`: every number a row of
    either board cites; `fills`: FR-D2's proposals (`proposals`). An invoice no charge cites that FR-D2 proposes is a gap
    `doc_no_row` with `proposed_to`, its charge: app/desk/books.py `merge` says it under that charge while the proposal is
    shown, and as an invoice no charge cites once it is not ("זו לא החשבונית", or a part held from another reading) -
    `shown_gaps`. A charge that is not billed and cites a standing invoice of a company is a gap too, `ref_not_billed`
    (the review of 02.12, 4: the invoice was cited and the charge not billed, so neither side said it). Charges that
    share a number say one share a month between them, never the document once per line (the scan of 22.12)."""
    shown = months_back(today)
    span = set(shown)
    cards_of = ev.get("cards") or {}
    keys = keys if keys is not None else {c: [(ev.get("names") or {}).get(a, "") for a in aids]
                                          for c, aids in owners_of(ev).items()}
    pairs = cancelled_pairs(documents, books)
    fills = {k: v for k, v in (fills or {}).items() if k is not None}
    proposed = {f["values"]["number"]: item_id for item_id, f in fills.items() if f.get("billed", True)}
    offered = {f["values"]["number"]: item_id for item_id, f in fills.items() if not f.get("billed", True)}
    by_id = {str(r["id"]): r for r in rows}
    company_doc = lambda d: sides_where(d) == "companies"   # noqa: E731

    def sums() -> dict:
        return {"count": 0, "total": ZERO}

    out = {m: {"month": m, "label": label_of(m), "billed": sums(), "standing": sums(), "cancelled": sums(),
               "credits": sums(), "gaps": [], "difference": ZERO} for m in shown}

    def counted_in(n: str) -> tuple:
        """(its month, what the books' side of that month counts of the number `n`): a company's standing invoice of one
        of the view's months, its total before VAT - else (None, nothing): a draft, a credit, a cancelled one, another
        side's, not yet read."""
        d = _one(books, n)
        if d is None or kind_of(d) != "invoice" or n in pairs or not company_doc(d):
            return None, ZERO
        day = day_of(d.get("value_date"))
        if day is None or month_of(day) not in span:
            return None, ZERO
        return month_of(day), abs(money_of(d.get("total_excl")) or ZERO)

    def counted(n: str) -> Decimal:
        return counted_in(n)[1]

    def said(place: dict, g: dict, share: Decimal = ZERO) -> None:
        """A gap said in its month, and its share of the month's "הפרש" (Nadav 02.12: one number, instead of a sentence):
        its money on monday's side less its money on the books' side. Within a shekel it is rounding, never a share (FR-D1).
        So the month's difference is made of its gaps alone, and every shekel of it is in a line under it - never what no
        gap says (the review of 02.12: rounding of many pairs, a charge of two months' invoices, a number not yet read)."""
        place["gaps"].append(g)
        owe(place, share)

    def owe(place: dict, share: Decimal) -> None:
        if "difference" in place and abs(share) > TOL:
            place["difference"] += share
    no_month = {"billed": sums(), "gaps": []}
    later = sums()

    # monday's side: every charge "חויב" (a credit row - below zero - is checked, never summed as billed)
    all_groups = _groups(rows)
    undone = {n for r in rows if _live(r) and (money_of(r.get("amount")) or ZERO) < 0 for n in refs_of(r)[0]}
    group_of = {r["id"]: i for i, (g_rows, _g_nums) in enumerate(all_groups) for r in g_rows}
    judged_groups: set = set()
    # A charge's money and a document's are said once (the scan of 22.12, FIN02-1). Each row said its own gap with every
    # document it cites against it, so charges sharing a number - a billed charge and the cancelled row it replaced, two
    # charges of one invoice - took the invoice out of the month's "הפרש" once per line: billed 10,000, standing 10,000,
    # difference -10,000. So the rows' gaps are held until every row was read (`hold`), and charges joined through the
    # numbers they cite (`sets`: two rows or more, cancelled too) with a gap of a row's own say one share a month.
    sets = _groups(rows, every=True)
    set_of = {r["id"]: i for i, (s_rows, _s_nums) in enumerate(sets) if len(s_rows) > 1 for r in s_rows}
    held: list = []                 # (place, the share its gap would say alone, its row's set or None, a row's own gap)
    billed_in: dict = defaultdict(lambda: defaultdict(lambda: ZERO))   # set -> month -> its charges' billed money there

    def hold(place: dict, g: dict, share: Decimal, r: dict, own: bool = True) -> None:
        """A row's gap, said in its month now; its share of the month's "הפרש" once every row was read."""
        place["gaps"].append(g)
        held.append((place, share, set_of.get(r["id"]), own))
    for r in rows:
        nums, readable = refs_of(r)
        if str(r.get("billing_idx") or "") != str(B_BILLED):
            # the review of 02.12 (4): a charge not billed whose cell cites a company's standing invoice
            for n in (nums if readable else []):
                d = _one(books, n)
                if d is None or kind_of(d) != "invoice" or n in pairs or not company_doc(d):
                    continue
                day = day_of(d.get("value_date"))
                if day is not None and month_of(day) in span:
                    hold(out[month_of(day)], _gap("ref_not_billed", row=_row_ref(r), number=n, document=_doc_ref(d)),
                         -counted(n), r)
            continue
        fill = fills.get(str(r["id"]))
        m = row_month(r, nums if readable else [], books, fill)
        if m is not None and m not in span:
            if m > shown[0]:
                later["count"] += 1
            continue
        place = out[m] if m is not None else no_month
        amount = money_of(r.get("amount")) if r.get("amount_known") else None
        if amount is not None and amount > 0:
            place["billed"]["count"] += 1
            place["billed"]["total"] += amount
        cards = cards_of.get(r.get("account_id"), set())
        billed_here = amount if amount is not None and amount > 0 else ZERO
        if m is not None and r["id"] in set_of:
            billed_in[set_of[r["id"]]][m] += billed_here
        if not readable:   # the review of 02.12 (9): "ראה מייל" names no number and is no empty cell
            said(place, _gap("ref_unreadable", row=_row_ref(r), cell=str(r.get("invoice") or "")), billed_here)
            continue
        if not nums:
            g = _gap("billed_no_ref", row=_row_ref(r))
            if fill:
                g["offer"] = dict(_doc_ref(fill["doc"]), number=fill["values"]["number"])
            said(place, g, billed_here - (counted(fill["values"]["number"]) if fill else ZERO))
            continue
        g = row_gap(r, nums, readable, books, keys, cards, pairs, not_yet, company_doc, undone)
        if g is not None:
            hold(place, g, billed_here - sum((counted(n) for n in nums), ZERO), r)
            continue
        # every number its invoice on the customer's cards: the charges citing them bill what they bill (FR-D1)
        gi = group_of.get(r["id"])
        if gi is None or gi in judged_groups:
            continue
        judged_groups.add(gi)
        g_rows, g_nums = all_groups[gi]
        docs = [_one(books, n) for n in g_nums]
        if any(d is None for d in docs) or not all(x.get("amount_known") for x in g_rows):
            continue
        billed = sum((money_of(x.get("amount")) or ZERO for x in g_rows), ZERO)
        issued = sum((signed_excl(d) or ZERO for d in docs), ZERO)
        if not _balanced(billed, [signed_excl(d) for d in docs]):
            kind = "amount_with_vat" if _balanced(billed, [signed_incl(d) for d in docs]) else "amount_differs"
            hold(place, _gap(kind, row=_row_ref(r), rows=[_row_ref(x) for x in g_rows], numbers=sorted(g_nums, key=int),
                             billed=billed, issued=issued, difference=billed - issued), billed - issued, r, own=False)

    # the held shares: a row alone, and charges whose one gap is their amount, say what they always said; a set of
    # charges with a gap of a row's own says, in each month, its charges' billed money there less its documents the
    # books count there - once, with its first line of that month, and nothing with its others. A month no line of
    # the set is in says none of it, as everything no gap says.
    by_set: dict = defaultdict(list)
    for item in held:
        by_set[item[2]].append(item)
    for sid, items in by_set.items():
        if sid is None or not any(own for _p, _s, _i, own in items):
            for place, share, _i, _own in items:
                owe(place, share)
            continue
        owed = dict(billed_in.get(sid) or {})
        for n in sets[sid][1]:
            m, size = counted_in(n)
            if m is not None:
                owed[m] = owed.get(m, ZERO) - size
        for place, _share, _i, _own in items:
            owe(place, owed.pop(place.get("month"), ZERO))

    # the books' side: every invoice and credit of the companies' cards, in its own month
    def month_held(n: str) -> bool:
        """Whether the invoice a pair cancels is in one of the view's months: else its credit is counted as a credit (the
        review of 02.12, 7b: a credit of the view's first month cancelling an invoice before it was in no column)."""
        d = _one(books, n)
        day = day_of(d.get("value_date")) if d else None
        return bool(day) and month_of(day) in span and company_doc(d)

    for d in documents:
        k = kind_of(d)
        if k is None or not company_doc(d):
            continue
        day = day_of(d.get("value_date"))
        m = month_of(day) if day else None
        if m not in span:
            continue
        n, size = number_of(d), abs(money_of(d.get("total_excl")) or ZERO)
        slot = out[m]
        if k == "invoice":
            if n in pairs and month_held(n):
                slot["cancelled"]["count"] += 1
                slot["cancelled"]["total"] += size
            else:
                slot["standing"]["count"] += 1
                slot["standing"]["total"] += size
                if n not in cited:
                    g = _gap("doc_no_row", document=_doc_ref(d))
                    if n in proposed:
                        g["proposed_to"] = str(proposed[n])
                    if n in offered and offered[n] in by_id:   # a charge not billed yet the books hold this invoice of
                        g["offered_to"] = _row_ref(by_id[offered[n]])
                    # an invoice FR-D2 proposes to a billed charge: its share is said with that charge's
                    said(slot, g, ZERO if n in proposed else -size)
        else:
            mine = [x for x, credit in pairs.items() if credit == n]
            if not (mine and all(month_held(x) for x in mine)):
                slot["credits"]["count"] += 1
                slot["credits"]["total"] += size
            if not (numbers_named(d.get("refs_in_text")) or []) and n not in cited:
                g = _gap("credit_names_nothing", document=_doc_ref(d))
                twin = _twin(d, documents, books, pairs, cited)
                if twin is not None:
                    g["candidate"] = _doc_ref(twin)
                said(slot, g)
        if outlier(d):   # cards.OUTLIER: a million ₪ or more before VAT, said, never summed silently
            said(slot, _gap("outlier", document=_doc_ref(d)))

    for slot in list(out.values()) + [no_month]:
        slot["gaps"].sort(key=lambda g: (GAP_ORDER[g["kind"]], (g.get("row") or {}).get("name", ""),
                                         (g.get("document") or {}).get("number", "")))
        slot["gap_count"] = len(slot["gaps"])
    totals = {k: {"count": sum(out[m][k]["count"] for m in shown), "total": sum((out[m][k]["total"] for m in shown), ZERO)}
              for k in ("billed", "standing", "cancelled", "credits")}
    totals["gap_count"] = sum(out[m]["gap_count"] for m in shown)
    totals["difference"] = sum((out[m]["difference"] for m in shown), ZERO)
    return {"months": [out[m] for m in shown], "totals": totals, "no_month": no_month, "later": later}


def gap_split(gaps: list) -> dict:
    """A month's gaps as shown, split by what a person does with them (Nadav 02.12: "יש המון טקסט"; the page groups them
    under one word each instead of saying a gap's words on every line): `fill_count`, the charges billed with no number
    whose invoice FR-D2 proposes, laid (`offer`: a press of "רישום מחשבשבת" writes it) - "לרישום"; `check_count`, every
    other, a person's to check - "לבדיקה"; `gap_count`, both."""
    fill = sum(1 for g in gaps if g.get("offer"))
    return {"gap_count": len(gaps), "fill_count": fill, "check_count": len(gaps) - fill}


def _twin(credit: dict, documents: Iterable[dict], books: Books, pairs: dict, cited: set) -> Optional[dict]:
    """A credit that names nothing: the one standing invoice of its card and its size (within the tolerance), no charge
    cites, and that no credit cancels - a candidate the page shows as such ("ייתכן"), never a match."""
    c, size = card_of(credit), abs(money_of(credit.get("total_excl")) or ZERO)
    if not c or not size:
        return None
    found = [d for d in documents if kind_of(d) == "invoice" and card_of(d) == c and number_of(d) not in pairs
             and number_of(d) not in cited and _one(books, number_of(d) or "") is d
             and abs(abs(money_of(d.get("total_excl")) or ZERO) - size) <= TOL]
    return found[0] if len(found) == 1 else None


def shown_gaps(gaps: list, fills: dict) -> list:
    """A month's gaps as shown with these proposals (`fills`, those laid and not dismissed - FR-D2's on billed charges and
    the offers on charges not billed yet): a charge's proposal only while it is shown, an invoice proposed to a billed
    charge said under that charge instead of on its own, and one the books hold for a charge not billed yet said with that
    charge (`offered_to`) while its offer is shown."""
    out = []
    for g in gaps:
        if g["kind"] == "billed_no_ref" and g.get("offer") and (g.get("row") or {}).get("id") not in fills:
            g = {k: v for k, v in g.items() if k != "offer"}
        if g["kind"] == "doc_no_row" and g.get("proposed_to") in fills:
            continue
        if g.get("offered_to") and g["offered_to"]["id"] not in fills:
            g = {k: v for k, v in g.items() if k != "offered_to"}
        out.append({k: v for k, v in g.items() if k != "proposed_to"})
    return out


def named_by_account(documents: list, ev: dict) -> list:
    """The documents with every card evidence added shown by its Account's name (one Account: by evidence a card is one
    company's), never by the name in the books - whatever a card found by a charge's citation turns out to be, no person's
    name reaches the companies' tab through it. The documents given are not changed."""
    named = {c: (ev.get("names") or {}).get(aid, "") for aid, cs in (ev.get("extra") or {}).items() for c in cs}
    return [dict(d, account_name=named[card_of(d)]) if card_of(d) in named else d for d in documents]


def _dmy(d: Optional[date]) -> str:
    return d.strftime("%d.%m.%Y") if d else ""


def _chip(kind: str) -> str:
    return next(t for k, t, _x in LEGEND_FLAGS["b2b"] if k == kind)


def _excl_said(d: dict) -> str:
    return money_text(money_of(d.get("total_excl")) or ZERO)   # cards.money_text: a no-break space (backlog 0351)


def fill_mark(fill: dict, row: dict) -> dict:
    """FR-D2's proposal as a chip of its charge (its words the legend's, filled) and the sentence its details say: the
    document, its day and total before VAT, why it is the one, and what "רישום מחשבשבת" writes - with FR-D4's day, the
    document's day into "מועד דרישת תשלום" too."""
    d, n = fill["doc"], fill["values"]["number"]
    code = sorted(set(d.get("codes") or ()) & row_codes(row))
    when = ("בתוך %d יום ממועד דרישת התשלום" % WINDOW_DAYS if day_of(row.get("demand"))
            else "בחודש שב-B2B2C Month")
    text = ("בחשבשבת יש %s %s מ-%s על %s ללא מע\"מ, בכרטיס של החברה, ששום שורה בלוחות החיובים לא מפנה אליה: היחידה בסכום "
            "הזה %s%s. %s מעדכן את המספר באסמכתת חשבונית%s."
            % (type_name(d.get("doc_type")), n, _dmy(day_of(d.get("value_date"))), _excl_said(d), when,
               (", עם קוד המחזור %s" % ", ".join(code)) if code else "", BOOKS_FILL_BUTTON,
               " ואת התאריך שלה במועד דרישת תשלום" if "date" in fill["values"] else ""))
    return {"kind": FILL_KIND, "chip": _chip(FILL_KIND).replace("{number}", n), "text": text, "documents": [n]}


def date_mark(fill: dict, row: dict) -> dict:
    """FR-D4's day alone as a chip of its charge (its words the legend's, filled) and the sentence its details say: the
    invoices the charge cites, the earliest one's day, and what "רישום מחשבשבת" writes. `row` for the same call as
    `fill_mark`'s: what is said is the books', never the row's."""
    numbers, d = list(fill["documents"]), fill["doc"]
    day = _dmy(day_of(fill["values"]["date"]))
    first = "%s %s" % (type_name(d.get("doc_type")), number_of(d))
    if len(numbers) == 1:
        cited = ("%s מ-%s על %s ללא מע\"מ, תקפה בכרטיס של החברה ובסכום של החיובים שמפנים אליה"
                 % (first, day, _excl_said(d)))
    else:
        cited = ("%s, חשבוניות תקפות בכרטיס של החברה ובסכום של החיובים שמפנים אליהן; המוקדמת מהן, %s, מ-%s"
                 % (", ".join(numbers), first, day))
    text = ("באסמכתת חשבונית: %s. מועד דרישת תשלום ריק, ו%s מעדכן בו את התאריך הזה." % (cited, BOOKS_FILL_BUTTON))
    return {"kind": DATE_KIND, "chip": _chip(DATE_KIND).replace("{date}", day), "text": text, "documents": numbers}


def offer_said(fill: dict) -> str:
    """The sentence a charge not billed yet says of the invoice the books hold for it, under its "סימון חויב"."""
    d, n = fill["doc"], fill["values"]["number"]
    return ("בחשבשבת יש %s %s מ-%s על %s ללא מע\"מ, בכרטיס של החברה, ששום שורה בלוחות החיובים לא מפנה אליה: היחידה בסכום "
            "הזה. סימון %s ירשום אותה באסמכתת חשבונית, ואפשר לשנות או למחוק אותה בתיבה לפני השמירה."
            % (type_name(d.get("doc_type")), n, _dmy(day_of(d.get("value_date"))),
               _excl_said(d), "\"%s\"" % BILLING[B_BILLED]))
