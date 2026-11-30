"""A hostile review of the invoices by month (0ed2984: app/desk/invoices.py, its wiring in app/desk/books.py and view.py, and
frontend/finance.js's block "חשבוניות לפי חודש"). Each test below failed against the code as it stood when written; each
names the rule it holds the feature to. Fixtures are synthetic: invented names, no ID number."""
from __future__ import annotations

import re
from decimal import Decimal

import pytest

from app.desk import view as fd
from tests.test_desk_books import doc
from tests.test_desk_browser import PW_ROOT, fake_sdk, qa_visit, serve  # noqa: F401 - `serve` is the fixture
from tests.test_desk_invoices import KEYS, company, months_of, run
from tests.test_desk_invoices_page import b2b_html, served, text_of
from tests.test_desk_invoices_page import company as page_company
from tests.test_desk_page import NODE

D = Decimal


# ---- 1. counting: a month's sum is the sum of the lines it opens to ------------------------------------------------------
def test_a_months_sum_ties_to_its_invoice_lines_when_the_two_totals_disagree_in_sign():
    """`kind_of` judges invoice or credit by `total_incl`, the sums add `total_excl`, and the line says abs(total_excl).
    A tax invoice whose total with VAT is not below zero but whose total before VAT is (a taxable line and a larger
    exempt discount: -500 before VAT, +20 with it) is counted as an invoice issued, its line says +500 under "סכום", and
    the month's "סכום" (and its "נטו", and the figure beside "יתרה פתוחה") takes 500 away: the month no longer ties to
    the documents it opens to."""
    docs = [company(50600, total="11800", excl="10000"), company(50601, total="20", excl="-500")]
    part, _v, _r = run([], docs, keys=KEYS)
    nov = months_of(part)["2026-11"]
    lines = [e["amount_excl"] for e in nov["documents"] if e["kind"] == "invoice"]
    assert nov["count"] == 2
    assert nov["total_excl"] == sum(lines, D(0)), (nov["total_excl"], lines)


# ---- 1. counting: nothing valid on a card the view counts apart is lost silently -------------------------------------------
def _said(invoices: dict) -> int:
    """Every document the answer accounts for: each part's count and credits over the months, and every `undated`."""
    t, u = invoices["totals"], invoices["unclear"]["totals"]
    parts = (t, t["vouchers"], u)
    return sum(x["count"] + x["credits"] + int(x.get("undated") or 0) for x in parts)


def test_an_undated_document_on_the_vouchers_card_or_an_unclear_card_is_counted_somewhere():
    """The module's own rule 5: a document with no date "falls in no month: counted and said, never lost silently" - but
    only a company's is counted (`undated += where_of(...) == "companies"`). An undated invoice on card 10091, or on a card
    whose side is not clear, is in no month, in no `undated` and in no line under the table: the vouchers' line ("N
    חשבוניות ... שלא נספרות כאן") is short by it, and nothing says so."""
    docs = [company(50600, excl="10000"),
            company(50601, card="10091", excl="7000", day=None),                  # the vouchers' card, no date
            doc(50603, doc_type=1, day=None, card="20009", excl="4000")]          # a card not clear, no date
    part, _v, _r = run([], docs, keys=KEYS)
    assert _said(part["invoices"]) == 3, part["invoices"]["totals"]


# ---- 5. the page: what is counted apart is said whole ----------------------------------------------------------------------
@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_a_credit_on_the_vouchers_card_or_an_unclear_card_is_said_where_they_are_counted_apart():
    """The server counts a credit on card 10091 and on an unclear card apart (`vouchers.credits`, `unclear.credits`), and
    the legend says those documents "נספרים בנפרד מתחת לטבלה". The page reads only their `count` and `total_excl`
    (`invApart`, `invMonthNotes`, `invApartHtml`), so a credit there is said nowhere: not in its month, not under the
    table - for a member of both boards, who may see the unclear ones."""
    docs = [page_company(50600, "10000"),
            page_company(70501, "500", doc_type=3, card="10091"),                     # a credit on the vouchers' card
            doc(70502, doc_type=3, day="2026-11-08", card="20011", excl="700")]       # a credit on a card not clear
    body = served(docs)
    assert body["view"]["b2b"]["books"]["invoices"]["totals"]["vouchers"]["credits"] == 1      # the server counted it
    assert body["view"]["books_unclear"]["invoices"]["totals"]["credits"] == 1
    html = b2b_html(body, view="invoices", months={"2026-11": True})
    shown = text_of(html[html.index("<h2>חשבוניות לפי חודש</h2>"):])
    assert ("10091" in shown, "שלא ברור" in shown) == (True, True), shown


# ---- 5. the page: keyboard ------------------------------------------------------------------------------------------------
@pytest.mark.skipif(PW_ROOT is None, reason="node with playwright is not installed")
def test_enter_on_a_month_keeps_the_focus_on_it_so_a_second_enter_closes_it(serve):  # noqa: F811
    """A month row is focusable (tabindex 0) and Enter or space toggles it (`onInvKey`), but the redraw that follows keeps
    the focus only of an element named in `KEEP` - "cohort" is there, "b2month" is not. The focus falls to the body after
    the first Enter, so the second Enter (or a Tab to the next month) starts from the top of the page: a keyboard user
    can open a month and never close it."""
    base, _log = serve(served()["view"])
    got = qa_visit(r"""
  await page.click('[data-fintab="b2b"]');
  await page.click('[data-b2view="invoices"]');
  await page.waitForSelector(".fin-inv-t");
  await page.focus('[data-b2month="2026-10"]');
  await page.keyboard.press("Enter");
  await page.waitForSelector('[data-b2month="2026-10"][aria-expanded="true"]');
  out.steps[at] = { focus: await page.evaluate(() => {
    const a = document.activeElement;
    return (a && a.getAttribute && a.getAttribute("data-b2month")) || (a ? a.tagName : null);
  }) };
  await page.keyboard.press("Enter");
  await page.waitForTimeout(300);
  out.steps[at].after = await page.$eval('[data-b2month="2026-10"]', (el) => el.getAttribute("aria-expanded"));
""", base, fake_sdk({}), sizes=((1280, 748),))
    assert got["errors"] == [], got["errors"]
    s = got["steps"]["1280x748"]
    assert (s["focus"], s["after"]) == ("2026-10", "false"), s


# ---- 3. the gate, as the legend says it ------------------------------------------------------------------------------------
def test_the_legend_does_not_tell_a_reader_of_b2b_charge_alone_that_the_unclear_cards_are_under_the_table():
    """The unclear cards' invoices reach only a member of both charge boards (`visible_part` drops `books_unclear`), and the
    page draws their line under the table only for one. The legend, which every reader of the companies' tab gets, says
    without condition that documents "בכרטיסים שלא ברור ... נספרים בנפרד מתחת לטבלה": a reader of B2B Charge alone is told
    of a line that is never there. The unclear list's own words say the condition ("מוצגים רק למי שחבר בשני לוחות
    החיובים", app/desk/view.py and books.py UNCLEAR_ABOUT); this one does not."""
    entry = next(text for term, text in fd.LEGEND["b2b"] if term.startswith("חשבוניות לפי חודש"))
    assert "שלא ברור" in entry
    assert re.search(r"רק למי שחבר.{0,3} בשני לוחות החיובים", entry), entry
