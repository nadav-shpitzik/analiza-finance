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


def case(company="", first="", last="", view="by_customer", open_=None, query="", legend=False) -> dict:
    return {"tab": "summary", "query": query, "legend": legend,
            "sum": {"company": company, "from": first, "to": last, "view": view, "open": open_ or {}}}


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
    cards = re.findall(r'<div class="fin-sum-fig[^"]*"><dl>(.*?)</dl>', html, re.S)
    return [[(text_of(dt), text_of(dd)) for dt, dd in re.findall(r"<dt>(.*?)</dt><dd[^>]*>(.*?)</dd>", c, re.S)] for c in cards]


def boxes(html: str) -> list:
    return [(k, l, text_of(m), c) for k, l, m, c in re.findall(
        r'data-sum-box="([a-z0-9_]+)"><span class="l">([^<]*)</span><span class="m">(.*?)</span><span class="c">([^<]*)</span>', html)]


def table(html: str, which: str) -> str:
    """One of the tab's tables, by its frame's key: "debts" (by company), "invoices" (every invoice) or "months"."""
    at = html.index('#sum-%s">' % which)
    return html[at:html.index("</table>", at)]


def cells(row: str) -> list:
    return [text_of(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]


def company_rows(tbl: str) -> list:
    return [(k, cells(r)) for k, r in re.findall(r'<tr class="fin-rowbtn[^"]*" data-sum-row="([^"]+)"[^>]*>(.*?)</tr>', tbl, re.S)]


def invoice_rows(tbl: str) -> list:
    return [(i, k, cells(r)) for i, k, r in re.findall(
        r'<tr class="[^"]*fin-sum-inv[^"]*" data-sum-inv="([^"]+)" data-sum-of="([^"]+)"[^>]*>(.*?)</tr>', tbl, re.S)]


def foot(tbl: str) -> list:
    return cells(tbl[tbl.index("<tfoot>"):tbl.index("</tfoot>")])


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
def test_the_three_figures_and_their_lines_are_the_servers_numbers(page_view):
    s = part_of(page_view)
    w, r, d, e, v = s["words"], s["revenue"], s["debts"], s["expected"], s["vouchers"]
    html, = render([case()], page_view)
    assert figures(html) == [
        [(w["revenue"], money(r["total"])), (w["revenue_b2b"], money(r["b2b"])), (w["revenue_students"], money(r["students"])),
         (w["revenue_month"], money(r["month"]))],
        [(w["debts"], money(d["money"])), (w["debts_late"], money(d["late"]))],
        [(w["expected"], money(e["money"])), (w["debts"], money(d["money"])), (w["to_be"], money(s["to_be"]["money"])),
         (w["vouchers"], money(v["money"]))]]
    assert w["revenue"] == "הכנסות 2026" and 'fin-sum-fig fin-sum-main"' in html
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
    assert figs[1][-1] == (s["words"]["amount_with_vat"], "2")
    assert figs[2][-1] == (s["words"]["vouchers"], "-")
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
    html, = render([case(company="A1")], page_view)
    now = next(m for m in a1["months"] if m["now"])
    assert figures(html) == [[(w["revenue"], money(a1["revenue"])), (w["revenue_month"], money(now["b2b"]))],
                             [(w["debts"], money(a1["money"])), (w["debts_late"], money(a1["late"]))],
                             [(w["expected"], money(a1["expected"])), (w["debts"], money(a1["money"])), (w["to_be"], money(a1["to_be"]))]]
    assert boxes(html) == [(b["key"], b["label"], money(a1["buckets"][b["key"]]["money"]),
                            "חשבונית אחת" if a1["buckets"][b["key"]]["count"] == 1 else "%d חשבוניות" % a1["buckets"][b["key"]]["count"])
                           for b in s["buckets"]]
    # its own line opens by itself, and only it is listed
    assert [k for k, _ in company_rows(table(html, "debts"))] == ["A1"] and 'data-sum-row="A1" tabindex="0" aria-expanded="true"' in html
    assert len(invoice_rows(table(html, "debts"))) == a1["count"]
    # its months: no students' column, its own total, its own lines apart and its own "עוד יידרש"
    months = table(html, "months")
    assert [text_of(h) for h in re.findall(r"<th[^>]*>(.*?)</th>", months)] == [w["col_month_table"], w["col_b2b"], w["col_open_month"],
                                                                                w["col_open_late"]]
    assert foot(months) == [w["year_total"], or_dash(a1["months_total"]["b2b"]), or_dash(a1["months_total"]["open"]),
                            or_dash(a1["months_total"]["late"])]
    body = tab_body(html)
    assert "fin-sum-small" not in body and "fin-sum-notes" not in body and w["col_students"] not in months
    assert 'option value="A1" selected' in html
    tobe = text_of(body[body.index('<p class="fin-sum-tobe">'):].split("</p>")[0])
    assert tobe.endswith("%s %s" % (w["total"], money2(a1["to_be"])))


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
def test_the_months_are_the_servers_with_the_years_total_what_falls_outside_it_and_what_is_to_be_demanded(page_view):
    s = part_of(page_view)
    w = s["words"]
    html, = render([case()], page_view)
    months = table(html, "months")
    rows = [cells("<td>" + r) for r in re.findall(r"<tr(?: class=\"fin-sum-now\")?><td class=\"k-sum-month\">(.*?)</tr>", months, re.S)]
    assert len(rows) == len(s["months"]) == 11
    for cs, m in zip(rows, s["months"]):
        label = m["label"] + (" " + w["now"] if m["now"] else "")
        assert cs == [label, or_dash(m["b2b"]), or_dash(m["students"]), or_dash(m["total"]), or_dash(m["open"]), or_dash(m["late"])], m
    t = s["months_total"]
    assert foot(months) == [w["year_total"], money2(t["b2b"]), money2(t["students"]), money2(t["total"]), money2(t["open"]), money2(t["late"])]
    assert '<span class="fin-chip">%s</span>' % w["now"] in months
    apart = [text_of(p) for p in re.findall(r"<p>(.*?)</p>", html[html.index("fin-sum-apart"):].split("</div>")[0])]
    earlier, later, none = s["months_outside"]
    assert apart[0] == "%s: %s %s · %s %s · %s %s · %s %s" % (
        earlier["label"], w["col_b2b"], money2(earlier["b2b"]), w["col_students"], money2(earlier["students"]),
        w["col_open_month"], money2(earlier["open"]), w["col_open_late"], money2(earlier["late"]))
    assert apart[1].startswith(later["label"] + ":") and apart[2].startswith(none["label"] + ":") and len(apart) == 3
    tobe = text_of(html[html.index('<p class="fin-sum-tobe">'):].split("</p>")[0]).replace(" :", ":")
    entries = ["%s %s" % (w["now"] if x["now"] else x["label"], money2(x["money"])) for x in s["to_be_months"]]
    assert tobe == "%s: %s · %s %s" % (w["to_be_line"], " · ".join(entries), w["total"], money2(s["to_be"]["money"]))
    # a month already past, its demand day gone and still not billed: red
    past = next(x for x in s["to_be_months"] if x["past"])
    assert '<span class="fin-nw fin-badtext">%s ' % past["label"] in html


def test_nothing_falls_outside_and_nothing_is_to_be_demanded_says_nothing_of_them():
    from tests.desk_fixtures import acct, b2, deal, sc, snap

    v = summary_view(snap([sc(1, paid="1180", paid_date="2026-11-03")], [b2(1, payment="2", due="2026-10-01")],
                          deals=[deal("D1")], accounts=[acct("A1", "שוטף+30")]))
    html, = render([case()], v)
    assert "fin-sum-apart" not in html and "fin-sum-tobe" not in html and "fin-sum-notes" not in tab_body(html)


# ---- 7. the small numbers ----------------------------------------------------------------------------------------------
def small_cards(html: str) -> list:
    body = html[html.index('<div class="fin-sum-small">'):]
    return [text_of(c) for c in re.findall(r'<div class="fin-sum-card[^"]*"[^>]*>(.*?)</div>(?=<div class="fin-sum-card|</div>)', body, re.S)]


def test_the_small_numbers_are_the_servers_and_the_books_are_counted_only_when_current(page_view):
    s = part_of(page_view)
    w, sm_ = s["words"], s["small"]
    html, = render([case()], page_view)
    cards = small_cards(html)
    assert cards == ["%s %s %s %s" % (w["small_vouchers"], money(s["vouchers"]["money"]), w["vouchers_approved"], money(s["vouchers"]["approved"])),
                     "%s %d %s" % (w["refunds"], sm_["refunds"]["count"], money(sm_["refunds"]["money"])),
                     "%s %d %s %d %s" % (w["receipts"], sm_["receipts"]["count"], w["receipts_oldest"], sm_["receipts"]["oldest_days"], w["days"])]
    # its oldest wait red from a week on (WAIT_LATE_DAYS, the queue's own rule)
    assert '<span class="fin-badtext"><span class="fin-sum-lab">%s</span>' % w["receipts_oldest"] in html
    v = copy.deepcopy(page_view)
    v["summary"]["small"]["books"] = {"state": "ok", "as_of": "2026-11-09T08:00:00+00:00", "said": "", "b2c": 4, "b2b": 2,
                                      "documents": {"b2c": 1, "b2b": 2, "unclear": 1}}
    v["summary"]["small"]["receipts"]["oldest_days"] = 3
    html, = render([case()], v)
    assert small_cards(html)[-1] == "%s 6 %s 4 · %s 2 %s 4" % (w["books"], w["books_students"], w["books_companies"], w["books_documents"])
    assert '<span class="fin-subtle"><span class="fin-sum-lab">%s</span> 3 %s</span>' % (w["receipts_oldest"], w["days"]) in html
    for state, said in (("held", "ההשוואה לחשבשבת לא עדכנית."), ("none", "")):
        v["summary"]["small"]["books"] = {"state": state, "as_of": "2026-11-09T08:00:00+00:00" if said else None, "said": said,
                                          "b2c": None, "b2b": None, "documents": None}
        html, = render([case()], v)
        last = small_cards(html)[-1]
        # held or missing is said, never a zero
        assert last == ("%s - לפי הספרים נכון ל-09.11, 10:00. %s" % (w["books"], said) if said else "%s -" % w["books"]), last
    v["summary"]["small"]["books"] = {"state": "off", "as_of": None, "said": "", "b2c": None, "b2b": None, "documents": None}
    assert w["books"] not in text_of(render([case()], v)[0].split("fin-sum-small")[1])


def test_the_notes_are_the_servers_sentences_on_one_muted_line(page_view):
    s = part_of(page_view)
    html, = render([case()], page_view)
    notes = re.search(r'<p class="fin-sum-notes">(.*?)</p>', html).group(1)
    assert unescape(notes) == " ".join(s["notes_said"]) and len(s["notes_said"]) == 9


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
    assert by_name.count('<mark class="fin-mark">A2</mark>') == cust(s, "A2")["count"]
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
    cases = [case(), case(view="all_invoices"), case(open_={c["key"]: True for c in s["customers"]}),
             case(company="A1"), case(company="A3", view="all_invoices"), case(first="m0", last="later"),
             case(query="502")]
    v = copy.deepcopy(page_view)
    v["summary"]["small"]["books"] = {"state": "ok", "as_of": None, "said": "", "b2c": 1, "b2b": 1,
                                      "documents": {"b2c": 1, "b2b": 0, "unclear": 0}}
    v["summary"]["small"]["amount_with_vat"] = 1
    missing = {label for html in render(cases, v) for label in summary_labels(html) if label not in terms}
    assert not missing, sorted(missing)
    # what the page writes beside a value is the legend's too: "עבר", "ימים אחרי המועד", "החודש"
    for word in (s["words"]["passed"], s["words"]["col_days"], s["words"]["now"], s["words"]["no_ref"], s["words"]["no_month"]):
        assert word in terms, word


def test_what_the_tab_draws_holds_no_retired_word_and_keeps_the_house_style(page_view):
    """The page's own words on the tab too ("חזרה לסיכום", the empty list, the search's line), in every state drawn here: no
    word the desk retired (the server's list, tests/test_desk_summary.py RETIRED), no dash or arrow."""
    from tests.test_desk_summary import RETIRED

    s = part_of(page_view)
    cases = [case(), case(view="all_invoices", open_={"A1": True}), case(company="A3", first="m2", last="m2"),
             case(query="509"), case(query="אין כזה"), case(legend=True)]
    pages = render(cases, page_view)
    got = drive(answer(page_view), [{"show": case()}, {"click": [{"sumCo": "A1"}]}])
    for html in pages + [got["steps"][1]["html"]]:
        words = text_of(html)
        assert not [r for r in RETIRED if r in words], [r for r in RETIRED if r in words]
        assert "\u2014" not in words and "\u2192" not in words and "->" not in words
    assert "אין חשבונית שמתאימה לחיפוש. הסכומים לא משתנים בחיפוש." in text_of(pages[4])
    assert "אין %s ב%s שנבחר." % (s["words"]["debts"], s["words"]["due"]) in text_of(pages[2])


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
    cases = [case(company=k, first=f, last=l, view=v, open_={c["key"]: True for c in s["customers"]})
             for k in ("", "A1", "A2") for f, l in runs(keys)[::4] for v in ("by_customer", "all_invoices")]
    for html in render(cases, page_view):
        drawn = [text_of(x) for x in re.findall(r"<bdi>([^<]*₪)</bdi>", tab_body(html))]
        assert drawn and not [x for x in drawn if x not in known], [x for x in drawn if x not in known]


def test_every_value_of_the_part_is_escaped_into_the_page(page_view):
    bad = '<img src=x onerror="alert(1)">'
    v = copy.deepcopy(page_view)
    s = v["summary"]
    for c in s["customers"]:
        c.update(name=bad, terms="שוטף+30", terms_said=bad)
        for i in c["invoices"]:
            i.update(ref=bad, month_label=bad, terms=bad)
        for m in c["months"] + c["months_outside"] + c["to_be_months"]:
            m["label"] = bad
    for b in s["buckets"]:
        b["label"] = bad
    for m in s["months"] + s["months_outside"] + s["to_be_months"]:
        m["label"] = bad
    s["notes_said"] = [bad]
    s["vouchers"]["said"] = bad
    s["words"] = {k: bad for k in s["words"]}
    s["legend"][0]["items"][0].update(term=bad, text=bad)
    s["small"]["books"] = {"state": "held", "as_of": None, "said": bad, "b2c": None, "b2b": None, "documents": None}
    cases = [case(legend=True), case(view="all_invoices", open_={"A1": True}), case(company="A1"),
             case(first="m0", last="m1", open_={"A2": True})]
    for html in render(cases, v):
        assert "<img" not in html and 'onerror="' not in html
        assert "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;" in html


# ---- 10. the usage events --------------------------------------------------------------------------------------------------
def test_a_visit_of_the_summary_sends_only_closed_words_the_server_keeps_untouched(page_view):
    steps = [{"click": [{"fintab": "summary"}]},
             {"choose": [{"sumCompany": "1"}, "A1"]}, {"choose": [{"sumCompany": "1"}, ""]},
             {"click": [{"sumBox": "late"}]}, {"choose": [{"sumTo": "1"}, "m1"]}, {"choose": [{"sumFrom": "1"}, ""]},
             {"click": [{"sumView": "all_invoices"}]}, {"click": [{"sumView": "by_customer"}]},
             {"click": [{"sumRow": "A4"}]},
             {"type": "לקוח A4", "wait": 400},
             {"type": "", "wait": 100},
             {"click": [{"legend": "1"}]},
             {"click": [{"sumInv": "5", "sumOf": "A4"}]},
             {"click": [{"customer": ""}]},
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
    assert {e["st"] for e in events if e["tab"] == "summary"} == {""}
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
  out.steps[at] = { first: await fits() };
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
  await page.click('[data-legend="1"]');
  await page.waitForSelector("#fin-legend");
  out.steps[at].legend = await fits();
""", base, fake_sdk({}), sizes=((1280, 748), (1400, 748)))
    assert got["errors"] == [], got["errors"]
    s = part_of(page_view)
    for size in ("1280x748", "1400x748"):
        st = got["steps"][size]
        for name in ("first", "expanded", "invoices", "company", "legend"):
            x = st[name]
            assert x["page"] <= 0 and not x["over"], (size, name, x)
            assert x["tables"] and all(t <= f and side <= 0 for t, f, side in x["tables"]), (size, name, x)
        assert st["run"] == ["m1", "m2", "later"] and st["total"] == money2(s["ranges"]["*"]["m1:later"]["money"])
        assert st["opened"] == sum(1 for c in ("A1", "A4") for i in cust(s, c)["invoices"] if i["bucket"] in ("m1", "m2", "later"))
        assert st["focused"] == "A4" and st["small"] == 0


@pytest.mark.skipif(PW_ROOT is None, reason="node with playwright is not installed")
def test_in_a_browser_a_company_and_an_invoice_open_in_the_companies_tab_and_the_way_back_returns_to_the_summary(serve, page_view):  # noqa: F811
    base, _log = serve(page_view)
    got = qa_visit(r"""
  await page.click('[data-fintab="summary"]');
  await page.waitForSelector(".fin-sum");
  await page.click('[data-sum-view="all_invoices"]');
  await page.waitForSelector('[data-sum-view="all_invoices"][aria-pressed="true"]');
  await page.evaluate(() => window.scrollTo(0, 500));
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
    view: await page.$eval('[data-sum-view][aria-pressed="true"]', (el) => el.dataset.sumView) };
  await page.click('[data-sum-view="by_customer"]');
  await page.click('tr[data-sum-row="A2"] [data-sum-co]');
  await page.waitForSelector(".fin-co-name");
  out.steps[at].byName = await page.$eval(".fin-co-name", (el) => el.innerText);
""", base, fake_sdk({}), sizes=((1280, 748), (1400, 748)))
    assert got["errors"] == [], got["errors"]
    for size in ("1280x748", "1400x748"):
        st = got["steps"][size]
        assert st["company"] == "לקוח A4" and st["back"] == "חזרה לסיכום" and st["tab"] == "b2b", (size, st)
        assert st["opened"] == "true" and st["seen"] is True, (size, st)
        assert st["returned"] == {"tab": "summary", "y": st["y0"], "view": "all_invoices"}, (size, st)
        assert st["byName"] == "לקוח A2", (size, st)
