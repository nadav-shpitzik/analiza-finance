"""A refund in the month it went out (Chava 15.12).

Chava: "למה מופיע במנדיי החזרים בדצמבר ע"ס 3900 בלבד? החודש היו כבר החזרים ע"ס 39300 שח כולל מעמ לסטודנטים ... זה צריך
להיות תואם ברגע שאני מעדכנת שהכסף הוחזר". The desk filed a payment, its refund too, under the month the money came in
("תאריך תקבול", else the day the row was made), so of the ten refunds marked on 15.12 December showed only the one paid in
December. Read live that day: 11 rows of Student Charge hold a "תאריך החזר" in December, 39,650 ₪; the 10 of 15.12 are her
39,300, and one of them was paid in December.

The rule now (app/desk/view.py `in_period`, `counts_in`, `counts_out`): a payment's money has two dates. What came in is in
the month of its "תאריך תקבול" (`month`); what went back in the month of its "תאריך החזר" (`refund_month`, the day monday's
automations stamp when the status turns "תשלום הוחזר" or "הוחזר חלקי"; without one, its payment's month, as every refund
marked before 01.09.2026). A period holds every payment one of the two falls in, each once and in its one state, and counts
in it only the money of its own months - the figures, the tiles, the list's totals, its Excel file, "לטיפול", the summary's
months and the page, every one by the same rule. The fixture is Chava's December in small: four refunds marked 15.12 on
payments of December, October, November and September, the 350 ₪ of 02.12 on a payment of June, a refund with no date
(October's), a refund date on a status that says no refund went out (no refund month), a refund larger than its payment, and
a refund in January 2026 of a payment of November 2025, before the summary's table."""
from __future__ import annotations

import copy
import json
import shutil
import subprocess
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app.desk import books as db
from app.desk import export as fx
from app.desk import summary as sm
from app.desk import view as fd
from tests.desk_fixtures import D, sc, snap

DAY = date(2026, 12, 15)
NODE = shutil.which("node")
PAGE = Path(__file__).resolve().parents[1] / "frontend" / "finance.js"
needs_node = pytest.mark.skipif(NODE is None, reason="node is not installed")


def rows() -> list:
    return [
        sc(1, st="4", paid="4000", refund="3900", refund_date="2026-12-15", paid_date="2026-12-01"),   # both in December
        sc(2, st="4", paid="4000", refund="4000", refund_date="2026-12-15", paid_date="2026-10-07"),
        sc(3, st="4", paid="4000", refund="3900", refund_date="2026-12-15", paid_date="2026-11-03"),
        sc(4, st="4", paid="4000", refund="3900", refund_date="2026-12-15", created="2026-09-25T09:00:00Z"),  # dated by its making
        sc(5, st="4", paid="350", refund="350", refund_date="2026-12-02", created="2026-06-16T09:00:00Z"),
        sc(6, st="5", paid="4000", refund="3900", paid_date="2026-10-11"),          # no "תאריך החזר": its payment's month
        sc(7, st="1", paid="4000", paid_date="2026-12-03"),
        sc(9, st="1", paid="1000", paid_date="2026-10-20", refund_date="2026-12-10"),   # "שולם": nothing went back
        sc(10, st="4", paid="1000", refund="1500", refund_date="2026-12-05", paid_date="2026-11-20"),  # more than was paid
        sc(11, st="4", paid="2000", refund="2000", refund_date="2026-01-10", paid_date="2025-11-05"),  # before the table
    ]


def built() -> dict:
    return fd.build_view(snap(rows()), DAY)


def period(v: dict, key: str) -> dict:
    return next(p for p in v["b2c"]["periods"] if p["key"] == key)


def ids(rs) -> set:
    return {r["id"] for r in rs}


def test_a_refund_is_in_the_month_of_its_refund_date_and_what_came_in_in_the_month_it_came_in():
    v = built()
    by = {r["id"]: r for r in v["b2c"]["rows"]}
    assert {k: (by[k]["month"], by[k]["refund_month"]) for k in ("1", "2", "4", "6", "7", "9", "11")} == {
        "1": ("2026-12", "2026-12"), "2": ("2026-10", "2026-12"), "4": ("2026-09", "2026-12"),
        "6": ("2026-10", "2026-10"), "7": ("2026-12", ""), "9": ("2026-10", ""), "11": ("2025-11", "2026-01")}
    dec = period(v, "2026-12")
    assert ids(fd.filter_b2c(v["b2c"], "", "2026-12", "")) == {"1", "2", "3", "4", "5", "7", "10"}
    assert (dec["count"], dec["money_in"], dec["refunded"]) == (7, D("8000"), D("17050"))   # 1 and 7 came in; six refunds
    octo = period(v, "2026-10")
    assert ids(fd.filter_b2c(v["b2c"], "", "2026-10", "")) == {"2", "6", "9"}
    assert (octo["count"], octo["money_in"], octo["refunded"]) == (3, D("9000"), D("3900"))   # 2's refund is December's
    # a refund date on "שולם" is a flag, not a refund: the row is October's only
    assert "refund_date_on_status" in by["9"]["flags"] and "9" not in ids(fd.filter_b2c(v["b2c"], "", "2026-12", ""))
    # the VAT period of November and December holds both months' money, each payment once
    vat = period(v, "2026-11+2026-12")
    assert (vat["count"], vat["money_in"], vat["refunded"]) == (7, D("13000"), D("17050"))


def test_chavas_december_its_refunds_marked_this_month_are_this_months_whatever_month_they_were_paid_in():
    """Before 15.12 the December tile "החזר בוצע" held the one refund paid in December, 3,900 - as Chava's screen did.
    It holds the five marked in December now, 16,050, and the list's "הוחזרו" every refund of the month, 17,050 (the one
    larger than its payment is "חריג, לבדיקה", counted at what was paid)."""
    v = built()
    before = sum((r["refunded"] for r in v["b2c"]["rows"] if r["month"] == "2026-12" and r["state"] == "refunded"), D(0))
    assert before == D("3900")
    tile = period(v, "2026-12")["states"]["refunded"]
    assert (tile["count"], tile["money"], tile["refunded"]) == (5, D("16050"), D("16050"))
    assert period(v, "2026-12")["states"]["exception"]["refunded"] == D("1000")
    assert fd.list_totals("b2c", fd.filter_b2c(v["b2c"], "", "2026-12", ""))["refunded"] == D("17050")


def test_every_period_ties_its_tiles_its_list_its_totals_and_its_tasks_and_every_amount_is_in_one_month():
    v = built()
    b2c, months = v["b2c"], [p for p in v["b2c"]["periods"] if p["kind"] == "month"]
    for p in b2c["periods"]:
        states = p["states"]
        assert sum(s["count"] for s in states.values()) == p["count"], p["key"]
        for f in ("money_in", "refunded"):
            assert sum((s[f] for s in states.values()), D(0)) == p[f], (p["key"], f)
        listed = fd.filter_b2c(b2c, "", p["key"], "")
        assert len(listed) == p["count"]
        assert {k: t for k, t in fd.list_totals("b2c", listed).items() if k != "credit_approved"} == \
            {"money_in": p["money_in"], "refunded": p["refunded"]}, p["key"]
        for key, spec in fd.B2C_STATES.items():
            one = fd.filter_b2c(b2c, key, p["key"], "")
            t = fd.list_totals("b2c", one)
            assert (len(one), t["money_in"], t["refunded"]) == \
                (states[key]["count"], states[key]["money_in"], states[key]["refunded"]), (p["key"], key)
            assert t[spec["money"]] == states[key]["money"], (p["key"], key)
        # "לטיפול" of the period, as the books' part counts it and as the list holds it
        assert db._tasks_of(b2c["rows"], p["months"]) == len(fd.filter_b2c(b2c, "tasks", p["key"], "")), p["key"]
    # each amount is in exactly one month: the months add up to the whole
    whole = period(v, "")
    for f in ("money_in", "refunded"):
        assert sum((p[f] for p in months), D(0)) == whole[f], f
    assert whole["refunded"] == sum((r["refunded"] for r in b2c["rows"]), D(0))
    assert db._tasks_of(b2c["rows"], ["2026-12"]) == 1        # 10, a refund larger than its payment, in December too


def test_a_periods_excel_file_leaves_the_other_periods_amounts_empty_and_says_so():
    v = built()
    heads = [c[0] for c in fx.B2C_COLUMNS]
    paid_at, back_at = heads.index("סכום ששולם"), heads.index(fd.REFUNDED_WORD)

    def file(state, key):
        listed = fd.filter_b2c(v["b2c"], state, key, "")
        b = fx.b2c_book(listed, {"taken_at": "x"})
        return listed, b["sheets"][0]["rows"], [p[0] for p in b["sheets"][1]["pairs"]]

    listed, cells, said = file("", "2026-12")
    by = {r["id"]: c for r, c in zip(listed, cells)}
    assert by["2"][paid_at] is None and by["2"][back_at] == D("4000")     # paid in October, refunded in December
    assert by["1"][paid_at] == D("4000") and by["1"][back_at] == D("3900")
    assert sum((c[paid_at] for c in cells if c[paid_at] is not None), D(0)) == D("8000")
    assert sum((c[back_at] for c in cells if c[back_at] is not None), D(0)) == D("17050")
    assert fx.PERIOD_SAID[0] in said
    listed, cells, _said = file("refunded", "2026-10")
    by = {r["id"]: c for r, c in zip(listed, cells)}
    assert by["2"][back_at] is None and by["2"][paid_at] == D("4000") and by["6"][back_at] == D("3900")
    # with no period, every amount, and no word of periods
    listed, cells, said = file("", "")
    assert all(c[back_at] is not None for r, c in zip(listed, cells) if r["refunded"])
    assert fx.PERIOD_SAID[0] not in said


def test_the_summary_counts_the_students_refunds_in_their_months_and_says_what_is_outside_the_table():
    v = built()
    s = v["summary"]
    students = {m["key"]: m["students"] for m in s["months"]}
    assert students["2026-12"] == sm.ex_vat(D("8000") - D("17050"))
    assert students["2026-10"] == sm.ex_vat(D("9000") - D("3900"))
    assert students["2026-06"] == sm.ex_vat(D("350")) and students["2026-01"] == sm.ex_vat(D("-2000"))
    # 11 came in in November 2025, before the table: its money in is said apart, once; its refund is January's
    earlier = next(o for o in s["months_outside"] if o["key"] == "earlier")
    assert (earlier["students"], earlier["count"]) == (sm.ex_vat(D("2000")), 1)
    # a month cut of December: its students' money the same
    cut = sm.build_summary(v["b2c"]["rows"], v["b2c"]["periods"], v["b2b"]["rows"], v["b2c"].get("cohorts"), DAY,
                           cut=("2026-12", "2026-12"))
    assert [m["students"] for m in cut["months"]] == [sm.ex_vat(D("8000") - D("17050"))]


def test_a_refund_with_no_refund_date_stays_in_its_payments_month_and_moves_with_it():
    """Every refund marked before the column existed (01.09.2026, MON-81) has no "תאריך החזר": it stays where it was."""
    v = built()
    six = next(r for r in v["b2c"]["rows"] if r["id"] == "6")
    assert six["refund_date"] == "" and six["refund_month"] == six["month"] == "2026-10"
    # with neither date typed, both are the day the row was made, in Israel's time: 22:30 UTC on 31.08 is 01:30 on 01.09
    made = fd.build_view(snap([sc(6, st="5", paid="4000", refund="3900", created="2026-08-31T22:30:00Z")]), DAY)
    assert [(r["date"], r["month"], r["refund_month"]) for r in made["b2c"]["rows"]] == [("2026-09-01", "2026-09", "2026-09")]


# ---- the page (node) ----------------------------------------------------------------------------------------------------
RUN = """
const vm = require("vm"), fs = require("fs");
global.window = {};
vm.runInThisContext(fs.readFileSync(process.argv[1], "utf8"));
const input = JSON.parse(fs.readFileSync(0, "utf8"));
const F = window.FinanceDesk;
console.log(JSON.stringify(input.cases.map(c => F._scFilter(input.rows, input.b2c, c[0], c[1], c[2]).map(r => r.id))));
"""


def as_sent(v: dict) -> dict:
    return json.loads(json.dumps(fd.json_safe(fd.visible_part(v, True, True)), ensure_ascii=False))


@needs_node
def test_the_page_lists_the_same_payments_as_the_server_in_every_period():
    v = as_sent(built())
    b2c = v["b2c"]
    cases = [[s, p["key"], q] for p in b2c["periods"] for s in ["", "tasks"] + list(fd.B2C_STATES) for q in ("", "4000")]
    out = subprocess.run([NODE, "-e", RUN, str(PAGE)], input=json.dumps({"rows": b2c["rows"], "b2c": b2c, "cases": cases}),
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    server = built()["b2c"]
    assert json.loads(out.stdout) == [[r["id"] for r in fd.filter_b2c(server, s, p, q)] for s, p, q in cases]


@needs_node
def test_the_page_draws_an_amount_of_another_period_grey_saying_where_it_is_counted():
    from tests.desk_page_view import answer
    from tests.test_desk_page import cells_of, drive, heads_of, world

    v = as_sent(built())
    show = lambda state, key, q="": {"show": {"tab": "b2c", "query": q, "sc": {"state": state, "period": key, "open": {}}}}
    got = drive(answer(v), [show("", "2026-12"), show("refunded", "2026-10"), show("", ""), show("", "2026-12", "תלמיד/ה 2")],
                monday=world(), today="2026-12-15")
    dec, octo, every, searched = [s["html"] for s in got["steps"]]
    grey = '<span class="fin-subtle fin-otherp" title="%s ב%s: נספר שם, לא בתקופה שנבחרה">'
    assert cells_of(dec, "2")["received"].startswith(grey % ("התקבל", "אוקטובר 2026"))
    assert "fin-otherp" not in cells_of(dec, "1")["received"] and "fin-otherp" not in cells_of(dec, "2").get("refunded", "")
    assert cells_of(octo, "2")["refunded"].startswith(grey % ("הוחזר", "דצמבר 2026"))
    assert "fin-otherp" not in cells_of(octo, "6")["refunded"]
    # the list of the period shows its refunds beside what came in, so a payment listed for its refund says why it is there
    assert "הוחזרו" in heads_of(dec) and cells_of(dec, "2")["period_refunded"] == "<bdi class=\"fin-nw\">4,000.00 ₪</bdi>"
    assert cells_of(dec, "7")["period_refunded"] == '<span class="fin-subtle">-</span>'
    # no period chosen, or a search (over every period): every amount as it is, and the list's own columns
    assert "fin-otherp" not in every and "fin-otherp" not in searched
    assert "הוחזרו" not in heads_of(every) and "הוחזרו" not in heads_of(searched)


@needs_node
def test_a_guessed_refund_keeps_its_asterisk_when_it_is_grey():
    from tests.desk_page_view import answer
    from tests.test_desk_page import cells_of, drive, world

    v = fd.build_view(snap([sc(12, st="4", paid="500", refund="", refund_date="2026-12-09", paid_date="2026-11-11")]), DAY)
    got = drive(answer(as_sent(v)), [{"show": {"tab": "b2c", "sc": {"state": "refunded", "period": "2026-11", "open": {}}}}],
                monday=world(), today="2026-12-15")
    cell = cells_of(got["steps"][0]["html"], "12")["refunded"]
    assert "fin-otherp" in cell and "*</span>" in cell


def test_the_written_date_moves_a_refund_without_a_refund_date_with_its_payment():
    """D4 writes "תאריך תקבול" from the page, which files the row under its new month at once (applyWritten): a refund
    with no "תאריך החזר" is in its payment's month, so it moves with it, as the next reading will file it."""
    code = PAGE.read_text(encoding="utf-8")
    at = code.index("row.month = row.paid_date.slice(0, 7);")
    assert "if (row.refund_month && !row.refund_date) { row.refund_month = row.month; }" in code[at:at + 300]


def test_the_legend_and_the_summary_say_which_date_counts():
    legend = dict(fd.LEGEND["b2c"])
    said = legend["%s · %s" % (fd.RECEIVED_WORD, fd.REFUNDED_WORD)]
    assert "לפי תאריך תקבול" in said and "לפי תאריך החזר" in said and "באפור" in said
    assert "וגם תקבולים שהוחזרו בה" in legend["הכל"]
    assert "ההחזרים לפי תאריך ההחזר" in sm.CUT_STUDENTS_SAID
    assert "—" not in said + legend["הכל"] + sm.CUT_STUDENTS_SAID + fx.PERIOD_SAID[1]
