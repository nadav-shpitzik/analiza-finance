"""The month's revenue report (08.12, Chava's "סיווג הכנסות במנדיי 11.26"; the docs repo's spec §12.4, slice 1):
app/desk/revenue.py, computed in app/desk/books.py `compute` and laid on the summary by `merge` (summary.with_books).
Each rule of the module's docstring with its test, the credits' marks one path at a time, and an oracle: every month of a
random copy recomputed by brute force, and tied to the summary's invoices by month. Fixtures are synthetic: invented names,
no ID number."""
from __future__ import annotations

import random
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.desk import books as db
from app.desk import revenue as rv
from app.desk import summary as sm
from app.desk import view as fd
from app.recon import cards
from tests.desk_fixtures import b2, sc, snap
from tests.test_desk_books import AS_OF, copy, doc, run
from tests.test_desk_invoices import KEYS

D = Decimal


def company(number, total="11800", excl=None, day="2026-11-03", doc_type=1, card="30001", name="חברה בדויה", **kw):
    return doc(number, total=total, excl=excl, day=day, doc_type=doc_type, card=card, name=name, **kw)


def named(d: dict, *numbers) -> dict:
    """A document whose own text names these numbers (`refs_in_text`, as the copy keeps it)."""
    return dict(d, refs_in_text=[str(n) for n in numbers])


def issued(d: dict, stock_id: int) -> dict:
    """A document with the copy's id: WizCloud's stockID, one sequence for every type, in the order they were made
    (app/books/sync.py walks it upward for new documents). The fixtures' `doc` takes its number for it."""
    return dict(d, stock_id=stock_id)


def report(part: dict, month: str = "2026-11") -> dict:
    return part["month_report"]["by_month"][month]


def doc_of(rep: dict, number) -> dict:
    return next(e for e in rep["documents"] if e["number"] == str(number))


# ---- rules 1-3: the documents, their side and their amounts ----------------------------------------------------------------
def test_the_lines_of_each_side_are_its_documents_by_type_signed_by_kind():
    """Rules 1-4: an invoice-receipt (type 2) and a tax invoice (type 1) on their lines, a credit note and an invoice below zero
    on the credits' line below zero, each side apart; a draft, a proforma, a receipt and the company's own are in none."""
    docs = [doc(62600, total="4000", excl="3389.83"), doc(62601, total="2000", excl="1694.92", card="20002", name="נועה כהן"),
            doc(50600, doc_type=1, total="1180", excl="1000"), doc(70500, doc_type=3, total="590", excl="500"),
            doc(62602, total="-236", excl="-200"),                         # an invoice-receipt below zero: a credit
            doc(62603, status=0), doc(40500, doc_type=78, card="40009"), doc(80500, doc_type=31, card="40009"),
            doc(10010, doc_type=88, card="40009"),
            company(50700, total="11800", excl="10000"), company(63000, doc_type=2, total="5900", excl="5000"),
            company(70600, doc_type=3, total="1180", excl="1000")]
    part, _v, _r = run([], docs, keys=KEYS)
    nov = report(part)
    st, b = nov["students"], nov["b2b"]
    assert (st["invoice_receipts"]["count"], st["invoice_receipts"]["incl"]) == (2, D("6000"))
    assert (st["invoices"]["count"], st["invoices"]["incl"], st["invoices"]["excl"]) == (1, D("1180"), D("1000"))
    assert (st["credits"]["count"], st["credits"]["incl"], st["credits"]["excl"]) == (2, D("-826"), D("-700"))
    assert (st["net"]["count"], st["net"]["incl"]) == (5, D("6354"))
    assert (b["invoices"]["count"], b["invoice_receipts"]["count"], b["credits"]["count"]) == (1, 1, 1)
    assert (b["net"]["excl"], b["net"]["incl"]) == (D("14000"), D("16520"))
    assert nov["count"] == 8 and len(nov["documents"]) == 8
    assert {e["number"] for e in nov["documents"]} == {"62600", "62601", "50600", "70500", "62602", "50700", "63000", "70600"}
    assert doc_of(nov, 62602)["kind"] == "credit" and doc_of(nov, 62602)["incl"] == D("-236")
    assert doc_of(nov, 70500)["incl"] == D("-590") and doc_of(nov, 50700)["excl"] == D("10000")


def test_a_credit_written_above_zero_takes_away_all_the_same():
    """Rule 3: a credit's size, below zero, whatever sign the books wrote it with - her credits are written below zero."""
    part, _v, _r = run([], [doc(62600), doc(70500, doc_type=3, total="-590", excl="-500"),
                            doc(70501, doc_type=3, total="590", excl="500")], keys=KEYS)
    cr = report(part)["students"]["credits"]
    assert (cr["count"], cr["incl"], cr["excl"]) == (2, D("-1180"), D("-1000"))


def test_an_unclear_card_is_a_side_of_its_own_never_swallowed():
    """Rule 2: a card whose side is not clear (a tax invoice alone, no Account) is "לא ברור" in the split, with why on its
    document; it is in neither the students' lines nor the companies'."""
    docs = [doc(62600), doc(50600, doc_type=1, total="1180", excl="1000", card="40001", name="מישהו")]
    part, _v, _r = run([], docs, keys=KEYS)
    nov = report(part)
    assert nov["unclear"]["net"]["excl"] == D("1000") and nov["students"]["net"]["count"] == 1
    assert [s["side"] for s in nov["split"]] == ["b2b", "students", "unclear"]
    assert next(s for s in nov["split"] if s["side"] == "unclear")["excl"] == D("1000")
    e = doc_of(nov, 50600)
    assert e["side"] == "unclear" and e["unclear_why"] == db.UNCLEAR_WHY["no_invoice_receipt"]


def test_a_number_b2b_charge_cites_is_never_a_students_and_says_why():
    """Rule 2, `invoices._placed`: an invoice-receipt on a card that reads as a student's, whose number a B2B Charge row cites,
    is unclear, and its line says so."""
    part, _v, _r = run([], [doc(62600), doc(62601, card="20009", name="כרטיס")], [b2(1, invoice="62601")], keys=KEYS)
    e = doc_of(report(part), 62601)
    assert e["side"] == "unclear" and e["unclear_why"] == rv.CITED_BY_B2B_SAID


def test_a_document_with_no_total_is_counted_and_in_no_sum_and_one_not_found_stays_in_every_figure():
    """Rule 3: a document the copy holds no total for is counted, in no sum of that basis, and said; one the books answered
    "not found" stays in every figure and says so on its line."""
    docs = [doc(62600), doc(62601, total=None), doc(62602, missing=True)]
    part, _v, _r = run([], docs, keys=KEYS)
    nov = report(part)
    ir = nov["students"]["invoice_receipts"]
    assert (ir["count"], ir["incl"], ir["no_incl"], ir["no_excl"]) == (3, D("8000"), 1, 1)
    assert nov["no_total"] == 1 and nov["missing"] == 1
    assert doc_of(nov, 62602)["missing"] is True and "missing" not in doc_of(nov, 62600)
    assert doc_of(nov, 62601)["incl"] is None


def test_the_month_is_the_documents_date_and_the_outside_is_counted():
    """Rule 1: the month of `value_date`; one with no date, or after the current month, is in no month and counted."""
    docs = [doc(62600, day="2026-10-31"), doc(62601, day="2026-11-01"), doc(62602, day=None), doc(62603, day="2026-12-02")]
    part, _v, _r = run([], docs, keys=KEYS)
    r = part["month_report"]
    assert report(part, "2026-10")["count"] == 1 and report(part, "2026-11")["count"] == 1
    assert r["outside"] == {"undated": 1, "later": 1}
    assert r["outside_said"] == ["מסמך אחד בלי תאריך בעותק נתוני חשבשבת, ולכן לא באף חודש",
                                 "מסמך אחד בתאריך אחרי החודש הנוכחי, ולכן לא באף חודש"]


def test_the_months_are_the_summarys_table_newest_first_and_it_opens_on_the_month_before():
    """The report's months are the summary's table (summary.table_months), newest first; it opens on the month before the
    desk's month (Chava closes a month after it ends) - or, in the desk's first month, on that month."""
    part, view, _r = run([], [doc(62600)], keys=KEYS)
    r = part["month_report"]
    assert [m["key"] for m in r["months"]] == list(reversed(sm.table_months(fd.day(view["today"]))))
    assert r["default"] == "2026-10" and r["months"][1]["label"] == "אוקטובר 2026"
    assert rv.default_month(date(2026, 1, 15), ["2026-01"]) == "2026-01"
    assert rv.default_month(date(2027, 1, 3), sm.table_months(date(2027, 1, 3))) == "2026-12"
    assert rv.default_month("2026-12-08", []) is None


# ---- rule 5: the business customers -----------------------------------------------------------------------------------------
def test_a_business_customer_is_its_accounts_else_its_cards_name_the_largest_first_with_its_share():
    """Rule 5: one line per customer - the Accounts that name its card ("A / B" when two do), or the card's own name when
    none does (the vouchers' card); its net before VAT, its share of the side; the largest first."""
    docs = [company(50700, total="11800", excl="10000"),
            company(50701, total="5900", excl="5000", card="30002", name="כרטיס שני"),
            company(70600, doc_type=3, total="1180", excl="1000", card="30002", name="כרטיס שני"),
            company(50702, total="35400", excl="30000", card="10091", name="שוברים בדויים")]
    part, _v, _r = run([], docs, keys=KEYS)
    cs = report(part)["b2b"]["customers"]
    assert [c["name"] for c in cs] == ["שוברים בדויים", "חברה בדויה", "חברה שנייה / חברה שנייה בע\"מ"]
    assert [c["excl"] for c in cs] == [D("30000"), D("10000"), D("4000")]
    assert [c["share"] for c in cs] == [D("68.2"), D("22.7"), D("9.1")]
    assert (cs[2]["count"], cs[2]["invoices"], cs[2]["credits"]) == (2, 1, 1)
    assert report(part)["b2b"]["net"]["excl"] == D("44000")
    assert doc_of(report(part), 50701)["customer"] == "חברה שנייה / חברה שנייה בע\"מ"
    assert doc_of(report(part), 50701)["card"] == "כרטיס שני" and doc_of(report(part), 50701)["key"] == "30002"


def test_two_cards_of_one_account_are_one_customer():
    keys = {"30001": ["חברה בדויה"], "30003": ["חברה בדויה"]}
    docs = [company(50700, excl="10000"), company(50701, excl="2000", card="30003", name="סניף")]
    part, _v, _r = run([], docs, keys=keys)
    cs = report(part)["b2b"]["customers"]
    assert [(c["name"], c["excl"], c["count"]) for c in cs] == [("חברה בדויה", D("12000"), 2)]


# ---- rules 6-7: the split and the shares -------------------------------------------------------------------------------------
def test_the_split_is_each_sides_net_before_vat_and_its_share_of_the_three():
    """Rule 6: the students' net before VAT is the books' own `total_excl` summed - never their with-VAT net divided (the
    spec's §12.2: that is how her students close). Rule 7: one decimal, half up; a total of zero has no share."""
    docs = [doc(62600, total="4000", excl="3389.83"), doc(62601, total="4000", excl="3389.84"),
            doc(70500, doc_type=3, total="1000", excl="847.46"), company(50700, total="11800", excl="10000")]
    part, _v, _r = run([], docs, keys=KEYS)
    nov = report(part)
    split = {s["side"]: s for s in nov["split"]}
    assert split["students"]["excl"] == D("5932.21") and split["b2b"]["excl"] == D("10000")
    assert nov["total_excl"] == D("15932.21")
    assert (split["b2b"]["share"], split["students"]["share"], split["unclear"]["share"]) == (D("62.8"), D("37.2"), D("0.0"))
    assert nov["students"]["credits_share"] == D("12.5")
    assert rv.share(D("1"), D("0")) is None and rv.share(D("1"), D("8")) == D("12.5") and rv.share(D("1"), D("16")) == D("6.3")
    empty = report(part, "2026-09")
    assert empty["total_excl"] == 0 and all(s["share"] is None for s in empty["split"])
    assert empty["students"]["credits_share"] is None and empty["b2b"]["customers"] == []


def test_review_a_month_whose_total_is_not_above_zero_has_no_shares():
    """The hostile review of 08.12, 8: a month of credits alone divided by a total below zero, and every share flipped its
    sign (a side of -150 of -100 was "150%"). Each share is still rounded alone, as the legend says."""
    docs = [doc(70500, doc_type=3, total="1180", excl="1000"), company(70600, doc_type=3, total="590", excl="500")]
    part, _v, _r = run([], docs, keys=KEYS)
    nov = report(part)
    assert nov["total_excl"] == D("-1500") and [s["share"] for s in nov["split"]] == [None, None, None]
    assert nov["total_share"] is None and [c["share"] for c in nov["b2b"]["customers"]] == [None]
    assert nov["students"]["credits_share"] is None
    assert rv.share(D("-5"), D("-10")) is None and rv.share(D("5"), D("-10")) is None
    assert [rv.share(D("1"), D("3"))] * 3 == [D("33.3")] * 3 and "99.9" in rv.SPLIT_ABOUT


# ---- rule 8: what a credit is ------------------------------------------------------------------------------------------------
def marks_of(sc_rows=(), docs=(), b2_rows=(), keys=None) -> dict:
    part, _v, _r = run(list(sc_rows), list(docs), list(b2_rows), keys=keys or KEYS)
    out = {}
    for m in part["month_report"]["by_month"].values():
        for e in m["documents"]:
            if e["kind"] == "credit":
                out[e["number"]] = (e["mark"], e["why"])
    return out


@pytest.mark.parametrize("row", [dict(st="4"), dict(st="5", refund="1000"), dict(st="4", refund_date="2026-11-12")])
def test_a_refund_is_a_student_charge_row_citing_the_credit_whose_status_says_the_money_went_back(row):
    """8a: "תשלום הוחזר" or "הוחזר חלקי" by index."""
    got = marks_of([sc(1, credit_ref="70500", **row)], [doc(62600), doc(70500, doc_type=3)])
    assert got == {"70500": ("refund", "refund_row")}


@pytest.mark.parametrize("row", [dict(st="1", refund="4000"), dict(st="1", refund_date="2026-11-12"),
                                 dict(st="0", refund="4000"), dict(st="2", credit_approved="4000"),
                                 dict(st="0", credit_approved="4000"), dict(st="1", credit_approved="4000", refund="100")])
def test_review_a_row_the_desk_flags_as_contradicting_itself_decides_nothing(row):
    """The hostile review of 08.12, 4: a refund amount or day on a status that says none went out, or an approved amount on
    a status other than "שולם", is an exception of the desk ("אחד מהם לא נכון": view.py's `refund_amount_on_status`,
    `refund_date_on_status`, `credit_on_status`) - never a refund made or approved here."""
    rows = [sc(1, credit_ref="70500", **row)]
    got = marks_of(rows, [doc(62600), doc(70500, doc_type=3)])
    assert got == {"70500": ("unknown", "row_contradicts")}
    flags = fd.build_view(snap(sc_rows=rows), date(2026, 11, 25))["b2c"]["rows"][0]["flags"]
    assert {"refund_amount_on_status", "refund_date_on_status", "credit_on_status"} & set(flags), flags


def test_an_approved_refund_not_made_yet_is_a_refund_not_transferred_and_a_row_with_neither_is_not_known():
    """8b, and 8d's `cited_without_refund`: a row citing it with only "סכום לזיכוי" is a refund not yet transferred; with
    nothing, it is not known what the credit is. A refund made wins over an approval on another row."""
    docs = [doc(62600), doc(70500, doc_type=3), doc(70501, doc_type=3), doc(70502, doc_type=3)]
    rows = [sc(1, credit_ref="70500", credit_approved="4000"), sc(2, credit_ref="70501"),
            sc(3, credit_ref="70502", credit_approved="4000"), sc(4, credit_ref="70502", st="4")]
    assert marks_of(rows, docs) == {"70500": ("refund_pending", "refund_approved"),
                                    "70501": ("unknown", "cited_without_refund"), "70502": ("refund", "refund_row")}


def test_an_unreadable_credit_cell_is_no_evidence():
    """8a: only a readable "אסמכתת זיכוי" cites: "70500 ו-70501" is not read as either."""
    got = marks_of([sc(1, credit_ref="70500 ו-70501", st="4")], [doc(62600), doc(70500, doc_type=3)])
    assert got == {"70500": ("unknown", "no_evidence")}


def test_a_live_b2b_credit_row_citing_it_is_a_cancellation_and_a_cancelled_row_is_none():
    """8c: monday recorded it - a live B2B Charge row below zero cites the credit. A row "בוטל" is no evidence."""
    docs = [company(50700), company(70600, doc_type=3), company(70601, doc_type=3)]
    rows = [b2(1, amount="-1000", invoice="70600"), b2(2, amount="-1000", invoice="70601", billing=str(fd.B_CANCELLED))]
    assert marks_of([], docs, rows) == {"70600": ("cancelled", "b2b_credit_row"), "70601": ("unknown", "no_evidence")}


UNPAID_DOCS = [doc(50600, doc_type=1, total="1180", excl="1000"), doc(50601, doc_type=1, total="2360", excl="2000"),
               doc(62600),
               named(doc(70500, doc_type=3, total="3540", excl="3000.50"), 50600, 50601),   # whole, within 1 ₪ a document
               doc(50602, doc_type=1, total="1180", excl="1000"),
               named(doc(70501, doc_type=3, total="590", excl="500"), 50602)]               # half of it
UNPAID_ROWS = [sc(1, st="0", invoice="50600"), sc(2, st="0", invoice="50601"), sc(3, st="0", invoice="50602")]


def test_a_credit_naming_unpaid_tax_invoices_of_its_card_cancels_or_reduces_them():
    """8c: it names tax invoices of its card that every charge row citing them marks "לא שולם", none named by a receipt,
    and is their sum within the tolerance (whole) or less (part)."""
    got = marks_of(UNPAID_ROWS, UNPAID_DOCS)
    assert got == {"70500": ("cancelled", "cancels_invoice"), "70501": ("cancelled", "reduces_invoice")}
    part, _v, _r = run(UNPAID_ROWS, UNPAID_DOCS, keys=KEYS)
    assert doc_of(report(part), 70500)["said"] == rv.WHY_SAID["cancels_invoice"] % "50600, 50601"
    # a company's: B2B Charge's "לא שולם" (payment index 2) is the same evidence; a cancelled row is none
    docs = [company(50700, excl="1000", total="1180"), named(company(70600, doc_type=3, excl="1000", total="1180"), 50700)]
    assert marks_of([], docs, [b2(1, payment=fd.BP_UNPAID, invoice="50700")]) == {"70600": ("cancelled", "cancels_invoice")}
    assert marks_of([], docs, [b2(1, payment=fd.BP_UNPAID, invoice="50700", billing=str(fd.B_CANCELLED))]) == \
        {"70600": ("unknown", "invoice_payment_unknown")}


@pytest.mark.parametrize("rows, why", [
    ([], "invoice_payment_unknown"),                                                    # no row: nothing is known
    ([sc(1, st="0", invoice="50600"), sc(2, st="0", invoice="50601")], "invoice_payment_unknown"),   # 50602 has none
    (UNPAID_ROWS + [sc(4, st="2", invoice="50602")], "invoice_payment_unknown"),        # "יש בעיה" says nothing
    (UNPAID_ROWS + [sc(4, st="0", invoice="50602 ו-50603")], "invoice_payment_unknown"),  # an unreadable cell may name it
    (UNPAID_ROWS + [sc(4, st="1", invoice="50602")], "credit_of_paid_document"),        # "שולם": money came in
])
def test_review_no_receipt_naming_an_invoice_is_never_by_itself_evidence_money_did_not_come_in(rows, why):
    """The hostile review of 08.12, 1: "ואין קבלה שמפנה אליה: לא נכנס עליה כסף" was said of an invoice no receipt's text
    names - absence. A cancellation needs a charge row saying "לא שולם", and no row saying otherwise."""
    got = marks_of(rows, UNPAID_DOCS)
    assert got["70501"] == ("unknown", why), got
    part, _v, _r = run(rows, UNPAID_DOCS, keys=KEYS)
    said = doc_of(report(part), 70501)["said"]
    assert "50602" in said and "לא נכנס עליה כסף" not in said


def test_review_a_receipt_naming_a_long_range_paid_every_number_in_it_and_a_credit_naming_one_is_not_read():
    """The hostile review of 08.12, 5: a range longer than RANGE_MAX was dropped whole - a receipt naming 50600-50660
    paid nothing, and a credit naming such a range said it names nothing."""
    docs = [doc(50630, doc_type=1, total="1180", excl="1000"), named(doc(80500, doc_type=31, total="1180"), "50600-50660"),
            named(doc(70500, doc_type=3, total="1180", excl="1000"), 50630),
            named(doc(70501, doc_type=3, total="1180", excl="1000"), "50000-50200")]
    rows = [sc(1, st="0", invoice="50630")]
    got = marks_of(rows, docs)
    assert got == {"70500": ("unknown", "credit_of_paid_document"), "70501": ("unknown", "named_range_long")}
    assert str(rv.RANGE_MAX) in rv.WHY_SAID["named_range_long"]


def test_review_an_invoice_two_credits_name_is_cancelled_by_neither():
    """The hostile review of 08.12, 3: two credits naming one unpaid invoice were two cancellations of it (b2b_books'
    `cancelled_pairs` credits neither; here a part counts too)."""
    docs = [doc(50600, doc_type=1, total="1180", excl="1000"), doc(62600),
            named(doc(70500, doc_type=3, total="1180", excl="1000"), 50600),
            named(doc(70501, doc_type=3, total="590", excl="500"), 50600)]
    got = marks_of([sc(1, st="0", invoice="50600")], docs)
    assert got == {"70500": ("unknown", "named_twice"), "70501": ("unknown", "named_twice")}


def test_a_credit_naming_a_document_money_came_in_on_is_not_known():
    """8d: an invoice-receipt, or a tax invoice a receipt names - money came in, so the credit may be a refund or a
    cancellation; no row says which."""
    docs = [doc(62600), named(doc(70500, doc_type=3), 62600),
            doc(50600, doc_type=1, total="1180", excl="1000"), named(doc(80500, doc_type=31, total="1180"), 50600),
            named(doc(70501, doc_type=3, total="1180", excl="1000"), 50600)]
    assert marks_of([], docs) == {"70500": ("unknown", "credit_of_paid_document"),
                                  "70501": ("unknown", "credit_of_paid_document")}


def test_a_credit_naming_what_does_not_fit_or_is_not_in_the_copy_says_so():
    """8d: another card, a credit larger than the invoice, or a number the copy does not hold as one valid document."""
    docs = [doc(50600, doc_type=1, total="1180", excl="1000", card="20002", name="אחר"), doc(62600),
            named(doc(70500, doc_type=3, total="1180", excl="1000"), 50600),        # the invoice is another card's
            doc(50601, doc_type=1, total="1180", excl="1000"),
            named(doc(70501, doc_type=3, total="2360", excl="2000"), 50601),        # larger than the invoice
            named(doc(70502, doc_type=3, total="1180", excl="1000"), 49999)]        # not in the copy
    assert marks_of([], docs) == {"70500": ("unknown", "named_does_not_fit"), "70501": ("unknown", "named_does_not_fit"),
                                  "70502": ("unknown", "named_not_in_copy")}


def test_a_credit_followed_by_a_new_invoice_of_its_amount_on_its_card_is_a_cancellation_each_new_one_answering_one():
    """8c: within REISSUE_DAYS after it, a later document, the same amount with VAT within the tolerance; the earliest
    credit takes the new invoice, and a second credit of the same amount is not answered by it."""
    docs = [issued(doc(62600, day="2026-11-01"), 1), issued(doc(70500, doc_type=3, day="2026-11-02"), 2),
            issued(doc(70501, doc_type=3, day="2026-11-03"), 3), issued(doc(62601, total="4000.60", day="2026-11-10"), 4),
            issued(doc(70502, doc_type=3, day="2026-11-04", card="20002", name="נועה כהן"), 5),
            issued(doc(62602, day="2026-11-19", card="20002", name="נועה כהן"), 6)]           # 15 days after: too late
    assert marks_of([], docs) == {"70500": ("cancelled", "reissued"), "70501": ("unknown", "no_evidence"),
                                  "70502": ("unknown", "no_evidence")}
    part, _v, _r = run([], docs, keys=KEYS)
    assert doc_of(report(part), 70500)["said"] == rv.WHY_SAID["reissued"] % ("62601", "10.11.2026")


def test_review_a_reissue_is_found_by_the_cards_key_never_by_a_name():
    """The hostile review of 08.12, 2: grouped by `side_card`, two students' masked cards of one name were one card, and one
    student's refund was "cancelled" by another's invoice. A masked key names no card: never tried."""
    from app.books.clean import clean

    masked = clean("123456789")[0]
    docs = [issued(doc(62600, day="2026-11-01", card=masked, name="נועה כהן"), 1),
            issued(doc(70500, doc_type=3, day="2026-11-02", card=masked, name="נועה כהן"), 2),
            issued(doc(62601, day="2026-11-05", card=masked, name="נועה כהן"), 3)]
    assert marks_of([], docs) == {"70500": ("unknown", "no_evidence")}
    keyed = [dict(d, account_key="20003") for d in docs]
    assert marks_of([], keyed) == {"70500": ("cancelled", "reissued")}


def test_review_a_row_citing_a_number_two_documents_carry_decides_neither():
    """The hostile review of 08.12, 6 (FR-3): one row citing 5000 marked both a credit note 5000 and an invoice-receipt
    5000 below zero on another card a refund."""
    docs = [doc(62600), doc(5000, doc_type=3, total="1000"),
            doc(5000, total="-1000", card="20002", name="נועה כהן") | {"stock_id": 9002}]
    got = marks_of([sc(1, credit_ref="5000", st="4")], docs)
    assert got == {"5000": ("unknown", "number_shared")}
    part, _v, _r = run([sc(1, credit_ref="5000", st="4")], docs, keys=KEYS)
    assert [e["why"] for e in report(part)["documents"] if e["kind"] == "credit"] == ["number_shared"] * 2


def test_a_new_invoice_made_before_the_credit_is_no_reissue_even_on_its_day():
    """8c: "after it" is the copy's order of making (stockID): an invoice of the same day and amount made before the credit
    is the one it may cancel, never its reissue - and the credit says nothing it does not know."""
    docs = [issued(doc(62600, day="2026-11-02"), 2), issued(doc(70500, doc_type=3, day="2026-11-02"), 3)]
    assert marks_of([], docs) == {"70500": ("unknown", "no_evidence")}
    docs = [issued(doc(70500, doc_type=3, day="2026-11-02"), 3), issued(doc(62600, day="2026-11-02"), 4)]
    assert marks_of([], docs) == {"70500": ("cancelled", "reissued")}


def test_the_strongest_evidence_wins_and_every_credit_carries_a_mark_and_its_sentence():
    """Rule 8's order: a refund made before monday's B2B row and before the credit's own text."""
    docs = [doc(50600, doc_type=1, total="1180", excl="1000"), doc(62600),
            named(doc(70500, doc_type=3, total="1180", excl="1000"), 50600)]
    got = marks_of([sc(1, credit_ref="70500", st="4")], docs, [b2(1, amount="-1000", invoice="70500")])
    assert got == {"70500": ("refund", "refund_row")}
    part, _v, _r = run([sc(1, credit_ref="70500", st="4")], docs, keys=KEYS)
    e = doc_of(report(part), 70500)
    assert e["said"] == rv.WHY_SAID["refund_row"] and rv.MARK_WORDS[e["mark"]] == "החזר כספי"
    assert report(part)["credits"]["refund"]["count"] == 1 and report(part)["credits"]["unknown"]["count"] == 0
    assert set(rv.WHY_SAID) == set(rv.WHY) and set(rv.MARK_WORDS) == set(rv.MARKS)


def test_the_credits_by_mark_sum_to_the_months_credits():
    docs = [doc(62600), doc(70500, doc_type=3), doc(70501, doc_type=3, total="1000"), company(50700),
            company(70600, doc_type=3, total="1180", excl="1000")]
    part, _v, _r = run([sc(1, credit_ref="70500", st="4")], docs, [b2(1, amount="-1000", invoice="70600")], keys=KEYS)
    nov = report(part)
    by_mark = nov["credits"]
    assert sum(x["count"] for x in by_mark.values()) == sum(nov[s]["credits"]["count"] for s in ("students", "b2b", "unclear"))
    assert sum(x["incl"] for x in by_mark.values()) == sum(nov[s]["credits"]["incl"] for s in ("students", "b2b", "unclear"))
    assert (by_mark["refund"]["count"], by_mark["cancelled"]["count"], by_mark["unknown"]["count"]) == (1, 1, 1)


# ---- what leaves: on the summary, from the part shown, to a member of both boards --------------------------------------------
def laid(part: dict, view: dict, state: str = "ok", reasons=()) -> dict:
    merged = db.merge(view, dict(part, state=state, reasons=list(reasons), as_of=AS_OF, key="k"))
    return merged["summary"]["month_report"]


def test_the_report_is_laid_on_the_summary_held_too_and_says_why_when_there_is_none():
    part, view, _r = run([], [doc(62600)], keys=KEYS)
    ok = laid(part, view)
    assert ok["state"] == "ok" and ok["default"] == "2026-10" and ok["by_month"]["2026-11"]["count"] == 1
    held = laid(part, view, "held", ["copy_stale"])
    assert held["state"] == "held" and held["by_month"] and sm.REV_HELD_SAID in held["said"]
    none = laid(part, view, "none", ["copy_incomplete"])
    assert none["state"] == "none" and none["by_month"] is None and sm.REV_NONE_SAID in none["said"]
    assert laid(part, view, "off") is None
    assert laid(dict(part, month_report={"error": "ValueError"}), view)["state"] == "error"
    assert laid(dict(part, month_report=None), view)["said"] == sm.REV_NOT_YET_SAID


def test_review_the_report_never_replaces_the_summarys_own_revenue_figure():
    """The page tests found it (08.12): the report was laid as the summary's `revenue`, the key of the year's revenue
    figure ("הכנסות 2026"), so every merged answer lost that figure. The report is `month_report`, and the figure is the
    summary's own, untouched, whatever the part's state."""
    part, view, _r = run([], [doc(62600)], keys=KEYS)
    figure = view["summary"]["revenue"]
    assert set(figure) >= {"total", "b2b", "students"}
    for state in ("ok", "held", "none", "off"):
        merged = db.merge(view, dict(part, state=state, reasons=[], as_of=AS_OF, key="k"))
        assert merged["summary"]["revenue"] == figure, state
        assert "months" not in merged["summary"]["revenue"] and "by_month" not in merged["summary"]["revenue"]
    assert db.merge(view, dict(part, state="ok", reasons=[], as_of=AS_OF, key="k"))["summary"]["month_report"]["by_month"]


def test_only_a_member_of_both_charge_boards_is_sent_the_report():
    part, view, _r = run([], [doc(62600)], keys=KEYS)
    merged = db.merge(view, dict(part, state="ok", reasons=[], as_of=AS_OF, key="k"))
    assert fd.visible_part(merged, True, True)["summary"]["month_report"]["by_month"]
    assert fd.visible_part(merged, True, False)["summary"] is None
    assert fd.visible_part(merged, False, True)["summary"] is None


def test_a_failure_of_the_report_is_its_own_and_said_by_class(monkeypatch, caplog):
    def boom(*_a, **_k):
        raise ZeroDivisionError("a name and 4000")
    monkeypatch.setattr(rv, "month_reports", boom)
    part, view, _r = run([], [doc(62600)], keys=KEYS)
    assert part["month_report"] == {"error": "ZeroDivisionError"} and part["invoices"]["months"]
    assert laid(part, view)["state"] == "error" and "4000" not in caplog.text and "ZeroDivisionError" in caplog.text


def test_no_key_of_six_digits_or_more_leaves_and_the_answer_is_json_safe():
    """The copy masks a key of six digits or more ("#"); the report shows such a key as none."""
    part, view, _r = run([], [doc(62600, card="#"), doc(62601, card="20001")], keys=KEYS)
    rep = report(part)
    assert doc_of(rep, 62600)["key"] == "" and doc_of(rep, 62601)["key"] == "20001"
    safe = fd.json_safe(laid(part, view))
    assert safe["by_month"]["2026-11"]["students"]["net"]["incl"] == "8000"


# ---- an oracle: every month of a random copy by brute force, and tied to the invoices by month --------------------------------
def _random_copy(seed: int) -> list:
    rnd = random.Random(seed)
    cards = [("20001", "דנה לוי"), ("20002", "נועה כהן"), ("30001", "חברה בדויה"), ("30002", "כרטיס שני"),
             ("10091", "שוברים בדויים"), ("40001", "מישהו"), ("#", "מוסתר"), ("", "")]
    out, n = [], 50000
    for _ in range(120):
        n += rnd.randint(1, 3)
        card, name = rnd.choice(cards)
        t = rnd.choice([1, 2, 2, 2, 3, 31, 78, 88])
        total = D(rnd.choice(["4000", "1180", "590", "11800", "0", "-236", "3540.5", "25488000", "-1180000"]))
        excl = None if rnd.random() < 0.05 else (total / D("1.18")).quantize(D("0.01"))
        day = None if rnd.random() < 0.03 else (date(2026, 1, 1) + timedelta(days=rnd.randint(0, 360))).isoformat()
        d = doc(n, total=None if rnd.random() < 0.03 else str(total), day=day, doc_type=t, card=card, name=name,
                status=1 if rnd.random() < 0.95 else 0, missing=rnd.random() < 0.05,
                excl=None if excl is None else str(excl))
        out.append(d)
    return out


@pytest.mark.parametrize("seed", range(6))
def test_oracle_every_month_is_its_documents_and_ties_to_the_invoices_by_month(seed):
    docs = _random_copy(seed)
    part, _v, _r = run([], docs, keys=KEYS)
    series = part["invoices"]["series"]
    big = series["outliers"]
    sides = {"b2b": ("companies", "vouchers"), "students": ("students",), "unclear": ("unclear",)}

    def every(p: str, month: str, field: str):
        """A part's month in the series, its cell and the documents of a million ₪ or more it leaves out (0351)."""
        return series[p][month][field] + big[p][month][field]

    for month, rep in part["month_report"]["by_month"].items():
        listed = rep["documents"]
        assert rep["count"] == len(listed) == len({e["number"] for e in listed})
        for side, parts in sides.items():
            mine = [e for e in listed if e["side"] == side]
            lines = rep[side]
            for line in rv.LINES:
                xs = [e for e in mine if e["line"] == line]
                assert lines[line]["count"] == len(xs)
                for basis in ("incl", "excl"):
                    assert lines[line][basis] == sum((e[basis] for e in xs if e[basis] is not None), D("0"))
                    assert lines[line]["no_" + basis] == sum(1 for e in xs if e[basis] is None)
            inv_count = lines["invoice_receipts"]["count"] + lines["invoices"]["count"]
            assert inv_count == sum(every(p, month, "count") for p in parts)
            assert lines["credits"]["count"] == sum(every(p, month, "credits") for p in parts)
            assert lines["invoice_receipts"]["excl"] + lines["invoices"]["excl"] == sum(
                every(p, month, "total_excl") for p in parts)
            assert -lines["credits"]["excl"] == sum(every(p, month, "credits_excl") for p in parts)
            assert lines["net"]["excl"] == sum(every(p, month, "net_excl") for p in parts)
            # the cells hold no document of a million ₪ or more, and `outliers` only such documents (0351)
            big_ones = [e for e in mine if e["excl"] is not None and abs(e["excl"]) >= cards.OUTLIER]
            assert sum(big[p][month]["count"] + big[p][month]["credits"] for p in parts) == len(big_ones)
        assert sum(c["excl"] for c in rep["b2b"]["customers"]) == rep["b2b"]["net"]["excl"]
        assert sum(s["excl"] for s in rep["split"]) == rep["total_excl"]
        assert all(e["kind"] != "credit" or e["mark"] in rv.MARKS for e in listed)
        assert [(_e["date"], int(_e["number"])) for _e in listed] == sorted((_e["date"], int(_e["number"])) for _e in listed)
    outside = series["outside"]
    assert part["month_report"]["outside"]["undated"] == sum(outside[p]["undated"] for p in outside)
