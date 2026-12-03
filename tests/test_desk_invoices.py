"""The invoices by month (Chava and Pini, 30.11: how many invoices were issued to the companies, and for how much, month by
month, beside "יתרה פתוחה"): app/desk/invoices.py, laid by app/desk/books.py `compute` and `merge`.

Each rule of the module's docstring with its test: what counts as an invoice issued (rule 1), a credit apart (2), the month
(3), a company's card and the two parts counted apart (4), before VAT and a document without a total or not found (5), and
the gate (the unclear only where the unclear documents are). Fixtures are synthetic: invented names, no ID number."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.desk import books as db
from app.desk import invoices as inv
from app.desk import view as fd
from tests.desk_fixtures import b2
from tests.test_desk_books import copy, doc, run

D = Decimal
KEYS = {"30001": ["חברה בדויה"], "30002": ["חברה שנייה", "חברה שנייה בע\"מ"]}


def company(number, total="11800", excl=None, day="2026-11-03", doc_type=1, card="30001", **kw) -> dict:
    return doc(number, total=total, excl=excl, day=day, doc_type=doc_type, card=card, name="חברה בדויה", **kw)


def months_of(part: dict) -> dict:
    return {m["month"]: m for m in part["invoices"]["months"]}


def test_an_invoice_issued_is_a_valid_tax_invoice_or_invoice_receipt_on_a_companys_card_cited_or_not():
    """Rule 1 and 4: types 1 and 2, valid, on a card an Account names - whether a charge row cites it or not (the lists show
    only what no row cites; the month counts every invoice issued). A draft, a proforma, a receipt and the company's own
    document are no invoice issued; a student's card is the students' tab's, never here."""
    docs = [
        company(50600, excl="10000"),                            # a tax invoice, cited by a B2B row below
        company(63000, doc_type=2, total="5900", excl="5000"),   # a tax invoice-receipt on a company's card
        company(50601, excl="2000", status=0),                   # a draft
        company(40520, doc_type=78, excl="3000"),                # a proforma: a demand, never an invoice (FR-L8)
        company(80600, doc_type=31, excl="4000"),                # a receipt pays, it is not issued
        company(10015, doc_type=88, excl="500"),                 # the company's own document (FR-5)
        doc(62600, day="2026-11-04", card="20001"),              # a student's invoice-receipt
        doc(50602, doc_type=1, day="2026-11-05", card="20001"),  # a tax invoice on that student's card
    ]
    part, _v, _r = run([], docs, [b2(1, invoice="50600")], keys=KEYS)
    nov = months_of(part)["2026-11"]
    assert (nov["count"], nov["total_excl"], nov["credits"], nov["no_total"]) == (2, D("15000"), 0, 0)
    assert [e["number"] for e in nov["documents"]] == ["63000", "50600"]
    assert part["invoices"]["unclear"]["months"]["2026-11"]["count"] == 0


def test_a_credit_is_counted_apart_by_its_size_and_never_takes_from_the_invoices_count():
    """Rule 2: a credit note (type 3), and a tax invoice or invoice-receipt below zero (FR-4), are counted and summed apart,
    as positive sizes, whatever sign the books wrote; the net takes them away; the invoices' count and sum are untouched -
    what Hashavshevet lists of those types for the month. A credit's line says its amount below zero."""
    docs = [company(50600, excl="10000"), company(70500, doc_type=3, total="1180", excl="1000"),
            company(50601, total="-2360", excl="-2000"), company(63001, doc_type=2, total="-590", excl="-500")]
    part, _v, _r = run([], docs, keys=KEYS)
    nov = months_of(part)["2026-11"]
    assert (nov["count"], nov["total_excl"]) == (1, D("10000"))
    assert (nov["credits"], nov["credits_excl"], nov["net_excl"]) == (3, D("3500"), D("6500"))
    by_number = {e["number"]: e for e in nov["documents"]}
    assert {n: (e["kind"], e["amount_excl"]) for n, e in by_number.items()} == {
        "50600": ("invoice", D("10000")), "70500": ("credit", D("-1000")), "50601": ("credit", D("-2000")),
        "63001": ("credit", D("-500"))}


def test_the_month_is_the_documents_date_and_twelve_months_are_listed_newest_first_each_even_when_empty():
    """Rule 3: the desk's month (TODAY: 09.11.2026) and the eleven before it, newest first, each listed; a document falls in
    the month of its date; one before the twelfth month, or after today's month, or without a date, is in none."""
    docs = [company(50600, day="2026-11-01", excl="100"), company(50601, day="2026-10-31", excl="200"),
            company(50602, day="2025-12-01", excl="300"), company(50603, day="2025-11-30", excl="400"),
            company(50604, day="2026-12-01", excl="500"), company(50605, day=None, excl="600")]
    part, _v, _r = run([], docs, keys=KEYS)
    months = part["invoices"]["months"]
    assert [m["month"] for m in months] == inv.months_back(date(2026, 11, 9)) == [
        "2026-11", "2026-10", "2026-09", "2026-08", "2026-07", "2026-06", "2026-05", "2026-04", "2026-03", "2026-02",
        "2026-01", "2025-12"]
    assert [m["label"] for m in months[:2]] + [months[-1]["label"]] == ["נובמבר 2026", "אוקטובר 2026", "דצמבר 2025"]
    got = {m["month"]: m["total_excl"] for m in months if m["count"]}
    assert got == {"2026-11": D("100"), "2026-10": D("200"), "2025-12": D("300")}
    # 50605 has no date and 50604 is dated after the desk's month: each said, never lost silently; 50603 is history
    assert (part["invoices"]["totals"]["undated"], part["invoices"]["totals"]["later"]) == (1, 1)
    assert months[1]["documents"][0]["date"] == "2026-10-31"
    assert all(m["count"] == 0 and m["documents"] == [] for m in months[2:-1])
    assert inv.months_back(date(2027, 1, 31), 3) == ["2027-01", "2026-12", "2026-11"]


def test_the_vouchers_card_and_a_card_whose_side_is_not_clear_are_counted_apart_never_listed():
    """Rule 4: card 10091 (Defence's vouchers, FR-D1) apart on each month while no Account owns it, and that Account's
    once one does (cards.vouchers_apart: since 03.12 the vouchers are B2B Charge rows; the evidence of its charges is
    test_desk_b2b_books.py's); a card whose side is not clear apart in `unclear`; neither is in the companies' count, sum
    or documents."""
    docs = [company(50600, excl="10000"), company(50601, card="10091", excl="7000"), company(50602, card="10091", excl="1000"),
            doc(50603, doc_type=1, day="2026-11-06", card="20009", excl="4000"),   # only tax invoices: unclear
            doc(63002, day="2026-11-07", card="20010", excl="900"), doc(40511, doc_type=78, day="2026-11-01", card="20010")]
    part, _v, _r = run([], docs, keys=KEYS)
    nov = months_of(part)["2026-11"]
    assert (nov["count"], nov["total_excl"], [e["number"] for e in nov["documents"]]) == (1, D("10000"), ["50600"])
    assert (nov["vouchers"]["count"], nov["vouchers"]["total_excl"]) == (2, D("8000"))
    unclear = part["invoices"]["unclear"]["months"]["2026-11"]
    assert (unclear["count"], unclear["total_excl"]) == (2, D("4900"))
    # an Account's key names the card: its invoices are that company's, none apart
    part, _v, _r = run([], docs, keys=dict(KEYS, **{"10091": ["משרד בדוי"]}))
    nov = months_of(part)["2026-11"]
    assert (nov["count"], nov["total_excl"]) == (3, D("18000"))
    assert sorted(e["number"] for e in nov["documents"]) == ["50600", "50601", "50602"]
    assert (nov["vouchers"]["count"], nov["vouchers"]["total_excl"]) == (0, D("0"))
    unclear = part["invoices"]["unclear"]["months"]["2026-11"]
    assert (unclear["count"], unclear["total_excl"]) == (2, D("4900"))


def test_before_vat_and_a_document_without_a_total_is_counted_never_summed_and_said():
    """Rule 5: the sums are `total_excl`; a document with none is counted (an invoice was issued) and never summed, and
    `no_total` says so - a sum that silently left one out would pass for whole."""
    docs = [company(50600, total="11800", excl="10000"), company(50601, total="5900", excl=None)]
    docs[1]["total_excl"] = None
    part, _v, _r = run([], docs, keys=KEYS)
    nov = months_of(part)["2026-11"]
    assert (nov["count"], nov["total_excl"], nov["no_total"]) == (2, D("10000"), 1)
    assert {e["number"]: e["amount_excl"] for e in nov["documents"]} == {"50600": D("10000"), "50601": None}


def test_a_document_the_books_answered_not_found_stays_counted_and_its_line_says_so():
    """Rule 5: as everywhere in the desk (spec §4.2.5), until a person confirms it gone."""
    part, _v, _r = run([], [company(50600, excl="10000", missing=True), company(50601, excl="1")], keys=KEYS)
    nov = months_of(part)["2026-11"]
    assert (nov["count"], nov["missing"]) == (2, 1)
    assert [(e["number"], e["missing"]) for e in nov["documents"]] == [("50601", False), ("50600", True)]


def test_a_months_documents_are_newest_first_with_the_card_its_accounts_and_the_type_said():
    docs = [company(50600, day="2026-11-02", excl="1"), company(50602, day="2026-11-08", excl="1", card="30002"),
            company(50601, day="2026-11-08", excl="1")]
    part, _v, _r = run([], docs, keys=KEYS)
    got = [(e["number"], e["date"], e["type_name"], e["card"], e["accounts"]) for e in months_of(part)["2026-11"]["documents"]]
    assert got == [("50602", "2026-11-08", "חשבונית מס", "חברה בדויה", ["חברה שנייה", "חברה שנייה בע\"מ"]),
                   ("50601", "2026-11-08", "חשבונית מס", "חברה בדויה", ["חברה בדויה"]),
                   ("50600", "2026-11-02", "חשבונית מס", "חברה בדויה", ["חברה בדויה"])]


def test_the_totals_are_the_months_summed():
    docs = [company(50600, day="2026-11-02", excl="100"), company(50601, day="2026-03-02", excl="200"),
            company(70500, doc_type=3, day="2026-03-04", excl="50"), company(50602, day="2026-03-05", card="10091", excl="9")]
    part, _v, _r = run([], docs, keys=KEYS)
    t = part["invoices"]["totals"]
    assert (t["count"], t["total_excl"], t["credits"], t["credits_excl"], t["net_excl"]) == (2, D("300"), 1, D("50"), D("250"))
    assert (t["vouchers"]["count"], t["vouchers"]["total_excl"]) == (1, D("9"))
    for k in ("count", "total_excl", "credits", "credits_excl", "no_total"):
        assert t[k] == sum((m[k] for m in part["invoices"]["months"]), D(0) if "excl" in k else 0), k


# ---- laid over the view, and the gate -----------------------------------------------------------------------------------
def laid(part: dict, view: dict, state: str = "ok") -> dict:
    return db.merge(view, dict(part, state=state, reasons=[], as_of="2026-11-09T08:00:00+00:00", key="k"))


def test_the_companies_tab_carries_its_months_and_words_and_the_unclear_only_where_the_unclear_documents_are():
    docs = [company(50600, excl="10000"), doc(50603, doc_type=1, day="2026-11-06", card="20009", excl="4000")]
    part, view, _r = run([], docs, keys=KEYS)
    merged = laid(part, view)
    got = merged["b2b"]["books"]["invoices"]
    assert (got["title"], got["figure"]) == ("חשבוניות לחברות לפי חודש", "חשבוניות שהופקו החודש")
    assert got["about"] == inv.ABOUT and "unclear" not in got
    assert got["months"][0]["month"] == "2026-11" and got["months"][0]["count"] == 1
    assert merged["books_unclear"]["invoices"]["months"]["2026-11"]["count"] == 1
    # a member of B2B Charge alone: the companies' months, never the unclear ones (view.visible_part)
    only_b2b = fd.visible_part(merged, b2c=False, b2b=True)
    assert only_b2b["books_unclear"] is None and only_b2b["b2b"]["books"]["invoices"]["months"][0]["count"] == 1
    assert fd.visible_part(merged, b2c=True, b2b=False)["b2b"] is None
    # money leaves as text, never a float
    safe = fd.json_safe(only_b2b)
    assert safe["b2b"]["books"]["invoices"]["months"][0]["total_excl"] == "10000"


def test_a_part_held_carries_its_last_months_and_one_with_none_computed_carries_none():
    part, view, _r = run([], [company(50600, excl="10000")], keys=KEYS)
    held = laid(part, view, state="held")
    assert held["b2b"]["books"]["invoices"]["months"][0]["count"] == 1
    holder = db.DeskBooks(lambda _u: None, lambda: None)
    for state in ("none", "off"):
        empty = holder._made(state, ["pending"])
        merged = db.merge(view, empty)
        assert merged["b2b"]["books"]["invoices"] is None and merged["books_unclear"]["invoices"] is None


def test_a_failure_in_the_invoices_keeps_the_marks_and_the_lists_and_is_said(monkeypatch):
    def boom(*_a, **_k):
        raise ZeroDivisionError("x")

    monkeypatch.setattr(inv, "by_month", boom)
    docs = [company(50600, excl="10000"), doc(62600, day="2026-11-04", card="20001")]
    part, view, _r = run([], docs, keys=KEYS)
    assert part["invoices"] == {"error": "ZeroDivisionError"}
    assert [e["number"] for e in part["companies"]] == ["50600"] and [e["number"] for e in part["students"]] == ["62600"]
    merged = laid(part, view)
    assert merged["b2b"]["books"]["invoices"] == {"error": "ZeroDivisionError", "title": inv.TITLE}
    assert merged["books_unclear"]["invoices"] is None


def test_the_figure_is_the_desks_own_month_in_chavas_words_and_its_months_first():
    part, view, _r = run([], [company(50600, excl="10000"), company(50601, day="2026-10-02", excl="5")], keys=KEYS)
    got = laid(part, view)["b2b"]["books"]["invoices"]
    assert got["figure"] == "חשבוניות שהופקו החודש" == inv.FIGURE
    assert (got["months"][0]["month"], got["months"][0]["total_excl"]) == ("2026-11", D("10000"))   # TODAY's month, first


def test_a_document_in_no_month_is_counted_in_its_own_part_never_another():
    """The review of 30.11 (4): undated or dated after the desk's month, each part counts its own - the companies', the
    vouchers' and the unclear - and the unclear one never in the companies' totals, which a reader of B2B Charge alone gets."""
    docs = [company(50600, day=None, excl="1"), company(50601, day="2026-12-01", excl="1"),
            company(50602, card="10091", day=None, excl="1"), company(50603, card="10091", day="2027-02-01", excl="1"),
            doc(50604, doc_type=1, day=None, card="20009", excl="1"), doc(50605, doc_type=1, day="2026-12-09", card="20009", excl="1")]
    part, _v, _r = run([], docs, keys=KEYS)
    t, u = part["invoices"]["totals"], part["invoices"]["unclear"]["totals"]
    assert (t["undated"], t["later"]) == (1, 1)
    assert (t["vouchers"]["undated"], t["vouchers"]["later"]) == (1, 1)
    assert (u["undated"], u["later"]) == (1, 1)
    assert t["count"] == t["vouchers"]["count"] == u["count"] == 0


# ---- the students' tab (30.11, Chava: "תוכל לעשות אותו דבר בי טו סי?") ---------------------------------------------------
def student(number, total="4000", day="2026-11-04", doc_type=2, card="20001", name="דנה לוי", **kw) -> dict:
    return doc(number, total=total, day=day, doc_type=doc_type, card=card, name=name, **kw)


def test_the_students_are_the_students_cards_with_vat_and_the_companies_never_among_them():
    """The same rules on the students' cards (the desk's side: a card that holds an invoice-receipt and no proforma, no
    Account's key), with VAT, as the students' tab says every amount: an invoice-receipt and a tax invoice there are
    invoices issued; a credit there apart; a company's, the vouchers' and an unclear card's never here - and the
    vouchers' card not even said (a member of Student Charge alone is told nothing of a company's card)."""
    docs = [student(62600, total="4000"), student(62601, total="2500", card="20002", name="יואב שטרן"),
            student(50610, doc_type=1, total="1180", card="20002", name="יואב שטרן"),       # a tax invoice on a student's card
            student(70600, doc_type=3, total="1000", card="20001"),                         # a credit
            company(50600, excl="10000"), company(50601, card="10091", excl="7000"),
            doc(50603, doc_type=1, day="2026-11-06", card="20009", excl="4000")]
    part, _v, _r = run([], docs, keys=KEYS)
    s = {m["month"]: m for m in part["invoices"]["students"]["months"]}["2026-11"]
    assert (s["count"], s["total_incl"], s["credits"], s["credits_incl"], s["net_incl"]) == (3, D("7680"), 1, D("1000"),
                                                                                              D("6680"))
    assert [e["number"] for e in s["documents"]] == ["70600", "62601", "62600", "50610"]    # one day: the higher number first
    assert {e["number"]: e["amount_incl"] for e in s["documents"]}["70600"] == D("-1000")
    # the vouchers' card is a company's (FR-D1): the students' part says nothing of it, not even that it is apart (the gate)
    assert "vouchers" not in s and "vouchers" not in part["invoices"]["students"]["totals"]
    # the companies' are as they were, before VAT
    c = months_of(part)["2026-11"]
    assert (c["count"], c["total_excl"]) == (1, D("10000"))


def test_the_students_tab_carries_its_months_with_vat_and_only_to_student_charges_members():
    docs = [student(62600, total="4000"), company(50600, excl="10000")]
    part, view, _r = run([], docs, keys=KEYS)
    merged = laid(part, view)
    got = merged["b2c"]["books"]["invoices"]
    assert (got["title"], got["figure"], got["basis"]) == ("חשבוניות לסטודנטים לפי חודש", "חשבוניות שהופקו החודש", "incl")
    assert got["about"] == inv.ABOUT_STUDENTS and got["months"][0]["total_incl"] == D("4000")
    assert merged["b2b"]["books"]["invoices"]["basis"] == "excl"
    assert fd.visible_part(merged, b2c=False, b2b=True)["b2c"] is None
    assert fd.visible_part(merged, b2c=True, b2b=False)["b2c"]["books"]["invoices"]["months"][0]["count"] == 1
