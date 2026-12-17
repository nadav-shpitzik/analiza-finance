"""The summary tab on the page (02.12, "סיכום"; Analiza-Monday backlog 0328, the spec finance-desk-summary-tab-spec.md v2 and
the build contract of the day): frontend/finance.js, its block "the summary tab", drawn from the server's own answer - the
view app/desk/view.py builds of a synthetic reading with every edge of the summary's rules (tests/desk_page_view.py
summary_view), cut by `visible_part` and sent as `json_safe` writes it - so the page is held to the shape the server
really sends. In node (tests/test_desk_page.py's harness) and in Chromium through Playwright at monday's widths.

What is held: the tab drawn only when the server sends it; the three figures, the boxes, both lists, the months and the
small numbers drawn as the server summed them - every total, a filtered one too, is a number of the part, and no amount on
the tab is made in the page; a box pressed and the two lists of "מועד העברה צפוי" pick the server's run, for every company
and each; a company chosen reads its own line and the students leave; a company opens to its invoices; a company or an
invoice opens in the companies' tab and its way back returns to the summary; a small number opens its own list; a search
marks and changes no number; every label is a term of the part's own legend; the part that failed says its sentence; every
value is escaped; and the usage events pass the server's vocabulary untouched."""
from __future__ import annotations

import copy
import json
import re
import subprocess
from decimal import ROUND_HALF_UP, Decimal
from html import unescape

import pytest

from app.desk import summary as sm
from app.desk import usage
from app.desk import view as fd
from tests.desk_page_view import SUMMARY_TODAY, answer, summary_reading, summary_view
from tests.desk_page_view import view as hand_made_view
from tests.test_desk_page import NODE, PAGE, drive
from tests.test_desk_parity_js import _labels

pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")
D = Decimal

RENDER = r"""
const vm = require("vm"), fs = require("fs");
global.window = {};
global.document = { getElementById() { return null; } };
vm.runInThisContext(fs.readFileSync(process.argv[1], "utf8"));
const input = JSON.parse(fs.readFileSync(0, "utf8"));
console.log(JSON.stringify(input.cases.map((c) => window.FinanceDesk._render(input.body, c))));
"""


def render(cases: list, v: dict | None = None) -> list:
    """The tab drawn for each state of the page, whole each time (overviewHtml and the foot, as `_render` draws them)."""
    data = json.dumps({"body": answer(v or summary_view()), "cases": cases}, ensure_ascii=False)
    out = subprocess.run([NODE, "-e", RENDER, str(PAGE)], input=data, capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def case(company="", first="", last="", view="by_customer", open_=None, query="", legend=False, sub="cash", bopen=None) -> dict:
    """A state of the tab. `sub` is its sub-tab (16.12): "תזרים" unless said, where most of what this file holds is - the
    figures of the debts, the boxes, the two lists of debts, the invoices - and "accounting" for "חשבונאי" (the revenue,
    the billing forecast, the months' revenue, the books); `bopen` the billing forecast's companies opened. Always sent:
    the page keeps its state from case to case."""
    return {"tab": "summary", "query": query, "legend": legend,
            "sum": {"company": company, "from": first, "to": last, "view": view, "open": open_ or {}, "sub": sub,
                    "bopen": bopen or {}}}


def subs(**kw) -> list:
    """The same state on each sub-tab, "חשבונאי" first (16.12): what the tab drew as one is drawn in the two."""
    return [case(sub="accounting", **kw), case(sub="cash", **kw)]


def text_of(html: str) -> str:
    """The words a person reads: no tags, one space, and no direction mark (he-IL writes one before a negative number)."""
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html)).replace("\u200e", "").replace("\u200f", "")).strip()


def js_round(x) -> int:
    return int(D(x).quantize(D(1), rounding=ROUND_HALF_UP))


def money(x) -> str:
    """The page's `money`: whole shekels, he-IL's grouping."""
    return "{:,} ₪".format(js_round(x))


def money2(x) -> str:
    """The page's `money2`: with agorot."""
    return "{:,.2f} ₪".format(D(x))


def or_dash(x, fmt=money2) -> str:
    return fmt(x) if D(x) else "-"


def tab_body(html: str) -> str:
    """The summary's own drawing: from its first part to its last, the tab bar, the legend and the foot left out."""
    start = html.index('<div class="fin-sum">')
    ends = [html.find(x, start) for x in ('<div class="fin-foot">', '<section class="fin-health">')]
    return html[start:min(e for e in ends if e != -1)]


def figures(html: str) -> list:
    """Each figure card as [(label, value)], its head first and then its lines."""
    cards = re.findall(r'<div class="fin-sum-fig[^"]*"(?: data-sum-fig="[a-z]+")?><dl>(.*?)</dl>', html, re.S)
    return [[(text_of(dt), text_of(dd)) for dt, dd in re.findall(r"<dt>(.*?)</dt><dd[^>]*>(.*?)</dd>", c, re.S)] for c in cards]


def boxes(html: str) -> list:
    return [(k, l, text_of(m), c) for k, l, m, c in re.findall(
        r'data-sum-box="([a-z0-9_]+)"><span class="l">([^<]*)</span><span class="m">(.*?)</span><span class="c">([^<]*)</span>', html)]


def table(html: str, which: str) -> str:
    """One of the tab's tables, by its frame's key: "debts" (by company), "invoices" (every invoice) or "months"."""
    at = html.index('#sum-%s">' % which)
    return html[at:html.index("</table>", at)]


PHONE_ONLY = re.compile(r'<span class="fin-sub-said k-sum-terms-under">.*</span>\s*$', re.S)   # the cell's last, a chip in it


def cells(row: str) -> list:
    """The cells as a wide screen reads them: the terms under a name are drawn on a phone only (finance.css, 17.12), and
    the test of section 17 holds them to the column beside them."""
    return [text_of(PHONE_ONLY.sub("", c)) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]


def company_rows(tbl: str) -> list:
    return [(k, cells(r)) for k, r in re.findall(r'<tr class="fin-rowbtn[^"]*" data-sum-row="([^"]+)"[^>]*>(.*?)</tr>', tbl, re.S)]


def bill_rows(tbl: str) -> list:
    """The billing forecast's company lines (16.12): (its key, its cells)."""
    return [(k, cells(r)) for k, r in re.findall(r'<tr class="fin-rowbtn[^"]*" data-sum-bill="([^"]+)"[^>]*>(.*?)</tr>', tbl, re.S)]


def bill_cell(money_, no_amount: int) -> str:
    """A cell of the billing forecast as a person reads it: its money, and under it how many have no amount yet."""
    return money2(money_) + (" %d %s" % (no_amount, "ללא סכום") if no_amount else "")


def invoice_rows(tbl: str) -> list:
    return [(i, k, cells(r)) for i, k, r in re.findall(
        r'<tr class="[^"]*fin-sum-inv[^"]*" data-sum-inv="([^"]+)" data-sum-of="([^"]+)"[^>]*>(.*?)</tr>', tbl, re.S)]


def foot(tbl: str) -> list:
    return cells(tbl[tbl.index("<tfoot>"):tbl.index("</tfoot>")])


def late_said(late, box: dict, w: dict) -> str:
    """The past due on its figure, as a person reads it: red, and beside it how much of it is dated by the demand day for
    want of terms when any is (the box "כבר עבר"'s `no_terms`; QA 03.12)."""
    nt = box["no_terms"]
    return money(late) + (" (מזה %s %s )" % (money(nt["money"]), w["no_terms_short"]) if nt["count"] else "")


def runs(keys) -> list:
    """Every contiguous run of the boxes, first <= last, and every date ("", "")."""
    return [("", "")] + [(keys[i], keys[j]) for i in range(len(keys)) for j in range(i, len(keys))]


@pytest.fixture(scope="module")
def page_view() -> dict:
    return summary_view()


def part_of(v: dict) -> dict:
    return v["summary"]


def cust(s: dict, key: str) -> dict:
    return next(c for c in s["customers"] if c["key"] == key)


# ---- the fixture itself: the server's part, which ties ------------------------------------------------------------------
def test_the_page_view_is_the_servers_and_its_part_ties(page_view):
    s = part_of(page_view)
    assert page_view["tabs"] == {"b2c": True, "b2b": True, "summary": True} and s["state"] == "ok"
    assert s["today"] == SUMMARY_TODAY
    # every box holds a debt, so every run is drawn with something in it
    assert all(b["count"] for b in s["buckets"]), s["buckets"]
    assert sum(D(b["money"]) for b in s["buckets"]) == D(s["debts"]["money"]) == D(s["ranges"]["*"]["late:no_date"]["money"])
    assert sum(D(m["total"]) for m in s["months"]) == D(s["revenue"]["total"]) == D(s["months_total"]["total"])
    assert sum(D(c["money"]) for c in s["customers"]) == D(s["debts"]["money"])
    assert s["vouchers"]["state"] == "ok" and s["expected"]["vouchers_in"] is True
    assert {"balance", "unknown"} <= {i["partial"] for c in s["customers"] for i in c["invoices"]}


# ---- 1. the tab ---------------------------------------------------------------------------------------------------------
def tabs_of(html: str) -> list:
    return re.findall(r'class="fin-tab( on)?"[^>]*data-fintab="([a-z0-9]+)">([^<]*)</button>', html)


def test_the_tab_is_drawn_after_the_two_only_when_the_server_sends_it_and_its_part(page_view):
    both, = render([case()], page_view)
    assert tabs_of(both) == [("", "b2c", "סטודנטים"), ("", "b2b", "לקוחות עסקיים"), (" on", "summary", "סיכום")]
    # an answer of a server before the summary: the two tabs, and a summary chosen before falls back to the first
    before, = render([case()], hand_made_view())
    assert tabs_of(before) == [(" on", "b2c", "סטודנטים"), ("", "b2b", "לקוחות עסקיים")] and "fin-sum" not in before
    # a member of one charge board: no tab, no part (view.visible_part)
    for b2c, b2b in ((True, False), (False, True)):
        one = summary_view(b2c=b2c, b2b=b2b)
        assert one["summary"] is None and one["tabs"]["summary"] is False
        html, = render([case()], one)
        assert "data-fintab=\"summary\"" not in html and "fin-sum" not in html
    # the server says the tab, the part was cut on its way: no tab either
    cut = copy.deepcopy(page_view)
    cut["summary"] = None
    assert [g for _on, g, _t in tabs_of(render([case()], cut)[0])] == ["b2c", "b2b"]
    # a viewer sees it whole: the tab has nothing to press that writes
    got = drive(answer(page_view, user={"id": "1", "view_only": True, "guest": False, "claims": []}), [{"show": case()}])
    viewer = got["steps"][0]["html"]
    assert 'aria-selected="true" data-fintab="summary"' in viewer and tab_body(viewer) == tab_body(both)


def test_the_part_that_failed_says_its_sentence_in_place_of_the_tab_and_its_legend_is_drawn(page_view):
    from datetime import date

    failed = copy.deepcopy(page_view)
    failed["summary"] = fd.json_safe(sm.not_built(date.fromisoformat(SUMMARY_TODAY)))
    html, legend = render([case(), case(legend=True)], failed)
    assert sm.CRASHED_SAID in unescape(html) and "fin-sum-fig" not in html and "₪" not in html.split("fin-tabbar")[1].split("fin-health")[0]
    assert "data-fintab=\"summary\">סיכום</button>" in html
    # the two tabs are as they are
    b2b, = render([{"tab": "b2b", "b2": {"state": "", "view": "list", "customer": "", "open": {}}}], failed)
    assert "<h2>כל החיובים</h2>" in b2b
    terms = [t for p in failed["summary"]["legend"] for t in (x["term"] for x in p["items"])]
    assert all("<dt>%s</dt>" % t.replace('"', "&quot;") in legend for t in terms)


# ---- 2. the figures, the boxes ------------------------------------------------------------------------------------------
def test_the_figures_and_their_lines_are_the_servers_numbers(page_view):
    s = part_of(page_view)
    w, r, d, e, v, rb = s["words"], s["revenue"], s["debts"], s["expected"], s["vouchers"], s["revenue_books"]
    accounting, html = render(subs(), page_view)
    # 16.12: "חשבונאי" the revenue and the books', "תזרים" the debts and the expected - two cards each
    assert figures(accounting) == [
        [(w["revenue"], money(r["total"])), (w["revenue_b2b"], money(r["b2b"])), (w["revenue_students"], money(r["students"])),
         (w["revenue_month"], money(r["month"]))],
        # rule 17 (15.12): the books' revenue beside it, "לא ברור" as the fixture holds an unclear card's invoice
        [(w["revenue_books"], money(rb["total"])), (w["revenue_b2b"], money(rb["sides"]["b2b"]["money"])),
         (w["revenue_students"], money(rb["sides"]["students"]["money"])),
         (w["rev_type_unclear"], money(rb["sides"]["unclear"]["money"])), (w["revenue_month"], money(rb["month"]))]]
    assert figures(html) == [
        [(w["debts"], money(d["money"])), (w["debts_late"], late_said(d["late"], s["buckets"][0], w))],
        [(w["expected"], money(e["money"])), (w["debts"], money(d["money"])), (w["to_be"], money(s["to_be"]["money"])),
         (w["vouchers"], money(v["money"]))]]
    assert w["revenue"] == "הכנסות 2026" and 'fin-sum-fig fin-sum-main"' in accounting and "fin-sum-main" not in html
    assert all('<div class="fin-sum-figs fin-sum-two">' in x for x in (accounting, html))
    assert "<p class=\"fin-sum-count\">6 חברות · 13 חשבוניות</p>" in html
    assert re.search(r'<p class="fin-sum-count">%d חברות · %d חשבוניות</p>' % (d["customers"], d["invoices"]), html)
    assert w["vat_note"] in unescape(html)


def test_vouchers_not_counted_are_said_and_typed_with_vat_is_said_beside_the_debts(page_view):
    v = copy.deepcopy(page_view)
    s = v["summary"]
    s["vouchers"] = {"state": "unread", "money": None, "approved": None, "said": "התצוגה לא נקראה בקריאה הזו."}
    s["expected"] = {"money": s["debts"]["money"], "vouchers_in": False}
    s["small"]["amount_with_vat"] = 2
    html, = render([case()], v)
    figs = figures(html)
    assert figs[0][-1] == (s["words"]["amount_with_vat"], "2")
    assert figs[1][-1] == (s["words"]["vouchers"], "-")
    assert s["words"]["vouchers_not_in"] in unescape(html)
    small = text_of(html[html.index('<div class="fin-sum-small">'):])
    assert small.startswith(s["words"]["small_vouchers"] + " - התצוגה לא נקראה בקריאה הזו.")


def test_the_boxes_are_the_servers_and_a_box_pressed_picks_its_run_and_again_every_date(page_view):
    s = part_of(page_view)
    html, = render([case()], page_view)
    assert boxes(html) == [(b["key"], b["label"], money(b["money"]), "חשבונית אחת" if b["count"] == 1 else "%d חשבוניות" % b["count"])
                           for b in s["buckets"]]
    assert 'class="fin-sum-box late"' in html and 'aria-pressed="true"' not in html.split("fin-sum-boxes")[1].split("</section>")[0]
    got = drive(answer(page_view), [{"show": case()}, {"click": [{"sumBox": "m1"}]}, {"click": [{"sumBox": "m2"}]},
                                    {"click": [{"sumBox": "m2"}]}], useFlushMs=0)
    m1, m2, every = (tab_body(x["html"]) for x in got["steps"][1:])
    run = s["ranges"]["*"]["m1:m1"]
    assert 'class="fin-sum-box on" role="button" tabindex="0" aria-pressed="true" data-sum-box="m1"' in m1
    assert foot(table(m1, "debts"))[3:5] == [str(run["count"]), money2(run["money"])]
    assert foot(table(m2, "debts"))[3:5] == [str(s["ranges"]["*"]["m2:m2"]["count"]), money2(s["ranges"]["*"]["m2:m2"]["money"])]
    assert "aria-pressed=\"true\" data-sum-box" not in every and foot(table(every, "debts"))[4] == money2(s["debts"]["money"])
    events = [e["d"] for b in got["usage"] for e in b["body"]["events"] if e["k"] == "sum_due"]
    assert events == [{"first": "m1", "last": "m1", "by": "box"}, {"first": "m2", "last": "m2", "by": "box"},
                      {"first": "", "last": "", "by": "box"}]


def test_the_box_without_a_date_shows_only_when_it_holds_a_debt(page_view):
    v = copy.deepcopy(page_view)
    a5 = cust(v["summary"], "A5")
    assert a5["buckets"]["no_date"]["count"] == 0
    html, = render([case(company="A5")], v)
    assert 'data-sum-box="no_date"' not in html and 'data-sum-box="later"' in html     # an empty box of the rest stays
    assert 'data-sum-box="no_date"' in render([case()], v)[0]


# ---- 3. the two lists, every run, every company ------------------------------------------------------------------------
def test_both_lists_of_every_run_for_every_company_and_all_are_the_servers_sums(page_view):
    s = part_of(page_view)
    keys = [b["key"] for b in s["buckets"]]
    scopes = [""] + [c["key"] for c in s["customers"]]
    cases = [case(company=k, first=f, last=l, view=view)
             for k in scopes for f, l in runs(keys) for view in ("by_customer", "all_invoices")]
    pages = render(cases, page_view)
    for c, html in zip(cases, pages):
        f = c["sum"]
        rkey = "%s:%s" % (f["from"], f["to"]) if f["from"] else "late:no_date"
        run = s["ranges"][f["company"] or "*"][rkey]
        inrun = keys[keys.index(f["from"]):keys.index(f["to"]) + 1] if f["from"] else keys
        scope = [cust(s, f["company"])] if f["company"] else s["customers"]
        late = (cust(s, f["company"])["buckets"]["late"]["money"] if f["company"] else s["buckets"][0]["money"]) if "late" in inrun else "0"
        if not run["count"]:
            assert '<table class="fin-t fin-sum-t">' not in tab_body(html), c
            assert "אין חובות לקוחות" in unescape(html), c
            continue
        if f["view"] == "by_customer":
            tbl = table(html, "debts")
            # the total row: the server's run, never a sum made here
            assert foot(tbl)[3:6] == [str(run["count"]), money2(run["money"]), or_dash(late)], c
            listed = [x for x in scope if s["ranges"][x["key"]][rkey]["count"]]
            rows = company_rows(tbl)
            assert [k for k, _ in rows] == [x["key"] for x in listed], c
            for (k, cs), x in zip(rows, listed):
                mine = s["ranges"][k][rkey]
                own_late = x["buckets"]["late"]["money"] if "late" in inrun else "0"
                assert cs[3:6] == [str(mine["count"]), money2(mine["money"]), or_dash(own_late)], (c, k)
            # each company's lines add up to the run's total (counted here by the test, never by the page)
            assert sum(D(s["ranges"][x["key"]][rkey]["money"]) for x in listed) == D(run["money"]), c
        else:
            tbl = table(html, "invoices")
            rows = invoice_rows(tbl)
            want = sorted([(i, x) for x in scope for i in x["invoices"] if i["bucket"] in inrun],
                          key=lambda p: (p[0]["due"] or "~", p[1]["name"], int(p[0]["id"])))
            assert [(i, k) for i, k, _ in rows] == [(i["id"], x["key"]) for i, x in want], c
            assert len(rows) == run["count"] and sum(D(i["money"]) for i, _x in want) == D(run["money"]), c
            assert foot(tbl) == ["סה\"כ", "חשבונית אחת" if run["count"] == 1 else "%d חשבוניות" % run["count"], money2(run["money"])], c


def test_an_invoice_says_its_number_month_terms_date_days_and_how_its_debt_was_counted(page_view):
    s = part_of(page_view)
    html, = render([case(view="all_invoices")], page_view)
    rows = {i: cs for i, _k, cs in invoice_rows(table(html, "invoices"))}
    two = next(i for c in s["customers"] for i in c["invoices"] if i["id"] == "2")
    assert two["partial"] == "balance" and two["days_late"]
    # A2 has no terms: its date is its demand day, said in the terms' place
    assert rows["2"] == ["לקוח A2", "502", two["month_label"], "אין תנאי תשלום", "05.10.26", str(two["days_late"]),
                         money2(two["money"]) + " " + s["words"]["partial"]]
    assert rows["3"][-1] == money2("2000") + " " + s["words"]["partial_unknown"]
    assert rows["7"][1:3] == [s["words"]["no_ref"], "אוגוסט 2026"] and rows["6"][2] == s["words"]["no_month"]
    assert rows["6"][4:6] == ["-", "-"]                                   # no demand day: no date, no days
    assert rows["14"][3] == "אחר" and rows["13"][0] == s["words"]["no_company"]
    # the nearest date first, none last (then by the company's name, then the charge)
    assert list(rows)[-2:] == ["6", "7"] and list(rows)[0] == "12"
    # the same invoice under its company, opened: its number, its month, its date and how far past it
    opened, = render([case(open_={"A2": True})], page_view)
    sub = {i: cs for i, _k, cs in invoice_rows(table(opened, "debts"))}
    assert sub["2"][1] == "חשבונית 502 " + two["month_label"]
    assert sub["2"][-1] == "05.10.26 · %d ימים אחרי המועד" % two["days_late"]
    late = [cs for k, cs in company_rows(table(opened, "debts")) if k == "A2"][0]
    assert late[-1] == "01.11.25 · עבר" and cust(s, "A2")["next_due"] == "2025-11-01"


# ---- 4. a company chosen -------------------------------------------------------------------------------------------------
def test_a_company_chosen_reads_its_own_line_and_the_students_and_the_vouchers_leave(page_view):
    s = part_of(page_view)
    a1 = cust(s, "A1")
    w = s["words"]
    accounting, html = render(subs(company="A1"), page_view)
    now = next(m for m in a1["months"] if m["now"])
    assert figures(accounting) == [[(w["revenue"], money(a1["revenue"])), (w["revenue_month"], money(now["b2b"]))]]
    assert figures(html) == [[(w["debts"], money(a1["money"])), (w["debts_late"], late_said(a1["late"], a1["buckets"]["late"], w))],
                             [(w["expected"], money(a1["expected"])), (w["debts"], money(a1["money"])), (w["to_be"], money(a1["to_be"]))]]
    assert boxes(html) == [(b["key"], b["label"], money(a1["buckets"][b["key"]]["money"]),
                            "חשבונית אחת" if a1["buckets"][b["key"]]["count"] == 1 else "%d חשבוניות" % a1["buckets"][b["key"]]["count"])
                           for b in s["buckets"]]
    # its own line opens by itself, and only it is listed
    assert [k for k, _ in company_rows(table(html, "debts"))] == ["A1"] and 'data-sum-row="A1" tabindex="0" aria-expanded="true"' in html
    assert len(invoice_rows(table(html, "debts"))) == a1["count"]
    # its months: its revenue in "חשבונאי" with no students' column, its debts in "תזרים", each with its own total
    months, debts = table(accounting, "months"), table(html, "months-debts")
    assert [text_of(h) for h in re.findall(r"<th[^>]*>(.*?)</th>", months)] == [w["col_month_table"], w["col_b2b"]]
    assert [text_of(h) for h in re.findall(r"<th[^>]*>(.*?)</th>", debts)] == [w["col_month_table"], w["col_open_month"],
                                                                               w["col_open_late"]]
    assert foot(months) == [w["year_total"], or_dash(a1["months_total"]["b2b"])]
    assert foot(debts) == [w["year_total"], or_dash(a1["months_total"]["open"]), or_dash(a1["months_total"]["late"])]
    for body in (tab_body(accounting), tab_body(html)):
        assert "fin-sum-small" not in body and "fin-sum-notes" not in body and w["col_students"] not in body
        assert 'option value="A1" selected' in body
    # its billing forecast (16.12): its line alone, open, no total line; and no "עוד יידרש" line under the months
    bill = table(accounting, "billing")
    assert [k for k, _ in bill_rows(bill)] == ["A1"] and 'data-sum-bill="A1" tabindex="0" aria-expanded="true"' in bill
    assert "<tfoot>" not in bill and "fin-sum-tobe" not in accounting + html


def test_a_company_chosen_and_all_again_are_sent_as_closed_words_never_which(page_view):
    got = drive(answer(page_view), [{"show": case()}, {"choose": [{"sumCompany": "1"}, "A4"]}, {"choose": [{"sumCompany": "1"}, ""]}],
                useFlushMs=0)
    chosen, every = got["steps"][1]["html"], got["steps"][2]["html"]
    assert 'option value="A4" selected' in chosen and "fin-sum-small" not in tab_body(chosen)
    assert "fin-sum-small" in tab_body(every)
    events = [(e["k"], e.get("d"), e["tab"]) for b in got["usage"] for e in b["body"]["events"] if e["k"] == "sum_company"]
    assert events == [("sum_company", {"pick": "one"}, "summary"), ("sum_company", {"pick": "all"}, "summary")]


def test_the_two_lists_of_due_dates_pick_a_run_the_second_from_the_first_on(page_view):
    s = part_of(page_view)
    got = drive(answer(page_view), [{"show": case()}, {"choose": [{"sumFrom": "1"}, "m0"]}, {"choose": [{"sumTo": "1"}, "later"]},
                                    {"choose": [{"sumFrom": "1"}, "m2"]}, {"choose": [{"sumFrom": "1"}, ""]}], useFlushMs=0)
    one, run, moved, every = (tab_body(x["html"]) for x in got["steps"][1:])
    assert foot(table(one, "debts"))[4] == money2(s["ranges"]["*"]["m0:m0"]["money"])
    assert foot(table(run, "debts"))[4] == money2(s["ranges"]["*"]["m0:later"]["money"])
    # the second list holds the boxes from the first on; the first moved past the second takes it along
    to = re.search(r"data-sum-to=\"1\">(.*?)</select>", run).group(1)
    assert re.findall(r'value="([a-z0-9_]+)"', to) == ["m0", "m1", "m2", "later", "no_date"]
    assert foot(table(moved, "debts"))[4] == money2(s["ranges"]["*"]["m2:later"]["money"])
    assert "data-sum-to" not in every and foot(table(every, "debts"))[4] == money2(s["debts"]["money"])
    events = [e["d"] for b in got["usage"] for e in b["body"]["events"] if e["k"] == "sum_due"]
    assert events == [{"first": "m0", "last": "m0", "by": "select"}, {"first": "m0", "last": "later", "by": "select"},
                      {"first": "m2", "last": "later", "by": "select"}, {"first": "", "last": "", "by": "all"}]


def test_a_choice_a_newer_reading_no_longer_has_falls_back_to_every_company_and_every_date(page_view):
    html, = render([case(company="Z9", first="m7", last="m1", view="table")], page_view)
    assert 'option value="" selected' in html and "data-sum-to" not in html
    assert 'aria-pressed="true" data-sum-view="by_customer"' in html
    assert foot(table(html, "debts"))[4] == money2(part_of(page_view)["debts"]["money"])
    # a last box before the first: from the first
    s = part_of(page_view)
    html, = render([case(first="m2", last="late")], page_view)
    assert foot(table(html, "debts"))[4] == money2(s["ranges"]["*"]["m2:m2"]["money"])


# ---- 5. opened, and in the companies' tab ------------------------------------------------------------------------------
def test_a_company_opens_to_its_invoices_and_closes(page_view):
    s = part_of(page_view)
    got = drive(answer(page_view), [{"show": case()}, {"click": [{"sumRow": "A1"}]}, {"click": [{"sumRow": "A1"}]}], useFlushMs=0)
    opened, closed = got["steps"][1]["html"], got["steps"][2]["html"]
    assert 'data-sum-row="A1" tabindex="0" aria-expanded="true"' in opened
    assert [i for i, k, _ in invoice_rows(table(opened, "debts"))] == [i["id"] for i in cust(s, "A1")["invoices"]]
    assert 'data-sum-row="A1" tabindex="0" aria-expanded="false"' in closed and not invoice_rows(table(closed, "debts"))
    events = [e["d"] for b in got["usage"] for e in b["body"]["events"] if e["k"] == "row"]
    assert events == [{"state": "sum_customer", "open": True}, {"state": "sum_customer", "open": False}]


def test_a_company_or_an_invoice_opens_in_the_companies_tab_and_its_way_back_is_the_summary(page_view):
    steps = [{"show": case(first="m0", last="m2", view="by_customer")},
             {"scrollY": 640, "click": [{"sumCo": "A1"}]},
             {"click": [{"customer": ""}]},
             {"click": [{"sumInv": "2", "sumOf": "A2"}]},
             {"click": [{"customer": ""}]}]
    got = drive(answer(page_view), steps, useFlushMs=0)
    co, back, inv, back2 = (x["html"] for x in got["steps"][1:])
    # the company's ledger in the companies' tab, its name at its top and the way back to the summary
    assert 'class="fin-tab on" type="button" role="tab" aria-selected="true" data-fintab="b2b"' in co
    assert '<h2 class="fin-co-name">לקוח A1</h2><button class="fin-linkbtn" type="button" data-customer="">חזרה לסיכום</button>' in co
    assert got["steps"][1]["scrolled"] == 0
    # back: the summary as she left it - its run, its view - at the height she left it
    assert 'aria-selected="true" data-fintab="summary"' in back and 'data-sum-to="1"' in back
    assert 'aria-pressed="true" data-sum-box="m0"' in back and got["steps"][2]["scrolled"] == 640
    # an invoice: its company, its charge's details open in the ledger
    assert '<h2 class="fin-co-name">לקוח A2</h2>' in inv and 'data-row="2" tabindex="0" aria-expanded="true"' in inv
    assert 'aria-selected="true" data-fintab="summary"' in back2
    events = [(e["k"], e.get("d"), e["tab"]) for b in got["usage"] for e in b["body"]["events"] if e["k"] == "customer"]
    assert events == [("customer", {"from": "summary"}, "summary"), ("customer", {"from": "all"}, "summary"),
                      ("customer", {"from": "summary_invoice"}, "summary"), ("customer", {"from": "all"}, "summary")]


def test_the_companies_tab_left_by_the_tab_bar_forgets_the_way_back_and_its_own_list_is_kept(page_view):
    steps = [{"show": {"tab": "b2b", "b2": {"state": "partial", "view": "list", "customer": "", "open": {}, "back": None}}},
             {"click": [{"fintab": "summary"}]},
             {"click": [{"sumCo": "A4"}]},
             {"click": [{"fintab": "summary"}]},
             {"click": [{"fintab": "b2b"}]},
             {"click": [{"customer": ""}]}]
    got = drive(answer(page_view), steps)
    company_again, left = got["steps"][4]["html"], got["steps"][5]["html"]
    # the trip from the summary ended at the tab bar: the company's way back is the companies' own list again
    assert 'data-customer="">כל החברות</button>' in company_again and "חזרה לסיכום" not in company_again
    assert 'aria-selected="true" data-fintab="b2b"' in left and 'aria-pressed="true" data-b2state="partial"' in left


def test_a_small_number_opens_its_own_list_from_its_top(page_view):
    v = copy.deepcopy(page_view)
    v["summary"]["small"]["books"] = {"state": "ok", "as_of": "2026-11-09T08:00:00+00:00", "said": "", "b2c": 2, "b2b": 1,
                                      "documents": {"b2c": 1, "b2b": 0, "unclear": 1}}
    steps = [{"show": case()}, {"click": [{"sumGo": "refunds"}]},
             {"show": {"tab": "summary"}}, {"click": [{"sumGo": "receipts"}]},
             {"show": {"tab": "summary"}}, {"click": [{"sumGo": "vouchers"}]},
             {"show": {"tab": "summary", "sc": {"view": "list"}}}, {"click": [{"sumGo": "books_b2c"}]},
             {"show": {"tab": "summary"}}, {"click": [{"sumGo": "books_b2b"}]}]
    got = drive(answer(v), steps, useFlushMs=0)
    refunds, receipts, vouchers, books_sc, books_b2 = (got["steps"][i]["html"] for i in (1, 3, 5, 7, 9))
    assert 'aria-pressed="true" data-bstate="refund_to_execute"' in refunds and 'data-fintab="b2c"' in refunds
    assert 'aria-pressed="true" data-bstate="receipt_pending"' in receipts
    assert 'aria-pressed="true" data-scview="cohorts"' in vouchers
    assert 'aria-pressed="true" data-bstate="tasks"' in books_sc
    assert 'aria-selected="true" data-fintab="b2b"' in books_b2 and 'aria-pressed="true" data-b2state="tasks"' in books_b2
    assert all(got["steps"][i]["scrolled"] == 0 for i in (1, 3, 5, 7, 9))
    kinds = [(e["k"], e.get("d"), e["tab"], e["st"]) for b in got["usage"] for e in b["body"]["events"]]
    assert ("state", None, "b2c", "refund_to_execute") in kinds and ("state", None, "b2c", "receipt_pending") in kinds
    assert ("view", {"view": "cohorts"}, "b2c") in [k[:3] for k in kinds] and ("state", None, "b2b", "tasks") in kinds


# ---- 6. the months ------------------------------------------------------------------------------------------------------
def month_rows(tbl: str) -> list:
    return [cells("<td>" + r) for r in re.findall(r"<tr(?: class=\"fin-sum-now\")?><td class=\"k-sum-month\">(.*?)</tr>", tbl, re.S)]


def apart_of(html: str) -> list:
    """The lines under the months' table: what falls outside it."""
    return [text_of(p) for p in re.findall(r"<p>(.*?)</p>", html[html.index("fin-sum-apart"):].split("</div>")[0])]


def test_the_months_are_the_servers_with_the_years_total_and_what_falls_outside_it_in_each_sub_tab(page_view):
    s = part_of(page_view)
    w = s["words"]
    accounting, cash = render(subs(), page_view)
    t = s["months_total"]
    # "חשבונאי": the revenue by month, the companies', the students' and the two together
    months = table(accounting, "months")
    rows = month_rows(months)
    assert len(rows) == len(s["months"]) == 11
    for cs, m in zip(rows, s["months"]):
        label = m["label"] + (" " + w["now"] if m["now"] else "")
        assert cs == [label, or_dash(m["b2b"]), or_dash(m["students"]), or_dash(m["total"])], m
    assert foot(months) == [w["year_total"], money2(t["b2b"]), money2(t["students"]), money2(t["total"])]
    # "תזרים": the debts by month, what is still open of each month's invoices and of it what is past due
    debts = table(cash, "months-debts")
    rows = month_rows(debts)
    assert len(rows) == len(s["months"])
    for cs, m in zip(rows, s["months"]):
        label = m["label"] + (" " + w["now"] if m["now"] else "")
        assert cs == [label, or_dash(m["open"]), or_dash(m["late"])], m
    assert foot(debts) == [w["year_total"], money2(t["open"]), money2(t["late"])]
    for html, tbl in ((accounting, months), (cash, debts)):
        assert '<span class="fin-chip">%s</span>' % w["now"] in tbl
        # "עוד יידרש" is a line no more: the billing forecast's table holds it, in "חשבונאי" (16.12)
        assert "fin-sum-tobe" not in html
    assert "#sum-months-debts" not in accounting and '#sum-months">' not in cash
    assert w["months"] in accounting and w["months_debts"] not in tab_body(accounting)
    assert w["months_debts"] in cash and "<h2>%s</h2>" % w["months"] not in cash
    # what falls outside the table: in "חשבונאי" its revenue with how many rows it holds (QA 03.12: said in a note at
    # the foot of the tab before)
    earlier, later, none = s["months_outside"]
    acc = apart_of(accounting)
    assert acc[0] == "%s (%d %s): %s %s · %s %s" % (
        earlier["label"], earlier["count"], w["rows"], w["col_b2b"], money2(earlier["b2b"]), w["col_students"], money2(earlier["students"]))
    assert acc[1].startswith("%s (%d %s):" % (later["label"], later["count"], w["rows"])) and len(acc) == 3
    assert acc[2].startswith("%s (%s):" % (none["label"], "שורה אחת" if none["count"] == 1 else "%d %s" % (none["count"], w["rows"])))
    # in "תזרים" its debts only and no count: the rows it counts are revenue rows, not all of them debts
    def debts_line(o):
        parts = ["%s %s" % (lab, money2(o[k])) for k, lab in (("open", w["col_open_month"]), ("late", w["col_open_late"])) if D(o[k])]
        return "%s: %s" % (o["label"], " · ".join(parts))
    said = [debts_line(o) for o in s["months_outside"] if D(o["open"]) or D(o["late"])]
    assert said and apart_of(cash) == said


def test_nothing_falls_outside_says_nothing_of_it_in_either_sub_tab():
    from tests.desk_fixtures import acct, b2, deal, sc, snap

    v = summary_view(snap([sc(1, paid="1180", paid_date="2026-11-03")], [b2(1, payment="2", due="2026-10-01")],
                          deals=[deal("D1")], accounts=[acct("A1", "שוטף+30")]))
    for html in render(subs(), v):
        assert "fin-sum-apart" not in html and "fin-sum-tobe" not in html and "fin-sum-notes" not in tab_body(html)


# ---- 7. the small numbers ----------------------------------------------------------------------------------------------
def small_cards(html: str) -> list:
    body = html[html.index('<div class="fin-sum-small">'):]
    return [text_of(c) for c in re.findall(r'<div class="fin-sum-card[^"]*"[^>]*>(.*?)</div>(?=<div class="fin-sum-card|</div>)', body, re.S)]


def test_the_small_numbers_are_the_servers_and_the_books_are_counted_only_when_current(page_view):
    s = part_of(page_view)
    w, sm_ = s["words"], s["small"]
    accounting, cash = render(subs(), page_view)
    # "תזרים": the money to come in and to go out - the vouchers and the refunds to make (16.12)
    assert small_cards(cash) == ["%s %s %s %s" % (w["small_vouchers"], money(s["vouchers"]["balance"]), w["vouchers_approved"],
                                                  money(s["vouchers"]["approved"])),
                                 "%s %d %s" % (w["refunds"], sm_["refunds"]["count"], money(sm_["refunds"]["money"]))]
    # "חשבונאי": the receipts to issue, and the books' marks
    assert small_cards(accounting) == ["%s %d %d %s · %s %d %s" % (
        w["receipts"], sm_["receipts"]["count"], sm_["receipts"]["late"], w["receipts_late"], w["receipts_oldest"],
        sm_["receipts"]["oldest_days"], w["days"])]
    # how many waited a week or more, red, with the oldest wait (WAIT_LATE_DAYS, the queue's own rule; QA 03.12)
    assert '<span class="fin-badtext">2 <span class="fin-sum-lab">%s</span> · <span class="fin-sum-lab">%s</span>' % (
        w["receipts_late"], w["receipts_oldest"]) in accounting
    v = copy.deepcopy(page_view)
    v["summary"]["small"]["books"] = {"state": "ok", "as_of": "2026-11-09T08:00:00+00:00", "said": "", "b2c": 4, "b2b": 2,
                                      "documents": {"b2c": 1, "b2b": 2, "unclear": 1}}
    v["summary"]["small"]["receipts"].update(oldest_days=3, late=0)
    html, cash = render(subs(), v)
    assert w["books"] not in text_of(cash.split("fin-sum-small")[1])
    # the documents of the two lists of their name (1 + 2), and apart the list of those whose side is not clear (1)
    assert small_cards(html)[-1] == "%s 6 %s 4 · %s 2 %s 3 %s 1" % (w["books"], w["books_students"], w["books_companies"],
                                                                   w["books_documents"], w["books_unclear"])
    assert '<span class="fin-subtle"><span class="fin-sum-lab">%s</span> 3 %s</span>' % (w["receipts_oldest"], w["days"]) in html
    for state, said in (("held", "ההשוואה לחשבשבת לא עדכנית."), ("none", "")):
        v["summary"]["small"]["books"] = {"state": state, "as_of": "2026-11-09T08:00:00+00:00" if said else None, "said": said,
                                          "b2c": None, "b2b": None, "documents": None}
        html, = render([case(sub="accounting")], v)
        last = small_cards(html)[-1]
        # held or missing is said, never a zero
        assert last == ("%s - לפי הספרים נכון ל-09.11, 10:00. %s" % (w["books"], said) if said else "%s -" % w["books"]), last
    v["summary"]["small"]["books"] = {"state": "off", "as_of": None, "said": "", "b2c": None, "b2b": None, "documents": None}
    assert w["books"] not in text_of(render([case(sub="accounting")], v)[0].split("fin-sum-small")[1])


def figure_said(html: str) -> list:
    """What each figure card says under its numbers (its `fin-sum-said` sentences), in the cards' order."""
    figs = re.split(r'<div class="fin-sum-fig(?: fin-sum-main)?"(?: data-sum-fig="[a-z]+")?>', tab_body(html))[1:]
    return [[unescape(x) for x in re.findall(r'<p class="fin-sum-said">(.*?)</p>', f)] for f in figs]


def test_qa_each_note_is_drawn_under_the_figure_it_qualifies_and_none_at_the_foot(page_view):
    """QA 03.12 (important): every note was one 12.5px grey paragraph after the four small cards, a screen below the figures
    they qualify. Each is drawn under its figure now - revenue, debts, expected, the server's own sentences - a company
    chosen its own; and the paragraph at the foot is gone."""
    s = part_of(page_view)
    accounting, html = render(subs(), page_view)
    said = s["notes_said"]
    # under the expected, first the vouchers' parts not counted (Chava 07.12, Nadav 09.12: each with its money, in no sum),
    # then the notes
    w, apart = s["words"], s["vouchers"]["apart"]
    assert apart and [p["key"] for p in apart] == ["submitted", "not_submitted"]
    apart_line = '<span class="fin-sum-lab">%s</span>: %s' % (w["vouchers_apart"], " ".join(
        '<span class="fin-sum-pair"><bdi>%s</bdi>\u00a0<bdi class="fin-nw">%s</bdi>%s</span>'
        % (p["label"], money(p["money"]), "\u00a0·" if i < len(apart) - 1 else "") for i, p in enumerate(apart)))
    # "חשבונאי": the revenue's and the books' revenue's; "תזרים": the debts' and the expected's
    assert figure_said(accounting) == [said["revenue"], s["revenue_books"]["notes_said"]]
    assert figure_said(html) == [said["debts"], [apart_line] + said["expected"]]
    assert said["debts"] and said["expected"] and "fin-sum-notes" not in accounting + html
    # a company chosen: its own sentences under its own figures (A1 holds 3, partly paid with no amount paid, and 21, a
    # payment label the desk does not know); A2 holds none
    a1, a2 = cust(s, "A1"), cust(s, "A2")
    one_acc, one, other_acc, other = render(subs(company="A1") + subs(company="A2"), page_view)
    assert figure_said(one_acc) == [a1["notes_said"]["revenue"]]
    assert figure_said(one) == [a1["notes_said"]["debts"], a1["notes_said"]["expected"]]
    assert len(a1["notes_said"]["debts"]) == 2 and figure_said(other_acc) == [[]] and figure_said(other) == [[], []]
    # the vouchers not read: their sentence first under the expected, the notes after it
    v = copy.deepcopy(page_view)
    v["summary"]["vouchers"] = {"state": "unread", "money": None, "approved": None, "said": "x"}
    v["summary"]["expected"]["vouchers_in"] = False
    assert figure_said(render([case()], v)[0])[1] == [s["words"]["vouchers_not_in"]] + said["expected"]


# ---- 8. the search -----------------------------------------------------------------------------------------------------
def test_a_search_marks_and_opens_what_it_finds_and_changes_no_number(page_view):
    s = part_of(page_view)
    by_ref, = render([case(query="509")], page_view)
    # the invoice's company opens, the invoice is marked, and every total is the same
    assert 'data-sum-row="A5" tabindex="0" aria-expanded="true"' in by_ref and 'data-sum-row="A1" tabindex="0" aria-expanded="false"' in by_ref
    assert '<mark class="fin-mark"><bdi dir="ltr">509</bdi></mark>' in by_ref
    assert foot(table(by_ref, "debts"))[4] == money2(s["debts"]["money"])
    assert "חשבונית אחת מתאימה לחיפוש. הסכומים לא משתנים בחיפוש." in text_of(by_ref)
    by_name, = render([case(query="a2", view="all_invoices")], page_view)
    assert table(by_name, "invoices").count('<mark class="fin-mark">A2</mark>') == cust(s, "A2")["count"]
    # the forecast (09.12) marks the company's name on its line, and opens nothing by itself
    assert table(by_name, "forecast").count('<mark class="fin-mark">A2</mark>') == 1
    by_amount, = render([case(query="2,200")], page_view)
    assert re.search(r'<tr class="fin-subrow fin-sum-inv fin-subrow-found" data-sum-inv="10"', by_amount)
    # a company the search opened is closed under that search only
    got = drive(answer(page_view), [{"show": case()}, {"type": "509"}, {"click": [{"sumRow": "A5"}]}, {"type": ""}], useSearchMs=60)
    shut, cleared = got["steps"][2]["html"], got["steps"][3]["html"]
    assert 'data-sum-row="A5" tabindex="0" aria-expanded="false"' in shut
    assert 'data-sum-row="A5" tabindex="0" aria-expanded="false"' in cleared and "fin-mark" not in tab_body(cleared)


# ---- 9. the words, the money, the escaping ------------------------------------------------------------------------------
def summary_labels(html: str) -> list:
    """Every label the tab draws: the desk's own collector (headings, columns, figures, tiles, chips) and the labels written
    beside a value on the summary (fin-sum-lab)."""
    body = html[html.index('<div class="fin-sum">'):]
    return _labels(body) + [unescape(x) for x in re.findall(r'<span class="fin-sum-lab">(.*?)</span>', body)]


def test_every_label_the_tab_draws_is_a_term_of_its_own_legend(page_view):
    s = part_of(page_view)
    terms = sm.legend_terms(s["legend"])
    every = {c["key"]: True for c in s["customers"]}
    cases = [case(), case(view="all_invoices"), case(open_=every),
             case(company="A1"), case(company="A3", view="all_invoices"), case(first="m0", last="later"),
             case(query="502")] + subs() + subs(company="A3") + [case(sub="accounting", bopen=every), case(sub="accounting", query="502")]
    v = copy.deepcopy(page_view)
    v["summary"]["small"]["books"] = {"state": "ok", "as_of": None, "said": "", "b2c": 1, "b2b": 1,
                                      "documents": {"b2c": 1, "b2b": 0, "unclear": 0}}
    v["summary"]["small"]["amount_with_vat"] = 1
    pages = render(cases, v)
    missing = {label for html in pages for label in summary_labels(html) if label not in terms}
    assert not missing, sorted(missing)
    # the billing forecast's lines opened, every company: each says its "מצב חיוב", one of the four (16.12)
    chips = re.findall(r'<span class="fin-chip">([^<]*)</span>', table(pages[-2], "billing"))
    assert set(chips) == set(sm.BILL_LABELS) and len(chips) == sum(len(c["bill"]["lines"]) for c in s["customers"] if c["bill"]["lines"])
    # what the page writes beside a value is the legend's too: "עבר", "ימים אחרי המועד", "החודש"
    for word in (s["words"]["passed"], s["words"]["col_days"], s["words"]["now"], s["words"]["no_ref"], s["words"]["no_month"]):
        assert word in terms, word


def test_what_the_tab_draws_holds_no_retired_word_and_keeps_the_house_style(page_view):
    """The page's own words on the tab too ("חזרה לסיכום", the empty list, the search's line), in every state drawn here: no
    word the desk retired (the server's list, tests/test_desk_summary.py RETIRED), no dash or arrow."""
    from tests.test_desk_summary import RETIRED

    s = part_of(page_view)
    every = {c["key"]: True for c in s["customers"]}
    cases = [case(), case(view="all_invoices", open_={"A1": True}), case(company="A3", first="m2", last="m2"),
             case(query="509"), case(query="אין כזה"), case(legend=True),
             case(sub="accounting", bopen=every), case(sub="accounting", company="A2"), case(sub="accounting", query="אין כזה")]
    pages = render(cases, page_view)
    got = drive(answer(page_view), [{"show": case()}, {"click": [{"sumCo": "A1"}]}])
    for html in pages + [got["steps"][1]["html"]]:
        words = text_of(html)
        assert not [r for r in RETIRED if r in words], [r for r in RETIRED if r in words]
        assert "\u2014" not in words and "\u2192" not in words and "->" not in words
    assert "אין חשבונית שמתאימה לחיפוש. הסכומים לא משתנים בחיפוש." in text_of(pages[4])
    assert s["words"]["empty_run"] == "אין חובות לקוחות במועד ההעברה הצפוי שנבחר." and s["words"]["empty_run"] in text_of(pages[2])


def test_no_amount_on_the_tab_is_made_in_the_page(page_view):
    """Every amount the tab draws, in whole shekels or with agorot, is one of the part's own: a sum, a run, a month, a line, an
    invoice - for every company and run drawn here. The page picks; it never adds money up."""
    s = part_of(page_view)

    def amounts(x):
        if isinstance(x, dict):
            for k, y in x.items():
                if k not in ("year", "count", "days_late", "oldest_days", "invoices_count"):
                    yield from amounts(y)
        elif isinstance(x, list):
            for y in x:
                yield from amounts(y)
        elif isinstance(x, str) and re.fullmatch(r"-?\d+(\.\d+)?", x):
            yield D(x)

    known = {money(a) for a in amounts(s)} | {money2(a) for a in amounts(s)}
    keys = [b["key"] for b in s["buckets"]]
    every = {c["key"]: True for c in s["customers"]}
    cases = [case(company=k, first=f, last=l, view=v, open_=every)
             for k in ("", "A1", "A2") for f, l in runs(keys)[::4] for v in ("by_customer", "all_invoices")]
    cases += [case(sub="accounting", company=k, bopen=every) for k in ("", "A1", "A2", "A3")]
    for html in render(cases, page_view):
        drawn = [text_of(x) for x in re.findall(r"<bdi class=\"fin-nw\">([^<]*₪)</bdi>", tab_body(html))]
        assert drawn and not [x for x in drawn if x not in known], [x for x in drawn if x not in known]


def test_every_value_of_the_part_is_escaped_into_the_page(page_view):
    bad = '<img src=x onerror="alert(1)">'
    v = copy.deepcopy(page_view)
    s = v["summary"]
    for c in s["customers"]:
        c.update(name=bad, terms="שוטף+30", terms_said=bad)
        for i in c["invoices"]:
            i.update(ref=bad, month_label=bad, terms=bad)
        for m in c["months"] + c["months_outside"]:
            m["label"] = bad
        for i in c["bill"]["lines"]:
            i.update(month_label=bad, billing=bad, id=bad, name=bad)
    for b in s["buckets"]:
        b["label"] = bad
    for m in s["months"] + s["months_outside"] + s["bill"]["columns"]:
        m["label"] = bad
    s["bill"]["said"] = [bad]
    s["notes_said"] = [bad]
    s["vouchers"]["said"] = bad
    s["words"] = {k: bad for k in s["words"]}
    s["legend"][0]["items"][0].update(term=bad, text=bad)
    s["small"]["books"] = {"state": "held", "as_of": None, "said": bad, "b2c": None, "b2b": None, "documents": None}
    cases = [case(legend=True), case(view="all_invoices", open_={"A1": True}), case(company="A1"),
             case(first="m0", last="m1", open_={"A2": True}),
             case(sub="accounting", bopen={c["key"]: True for c in s["customers"]}), case(sub="accounting", company="A3"),
             case(sub="accounting", query="img")]
    for html in render(cases, v):
        assert "<img" not in html and 'onerror="' not in html
        assert "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;" in html


# ---- 10. the usage events --------------------------------------------------------------------------------------------------
def test_a_visit_of_the_summary_sends_only_closed_words_the_server_keeps_untouched(page_view):
    steps = [{"click": [{"fintab": "summary"}]},
             {"choose": [{"sumCompany": "1"}, "A1"]}, {"choose": [{"sumCompany": "1"}, ""]},
             {"click": [{"sumSub": "cash"}]},
             {"click": [{"sumBox": "late"}]}, {"choose": [{"sumTo": "1"}, "m1"]}, {"choose": [{"sumFrom": "1"}, ""]},
             {"click": [{"sumView": "all_invoices"}]}, {"click": [{"sumView": "by_customer"}]},
             {"click": [{"sumRow": "A4"}]},
             {"type": "לקוח A4", "wait": 400},
             {"type": "", "wait": 100},
             {"click": [{"legend": "1"}]},
             {"click": [{"sumInv": "5", "sumOf": "A4"}]},
             {"click": [{"customer": ""}]},
             {"click": [{"fintab": "summary"}]},
             {"click": [{"sumSub": "accounting"}]}, {"click": [{"sumSub": "accounting"}]},
             {"click": [{"sumBill": "A1"}]}, {"click": [{"sumBill": "A1"}]},
             {"click": [{"sumGo": "receipts"}]},
             {"hide": True}]
    got = drive(answer(page_view), steps, useSearchMs=60)
    events = [e for b in got["usage"] for e in b["body"]["events"]]
    rows, refused = usage.clean_batch(dict(got["usage"][0]["body"], events=events), 7)
    assert refused == 0 and [r["detail"] for r in rows] == [e.get("d", {}) for e in events]
    kinds = [(e["k"], e["tab"]) for e in events]
    for k in (("tab", "summary"), ("sum_company", "summary"), ("sum_due", "summary"), ("view", "summary"), ("row", "summary"),
              ("search", "summary"), ("legend", "summary"), ("customer", "summary"), ("state", "b2c")):
        assert k in kinds, (k, kinds)
    # each event on the summary says the sub-tab it was sent from (16.12), and a sub-tab pressed is a "state" event of the
    # one it opens - once: pressed again, it sends nothing
    summary = [(e["k"], e["st"], e.get("d")) for e in events if e["tab"] == "summary"]
    assert {st for _, st, _ in summary} == set(usage.SUMMARY_SUBS)
    assert [x for x in summary if x[0] == "state"] == [("state", "cash", None), ("state", "accounting", None)]
    assert all(st == "accounting" for k, st, _ in summary[:3]) and all(st == "cash" for k, st, _ in summary if k == "sum_due")
    assert [x for x in summary if x[0] == "row"] == [("row", "cash", {"state": "sum_customer", "open": True}),
                                                     ("row", "accounting", {"state": "sum_billing", "open": True}),
                                                     ("row", "accounting", {"state": "sum_billing", "open": False})]
    search = next(e["d"] for e in events if e["k"] == "search")
    assert search["kind"] == "mixed" and search["results"] == search["unfiltered"] == cust(part_of(page_view), "A4")["count"]
    # never a company's name, its key, an amount or an item id
    text = json.dumps([dict({k: x for k, x in e.items() if k != "t"}, d=e.get("d", {})) for e in events], ensure_ascii=False)
    for secret in ("A4", "A1", "לקוח", "4000", "\"5\""):
        assert secret not in text, secret


# ---- 11. in a browser, at monday's widths --------------------------------------------------------------------------------
from tests.test_desk_browser import PW_ROOT, fake_sdk, qa_visit, serve  # noqa: E402,F401 - `serve` is the fixture

FITS = r"""
  const fits = () => page.evaluate(() => {
    const out = { tables: [], page: document.documentElement.scrollWidth - document.documentElement.clientWidth, over: [] };
    for (const tw of document.querySelectorAll(".fin-sum .fin-tw")) {
      const t = tw.querySelector("table");
      out.tables.push([Math.round(t.getBoundingClientRect().width), Math.round(tw.getBoundingClientRect().width), tw.scrollWidth - tw.clientWidth]);
    }
    /* nothing of the tab past its own box: every figure, box and card inside the desk's width */
    const wrap = document.querySelector(".fin-wrap").getBoundingClientRect();
    for (const el of document.querySelectorAll(".fin-sum-fig, .fin-sum-box, .fin-sum-card, .fin-sum-top, .fin-listhead")) {
      const r = el.getBoundingClientRect();
      if (r.left < wrap.left - 1 || r.right > wrap.right + 1 || el.scrollWidth > el.clientWidth + 1) { out.over.push(el.className); }
    }
    return out;
  });
"""


@pytest.mark.skipif(PW_ROOT is None, reason="node with playwright is not installed")
def test_in_a_browser_the_summary_fits_monday_at_both_widths_and_its_controls_work_by_click_and_key(serve, page_view):  # noqa: F811
    base, _log = serve(page_view)
    got = qa_visit(FITS + r"""
  await page.click('[data-fintab="summary"]');
  await page.waitForSelector(".fin-sum");
  /* it opens on "חשבונאי" (16.12): its sub-tab pressed by the mouse opens "תזרים" */
  out.steps[at] = { first: await fits(), sub: await page.$eval('[data-sum-sub][aria-selected="true"]', (el) => el.dataset.sumSub) };
  await page.click('[data-sum-sub="cash"]');
  await page.waitForSelector('[data-sum-sub="cash"][aria-selected="true"]');
  out.steps[at].cash = await fits();
  await page.click('[data-sum-box="m1"]');
  await page.waitForSelector('[data-sum-box="m1"][aria-pressed="true"]');
  await page.selectOption("[data-sum-to]", "later");
  await page.waitForSelector('[data-sum-box="later"][aria-pressed="true"]');
  out.steps[at].run = await page.$$eval('[data-sum-box][aria-pressed="true"]', (b) => b.map((x) => x.dataset.sumBox));
  out.steps[at].total = await page.$eval(".fin-sum-t tfoot .k-sum-money", (el) => el.innerText.trim());
  await page.click('tr[data-sum-row="A1"] td.k-sum-terms');
  await page.waitForSelector('tr[data-sum-row="A1"][aria-expanded="true"]');
  await page.focus('tr[data-sum-row="A4"]');
  await page.keyboard.press("Enter");
  await page.waitForSelector('tr[data-sum-row="A4"][aria-expanded="true"]');
  out.steps[at].opened = await page.$$eval("tr.fin-sum-inv", (r) => r.length);
  out.steps[at].focused = await page.evaluate(() => document.activeElement && document.activeElement.dataset.sumRow);
  out.steps[at].expanded = await fits();
  await page.focus('[data-sum-box="late"]');
  await page.keyboard.press("Enter");
  await page.waitForSelector('[data-sum-box="late"][aria-pressed="true"]');
  await page.click('[data-sum-view="all_invoices"]');
  await page.waitForSelector('[data-sum-view="all_invoices"][aria-pressed="true"]');
  out.steps[at].invoices = await fits();
  await page.selectOption("[data-sum-company]", "A2");
  await page.waitForFunction(() => document.querySelector("[data-sum-company]").value === "A2" && !document.querySelector(".fin-sum-small"));
  out.steps[at].company = await fits();
  out.steps[at].small = await page.$$eval(".fin-sum-small", (x) => x.length);
  /* back to "חשבונאי" by the keyboard, the company kept: its billing line open by itself */
  await page.focus('[data-sum-sub="accounting"]');
  await page.keyboard.press("Enter");
  await page.waitForSelector('[data-sum-sub="accounting"][aria-selected="true"]');
  out.steps[at].companyAcc = await fits();
  out.steps[at].companyBill = await page.$$eval("tr[data-sum-bill]", (r) => r.map((x) => [x.dataset.sumBill, x.getAttribute("aria-expanded")]));
  await page.selectOption("[data-sum-company]", "");
  await page.waitForFunction(() => document.querySelector("[data-sum-company]").value === "" && document.querySelector(".fin-sum-small"));
  /* a company's line of the billing forecast opens by a click and by Enter */
  await page.click('tr[data-sum-bill="A1"] td.k-sum-company');
  await page.waitForSelector('tr[data-sum-bill="A1"][aria-expanded="true"]');
  await page.focus('tr[data-sum-bill="A3"]');
  await page.keyboard.press("Enter");
  await page.waitForSelector('tr[data-sum-bill="A3"][aria-expanded="true"]');
  out.steps[at].billOpened = await page.$$eval('[data-list$="#sum-billing"] tr.fin-sum-inv', (r) => r.length);
  out.steps[at].billFocused = await page.evaluate(() => document.activeElement && document.activeElement.dataset.sumBill);
  out.steps[at].billing = await fits();
  await page.click('[data-legend="1"]');
  await page.waitForSelector("#fin-legend");
  out.steps[at].legend = await fits();
""", base, fake_sdk({}), sizes=((1280, 748), (1400, 748)))
    assert got["errors"] == [], got["errors"]
    s = part_of(page_view)
    for size in ("1280x748", "1400x748"):
        st = got["steps"][size]
        for name in ("first", "cash", "expanded", "invoices", "company", "companyAcc", "billing", "legend"):
            x = st[name]
            assert x["page"] <= 0 and not x["over"], (size, name, x)
            assert x["tables"] and all(t <= f and side <= 0 for t, f, side in x["tables"]), (size, name, x)
        assert st["sub"] == "accounting"
        assert st["run"] == ["m1", "m2", "later"] and st["total"] == money2(s["ranges"]["*"]["m1:later"]["money"])
        assert st["opened"] == sum(1 for c in ("A1", "A4") for i in cust(s, c)["invoices"] if i["bucket"] in ("m1", "m2", "later"))
        assert st["focused"] == "A4" and st["small"] == 0
        # A2 has nothing to bill: its sub-tab says so, no line; A1 and A3 opened show each of their charges
        assert st["companyBill"] == [] and st["billFocused"] == "A3"
        assert st["billOpened"] == len(cust(s, "A1")["bill"]["lines"]) + len(cust(s, "A3")["bill"]["lines"]) > 2


@pytest.mark.skipif(PW_ROOT is None, reason="node with playwright is not installed")
def test_in_a_browser_a_company_and_an_invoice_open_in_the_companies_tab_and_the_way_back_returns_to_the_summary(serve, page_view):  # noqa: F811
    base, _log = serve(page_view)
    got = qa_visit(r"""
  await page.click('[data-fintab="summary"]');
  await page.waitForSelector(".fin-sum");
  await page.click('[data-sum-sub="cash"]');
  await page.waitForSelector('[data-sum-sub="cash"][aria-selected="true"]');
  await page.click('[data-sum-view="all_invoices"]');
  await page.waitForSelector('[data-sum-view="all_invoices"][aria-pressed="true"]');
  /* the row in the view where it is pressed (since 09.12 the forecast stands above the list: a fixed height left it below
     the view, and the click scrolled to it first) */
  await page.$eval('[data-list$="#sum-invoices"] tr[data-sum-inv="11"]', (el) => el.scrollIntoView({ block: "center" }));
  const y0 = await page.evaluate(() => window.scrollY);
  await page.click('tr[data-sum-inv="11"] td.k-sum-month');
  await page.waitForSelector(".fin-co-name");
  out.steps[at] = { y0: y0, company: await page.$eval(".fin-co-name", (el) => el.innerText),
    back: await page.$eval('.fin-co [data-customer=""]', (el) => el.innerText),
    opened: await page.$eval('tr[data-row="11"]', (el) => el.getAttribute("aria-expanded")),
    seen: await page.$eval('tr[data-row="11"]', (el) => { const r = el.getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; }),
    tab: await page.$eval(".fin-tab.on", (el) => el.dataset.fintab) };
  await page.click('.fin-co [data-customer=""]');
  await page.waitForSelector(".fin-sum");
  await page.waitForTimeout(100);
  out.steps[at].returned = { tab: await page.$eval(".fin-tab.on", (el) => el.dataset.fintab), y: await page.evaluate(() => window.scrollY),
    view: await page.$eval('[data-sum-view][aria-pressed="true"]', (el) => el.dataset.sumView),
    sub: await page.$eval('[data-sum-sub][aria-selected="true"]', (el) => el.dataset.sumSub) };
  await page.click('[data-sum-view="by_customer"]');
  await page.click('tr[data-sum-row="A2"] [data-sum-co]');
  await page.waitForSelector(".fin-co-name");
  out.steps[at].byName = await page.$eval(".fin-co-name", (el) => el.innerText);
  /* a charge to bill opens in the companies' tab from "חשבונאי", and the way back is to "חשבונאי" (16.12) */
  await page.click('.fin-co [data-customer=""]');
  await page.waitForSelector(".fin-sum");
  await page.click('[data-sum-sub="accounting"]');
  await page.waitForSelector('[data-sum-sub="accounting"][aria-selected="true"]');
  await page.click('tr[data-sum-bill="A1"] td.k-sum-company');
  await page.waitForSelector('tr[data-sum-bill="A1"][aria-expanded="true"]');
  await page.click('[data-list$="#sum-billing"] tr[data-sum-inv="16"] td.k-sum-company');
  await page.waitForSelector(".fin-co-name");
  out.steps[at].bill = { company: await page.$eval(".fin-co-name", (el) => el.innerText),
    opened: await page.$eval('tr[data-row="16"]', (el) => el.getAttribute("aria-expanded")) };
  await page.click('.fin-co [data-customer=""]');
  await page.waitForSelector(".fin-sum");
  out.steps[at].bill.back = await page.$eval('[data-sum-sub][aria-selected="true"]', (el) => el.dataset.sumSub);
""", base, fake_sdk({}), sizes=((1280, 748), (1400, 748)))
    assert got["errors"] == [], got["errors"]
    for size in ("1280x748", "1400x748"):
        st = got["steps"][size]
        assert st["company"] == "לקוח A4" and st["back"] == "חזרה לסיכום" and st["tab"] == "b2b", (size, st)
        assert st["opened"] == "true" and st["seen"] is True, (size, st)
        assert st["returned"] == {"tab": "summary", "y": st["y0"], "view": "all_invoices", "sub": "cash"}, (size, st)
        assert st["byName"] == "לקוח A2", (size, st)
        assert st["bill"] == {"company": "לקוח A1", "opened": "true", "back": "accounting"}, (size, st)


# ---- 12. the hostile review of 02.12: each confirmed finding with its test ---------------------------------------------
def _with_charges(*extra: dict) -> dict:
    """summary_reading() with more charges, each {id, account, amount, demand, invoice, course, billing, payment}."""
    from tests.desk_fixtures import b2

    r = summary_reading()
    for x in extra:
        row = b2(x["id"], billing=x.get("billing", "6"), payment=x.get("payment", "2"), amount=x["amount"],
                 account=x["account"], deal="D1", due=x.get("demand", "2026-10-12"), invoice=x.get("invoice", ""))
        row[fd.B2["course"]], row[fd.B2["month"]] = x.get("course", ""), ""
        r["b2b_charge"]["rows"].append(row)
    r["b2b_charge"]["items_count"] = len(r["b2b_charge"]["rows"])
    return r


def input_value(html: str) -> str:
    return unescape(re.search(r'id="fin-q"[^>]*value="([^"]*)"', html).group(1))


def test_qa_the_expected_holds_a_voucher_cohorts_charge_with_no_line_taking_it_off():
    """QA 03.12 (important), the page: the line "פחות חובות שכבר בשוברים" took a billed charge of a voucher cohort's course
    off "עוד צפוי להיגבות", its money taken for the students' balance; it is the ministry's money to Analiza. The figure
    is the debts, the to be demanded and the vouchers, its three lines say so, and nothing on the tab says otherwise."""
    v = summary_view(_with_charges({"id": 24, "account": "A3", "amount": "1000", "invoice": "524", "course": "A700"}))
    s = part_of(v)
    w, e, d, vv = s["words"], s["expected"], s["debts"], s["vouchers"]
    assert vv["state"] == "ok" and D(e["money"]) == D(d["money"]) + D(s["to_be"]["money"]) + D(vv["money"])
    assert "voucher_billed" not in e and "voucher_billed" not in w
    accounting, html = render(subs(), v)
    assert figures(html)[1] == [(w["expected"], money(e["money"])), (w["debts"], money(d["money"])),
                                (w["to_be"], money(s["to_be"]["money"])), (w["vouchers"], money(vv["money"]))]
    words = text_of(tab_body(html)) + text_of(tab_body(accounting))
    assert "פחות חובות" not in words and "מחזור שוברים" not in words and 'כבר ב"שוברים"' not in words
    # the charge itself: a debt of its company, like any other
    assert any(i["id"] == "24" for i in cust(s, "A3")["invoices"])


def test_review_no_company_is_one_line_and_each_of_its_invoices_opens_its_own_company():
    """Finding 3, the page: a charge of an account monday no longer returns and one of no company are one "ללא חברה" - one
    option in "חברה", one line - whose name opens nothing (it is not one company in the companies' tab), and each of whose
    invoices opens its own company's ledger, with the way back."""
    v = summary_view(_with_charges({"id": 24, "account": "A99", "amount": "2500", "invoice": "599", "demand": "2026-10-01"}))
    s = part_of(v)
    # one option and one line of the name (two before, each with part of the money)
    assert [c["name"] for c in s["customers"]].count("ללא חברה") == 1
    html, = render([case(open_={"none": True})], v)
    assert html.count(">ללא חברה</option>") == 1 and 'data-sum-co="none"' not in html
    none = cust(s, "none")
    assert none["opens"] == "" and {i["id"]: i["account"] for i in none["invoices"]} == {"13": "none", "24": "A99"}
    assert 'data-sum-inv="24" data-sum-of="none"' in html and 'data-sum-inv="13" data-sum-of="none"' in html
    got = drive(answer(v), [{"show": case(open_={"none": True})}, {"click": [{"sumCo": "none"}]},
                            {"click": [{"sumInv": "24", "sumOf": "none"}]}, {"click": [{"customer": ""}]},
                            {"click": [{"sumInv": "13", "sumOf": "none"}]}], useFlushMs=0)
    stay, a99, back, nothing = (got["steps"][i]["html"] for i in (1, 2, 3, 4))
    assert 'aria-selected="true" data-fintab="summary"' in stay              # its name opened nothing
    assert '<h2 class="fin-co-name">ללא חברה</h2>' in a99 and 'data-row="24" tabindex="0" aria-expanded="true"' in a99
    assert 'data-row="13"' not in a99 and "חזרה לסיכום" in a99
    assert 'aria-selected="true" data-fintab="summary"' in back
    assert 'data-row="13" tabindex="0" aria-expanded="true"' in nothing and 'data-row="24"' not in nothing
    events = [e["d"] for b in got["usage"] for e in b["body"]["events"] if e["k"] == "customer"]
    assert events == [{"from": "summary_invoice"}, {"from": "all"}, {"from": "summary_invoice"}]


def test_review_the_way_back_follows_the_gate_when_a_newer_answer_has_no_summary():
    """Finding 4: a company opened from the summary, then a newer answer without it (Student Charge's members unreadable:
    the gate's b2c None) - by "רענון" or by a return to the view. The way back says "כל החברות", leads to the companies'
    list at its top, and its usage event is the companies' tab's, never a visit to the summary."""
    both, only = summary_view(), summary_view(b2c=False, b2b=True)
    for how in ("refresh", "return"):
        answers = {"GET /api/desk": [{"body": answer(both)}],
                   "POST /api/desk/refresh": [{"body": answer(only, tabs={"b2c": None, "b2b": True},
                                                              taken_at="2026-11-09T10:10:00+02:00")}]}
        newer = {"scrollY": 0, "click": [{"refresh": "1"}]} if how == "refresh" else {"scrollY": 0, "back": [6000, "visible"]}
        got = drive(answers=answers, steps=[{"click": [{"fintab": "summary"}]}, {"scrollY": 640, "click": [{"sumCo": "A1"}]},
                                            newer, {"scrollY": 0, "click": [{"customer": ""}]}, {"hide": True}],
                    board="5097721228", useFlushMs=0, clock=how == "return")
        opened, withdrawn, left = (got["steps"][i]["html"] for i in (1, 2, 3))
        assert 'data-customer="">חזרה לסיכום</button>' in opened, how
        assert [g for _on, g, _t in tabs_of(withdrawn)] == ["b2b"], how
        assert 'data-customer="">כל החברות</button>' in withdrawn and "חזרה לסיכום" not in withdrawn, how
        assert 'aria-selected="true" data-fintab="b2b"' in left and "fin-co-name" not in left, how
        assert got["steps"][3]["scrolled"] == 0, how
        events = [(e["tab"], e["d"]) for b in got["usage"] for e in b["body"]["events"] if e["k"] == "customer"]
        assert events == [("summary", {"from": "summary"}), ("b2b", {"from": "all"})], how


def test_review_a_confirmation_left_open_in_a_company_closes_on_the_way_back_to_the_summary():
    """Finding 5: the tab bar closes an open "לא פער" confirmation; "חזרה לסיכום" did not, and it floated over the summary,
    still able to hide. Every way off its tab closes it as its "ביטול" would, said in the usage."""
    from tests.test_desk_b2b_paid_page import served as paid_served

    body = paid_served()
    steps = [{"show": {"tab": "summary"}}, {"click": [{"sumInv": "1", "sumOf": "A1"}]},
             {"click": [{"nag": "books_b2b_paid:1", "nagFrom": "detail"}]}, {"click": [{"customer": ""}]},
             {"click": [{"nagGo": "1"}]}]
    got = drive(body, steps, useFlushMs=0)
    opened, back = got["steps"][2]["html"], got["steps"][3]["html"]
    assert "fin-nag-box" in opened and 'aria-selected="true" data-fintab="b2b"' in opened
    assert 'aria-selected="true" data-fintab="summary"' in back and "fin-nag-box" not in back
    nag = [(e["d"]["phase"], e["tab"]) for b in got["usage"] for e in b["body"]["events"] if e["k"] == "not_a_gap"]
    assert nag == [("open", "b2b"), ("cancel", "b2b")]
    assert not [p for p in got["posts"] if "not-a-gap" in p[0]]                 # nothing hidden from the summary
    # a box being saved stays through a change of tab (busy, as the tab bar always kept it); its refusal is said where she
    # is, and the summary's own ways off its tab close it as the tab bar does: a small card, an invoice
    for leave in ({"sumGo": "receipts"}, {"sumInv": "1", "sumOf": "A1"}):
        refused = {"hold": True, "reject": {"error": "busy", "status": 503, "body": {"error": "busy"}}}
        got = drive(answers={"GET /api/desk": [{"body": body}], "POST /api/alerts/not-a-gap": [refused]}, steps=[
            {"show": {"tab": "b2b", "b2": {"state": "", "view": "list", "customer": "A1", "open": {"1": True}}}},
            {"click": [{"nag": "books_b2b_paid:1", "nagFrom": "detail"}]}, {"click": [{"nagGo": "1"}]},
            {"click": [{"fintab": "summary"}]}, {"land": "POST /api/alerts/not-a-gap"}, {"click": [leave]}], useFlushMs=0)
        kept, failed, left = (got["steps"][i]["html"] for i in (3, 4, 5))
        assert "fin-nag-box" in kept and 'aria-selected="true" data-fintab="summary"' in failed, leave
        assert "fin-nag-box" in failed and "fin-nag-box" not in left, leave


def test_review_an_invoice_found_by_its_debt_opens_in_its_companys_ledger_and_the_search_comes_back(page_view):
    """Finding 6: a search the summary matched by the debt it shows (a partly paid invoice's remainder) followed to its
    company kept the search, and the companies' tab drew the charges that search finds there - not the invoice. The search
    is held aside on the way, the company's ledger is drawn with the invoice open, and the way back gives it back."""
    two = next(i for c in part_of(page_view)["customers"] for i in c["invoices"] if i["id"] == "2")
    assert two["partial"] == "balance" and D(two["money"]) == D("5000")
    steps = [{"show": case()}, {"type": "5000", "wait": 400}, {"click": [{"sumInv": "2", "sumOf": "A2"}]},
             {"click": [{"customer": ""}]}]
    got = drive(answer(page_view), steps, useSearchMs=60)
    found, co, back = (got["steps"][i]["html"] for i in (1, 2, 3))
    assert 'fin-subrow-found" data-sum-inv="2"' in found and input_value(found) == "5000"
    assert '<h2 class="fin-co-name">לקוח A2</h2>' in co and 'data-row="2" tabindex="0" aria-expanded="true"' in co
    assert input_value(co) == "" and "חיפוש בכל החיובים" not in co
    assert 'aria-selected="true" data-fintab="summary"' in back and input_value(back) == "5000"
    assert 'fin-subrow-found" data-sum-inv="2"' in back


def test_review_a_companys_name_typed_into_its_list_is_chosen_when_the_typing_stops(page_view):
    """Finding 7, in node: each letter typed into the closed list "חברה" moved the choice and redrew the desk, so the
    browser's type-ahead began again on a new list. While letters come, nothing is drawn; when they stop the last choice
    is applied once, with one usage event; Enter applies it at once."""
    sel = {"sumCompany": "1"}
    steps = [{"show": case()},
             {"key": [sel, "b"], "choose": [sel, "A3"], "raw": True},
             {"key": [sel, "r"], "choose": [sel, "A4"], "raw": True},
             {"key": [sel, "a"], "raw": True},
             {"wait": 1300, "raw": True}]
    got = drive(answer(page_view), steps, useFlushMs=0)
    first = got["steps"][0]["html"]
    assert all(got["steps"][i]["html"] == first for i in (1, 2, 3))           # no drawing while she types
    settled = got["steps"][4]["html"]
    assert 'option value="A4" selected' in settled and "fin-sum-small" not in settled
    events = [e["d"] for b in got["usage"] for e in b["body"]["events"] if e["k"] == "sum_company"]
    assert events == [{"pick": "one"}]
    enter = drive(answer(page_view), [{"show": case()}, {"key": [sel, "b"], "choose": [sel, "A3"], "raw": True},
                                      {"key": [sel, "Enter"], "raw": True}], useFlushMs=0)
    assert enter["steps"][1]["html"] == enter["steps"][0]["html"]
    assert 'option value="A3" selected' in enter["steps"][2]["html"]
    # a choice of the mouse (no letter before it) is drawn at once, as before
    mouse = drive(answer(page_view), [{"show": case()}, {"choose": [sel, "A2"], "raw": True}], useFlushMs=0)
    assert 'option value="A2" selected' in mouse["steps"][1]["html"]
    # a press elsewhere on the desk takes the focus from the list while a name typed waits: nothing is drawn between the
    # press and its click (QA 24.11: a drawing there loses the click), and the click applies both, each said once
    pressed = drive(answer(page_view), [{"show": case()}, {"key": [sel, "b"], "choose": [sel, "A3"], "raw": True},
                                        {"press": True, "blur": sel, "raw": True},
                                        {"click": [{"sumBox": "late"}], "release": True, "raw": True}], useFlushMs=0)
    first = pressed["steps"][0]["html"]
    assert pressed["steps"][1]["html"] == first and pressed["steps"][2]["html"] == first
    clicked = pressed["steps"][3]["html"]
    assert 'option value="A3" selected' in clicked and 'aria-pressed="true" data-sum-box="late"' in clicked
    events = [(e["k"], e["d"]) for b in pressed["usage"] for e in b["body"]["events"] if e["k"] in ("sum_company", "sum_due")]
    assert sorted(events, key=str) == sorted([("sum_company", {"pick": "one"}),
                                              ("sum_due", {"first": "late", "last": "late", "by": "box"})], key=str)


@pytest.mark.skipif(PW_ROOT is None, reason="node with playwright is not installed")
def test_review_in_a_browser_a_companys_name_typed_into_its_closed_list_is_the_one_chosen(serve):  # noqa: F811
    """Finding 7, in Chromium: the type-ahead of a focused, closed list. Each letter that moved the choice redrew the desk,
    and the new list began the type-ahead again: "bra" chose "Beta Group", "alps" and "alpi" "Alpha Training". Latin
    names, because Playwright types Latin as real key presses. The list is the same element while she types; the name she
    typed is chosen, drawn, and sent once (one `sum_company` a name)."""
    r = summary_reading()
    names = {"A1": "Alpha Training", "A2": "Alpine Labs", "A3": "Beta Group", "A4": "Bravo Academy", "A5": "Alps Consulting"}
    for a in r["accounts"]:
        a["name"] = names.get(a["id"], a["name"])
    v = summary_view(r)
    assert sorted(c["name"] for c in part_of(v)["customers"] if c["key"] != "none") == sorted(names.values())
    base, _log = serve(v)
    got = qa_visit(r"""
  await page.click('[data-fintab="summary"]');
  await page.waitForSelector(".fin-sum");
  out.steps[at] = { typed: {} };
  for (const [word, key] of [["bra", "A4"], ["alps", "A5"], ["alpi", "A2"]]) {
    await page.waitForTimeout(1200);          /* the browser's own type-ahead begins anew after a second */
    await page.focus("[data-sum-company]");
    await page.$eval("[data-sum-company]", (s) => { s.__mark = 1; });
    await page.keyboard.type(word, { delay: 60 });
    const same = await page.$eval("[data-sum-company]", (s) => s.__mark === 1 && document.activeElement === s);
    await page.waitForFunction((k) => { const s = document.querySelector("[data-sum-company]");
      return s && s.__mark !== 1 && s.value === k; }, key, { timeout: 5000 });
    out.steps[at].typed[word] = { same: same, chosen: await page.$eval("[data-sum-company]", (s) => s.options[s.selectedIndex].textContent),
      focused: await page.evaluate(() => !!document.activeElement && document.activeElement.dataset.sumCompany === "1"),
      small: await page.$$eval(".fin-sum-small", (x) => x.length) };
  }
  await Promise.all([page.waitForRequest((q) => q.url().endsWith("/api/usage"), { timeout: 15000 }),
    page.evaluate(() => { Object.defineProperty(document, "visibilityState", { value: "hidden", configurable: true });
      document.dispatchEvent(new Event("visibilitychange")); })]);
  await page.waitForTimeout(200);
  out.steps[at].usage = usage.slice();
""", base, fake_sdk({}), sizes=((1280, 748),), setup=r"""
  const usage = [];
  await page.route("**/api/usage", (q) => { usage.push(JSON.parse(q.request().postData() || "{}"));
    q.fulfill({ contentType: "application/json", body: JSON.stringify({ stored: 0, refused: 0 }) }); });
""")
    assert got["errors"] == [], got["errors"]
    st = got["steps"]["1280x748"]
    assert {w: x["chosen"] for w, x in st["typed"].items()} == {"bra": "Bravo Academy", "alps": "Alps Consulting",
                                                                 "alpi": "Alpine Labs"}, st
    assert all(x["same"] and x["focused"] and x["small"] == 0 for x in st["typed"].values()), st
    events = [e.get("d") for b in st["usage"] for e in b["events"] if e["k"] == "sum_company"]
    assert events == [{"pick": "one"}] * 3, events


def test_review_the_books_card_held_says_a_sentence_true_of_the_card():
    """Finding 9, the page: the card under a held books part said "מוצגים הסימונים והרשימות מהעותק השלם האחרון" beside its
    "-". It draws the server's sentence for the card (through merge): nothing is counted here, the tabs show the marks."""
    from tests.test_desk_summary import _books

    held, _v = _books("held")
    v = fd.json_safe(fd.visible_part(held, True, True))
    card = small_cards(render([case(sub="accounting")], v)[0])[-1]
    assert "הסימונים לא נספרים כאן" in card and "בשתי הלשוניות" in card
    assert card.startswith("%s -" % part_of(v)["words"]["books"])


def test_review_the_books_card_counts_the_unclear_documents_on_a_line_of_their_own(page_view):
    """Finding 10, the page: the documents of the unclear list were added into the line named for the two other lists, so
    three documents of the unclear list read as three of lists that are empty."""
    w = part_of(page_view)["words"]
    lines = {}
    for docs in ({"b2c": 0, "b2b": 0, "unclear": 3}, {"b2c": 1, "b2b": 0, "unclear": 1}, {"b2c": 1, "b2b": 2, "unclear": 0}):
        x = copy.deepcopy(page_view)
        x["summary"]["small"]["books"] = {"state": "ok", "as_of": None, "said": "", "b2c": 1, "b2b": 1, "documents": docs}
        lines[docs["unclear"]] = small_cards(render([case(sub="accounting")], x)[0])[-1]
    assert "%s 3" % w["books_documents"] not in lines[3] and lines[3].endswith(" %s 3" % w.get("books_unclear"))
    assert lines[1].endswith(" %s 1 %s 1" % (w["books_documents"], w["books_unclear"]))
    assert lines[0].endswith(" %s 3" % w["books_documents"]) and w["books_unclear"] not in lines[0]


def test_review_the_legends_line_on_the_summary_names_the_summarys_parts(page_view):
    """Finding 16, the page: one line under "מקרא" for every tab named "השיבוצים" and "הסימונים", parts the summary's legend
    does not have, and not its "מה לא נכנס". On the summary it is the part's own line; on the two tabs it is as it was."""
    legend, b2b_legend = render([case(legend=True), dict(case(legend=True), tab="b2b")], page_view)
    about = lambda h: text_of(re.search(r'<div class="fin-legend-head"><h2>מקרא</h2>(.*?)</div>', h).group(1))  # noqa: E731
    s = part_of(page_view)
    assert "השיבוצים" not in about(legend) and [p["title"] for p in s["legend"]][1] in about(legend)
    assert about(legend) == s["words"]["legend_about"]
    assert about(b2b_legend) == "המונחים והחישובים של המסך, השיבוצים, הסימונים, ומקור הנתונים במאנדיי. כל השאר נקרא כאן בשם שלו במאנדיי."
    assert "ועוד עוד" not in text_of(legend)


def test_review_an_empty_list_says_the_run_chosen_as_a_definite_date(page_view):
    """Finding 17, the page: "אין חובות לקוחות במועד העברה צפוי שנבחר." - the filter's name pasted into a sentence. The
    page draws the server's two sentences."""
    run, = render([case(company="A3", first="m2", last="m2")], page_view)
    assert "במועד העברה צפוי שנבחר" not in text_of(run)
    assert part_of(page_view)["words"]["empty_run"] in text_of(run)
    none = summary_view(snap_one_to_bill())
    every, = render([case()], none)
    assert part_of(none)["words"]["empty"] == "אין חובות לקוחות." and "אין חובות לקוחות." in text_of(tab_body(every))


def snap_one_to_bill() -> dict:
    """A reading whose one charge is to be billed: no debt at all."""
    from tests.desk_fixtures import acct, b2, deal, sc, snap

    return snap([sc(1, paid="1180", paid_date="2026-11-03")], [b2(1, billing="1", payment="2", due="2026-11-20")],
                deals=[deal("D1")], accounts=[acct("A1", "שוטף+30")])


def test_review_the_vouchers_card_and_line_are_the_balance_never_its_approved_part(page_view):
    """Finding 19, the page: the fixture holds four voucher parts now, so the balance, its approved part and what is
    expected (the approved part and the head office's, Nadav 09.12) are three numbers, and the card and the line under
    "עוד צפוי להיגבות" are each held to its own."""
    s = part_of(page_view)
    v, w = s["vouchers"], s["words"]
    assert len({D(v["money"]), D(v["approved"]), D(v["balance"])}) == 3
    html, = render([case()], page_view)
    assert figures(html)[1][3] == (w["vouchers"], money(v["money"]))
    assert small_cards(html)[0] == "%s %s %s %s" % (w["small_vouchers"], money(v["balance"]), w["vouchers_approved"],
                                                    money(v["approved"]))


def _poisoned(v: dict) -> tuple[dict, dict]:
    """The part with every total the page picks replaced by a sentinel that is no sum of anything (about 9 million, apart
    by 1,013.07 each, with agorot): the ranges of every run for all and for each company, the figures, the boxes, each
    company's own figures and boxes and months, the months and their total, what is to be demanded and its months, the
    vouchers and the small numbers, the billing forecast's cells, totals and lines. Counts stay. Returns the view and
    {path: sentinel}."""
    x = copy.deepcopy(v)
    s, given, k = x["summary"], {}, [0]

    def put(d: dict, key: str, path: str) -> None:
        k[0] += 1
        d[key] = given[path] = str(D(9000000) + D(k[0]) * D("1013.07"))

    for scope, runs_ in s["ranges"].items():
        for run, cell in runs_.items():
            put(cell, "money", "ranges.%s.%s" % (scope, run))
    for key in ("total", "b2b", "students", "month"):
        put(s["revenue"], key, "revenue." + key)
    # rule 17 (15.12): the books' revenue, its total, each side and the current month
    put(s["revenue_books"], "total", "revenue_books.total")
    put(s["revenue_books"], "month", "revenue_books.month")
    for side in ("b2b", "students", "unclear"):
        put(s["revenue_books"]["sides"][side], "money", "revenue_books." + side)
    for key in ("money", "late"):
        put(s["debts"], key, "debts." + key)
    put(s["expected"], "money", "expected.money")
    put(s["to_be"], "money", "to_be.money")
    for key in ("money", "balance", "approved"):
        put(s["vouchers"], key, "vouchers." + key)
    for a in s["vouchers"]["apart"]:
        put(a, "money", "vouchers.apart." + a["key"])
    put(s["small"]["refunds"], "money", "refunds.money")
    for b in s["buckets"]:
        put(b, "money", "buckets." + b["key"])
        put(b["no_terms"], "money", "buckets.%s.no_terms" % b["key"])
    for m in s["months"]:
        for key in ("b2b", "students", "total", "open", "late"):
            put(m, key, "months.%s.%s" % (m["key"], key))
    for key in ("b2b", "students", "total", "open", "late"):
        put(s["months_total"], key, "months_total." + key)
    # rule 18 (16.12): the billing forecast, each column's cell and its total, for all and for each company, and each line
    for col, cell in s["bill"]["cells"].items():
        put(cell, "money", "bill.cells." + col)
    put(s["bill"], "money", "bill.money")
    for c in s["customers"]:
        for key in ("revenue", "money", "late", "expected", "to_be"):
            put(c, key, "%s.%s" % (c["key"], key))
        for col, cell in c["bill"]["cells"].items():
            put(cell, "money", "%s.bill.cells.%s" % (c["key"], col))
        for i in c["bill"]["lines"]:
            if i["money"] is not None:
                put(i, "money", "%s.bill.lines.%s" % (c["key"], i["id"]))
        for b, cell in c["buckets"].items():
            put(cell, "money", "%s.buckets.%s" % (c["key"], b))
            put(cell["no_terms"], "money", "%s.buckets.%s.no_terms" % (c["key"], b))
        for m in c["months"]:
            for key in ("b2b", "open", "late"):
                put(m, key, "%s.months.%s.%s" % (c["key"], m["key"], key))
        for key in ("b2b", "open", "late"):
            put(c["months_total"], key, "%s.months_total.%s" % (c["key"], key))
    return x, given


def test_review_every_total_on_the_tab_is_picked_from_the_part_never_added_in_the_page(page_view):
    """Finding 18: the only test of "no sum in the page" accepted any amount found anywhere in the part, and the fixture's
    part ties by construction, so a page adding the money up drew the very same strings. Here every total of the part is a
    sentinel no sum can make, and each is drawn where its total belongs - for every company and all, every run, both
    lists: a page that adds draws something else."""
    v, g = _poisoned(page_view)
    s = part_of(v)
    w = s["words"]
    keys = [b["key"] for b in s["buckets"]]
    scopes = [""] + [c["key"] for c in s["customers"]]
    cases = [case(company=k, first=f, last=l, view=view) for k in scopes for f, l in runs(keys)
             for view in ("by_customer", "all_invoices")]
    pages = render(cases, v)
    late_box = lambda c: g["%s.buckets.late" % c] if c else g["buckets.late"]  # noqa: E731

    def late_fig(late: str, nt_key: str, box: dict) -> str:
        """The red past due, its no-terms share beside it when it holds any (QA 03.12): each its own sentinel."""
        return money(late) + (" (מזה %s %s )" % (money(g[nt_key]), w["no_terms_short"]) if box["no_terms"]["count"] else "")
    for c, html in zip(cases, pages):
        f = c["sum"]
        rkey = "%s:%s" % (f["from"], f["to"]) if f["from"] else "late:no_date"
        inrun = keys[keys.index(f["from"]):keys.index(f["to"]) + 1] if f["from"] else keys
        scope_key = f["company"] or "*"
        run = s["ranges"][scope_key][rkey]
        body = tab_body(html)
        if not run["count"]:
            continue
        # the list's head line and its total row: the run's own sum
        head = text_of(re.search(r'<h2>%s</h2><div class="fin-subtle">(.*?)</div>' % re.escape(w[f["view"]]), body).group(1))
        assert head.endswith(money(g["ranges.%s.%s" % (scope_key, rkey)])), (c, head)
        if f["view"] == "by_customer":
            tbl = table(html, "debts")
            assert foot(tbl)[4] == money2(g["ranges.%s.%s" % (scope_key, rkey)]), c
            assert foot(tbl)[5] == (money2(late_box(f["company"])) if "late" in inrun else "-"), c
            for k, cs in company_rows(tbl):
                assert cs[4] == money2(g["ranges.%s.%s" % (k, rkey)]), (c, k)
                assert cs[5] == (money2(g["%s.buckets.late" % k]) if "late" in inrun else "-"), (c, k)
        else:
            tbl = table(html, "invoices")
            assert foot(tbl)[-1] == money2(g["ranges.%s.%s" % (scope_key, rkey)]), c
    # the figures, the boxes, the months and their total, the billing forecast, the small numbers - for all
    acc, every = render(subs(), v)
    assert figures(acc) == [
        [(w["revenue"], money(g["revenue.total"])), (w["revenue_b2b"], money(g["revenue.b2b"])),
         (w["revenue_students"], money(g["revenue.students"])), (w["revenue_month"], money(g["revenue.month"]))],
        [(w["revenue_books"], money(g["revenue_books.total"])), (w["revenue_b2b"], money(g["revenue_books.b2b"])),
         (w["revenue_students"], money(g["revenue_books.students"])), (w["rev_type_unclear"], money(g["revenue_books.unclear"])),
         (w["revenue_month"], money(g["revenue_books.month"]))]]
    assert figures(every) == [
        [(w["debts"], money(g["debts.money"])), (w["debts_late"], late_fig(g["debts.late"], "buckets.late.no_terms", s["buckets"][0]))],
        [(w["expected"], money(g["expected.money"])), (w["debts"], money(g["debts.money"])),
         (w["to_be"], money(g["to_be.money"])), (w["vouchers"], money(g["vouchers.money"]))]]
    assert [m for _k, _l, m, _c in boxes(every)] == [money(g["buckets." + k]) for k in keys]
    for html, which, cols in ((acc, "months", ("b2b", "students", "total")), (every, "months-debts", ("open", "late"))):
        months = table(html, which)
        assert foot(months)[1:] == [money2(g["months_total." + k]) for k in cols]
        assert [r[1:] for r in month_rows(months)] == [[money2(g["months.%s.%s" % (m["key"], k)]) for k in cols] for m in s["months"]]
    # the billing forecast: each column's cell and the total, the server's, with how many have no amount under it
    bill = s["bill"]
    tail = foot(table(acc, "billing"))[-len(bill["columns"]) - 1:]
    assert tail == [bill_cell(g["bill.cells." + k["key"]], bill["cells"][k["key"]]["no_amount"]) for k in bill["columns"]] + [
        bill_cell(g["bill.money"], bill["no_amount"])]
    cards = small_cards(every)
    assert text_of(money(g["vouchers.balance"])) in cards[0] and text_of(money(g["vouchers.approved"])) in cards[0]
    assert text_of(money(g["vouchers.money"])) not in cards[0]
    apart = text_of(figure_said(every)[1][0])
    assert s["vouchers"]["apart"] and all(text_of(money(g["vouchers.apart." + a["key"]])) in apart for a in s["vouchers"]["apart"])
    assert text_of(money(g["refunds.money"])) in cards[1]
    # and for each company: its own figures, boxes, months and their total, its billing line and its charges
    billed = 0
    for c in s["customers"]:
        k = c["key"]
        acc_c, html = render(subs(company=k), v)
        now = next(m for m in c["months"] if m["now"])
        assert figures(acc_c) == [
            [(w["revenue"], money(g[k + ".revenue"])), (w["revenue_month"], money(g["%s.months.%s.b2b" % (k, now["key"])]))]], k
        assert figures(html) == [
            [(w["debts"], money(g[k + ".money"])), (w["debts_late"], late_fig(g[k + ".late"], k + ".buckets.late.no_terms",
                                                                              c["buckets"]["late"]))],
            [(w["expected"], money(g[k + ".expected"])), (w["debts"], money(g[k + ".money"])), (w["to_be"], money(g[k + ".to_be"]))]], k
        assert [m for b, _l, m, _c in boxes(html)] == [money(g["%s.buckets.%s" % (k, b)]) for b in keys
                                                         if b != "no_date" or c["buckets"]["no_date"]["count"]], k
        assert foot(table(acc_c, "months"))[1:] == [money2(g["%s.months_total.b2b" % k])], k
        assert foot(table(html, "months-debts"))[1:] == [money2(g["%s.months_total.%s" % (k, x)]) for x in ("open", "late")], k
        if c["bill"]["lines"]:
            billed += 1
            (key, cs), = bill_rows(table(acc_c, "billing"))
            assert key == k and cs[-len(bill["columns"]) - 1:] == [
                bill_cell(g["%s.bill.cells.%s" % (k, col["key"])], c["bill"]["cells"][col["key"]]["no_amount"]) for col in bill["columns"]] + [
                bill_cell(g[k + ".to_be"], c["bill"]["no_amount"])], k
            # each of its charges: its own amount in its own column, never a sum
            drawn = invoice_rows(table(acc_c, "billing"))
            assert len(drawn) == len(c["bill"]["lines"]), k
            for i, _k, lc in drawn:
                line = next(x for x in c["bill"]["lines"] if x["id"] == i)
                amount = w["no_amount"] if line["money"] is None else money2(g["%s.bill.lines.%s" % (k, i)])
                at = [col["key"] for col in bill["columns"]].index(line["col"])
                assert lc[-len(bill["columns"]) - 1:] == ["" if j != at else amount for j in range(len(bill["columns"]))] + [amount], (k, i)
    assert billed >= 2


# ---- 13. the QA of 03.12 (Pini's eyes, the real reading): each confirmed improvement with its test -----------------------
def test_qa_the_red_past_due_and_each_box_say_how_much_is_dated_by_the_demand_day(page_view):
    """QA 03.12 (important): the first red numbers on the tab - "מתוכם עבר המועד" and the box "כבר עבר" - held invoices
    that are late only because their company has no terms (6 of the live 10), and nothing beside them said it. Beside the
    red figure, as the companies' tab says its "בפיגור": "(מזה X בלי תנאי תשלום)"; in each box holding such dates, how many;
    a company chosen, its own; none where none is."""
    s = part_of(page_view)
    w = s["words"]
    late = s["buckets"][0]
    assert late["no_terms"]["count"] == 4 and D(late["no_terms"]["money"]) > 0      # 2 and 12 (A2), 13 (none), 14 ("אחר")
    every, a2, a1 = render([case(), case(company="A2"), case(company="A1")], page_view)
    assert figures(every)[0][1] == (w["debts_late"], "%s (מזה %s %s )" % (money(s["debts"]["late"]), money(late["no_terms"]["money"]),
                                                                       w["no_terms_short"]))
    c2 = cust(s, "A2")
    assert figures(a2)[0][1] == (w["debts_late"], "%s (מזה %s %s )" % (money(c2["late"]), money(c2["buckets"]["late"]["no_terms"]["money"]),
                                                                    w["no_terms_short"]))
    assert figures(a1)[0][1] == (w["debts_late"], money(cust(s, "A1")["late"]))       # its terms are known: nothing beside
    # the boxes: "בלי תנאי תשלום: N" in each box that holds such a date, and in no other
    for html, scope in ((every, None), (a2, c2)):
        for b in s["buckets"]:
            x = scope["buckets"][b["key"]] if scope else b
            m = re.search(r'data-sum-box="%s">.*?</div>' % b["key"], html, re.S)
            if not m:
                continue
            got = re.search(r'<span class="t">(.*?)</span></div>', m.group(0))
            if x["no_terms"]["count"]:
                assert got and text_of(got.group(1)) == "%s : %d" % (w["no_terms_short"], x["no_terms"]["count"]), b["key"]
            else:
                assert not got, b["key"]
    # its label is a term of the legend, whose text says every kind of date so set
    assert w["no_terms_short"] in summary_labels(every) and w["no_terms_short"] in sm.legend_terms(s["legend"])
    assert w["boxes_about"] in unescape(every) and "ולחברה בלי תנאי תשלום - מועד דרישת התשלום" in w["boxes_about"]


def jan_view(reading: dict | None = None) -> dict:
    """The page view of the same reading on 3.1.2027: the table holds 2026 and January 2027."""
    from datetime import date

    v = fd.build_view(reading or summary_reading(), date(2027, 1, 3))
    return fd.json_safe(fd.visible_part(v, True, True))


def test_qa_in_january_the_table_holds_last_years_months_and_its_own_total():
    """QA 03.12 (important), the page: on the year's turn the closed year stays on the tab - its twelve months, then its own
    total line ('סה"כ 2026', the server's `last_year`), then the new year's months, its total at the foot - and the line
    before the table is 2025's alone ("לפני 2026"). Every total picked from the part: here each a sentinel."""
    v = jan_view()
    s = part_of(v)
    w = s["words"]
    assert s["last_year"]["label"] == 'סה"כ 2026' and w["year_total"] == 'סה"כ 2027'
    given = {}
    for i, k in enumerate(("b2b", "students", "total", "open", "late")):
        s["last_year"][k] = given[k] = str(D(8000000) + D(i) * D("1013.07"))
    acc, html = render(subs(), v)
    # each of the two tables: "חשבונאי" its revenue, "תזרים" its debts (16.12)
    for page, which, cols in ((acc, "months", ("b2b", "students", "total")), (html, "months-debts", ("open", "late"))):
        months = table(page, which)
        body = months[:months.index("<tfoot>")]
        labels = [text_of(x) for x in re.findall(r'<tr[^>]*><td class="k-sum-month">(.*?)</td>', body, re.S)]
        assert labels == [m["label"] for m in s["months"][:12]] + ['סה"כ 2026', s["months"][12]["label"] + " " + w["now"]]
        year_row = re.search(r'<tr class="fin-total fin-sum-year">(.*?)</tr>', body, re.S).group(1)
        assert cells(year_row) == ['סה"כ 2026'] + [money2(given[k]) for k in cols]
        assert foot(months) == ['סה"כ 2027'] + [or_dash(s["months_total"][k]) for k in cols]
    apart = apart_of(acc)
    assert apart[0].startswith("לפני 2026 (") and not [x for x in apart if "לפני 2027" in x]
    # a company chosen: its own year before, without the students
    a4 = cust(s, "A4")
    one_acc, one = render(subs(company="A4"), v)
    row = re.search(r'<tr class="fin-total fin-sum-year">(.*?)</tr>', table(one_acc, "months"), re.S).group(1)
    assert cells(row) == ['סה"כ 2026', or_dash(a4["last_year"]["b2b"])]
    row = re.search(r'<tr class="fin-total fin-sum-year">(.*?)</tr>', table(one, "months-debts"), re.S).group(1)
    assert cells(row) == ['סה"כ 2026'] + [or_dash(a4["last_year"][k]) for k in ("open", "late")]
    # in 2026 there is no such line
    assert not [x for x in render(subs(), summary_view()) if "fin-sum-year" in x]


def test_qa_the_receipts_card_says_how_many_waited_a_week_or_more(page_view):
    """QA 03.12 (minor): the card's one red line was the oldest wait, so one stuck row read as a queue months behind. Its line
    says how many have waited a week or more - the server's count, red - and the oldest beside it; none late, the oldest
    alone, muted, as before."""
    s = part_of(page_view)
    w = s["words"]
    v = copy.deepcopy(page_view)
    out = {}
    for late, oldest in ((1, 311), (3, 20), (0, 3)):
        v["summary"]["small"]["receipts"].update(count=14, late=late, oldest_days=oldest)
        page, = render([case(sub="accounting")], v)
        out[late] = (small_cards(page)[0], page)
    assert out[1][0] == "%s 14 1 %s · %s 311 %s" % (w["receipts"], w["receipts_late_one"], w["receipts_oldest"], w["days"])
    assert out[3][0] == "%s 14 3 %s · %s 20 %s" % (w["receipts"], w["receipts_late"], w["receipts_oldest"], w["days"])
    assert out[0][0] == "%s 14 %s 3 %s" % (w["receipts"], w["receipts_oldest"], w["days"])
    assert '<span class="fin-badtext">1 <span class="fin-sum-lab">%s</span>' % w["receipts_late_one"] in out[1][1]
    assert '<span class="fin-subtle"><span class="fin-sum-lab">%s</span> 3 %s</span>' % (w["receipts_oldest"], w["days"]) in out[0][1]
    for label in (w["receipts_late_one"], w["receipts_late"]):
        assert label in sm.legend_terms(s["legend"])


def test_qa_an_invoice_under_its_company_says_its_terms_and_its_past_due_as_the_other_view(page_view):
    """QA 03.12 (minor): opened under its company, an invoice of a company with no terms said "-" for its terms beside a red
    date "N ימים אחרי המועד" - the same invoice "אין תנאי תשלום" in "כל החשבוניות הפתוחות" - and its past due was blank
    under a red company figure. One function says the terms in both views now, and the past-due column sums down: an
    invoice past its date shows its own money there (nothing added), any other nothing."""
    s = part_of(page_view)
    opened, every = render([case(open_={c["key"]: True for c in s["customers"]}), case(view="all_invoices")], page_view)
    under = {i: cs for i, _k, cs in invoice_rows(table(opened, "debts"))}
    flat = {i: cs for i, _k, cs in invoice_rows(table(every, "invoices"))}
    invs = {i["id"]: i for c in s["customers"] for i in c["invoices"]}
    assert set(under) == set(flat) == set(invs)
    for i, cs in under.items():
        assert cs[2] == flat[i][3], (i, cs[2], flat[i][3])                    # the terms: one wording in both views
        assert cs[5] == (money2(invs[i]["money"]) if invs[i]["bucket"] == "late" else ""), i
    # the companies with no terms, "אחר" and none at all: said, never "-"
    assert {under[i][2] for i in ("2", "12", "13")} == {"אין תנאי תשלום"} and under["14"][2] == "אחר"
    # and the column sums down to each company's line
    for k, cs in company_rows(table(opened, "debts")):
        mine = [D(invs[i]["money"]) for i in invs if invs[i]["bucket"] == "late" and i in under
                and any(x["id"] == i for x in cust(s, k)["invoices"])]
        assert cs[5] == or_dash(sum(mine, D(0))), k


def test_qa_the_debts_total_is_drawn_in_the_weight_of_its_rows(page_view):
    """QA 03.12 (minor): each company's "חוב פתוח" is bold and the total under them was plain, so the sum looked lighter
    than its parts. The total is bold, as the months' total and the companies' tab's."""
    html, = render([case()], page_view)
    tbl = table(html, "debts")
    assert re.search(r'<tr class="fin-rowbtn[^"]*" data-sum-row="A1".*?<td class="k-sum-money n"><b>', tbl, re.S)
    assert re.search(r'<tfoot>.*?<td class="k-sum-money n"><b><bdi class="fin-nw">', tbl, re.S)


def test_qa_a_month_to_be_demanded_and_its_amount_are_never_side_by_side(page_view):
    """QA 03.12 (minor): in "עוד יידרש", "ינואר 2027 ₪ 1,000.00" set a month's year and its amount side by side with only the
    ₪ between them, two numbers read as one. Since 16.12 that line is the billing forecast's table: each month is a column
    of its own, its name in the header, and each amount in a cell of its own - no cell holds a month's name and an amount
    together."""
    s = part_of(page_view)
    w, bill = s["words"], s["bill"]
    html, = render([case(sub="accounting", bopen={c["key"]: True for c in s["customers"]})], page_view)
    tbl = table(html, "billing")
    heads = [text_of(h) for h in re.findall(r"<th[^>]*>(.*?)</th>", tbl[:tbl.index("</thead>")], re.S)]
    assert heads == ["", w["col_company"]] + [k["label"] for k in bill["columns"]] + [w["total"]] and "fin-sum-tobe" not in html
    body = tbl[tbl.index("<tbody>"):]
    for cell in re.findall(r'<td class="k-sum-bill[^"]*">(.*?)</td>', body, re.S):
        assert not [k for k in bill["columns"] if k["label"] in text_of(cell)], cell


def test_qa_only_what_is_chosen_has_the_focus_coloured_edge():
    """QA 03.12 (minor): the revenue card had the two-pixel focus-coloured edge the stylesheet keeps for what is chosen (a
    tile, a box), on a card that cannot be chosen, right above chosen boxes. Every rule that draws that edge is a chosen
    state's now; the card stands out by its size alone."""
    css = re.sub(r"/\*.*?\*/", "", (PAGE.parent / "finance.css").read_text(encoding="utf-8"), flags=re.S)
    rules = re.findall(r"([^{}]+)\{([^{}]*)\}", css)
    edged = [sel.strip() for sel, body in rules if "inset 0 0 0 1px var(--fin-focus)" in body]
    # each selector of such a rule names a chosen state
    assert edged and all(".on" in part for sel in edged for part in sel.split(",")), edged
    assert not [sel for sel, body in rules if "fin-sum-main" in sel and ("border" in body or "box-shadow" in body)]


@pytest.mark.skipif(PW_ROOT is None, reason="node with playwright is not installed")
def test_qa_in_a_browser_the_revenue_card_is_unchosen_names_are_ink_and_the_debts_total_is_bold(serve, page_view):  # noqa: F811
    """QA 03.12 (minor), as Chromium draws them at 1280: the revenue card's edge is the other cards' (not a chosen tile's);
    a company's name is in its row's ink with a light underline, the link colour only when pointed at (as a.fin-name across
    the desk; a column of link-blue names before); the debts' total is no lighter than the lines it sums."""
    base, _log = serve(page_view)
    got = qa_visit(r"""
  await page.click('[data-fintab="summary"]');
  await page.waitForSelector(".fin-sum");
  out.steps[at] = await page.evaluate(() => {
    const cs = (el) => getComputedStyle(el), figs = document.querySelectorAll(".fin-sum-fig");
    return { main: [cs(figs[0]).borderTopColor, cs(figs[0]).boxShadow], other: cs(figs[1]).borderTopColor };
  });
  /* the names and the debts' total: on "תזרים" (16.12) */
  await page.click('[data-sum-sub="cash"]');
  await page.waitForSelector('[data-sum-sub="cash"][aria-selected="true"]');
  Object.assign(out.steps[at], await page.evaluate(() => {
    const cs = (el) => getComputedStyle(el), name = document.querySelector("[data-sum-co]");
    const row = document.querySelector("tr[data-sum-row] td.k-sum-money b");
    const total = document.querySelector('.fin-tw[data-list$="#sum-debts"] tfoot td.k-sum-money');
    return { name: cs(name).color, cell: cs(name.closest("td")).color, underline: cs(name).textDecorationLine,
      row: Number(cs(row).fontWeight), total: Number(cs(total.querySelector("b") || total).fontWeight) };
  }));
  await page.hover("[data-sum-co]");
  out.steps[at].pointed = await page.$eval("[data-sum-co]", (el) => getComputedStyle(el).color);
""", base, fake_sdk({}), sizes=((1280, 748),))
    assert got["errors"] == [], got["errors"]
    st = got["steps"]["1280x748"]
    assert st["main"] == [st["other"], "none"], st
    assert st["name"] == st["cell"] and "underline" in st["underline"] and st["pointed"] != st["name"], st
    assert st["total"] >= st["row"] >= 700, st


VOUCHER_LINE = r"""
  const line = (narrow) => page.evaluate((narrow) => {
    const p = document.querySelector(".fin-sum-fig .fin-sum-pair").closest("p");
    p.style.width = narrow ? narrow + "px" : "";
    const out = { width: p.getBoundingClientRect().width, pieces: [], dots: [], tops: [] };
    for (const el of p.querySelectorAll(".fin-sum-pair")) {
      el.style.width = "max-content";                       // the piece's own width, on one line
      const natural = el.getBoundingClientRect().width;
      el.style.width = "";
      const label = el.querySelector("bdi"), amount = el.querySelector("bdi.fin-nw");
      const lr = label.getClientRects(), ar = amount.getBoundingClientRect();
      out.pieces.push({ text: el.textContent, natural: natural,
                        lines: new Set(Array.from(lr).map((r) => Math.round(r.top)).concat([Math.round(ar.top)])).size,
                        same: Math.abs(lr[lr.length - 1].top - ar.top) < 3 });
      for (const r of el.getClientRects()) { out.tops.push(Math.round(r.top)); }
    }
    // each dot: on the line of the money before it, never the first thing on a line
    const walker = document.createTreeWalker(p, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const i = node.textContent.indexOf("·");
      if (i === -1) { continue; }
      const r = document.createRange();
      r.setStart(node, i);
      r.setEnd(node, i + 1);
      const piece = node.parentNode.closest(".fin-sum-pair");
      const amount = piece ? piece.querySelector("bdi.fin-nw").getBoundingClientRect() : null;
      out.dots.push(!!amount && Math.abs(r.getBoundingClientRect().top - amount.top) < 3);
    }
    out.lines = new Set(out.tops).size;
    p.style.width = "";
    return out;
  }, narrow);
  await page.click('[data-fintab="summary"]');
  await page.waitForSelector(".fin-sum");
  await page.click('[data-sum-sub="cash"]');
  await page.waitForSelector('[data-sum-sub="cash"][aria-selected="true"]');
  out.steps[at] = await line(0);
  out.steps[at + " narrow"] = await line(150);
"""


@pytest.mark.skipif(PW_ROOT is None, reason="node with playwright is not installed")
def test_qa_1612_each_voucher_part_keeps_its_money_on_its_line_and_its_dot_after_it(serve, page_view):  # noqa: F811
    """QA 16.12 (the desk check of 0351): under "עוד צפוי להיגבות", "שוברים שלא נכללו" broke between a part and its money -
    "שובר ללא סיווג" ended a line and its money began the next. Each part with its money is one piece now, the dot after it
    inside it: with every part that can be apart, at monday's two widths and at the check's own (90% on a display at 125%),
    the line wraps, never inside a piece that fits its card, never between a label and its money, never before a dot. A
    piece wider than its card (one at 1280 here, and several on a card of 150 px, so this holds whatever the fonts) breaks
    between its label's words only."""
    from app.desk import cohorts as ch

    v = copy.deepcopy(page_view)
    v["summary"]["vouchers"]["apart"] = [
        {"key": k, "label": ch.PARTS[k]["label"], "money": m}
        for k, m in (("submitted", "7950.42"), ("not_submitted", "781240.10"), ("settled", "1260.00"), ("no_status", "29870.77"))]
    base, _log = serve(v)
    for size, scale in (((1280, 748), 1), ((1400, 748), 1), ((1354, 748), 1.125)):
        got = qa_visit(VOUCHER_LINE, base, fake_sdk({}), sizes=(size,), scale=scale)
        assert got["errors"] == [], got["errors"]
        for at in ("%dx%d" % size, "%dx%d narrow" % size):
            st = got["steps"][at]
            assert len(st["pieces"]) == 4 and st["lines"] >= 2, (at, st)   # not vacuous: the line wraps here
            for piece in st["pieces"]:
                assert piece["same"], (at, scale, piece, st["width"])
                if piece["natural"] <= st["width"]:
                    assert piece["lines"] == 1, (at, scale, piece, st["width"])
            assert st["dots"] == [True, True, True], (at, scale, st)
        narrow = got["steps"]["%dx%d narrow" % size]
        assert any(piece["natural"] > narrow["width"] and piece["lines"] > 1 for piece in narrow["pieces"]), narrow


# ---- 14. the two sub-tabs and the billing forecast (16.12; Pini: the tab mixed the cash with the accounts) -------------
def sub_bar(html: str) -> list:
    """The sub-tab bar (16.12): (its key, its word, selected), in its order; it is a tab list named as the tab is."""
    bar = re.search(r'<div class="fin-seg fin-sum-subs" role="tablist" aria-label="[^"]+">(.*?)</div>', html, re.S)
    return [(k, text_of(t), on == "true") for on, k, t in re.findall(
        r'<button type="button" class="fin-btn(?: on)?" role="tab" aria-selected="(true|false)" data-sum-sub="([a-z]+)">(.*?)</button>',
        bar.group(1), re.S)]


def panel_of(html: str) -> tuple:
    """The selected sub-tab's panel: (its label, what it holds)."""
    m = re.search(r'<div role="tabpanel" aria-label="([^"]*)">', html)
    return unescape(m.group(1)), html[m.end():]


ACCOUNTING_MARKS = ('#sum-months"', "#sum-billing", "#sum-issued", "data-sum-rev-month")   # in the order they are drawn
CASH_MARKS = ("#sum-forecast", "data-sum-box=", "#sum-debts", "#sum-months-debts")


def test_the_two_sub_tabs_are_a_tab_list_and_each_draws_only_its_own_parts(page_view):
    s = part_of(page_view)
    w = s["words"]
    accounting, cash, unknown = render(subs() + [case(sub="weekly")], page_view)
    assert sub_bar(accounting) == [("accounting", w["sub_accounting"], True), ("cash", w["sub_cash"], False)]
    assert sub_bar(cash) == [("accounting", w["sub_accounting"], False), ("cash", w["sub_cash"], True)]
    # a sub-tab the page does not know (a state an older page kept) is the first, "חשבונאי"
    assert sub_bar(unknown) == sub_bar(accounting) and tab_body(unknown) == tab_body(accounting)
    label, acc = panel_of(accounting)
    assert label == w["sub_accounting"]
    assert [m for m in ACCOUNTING_MARKS if m in acc] == list(ACCOUNTING_MARKS)
    assert [m for m in CASH_MARKS if m in acc] == []
    label, cs = panel_of(cash)
    assert label == w["sub_cash"]
    assert [m for m in CASH_MARKS if m in cs] == list(CASH_MARKS)
    assert [m for m in ACCOUNTING_MARKS if m in cs] == []
    # the company and the month cut are both sub-tabs': drawn above the panel, the same in each
    for html in (accounting, cash):
        top = tab_body(html)[:tab_body(html).index('role="tabpanel"')]
        assert 'data-sum-company="1"' in top and 'data-sum-mfrom="1"' in top


def bill_text(cell: dict) -> str:
    """A cell of the billing forecast as the page's sumBillCell draws it: its money when it holds any charge with an amount,
    how many have none under it, else "-"."""
    m = money2(cell["money"]) if D(cell["money"]) or cell["count"] else ""
    n = "%d %s" % (cell["no_amount"], "ללא סכום") if cell["no_amount"] else ""
    return " ".join(x for x in (m, n) if x) or "-"


def test_the_billing_forecast_lists_its_companies_by_their_money_and_opens_each_charge_in_its_column(page_view):
    s = part_of(page_view)
    w, bill = s["words"], s["bill"]
    cols = [k["key"] for k in bill["columns"]]
    listed = [c for c in s["customers"] if c["bill"]["lines"]]
    assert len(listed) >= 3 and len({D(c["to_be"]) for c in listed}) == len(listed)   # an order the money alone decides
    order = [c["key"] for c in sorted(listed, key=lambda c: -D(c["to_be"]))]
    shut, opened = render([case(sub="accounting"), case(sub="accounting", bopen={k: True for k in order})], page_view)
    tbl = table(shut, "billing")
    assert [text_of(h) for h in re.findall(r"<th[^>]*>(.*?)</th>", tbl)] == (
        ["", w["col_company"]] + [k["label"] for k in bill["columns"]] + [w["total"]])
    # the months already past: its head and its money red, its column the first
    assert cols[0] == "past" and tbl.count("fin-sum-billpast") == 1 and 'fin-sum-billpast">%s</th>' % w["bill_past"] in tbl
    rows = bill_rows(tbl)
    assert [k for k, _ in rows] == order
    for k, cs in rows:
        c = cust(s, k)
        assert cs[2:] == [bill_text(c["bill"]["cells"][x]) for x in cols] + [
            bill_text({"money": c["to_be"], "count": c["to_be_count"], "no_amount": c["bill"]["no_amount"]})], k
        assert 'data-sum-bill="%s" tabindex="0" aria-expanded="false"' % k in tbl
    assert foot(tbl)[2:] == [bill_text(bill["cells"][x]) for x in cols] + [
        bill_text({"money": bill["money"], "count": bill["count"], "no_amount": bill["no_amount"]})]
    assert invoice_rows(tbl) == []
    past = next(c for c in listed if c["bill"]["cells"]["past"]["count"])
    assert re.search(r'data-sum-bill="%s".*?<td class="k-sum-bill n"><span class="fin-badtext"><bdi class="fin-nw">%s</bdi></span>' % (
        past["key"], re.escape(money2(past["bill"]["cells"]["past"]["money"]))), tbl, re.S)
    # opened: each company's charges under it, in the server's order, each its own amount in its own column alone, its
    # "מצב חיוב" (the server's closed word) and its month and demand day beside the company's name
    tbl = table(opened, "billing")
    drawn = invoice_rows(tbl)
    assert [(i, k) for i, k, _ in drawn] == [(x["id"], c["key"]) for c in (cust(s, k) for k in order) for x in c["bill"]["lines"]]
    no_amount = 0
    for i, k, lc in drawn:
        x = next(y for y in cust(s, k)["bill"]["lines"] if y["id"] == i)
        amount = w["no_amount"] if x["money"] is None else money2(x["money"])
        no_amount += x["money"] is None
        at = cols.index(x["col"])
        assert lc[0] == "" and lc[1] == " ".join(p for p in (x["name"], x["billing"], x["month_label"]) if p) + (
            " · " + "%s.%s.%s" % (x["demand"][8:], x["demand"][5:7], x["demand"][2:4]) if x["demand"] else ""), (k, i)
        assert lc[2:] == ["" if j != at else amount for j in range(len(cols))] + [amount], (k, i)
        assert ('data-sum-inv="%s" data-sum-of="%s" tabindex="0" title="%s"' % (i, k, "פתיחת החברה בלשונית הלקוחות העסקיים")) in tbl
    assert no_amount == bill["no_amount"] >= 1 and {x["billing"] for c in listed for x in c["bill"]["lines"]} >= {
        "בספירת תלמידים", "ממתין לסכום", "מאושר לחיוב", "לאישור הנהלת חשבונות"}


def test_the_billing_forecast_says_when_nothing_is_to_be_billed_and_what_no_cell_holds():
    """Nothing to bill: its own sentence, for all and for a company chosen. And a charge not billed yet in "חריג, לבדיקה"
    with an amount is in no cell: the server's sentence says so under the table, for all and under its company."""
    from tests.desk_fixtures import b2

    reading = summary_reading()
    rows = reading["b2b_charge"]["rows"]
    not_billed = {"15", "16", "17", "18", "19", "22"}
    odd = b2(40, billing="31", amount="450", account="A3", due="2026-11-20", invoice="")     # a label the desk does not know
    reading["b2b_charge"]["rows"] = [r for r in rows if r["id"] not in not_billed] + [odd]
    reading["b2b_charge"]["items_count"] = len(reading["b2b_charge"]["rows"])
    v = summary_view(reading, issued=False, revenue=False)
    s = part_of(v)
    w = s["words"]
    assert s["bill"]["count"] == s["bill"]["no_amount"] == 0 and len(s["bill"]["said"]) == 1
    a3 = cust(s, "A3")
    assert a3["bill"]["lines"] == [] and a3["bill"]["said"] == s["bill"]["said"]
    every, a3_html, a1_html = render([case(sub="accounting"), case(sub="accounting", company="A3"),
                                      case(sub="accounting", company="A1")], v)
    for html, sentence, said in ((every, w["bill_empty"], s["bill"]["said"]), (a3_html, w["bill_empty_company"], a3["bill"]["said"]),
                                 (a1_html, w["bill_empty_company"], cust(s, "A1")["bill"]["said"])):
        body = tab_body(html)
        head = body.index("<h2>%s</h2>" % w["bill"])
        part = body[head:body.index("</div></div>", body.index('class="fin-empty"', head)) + 12]
        assert "#sum-billing" not in body and '<div class="fin-empty"><p>%s</p></div>' % sentence in part
        assert [unescape(x) for x in re.findall(r'<p class="fin-sum-said">(.*?)</p>', body[head:])][:len(said)] == said
    assert a3["bill"]["said"] and not cust(s, "A1")["bill"]["said"]


def test_a_search_on_the_accounts_marks_the_companies_it_finds_in_the_billing_forecast_and_counts_them(page_view):
    s = part_of(page_view)
    w = s["words"]
    found, = render([case(sub="accounting", query="a3")], page_view)
    tbl = table(found, "billing")
    assert tbl.count('<mark class="fin-mark">A3</mark>') == 1 and tbl.count("fin-mark") == 1
    assert 'data-sum-bill="A3" tabindex="0" aria-expanded="false"' in tbl          # marked, never opened by the search
    assert foot(tbl)[-1] == bill_text({"money": s["bill"]["money"], "count": s["bill"]["count"],
                                       "no_amount": s["bill"]["no_amount"]})       # no number changes
    # the usage event counts the companies it found there; on "תזרים", the invoices it found
    named = [c for c in s["customers"] if "לקוח" in c["name"]]
    billed, invoiced = sum(1 for c in named if c["bill"]["lines"]), sum(c["count"] for c in named)
    assert billed >= 2 and invoiced > billed
    for sub, n in (("accounting", billed), ("cash", invoiced)):
        got = drive(answer(page_view), [{"click": [{"fintab": "summary"}]}, {"click": [{"sumSub": sub}]},
                                        {"type": "לקוח", "wait": 400}, {"hide": True}], useSearchMs=60)
        ev, = [e for b in got["usage"] for e in b["body"]["events"] if e["k"] == "search"]
        assert (ev["tab"], ev["st"], ev["d"]["results"], ev["d"]["unfiltered"]) == ("summary", sub, n, n), sub
    assert w["bill"] in found


# ---- 15. the hostile review of 16.12: each confirmed finding with its test -------------------------------------------------
def billfound(html: str) -> str | None:
    """The search's line in the billing forecast's head, or None."""
    m = re.search(r'<div class="fin-subtle fin-sum-billfound" role="status">(.*?)</div>', html, re.S)
    return m.group(1) if m else None


def test_review_1612_a_search_on_accounting_says_what_it_marks_there_and_what_it_finds_in_cash(page_view):
    """Finding 2: "חשבונאי" is where the tab opens, and a search for an invoice there marked nothing and said nothing - its
    invoices are in "תזרים". The billing forecast's head says how many companies the search marks in its table, how many
    invoices it finds in "תזרים" with a button to them, and that no number changes; no search, no line."""
    s = part_of(page_view)
    w = s["words"]
    by_ref, by_name, nothing, plain = render([case(sub="accounting", query="509"), case(sub="accounting", query="a3"),
                                              case(sub="accounting", query="zz"), case(sub="accounting")], page_view)
    go = 'מעבר ל"%s"' % w["sub_cash"]
    assert text_of(billfound(by_ref)) == 'אין חברה שמתאימה לחיפוש בטבלה הזו. ב"%s": חשבונית אחת מתאימה. %s %s' % (
        w["sub_cash"], "הסכומים לא משתנים בחיפוש.", go)
    assert '<button type="button" class="fin-linkbtn" data-sum-sub="cash" data-sum-go="found">' in billfound(by_ref)
    a3 = cust(s, "A3")
    assert a3["bill"]["lines"] and len(a3["invoices"]) == 1
    assert text_of(billfound(by_name)) == 'חברה אחת מתאימה לחיפוש בטבלה הזו. ב"%s": חשבונית אחת מתאימה. %s %s' % (
        w["sub_cash"], "הסכומים לא משתנים בחיפוש.", go)
    assert text_of(billfound(nothing)) == "אין חברה שמתאימה לחיפוש בטבלה הזו. הסכומים לא משתנים בחיפוש."
    assert "data-sum-sub" not in billfound(nothing) and billfound(plain) is None
    # its button is "תזרים": the invoice it found is marked there, its company opened, and no total changed
    got = drive(answer(page_view), [{"show": case(sub="accounting")}, {"type": "509"}, {"click": [{"sumSub": "cash"}]}],
                useSearchMs=60)
    there = got["steps"][-1]["html"]
    assert '<button type="button" class="fin-btn on" role="tab" aria-selected="true" data-sum-sub="cash">' in there
    assert '<mark class="fin-mark"><bdi dir="ltr">509</bdi></mark>' in there
    assert 'data-sum-row="A5" tabindex="0" aria-expanded="true"' in there and billfound(there) is None
    assert foot(table(there, "debts"))[4] == money2(s["debts"]["money"])


def test_review_1612_each_line_of_the_billing_forecast_names_its_charge_and_keeps_a_date_in_it_whole(page_view):
    """The lines of one company in one column read alike (the same state, the same month): each names its charge, as the
    companies' tab does - a date in its name one piece in right-to-left text - on a line of its own above its state."""
    v = copy.deepcopy(page_view)
    s = v["summary"]
    lines = [x for c in s["customers"] for x in c["bill"]["lines"]]
    lines[0]["name"], lines[1]["name"] = "קורס א · 2026-12", ""
    html, = render([case(sub="accounting", bopen={c["key"]: True for c in s["customers"]})], v)
    tbl = table(html, "billing")
    first = tbl[tbl.index('data-sum-inv="%s"' % lines[0]["id"]):]
    first = first[:first.index("</tr>")]
    assert '<span class="fin-sum-billname">קורס א · <bdi class="fin-nw">2026-12</bdi></span><span class="fin-chip">' in first
    second = tbl[tbl.index('data-sum-inv="%s"' % lines[1]["id"]):]
    assert "fin-sum-billname" not in second[:second.index("</tr>")]          # a charge with no name: none drawn
    assert tbl.count('<span class="fin-sum-billname">') == len(lines) - 1


def test_review_1612_the_page_writes_its_no_break_spaces_as_escapes_never_as_the_character():
    """Finding 12: two "\\u00a0" of the voucher parts became the character itself in an edit - the same to a browser, but
    invisible in a diff and to every search of the code for them. The page writes each as its escape."""
    assert "\u00a0" not in PAGE.read_text(encoding="utf-8")
    assert "\u00a0" not in (PAGE.parent / "finance.css").read_text(encoding="utf-8")


@pytest.mark.skipif(PW_ROOT is None, reason="node with playwright is not installed")
def test_review_1612_in_a_browser_the_search_lines_button_opens_cash_with_the_invoice_marked(serve, page_view):  # noqa: F811
    base, _log = serve(page_view)
    got = qa_visit(r"""
  await page.click('[data-fintab="summary"]');
  await page.waitForSelector(".fin-sum");
  await page.click('[data-sum-sub="accounting"]');
  await page.waitForSelector('[data-sum-sub="accounting"][aria-selected="true"]');
  await page.fill("#fin-q", "509");
  await page.waitForSelector(".fin-sum-billfound button");
  const line = await page.$eval(".fin-sum-billfound", (el) => el.innerText);
  const box = await page.$eval(".fin-sum-billfound button", (el) => { const r = el.getBoundingClientRect();
    return { w: r.width, inside: r.left >= 0 && r.right <= innerWidth }; });
  await page.click(".fin-sum-billfound button");
  await page.waitForSelector('[data-sum-sub="cash"][aria-selected="true"]');
  // the desk check of 16.12: the screen stayed on the table above, and the invoice was found only by scrolling
  const seen = await page.$eval("tr.fin-subrow-found", (el) => { const r = el.getBoundingClientRect();
    return { top: Math.round(r.top), bottom: Math.round(r.bottom), h: innerHeight, inside: r.top >= 0 && r.bottom <= innerHeight }; });
  out.steps[at] = { line: line, box: box, seen: seen,
    marked: await page.$$eval('tr[data-sum-row="A5"][aria-expanded="true"] ~ tr mark.fin-mark', (els) => els.map((e) => e.innerText)),
    query: await page.$eval("#fin-q", (el) => el.value), found: await page.$$eval(".fin-sum-billfound", (els) => els.length) };
""", base, fake_sdk({}), sizes=((1280, 748), (1400, 748)))
    assert got["errors"] == [], got["errors"]
    for size in ("1280x748", "1400x748"):
        st = got["steps"][size]
        assert st["line"].startswith("אין חברה שמתאימה לחיפוש בטבלה הזו.") and st["line"].endswith('מעבר ל"תזרים"'), (size, st)
        assert st["box"]["inside"] is True and st["box"]["w"] > 0, (size, st)
        assert "509" in st["marked"] and st["query"] == "509" and st["found"] == 0, (size, st)
        # the invoice it found is brought into view, not left below the tables above it
        assert st["seen"]["inside"] is True, (size, st["seen"])


@pytest.mark.skipif(PW_ROOT is None, reason="node with playwright is not installed")
def test_desk_check_1612_the_button_brings_the_invoice_into_view_in_the_list_of_all_invoices_too(serve, page_view):  # noqa: F811
    """The desk check of 16.12 ran on "כל החשבוניות הפתוחות": the button kept that list (the person's choice), marked the
    invoice in it, and left the screen on the table above, so the invoice was found only by scrolling. In that list the
    marked row is the invoice itself, and it is brought into view as it is in a company's invoices."""
    base, _log = serve(page_view)
    got = qa_visit(r"""
  await page.click('[data-fintab="summary"]');
  await page.waitForSelector(".fin-sum");
  await page.click('[data-sum-sub="cash"]');
  await page.waitForSelector('[data-sum-sub="cash"][aria-selected="true"]');
  await page.click('[data-sum-view="all_invoices"]');
  await page.waitForSelector('[data-sum-view="all_invoices"].on');
  await page.click('[data-sum-sub="accounting"]');
  await page.waitForSelector('[data-sum-sub="accounting"][aria-selected="true"]');
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.fill("#fin-q", "509");
  await page.waitForSelector(".fin-sum-billfound button");
  await page.click(".fin-sum-billfound button");
  await page.waitForSelector('[data-sum-sub="cash"][aria-selected="true"]');
  const seen = await page.$eval("tr.fin-subrow-found", (el) => { const r = el.getBoundingClientRect();
    return { inside: r.top >= 0 && r.bottom <= innerHeight, all: !el.classList.contains("fin-subrow"),
             text: el.innerText.indexOf("509") !== -1 }; });
  out.steps[at] = { seen: seen, view: await page.$$eval('[data-sum-view="all_invoices"].on', (els) => els.length) };
""", base, fake_sdk({}), sizes=((1280, 748), (1400, 748)))
    assert got["errors"] == [], got["errors"]
    for size in ("1280x748", "1400x748"):
        st = got["steps"][size]
        # the list stays the person's choice, and the marked row in it is the invoice, in view
        assert st["view"] == 1 and st["seen"]["all"] is True and st["seen"]["text"] is True, (size, st)
        assert st["seen"]["inside"] is True, (size, st)


# ---- 16. whom the desk opens on the summary, and the phone (16.12; Nadav: "פיני פותח את זה בטלפון ... וגם ... שהוא
#          יפתח את הפיננסים זה ייפתח בסיכום אוטומטית") -----------------------------------------------------------------
STARTS = {"id": "98218521", "view_only": False, "guest": False, "claims": [], "start": "summary"}
BOARD_SC, BOARD_B2 = "5093448677", "5097721228"


def on_tab(html: str) -> list:
    return [g for on, g, _t in tabs_of(html) if on]


def test_1612_whom_the_server_names_opens_on_the_summary_from_either_board_and_anyone_else_on_the_boards_own_tab(page_view):
    for board, own in ((BOARD_SC, "b2c"), (BOARD_B2, "b2b"), ("", "b2c")):
        first = drive(answer(page_view, user=STARTS), board=board)["first"]
        assert on_tab(first) == ["summary"] and 'aria-selected="true" data-sum-sub="accounting"' in first, board
        assert on_tab(drive(answer(page_view, user=dict(STARTS, start=None)), board=board)["first"]) == [own], board
    # not offered to them - a member of one charge board, or the part cut on its way: the board's own tab, as anyone's
    assert on_tab(drive(answer(summary_view(b2c=True, b2b=False), user=STARTS), board=BOARD_SC)["first"]) == ["b2c"]
    cut = copy.deepcopy(page_view)
    cut["summary"] = None
    assert on_tab(drive(answer(cut, user=STARTS), board=BOARD_B2)["first"]) == ["b2b"]
    # an answer of a server before 16.12 says no `start`: the board's own tab
    old = {k: v for k, v in STARTS.items() if k != "start"}
    assert on_tab(drive(answer(page_view, user=old), board=BOARD_B2)["first"]) == ["b2b"]


def test_1612_a_tab_chosen_after_opening_on_the_summary_stays_chosen_when_a_newer_reading_lands(page_view):
    later = answer(page_view, user=STARTS, taken_at="2026-11-24T08:00:30+00:00")
    got = drive(answer(page_view, user=STARTS), [{"click": [{"fintab": "b2b"}]}, {"back": [60_000]}],
                answers={"GET /api/desk": [{"body": answer(page_view, user=STARTS)}], "POST /api/desk/refresh": [{"body": later}]},
                clock=True, board=BOARD_SC)
    assert "POST /api/desk/refresh" in got["calls"]
    assert on_tab(got["first"]) == ["summary"] and on_tab(got["steps"][0]["html"]) == ["b2b"]
    assert on_tab(got["steps"][1]["html"]) == ["b2b"]


# On a phone, every part of the tab inside the desk's width and nothing of the page past the screen; the desk's margins 8px
# a side; the two sub-tabs halves of one line and each list its own line; and each table either fits its frame or scrolls
# sideways under its row's name - the name (after its chevron) stays at the frame's side, opaque, and the side with more
# columns fades until the last column is in view. A second header row never sticks (its first cell is money)
PHONE = r"""
  const phone = () => page.evaluate(async () => {
    const de = document.documentElement, wrap = document.querySelector(".fin-wrap").getBoundingClientRect();
    const out = { page: de.scrollWidth - de.clientWidth, over: [], tables: [] };
    for (const el of document.querySelectorAll(".fin-sum-fig, .fin-sum-box, .fin-sum-card, .fin-sum-top, .fin-listhead, .fin-panel")) {
      const r = el.getBoundingClientRect();
      if (r.left < wrap.left - 1 || r.right > wrap.right + 1 || el.scrollWidth > el.clientWidth + 1) { out.over.push(el.className); }
    }
    const panel = document.querySelector(".fin-sum .fin-panel").getBoundingClientRect();
    out.margins = [Math.round(panel.left), Math.round(de.clientWidth - panel.right)];
    const subs = [...document.querySelectorAll(".fin-sum-subs .fin-btn")].map((b) => b.getBoundingClientRect());
    const top = document.querySelector(".fin-sum-top").getBoundingClientRect();
    out.subs = { tops: subs.map((r) => Math.round(r.top)), widths: subs.map((r) => Math.round(r.width)),
      span: Math.round(subs[0].right - subs[subs.length - 1].left), top: Math.round(top.width) };
    out.selects = [...document.querySelectorAll(".fin-sum-top .fin-select")].map((s) => { const r = s.getBoundingClientRect();
      return [Math.round(r.left), Math.round(r.right), Math.round(r.top)]; });
    for (const tw of document.querySelectorAll(".fin-sum .fin-tw")) {
      const t = tw.querySelector("table"), key = (tw.dataset.list || "").split("#")[1] || "";
      const row = { key, x: tw.classList.contains("fin-tw-x"), fits: t.getBoundingClientRect().width <= tw.clientWidth + 1 };
      if (row.x) {
        const name = t.querySelector("tbody tr > :first-child:not(.k-more), tbody tr > .k-more:first-child + *");
        const head = t.tHead.rows[0].querySelector(":scope > :first-child:not(.k-more), :scope > .k-more:first-child + *");
        const fr = tw.getBoundingClientRect();
        const at = () => [Math.round(fr.right - name.getBoundingClientRect().right), Math.round(fr.right - head.getBoundingClientRect().right)];
        row.start = { at: at(), more: tw.classList.contains("fin-tw-more") };
        tw.scrollLeft = -(tw.scrollWidth); tw.dispatchEvent(new Event("scroll"));
        await new Promise((r) => setTimeout(r, 30));
        row.end = { at: at(), more: tw.classList.contains("fin-tw-more"), scrolled: Math.round(-tw.scrollLeft) };
        row.ground = getComputedStyle(name).backgroundColor;
        const second = t.tHead.rows[1];
        row.second = second ? getComputedStyle(second.cells[0]).position : "";
        tw.scrollLeft = 0; tw.dispatchEvent(new Event("scroll"));
      }
      out.tables.push(row);
    }
    return out;
  });
"""


@pytest.mark.skipif(PW_ROOT is None, reason="node with playwright is not installed")
def test_1612_in_a_browser_on_a_phone_the_desk_opens_on_the_summary_and_every_table_keeps_its_names_in_view(serve, page_view):  # noqa: F811
    base, _log = serve(page_view, opened={"user": STARTS})
    got = qa_visit(PHONE + r"""
  await page.waitForSelector(".fin-sum");
  out.steps[at] = { first: await page.$eval(".fin-tab.on", (el) => el.dataset.fintab), accounting: await phone() };
  await page.click('[data-sum-sub="cash"]');
  await page.waitForSelector('[data-sum-sub="cash"][aria-selected="true"]');
  out.steps[at].cash = await phone();
  /* a company's line opened: its invoices under it scroll with it, the names still in view */
  await page.click('tr[data-sum-row="A1"] td.k-sum-count');
  await page.waitForSelector('tr[data-sum-row="A1"][aria-expanded="true"]');
  out.steps[at].opened = await phone();
  /* a list of the two tabs scrolls sideways unmasked: a row's floating box inside its frame floats out of it */
  await page.click('[data-fintab="b2b"]');
  await page.waitForSelector('.fin-tab.on[data-fintab="b2b"]');
  out.steps[at].list = await page.$eval(".fin-tw", (tw) => { const s = getComputedStyle(tw);
    return [tw.classList.contains("fin-tw-x"), tw.classList.contains("fin-tw-more"), s.maskImage || s.webkitMaskImage || "none"]; });
""", base, fake_sdk({}), sizes=((360, 780), (390, 844), (430, 932)), phone=True)
    assert got["errors"] == [], got["errors"]
    for size in ("360x780", "390x844", "430x932"):
        st = got["steps"][size]
        assert st["first"] == "summary", size
        wide = set()
        for name in ("accounting", "cash", "opened"):
            x = st[name]
            assert x["page"] <= 0 and not x["over"], (size, name, x)
            assert x["margins"] == [8, 8], (size, name, x["margins"])
            subs = x["subs"]
            assert len(set(subs["tops"])) == 1 and max(subs["widths"]) - min(subs["widths"]) <= 1 and subs["span"] >= subs["top"] - 1, (size, subs)
            assert len({s[2] for s in x["selects"]}) == len(x["selects"]) and len({(s[0], s[1]) for s in x["selects"]}) == 1, (size, x["selects"])
            for t in x["tables"]:
                assert t["x"] != t["fits"], (size, name, t)
                if not t["x"]:
                    continue
                wide.add(t["key"])
                # the name at the frame's side before and after the scroll to the far end (after its chevron: 26px)
                assert t["start"]["at"] == t["end"]["at"] and t["start"]["at"][0] in (0, 26) and t["end"]["scrolled"] > 0, (size, name, t)
                assert t["start"]["at"][0] == t["start"]["at"][1], (size, name, t)
                assert t["start"]["more"] is True and t["end"]["more"] is False, (size, name, t)
                assert t["ground"] not in ("rgba(0, 0, 0, 0)", "transparent"), (size, name, t)
                assert t["second"] in ("", "static"), (size, name, t)
        assert st["list"] == [True, True, "none"], (size, st["list"])
        # the forecasts are wider than any phone; the months' revenue fits from 390 on
        assert {"sum-billing", "sum-forecast"} <= wide, (size, wide)
        if size != "360x780":
            assert "sum-months" not in wide, (size, wide)


# ---- 17. the terms under the name on a phone (17.12) -----------------------------------------------------------------------

# the screen of 17.12 (Nadav's phone, as Pini's): "חוב פתוח" stood cut at the frame's edge in "חובות לפי לקוח", behind the
# column of terms. On a phone the terms go under the name in both lists of debts and their column leaves; above it, as before.
DEBTS = r"""
  const debts = () => page.evaluate(() => {
    const tw = document.querySelector('.fin-tw[data-list$="#sum-debts"], .fin-tw[data-list$="#sum-invoices"]');
    const fr = tw.getBoundingClientRect(), shown = (el) => el && getComputedStyle(el).display !== "none";
    const t = tw.querySelector("table"), money = t.querySelector("tbody td.k-sum-money, tbody td.k-sum-open");
    const m = money.getBoundingClientRect(), name = t.querySelector("tbody td.k-sum-company");
    return { key: tw.dataset.list.split("#")[1], scroll: tw.scrollLeft,
      money_in: m.left >= fr.left - 1 && m.right <= fr.right + 1,
      column: [...t.querySelectorAll(".k-sum-terms")].some(shown),
      under: [...t.querySelectorAll(".k-sum-terms-under")].map((el) => shown(el)),
      under_text: name.querySelector(".k-sum-terms-under") ? name.querySelector(".k-sum-terms-under").textContent : null };
  });
"""


def _debts_visit(base, sizes, phone):
    return qa_visit(DEBTS + r"""
  await page.waitForSelector(".fin-sum");
  await page.click('[data-sum-sub="cash"]');
  await page.waitForSelector('[data-sum-sub="cash"][aria-selected="true"]');
  out.steps[at] = { by: await debts() };
  await page.click('[data-sum-view="all_invoices"]');
  await page.waitForSelector('.fin-tw[data-list$="#sum-invoices"]');
  out.steps[at].all = await debts();
""", base, fake_sdk({}), sizes=sizes, phone=phone)


@pytest.mark.skipif(PW_ROOT is None, reason="node with playwright is not installed")
def test_1712_on_a_phone_the_open_debt_is_in_view_without_a_scroll_its_terms_under_the_name(serve, page_view):  # noqa: F811
    base, _log = serve(page_view, opened={"user": STARTS})
    got = _debts_visit(base, ((360, 780), (390, 844), (430, 932)), True)
    assert got["errors"] == [], got["errors"]
    for size, st in got["steps"].items():
        by, every = st["by"], st["all"]
        assert by["key"] == "sum-debts" and every["key"] == "sum-invoices", (size, st)
        # "חובות לפי לקוח": the open debt of the first line whole in the frame as it opens
        assert by["scroll"] == 0 and by["money_in"] is True, (size, by)
        for x in (by, every):
            assert x["column"] is False and x["under"] and all(x["under"]), (size, x)
            assert x["under_text"], (size, x)


@pytest.mark.skipif(PW_ROOT is None, reason="node with playwright is not installed")
def test_1712_above_a_phone_the_terms_keep_their_column_and_nothing_is_said_twice(serve, page_view):  # noqa: F811
    base, _log = serve(page_view, opened={"user": STARTS})
    got = _debts_visit(base, ((1280, 900), (1434, 900)), False)
    assert got["errors"] == [], got["errors"]
    for size, st in got["steps"].items():
        for x in (st["by"], st["all"]):
            assert x["column"] is True and x["under"] and not any(x["under"]), (size, x)


def test_1712_the_terms_under_the_name_are_the_terms_of_their_line():
    """The line under a name says what the column beside it says: a company's terms on its line, an invoice's own on its,
    in both lists of debts - so a phone, which draws the line and not the column, reads the same terms."""
    opened = {c["key"]: True for c in summary_view()["summary"]["customers"]}
    by, every = render([case(open_=opened), case(view="all_invoices")])
    rows = re.findall(r'<tr class="[^"]*(?:fin-rowbtn|fin-sum-inv)[^"]*"[^>]*>.*?</tr>',
                      table(by, "debts") + table(every, "invoices"), re.S)
    assert len(rows) > 3, "no lines drawn"
    assert any('data-sum-row=' in r for r in rows) and any('data-sum-inv=' in r for r in rows), "a company's line and an invoice's"
    for row in rows:
        under = re.search(r'k-sum-terms-under">(.*?)</span></td>', row, re.S)
        column = re.search(r'<td class="k-sum-terms">(.*?)</td>', row, re.S)
        assert under and column and under.group(1) == column.group(1), row[:300]


# ---- 18. the order of "חשבונאי" (17.12; Nadav: "בסיכום-חשבונאי שים הכנסות לפי חודש מעל צפי חיובים לפי חודש") ----------------

def test_1712_on_accounting_the_revenue_by_month_stands_above_the_billing_forecast(page_view):
    """The months' revenue first, the charges still to be billed under it, then what the books issued and the month's
    report - for all companies, for one, and in a month cut alike."""
    s = part_of(page_view)
    one = next(c["key"] for c in s["customers"] if c["bill"]["lines"])
    for html in render([case(sub="accounting"), case(sub="accounting", company=one)], page_view):
        _label, acc = panel_of(html)
        at = [acc.index(m) for m in ACCOUNTING_MARKS if m in acc]
        assert '#sum-months"' in acc and "#sum-billing" in acc and at == sorted(at), at
