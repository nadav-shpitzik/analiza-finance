"""FR-D3 as a mark, read only: a company charge that monday says is billed and not paid, while the books say with
certainty that the invoices it cites were paid in full (Nadav 30.11: "מה שאפשר לחבר לחשבשבת בוודאות גבוהה שווה לחבר";
Chava the same day: "כרגע היתרה הפתוחה היא לא עדכנית" - the open balance is monday's "סטטוס תשלום", which no one keeps).

A mark, never a write (MON-47: a gap between the board and the books goes to the bookkeeper as a question, never fixed by the
books): the row joins "לטיפול" (from the era, by the day the money came in) and its details say which document paid it; the
person presses "סימון שולם" (app/desk/view.py DESK_ACTIONS `b2b_paid`), as before. Its kind can be dismissed ("לא פער",
app/desk/dismissals.py), like every alert of the books. **Anything not certain marks nothing** - the hostile review of 30.11
proved twelve ways the first version marked a charge the books did not prove paid, and each is a rule below with its test.

THE CUSTOMER'S CARDS: the charge's own Account ("חברה" on the row) and the cards its "מפתח חשבשבת" names, read with the
desk's reading (`accounts`, by the Account's id - never by its name: two Accounts may share one). Every document below must
be on one of those cards; a masked key (an ID number or a ח.פ, "#") names no card.

WHAT IS CERTAIN (the rules' §3.3), and nothing else:
1. **A document counts** only when it is the one valid document carrying its number (FR-3), not answered "not found" by
   the books (`missing`, spec §4.2.5: the desk's every other proof refuses it), dated from the window of B2B Charge
   (FR-7, WINDOW_FROM) and named by no cancellation: no credit note (type 3), and no invoice, invoice-receipt or receipt below
   zero (FR-4), names its number in its text.
2. **An invoice-receipt pays itself** (FR-L12) - unless a match of the books credits it (rule 3b: a credit note, or a row
   not its own, settles it without money; the review of 14.12, finding 1).
3. **A receipt pays a tax invoice it names** (FR-L10, `books_asserted`: what the bookkeeper typed; `refs_in_text`, the
   numbers the copy read from its remarks, details and reference, spec §3.4). A receipt pays only when EVERY number it names
   that the copy holds is a tax invoice that counts (rule 1) on the customer's cards - one number of another kind, of
   another customer, carried twice, cancelled, or a range too long to read (RANGE_MAX), and it pays nothing. A receipt that
   names one invoice pays it its amount; one that names several pays each in full only when its amount is theirs together
   (within the tolerance per document); otherwise how it was split is the bookkeeper's (FR-L11, חוק החוזים §50).
3b. **A match pays the invoices in it** (FR-L9 restated, 14.12; ADR-0211 in the docs repo; app/books/matches.py, its
   docstring the rule): the books' own pairing, read from R-B ("התאמות לקוחות לאנליזה") - a balanced match of invoices and
   receipts only pays each of its invoices in full, the receipts named or not. Only when the invoice's number is on one
   row of the whole reading, that row is on the document's own card (one of the customer's) and its debit is the
   document's total with VAT to the agora, and the reading is whole and fresh (app/desk/books.py, MATCHES_STALE_S). A
   match that closes an invoice without a receipt (a credit note, a negative invoice row, a row the rule does not know)
   says the books settled it another way: no receipt that names it marks it paid either. One of invoices and journal
   lines only moves them (to another customer's card or to a bank, read live 14.12): it marks nothing and blocks
   nothing, so a receipt that names the invoice marks it as rule 3 says. A match's receipts are held to rule 4 as a
   receipt is: two of one amount on one day, and it marks nothing (FR-A2; the review of 14.12, finding 2).
3c. **One receipt pays one invoice's money once** (the review of 14.12, finding 3): a receipt that names a tax invoice that
   counts on the cards, whose own row in the matches (app/books/matches.py rule 6: its card, its amount and its day) sits
   in a match that pays and does not hold that invoice, says two things of one payment - its text one invoice, the
   bookkeeper's match another. Neither is certain: no invoice it names and none of that match's is marked, by any rule.
   Receipts alike (one card, amount and day) share their rows: a conflict is when they cannot each take one that agrees.
4. **Paid in full, and no more:** what the receipts that pay a tax invoice paid equals its total with VAT within the
   tolerance (A1's TOLERANCE_PER_DOC per receipt). Less is a part paid (the bookkeeper's to read); more, or two receipts of one
   amount on one day (FR-A2: a payment recorded twice), is not certain.
5. **The charge, not only its invoice** (FR-D1): the rows that cite an invoice, joined through the numbers they share, bill
   what their invoices bill - their "סכום לחיוב (ללא מע\"מ)" sums to the invoices' totals before VAT within the tolerance per
   document. A row of the group with an unreadable cell that may name one of them, or with no amount, and none is marked.

WHICH ROWS: a B2B Charge row whose "מצב חיוב" is "חויב" and whose "סטטוס תשלום" is "לא שולם", "שולם חלקית" or empty (a label
the desk does not know may well be paid: no claim), whose "אסמכתת חשבונית" is a readable list of numbers (A1's parse_refs),
each a document that counts (rule 1) on its Account's cards and paid in full (rules 2-4), in a group that bills them (rule 5).

WHAT LEAVES: per marked row, the mark (its chip, its whole words, its sentence - each document, how it was paid, each
receipt's own amount and its share - and its evidence for "לא פער"), the day the last of its money came in, the numbers it
cites and the statuses it was judged on (`merge` lays it only on a row that still reads so). To B2B Charge's members only.
Nothing is stored or logged.
"""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Any, Optional

from ..books.doctypes import VALID_STATUS, role
from ..books.matches import MatchBook
from ..recon import receipt_dates as a1
from ..recon.cards import (INVOICE, INVOICE_RECEIPT, KEY_MASK, card_of, day_of, money_of, money_text, norm_key, number_of,
                           type_name)
from . import dismissals as dz
from .reading import AC, B2
from .view import B_BILLED, B_CANCELLED, BP_PARTIAL, BP_UNPAID

KIND = "books_b2b_paid"
CHIP = "חשבשבת: שולם"
RECEIPT, CREDIT = "receipt", "credit"
TOLERANCE = a1.TOLERANCE_PER_DOC
AGORA = Decimal("0.01")
RANGE_MAX = 50                       # a range a receipt names is read as its numbers, up to this many; a longer one is not
WINDOW_FROM = date(2025, 11, 27)     # FR-7: B2B Charge starts 27.11.2025 (spec §3.5.2)
UNPAID = ("", BP_UNPAID, BP_PARTIAL)  # the payment statuses that claim the money did not all come in


def _money_text(v: Decimal) -> str:
    return money_text(v)   # cards.money_text: its shekel after a no-break space (backlog 0351)


def _dmy(d: Optional[date]) -> str:
    return d.strftime("%d.%m.%Y") if d else ""


def numbers_named(refs: Any) -> Optional[list]:
    """The document numbers a text names (`refs_in_text`): each number, and each range's numbers - or None when it names a
    range longer than RANGE_MAX, which is not read (what it holds is not certain); once each, as A1 reads a number."""
    out: list = []
    for ref in refs or ():
        text = str(ref).strip()
        if "-" in text:
            a, _, b = text.partition("-")
            if not (a.isdigit() and b.isdigit()) or not 0 <= int(b) - int(a) <= RANGE_MAX:
                return None
            out += [str(n) for n in range(int(a), int(b) + 1)]
        elif text.isdigit():
            out.append(str(int(text)))
    return list(dict.fromkeys(out))


def account_cards(accounts: list) -> dict:
    """{Account id: the cards its "מפתח חשבשבת" names} (a cell may name several, MON-43), never by the Account's name; a key
    the reading masked names none."""
    out: dict = {}
    for a in accounts or ():
        keys = {k for k in re.split(r"[,;/\s]+", norm_key(a.get(AC["hash_key"]))) if k and KEY_MASK not in k}
        out[str(a.get("id"))] = keys
    return out


def _signed(d: dict) -> Optional[Decimal]:
    total = money_of(d.get("total_incl"))
    return total if total is not None else money_of(d.get("total_excl"))


class Books:
    """The copy as rule 1 reads it, once per computation."""

    def __init__(self, documents: list):
        self.holders: dict = defaultdict(list)          # number -> every document carrying it, whatever its state
        for d in documents:
            n = number_of(d)
            if n is not None:
                self.holders[n].append(d)
        # rule 1: a number a cancellation names - a credit note, or an invoice, invoice-receipt or receipt below zero
        self.cancelled: set = set()
        for d in documents:
            if d.get("status") != VALID_STATUS:
                continue
            r, total = role(d.get("doc_type")), _signed(d)
            if r == CREDIT or (r in (INVOICE, INVOICE_RECEIPT, RECEIPT) and total is not None and total < 0):
                named = numbers_named(d.get("refs_in_text"))
                # a range too long to read cancels what it may hold: every number it spans, up to a thousand
                self.cancelled |= set(named) if named is not None else set(_spans(d.get("refs_in_text")))
        self.receipts = [d for d in documents if d.get("status") == VALID_STATUS and role(d.get("doc_type")) == RECEIPT
                         and not d.get("missing") and (_signed(d) or Decimal("0")) > 0
                         and (day_of(d.get("value_date")) or date.min) >= WINDOW_FROM]

    def counts(self, n: str, cards: set, roles: tuple) -> Optional[dict]:
        """The document carrying `n` when it counts (rule 1) on these cards, of one of these roles; else None."""
        held = self.holders.get(n) or []
        if len(held) != 1:
            return None
        d = held[0]
        total, day = money_of(d.get("total_incl")), day_of(d.get("value_date"))
        if (d.get("status") != VALID_STATUS or d.get("missing") or role(d.get("doc_type")) not in roles
                or total is None or total <= 0 or day is None or day < WINDOW_FROM or n in self.cancelled
                or card_of(d) not in cards):
            return None
        return d


def _spans(refs: Any) -> list:
    out: list = []
    for ref in refs or ():
        a, _, b = str(ref).strip().partition("-")
        if a.isdigit() and b.isdigit() and 0 <= int(b) - int(a) <= 1000:
            out += [str(n) for n in range(int(a), int(b) + 1)]
    return out


def doubted(books: Books, cards: set, matches: Optional[MatchBook]) -> set:
    """Rule 3c: the numbers no rule may mark on these cards, since one receipt would pay two invoices. The receipts of the
    books of one card, amount and day are a group, and its rows in the reading (app/books/matches.py rule 6) are their
    postings, one each: as many of them as there are rows (or receipts, when fewer) take a row of their own that does not
    gainsay their text (`_assigned`). When they cannot, every tax invoice that counts which one of them names, and every
    invoice of a paying match one of the rows sits in, is doubted. A receipt with no row of its amount is no evidence
    either way (read live 14.12: 3 of 101 in the window on a card R-B holds - two with no credit that day, one posted as a
    journal line, which no paying match holds; none split into rows). Two receipts alike, each naming its own invoice and
    matched to it, are no conflict (read live 14.12: two such on one card)."""
    out: set = set()
    if matches is None:
        return out
    groups: dict = defaultdict(list)
    for r in books.receipts:
        card = card_of(r)
        if card not in cards:
            continue
        named = frozenset(n for n in numbers_named(r.get("refs_in_text")) or ()
                          if books.counts(n, cards, (INVOICE,)) is not None)
        groups[(card, _signed(r), day_of(r.get("value_date")))].append(named)
    for (card, amount, day), named in groups.items():
        if not any(named):
            continue          # no receipt of the group names an invoice that counts: no text to gainsay a match
        rows = matches.receipt_rows(card, amount, day)
        if _assigned(named, rows, matches):
            continue
        out |= set().union(*named)
        for q in rows:
            m = matches.match_of(q)
            if m is not None and m.pays:
                out |= set(m.invoices())
    return out


def _assigned(named: list, rows: list, matches: MatchBook) -> bool:
    """Whether as many receipts of a group (`named`: what each names) as there can be - one per row, one row each, up to the
    fewer of the two - take a row among `rows` that does not gainsay them: a row in no match, or in one that does not pay,
    or in one that holds every invoice it names (augmenting paths; a group is a few receipts)."""
    def fits(i: int, j: int) -> bool:
        m = matches.match_of(rows[j])
        return m is None or not m.pays or named[i] <= set(m.invoices())

    owner: list = [None] * len(rows)

    def place(i: int, seen: set) -> bool:
        for j in range(len(rows)):
            if j not in seen and fits(i, j):
                seen.add(j)
                if owner[j] is None or place(owner[j], seen):
                    owner[j] = i
                    return True
        return False

    return sum(1 for i in range(len(named)) if place(i, set())) >= min(len(named), len(rows))


def paid_in_full(books: Books, cards: set, matches: Optional[MatchBook] = None) -> dict:
    """{number: how it was paid} of every invoice on these cards the books say was paid in full (rules 1-4): {"doc", "how":
    "itself", "receipts" or "matched", "receipts": [{"number", "date", "amount", "share"}], "on": the day the last of it
    came in}, and with "matched" its `match` ({"key", "number", "with": the other invoices in it}). `matches`: the reading of
    R-B when it is whole and fresh (rule 3b), else None."""
    out: dict = {}
    pays: dict = defaultdict(list)
    closed = matches.closed(cards) if matches is not None else set()   # rule 3b: settled without money, by the books
    credited = matches.credited(cards) if matches is not None else set()   # and an invoice-receipt's, by a credit
    twice_paid = doubted(books, cards, matches)                           # rule 3c: one receipt, two invoices
    for r in books.receipts:
        if card_of(r) not in cards:
            continue
        named = numbers_named(r.get("refs_in_text"))
        if not named:
            continue          # a range too long to read (None), or names nothing: it pays nothing
        held = [n for n in named if books.holders.get(n)]
        invoices = [(n, books.counts(n, cards, (INVOICE,))) for n in held]
        if not invoices or any(d is None for _, d in invoices):
            continue          # one number it names is no tax invoice that counts on these cards: it pays nothing
        amount = _signed(r)
        totals = [(n, money_of(d.get("total_incl"))) for n, d in invoices]
        if len(totals) == 1:
            pays[totals[0][0]].append((r, amount, amount))
        elif abs(amount - sum(t for _, t in totals)) <= TOLERANCE * len(totals):
            for n, total in totals:
                pays[n].append((r, amount, total))
    for n, got in pays.items():
        if n in closed or n in twice_paid:
            continue          # rule 3b: the books' own match closes it without a receipt; 3c: its receipt pays another
        d = books.counts(n, cards, (INVOICE,))
        total = money_of(d.get("total_incl"))
        paid = sum((share for _, _, share in got), Decimal("0"))
        twice = len({(day_of(r.get("value_date")), a) for r, a, _ in got}) < len(got)
        if abs(paid - total) > TOLERANCE * len(got) or twice:
            continue          # a part paid, more than its total, or one payment recorded twice: not certain
        days = [day_of(r.get("value_date")) for r, _, _ in got]
        out[n] = {"doc": d, "how": "receipts", "on": max((x for x in days if x), default=None),
                  "receipts": sorted(({"number": number_of(r) or "", "date": day_of(r.get("value_date")), "amount": a,
                                       "share": s} for r, a, s in got), key=lambda x: (x["date"] or date.min, x["number"]))}
    for n in (matches.invoices(cards) if matches is not None else ()):
        if n in out or n in closed or n in twice_paid:
            continue
        hit = matches.paid(n, cards)
        d = books.counts(n, cards, (INVOICE,))
        if hit is None or d is None:
            continue
        row, match = hit
        total = money_of(d.get("total_incl"))
        if card_of(d) != norm_key(row.key) or total is None or abs(row.debit - total) >= AGORA:
            continue          # the row is not this document's posting: its own card, its whole total
        got = match.receipts()
        if len({(r.day, r.credit) for r in got}) < len(got):
            continue          # rule 4: two of one amount on one day may be one payment recorded twice (FR-A2)
        out[n] = {"doc": d, "how": "matched", "on": max(r.day for r in got),
                  "receipts": [{"number": "", "date": r.day, "amount": r.credit, "share": r.credit} for r in got],
                  "match": {"key": row.key, "number": match.number, "with": [x for x in match.invoices() if x != n]}}
    for n in books.holders:
        if n not in out and n not in credited and n not in twice_paid:
            d = books.counts(n, cards, (INVOICE_RECEIPT,))
            if d is not None:
                out[n] = {"doc": d, "how": "itself", "receipts": [], "on": day_of(d.get("value_date"))}
    return out


def _said(n: str, p: dict) -> str:
    d = p["doc"]
    what = "%s %s" % (type_name(d.get("doc_type")), n)
    total = _money_text(money_of(d.get("total_incl")))
    if p["how"] == "itself":
        return "%s מ-%s על %s כולל מע\"מ, שמשלמת את עצמה" % (what, _dmy(day_of(d.get("value_date"))), total)
    if p["how"] == "matched":
        m = p["match"]
        others = ", יחד עם %s %s" % ("חשבונית" if len(m["with"]) == 1 else "חשבוניות", ", ".join(m["with"])) \
            if m["with"] else ""
        got = "; ".join("קבלה מ-%s על %s" % (_dmy(x["date"]), _money_text(x["amount"])) for x in p["receipts"])
        return "%s על %s כולל מע\"מ, שמותאמת בחשבשבת לקבלות (התאמה %s בכרטיס %s%s): %s" % (
            what, total, m["number"], m["key"], others, got)
    paid = "; ".join("קבלה %s מ-%s על %s%s" % (
        x["number"], _dmy(x["date"]), _money_text(x["amount"]),
        "" if x["share"] == x["amount"] else ", מתוכה %s לחשבונית הזו" % _money_text(x["share"])) for x in p["receipts"])
    return "%s על %s כולל מע\"מ, ששולמה: %s" % (what, total, paid)


def _order(numbers) -> list:
    return sorted(numbers, key=lambda n: (len(n), n))


def evidence(item_id: str, row: dict, cited: list, paid: dict) -> dict:
    """The fields a press of "לא פער" keeps (app/desk/dismissals.py EVIDENCE), each in one order (numbers sorted, as every
    evidence's): the row, its two statuses by index, what it cites, and each cited invoice's total and how it was paid, each
    receipt by its number, day, own amount and share - a new receipt, a status changed or a number retyped other than in
    order brings the mark back only when what it says changed."""
    cited = _order(cited)
    return {"kind": KIND, "row": str(item_id), "cited": cited, "billing": str(row.get("billing_idx") or ""),
            "payment": str(row.get("payment_idx") or ""),
            "invoices": [_invoice_evidence(n, paid[n]) for n in cited]}


def _invoice_evidence(n: str, p: dict) -> dict:
    """One cited invoice in the evidence: its total, how it was paid and each receipt - and, paid by a match (rule 3b),
    the match by its card and number and the other invoices in it, so a match the bookkeeper undid and made again, or one
    that took another invoice in, brings the mark back."""
    out = {"number": n, "total": dz.amount_text(p["doc"].get("total_incl")), "how": p["how"],
           "receipts": [{"number": x["number"], "date": x["date"].isoformat() if x["date"] else None,
                         "amount": dz.amount_text(x["amount"]), "share": dz.amount_text(x["share"])}
                        for x in p["receipts"]]}
    if p["how"] == "matched":
        out["match"] = "%s:%s" % (p["match"]["key"], p["match"]["number"])
        out["with"] = list(p["match"]["with"])
    return out


def _groups(raw_rows: list) -> tuple:
    """(the groups of B2B Charge rows that cite one another's numbers - {number: the group's id} and {group id: (rows,
    numbers)} - and the numbers an unreadable cell may name): rule 5. A cancelled row bills nothing and is in no group."""
    parent: dict = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    loose: set = set()
    cites: dict = {}
    for r in raw_rows:
        if str(r.get(B2["billing"] + "#") or "") == B_CANCELLED:
            continue
        refs = a1.parse_refs(r.get(B2["invoice"]))
        if refs is None:
            loose |= set(a1.loose_numbers(r.get(B2["invoice"])))
            continue
        if refs:
            cites[str(r["id"])] = refs
            for n in refs[1:]:
                parent[find("n:" + n)] = find("n:" + refs[0])
            find("n:" + refs[0])
    groups: dict = defaultdict(lambda: ([], set()))
    for item_id, refs in cites.items():
        g = find("n:" + refs[0])
        groups[g][0].append(item_id)
        groups[g][1].update(refs)
    return {n: find("n:" + n) for refs in cites.values() for n in refs}, dict(groups), loose


def marks(b2_raw: list, rows: list, documents: list, accounts: list, matches: Optional[MatchBook] = None) -> dict:
    """{item id: the mark} of every B2B Charge row of the view (`rows`, the view's) that the books say was paid in full
    while monday says it was not (rule "WHICH ROWS"). `accounts`: the desk's reading of the charges' Accounts. `matches`:
    R-B's reading when it is whole and fresh (rule 3b), else None."""
    books = Books(documents)
    cards_of = account_cards(accounts)
    raw_by_id = {str(r["id"]): r for r in b2_raw}
    group_of, groups, loose = _groups(b2_raw)
    paid_by_cards: dict = {}
    out: dict = {}
    for row in rows:
        if row.get("billing_idx") != B_BILLED or str(row.get("payment_idx") or "") not in UNPAID:
            continue
        cited = a1.parse_refs((raw_by_id.get(str(row["id"])) or {}).get(B2["invoice"]))
        cards = frozenset(cards_of.get(str(row.get("account_id")), ()))
        if not cited or not cards:
            continue
        if cards not in paid_by_cards:
            paid_by_cards[cards] = paid_in_full(books, set(cards), matches)
        paid = paid_by_cards[cards]
        if not all(n in paid for n in cited):
            continue
        # rule 5: the rows citing these invoices bill what the invoices bill
        g_rows, g_numbers = groups[group_of[cited[0]]]
        if g_numbers & loose or not all(n in paid for n in g_numbers):
            continue
        amounts = [money_of((raw_by_id.get(i) or {}).get(B2["amount"])) for i in g_rows]
        billed = sum((money_of(paid[n]["doc"].get("total_excl")) or Decimal("NaN") for n in g_numbers), Decimal("0"))
        if any(a is None for a in amounts) or not billed.is_finite() or \
                abs(sum(amounts, Decimal("0")) - billed) > TOLERANCE * len(g_numbers):
            continue
        status = "\"%s\"" % row["payment"] if row.get("payment") else "ריק"
        ordered = _order(cited)
        said = "; ".join(_said(n, paid[n]) for n in ordered)
        on = max((paid[n]["on"] for n in cited if paid[n]["on"]), default=None)
        mark = {"kind": KIND, "chip": CHIP, "documents": ordered,
                # rests on the matches' reading (rule 3b): a part shown once that reading is stale leaves it out
                # (app/desk/books.py `_current`; the review of 14.12, finding 5)
                "by_match": any(paid[n]["how"] == "matched" for n in g_numbers),
                "long": "בחשבשבת החשבונית שולמה (%s), וסטטוס התשלום %s" % (", ".join(ordered), status),
                "text": "לפי חשבשבת החיוב שולם: %s. סטטוס התשלום בשורה %s." % (said, status),
                "on": on.isoformat() if on else "",
                # what the mark was judged on: merge lays it only on a row that still reads so (a held part, the review)
                "judged": {"billing": str(row.get("billing_idx") or ""), "payment": str(row.get("payment_idx") or ""),
                           "cited": ordered}}
        mark["evidence"] = dz.digest(evidence(str(row["id"]), row, cited, paid))
        out[str(row["id"])] = mark
    return out


def still_judged(mark: dict, row: dict) -> bool:
    """Whether a row still reads as the mark was judged on (merge: a held part's mark on a newer reading): billed, a status
    that claims it is not all paid, and the same numbers cited."""
    judged = mark.get("judged") or {}
    if row.get("billing_idx") != B_BILLED or str(row.get("payment_idx") or "") not in UNPAID:
        return False
    cited = a1.parse_refs(row.get("invoice"))
    return cited is not None and _order(cited) == judged.get("cited")
