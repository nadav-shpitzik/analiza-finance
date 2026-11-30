"""FR-D3 as a mark, read only: a company charge that monday says is billed and not paid, while the books say with
certainty that every invoice it cites was paid in full (Nadav 30.11: "מה שאפשר לחבר לחשבשבת בוודאות גבוהה שווה לחבר";
Chava the same day: "כרגע היתרה הפתוחה היא לא עדכנית" - the open balance is monday's "סטטוס תשלום", which no one keeps).

A mark, never a write (MON-47: a gap between the board and the books goes to the bookkeeper as a question, never fixed by the
books): the row joins "לטיפול" (from the era, by the day the money came in) and its details say which document paid it; the
person presses "סימון שולם" (app/desk/view.py DESK_ACTIONS `b2b_paid`), as before. Its kind can be dismissed ("לא פער",
app/desk/dismissals.py), like every alert of the books.

WHAT IS CERTAIN (the rules' §3.3), and nothing else:
1. **An invoice-receipt pays itself** (FR-L12): a cited document of type 2 is paid in full by its own issue.
2. **A receipt that names its invoice** (FR-L10, `books_asserted`: what the bookkeeper typed): a valid receipt (type 31)
   whose text (`refs_in_text`: the numbers the copy read from its remarks, details and reference, spec §3.4) names a valid
   tax invoice (type 1) of the same customer - the same card, or two cards one Account names (Defence pays across cards)
   - and only a card a key names (a masked key, an ID number or a ח.פ, names none: no certainty). A receipt that names one
   invoice pays it its whole amount; one that names several pays each in full only when its amount is theirs together
   (within the tolerance per document); otherwise how it was split is the bookkeeper's (FR-L11, חוק החוזים §50) and it
   pays none of them here.
3. **Paid in full:** what the receipts that name a tax invoice paid covers its total with VAT, within the tolerance
   (A1's TOLERANCE_PER_DOC). Less is no mark: a part paid, or a part credited and the rest paid, is the bookkeeper's to
   read in Hashavshevet, never a guess here.

WHICH ROWS: a B2B Charge row whose "מצב חיוב" is "חויב" and whose "סטטוס תשלום" is not "שולם" (not paid, partly paid, or
empty), whose "אסמכתת חשבונית" is a readable list of numbers (A1's parse_refs), each the one valid document carrying it
(FR-3) and paid in full by rule 1 or 2. Every number, or no mark: a row is paid when all it cites is.

WHAT LEAVES: per marked row, the mark (its chip, its whole words, its sentence - each document, how it was paid, the
receipts' numbers, days and amounts, as the companies' list already shows documents - and its evidence for "לא פער"), the
day the last of its money came in, and its open money (`open_money`: the part of "יתרה פתוחה" the books say was paid).
To B2B Charge's members only (the companies' tab). Nothing is stored or logged.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Any, Optional

from ..books.doctypes import VALID_STATUS, role
from ..recon import receipt_dates as a1
from ..recon.cards import INVOICE, INVOICE_RECEIPT, card_of, day_of, money_of, norm_key, number_of, type_name
from . import dismissals as dz
from .reading import B2
from .view import B_BILLED, BP_PAID

KIND = "books_b2b_paid"
CHIP = "חשבשבת: שולם"
RECEIPT = "receipt"
TOLERANCE = a1.TOLERANCE_PER_DOC
RANGE_MAX = 50    # a range a receipt names ("50887-50891") is read as its numbers, up to this many


def _money_text(v: Decimal) -> str:
    return "{:,.2f} ₪".format(v)


def _dmy(d: Optional[date]) -> str:
    return d.strftime("%d.%m.%Y") if d else ""


def numbers_named(refs: Any) -> list:
    """The document numbers a receipt's text names (`refs_in_text`): each number, and each range's numbers when it is no
    longer than RANGE_MAX; once each, as A1 reads a number (no leading zero)."""
    out: list = []
    for ref in refs or ():
        text = str(ref).strip()
        if "-" in text:
            a, _, b = text.partition("-")
            if a.isdigit() and b.isdigit() and 0 <= int(b) - int(a) <= RANGE_MAX:
                out += [str(n) for n in range(int(a), int(b) + 1)]
            continue
        if text.isdigit():
            out.append(str(int(text)))
    return list(dict.fromkeys(out))


def unique_valid(documents: list) -> dict:
    """{number: the one valid document carrying it} (FR-3: a number two valid documents carry names neither)."""
    held: dict = defaultdict(list)
    for d in documents:
        n = number_of(d)
        if n is not None and d.get("status") == VALID_STATUS:
            held[n].append(d)
    return {n: ds[0] for n, ds in held.items() if len(ds) == 1}


def same_customer(a: dict, b: dict, keys: dict) -> bool:
    """Two documents of one customer, with certainty: one card, or two cards one Account names. A card no key names (a
    masked or empty key) is no card here."""
    ca, cb = card_of(a), card_of(b)
    if ca is None or cb is None:
        return False
    if ca == cb:
        return True
    return bool(set(keys.get(norm_key(ca), ())) & set(keys.get(norm_key(cb), ())))


def paid_invoices(documents: list, keys: dict) -> dict:
    """{number: how it was paid} of every valid invoice the books say was paid in full (rules 1-3): {"doc", "how":
    "itself" or "receipts", "receipts": [{"number", "date", "amount"}], "paid", "on": the day the last of it came in}."""
    valid = unique_valid(documents)
    out: dict = {}
    for n, d in valid.items():
        total = money_of(d.get("total_incl"))
        if role(d.get("doc_type")) == INVOICE_RECEIPT and total is not None and total > 0:
            out[n] = {"doc": d, "how": "itself", "receipts": [], "paid": total, "on": day_of(d.get("value_date"))}
    pays: dict = defaultdict(list)
    for r in documents:
        if r.get("status") != VALID_STATUS or role(r.get("doc_type")) != RECEIPT:
            continue
        amount = money_of(r.get("total_incl"))
        if amount is None or amount <= 0:
            continue
        named = []
        for n in numbers_named(r.get("refs_in_text")):
            inv = valid.get(n)
            if inv is None or role(inv.get("doc_type")) != INVOICE:
                continue
            total = money_of(inv.get("total_incl"))
            if total is None or total <= 0 or not same_customer(r, inv, keys):
                continue
            named.append((n, total))
        if not named:
            continue
        if len(named) == 1:
            pays[named[0][0]].append((r, amount))
        elif abs(amount - sum(t for _, t in named)) <= TOLERANCE * len(named):
            for n, total in named:
                pays[n].append((r, total))
        # else: the receipt names several invoices and its amount is not theirs together - how it was split is the
        # bookkeeper's (FR-L11); it pays none of them here
    for n, got in pays.items():
        inv = valid[n]
        total = money_of(inv.get("total_incl"))
        paid = sum((a for _, a in got), Decimal("0"))
        if paid >= total - TOLERANCE:
            days = [day_of(r.get("value_date")) for r, _ in got]
            out[n] = {"doc": inv, "how": "receipts", "paid": paid,
                      "on": max((x for x in days if x), default=None),
                      "receipts": sorted(({"number": number_of(r) or "", "date": day_of(r.get("value_date")), "amount": a}
                                          for r, a in got), key=lambda x: (x["date"] or date.min, x["number"]))}
    return out


def _said(n: str, p: dict) -> str:
    d = p["doc"]
    what = "%s %s" % (type_name(d.get("doc_type")), n)
    if p["how"] == "itself":
        return "%s מ-%s על %s כולל מע\"מ, שמשלמת את עצמה" % (what, _dmy(day_of(d.get("value_date"))),
                                                             _money_text(money_of(d.get("total_incl"))))
    paid = "; ".join("קבלה %s מ-%s על %s" % (x["number"], _dmy(x["date"]), _money_text(x["amount"])) for x in p["receipts"])
    return "%s על %s כולל מע\"מ, ששולמה: %s" % (what, _money_text(money_of(d.get("total_incl"))), paid)


def evidence(item_id: str, row: dict, cited: list, paid: dict) -> dict:
    """The fields a press of "לא פער" keeps (app/desk/dismissals.py EVIDENCE): the row, its two statuses by index, what it
    cites, and each cited invoice's total and how it was paid - a new receipt, or a status changed, brings the mark back."""
    return {"kind": KIND, "row": str(item_id), "cited": list(cited), "billing": str(row.get("billing_idx") or ""),
            "payment": str(row.get("payment_idx") or ""),
            "invoices": [{"number": n, "total": dz.amount_text(paid[n]["doc"].get("total_incl")), "how": paid[n]["how"],
                          "receipts": [{"number": x["number"], "date": x["date"].isoformat() if x["date"] else None,
                                        "amount": dz.amount_text(x["amount"])} for x in paid[n]["receipts"]]}
                         for n in cited]}


def marks(b2_raw: list, rows: list, documents: list, keys: dict) -> dict:
    """{item id: the mark} of every B2B Charge row of the view (`rows`, the view's) that the books say was paid in full
    while monday says it was not (rule "WHICH ROWS")."""
    paid = paid_invoices(documents, keys)
    raw_by_id = {str(r["id"]): r for r in b2_raw}
    out: dict = {}
    for row in rows:
        if row.get("billing_idx") != B_BILLED or row.get("payment_idx") == BP_PAID:
            continue
        cited = a1.parse_refs((raw_by_id.get(str(row["id"])) or {}).get(B2["invoice"]))
        if not cited or not all(n in paid for n in cited):
            continue
        status = "\"%s\"" % row["payment"] if row.get("payment") else "ריק"
        said = "; ".join(_said(n, paid[n]) for n in cited)
        on = max((paid[n]["on"] for n in cited if paid[n]["on"]), default=None)
        mark = {"kind": KIND, "chip": CHIP, "documents": list(cited),
                "long": "בחשבשבת החשבונית שולמה (%s), וסטטוס התשלום %s" % (", ".join(cited), status),
                "text": "לפי חשבשבת החיוב שולם: %s. סטטוס התשלום בשורה %s." % (said, status),
                "on": on.isoformat() if on else ""}
        mark["evidence"] = dz.digest(evidence(str(row["id"]), row, cited, paid))
        out[str(row["id"])] = mark
    return out
