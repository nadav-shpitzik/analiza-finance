"""What the books say was invoiced to the companies, month by month (Chava and Pini, 30.11: "כמה חשבוניות הוצאנו ללקוחות
בי טו בי לפי חודש", beside "יתרה פתוחה": "סה"כ חשבוניות שהופקו החודש וסכום"). Read only, from the copy the desk already
holds (app/desk/books.py `compute`, one whole copy and one reading), never from monday: a charge row is no invoice, and
the board's statuses lag the books (the open balance's own lesson of 30.11).

WHAT COUNTS, each by a rule the desk already keeps (the rules' §2):
1. **An invoice issued:** a valid document (status 1; a draft is none, FR-2) of type 1 or 2 - a tax invoice or a tax
   invoice-receipt, the two a charge row cites (cards.LISTED_ROLES) - with a total that is not below zero. A proforma (78) is
   a demand and never an invoice (FR-L8); type 88 is the company's own (FR-5); a receipt (31) pays, it is not issued.
2. **A credit, apart:** a valid credit note (type 3), or a type 1 or 2 below zero (a cancellation, FR-4). Counted and
   summed in its own columns, as its size (a positive amount), never netted into the invoices' count: the invoices' count
   and sum are what Hashavshevet's list of documents of those types shows for the month, so a person can tie them.
3. **The month** is the document's date (`value_date`, "תאריך" in Hashavshevet: the date a document is filed under; the
   date every rule of the desk reads), by its calendar month. MONTHS months: the desk's own month (the view's `today`,
   Israel's day) and the ones before it, newest first, each listed even when nothing was issued in it.
4. **A company's** is the desk's own side of a card (cards.card_sides and side_of, FR-6 until B3's sort codes): a card
   that is an Account's "מפתח חשבשבת". The vouchers' card (cards.VOUCHER_CARD, Defence's vouchers, FR-D1) is counted
   apart while no Account owns it (`cards.vouchers_apart`: since 03.12 its invoices are B2B Charge rows, and once those
   rows cite them the card is the Account's by evidence, its invoices that Account's); a card whose side is not clear is
   counted apart too, and said only where the unclear documents are (a member of
   both charge boards: app/desk/view.py `visible_part` drops `books_unclear`); a student's card is the students' tab's,
   never here.
5. **Before VAT** (`total_excl`), as every figure of the companies' tab (FR-M3). A document without one is counted and
   never summed, and said (`no_total`): a sum that silently leaves one out would pass for whole. A document the books
   answered "not found" stays in every figure until a person confirms it gone (spec §4.2.5), as everywhere in the desk, and
   says so on its line (`missing`). A document with no date in the copy, or dated after the desk's month, falls in no
   month: each part counts it in its totals (`undated`, `later`), and the page says it.

WHAT LEAVES: per month its counts and sums, and its companies' documents (number, type, date, the card's name as the
copy cleaned it, the Accounts that name the card, the amount before VAT) - what the companies' tab already shows of a
document - to B2B Charge's members only; the vouchers' and the unclear counts and sums, never their documents here.
Money is Decimal, as text in the answer (view.json_safe); nothing is stored or logged.

THE SUMMARY'S MONTHS (07.12, Chava for Pini: "כל חודש כמה יצאו חשבוניות ללקוחות עסקים וכמה לסטודנטים בסיכום
הפיננסי"): `series`, counts and sums only, per part and per month of the summary's table (app/desk/summary.py
`table_months`, which reaches back to January of the year before, past these twelve). Computed in the same pass as the
months above, each document placed by the same rules 1-4 (`_placed`), so a month both hold is the same numbers in both -
but for a document of a million ₪ or more before VAT (cards.OUTLIER, `outlier`; backlog 0351, 16.12): it is out of the
series' cells and in `outliers`, the same sums of those documents alone, per part and month, so the summary says it under
its table. One typed a thousand times over (the deep check of 02.12) made its month's cell many times the month's real
invoices, and the credit that undoes it names another invoice, so no rule pairs the two (a pair by amount alone is no
rule: the docs repo's alignment with the books of 03.12, §16.4). The cells and `outliers` together are every document,
as the month's revenue report counts them (tests/test_desk_revenue.py holds the two equal).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Optional

from ..books.doctypes import VALID_STATUS, role
from ..recon.cards import (INVOICE, INVOICE_RECEIPT, day_of, money_of, norm_key, number_of, outlier, side_of, type_name,
                           vouchers_apart)
from .view import HE_MONTHS

MONTHS = 12          # the desk's month and the eleven before it
CREDIT = "credit"    # app/books/doctypes.py: type 3
ZERO = Decimal("0")
# the heading of the view and the figure's words (frontend/finance.js draws them; the legend says them, app/desk/view.py)
TITLE = "חשבוניות לחברות לפי חודש"
# the figure beside "יתרה פתוחה", in Chava's own words ("סה"כ חשבוניות שהופקו החודש"): the desk's own month. One label for
# every month, so the legend holds it as drawn (tests/test_desk_books_page.py: every label is monday's or the legend's)
FIGURE = "חשבוניות שהופקו החודש"
ABOUT = ("חשבוניות מס וחשבוניות מס/קבלה תקפות שהופקו בחשבשבת, בכרטיס שהוא מפתח חשבשבת של חברה בלוח החברות, לפי החודש של "
         "תאריך המסמך. הסכומים ללא מע\"מ. חשבוניות זיכוי, וחשבונית בסכום שלילי, בעמודה נפרדת ולא מקטינות את מספר "
         "החשבוניות. טיוטות וחשבונות עסקה לא נספרים.")
# the students' tab (30.11, Chava: "תוכל לעשות אותו דבר בי טו סי?"): the same, on the students' cards, with VAT as the tab
TITLE_STUDENTS = "חשבוניות לסטודנטים לפי חודש"
ABOUT_STUDENTS = ("חשבוניות מס וחשבוניות מס/קבלה תקפות שהופקו בחשבשבת, בכרטיס של סטודנט/ית, לפי החודש של תאריך המסמך. "
                  "כרטיס של סטודנט/ית: כרטיס שיש בו חשבונית מס/קבלה ואין בו חשבון עסקה, ושאינו מפתח חשבשבת של חברה. "
                  "הסכומים כוללים מע\"מ. חשבוניות זיכוי, וחשבונית בסכום שלילי, בעמודה נפרדת ולא מקטינות את מספר "
                  "החשבוניות. טיוטות לא נספרות.")


def month_of(d: date) -> str:
    return "%04d-%02d" % (d.year, d.month)


def months_back(today: date, n: int = MONTHS) -> list:
    """The months of the view, newest first: `today`'s and the n-1 before it, as "YYYY-MM"."""
    y, m, out = today.year, today.month, []
    for _ in range(n):
        out.append("%04d-%02d" % (y, m))
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    return out


def label_of(month: str) -> str:
    """"2026-11" as the page says it: "נובמבר 2026"."""
    y, m = month.split("-")
    return "%s %s" % (HE_MONTHS[int(m) - 1], y)


def kind_of(doc: dict) -> Optional[str]:
    """"invoice", "credit", or None for a document that is neither (another type, or not valid): rules 1 and 2."""
    if doc.get("status") != VALID_STATUS:
        return None
    r = role(doc.get("doc_type"))
    if r == CREDIT:
        return "credit"
    if r not in (INVOICE, INVOICE_RECEIPT):
        return None
    total = money_of(doc.get("total_incl"))
    if total is None:
        total = money_of(doc.get("total_excl"))
    return "credit" if total is not None and total < 0 else "invoice"


def where_of(doc: dict, sides: dict) -> Optional[str]:
    """"companies", "students", "vouchers" or "unclear" (rule 4): the desk's own side of the document's card."""
    if vouchers_apart(doc, sides):
        return "vouchers"
    side, _why = side_of(doc, sides)
    return {"company": "companies", "student": "students", "unclear": "unclear"}.get(side)


# each part's basis (FR-M3): the companies' tab says every amount before VAT, the students' with it
BASIS = {"companies": "excl", "students": "incl"}
BASES = ("excl", "incl")


def _sums() -> dict:
    out = {"count": 0, "credits": 0}
    for b in BASES:
        out.update({"total_" + b: ZERO, "credits_" + b: ZERO, "no_total_" + b: 0})
    return out


def _amounts(doc: dict) -> dict:
    return {b: money_of(doc.get("total_" + b)) for b in BASES}


def _add(sums: dict, kind: str, amounts: dict) -> None:
    """A document into its part's sums, on both bases, by its size - an invoice's as its line says it (`_entry`), so a month
    always ties to the documents it opens to, even when the books' two totals disagree in sign (the review of 30.11: a tax
    invoice of +20 with VAT and -500 before it, a taxable line and a larger exempt discount, took 500 off a month whose line
    said +500). Its kind is FR-4's as the desk reads it everywhere (`kind_of`, by the total with VAT, as cards.place_of)."""
    sums["count" if kind == "invoice" else "credits"] += 1
    for b, amount in amounts.items():
        if amount is None:
            sums["no_total_" + b] += 1
        else:
            sums[("total_" if kind == "invoice" else "credits_") + b] += abs(amount)


def _net(sums: dict, basis: str) -> dict:
    """The sums with each basis' net, and `no_total` of the part's own basis (what its page says)."""
    return dict(sums, **{"net_" + b: sums["total_" + b] - sums["credits_" + b] for b in BASES},
                no_total=sums["no_total_" + basis])


def _entry(doc: dict, kind: str, keys: dict) -> dict:
    day = day_of(doc.get("value_date"))
    # a credit's line says its amount below zero, whatever sign the books wrote it with: it takes away
    sign = 1 if kind == "invoice" else -1
    return dict({"number": str(doc.get("doc_number") or ""), "type": doc.get("doc_type"),
                 "type_name": type_name(doc.get("doc_type")), "date": day.isoformat() if day else "", "kind": kind,
                 "card": str(doc.get("account_name") or ""),
                 "accounts": sorted(set(keys.get(norm_key(doc.get("account_key")), []))),
                 "missing": bool(doc.get("missing"))},
                **{"amount_" + b: None if a is None else sign * abs(a) for b, a in _amounts(doc).items()})


def _order(e: dict) -> tuple:
    n = number_of({"doc_number": e["number"]})
    return (e["date"], int(n) if n is not None else 0)


SUMMED = ("count", "credits") + tuple(k + b for b in BASES for k in ("total_", "credits_", "no_total_"))
# the parts of `series`, each one of `where_of`'s
SERIES_PARTS = ("companies", "students", "vouchers", "unclear")


def _placed(doc: dict, sides: dict, b2b_cited: set) -> Optional[tuple]:
    """(kind, part, month) of a document as every view here reads it (rules 1-4) - month None when the copy holds no date -
    or None when it is neither an invoice nor a credit. A number B2B Charge cites is never a student's (`by_month`)."""
    kind = kind_of(doc)
    if kind is None:
        return None
    where = where_of(doc, sides)
    if where == "students" and number_of(doc) in b2b_cited:
        where = "unclear"
    day = day_of(doc.get("value_date"))
    return kind, where, month_of(day) if day else None


def by_month(documents: list, sides: dict, keys: dict, today: date, b2b_cited: Optional[set] = None,
             series_months: Optional[list] = None) -> dict:
    """{"months": [one per month of `months_back(today)`, newest first: its sums (rule 1-5), `net_excl`, its companies'
    documents newest first, and the vouchers' sums], "totals": the same summed over the months - the companies' tab's, as
    before; "students": the same of the students' cards (30.11, Chava: "תוכל לעשות אותו דבר בי טו סי?"); "unclear": {month:
    sums} and its "totals"} - the unclear apart, so a reader who may not see the unclear documents is answered without them.
    Every sum on both bases (`total_excl`, `total_incl`, ...): each tab reads its own (BASIS). `b2b_cited`: the numbers
    B2B Charge's rows cite - a document one of them cites is a company's, whatever its card says, so it is never counted
    as a student's: on a card no Account names it is unclear (the review of 30.11: a company's invoice-receipt on a card
    keyed by a masked ח.פ reached a member of Student Charge alone, its number, name and amount). `series_months`: the
    summary's months, and "series" their sums per part of SERIES_PARTS ({month: sums with `net_*`}, no document), with
    `outside` (each part's `undated` and `later`, the same counts as the totals') and `outliers` (the same shape, of the
    documents of cards.OUTLIER or more alone, which the parts' cells leave out: the module's last paragraph)."""
    b2b_cited = b2b_cited or set()
    months = months_back(today)
    series = {p: {m: _sums() for m in series_months or ()} for p in SERIES_PARTS}
    outliers = {p: {m: _sums() for m in series_months or ()} for p in SERIES_PARTS}
    parts = {p: {m: dict(_sums(), month=m, label=label_of(m), documents=[]) for m in months} for p in BASIS}
    vouchers = {m: _sums() for m in months}
    unclear = {m: _sums() for m in months}
    # a valid invoice or credit that falls in no month of the view is counted and said, each in its own part, never lost
    # silently (the review of 30.11: an undated one on the vouchers' card or an unclear card was in no count): with no date
    # in the copy (`undated`), or dated after the desk's month (`later`); one older than the twelfth month is history
    outside = {p: {"undated": 0, "later": 0} for p in ("companies", "students", "vouchers", "unclear")}
    for d in documents:
        placed = _placed(d, sides, b2b_cited)
        if placed is None:
            continue
        kind, where, m = placed
        amounts = _amounts(d)
        if where in series and m in series[where]:
            _add((outliers if outlier(d) else series)[where][m], kind, amounts)
        if m not in vouchers:
            if where in outside and (m is None or m > months[0]):
                outside[where]["undated" if m is None else "later"] += 1
            continue
        if where in parts:
            _add(parts[where][m], kind, amounts)
            parts[where][m]["documents"].append(_entry(d, kind, keys))
        elif where == "vouchers":
            _add(vouchers[m], kind, amounts)
        elif where == "unclear":
            _add(unclear[m], kind, amounts)
    out: dict = {}
    for part, rows in parts.items():
        basis = BASIS[part]
        listed, total, apart = [], _sums(), _sums()
        for m in months:
            row = rows[m]
            row["documents"].sort(key=_order, reverse=True)
            row["missing"] = sum(1 for e in row["documents"] if e["missing"])
            for k in SUMMED:
                total[k] += row[k]
                apart[k] += vouchers[m][k]
            # the vouchers' card (Defence's, a company's card: FR-D1) is the companies' tab's to say, never the students':
            # a member of Student Charge alone is told nothing of it (tests/test_desk_books.py, the gate)
            listed.append(dict(_net(row, basis), **({"vouchers": _net(vouchers[m], basis)} if part == "companies" else {})))
        totals = dict(_net(total, basis), **outside[part])
        if part == "companies":
            totals["vouchers"] = dict(_net(apart, basis), **outside["vouchers"])
        out[part] = {"months": listed, "totals": totals}
    unclear_total = _sums()
    for m in months:
        for k in SUMMED:
            unclear_total[k] += unclear[m][k]
    return {"months": out["companies"]["months"], "totals": out["companies"]["totals"], "students": out["students"],
            "unclear": {"months": {m: _net(unclear[m], "excl") for m in months},
                        "totals": dict(_net(unclear_total, "excl"), **outside["unclear"])},
            "series": {"months": list(series_months or ()), "outside": outside,
                       "outliers": {p: {m: _net(sums, "excl") for m, sums in outliers[p].items()} for p in SERIES_PARTS},
                       **{p: {m: _net(sums, "excl") for m, sums in series[p].items()} for p in SERIES_PARTS}}}
