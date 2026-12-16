"""The summary's forecast and its month cut on the page (09.12; Nadav: "את כל הטבלה של הפיגורים לפי לקוח אפשר לשים את זה
בטאב של הסיכום יחד עם שורה של B2C גם ואז יהיה אפשר לראות צפי הכנסות שלם של החברה" and "צריך להוסיף אפשרות לחתוך לפי
חודשים (לפי תאריך שיצאה החשבונית)"): frontend/finance.js `sumForecast`, `sumCut` and the tab's states, drawn from the
server's own parts - the whole one (tests/desk_page_view.py summary_view) and a cut's as GET /api/desk/summary answers it
(summary_cut) - in node (tests/test_desk_page.py's harness) and in Chromium at monday's widths.

What is held: the forecast's columns, cells and totals are the server's, never added in the page (a sentinel part proves
it); a company's line opens to its invoices and its charges to be demanded, each in its column, and each opens its charge
in the companies' tab; the students' line is the vouchers' or says why not; a company chosen reads its own line alone. The
month cut is asked of the server once per cut, reading and books part, drawn when it lands, said while on its way and when
it failed (with a way to ask again), and a cut of another reading asks the desk again once, never in a loop; the lists at
the top are the whole part's, so a company or a run of boxes chosen stays across a cut; a company a cut holds nothing of
says so; a cut draws its own months and no small numbers. Every label is a term of the part's own legend, and the usage
events pass the server's vocabulary untouched."""
from __future__ import annotations

import copy
import json
import re
from decimal import Decimal
from urllib.parse import quote

import pytest

from app.desk import summary as sm
from app.desk import usage
from tests.desk_page_view import TAKEN, answer, summary_cut, summary_view, summary_view_at
from tests.test_desk_page import NODE, drive
from tests.test_desk_summary_page import (cust, figures, money, money2, part_of, render, summary_labels, tab_body,
                                          table, text_of)

pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")
D = Decimal
NEWER = "2026-11-24T09:00:00+00:00"


@pytest.fixture(scope="module")
def page_view():
    return summary_view()


@pytest.fixture(scope="module")
def cuts():
    return {(a, b): summary_cut(a, b) for a, b in (("2026-10", "2026-10"), ("2026-10", "2026-11"), ("2026-11", "2026-11"))}


def case(company="", first="", last="", mfrom="", mto="", fopen=None, open_=None, query="", legend=False, cut=None,
         sub="cash") -> dict:
    """A state of the tab: on "תזרים" unless said (16.12), where the forecast is; the cut's revenue, months and invoices
    issued are "חשבונאי"'s (`sub="accounting"`)."""
    out = {"tab": "summary", "query": query, "legend": legend,
           "sum": {"company": company, "from": first, "to": last, "view": "by_customer", "open": open_ or {},
                   "mfrom": mfrom, "mto": mto, "fopen": fopen or {}, "sub": sub}}
    if cut is not None:
        out["cut"] = cut
    return out


def landed(part: dict) -> dict:
    return {"state": "ok", "part": part}


def cut_path(first: str, last: str, taken: str = TAKEN, books: str = "") -> str:
    """The request the page makes for a month cut: encodeURIComponent of each value, as the page writes it."""
    enc = lambda x: quote(x, safe="-_.!~*'()")  # noqa: E731 - JavaScript's encodeURIComponent
    return "GET /api/desk/summary?first=%s&last=%s&taken=%s&books=%s" % (enc(first), enc(last), enc(taken), enc(books))


def or_dash(x) -> str:
    return money2(x) if D(str(x)) else "-"


def cells(row: str) -> list:
    return [text_of(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]


def fc_rows(tbl: str) -> list:
    """The forecast's company lines: (key, expanded, cells)."""
    return [(k, e == "true", cells(r)) for k, e, r in re.findall(
        r'<tr class="fin-rowbtn[^"]*" data-sum-fc="([^"]+)" tabindex="0" aria-expanded="(true|false)">(.*?)</tr>', tbl, re.S)]


def fc_lines(tbl: str) -> list:
    """The lines a company opened to: (id, company, cells)."""
    return [(i, k, cells(r)) for i, k, r in re.findall(
        r'<tr class="fin-subrow fin-sum-inv[^"]*" data-sum-inv="([^"]+)" data-sum-of="([^"]+)"[^>]*>(.*?)</tr>', tbl, re.S)]


def students_row(tbl: str) -> list | None:
    m = re.search(r'<tr class="fin-sum-fcstudents">(.*?)</tr>', tbl, re.S)
    return cells(m.group(1)) if m else None


def fc_foot(tbl: str) -> list | None:
    return cells(tbl[tbl.index("<tfoot>"):tbl.index("</tfoot>")]) if "<tfoot>" in tbl else None


def order(s: dict, company: str = "") -> list:
    """The companies the forecast lists, as the page orders them: any with money in a column (not by its total: the review
    of 09.12), the most expected first, then the name."""
    listed = [c for c in s["customers"] if c.get("forecast") and any(D(str(x["money"])) for x in c["forecast"].values())
              and (not company or c["key"] == company)]
    return [c["key"] for c in sorted(listed, key=lambda c: (-D(c["expected"]), c["name"]))]


# ---- 1. the forecast is the server's -------------------------------------------------------------------------------------
def test_the_forecast_draws_the_servers_columns_cells_and_totals(page_view):
    s = part_of(page_view)
    fc, w = s["forecast"], s["words"]
    html, = render([case()], page_view)
    tbl = table(html, "forecast")
    heads = [text_of(h) for h in re.findall(r'<th class="k-sum-fc n[^"]*">(.*?)</th>', tbl)]
    assert heads == [c["label"] for c in fc["columns"]]
    assert '<th class="fin-sum-side fin-sum-fcpast" colspan="4">%s</th>' % w["fc_past"] in tbl
    assert '<th class="fin-sum-side" colspan="5">%s</th>' % w["fc_ahead"] in tbl
    rows = fc_rows(tbl)
    assert [k for k, _, _ in rows] == order(s) and all(not e for _, e, _ in rows)
    for key, _, got in rows:
        c = cust(s, key)
        assert got[0] == "" and got[1].startswith(c["name"])
        assert got[2:-1] == [or_dash(c["forecast"][k["key"]]["money"]) for k in fc["columns"]], key
        assert got[-1] == money2(c["expected"])
    st = students_row(tbl)
    assert st[1] == w["fc_students"] and st[2:-1] == [or_dash(fc["students"]["cells"][k["key"]]) for k in fc["columns"]]
    assert st[-1] == money2(fc["students"]["money"]) == money2(s["vouchers"]["money"])
    foot = fc_foot(tbl)
    assert foot[1] == w["total"] and foot[2:-1] == [or_dash(fc["total"][k["key"]]) for k in fc["columns"]]
    assert foot[-1] == money2(fc["money"]) == money2(s["expected"]["money"])
    # the figure it breaks down, and the past due red
    expected = next(f for f in figures(tab_body(html)) if f[0][0] == w["expected"])
    # the figure in whole shekels as every figure, the table to the agora as the debts' and the months' tables
    assert expected[0][1] == money(s["expected"]["money"]) and foot[-1] == money2(s["expected"]["money"])
    for row in re.findall(r'<tr class="fin-rowbtn[^"]*" data-sum-fc="[^"]+"[^>]*>(.*?)</tr>', tbl, re.S):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)[2:-1]
        for i, td in enumerate(tds):
            if "fin-subtle" not in td:
                assert ("fin-badtext" in td) == fc["columns"][i]["past"], (i, td)


def test_review_every_cell_and_total_of_the_forecast_is_the_servers_never_added_in_the_page(page_view):
    """A sentinel part: every cell, every company's expected, the students' line and every total a number no sum of the
    others makes - drawn where it belongs, each. A page that added its cells up would draw another number."""
    v = copy.deepcopy(page_view)
    s = v["summary"]
    fc, keys = s["forecast"], [c["key"] for c in s["forecast"]["columns"]]
    n = 100000
    sentinel = {}
    for c in s["customers"]:
        for k in keys:
            n += 7
            c["forecast"][k] = {"money": str(n), "count": 1}
        n += 1000
        c["expected"] = str(n)
        sentinel[c["key"]] = c
    for k in keys:
        n += 11
        fc["students"]["cells"][k] = str(n)
        n += 13
        fc["total"][k] = str(n)
    fc["students"]["money"], fc["money"] = str(n + 17), str(n + 19)
    html, = render([case()], v)
    tbl = table(html, "forecast")
    for key, _, got in fc_rows(tbl):
        c = sentinel[key]
        assert got[2:-1] == [money2(c["forecast"][k]["money"]) for k in keys] and got[-1] == money2(c["expected"])
    assert students_row(tbl)[2:] == [money2(fc["students"]["cells"][k]) for k in keys] + [money2(fc["students"]["money"])]
    assert fc_foot(tbl)[2:] == [money2(fc["total"][k]) for k in keys] + [money2(fc["money"])]


# ---- 2. a company's line, and a company chosen ---------------------------------------------------------------------------
def test_a_company_line_opens_to_its_invoices_and_charges_each_in_its_column(page_view):
    s = part_of(page_view)
    cols = [c["key"] for c in s["forecast"]["columns"]]
    html, = render([case(fopen={k: True for k in order(s)})], page_view)
    tbl = table(html, "forecast")
    lines = fc_lines(tbl)
    assert {k for _, k, _ in lines} == set(order(s))
    for key in order(s):
        c = cust(s, key)
        mine = [(i, got) for i, k, got in lines if k == key]
        both = [dict(x, inv=True) for x in c["invoices"]] + [dict(x, inv=False) for x in c["to_be_lines"]]
        want = sorted(both, key=lambda x: (cols.index(x["col"]), x["due"] or "~", int(x["id"])))
        assert [i for i, _ in mine] == [str(x["id"]) for x in want], key
        for (i, got), x in zip(mine, want):
            assert got[2:-1] == [money2(x["money"]) if k == x["col"] else "-" for k in cols], (key, i)
            assert got[-1] == money2(x["money"])
            assert got[1].startswith("חשבונית " + x["ref"] if x["inv"] and x["ref"] else
                                     "חשבונית" if x["inv"] else s["words"]["fc_to_be"]), got[1]
            assert x["month_label"] in got[1]
    # each line's money sums to its company's line, here only to hold the fixture (the page never adds)
    for key in order(s):
        c = cust(s, key)
        assert sum(D(x["money"]) for x in c["invoices"] + c["to_be_lines"]) == D(c["expected"])
    # the charges to be demanded carry the chip of the legend
    assert '<span class="fin-chip">%s</span>' % s["words"]["fc_to_be"] in tbl


def test_a_company_chosen_reads_its_own_line_open_without_the_students_or_a_total(page_view):
    s = part_of(page_view)
    html, = render([case(company="A1")], page_view)
    tbl = table(html, "forecast")
    rows = fc_rows(tbl)
    assert [(k, e) for k, e, _ in rows] == [("A1", True)]
    assert {k for _, k, _ in fc_lines(tbl)} == {"A1"}
    assert students_row(tbl) is None and fc_foot(tbl) is None
    # a company with nothing expected (revenue only): the forecast's sentence in its place
    v = copy.deepcopy(page_view)
    c = cust(v["summary"], "A5")
    c["expected"] = "0"
    for cell in c["forecast"].values():
        cell["money"] = "0"
    html, = render([case(company="A5")], v)
    forecast = tab_body(html).split(s["words"]["forecast"], 1)[1]
    assert forecast.index(s["words"]["fc_empty"]) < forecast.index(s["words"]["boxes"])
    assert "#sum-forecast" not in html


def test_the_lines_and_names_open_their_company_and_the_students_open_their_cohorts(page_view):
    s = part_of(page_view)
    steps = [{"show": case()}, {"click": [{"sumFc": "A1"}]}, {"click": [{"sumFc": "A1"}]},
             {"show": case()}, {"click": [{"sumInv": "15", "sumOf": "A1"}]},
             {"show": case()}, {"click": [{"sumCo": "A4"}]},
             {"show": case()}, {"click": [{"sumGo": "vouchers"}]}]
    got = drive(answer(page_view), steps, useFlushMs=0)
    opened, shut = got["steps"][1]["html"], got["steps"][2]["html"]
    assert 'data-sum-fc="A1" tabindex="0" aria-expanded="true"' in opened and 'data-sum-inv="15" data-sum-of="A1"' in opened
    assert 'data-sum-fc="A1" tabindex="0" aria-expanded="false"' in shut and 'data-sum-of="A1"' not in table(shut, "forecast")
    rows = [e["d"] for b in got["usage"] for e in b["body"]["events"] if e["k"] == "row"]
    assert rows == [{"state": "sum_forecast", "open": True}, {"state": "sum_forecast", "open": False}]
    # a charge to be demanded opens in its company's ledger, its details open; the name opens the company
    charge = got["steps"][4]["html"]
    assert '<button class="fin-tab on" type="button" role="tab" aria-selected="true" data-fintab="b2b">' in charge
    assert re.search(r'data-row="15" tabindex="0" aria-expanded="true"', charge)
    assert cust(s, "A1")["name"] in charge and "חזרה לסיכום" in charge
    assert cust(s, "A4")["name"] in got["steps"][6]["html"] and 'data-fintab="b2b">' in got["steps"][6]["html"]
    # the students' line opens "לפי מחזור"
    assert '<button class="fin-tab on" type="button" role="tab" aria-selected="true" data-fintab="b2c">' in got["steps"][8]["html"]


# ---- 3. the month cut ----------------------------------------------------------------------------------------------------
def test_a_month_cut_is_asked_once_said_while_on_its_way_and_drawn_as_the_server_built_it(page_view, cuts):
    oct_, both = cuts[("2026-10", "2026-10")], cuts[("2026-10", "2026-11")]
    w = part_of(page_view)["words"]
    answers = {"GET /api/desk": [{"body": answer(page_view)}],
               cut_path("2026-10", "2026-10"): [{"hold": True, "body": {"summary": oct_, "taken_at": TAKEN}}],
               cut_path("2026-10", "2026-11"): [{"body": {"summary": both, "taken_at": TAKEN}}]}
    steps = [{"show": case()}, {"choose": [{"sumMfrom": "1"}, "2026-10"]}, {"land": cut_path("2026-10", "2026-10")},
             {"show": {}}, {"show": {"sum": {"sub": "accounting"}}},
             {"choose": [{"sumMto": "1"}, "2026-11"]}, {"choose": [{"sumMfrom": "1"}, ""]}]
    got = drive(None, steps, answers=answers, useFlushMs=0)
    waiting, drawn, again, accounting, wider, whole = (got["steps"][i]["html"] for i in (1, 2, 3, 4, 5, 6))
    # on its way: the top with both lists, the sentence, and nothing of a part
    assert w["cut_wait"] in text_of(waiting) and "fin-sum-figs" not in waiting and "#sum-forecast" not in waiting
    assert '<option value="2026-10" selected>' in waiting and 'data-sum-mto="1"' in waiting
    # landed, on "תזרים": the cut's forecast, the vouchers out, no small numbers
    assert sm.VOUCHERS_CUT_SAID in text_of(drawn)
    assert "fin-sum-small" not in drawn and fc_foot(table(drawn, "forecast"))[-1] == money2(oct_["forecast"]["money"])
    assert [k for k, _, _ in fc_rows(table(drawn, "forecast"))] == order(oct_)
    assert again == drawn   # a drawing again asks nothing again
    # and on "חשבונאי": its own figures, words and tables; "החודש עד כה" only with the current month
    figs = figures(tab_body(accounting))
    assert figs[0][0] == (oct_["words"]["revenue"], money(oct_["revenue"]["total"]))
    assert w["revenue_month"] not in [x[0] for x in figs[0]]
    assert sm.CUT_STUDENTS_SAID in text_of(accounting) and "fin-sum-small" not in accounting
    months = table(accounting, "months")
    assert months.count('<td class="k-sum-month">') == 1 + 1 and "אוקטובר 2026" in months   # its month and its year's line
    figs = figures(tab_body(wider))
    assert figs[0][0] == (both["words"]["revenue"], money(both["revenue"]["total"]))
    assert (w["revenue_month"], money(both["revenue"]["month"])) in figs[0]
    # every month: the whole part, the small numbers back, and nothing asked
    assert "fin-sum-small" in whole and figures(tab_body(whole))[0][0][0] == w["revenue"]
    assert [c for c in got["calls"] if c.startswith("GET /api/desk/summary")] == [cut_path("2026-10", "2026-10"),
                                                                                   cut_path("2026-10", "2026-11")]
    events = [e["d"] for b in got["usage"] for e in b["body"]["events"] if e["k"] == "sum_cut"]
    assert events == [{"months": 1, "ago": 1}, {"months": 2, "ago": 0}, {"months": 0, "ago": 0}]


def test_the_top_lists_are_the_whole_parts_and_the_second_starts_at_the_first(page_view, cuts):
    s = part_of(page_view)
    html, = render([case(company="A2", mfrom="2026-10", mto="2026-11", cut=landed(cuts[("2026-10", "2026-11")]))], page_view)
    top = html[html.index('<div class="fin-sum-top">'):html.index("fin-figs-note")]
    first = re.search(r'data-sum-mfrom="1">(.*?)</select>', top, re.S).group(1)
    second = re.search(r'data-sum-mto="1">(.*?)</select>', top, re.S).group(1)
    assert re.findall(r'<option value="([^"]*)"', first) == [""] + [m["key"] for m in s["months"]]
    assert re.findall(r'<option value="([^"]*)"', second) == [m["key"] for m in s["months"] if m["key"] >= "2026-10"]
    assert '<option value="2026-10" selected>' in first and '<option value="2026-11" selected>' in second
    assert re.findall(r'data-sum-company="1">.*?</select>', top, re.S)[0].count("<option") == len(s["customers"]) + 1
    # without a month, one list
    html, = render([case()], page_view)
    assert 'data-sum-mfrom="1"' in html and 'data-sum-mto="1"' not in html


def test_review_a_cut_on_its_way_keeps_the_company_and_the_run_of_boxes_chosen(page_view, cuts):
    """The boxes' keys and the companies are read off the whole part: a cut on its way (no part yet) loses no choice, and a
    company the cut's part does not list stays chosen."""
    steps = [{"show": case(company="A5", first="m1", last="m2")}, {"choose": [{"sumMfrom": "1"}, "2026-10"]},
             {"land": cut_path("2026-10", "2026-10")}]
    answers = {"GET /api/desk": [{"body": answer(page_view)}],
               cut_path("2026-10", "2026-10"): [{"hold": True, "body": {"summary": cuts[("2026-10", "2026-10")], "taken_at": TAKEN}}]}
    got = drive(None, steps, answers=answers)
    waiting, drawn = got["steps"][1]["html"], got["steps"][2]["html"]
    for html in (waiting, drawn):
        assert '<option value="A5" selected>' in html
    # A5 has nothing in October: said, and the choice kept
    assert "A5" not in [c["key"] for c in cuts[("2026-10", "2026-10")]["customers"]]
    assert part_of(page_view)["words"]["cut_none_company"] in text_of(drawn) and "fin-sum-figs" not in drawn
    # with all companies, the run m1..m2 is still the one pressed
    got = drive(None, [{"show": case(first="m1", last="m2")}, {"choose": [{"sumMfrom": "1"}, "2026-10"]},
                       {"land": cut_path("2026-10", "2026-10")}],
                answers={"GET /api/desk": [{"body": answer(page_view)}],
                         cut_path("2026-10", "2026-10"): [{"hold": True, "body": {"summary": cuts[("2026-10", "2026-10")],
                                                                                    "taken_at": TAKEN}}]})
    pressed = re.findall(r'aria-pressed="true" data-sum-box="([a-z0-9_]+)"', got["steps"][2]["html"])
    assert pressed == ["m1", "m2"]


def test_review_a_search_finds_nothing_of_a_company_a_cut_holds_nothing_of(page_view, cuts):
    """A5 has nothing in October: the tab says so and draws none of its invoices, so the search counts none - never the
    invoices of every company the cut holds (the review of 09.12: sumScope(null) is every company)."""
    def found(company):
        steps = [{"show": case(company=company)}, {"choose": [{"sumMfrom": "1"}, "2026-10"]},
                 {"land": cut_path("2026-10", "2026-10")}, {"type": "לקוח", "wait": 400}, {"hide": True}]
        answers = {"GET /api/desk": [{"body": answer(page_view)}],
                   cut_path("2026-10", "2026-10"): [{"hold": True, "body": {"summary": cuts[("2026-10", "2026-10")],
                                                                             "taken_at": TAKEN}}]}
        got = drive(None, steps, answers=answers, useSearchMs=60)
        events = [e for b in got["usage"] for e in b["body"]["events"]]
        return [e["d"]["results"] for e in events if e["k"] == "search"]
    october = cuts[("2026-10", "2026-10")]
    assert found("A5") == [0]
    every = sum(c["count"] for c in october["customers"] if "לקוח" in c["name"])
    assert every and found("") == [every]


def test_a_cut_that_failed_says_so_and_asks_again_on_its_press(page_view, cuts):
    w = part_of(page_view)["words"]
    answers = {"GET /api/desk": [{"body": answer(page_view)}],
               cut_path("2026-11", "2026-11"): [{"reject": {"error": "http_500", "status": 500}},
                                                {"body": {"summary": cuts[("2026-11", "2026-11")], "taken_at": TAKEN}}]}
    got = drive(None, [{"show": case()}, {"choose": [{"sumMfrom": "1"}, "2026-11"]}, {"click": [{"sumCutAgain": "1"}]}],
                answers=answers)
    failed, again = got["steps"][1]["html"], got["steps"][2]["html"]
    assert w["cut_failed"] in text_of(failed) and 'data-sum-cut-again="1">%s</button>' % w["cut_again"] in failed
    assert "fin-sum-figs" not in failed and "fin-sum-figs" in again and w["cut_failed"] not in text_of(again)
    assert [c for c in got["calls"] if c.startswith("GET /api/desk/summary")] == [cut_path("2026-11", "2026-11")] * 2
    # a part the server could not build says its own sentence under the top
    html, = render([case(mfrom="2026-11", cut=landed(sm.not_built(sm.date(2026, 11, 9))))], page_view)
    assert sm.CRASHED_SAID in text_of(html) and 'data-sum-mfrom="1"' in html and "fin-sum-figs" not in html


def test_a_cut_of_another_reading_asks_the_desk_once_and_never_loops(page_view, cuts):
    w = part_of(page_view)["words"]
    behind = {"other_reading": True, "taken_at": NEWER}
    # the desk again holds the same reading: the cut failed, said; one more desk, one cut request
    answers = {"GET /api/desk": [{"body": answer(page_view)}, {"body": answer(page_view)}],
               cut_path("2026-10", "2026-10"): [{"body": behind}]}
    got = drive(None, [{"show": case()}, {"choose": [{"sumMfrom": "1"}, "2026-10"]}, {"show": {}}], answers=answers)
    assert got["calls"].count("GET /api/desk") == 2 and got["calls"].count(cut_path("2026-10", "2026-10")) == 1
    assert w["cut_failed"] in text_of(got["steps"][1]["html"]) and w["cut_failed"] in text_of(got["steps"][2]["html"])
    # a newer reading: the cut follows it, asked of the reading it brings
    newer = answer(page_view, taken_at=NEWER)
    answers = {"GET /api/desk": [{"body": answer(page_view)}, {"body": newer}],
               cut_path("2026-10", "2026-10"): [{"body": behind}],
               cut_path("2026-10", "2026-10", taken=NEWER): [{"body": {"summary": cuts[("2026-10", "2026-10")], "taken_at": NEWER}}]}
    got = drive(None, [{"show": case()}, {"choose": [{"sumMfrom": "1"}, "2026-10"]}], answers=answers)
    assert [c for c in got["calls"] if c == "GET /api/desk" or c.startswith("GET /api/desk/summary")] == [
        "GET /api/desk", cut_path("2026-10", "2026-10"), "GET /api/desk", cut_path("2026-10", "2026-10", taken=NEWER)]
    assert "fin-sum-figs" in got["steps"][1]["html"]


def test_review_a_newer_reading_keeps_the_cut_on_the_screen_until_its_own_cut_lands(page_view, cuts):
    """A refresh (or a return to the view) brings a newer reading, and the cut is asked again of it: until that lands the tab
    keeps the last cut of the same months it drew, as the desk keeps its held reading - never folded to its sentence, which
    threw the page to its top on every refresh (the self-review of 09.12)."""
    oct_ = cuts[("2026-10", "2026-10")]
    fresh = copy.deepcopy(oct_)
    fresh["revenue"]["total"] = "99999"
    answers = {"GET /api/desk": [{"body": answer(page_view)}],
               "POST /api/desk/refresh": [{"body": answer(page_view, taken_at=NEWER)}],
               cut_path("2026-10", "2026-10"): [{"body": {"summary": oct_, "taken_at": TAKEN}}],
               cut_path("2026-10", "2026-10", taken=NEWER): [{"hold": True, "body": {"summary": fresh, "taken_at": NEWER}}]}
    steps = [{"show": case(sub="accounting")}, {"choose": [{"sumMfrom": "1"}, "2026-10"]}, {"click": [{"refresh": "1"}]},
             {"land": cut_path("2026-10", "2026-10", taken=NEWER)}]
    got = drive(None, steps, answers=answers)
    shown, kept, landed_ = (got["steps"][i]["html"] for i in (1, 2, 3))
    w = part_of(page_view)["words"]
    assert figures(tab_body(kept))[0][0] == figures(tab_body(shown))[0][0] == (oct_["words"]["revenue"], money(oct_["revenue"]["total"]))
    assert w["cut_wait"] not in text_of(kept)
    assert figures(tab_body(landed_))[0][0][1] == money("99999")
    assert [c for c in got["calls"] if c.startswith("GET /api/desk/summary")] == [
        cut_path("2026-10", "2026-10"), cut_path("2026-10", "2026-10", taken=NEWER)]
    # another month chosen meanwhile has no cut of its own to keep: its sentence
    html, = render([case(mfrom="2026-11")], page_view)
    assert w["cut_wait"] in text_of(html)


def test_a_cut_draws_its_own_months_and_invoices_issued_and_a_year_before_only_has_no_line_of_the_year(page_view, cuts):
    both = cuts[("2026-10", "2026-11")]
    html, = render([case(mfrom="2026-10", mto="2026-11", cut=landed(both), sub="accounting")], page_view)
    for name in ("months", "issued"):
        tbl = table(html, name)
        body = tbl[tbl.index("<tbody>"):tbl.index("</tbody>")]
        assert [x.strip() for x in re.findall(r'<td class="k-sum-month">([^<]*)', body)] == ["אוקטובר 2026", "נובמבר 2026"], name
        assert 'סה&quot;כ 2026' in tbl[tbl.index("<tfoot>"):], name
    # in February 2027, a cut of the autumn of 2026: its months and the year before's line, and no line of 2027
    v = summary_view_at("2027-02-01")
    autumn = summary_cut("2026-09", "2026-11", today="2027-02-01")
    html, = render([case(mfrom="2026-09", mto="2026-11", cut=landed(autumn), sub="accounting")], v)
    for name in ("months", "issued"):
        tbl = table(html, name)
        assert "<tfoot>" not in tbl and 'סה&quot;כ 2026' in tbl and "2027" not in text_of(tbl), name
    assert "fin-sum-small" not in html


# ---- 4. the words, the usage ---------------------------------------------------------------------------------------------
def test_every_label_the_forecast_and_the_cut_draw_is_a_term_of_the_parts_own_legend(page_view, cuts):
    s = part_of(page_view)
    both = cuts[("2026-10", "2026-11")]
    pages = render([case(fopen={k: True for k in order(s)}), case(company="A3"),
                    case(mfrom="2026-10", mto="2026-11", fopen={k: True for k in order(both)}, cut=landed(both))], page_view)
    for html, legend in zip(pages, (s["legend"], s["legend"], both["legend"])):
        terms = sm.legend_terms(legend)
        missing = {label for label in summary_labels(html) if label not in terms}
        assert not missing, sorted(missing)
        # the top's lists are labels too
        for label in re.findall(r'<label class="fin-field"><span>([^<]*)</span>', html):
            assert label in terms, label
    # the legend drawn on a cut is the cut's own
    html, = render([case(mfrom="2026-10", mto="2026-11", legend=True, cut=landed(both))], page_view)
    revenue = next(x["text"] for p in both["legend"] for x in p["items"] if x["term"].startswith(both["words"]["revenue"]))
    assert revenue.startswith("בחודשים שנבחרו") and text_of(revenue[:40]) in text_of(html)


def test_the_forecast_and_the_cut_send_only_closed_words_the_server_keeps_untouched(page_view, cuts):
    answers = {"GET /api/desk": [{"body": answer(page_view)}],
               cut_path("2026-03", "2026-03"): [{"body": {"summary": summary_cut("2026-03", "2026-03"), "taken_at": TAKEN}}],
               cut_path("2026-03", "2026-10"): [{"body": {"summary": summary_cut("2026-03", "2026-10"), "taken_at": TAKEN}}]}
    steps = [{"click": [{"fintab": "summary"}]}, {"click": [{"sumFc": "A4"}]},
             {"choose": [{"sumMfrom": "1"}, "2026-03"]}, {"choose": [{"sumMto": "1"}, "2026-10"]},
             {"choose": [{"sumMfrom": "1"}, ""]}, {"hide": True}]
    got = drive(None, steps, answers=answers, useFlushMs=0)
    events = [e for b in got["usage"] for e in b["body"]["events"]]
    rows, refused = usage.clean_batch(dict(got["usage"][0]["body"], events=events), 7)
    assert refused == 0 and [r["detail"] for r in rows] == [e.get("d", {}) for e in events]
    assert [e["d"] for e in events if e["k"] == "sum_cut"] == [{"months": 1, "ago": 8}, {"months": 8, "ago": 1},
                                                               {"months": 0, "ago": 0}]
    assert {e["tab"] for e in events if e["k"] in ("sum_cut", "row")} == {"summary"}
    text = json.dumps([e.get("d", {}) for e in events], ensure_ascii=False)
    for secret in ("2026", "A4", "לקוח"):
        assert secret not in text, secret


def test_what_the_forecast_and_the_cut_draw_escape_every_value_and_keep_the_house_style(page_view, cuts):
    from tests.test_desk_summary import RETIRED

    v = copy.deepcopy(page_view)
    cust(v["summary"], "A1")["name"] = '<img src=x onerror="alert(1)">'
    for line in cust(v["summary"], "A1")["to_be_lines"]:
        line["month_label"] = "<b>month</b>"
    html, = render([case(fopen={"A1": True})], v)
    assert "<img" not in html and "<b>month</b>" not in html and "&lt;img src=x" in html
    pages = render([case(fopen={k: True for k in order(part_of(page_view))}),
                    case(mfrom="2026-10", mto="2026-11", cut=landed(cuts[("2026-10", "2026-11")])),
                    case(mfrom="2026-10"), case(company="A5", mfrom="2026-10", cut=landed(cuts[("2026-10", "2026-10")]))],
                   page_view)
    for html in pages:
        words = text_of(html)
        assert not [r for r in RETIRED if r in words] and "—" not in words and "→" not in words


# ---- 5. in a browser, at monday's widths ---------------------------------------------------------------------------------
from tests.test_desk_browser import PW_ROOT, fake_sdk, qa_visit, serve  # noqa: E402,F401 - `serve` is the fixture
from tests.test_desk_summary_page import FITS  # noqa: E402


@pytest.mark.skipif(PW_ROOT is None, reason="node with playwright is not installed")
def test_in_a_browser_the_forecast_and_a_cut_fit_and_open_by_click_and_key(serve, page_view, cuts):  # noqa: F811
    asked = []

    def cut(first, last):
        asked.append((first, last))
        return {"summary": cuts[(first, last)], "taken_at": TAKEN}

    base, _log = serve(page_view, cuts=cut)
    got = qa_visit(FITS + r"""
  await page.click('[data-fintab="summary"]');
  await page.waitForSelector(".fin-sum");
  await page.click('[data-sum-sub="cash"]');
  await page.waitForSelector('[data-sum-sub="cash"][aria-selected="true"]');
  out.steps[at] = { first: await fits() };
  await page.click('tr[data-sum-fc="A1"] td.k-sum-fc');
  await page.waitForSelector('tr[data-sum-fc="A1"][aria-expanded="true"]');
  await page.focus('tr[data-sum-fc="A4"]');
  await page.keyboard.press("Enter");
  await page.waitForSelector('tr[data-sum-fc="A4"][aria-expanded="true"]');
  out.steps[at].lines = await page.$$eval('[data-list$="#sum-forecast"] tr.fin-sum-inv', (r) => r.length);
  out.steps[at].focused = await page.evaluate(() => document.activeElement && document.activeElement.dataset.sumFc);
  out.steps[at].opened = await fits();
  await page.selectOption("[data-sum-mfrom]", "2026-10");
  await page.waitForSelector("[data-sum-mto]");
  await page.waitForSelector(".fin-sum-figs");
  await page.selectOption("[data-sum-mto]", "2026-11");
  await page.waitForFunction(() => document.querySelector("[data-sum-mto]").value === "2026-11" && document.querySelector(".fin-sum-figs"));
  out.steps[at].cut = await fits();
  out.steps[at].small = await page.$$eval(".fin-sum-small", (x) => x.length);
  out.steps[at].total = await page.$eval('[data-list$="#sum-forecast"] tfoot .k-sum-fctotal', (el) => el.innerText.trim());
  /* the same cut on "חשבונאי" (16.12): its months, what was issued, and the month's report fit too */
  await page.click('[data-sum-sub="accounting"]');
  await page.waitForSelector('[data-sum-sub="accounting"][aria-selected="true"]');
  out.steps[at].cutAcc = await fits();
  out.steps[at].smallAcc = await page.$$eval(".fin-sum-small", (x) => x.length);
""", base, fake_sdk({}), sizes=((1280, 748), (1400, 748)))
    assert got["errors"] == [], got["errors"]
    s, both = part_of(page_view), cuts[("2026-10", "2026-11")]
    for size in ("1280x748", "1400x748"):
        st = got["steps"][size]
        for name in ("first", "opened", "cut", "cutAcc"):
            x = st[name]
            assert x["page"] <= 0 and not x["over"], (size, name, x)
            assert x["tables"] and all(t <= f and side <= 0 for t, f, side in x["tables"]), (size, name, x)
        assert st["lines"] == sum(len(cust(s, k)["invoices"]) + len(cust(s, k)["to_be_lines"]) for k in ("A1", "A4"))
        assert st["focused"] == "A4" and st["small"] == st["smallAcc"] == 0
        assert st["total"] == money2(both["forecast"]["money"])
    assert asked == [("2026-10", "2026-10"), ("2026-10", "2026-11")] * 2


# ---- the hostile review of 09.12 -----------------------------------------------------------------------------------------
OLDER = "2026-11-24T07:00:00+00:00"


def amount(text: str) -> D:
    """A drawn amount as a number: "-" (none) is zero."""
    t = text.replace("₪", "").replace(",", "").strip()
    return D(0) if t in ("", "-") else D(t)


def adds_up(tbl: str) -> None:
    """Every drawn line of the forecast adds up to its drawn total, and every drawn column of the lines to the total line."""
    st = students_row(tbl)
    rows = [c for _, _, c in fc_rows(tbl)] + ([st] if st and len(st) == 2 + len(sm.FORECAST) + 1 else [])
    foot = fc_foot(tbl)
    for r in rows + [foot]:
        assert sum((amount(x) for x in r[2:-1]), D(0)) == amount(r[-1]), r
    for i in range(2, len(foot)):
        assert sum((amount(r[i]) for r in rows), D(0)) == amount(foot[i]), i


def test_review_every_line_and_column_of_the_forecast_adds_up_on_the_screen(page_view):
    """Each cell rounded to the shekel apart drew a students' line of 6,780 + 8,475 under a total of 15,254, and a total line
    whose columns made 42,255 under 42,254: drawn to the agora, as the debts' and the months' tables, every drawn line adds
    up to its drawn total and every drawn column to the total line."""
    html, = render([case()], page_view)
    tbl = table(html, "forecast")
    adds_up(tbl)
    assert re.search(r"\d\.\d\d ₪", text_of(tbl)) and students_row(tbl)[2:-1] != ["-"] * len(sm.FORECAST)


def test_review_a_company_whose_columns_net_to_zero_is_listed_with_its_lines():
    """Listed by its total, a company whose columns net to zero (a credit typed below zero beside a debt) was left out while
    its cells stayed in the total line, which no line then held, and chosen alone it said it owed nothing. Listed by its
    columns, it is drawn, and the lines add up to the total line."""
    from datetime import date

    from app.desk import view as fd
    from tests.desk_fixtures import acct, b2, snap

    charges = [b2(1, billing="6", payment="2", amount="5000", account="A1", due="2026-09-01", invoice="501"),
               b2(2, billing="6", payment="2", amount="-5000", account="A1", due="2026-11-20", invoice="502"),
               b2(3, billing="6", payment="2", amount="1000", account="A2", due="2026-11-20", invoice="503")]
    for r in charges:
        r[fd.B2["course"]] = ""
        r[fd.B2["month"]] = ""
    v = fd.json_safe(fd.visible_part(fd.build_view(snap([], charges, accounts=[acct("A1", "שוטף+30"), acct("A2", "שוטף+30")]),
                                                   date(2026, 11, 9)), True, True))
    every, alone = render([case(), case(company="A1")], v)
    tbl = table(every, "forecast")
    assert {k for k, _, _ in fc_rows(tbl)} == {"A1", "A2"}
    adds_up(tbl)
    assert [(k, e) for k, e, _ in fc_rows(table(alone, "forecast"))] == [("A1", True)]
    assert v["summary"]["words"]["fc_empty"] not in text_of(alone)


def test_review_a_cut_is_asked_on_its_tab_only_and_never_takes_the_desk_back_to_an_older_reading(page_view, cuts):
    """Every drawing of any tab asked a cut of each new reading once a month was chosen (the tab bar read the cut's words),
    and a cut answered `other_reading` asked the desk again whatever the server held, so an instance behind took the desk
    back to its older reading with no press. A cut is asked on the summary tab only - a refresh on another tab asks none,
    the way back asks one - and a reading older than the one shown is a cut that failed, the desk kept."""
    oct_ = cuts[("2026-10", "2026-10")]
    answers = {"GET /api/desk": [{"body": answer(page_view)}],
               "POST /api/desk/refresh": [{"body": answer(page_view, taken_at=NEWER)}],
               cut_path("2026-10", "2026-10"): [{"body": {"summary": oct_, "taken_at": TAKEN}}],
               cut_path("2026-10", "2026-10", taken=NEWER): [{"body": {"summary": oct_, "taken_at": NEWER}}]}

    def asked(got: dict) -> list:
        return [c for c in got["calls"] if c.startswith("GET /api/desk/summary")]
    away = [{"show": case()}, {"choose": [{"sumMfrom": "1"}, "2026-10"]}, {"click": [{"fintab": "b2c"}]},
            {"click": [{"refresh": "1"}]}]
    got = drive(None, away, answers=answers)
    assert "POST /api/desk/refresh" in got["calls"] and asked(got) == [cut_path("2026-10", "2026-10")]
    got = drive(None, away + [{"click": [{"fintab": "summary"}]}], answers=answers)
    assert asked(got) == [cut_path("2026-10", "2026-10"), cut_path("2026-10", "2026-10", taken=NEWER)]
    assert "fin-sum-figs" in got["steps"][-1]["html"]
    # an instance behind the reading shown: the desk is not asked again, and the cut failed, asked again on its press
    w = part_of(page_view)["words"]
    behind = {"GET /api/desk": [{"body": answer(page_view)}],
              cut_path("2026-10", "2026-10"): [{"body": {"other_reading": True, "taken_at": OLDER}}]}
    got = drive(None, [{"show": case()}, {"choose": [{"sumMfrom": "1"}, "2026-10"]}], answers=behind)
    assert got["calls"].count("GET /api/desk") == 1
    assert w["cut_failed"] in text_of(got["steps"][1]["html"]) and 'data-sum-cut-again="1"' in got["steps"][1]["html"]
