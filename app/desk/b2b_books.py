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
   company of several cards (Defence: five) with no key, since one column cannot hold them. The deep check of 02.12 found
   16 invoices of 2026 of Defence and Labor on such cards (10067, 10090, 10645), out of the companies' table, and one of
   509,209.35 counted as a student's (10067 holds invoice-receipts and no proforma). `keys_with` lays the evidenced cards
   over the Accounts' keys, so every side the desk judges (cards.card_sides) sees them.

2. FR-D2, A NUMBER FOR A BILLED CHARGE WITH NONE (`proposals`; the rules' §5.2). A charge whose "מצב חיוב" is "חויב", whose
   "אסמכתת חשבונית" is empty and whose amount is typed and above zero is proposed one number: the one document of its
   Account's cards (1) that counts (b2b_paid.Books.counts: the one valid document of its number, a tax invoice or an
   invoice-receipt, not "not found", from 27.11.2025, named by no cancellation), (2) that no row of either charge board
   cites, (3) whose total before VAT equals the charge's amount within 1 ₪, (4) dated within WINDOW_DAYS of the charge's
   "מועד דרישת תשלום" - or, with none, in its "B2B2C Month" - since prices repeat (Malam holds seven uncited invoices of
   12,000 back to 12.2025, each a false link to a new charge without the window), and (5) whose cohort codes (A and three
   digits, in its remarks, details, reference or lines: `codes`, read by the copy's snapshot) do not contradict the
   charge's: a document carrying a code goes only to a charge carrying it, and when some candidates carry the charge's own
   code, only they remain (Malam's 50929-50931 carry A584-A586: the code is the link the amount cannot be). A charge with
   one candidate, a candidate no other charge holds: proposed. Anything else is left to a person, never guessed.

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
   document of OUTLIER or more (the deep check: 21,600,000 ₪, 8,000 x 2,700, on Synergy's card in 05.2026), counted where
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
from ..recon.cards import INVOICE, INVOICE_RECEIPT, card_of, day_of, money_of, number_of, type_name
from .b2b_paid import Books, account_cards, numbers_named
from .invoices import kind_of, label_of, month_of, months_back
from .view import _GAPS_SAID, B_BILLED, BILLABLE, BILLING, BOOKS_FILL_BUTTON, LEGEND_FLAGS, NO_ACCOUNT

TOL = a1.TOLERANCE_PER_DOC        # 1 ₪ a document, the contract's §0.3
WINDOW_DAYS = 45                  # FR-D2 (4): the deep check, 66 charges citing one invoice: 58 within 45 days of the demand
OUTLIER = Decimal("1000000")      # a document of a million ₪ or more before VAT is said, never summed silently
ZERO = Decimal("0")
CODE = re.compile(r"(?<![A-Za-z0-9])A[0-9]{3}(?![0-9])")   # app/books/store.py CODE_SQL, the same
MONTH = re.compile(r"20\d{2}-(?:0[1-9]|1[0-2])")

# The kinds of a gap, in the order a month lists them, with the words the page says (frontend/finance.js draws them as sent).
# `row` gaps are a charge's; `doc` gaps a document's.
GAPS = _GAPS_SAID   # their words are the legend's (app/desk/view.py), one list
GAP_WORDS = {k: w for k, _who, w in GAPS}
FILL_KIND = "books_b2b_ref_fill"   # FR-D2's chip on a charge (app/desk/view.py LEGEND_FLAGS, DESK_ACTIONS b2b_ref_fill)
FILL_ACTION = "b2b_ref_fill"
GAP_ORDER = {k: i for i, (k, _who, _w) in enumerate(GAPS)}


# ---- small readers ---------------------------------------------------------------------------------------------------
def codes_of(text: Any) -> set:
    """The cohort codes a text names: "A584" in "A584 בניית אתרים" or "פתיחת קורס 28.10.26 A583"."""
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
    """The same with VAT: a charge typed with VAT (FR-D5; Labor's two of 11.2026, 63,000 and 42,000) bills this."""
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
def _groups(rows: list) -> list:
    """The charges with a readable citation, joined through the numbers they share: [(rows, numbers)]."""
    parent: dict = {}

    def find(x: tuple) -> tuple:
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    cited = [(r, refs_of(r)) for r in rows]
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


def evidence(rows: list, books: Books, accounts: list, plain_sides: Optional[dict] = None,
             student_cited: Iterable = ()) -> dict:
    """{"cards": {Account id: its cards}, "extra": {Account id: the cards evidence adds}, "names": {Account id: name}} -
    rule 1 of the docstring. `rows`: the view's B2B Charge rows (app/desk/view.py), `accounts`: the reading's Accounts.
    Two guards keep a student's card a student's (this module's own review, 02.12: a company's charge citing a student's
    invoice-receipt at its amount pulled the student's card, and with it the student's name, into the companies' tab):
    a card any number of `student_cited` (Student Charge's references) sits on is never taken, and a card its documents
    alone say is a student's (`plain_sides`, cards.card_sides on the Accounts' keys: an invoice-receipt and no proforma -
    Defence's 10067 is judged so) is taken only when a tax invoice among the cited documents sits on it, which a student's
    card is not issued as a company's charge."""
    own = account_cards(accounts)
    student_cards = {card_of(d) for n in student_cited for d in books.holders.get(str(n), []) if card_of(d)}
    plain_sides = plain_sides or {}
    owners: dict = defaultdict(set)
    for aid, cs in own.items():
        for c in cs:
            owners[c].add(aid)
    extra: dict = defaultdict(set)
    for g_rows, g_nums in _groups(rows):
        aids = {r.get("account_id") for r in g_rows}
        if len(aids) != 1 or not all(_real_account(r) and r.get("amount_known") for r in g_rows):
            continue
        docs = {n: _one(books, n) for n in g_nums}
        if any(d is None for d in docs.values()):
            continue
        billed = sum((money_of(r.get("amount")) or ZERO for r in g_rows), ZERO)
        if not any(_balanced(billed, [f(d) for d in docs.values()]) for f in (signed_excl, signed_incl)):
            continue
        aid = aids.pop()
        for d in docs.values():
            c = card_of(d)
            if not c or c in own.get(aid, set()) or (owners.get(c, set()) - {aid}) or c in student_cards:
                continue
            if (plain_sides.get(c) or ("",))[0] == "student" and not any(
                    card_of(x) == c and role(x.get("doc_type")) == INVOICE for x in docs.values()):
                continue
            extra[aid].add(c)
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


def candidates(r: dict, documents: list, books: Books, cards: set, cited: set) -> list:
    """FR-D2 (1)-(5) for one charge: the documents it may be proposed, codes applied."""
    amount = money_of(r.get("amount"))
    mine = row_codes(r)
    out = []
    for d in documents:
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
    coded = [d for d in out if set(d.get("codes") or ()) & mine]
    return coded or out


def proposals(rows: list, documents: list, books: Books, ev: dict, cited: set) -> dict:
    """{item id: {"values": {"number"}, "documents": [number], "doc": the document, "billed": bool}} - rule 2: one
    candidate, held by no other charge. `cited`: every number a row of either charge board cites (loose numbers of an
    unreadable cell too: a document a row may cite is never proposed). A billed charge claims first (monday says its
    invoice was issued): the charges not billed yet are offered only what no billed charge could take - the live copy of
    02.12 showed why, a monthly charge's next month, not billed yet and of the same amount, took Fastlane's November
    invoice from its billed charge, and neither was proposed."""
    cards = ev.get("cards") or {}
    out: dict = {}
    taken: set = set()
    for billed, wants in ((True, wants_number), (False, wants_offer)):
        found = {r["id"]: [d for d in candidates(r, documents, books, cards.get(r["account_id"], set()), cited)
                           if number_of(d) not in taken] for r in rows if wants(r)}
        held = Counter(number_of(d) for ds in found.values() for d in ds)
        for item_id, ds in found.items():
            if len(ds) == 1 and held[number_of(ds[0])] == 1:
                n = number_of(ds[0])
                out[item_id] = {"values": {"number": n}, "documents": [n], "doc": ds[0], "billed": billed}
        taken |= set(held)       # every candidate of a billed charge, proposed or not: never offered to one not billed
    return out


# ---- 3. the months in two sides -----------------------------------------------------------------------------------------
def cancelled_pairs(documents: list, books: Books) -> dict:
    """{invoice number: the credit's number} of every invoice a credit cancels whole: a valid credit (a credit note, or an
    invoice below zero: FR-4's kind) that names numbers, each the one valid invoice carrying it, whose total before VAT is
    theirs together within the tolerance per invoice. A credit of part cancels nothing here: it stays a credit."""
    out = {}
    for c in documents:
        if c.get("status") != VALID_STATUS or kind_of(c) != "credit":
            continue
        named = numbers_named(c.get("refs_in_text")) or []
        invoices = [(n, _one(books, n)) for n in named]
        if not invoices or any(d is None or kind_of(d) != "invoice" for _n, d in invoices):
            continue
        totals = [money_of(d.get("total_excl")) for _n, d in invoices]
        size = money_of(c.get("total_excl"))
        if size is None or any(t is None for t in totals):
            continue
        if abs(abs(size) - sum((abs(t) for t in totals), ZERO)) <= TOL * len(totals):
            for n, _d in invoices:
                out[n] = number_of(c) or ""
    return out


def row_month(r: dict, nums: list, books: Books) -> Optional[str]:
    """A charge's month: the earliest of the documents it cites, else its demand day's, else its "B2B2C Month"."""
    days = [day_of(d.get("value_date")) for d in (_one(books, n) for n in nums) if d is not None]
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
            "amount": money_of(r.get("amount")) if r.get("amount_known") else None}


def _doc_ref(d: dict, show_card: bool = True) -> dict:
    """A document as a gap says it. `show_card` False: a card that is no company's (a student's, keyed by an ID number in
    the books) is never named in the companies' tab - a charge citing a student's document by mistake says only that."""
    return {"number": number_of(d) or "", "type": d.get("doc_type"), "type_name": type_name(d.get("doc_type")),
            "date": _iso(day_of(d.get("value_date"))), "card": str(d.get("account_name") or "") if show_card else "",
            "amount": money_of(d.get("total_excl"))}


def row_gap(r: dict, nums: list, readable: bool, books: Books, keys: dict, cards: set, pairs: dict,
            not_yet: Callable[[str], bool], company_doc: Callable[[dict], bool]) -> Optional[dict]:
    """The first gap of a billed charge, in GAPS' order, or None when its numbers are its invoices. A number not yet in the
    copy (`not_yet`: just past the end of its series) is no gap: the next hourly tick reads it. `keys`: every company's
    cards ({card: [Account names]}, the Accounts' keys with evidence's); `company_doc(d)`: whether the desk counts the
    document as a company's - only then is its card named (a student's card never is)."""
    if not readable:
        return _gap("ref_unreadable", row=_row_ref(r), cell=str(r.get("invoice") or ""))
    negative = (money_of(r.get("amount")) or ZERO) < 0
    for n in nums:
        held = books.holders.get(n) or []
        valid = [d for d in held if d.get("status") == VALID_STATUS]
        if not held:
            if not_yet(n):
                return None
            return _gap("ref_not_found", row=_row_ref(r), number=n)
        if len(held) > 1:
            return _gap("ref_twice", row=_row_ref(r), number=n)
        if not valid:
            return _gap("ref_draft", row=_row_ref(r), number=n)
        d = valid[0]
        k, c = kind_of(d), card_of(d)
        ref = _doc_ref(d, show_card=company_doc(d))
        if k is None or (k == "credit") != negative:
            return _gap("ref_not_invoice", row=_row_ref(r), number=n, document=ref)
        if k == "invoice" and n in pairs:
            return _gap("ref_cancelled", row=_row_ref(r), number=n, credit=pairs[n], document=ref)
        if _real_account(r) and c not in cards:
            others = sorted(set((keys or {}).get(c) or []) - {"", str(r.get("account") or "")}) if c else []
            if others:
                return _gap("ref_other_company", row=_row_ref(r), number=n, document=ref, accounts=others)
            return _gap("ref_other_card", row=_row_ref(r), number=n, document=ref)
    return None


def months(rows: list, documents: list, books: Books, ev: dict, sides_where: Callable[[dict], Optional[str]],
           fills: dict, cited: set, today: date, not_yet: Callable[[str], bool], keys: Optional[dict] = None) -> dict:
    """Rule 3: {"months": {month: {"billed", "standing", "cancelled", "credits", "gaps"}}, "totals": the same over the
    months, "no_month": the billed charges with no month, "later": those dated after the desk's month}. `sides_where(doc)`:
    where the desk counts a document (invoices.where_of on the sides with evidence); `cited`: every number a row of
    either board cites; `fills`: FR-D2's proposals (`proposals`). An invoice no charge cites that FR-D2 proposes is a gap
    `doc_no_row` with `proposed_to`, its charge: app/desk/books.py `merge` says it under that charge while the proposal is
    shown, and as an invoice no charge cites once it is not ("לא להציע", or a part held from another reading) -
    `shown_gaps`."""
    shown = months_back(today)
    span = set(shown)
    cards_of = ev.get("cards") or {}
    keys = keys if keys is not None else {c: [(ev.get("names") or {}).get(a, "") for a in aids]
                                          for c, aids in owners_of(ev).items()}
    pairs = cancelled_pairs(documents, books)
    proposed = {f["values"]["number"]: item_id for item_id, f in (fills or {}).items() if f.get("billed", True)}
    offered = {f["values"]["number"]: item_id for item_id, f in (fills or {}).items() if not f.get("billed", True)}
    by_id = {str(r["id"]): r for r in rows}

    def sums() -> dict:
        return {"count": 0, "total": ZERO}

    out = {m: {"month": m, "label": label_of(m), "billed": sums(), "standing": sums(), "cancelled": sums(),
               "credits": sums(), "gaps": []} for m in shown}
    no_month = {"billed": sums(), "gaps": []}
    later = sums()

    # monday's side: every charge "חויב" (a credit row - below zero - is checked, never summed as billed)
    all_groups = _groups(rows)
    group_of = {r["id"]: i for i, (g_rows, _g_nums) in enumerate(all_groups) for r in g_rows}
    judged_groups: set = set()
    for r in rows:
        if str(r.get("billing_idx") or "") != str(B_BILLED):
            continue
        nums, readable = refs_of(r)
        m = row_month(r, nums if readable else [], books)
        place = out[m] if m in span else no_month if m is None else None
        if m is not None and m not in span:
            if m > shown[0]:
                later["count"] += 1
            continue
        amount = money_of(r.get("amount")) if r.get("amount_known") else None
        if amount is not None and amount > 0:
            place["billed"]["count"] += 1
            place["billed"]["total"] += amount
        cards = cards_of.get(r.get("account_id"), set())
        if not nums:
            fill = fills.get(str(r["id"])) if fills else None
            g = _gap("billed_no_ref", row=_row_ref(r))
            if fill:
                g["offer"] = dict(_doc_ref(fill["doc"]), number=fill["values"]["number"])
            place["gaps"].append(g)
            continue
        g = row_gap(r, nums, readable, books, keys, cards, pairs, not_yet, lambda d: sides_where(d) == "companies")
        if g is not None:
            place["gaps"].append(g)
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
            place["gaps"].append(_gap(kind, row=_row_ref(r), rows=[_row_ref(x) for x in g_rows],
                                      numbers=sorted(g_nums, key=int), billed=billed, issued=issued,
                                      difference=billed - issued))

    # the books' side: every invoice and credit of the companies' cards, in its own month
    for d in documents:
        k = kind_of(d)
        if k is None or sides_where(d) != "companies":
            continue
        day = day_of(d.get("value_date"))
        m = month_of(day) if day else None
        if m not in span:
            continue
        n, size = number_of(d), abs(money_of(d.get("total_excl")) or ZERO)
        slot = out[m]
        if k == "invoice":
            if n in pairs:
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
                    slot["gaps"].append(g)
        else:
            named = numbers_named(d.get("refs_in_text")) or []
            if not (named and all(pairs.get(x) == n for x in named)):
                slot["credits"]["count"] += 1
                slot["credits"]["total"] += size
            if not named and n not in cited:
                g = _gap("credit_names_nothing", document=_doc_ref(d))
                twin = _twin(d, documents, books, pairs, cited)
                if twin is not None:
                    g["candidate"] = _doc_ref(twin)
                slot["gaps"].append(g)
        if size >= OUTLIER:
            slot["gaps"].append(_gap("outlier", document=_doc_ref(d)))

    for slot in list(out.values()) + [no_month]:
        slot["gaps"].sort(key=lambda g: (GAP_ORDER[g["kind"]], (g.get("row") or {}).get("name", ""),
                                         (g.get("document") or {}).get("number", "")))
        slot["gap_count"] = len(slot["gaps"])
    totals = {k: {"count": sum(out[m][k]["count"] for m in shown), "total": sum((out[m][k]["total"] for m in shown), ZERO)}
              for k in ("billed", "standing", "cancelled", "credits")}
    totals["gap_count"] = sum(out[m]["gap_count"] for m in shown)
    return {"months": [out[m] for m in shown], "totals": totals, "no_month": no_month, "later": later}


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


def fill_mark(fill: dict, row: dict) -> dict:
    """FR-D2's proposal as a chip of its charge (its words the legend's, filled) and the sentence its details say: the
    document, its day and total before VAT, why it is the one, and what "רישום מחשבשבת" writes."""
    d, n = fill["doc"], fill["values"]["number"]
    chip = next(t for k, t, _x in LEGEND_FLAGS["b2b"] if k == FILL_KIND).replace("{number}", n)
    code = sorted(set(d.get("codes") or ()) & row_codes(row))
    when = ("בתוך %d יום ממועד דרישת התשלום" % WINDOW_DAYS if day_of(row.get("demand"))
            else "בחודש שב-B2B2C Month")
    text = ("בחשבשבת יש %s %s מ-%s על %s ללא מע\"מ, בכרטיס של החברה, ששום שורה בלוחות החיובים לא מפנה אליה: היחידה בסכום "
            "הזה %s%s. %s מעדכן את המספר באסמכתת חשבונית."
            % (type_name(d.get("doc_type")), n, _dmy(day_of(d.get("value_date"))),
               "{:,.2f} ₪".format(money_of(d.get("total_excl")) or ZERO), when,
               (", עם קוד המחזור %s" % ", ".join(code)) if code else "", BOOKS_FILL_BUTTON))
    return {"kind": FILL_KIND, "chip": chip, "text": text, "documents": [n]}


def offer_said(fill: dict) -> str:
    """The sentence a charge not billed yet says of the invoice the books hold for it, under its "סימון חויב"."""
    d, n = fill["doc"], fill["values"]["number"]
    return ("בחשבשבת יש %s %s מ-%s על %s ללא מע\"מ, בכרטיס של החברה, ששום שורה בלוחות החיובים לא מפנה אליה: היחידה בסכום "
            "הזה. סימון %s ירשום אותה באסמכתת חשבונית, ואפשר לשנות או למחוק אותה בתיבה לפני השמירה."
            % (type_name(d.get("doc_type")), n, _dmy(day_of(d.get("value_date"))),
               "{:,.2f} ₪".format(money_of(d.get("total_excl")) or ZERO), "\"%s\"" % BILLING[B_BILLED]))
