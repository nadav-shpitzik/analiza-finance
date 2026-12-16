"""The books' revenue at the head of the summary tab (15.12; Nadav: "תוסיף בראש הלשונית את סך ההכנסות מחשבשבת ואם אפשר
שאיפשהו יופיעו המונחים"): app/desk/summary.py rule 17 (`books_year`, laid by `with_books`) and its card on the page
(frontend/finance.js `sumBooksFig`).

Each claim with its test: the figure is the month's revenue report's months summed - each month's "סה"כ" of its split by
customer type, every side, "לא ברור" too - over the year's months, and the current month's; it ties to the invoices by month
less their credits; a held part is shown with its time, and a part whose report lacks one of the months leaves no total;
none, error, off; a month cut sums its own months; on 1 January the closed year is not in it; the summary's own revenue
figure is never replaced; its words and the four ways of counting are the legend's. On the page: the card beside the year's
revenue, each number picked from the part, its basis, its time, its notes; no card with a company chosen or off; "-" and
the sentence with no total; and four cards fit at monday's widths. Fixtures are synthetic: invented names, no ID number."""
from __future__ import annotations

import copy
import re
from datetime import date
from decimal import Decimal

import pytest

from app.desk import books as db
from app.desk import revenue as rv
from app.desk import summary as sm
from app.desk import view as fd
from tests.desk_fixtures import TODAY
from tests.desk_page_view import summary_cut, summary_view
from tests.test_desk_books import copy as books_copy
from tests.test_desk_books import doc, run
from tests.test_desk_invoices import KEYS, company, student
from tests.test_desk_summary_page import NODE, case, figures, money, render, tab_body, text_of

D = Decimal
AS_OF = "2026-11-09T08:00:00+00:00"

# a copy of three months: a company's invoices and a credit, the vouchers' card, students' invoice-receipts and a credit,
# and an invoice on a card whose side is not clear (only tax invoices on it)
DOCS = [company(50600, excl="10000"), company(50601, day="2026-10-02", excl="5000.50"),
        company(50604, day="2026-03-15", excl="1234.56"), company(50602, card="10091", excl="7000"),
        company(70601, doc_type=3, excl="1200", total="1416"),
        student(62600, total="4000"), student(62601, total="2500", card="20002", name="יואב שטרן", day="2026-10-20"),
        student(70600, doc_type=3, total="1000"), doc(50603, doc_type=1, day="2026-11-06", card="20009", excl="4000")]


def laid(part: dict, view: dict, state: str = "ok", reasons=()) -> dict:
    return db.merge(view, dict(part, state=state, reasons=list(reasons), as_of=AS_OF, key="k"))["summary"]


def figure(part: dict, view: dict, state: str = "ok", reasons=()) -> dict:
    return laid(part, view, state, reasons)["revenue_books"]


# ---- the server: rule 17 ---------------------------------------------------------------------------------------------------
def test_it_is_the_reports_months_summed_each_side_and_the_current_month():
    part, view, _r = run([], DOCS, keys=KEYS)
    s = laid(part, view)
    got, by = s["revenue_books"], part["month_report"]["by_month"]
    year = [m["key"] for m in s["months"] if m["year"] == TODAY.year]
    assert year == ["2026-%02d" % n for n in range(1, 12)]
    assert got["state"] == "ok" and got["as_of"] == AS_OF and got["said"] == ""
    assert got["total"] == sum((by[k]["total_excl"] for k in year), D(0))
    for side in rv.SIDES:
        split = [x for k in year for x in by[k]["split"] if x["side"] == side]
        assert got["sides"][side] == {"money": sum((x["excl"] for x in split), D(0)), "count": sum(x["count"] for x in split)}
    # the sides are the total, "לא ברור" a side of its own; the current month is November's own
    assert sum((x["money"] for x in got["sides"].values()), D(0)) == got["total"]
    assert got["sides"]["unclear"] == {"money": D("4000"), "count": 1}
    assert got["month"] == by["2026-11"]["total_excl"] and got["notes_said"] == []
    # by hand: companies 10000 + 5000.50 + 1234.56 + 7000 (the vouchers' card) - 1200, students 3389.83 + 2118.64 - 847.46,
    # the unclear card's 4000
    assert got["sides"]["b2b"]["money"] == D("22035.06") and got["sides"]["students"]["money"] == D("4661.01")
    assert got["total"] == D("30696.07")


def test_it_ties_to_the_invoices_series_every_part_less_its_credits():
    """The same documents as "חשבוניות שהופקו לפי חודש" (rule 13), by its series: every part's invoices less their credits,
    over the year's months, is the figure - the unclear cards' too. Its table draws the companies (with the vouchers) and
    the students, and says the credits and the unclear cards apart, so the table's sum differs (the review of 15.12)."""
    part, view, _r = run([], DOCS, keys=KEYS)
    got, series = figure(part, view), part["invoices"]["series"]
    year = [m for m in series["months"] if m.startswith("2026")]
    parts = ("companies", "vouchers", "students", "unclear")
    assert got["total"] == sum((series[p][m]["net_excl"] for p in parts for m in year), D(0))
    assert got["sides"]["b2b"]["money"] == sum((series[p][m]["net_excl"] for p in ("companies", "vouchers") for m in year), D(0))


def test_0351_it_holds_the_documents_of_a_million_or_more_the_tables_cells_leave_out():
    """Backlog 0351 (16.12): the table of "חשבוניות שהופקו לפי חודש" leaves a document of a million ₪ or more before VAT
    out of its cells and says it under the table; this figure is the books' revenue, every document: an invoice of that
    size and the credit that undoes it, naming another invoice, are both in it and cancel, as in the month's report."""
    big = [company(50690, excl="12000000", total="14160000", day="2026-05-31"),
           company(70690, doc_type=3, excl="12000000", total="14160000", day="2026-05-31")]
    part, view, _r = run([], DOCS + big, keys=KEYS)
    plain, _v, _r2 = run([], DOCS, keys=KEYS)
    got, series = figure(part, view), part["invoices"]["series"]
    before = figure(plain, view)
    assert got["total"] == before["total"] and got["sides"]["b2b"]["money"] == before["sides"]["b2b"]["money"]
    assert got["sides"]["b2b"]["count"] == before["sides"]["b2b"]["count"] + 2    # both documents counted
    year = [m for m in series["months"] if m.startswith("2026")]
    parts = ("companies", "vouchers", "students", "unclear")
    every = sum((series[p][m]["net_excl"] + series["outliers"][p][m]["net_excl"] for p in parts for m in year), D(0))
    assert got["total"] == every
    may = part["month_report"]["by_month"]["2026-05"]
    assert may["total_excl"] == D(0) and {e["number"] for e in may["documents"]} == {"50690", "70690"}
    assert series["companies"]["2026-05"]["count"] == 0 and series["outliers"]["companies"]["2026-05"]["count"] == 1


def test_a_held_part_is_shown_with_its_time_and_says_so():
    part, view, _r = run([], DOCS, keys=KEYS)
    ok, held = figure(part, view), figure(part, view, "held", ["copy_stale"])
    assert held["state"] == "held" and held["total"] == ok["total"] and held["sides"] == ok["sides"]
    assert held["said"] == db.REASONS["copy_stale"] + " " + sm.BYR_HELD_SAID


def test_a_report_lacking_one_of_the_months_leaves_no_total_never_a_part_of_the_year():
    """A part held from another month (computed in October, shown in November): its report holds no November, so no sum
    passes for the year's without it - said, never a zero."""
    rep = {"by_month": {"2026-%02d" % n: {"total_excl": D(1), "split": [], "missing": 0} for n in range(1, 11)}}
    rows = [{"key": "2026-%02d" % n, "year": 2026, "now": n == 11} for n in range(1, 12)]
    got = sm.books_year(rows, 2026, rep, "held", AS_OF, "קודם.")
    assert got["total"] is None and got["sides"] is None and got["month"] is None
    assert got["said"] == "קודם. " + sm.BYR_MONTHS_SAID and got["state"] == "held"


def test_none_error_and_off_say_why_never_a_zero():
    part, view, _r = run([], DOCS, keys=KEYS)
    none = figure(part, view, "none", ["copy_incomplete"])
    assert none["state"] == "none" and none["total"] is None and none["said"].endswith(sm.BYR_NONE_SAID)
    assert figure(part, view, "off") is None
    failed = figure(dict(part, month_report={"error": "ValueError"}), view)
    assert failed["state"] == "error" and failed["total"] is None
    assert failed["said"] == sm.BYR_FAILED_SAID + " " + sm.BYR_REST_FRESH_SAID
    not_yet = figure(dict(part, month_report=None), view)
    assert not_yet["state"] == "none" and not_yet["said"] == sm.BYR_NOT_YET_SAID


def test_a_document_with_no_total_before_vat_and_one_not_found_are_said_under_it():
    docs = DOCS + [company(50610, day="2026-09-01", excl=None, total=None), student(62610, day="2026-08-02", missing=True)]
    part, view, _r = run([], docs, keys=KEYS)
    got = figure(part, view)
    assert got["notes_said"] == ['מסמך אחד בלי סכום ללא מע"מ בעותק נתוני חשבשבת: נספר, ולא בסכום.',
                                 "מסמך אחד לא נמצא בחשבשבת בבדיקה האחרונה, ונשאר בכל סכום עד שיתברר שבוטל."]
    # the one not found stays in the sum, the one with no total is in none
    assert got["total"] == D("30696.07") + D("3389.83")


def test_a_month_cut_sums_its_own_months_and_the_current_month_only_when_it_holds_it():
    """Rule 15: the figure of a cut is of its months, from the same report (never sent whole in a cut)."""
    octo, both = summary_cut("2026-10", "2026-10"), summary_cut("2026-10", "2026-11")
    whole = summary_view()["summary"]["month_report"]["by_month"]
    assert octo["month_report"] is None and both["month_report"] is None
    assert D(octo["revenue_books"]["total"]) == D(whole["2026-10"]["total_excl"]) and octo["revenue_books"]["month"] is None
    assert D(both["revenue_books"]["total"]) == D(whole["2026-10"]["total_excl"]) + D(whole["2026-11"]["total_excl"])
    assert D(both["revenue_books"]["month"]) == D(whole["2026-11"]["total_excl"])
    assert octo["words"]["revenue_books"] == "%s לפי חשבשבת" % sm.CUT_REVENUE_WORD


def test_on_the_first_of_january_the_closed_year_is_not_in_it():
    rows = [{"key": "2026-%02d" % n, "year": 2026, "now": False} for n in range(1, 13)] + [
        {"key": "2027-01", "year": 2027, "now": True}]
    split = lambda x: [{"side": "b2b", "excl": D(x), "count": 1, "no_excl": 0}]  # noqa: E731
    rep = {"by_month": {r["key"]: {"total_excl": D(r["key"][-2:]), "split": split(r["key"][-2:]), "missing": 0} for r in rows}}
    got = sm.books_year(rows, 2027, rep, "ok", AS_OF, "")
    assert got["total"] == D(1) == got["month"] and got["sides"]["b2b"] == {"money": D(1), "count": 1}


def test_it_never_replaces_the_summarys_own_revenue_figure():
    part, view, _r = run([], DOCS, keys=KEYS)
    for state in ("ok", "held", "none", "off"):
        s = laid(part, view, state)
        assert s["revenue"] == view["summary"]["revenue"], state
    assert view["summary"]["revenue_books"] is None    # laid by the books only, never computed from the reading


def test_only_a_member_of_both_charge_boards_is_sent_it_and_money_leaves_as_text():
    part, view, _r = run([], DOCS, keys=KEYS)
    merged = db.merge(view, dict(part, state="ok", reasons=[], as_of=AS_OF, key="k"))
    assert fd.visible_part(merged, True, False)["summary"] is None and fd.visible_part(merged, False, True)["summary"] is None
    got = fd.json_safe(fd.visible_part(merged, True, True))["summary"]["revenue_books"]
    assert got["total"] == "30696.07" and got["sides"]["unclear"] == {"money": "4000", "count": 1}


def test_its_words_and_the_four_ways_of_counting_are_the_legends():
    for today, cut in ((TODAY, False), (TODAY, True), (date(2027, 1, 3), False)):
        legend = sm.summary_legend(today, cut)
        w, terms = sm.summary_words(today, cut), sm.legend_terms(legend)
        assert w["revenue_books"] in terms and set(sm.BASES) <= terms
        # each card's basis line names the legend's terms
        assert sm.BASIS_DEMAND in w["revenue_basis"] and sm.BASIS_RECEIPTS in w["revenue_basis"]
        assert w["revenue_basis_company"] == sm.BASIS_DEMAND + "." and w["revenue_books_basis"] == "לפי תאריך המסמך."
    w = sm.summary_words(TODAY)
    assert w["revenue_books"] == "הכנסות 2026 לפי חשבשבת"
    items = {x["term"]: x["text"] for p in sm.summary_legend(TODAY) for x in p["items"]}
    # the cash flow (16.12): its sub-tab, what it holds, and that it is the money coming in only - no expense is here
    assert items[sm.BASIS_CASH].startswith("תת-הלשונית של הכסף שעוד צפוי להיכנס")
    assert sm.FORECAST_WORD in items[sm.BASIS_CASH] and "ההוצאות עוד לא כאן" in items[sm.BASIS_CASH]
    # what came in is not in it, and the legend says where it is (the review of 16.12: "תזרים" read as the whole cash flow)
    assert 'מה שכבר נכנס מסטודנטים נמצא ב"%s" ב"%s"' % (w["revenue"], w["sub_accounting"]) in items[sm.BASIS_CASH]
    assert items[sm.BASIS_BOOKS].startswith("תת-הלשונית של מה שחויב") and sm.BILL_WORD in items[sm.BASIS_BOOKS]
    # the accounting count names the profit and loss as the whole of it, and the gap
    assert rv.TITLE in items[sm.BASIS_BOOKS] and "פקודות יומן" in items[sm.BASIS_BOOKS]
    # a company chosen takes the figure off the screen, and the legend says so
    company = next(t for k, t in items.items() if k.startswith(w["company"]))
    assert '"%s"' % w["revenue_books"] in company
    texts = list(w.values()) + [t for p in sm.summary_legend(TODAY) for x in p["items"] for t in (x["term"], x["text"])]
    assert not [t for t in texts if "—" in t or "מועד דרישה " in t or 'מועד דרישה"' in t]


# ---- the page --------------------------------------------------------------------------------------------------------------
pytestmark_page = pytest.mark.skipif(NODE is None, reason="node is not installed")


@pytest.fixture(scope="module")
def page_view() -> dict:
    return summary_view()


def books_card(html: str) -> str:
    """The card, to the next card or the next panel: on "חשבונאי" it is the last of its row (16.12)."""
    body = tab_body(html)
    at = body.index('data-sum-fig="books"')
    return body[at:min(e for e in (body.find(x, at) for x in ('<div class="fin-sum-fig"', 'class="fin-panel')) if e != -1)]


@pytestmark_page
def test_the_card_sits_beside_the_revenue_with_its_basis_time_and_every_number_the_parts(page_view):
    s = page_view["summary"]
    w, rb = s["words"], s["revenue_books"]
    html, = render([case(sub="accounting")], page_view)
    body = tab_body(html)
    # on "חשבונאי", beside the revenue, two cards in a row (16.12: the debts and the expected are "תזרים"'s)
    assert 'class="fin-sum-figs fin-sum-two"' in body
    figs = figures(html)
    assert [f[0][0] for f in figs] == [w["revenue"], w["revenue_books"]]
    assert figs[1][0] == (w["revenue_books"], money(rb["total"]))
    card = books_card(html)
    # its basis, then when the books were read (muted while the part is current)
    assert '<p class="fin-sum-basis">%s</p>' % w["revenue_books_basis"] in card
    asof = re.search(r'<p class="fin-sum-said" data-sum-books-asof="1">(.*?)</p>', card).group(1)
    assert asof.startswith("לפי הספרים נכון ל-")
    # the revenue card says its own basis
    assert '<p class="fin-sum-basis">%s</p>' % w["revenue_basis"] in body[:body.index('data-sum-fig="books"')]


@pytestmark_page
def test_a_company_chosen_takes_the_card_off_and_its_revenue_says_its_own_basis(page_view):
    s = page_view["summary"]
    html, = render([case(sub="accounting", company="A1")], page_view)
    body = tab_body(html)
    assert 'data-sum-fig="books"' not in body
    assert '<p class="fin-sum-basis">%s</p>' % s["words"]["revenue_basis_company"] in body
    assert [f[0][0] for f in figures(html)] == [s["words"]["revenue"]]


@pytestmark_page
def test_held_is_red_with_its_time_and_no_total_is_a_dash_and_its_sentence(page_view):
    v = copy.deepcopy(page_view)
    rb = v["summary"]["revenue_books"]
    rb.update(state="held", said="עותק נתוני חשבשבת לא התעדכן יותר משלוש שעות. " + sm.BYR_HELD_SAID)
    held = books_card(render([case(sub="accounting")], v)[0])
    assert '<p class="fin-sum-said fin-badtext" data-sum-books-asof="1">' in held and sm.BYR_HELD_SAID in text_of(held)
    assert money(page_view["summary"]["revenue_books"]["total"]) in text_of(held)
    rb.update(state="none", said=sm.BYR_NONE_SAID, total=None, sides=None, month=None, notes_said=[])
    none = render([case(sub="accounting")], v)[0]
    assert figures(none)[1] == [(v["summary"]["words"]["revenue_books"], "-")]
    assert sm.BYR_NONE_SAID in text_of(books_card(none)) and "fin-badtext" in books_card(none)
    v["summary"]["revenue_books"] = None    # off: Demo, or no database
    off = tab_body(render([case(sub="accounting")], v)[0])
    assert 'data-sum-fig="books"' not in off and len(figures(off)) == 1


@pytestmark_page
def test_the_unclear_line_only_when_it_holds_a_document_and_the_notes_under_it(page_view):
    v = copy.deepcopy(page_view)
    rb, w = v["summary"]["revenue_books"], v["summary"]["words"]
    assert rb["sides"]["unclear"]["count"] and w["rev_type_unclear"] in [x[0] for x in figures(render([case(sub="accounting")], v)[0])[1]]
    rb["sides"]["unclear"] = {"money": "0", "count": 0}
    rb["notes_said"] = ["הערה ראשונה.", "הערה שנייה."]
    html, = render([case(sub="accounting")], v)
    assert w["rev_type_unclear"] not in [x[0] for x in figures(html)[1]]
    assert re.findall(r'<p class="fin-sum-said">(.*?)</p>', books_card(html)) == ["הערה ראשונה.", "הערה שנייה."]


# ---- the hostile review of 15.12 ------------------------------------------------------------------------------------------
def test_review_the_legend_never_says_the_invoices_table_counts_the_same_sum():
    """Important: the legend said "חשבוניות שהופקו לפי חודש" is counted as the figure is, a credit lowering its month - but
    that table says its credits and the unclear cards apart, so an accountant who checked the card against it found a gap
    the legend said could not be. Now the figure's item says how the two differ, and the way of counting claims only what
    all three share: the document's date."""
    part, view, _r = run([], DOCS, keys=KEYS)
    s = laid(part, view)
    got, table = s["revenue_books"], s["invoices"]
    # the table's year: the companies' and the students' invoices, no credit and no unclear card - and the figure nets both
    assert table["months_total"]["total"] == D("28743.53") and got["total"] == D("30696.07")
    items = {x["term"]: x["text"] for p in sm.summary_legend(TODAY) for x in p["items"]}
    assert "מקטין" not in items[sm.BASIS_BOOKS] and "זיכוי" not in items[sm.BASIS_BOOKS]
    own = items[sm.summary_words(TODAY)["revenue_books"]]
    assert '"%s"' % sm.INV_TITLE in own and sm.INV_OUT in own and "זיכויים" in own and "מעוגל לשקל" in own


def test_review_a_part_held_from_an_earlier_month_says_why_there_is_no_sum_never_that_one_is_shown():
    """A new month's reading while the copy is not whole holds the part computed last month: its report lacks the current
    month, so no total - and the card said "מוצג הסכום מהעותק השלם האחרון" and then "אין כאן סכום", blaming the copy."""
    part, _view, reading = run([], DOCS, keys=KEYS)          # computed on 09.11
    december = fd.build_view(reading, date(2026, 12, 2))      # shown on 02.12
    got = figure(part, december, "held", ["retry_waiting"])
    assert got["total"] is None and got["sides"] is None and got["month"] is None
    assert got["said"] == db.REASONS["retry_waiting"] + " " + sm.BYR_MONTHS_SAID
    assert sm.BYR_HELD_SAID not in got["said"] and "החודש הנוכחי" in sm.BYR_MONTHS_SAID
    # its legend says this case too
    items = {x["term"]: x["text"] for p in sm.summary_legend(date(2026, 12, 2)) for x in p["items"]}
    assert "לפני החודש הנוכחי" in items[sm.summary_words(date(2026, 12, 2))["revenue_books"]]


def test_review_a_failed_report_says_the_rest_of_the_screen_is_current_only_when_it_is():
    part, view, _r = run([], DOCS, keys=KEYS)
    bad = dict(part, month_report={"error": "ValueError"})
    assert figure(bad, view)["said"] == sm.BYR_FAILED_SAID + " " + sm.BYR_REST_FRESH_SAID
    held = figure(bad, view, "held", ["copy_stale"])
    assert held["said"] == db.REASONS["copy_stale"] + " " + sm.BYR_FAILED_SAID and sm.BYR_REST_FRESH_SAID not in held["said"]


def test_review_the_marks_window_note_is_never_said_under_a_sum_from_the_books():
    """From 1.1.2027 every part carries `student_window_ended` (the students' marks and lists end with 2026); under this
    figure, the invoices by month and the report, which count the students' documents of any year, it read as if they
    were left out."""
    part, view, _r = run([], DOCS, keys=KEYS)
    ok = figure(part, view, "ok", ["student_window_ended"])
    assert ok["said"] == "" and ok["total"] == D("30696.07")
    held = figure(part, view, "held", ["copy_stale", "student_window_ended"])
    assert held["said"] == db.REASONS["copy_stale"] + " " + sm.BYR_HELD_SAID
    # nor under the invoices by month or the month's report, which count them too; it is still said where it is true:
    # beside the books' small card of the marks
    s = laid(part, view, "ok", ["student_window_ended"])
    note = db.REASONS["student_window_ended"]
    assert note not in s["invoices"]["said"] and note not in s["month_report"]["said"]
    assert note in s["small"]["books"]["said"]
    held_s = laid(part, view, "held", ["copy_stale", "student_window_ended"])
    assert held_s["invoices"]["said"] == db.REASONS["copy_stale"] + " " + sm.INV_HELD_SAID
    assert held_s["month_report"]["said"] == db.REASONS["copy_stale"] + " " + sm.REV_HELD_SAID


# ---- the hostile review of 16.12 (backlog 0351) ----------------------------------------------------------------------------
# an invoice typed a thousand times over in May, and the credit that undoes it in June (synthetic amounts)
BIG_SPLIT = [company(50690, excl="12000000", total="14160000", day="2026-05-31"),
             company(70690, doc_type=3, excl="12000000", total="14160000", day="2026-06-02")]


def test_review_1612_the_card_says_how_many_documents_of_a_million_it_holds_and_their_net():
    """The hostile review of 16.12: a typing error and the credit that undoes it, in two months, moved a cut's figure by
    their size, and nothing under it said so, while the invoices table says them apart. The card says how many documents of
    a million ₪ or more it holds and their net: the year's two cancel, a cut of May holds the invoice alone, June's the
    credit alone; a million less an agora is none of them."""
    part, view, _r = run([], DOCS + BIG_SPLIT, keys=KEYS)
    plain, _v, _r2 = run([], DOCS, keys=KEYS)
    year, before = figure(part, view), figure(plain, view)
    assert before["big"] is None and year["total"] == before["total"]
    assert year["big"] == {"count": 2, "money": D(0), "said": sm.BYR_BIG[1] % 2}
    rows = view["summary"]["months"]
    for month, net in (("2026-05", D("12000000")), ("2026-06", D("-12000000"))):
        cut = sm.books_year([r for r in rows if r["key"] == month], 2026, part["month_report"], "ok", AS_OF, "", cut=True)
        assert cut["big"] == {"count": 1, "money": net, "said": sm.BYR_BIG[0]}, month
        assert cut["total"] == part["month_report"]["by_month"][month]["total_excl"] == net + (
            plain["month_report"]["by_month"][month]["total_excl"])
    small, view2, _r3 = run([], DOCS + [company(50691, excl="999999.99", total="1179999.99", day="2026-05-31")], keys=KEYS)
    assert figure(small, view2)["big"] is None
    # off, none and error carry none
    assert sm.books_year(rows, 2026, part["month_report"], "off", None, "") is None
    assert sm.books_year(rows, 2026, None, "none", None, "")["big"] is None
    assert sm.books_year(rows, 2026, {"error": "x"}, "ok", None, "")["big"] is None
    # its words say a million as the rule counts it, and send the reader to the table that says them apart
    assert all(sm.INV_BIG in w and sm.INV_TITLE in w for w in sm.BYR_BIG)


@pytestmark_page
def test_review_1612_the_card_draws_them_after_its_notes_with_their_net_as_the_page_draws_money(page_view):
    v = copy.deepcopy(page_view)
    rb = v["summary"]["revenue_books"]
    assert rb["big"] is None and "data-sum-books-big" not in books_card(render([case(sub="accounting")], v)[0])
    rb["notes_said"] = ["הערה ראשונה."]
    for big, net in (({"count": 1, "said": sm.BYR_BIG[0], "money": "-12000000"}, "-12000000"),
                     ({"count": 2, "said": sm.BYR_BIG[1] % 2, "money": "0"}, "0")):
        rb["big"] = big
        card = books_card(render([case(sub="accounting")], v)[0])
        line = re.search(r'<p class="fin-sum-said" data-sum-books-big="1">(.*?)</p>', card).group(1)
        assert text_of(line) == "%s: %s ." % (big["said"], money(net))   # text_of spaces the money's closing tag
        assert '<bdi class="fin-nw">' in line and card.index("הערה ראשונה.") < card.index("data-sum-books-big")
    # no total, no line: the notes are a total's
    rb["total"] = None
    assert "data-sum-books-big" not in books_card(render([case(sub="accounting")], v)[0])
