"""The summary tab, the server half (02.12; app/desk/summary.py, the build contract of the day and the spec
docs/design/finance-desk-summary-tab-spec.md version 2): every rule of the module's docstring with its test, on readings in
the reading's shape. Every number ties - to the two tabs' own figures on the same reading, to the sum of its parts (the
boxes, the ranges, the months, the companies), and to an oracle that reads the contract's definitions off the view's rows
- including the edges: a partly paid charge with and without its paid amount, a charge in "חריג, לבדיקה", no demand day,
terms the desk does not count by, rows of an earlier year and of a later month, the voucher track's charges, the cohorts
unread or crashed, the part's own failure, the books current, held or missing; and the gate, the legend, the usage words.
Fixtures are synthetic: invented names, no ID number."""
from __future__ import annotations

import json
import logging
import random
import re
from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pytest

from app.desk import books as db
from app.desk import cohorts as ch
from app.desk import summary as sm
from app.desk import usage
from app.desk import view as fd
from tests.desk_fixtures import TODAY, acct, b2, deal, reading_of, sc, served, snap
from tests.test_desk import SC, desk, session_token  # noqa: F401 - `desk` is the fixture
from tests.test_desk_cohorts import coh, enr

D = Decimal
ROOT = Path(__file__).resolve().parents[1]


def ex(x) -> Decimal:
    """The contract's one conversion, written here again: divided by 1.18, to the agora, half up."""
    return (D(x) / D("1.18")).quantize(D("0.01"), rounding=ROUND_HALF_UP)


def charge(id_, billing="6", payment="2", amount="1000", account="A1", demand="2026-10-01", invoice="55", paid="",
           course="", month="", deal_="D1"):
    """A B2B Charge row: "מצב חיוב" and "סטטוס תשלום" by index, its amount before VAT, its demand day, its "B2B2C Month"
    and its "קוד קורס"."""
    r = b2(id_, billing=billing, payment=payment, amount=amount, account=account, deal=deal_, due=demand,
           invoice=invoice, paid=paid)
    r[fd.B2["course"]] = course
    r[fd.B2["month"]] = month
    return r


ACCOUNTS = [acct("A1", "שוטף+30"), acct("A2"), acct("A3", "אחר"), acct("A4", "שוטף+60"), acct("A5", "שוטף")]
DEALS = [deal("D1")]

# every edge of the contract on one reading (the desk's day: TODAY, 9.11.2026)
B2_ROWS = [
    charge(1, demand="2026-09-10", invoice="501"),                                   # billed, unpaid, due 30.10: overdue
    charge(2, payment="0", amount="10000", paid="5900", account="A2", demand="2026-10-05", invoice="502"),  # partial
    charge(3, payment="0", amount="2000", demand="2026-10-15", invoice="503"),       # partial, its paid amount not typed
    charge(4, payment="1", amount="3000", demand="2026-10-20", invoice="504"),       # paid: revenue only
    charge(5, amount="4000", account="A4", demand="2026-11-02", invoice="505"),      # open, due 29.01.2027
    charge(6, amount="250", demand="", invoice="506"),                               # billed with no demand day, no month
    charge(7, amount="300", demand="", invoice="", month="2026-08"),                 # no demand, its B2B2C Month: August
    charge(8, amount="400", demand="2026-12-15", invoice="508"),                     # billed before its demand day
    charge(9, payment="0", amount="500", paid="295", account="A2", demand="2026-12-01", invoice="509"),  # both: exception
    charge(10, amount="", demand="2026-09-01", invoice="510"),                       # billed, no amount: exception
    charge(11, billing="1", amount="700", demand="2026-11-20", invoice=""),          # "לחיוב החודש"
    charge(12, billing="0", amount="800", demand="2026-12-20", invoice=""),          # "לחיוב בחודש הבא ואילך"
    charge(13, billing="9", amount="900", account="A3", demand="", invoice=""),      # "ממתין לנתונים" with an amount
    charge(14, billing="7", amount="", account="A3", demand="", invoice=""),         # "ממתין לנתונים" with none
    charge(15, billing="7", amount="1200", account="A3", demand="", invoice="", course="A700"),   # a voucher cohort's
    charge(16, billing="2", amount="999", account="A5", demand="2026-10-01"),        # cancelled
    charge(17, amount="1500", account="A2", demand="2025-11-01", invoice="517"),     # an earlier year's debt
    charge(18, amount="600", account="", deal_="", demand="2026-10-10", invoice="518"),   # no company
    charge(19, payment="31", amount="350", demand="2026-10-01", invoice="519"),      # a payment label the desk does not know
    charge(20, billing="1", amount="650", account="A4", demand="2026-10-10", invoice=""),  # to bill, its demand day passed
    charge(21, payment="1", amount="5000", account="A5", demand="2025-06-01", invoice="521"),  # paid, an earlier year
    charge(22, amount="200", account="A3", demand="2026-11-05", invoice="522"),      # "אחר": due on the demand day
    # the review of 02.12: not billed yet, with an amount, in "חריג, לבדיקה" - in no sum, said in a note of their own
    charge(23, billing="1", payment="1", amount="2345", demand="2026-11-25", invoice=""),   # "שולם" before "חויב"
    charge(24, billing="0", payment="31", amount="3456", demand="2026-12-10", invoice=""),  # a label the desk does not know
]
SC_ROWS = [
    sc(1, paid="1180", paid_date="2026-01-15"),
    sc(2, paid="2360", paid_date="2026-11-03"),
    sc(3, st="4", paid="1180", refund="1180", refund_date="2026-11-05", paid_date="2026-10-01"),
    sc(4, st="5", paid="2360", refund="1180", paid_date="2026-10-02"),
    sc(5, paid="1180", paid_date="2025-12-20"),                                       # an earlier year
    sc(6, receipt="0", paid="590", paid_date="2026-11-01"),                           # the receipts' queue
    sc(7, credit_approved="236", paid="1180", paid_date="2026-09-10"),                # a refund to execute
    sc(8, st="0", paid="", receipt="0"),
    sc(9, receipt="0", paid="118", created="2026-10-20T10:00:00Z"),                   # the queue's oldest, by its making
    sc(10, paid="2000", enr=["E1"], paid_date="2026-08-01"),                          # a voucher student's deposit
    sc(11, paid="1180", paid_date="2026-12-15"),                                      # a month after the desk's (a cheque)
]
# two voucher students in two parts (the review of 02.12): the balance and its approved part are two numbers
COHORTS = [coh("C1", "A700", price="10,000", roster=["E1", "E2"])]
ENROLLMENTS = [enr("E1", "C1", voucher="1"), enr("E2", "C1", voucher="0")]


def reading(b2_rows=B2_ROWS, sc_rows=SC_ROWS, cohorts=COHORTS, enrollments=ENROLLMENTS, accounts=ACCOUNTS, **over):
    s = snap(list(sc_rows), list(b2_rows), cohorts=list(cohorts), enrollments=list(enrollments), deals=DEALS,
             accounts=list(accounts))
    s.update(over)
    return s


def built(today=TODAY, **kw) -> dict:
    return fd.build_view(reading(**kw), today)


def part(today=TODAY, **kw) -> dict:
    return built(today, **kw)["summary"]


def cust(s: dict, key: str) -> dict:
    return next(c for c in s["customers"] if c["key"] == key)


def inv(s: dict, row_id) -> dict:
    return next(i for c in s["customers"] for i in c["invoices"] if i["id"] == str(row_id))


# ---- an oracle: the contract's definitions, read off the view's rows -------------------------------------------------
MONTH = re.compile(r"20\d{2}-(?:0[1-9]|1[0-2])")


def month_of(r: dict) -> str:
    if r["demand"]:
        return r["demand"][:7]
    m = (r["month"] or "").strip()
    return m if MONTH.fullmatch(m) else ""


def debt_of(r: dict) -> Decimal:
    if r["billing_idx"] != "6" or r["bucket"] == "cancelled":
        return D(0)
    if r["bucket"] == "unpaid":
        return r["open_money"]
    if r["bucket"] == "partial":
        if r["balance"] is not None:
            return ex(r["balance"])
        if r["paid_so_far"] is None and r["amount_known"]:
            return r["amount"]
    return D(0)


def box_of(due: str, today: date) -> str:
    if not due:
        return "no_date"
    d = date.fromisoformat(due)
    if d < today:
        return "late"
    later = (d.year - today.year) * 12 + d.month - today.month
    return {0: "m0", 1: "m1", 2: "m2"}.get(later, "later")


def oracle(v: dict, today: date) -> dict:
    """What the contract says each figure is, from the view's rows and periods alone."""
    months = ["%d-%02d" % (today.year, m) for m in range(1, today.month + 1)]
    cohorts = v["b2c"]["cohorts"]
    codes = {x["code"] for x in cohorts["cohorts"]} if cohorts["state"] == "ok" else set()
    live = [r for r in v["b2b"]["rows"] if r["bucket"] != "cancelled"]
    by_customer = v["b2b"]["by_customer"]

    def key_of(r: dict) -> str:
        """Rule 11: an account the reading did not return (no billing details of its own) is "ללא חברה"."""
        return "none" if by_customer[r["account_id"]]["billing"] is None else r["account_id"]
    revenue = {m: D(0) for m in months}
    opened, late = {m: D(0) for m in months}, {m: D(0) for m in months}
    debts, boxes = [], defaultdict(lambda: [D(0), 0])
    to_be, to_be_rows, excluded = D(0), [], 0
    voucher_billed, not_billed = [D(0), 0], 0
    for r in live:
        m = month_of(r)
        named = bool(set(re.findall(r"A[0-9]{3}", r["course"])) & codes)
        if r["billing_idx"] == "6" and r["amount_known"] and m in revenue:
            revenue[m] += r["amount"]
        if r["state"] == "exception" and r["billing_idx"] != "6" and r["amount_known"]:
            not_billed += 1
        debt = debt_of(r)
        if debt and named:
            voucher_billed[0] += debt
            voucher_billed[1] += 1
        if debt:
            debts.append((r, debt))
            box = box_of(r["due"], today)
            boxes[box][0] += debt
            boxes[box][1] += 1
            if m in opened:
                opened[m] += debt
                late[m] += debt if box == "late" else 0
        if r["state"] in ("to_bill", "planned", "pending"):
            if named:
                excluded += 1
            elif r["amount_known"]:
                to_be += r["amount"]
                to_be_rows.append(r)
    students = {}
    for p in v["b2c"]["periods"]:
        if p["kind"] == "month" and p["key"] in revenue:
            students[p["key"]] = ex(p["money_in"] - p["refunded"])
    keys = {key_of(r) for r, _d in debts} | {key_of(r) for r in to_be_rows} | {
        key_of(r) for r in live if r["billing_idx"] == "6" and r["amount_known"] and month_of(r) in revenue}
    # the students' money outside the year: each month's own, converted once; and the payments of no month, once
    converted = {p["key"]: ex(p["money_in"] - p["refunded"]) for p in v["b2c"]["periods"] if p["kind"] == "month"}
    undated = [r for r in v["b2c"]["rows"] if not r.get("month")]
    apart = {"earlier": sum((x for k, x in converted.items() if k < months[0]), D(0)),
             "later": sum((x for k, x in converted.items() if k > months[-1]), D(0)),
             "no_month": ex(sum((r["money_in"] - r["refunded"] for r in undated), D(0)))}
    return {"months": months, "revenue": revenue, "students": students, "open": opened, "late": late, "debts": debts,
            "boxes": boxes, "to_be": to_be, "to_be_rows": to_be_rows, "excluded": excluded, "keys": keys,
            "key_of": key_of, "voucher_billed": voucher_billed, "not_billed": not_billed, "apart": apart, "live": live}


def assert_ties(v: dict, today: date) -> None:
    """Every tie and invariant of the contract's §4, for one view."""
    s, o = v["summary"], oracle(v, today)
    assert s["state"] == "ok" and s["year"] == today.year and s["today"] == today.isoformat()
    # the months: each the oracle's, the year the sum of its months, its current month the last
    assert [m["key"] for m in s["months"]] == o["months"] and [m["now"] for m in s["months"]] == [False] * (
        len(o["months"]) - 1) + [True]
    for m in s["months"]:
        assert m["b2b"] == o["revenue"][m["key"]] and m["students"] == o["students"].get(m["key"], D(0)), m["key"]
        assert m["total"] == m["b2b"] + m["students"] and m["open"] == o["open"][m["key"]], m["key"]
        assert m["late"] == o["late"][m["key"]], m["key"]
    for k in ("b2b", "students", "total", "open", "late"):
        assert s["months_total"][k] == sum((m[k] for m in s["months"]), D(0)), k
    r = s["revenue"]
    assert (r["total"], r["b2b"], r["students"]) == (s["months_total"]["total"], s["months_total"]["b2b"],
                                                     s["months_total"]["students"])
    assert r["month"] == s["months"][-1]["total"]
    # the debts: the companies' "יתרה פתוחה" and the partly paid remainders, every one in one box, one month line
    partial = sum((d for row, d in o["debts"] if row["bucket"] == "partial"), D(0))
    debts = s["debts"]
    assert debts["money"] == v["b2b"]["open"] + partial == sum((d for _r, d in o["debts"]), D(0))
    assert debts["invoices"] == len(o["debts"])
    assert [b["key"] for b in s["buckets"]] == list(sm.BUCKETS)
    for b in s["buckets"]:
        assert (b["money"], b["count"]) == tuple(o["boxes"].get(b["key"], [D(0), 0])), b["key"]
    assert sum((b["money"] for b in s["buckets"]), D(0)) == debts["money"]
    assert sum(b["count"] for b in s["buckets"]) == debts["invoices"]
    assert s["buckets"][0]["money"] == debts["late"]
    assert s["months_total"]["open"] + sum((x["open"] for x in s["months_outside"]), D(0)) == debts["money"]
    assert s["months_total"]["late"] + sum((x["late"] for x in s["months_outside"]), D(0)) == debts["late"]
    billed = [x for x in v["b2b"]["rows"] if x["billing_idx"] == "6" and x["amount_known"]]
    assert s["months_total"]["b2b"] + sum((x["b2b"] for x in s["months_outside"]), D(0)) == sum(
        (x["amount"] for x in billed), D(0))
    # what is to be demanded, by its month, and the expected
    assert s["to_be"] == {"money": o["to_be"], "count": len(o["to_be_rows"])}
    assert sum((x["money"] for x in s["to_be_months"]), D(0)) == s["to_be"]["money"]
    assert sum(x["count"] for x in s["to_be_months"]) == s["to_be"]["count"]
    assert s["notes"]["voucher_excluded"] == o["excluded"]
    assert s["notes"]["exception_not_billed"] == o["not_billed"]
    vin = s["vouchers"]["state"] == "ok"
    vb = {"money": o["voucher_billed"][0], "count": o["voucher_billed"][1]}
    assert s["expected"] == {"money": debts["money"] + s["to_be"]["money"] + (s["vouchers"]["money"] - vb["money"] if vin else 0),
                             "vouchers_in": vin, "voucher_billed": vb}
    assert s["notes"]["voucher_billed"] == vb["count"] and (vin or not vb["count"])
    # the vouchers are the cohorts' own balance and its approved part, converted once each (the review of 02.12)
    if vin:
        totals = v["b2c"]["cohorts"]["totals"]
        assert (s["vouchers"]["money"], s["vouchers"]["approved"]) == (ex(totals["balance"]), ex(totals["part_approved"]))
    # the students' money outside the year, each line from its own months (the review of 02.12: the later one was untested)
    for x in s["months_outside"]:
        assert x["students"] == o["apart"][x["key"]] and x["total"] == x["b2b"] + x["students"], x["key"]
        assert s["revenue"][x["key"]]["money"] == x["total"], x["key"]
    # every contiguous range, for every company and for all
    _ranges_tie(s["ranges"]["*"], s["buckets"])
    assert s["ranges"]["*"]["late:no_date"] == {"money": debts["money"], "count": debts["invoices"]}
    # the companies: listed by the rule, each tied in itself, and together the totals
    assert {c["key"] for c in s["customers"]} == o["keys"] and set(s["ranges"]) == o["keys"] | {"*"}
    assert debts["customers"] == sum(1 for c in s["customers"] if c["count"])
    for c in s["customers"]:
        assert sum((i["money"] for i in c["invoices"]), D(0)) == c["money"] and len(c["invoices"]) == c["count"]
        assert sum((b["money"] for b in c["buckets"].values()), D(0)) == c["money"]
        assert c["late"] == c["buckets"]["late"]["money"] and c["expected"] == c["money"] + c["to_be"]
        assert c["months_total"]["open"] + sum((x["open"] for x in c["months_outside"]), D(0)) == c["money"]
        assert c["revenue"] == c["months_total"]["b2b"]
        assert [i["due"] or "~" for i in c["invoices"]] == sorted(i["due"] or "~" for i in c["invoices"])
        boxes = [dict(c["buckets"][k], key=k) for k in sm.BUCKETS]
        _ranges_tie(s["ranges"][c["key"]], boxes)
        for key, cell in s["ranges"][c["key"]].items():   # and straight from the invoices
            first, last = key.split(":")
            run = sm.BUCKETS[sm.BUCKETS.index(first):sm.BUCKETS.index(last) + 1]
            mine = [i for i in c["invoices"] if i["bucket"] in run]
            assert cell == {"money": sum((i["money"] for i in mine), D(0)), "count": len(mine)}, (c["key"], key)
    for k, total in (("money", debts["money"]), ("revenue", r["b2b"]), ("to_be", s["to_be"]["money"])):
        assert sum((c[k] for c in s["customers"]), D(0)) == total, k
    assert sum(c["count"] for c in s["customers"]) == debts["invoices"]
    for b in s["buckets"]:
        assert sum((c["buckets"][b["key"]]["money"] for c in s["customers"]), D(0)) == b["money"]
    for i, m in enumerate(s["months"]):
        for k in ("b2b", "open", "late"):
            assert sum((c["months"][i][k] for c in s["customers"]), D(0)) == m[k], (m["key"], k)
    for i, x in enumerate(s["months_outside"]):
        for k in ("open", "late"):    # every debt's company is listed; a company of an earlier year's revenue alone is not
            assert sum((c["months_outside"][i][k] for c in s["customers"]), D(0)) == x[k], (x["key"], k)
        apart = [row for row in billed if _where(month_of(row), o["months"]) == x["key"]]
        assert x["b2b"] == sum((row["amount"] for row in apart), D(0)), x["key"]
        assert sum((c["months_outside"][i]["b2b"] for c in s["customers"]), D(0)) == sum(
            (row["amount"] for row in apart if o["key_of"](row) in o["keys"]), D(0)), x["key"]
    every = [i["id"] for c in s["customers"] for i in c["invoices"]]
    assert sorted(every) == sorted(row["id"] for row, _d in o["debts"])          # each debt once, under its company
    # rule 11: one company per key, never two of one name; each line opens its one account, and each invoice its own
    rows = {r["id"]: r for r in o["live"]}
    assert len({c["name"] for c in s["customers"]}) == len(s["customers"])
    for c in s["customers"]:
        ids = {r["account_id"] for r in o["live"] if o["key_of"](r) == c["key"]}
        assert c["opens"] == (next(iter(ids)) if len(ids) == 1 else ""), c["key"]
        assert all(i["account"] == rows[i["id"]]["account_id"] and o["key_of"](rows[i["id"]]) == c["key"]
                   for i in c["invoices"]), c["key"]


def _where(month: str, months: list) -> str:
    return "no_month" if not month else "earlier" if month < months[0] else "later" if month > months[-1] else "year"


def _ranges_tie(ranges: dict, boxes: list) -> None:
    keys = [b["key"] for b in boxes]
    assert len(ranges) == 21
    for i, first in enumerate(keys):
        for j in range(i, len(keys)):
            run = boxes[i:j + 1]
            assert ranges["%s:%s" % (first, keys[j])] == {"money": sum((b["money"] for b in run), D(0)),
                                                          "count": sum(b["count"] for b in run)}


# ---- 1. the whole reading: every tie --------------------------------------------------------------------------------
def test_every_figure_ties_to_the_tabs_and_to_its_parts_on_the_readings_every_edge():
    v = built()
    assert v["checks"]["ok"] is True and v["tabs"] == {"b2c": True, "b2b": True, "summary": True}
    assert_ties(v, TODAY)
    s = v["summary"]
    # the numbers of this reading, by hand (before VAT)
    assert s["months"][9]["b2b"] == D("2000") + D("10000") + D("3000") + D("600") + D("350")   # October: 3, 2, 4, 18, 19
    assert s["months"][9]["students"] == ex(D("3540") + D("118") - D("2360"))               # 3, 4 and 9
    assert s["debts"]["money"] == D(
        "1000") + D("5000.00") + D("2000") + D("4000") + D("250") + D("300") + D("400") + D("250.00") + D("1500") + D(
        "600") + D("200")
    assert s["to_be"] == {"money": D("700") + D("800") + D("900") + D("650"), "count": 4}


def test_the_sums_tie_through_random_readings():
    """Random charges and payments, every edge mixed, on three desk days (one in January): every tie holds."""
    rng = random.Random(202612)
    for today in (TODAY, date(2026, 12, 2), date(2027, 1, 3)):
        for _round in range(6):
            accounts = [acct("R%d" % i, rng.choice(["", "שוטף", "שוטף+30", "שוטף+45", "שוטף+60", "אחר", "60 יום"]))
                        for i in range(6)]
            rows = []
            for i in range(60):
                billing = rng.choice(["6", "6", "6", "0", "1", "2", "7", "9", "", "44"])
                payment = rng.choice(["2", "1", "0", "", "31"])
                demand = rng.choice(["", "2025-%02d-%02d" % (rng.randint(1, 12), rng.randint(1, 28)),
                                     "2026-%02d-%02d" % (rng.randint(1, 12), rng.randint(1, 28)),
                                     "2027-%02d-15" % rng.randint(1, 4)])
                rows.append(charge(100 + i, billing=billing, payment=payment,
                                   amount=rng.choice(["", "0", "1000", "2500.50", "777.77", "-300"]),
                                   paid=rng.choice(["", "", "590", "1180", "99999"]),
                                   # R9: an account the reading does not return (rule 11, the review of 02.12)
                                   account=rng.choice(["R0", "R1", "R2", "R3", "R4", "R5", "", "R9"]), demand=demand,
                                   invoice=rng.choice(["", "601", "602, 603"]),
                                   month=rng.choice(["", "", "2026-05", "2025-12", "2026-13", "May"]),
                                   course=rng.choice(["", "", "A700", "A701, A700", "A800"])))
            payments = [sc(200 + i, st=rng.choice(["1", "1", "4", "5", "9", "0", "2"]),
                           paid=rng.choice(["1180", "590.5", "", "4000"]), refund=rng.choice(["", "", "100", "1180"]),
                           receipt=rng.choice(["0", "1", "2"]),
                           paid_date=rng.choice(["", "2025-12-31", "2026-%02d-10" % rng.randint(1, 12),
                                                 "2027-01-02"])) for i in range(25)]
            v = fd.build_view(reading(rows, payments, accounts=accounts), today)
            assert v["summary"]["state"] == "ok"
            assert_ties(v, today)


# ---- 2. the rules one by one --------------------------------------------------------------------------------------------
def test_debts_are_the_open_balance_plus_the_partly_paid_remainders_converted_once():
    s, v = part(), built()
    assert inv(s, 2)["money"] == ex(D("10000") * D("1.18") - D("5900")) == D("5000.00")
    assert (inv(s, 2)["partial"], inv(s, 2)["whole"]) == ("balance", D("10000"))
    assert s["debts"]["money"] - v["b2b"]["open"] == D("5000.00") + D("2000") + D("250.00")   # 2, 3 and 9 (exception)


def test_a_partly_paid_charge_without_its_paid_amount_counts_whole_and_is_said():
    s = part()
    assert (inv(s, 3)["money"], inv(s, 3)["partial"]) == (D("2000"), "unknown")
    assert s["notes"]["partial_unknown"] == 1
    assert any("לא הוקלד סכום ששולם" in x for x in s["notes_said"])


def test_a_charge_in_exception_counts_by_its_bucket_and_one_without_an_amount_by_none():
    s, v = part(), built()
    states = {r["id"]: r["state"] for r in v["b2b"]["rows"]}
    assert [states[str(i)] for i in (6, 8, 9, 10)] == ["exception"] * 4
    assert inv(s, 8)["money"] == D("400") and inv(s, 9)["money"] == D("250.00") and inv(s, 6)["money"] == D("250")
    assert not any(i["id"] == "10" for c in s["customers"] for i in c["invoices"])    # billed, no amount: no debt
    assert s["notes"]["no_amount"] == 2                                              # 10 and 14 (15 is a voucher's)


def test_a_billed_charge_with_no_demand_day_has_no_date_and_its_month_falls_back_to_b2b2c_month():
    s = part()
    assert (inv(s, 6)["bucket"], inv(s, 6)["due"], inv(s, 6)["month"]) == ("no_date", "", "")
    assert inv(s, 6)["month_label"] == sm.NO_MONTH_WORD
    assert (inv(s, 7)["bucket"], inv(s, 7)["month"], inv(s, 7)["month_label"]) == ("no_date", "2026-08", "אוגוסט 2026")
    assert s["months"][7]["b2b"] == D("300") and s["months"][7]["open"] == D("300")         # August
    no_month = {x["key"]: x for x in s["months_outside"]}["no_month"]
    assert (no_month["b2b"], no_month["open"], no_month["count"]) == (D("250"), D("250"), 1)
    assert s["buckets"][5] == {"key": "no_date", "label": "ללא מועד", "money": D("550"), "count": 2}


def test_terms_not_counted_by_put_the_date_on_the_demand_day_and_are_said_beyond_the_tabs_flag():
    s, v = part(), built()
    assert (inv(s, 22)["due"], inv(s, 22)["terms"]) == ("2026-11-05", "")            # "אחר": the demand day
    assert (inv(s, 1)["due"], inv(s, 1)["terms"]) == ("2026-10-30", "שוטף+30")
    a3, a2, none = cust(s, "A3"), cust(s, "A2"), cust(s, "none")
    assert (a3["terms"], a3["terms_said"], a3["by_terms"]) == ("אחר", "אחר", False)
    assert (a2["terms"], a2["terms_said"], a2["by_terms"]) == ("", fd.NO_TERMS, False)
    assert (none["name"], none["terms_said"], none["by_terms"]) == ("ללא חברה", fd.NO_TERMS, False)
    assert (cust(s, "A1")["terms_said"], cust(s, "A1")["by_terms"]) == ("שוטף+30", True)
    # every debt whose date is its demand day: A2's three, "אחר"'s one and the one with no company - more than the flag
    assert s["notes"]["terms_missing"] == 5
    flagged = sum(1 for r in v["b2b"]["rows"] if "terms_missing" in r["flags"] and debt_of(r))
    assert flagged == 3 < s["notes"]["terms_missing"]


def test_past_due_holds_partial_remainders_and_exceptions_unlike_the_companies_overdue():
    s, v = part(), built()
    late = [i for c in s["customers"] for i in c["invoices"] if i["bucket"] == "late"]
    assert {i["state"] for i in late} >= {"overdue", "partial"}
    assert s["debts"]["late"] == sum((i["money"] for i in late), D(0)) > v["b2b"]["overdue"]
    assert all(i["days_late"] == (TODAY - date.fromisoformat(i["due"])).days for i in late)
    assert all(i["days_late"] is None for c in s["customers"] for i in c["invoices"] if i["bucket"] != "late")


def test_the_boxes_are_the_rest_of_this_month_the_next_two_and_later_labelled_by_month_and_year():
    s = part(today=date(2026, 12, 2))
    assert [(b["key"], b["label"]) for b in s["buckets"]] == [
        ("late", "כבר עבר"), ("m0", "דצמבר 2026"), ("m1", "ינואר 2027"), ("m2", "פברואר 2027"),
        ("later", "מאוחר יותר"), ("no_date", "ללא מועד")]
    assert inv(s, 5)["bucket"] == "m1"                                              # 29.01.2027
    assert sm.due_bucket("2026-12-02", date(2026, 12, 2)) == "m0" and sm.due_bucket("2026-12-01", date(2026, 12, 2)) == "late"
    assert sm.due_bucket("2027-03-01", date(2026, 12, 2)) == "later" and sm.due_bucket("", date(2026, 12, 2)) == "no_date"


def test_revenue_is_billed_charges_in_their_demand_month_and_the_students_net_per_month_converted_once():
    s, v = part(), built()
    periods = {p["key"]: p for p in v["b2c"]["periods"]}
    for m in s["months"]:
        p = periods.get(m["key"])
        assert m["students"] == (ex(p["money_in"] - p["refunded"]) if p else D(0)), m["key"]
    # the year is the sum of its months as shown - never one conversion of the year's whole
    assert s["revenue"]["students"] == sum((m["students"] for m in s["months"]), D(0))
    # a charge not billed is no revenue, its demand day come or not; a payment label unknown is billed all the same
    assert s["months"][9]["b2b"] == D("15950") and s["months"][10]["b2b"] == D("4000") + D("200")
    assert s["revenue"]["month"] == s["months"][10]["total"] == D("4200") + ex(D("2360") + D("590"))


def test_rows_of_an_earlier_year_and_of_a_later_month_are_said_apart_and_their_debts_are_still_debts():
    s = part()
    out = {x["key"]: x for x in s["months_outside"]}
    assert [x["key"] for x in s["months_outside"]] == ["earlier", "later", "no_month"]
    assert (out["earlier"]["label"], out["later"]["label"]) == ("לפני 2026", "אחרי נובמבר 2026")
    assert (out["earlier"]["b2b"], out["earlier"]["open"], out["earlier"]["students"]) == (D("6500"), D("1500"), D("1000.00"))
    assert out["earlier"]["count"] == 3 and s["notes"]["earlier"] == 3 == s["revenue"]["earlier"]["count"]
    assert s["revenue"]["earlier"]["money"] == D("7500.00")
    # a payment of a month after the desk's (a cheque of 15.12): said apart, its money converted once, never dropped
    assert (out["later"]["b2b"], out["later"]["open"], out["later"]["count"]) == (D("900"), D("650.00"), 3)
    assert out["later"]["students"] == ex(D("1180")) == D("1000.00") and out["later"]["total"] == D("1900.00")
    assert inv(s, 17)["bucket"] == "late" and inv(s, 17)["month_label"] == "נובמבר 2025"


def test_a_voucher_cohorts_charge_is_not_to_be_demanded_twice_and_is_counted_apart():
    s = part()
    assert s["notes"]["voucher_excluded"] == 1 and s["to_be"]["count"] == 4
    # E1 approved (10,000 less its 2,000) and E2 in another part (10,000): the balance and its approved part apart
    assert s["vouchers"] == {"state": "ok", "money": ex(D("18000")), "approved": ex(D("8000")), "said": ""}
    assert s["expected"]["money"] == s["debts"]["money"] + s["to_be"]["money"] + ex(D("18000"))
    # a cohort off the track names no voucher: its charge is to be demanded
    off = part(cohorts=[coh("C1", "A700", price="10,000", roster=["E1"], flow_="1")])
    assert off["notes"]["voucher_excluded"] == 0 and off["to_be"]["money"] == s["to_be"]["money"] + D("1200")


@pytest.mark.parametrize("why", ["track_refused", "students_failed"])
def test_the_cohorts_unread_leave_the_vouchers_out_said_in_their_own_words_and_exclude_nothing(why):
    v = built(cohorts_read={"ok": False, "reason": why})
    s = v["summary"]
    assert s["vouchers"] == {"state": "unread", "money": None, "approved": None, "said": v["b2c"]["cohorts"]["said"]}
    assert s["expected"] == {"money": s["debts"]["money"] + s["to_be"]["money"], "vouchers_in": False,
                             "voucher_billed": {"money": D(0), "count": 0}}
    assert s["notes"]["voucher_excluded"] == 0 and s["to_be"]["count"] == 5          # no line names a voucher cohort
    assert_ties(v, TODAY)


def test_the_cohorts_crashed_leave_the_vouchers_out_and_the_summary_stands(monkeypatch):
    def boom(*_a, **_k):
        raise ZeroDivisionError("x")
    monkeypatch.setattr(ch, "build_cohorts", boom)
    v = built()
    assert v["b2c"]["cohorts"]["state"] == "error" and v["summary"]["state"] == "ok"
    assert v["summary"]["vouchers"] == {"state": "error", "money": None, "approved": None, "said": ch.CRASHED_SAID}
    assert v["summary"]["expected"]["vouchers_in"] is False


def test_a_cohort_line_that_does_not_tie_keeps_its_money_and_says_so():
    v = built()
    cohorts = dict(v["b2c"]["cohorts"], checks={"ties": False})
    got = sm.build_summary(v["b2c"]["rows"], v["b2c"]["periods"], v["b2b"]["rows"], cohorts, TODAY)
    assert got["vouchers"]["money"] == ex(D("18000")) and got["vouchers"]["said"] == ch.NOT_TIED


def test_to_be_demanded_by_its_month_a_passed_one_said_and_no_month_last():
    s = part()
    assert [(x["key"], x["label"], x["money"], x["count"], x["past"], x["now"]) for x in s["to_be_months"]] == [
        ("2026-10", "אוקטובר 2026", D("650"), 1, True, False), ("2026-11", "נובמבר 2026", D("700"), 1, False, True),
        ("2026-12", "דצמבר 2026", D("800"), 1, False, False), ("no_month", "ללא חודש", D("900"), 1, False, False)]
    assert cust(s, "A4")["to_be_months"] == [s["to_be_months"][0]] and cust(s, "A4")["to_be"] == D("650")


def test_a_company_is_listed_by_revenue_debt_or_what_is_to_be_demanded_and_carries_its_own_figures():
    s = part()
    assert "A5" not in {c["key"] for c in s["customers"]}       # a cancelled charge and a paid one of 2025: nothing here
    a4 = cust(s, "A4")
    assert (a4["revenue"], a4["money"], a4["late"], a4["count"], a4["to_be"]) == (D("4000"), D("4000"), D(0), 1, D("650"))
    assert (a4["next_due"], a4["next_late"]) == ("2027-01-29", False) and a4["expected"] == D("4650")
    a1 = cust(s, "A1")
    assert a1["next_due"] == "2026-10-30" and a1["next_late"] is True
    assert [c["key"] for c in s["customers"]] == sorted((c["key"] for c in s["customers"]),
                                                        key=lambda k: (-cust(s, k)["money"], -cust(s, k)["revenue"],
                                                                       -cust(s, k)["to_be"], cust(s, k)["name"], k))
    assert s["debts"]["customers"] == 5


def test_a_company_chosen_reads_the_figures_the_whole_would_have_with_its_charges_alone():
    """Each company's line is the summary's own rules over its charges: the same as the whole part of a reading that holds
    that company's charges only (its students' and vouchers' parts aside)."""
    s = part()
    for c in s["customers"]:
        mine = [r for r in B2_ROWS if (r[fd.B2["account"]] or ["none"])[0] == c["key"]]
        alone = part(b2_rows=mine)
        assert (c["revenue"], c["money"], c["late"], c["count"]) == (alone["revenue"]["b2b"], alone["debts"]["money"],
                                                                      alone["debts"]["late"], alone["debts"]["invoices"])
        assert (c["to_be"], c["to_be_count"]) == (alone["to_be"]["money"], alone["to_be"]["count"]), c["key"]
        assert c["buckets"] == {b["key"]: {"money": b["money"], "count": b["count"]} for b in alone["buckets"]}
        assert s["ranges"][c["key"]] == alone["ranges"]["*"] and c["to_be_months"] == alone["to_be_months"]
        assert [(m["key"], m["b2b"], m["open"], m["late"]) for m in c["months"]] == [
            (m["key"], m["b2b"], m["open"], m["late"]) for m in alone["months"]]
        assert [(x["key"], x["b2b"], x["open"], x["late"]) for x in c["months_outside"]] == [
            (x["key"], x["b2b"], x["open"], x["late"]) for x in alone["months_outside"]]
        assert c["invoices"] == alone["customers"][0]["invoices"]


def test_an_invoice_says_its_number_its_month_its_date_and_how_its_money_was_counted():
    s = part()
    assert inv(s, 1) == {"id": "1", "account": "A1", "ref": "501", "month": "2026-09", "month_label": "ספטמבר 2026", "money": D("1000"),
                         "whole": D("1000"), "partial": "", "due": "2026-10-30", "terms": "שוטף+30", "days_late": 10,
                         "bucket": "late", "state": "overdue"}
    assert inv(s, 7)["ref"] == "" and s["notes"]["ref_missing"] == 1
    assert {i["partial"] for c in s["customers"] for i in c["invoices"]} == set(sm.PARTIAL_WORDS)


def test_a_payment_label_the_desk_does_not_know_is_revenue_but_no_debt_and_is_said():
    s = part()
    assert not any(i["id"] == "19" for c in s["customers"] for i in c["invoices"])
    assert s["notes"]["status_unknown"] == 1 and any("תווית שהמסך לא מכיר" in x for x in s["notes_said"])


def test_the_small_numbers_are_the_students_tabs_own_converted_once():
    s, v = part(), built()
    whole = v["b2c"]["periods"][0]["states"]
    assert s["small"]["refunds"] == {"count": whole["refund_to_execute"]["count"],
                                     "money": ex(whole["refund_to_execute"]["money"])} == {"count": 1, "money": D("200.00")}
    assert s["small"]["receipts"] == {"count": whole["receipt_pending"]["count"], "oldest_days": 20}
    assert (s["small"]["books"], s["small"]["amount_with_vat"]) == (None, None)    # no books part laid: not known
    none = part(sc_rows=[sc(1)])
    assert none["small"]["receipts"] == {"count": 0, "oldest_days": None}


def test_the_year_turns_in_january_last_year_is_said_apart():
    v = built(today=date(2027, 1, 3))
    s = v["summary"]
    assert [m["key"] for m in s["months"]] == ["2027-01"] and s["words"]["revenue"] == "הכנסות 2027"
    assert {x["key"]: x["label"] for x in s["months_outside"]} == {"earlier": "לפני 2027", "later": "אחרי ינואר 2027",
                                                                   "no_month": "ללא חודש"}
    assert s["revenue"]["b2b"] == 0 and s["months_outside"][0]["b2b"] > 0
    assert_ties(v, date(2027, 1, 3))


def test_money_leaves_as_text_and_the_part_holds_no_internal_number():
    safe = fd.json_safe(part())
    assert isinstance(safe["debts"]["money"], str) and isinstance(safe["buckets"][0]["money"], str)
    assert isinstance(safe["customers"][0]["invoices"][0]["money"], str)
    text = json.dumps(safe, ensure_ascii=False)
    assert not re.search(r"MON-\d", text) and "e+" not in text.lower()
    json.loads(text)


def test_the_part_is_built_once_with_the_view_and_merge_never_changes_the_cached_one():
    rd_ = reading_of(snap(list(SC_ROWS), list(B2_ROWS), deals=DEALS, accounts=list(ACCOUNTS)))
    view = fd.build_view(rd_, TODAY)
    before = json.dumps(fd.json_safe(view["summary"]), sort_keys=True)
    merged = db.merge(view, {"state": "held", "reasons": ["copy_stale"], "as_of": None, "key": "k", "marks": {},
                             "students": [], "companies": [], "unclear": [], "vouchers": 0, "invoices": None})
    assert merged["summary"]["small"]["books"]["state"] == "held"
    assert json.dumps(fd.json_safe(view["summary"]), sort_keys=True) == before


# ---- 3. its failure is its own --------------------------------------------------------------------------------------------
def test_a_failure_of_the_summary_is_its_parts_alone_said_and_logged_by_class(monkeypatch, caplog):
    def boom(*_a, **_k):
        raise KeyError("4321")
    monkeypatch.setattr(sm, "build_summary", boom)
    with caplog.at_level(logging.ERROR, logger="analiza_finance.desk"):
        v = built()
    s = v["summary"]
    assert (s["state"], s["reason"], s["said"]) == ("error", "crashed", sm.CRASHED_SAID)
    assert s["legend"] == sm.summary_legend(TODAY) and s["words"]["tab"] == "סיכום"
    assert "revenue" not in s and "debts" not in s
    assert v["b2b"]["open"] and v["b2c"]["periods"] and v["tabs"]["summary"] is True
    assert [r.getMessage() for r in caplog.records] == ["desk summary not built (KeyError)"]
    # merge lays nothing on an error part, and the books still lay on the tabs
    merged = db.merge(v, {"state": "ok", "reasons": [], "as_of": None, "key": "k", "marks": {}, "students": [],
                          "companies": [], "unclear": [], "vouchers": 0, "invoices": None})
    assert merged["summary"] == s


# ---- 4. the books, laid by merge -----------------------------------------------------------------------------------------
def _books(state="ok", same_reading=True, extra_docs=()):
    from tests.test_desk_b2b_paid import ACCOUNTS as PAID_ACCOUNTS, KEYS, inv as invoice, rcpt, unpaid
    from tests.test_desk_books import copy, doc, pay

    # item ids are one space on monday: a payment's never a charge's (the part's marks are keyed by it)
    rows_sc = [pay(101, "62502", st="0", on="2026-10-25", receipt="0"), pay(102, "62509", st="0", on="2026-10-01",
                                                                            receipt="0")]
    rows_b2 = [unpaid(1, "50600", due="2026-11-01"), unpaid(2, "50601", due="2026-09-01")]
    docs = [doc(62502), doc(62503), doc(62509, day="2026-10-01"), invoice(50600), invoice(50601, day="2026-09-01"),
            rcpt(80600, "11800", ["50600"], day="2026-11-20"), rcpt(80601, "11800", ["50601"], day="2026-09-20")]
    docs += list(extra_docs)
    rd_ = reading_of(snap(rows_sc, rows_b2, accounts=PAID_ACCOUNTS))
    view = fd.build_view(rd_, TODAY)
    computed = db.compute(rd_, view, copy(docs), KEYS)
    computed.update(state=state, reasons=[] if state == "ok" else ["copy_stale"], as_of="2026-11-09T08:00:00+00:00",
                    key="k-1")
    if not same_reading:
        computed["reading_at"] = "2026-11-01T00:00:00+00:00"
    return db.merge(view, computed), view


def test_the_books_gaps_are_counted_only_from_a_current_part_and_said_otherwise():
    merged, _view = _books()
    books = merged["summary"]["small"]["books"]
    era = lambda tab, kinds: sum(1 for r in merged[tab]["rows"]  # noqa: E731
                                 if r.get("books_task") and set(r["flags"]) & set(kinds))
    assert (books["state"], books["as_of"], books["said"]) == ("ok", "2026-11-09T08:00:00+00:00", "")
    assert books["b2c"] == era("b2c", db.MARKS) == 1                       # the row of 1.10 keeps its chip, not the era's
    assert books["b2b"] == era("b2b", ["books_b2b_paid"]) == 1              # the money of 20.09 came in before the era
    assert sum(1 for r in merged["b2c"]["rows"] if set(r["flags"]) & set(db.MARKS)) == 2
    assert books["documents"] == {"b2c": len(merged["b2c"]["books"]["documents"]),
                                  "b2b": len(merged["b2b"]["books"]["documents"]),
                                  "unclear": len(merged["books_unclear"]["documents"])}
    assert merged["summary"]["small"]["amount_with_vat"] == 0               # laid on this reading: none typed with VAT
    held, _v = _books("held")
    hb = held["summary"]["small"]["books"]
    assert (hb["state"], hb["b2c"], hb["b2b"], hb["documents"]) == ("held", None, None, None)
    assert hb["said"] == db.said("held", ["copy_stale"], held=sm.BOOKS_HELD_SAID)
    assert held["summary"]["small"]["amount_with_vat"] is None
    other, _v = _books(same_reading=False)                                 # current, of another reading: no sides laid
    assert other["summary"]["small"]["books"]["b2c"] == 1 and other["summary"]["small"]["amount_with_vat"] is None


def test_charges_typed_with_vat_are_counted_from_the_companies_months_in_two_sides():
    from tests.test_desk_b2b_books import ACCOUNTS as BB_ACCOUNTS
    from tests.test_desk_b2b_books import charge as bb_charge
    from tests.test_desk_b2b_books import inv1
    from tests.test_desk_books import copy

    rd_ = reading_of(snap([], [bb_charge(1, invoice="50700", amount="11800", account="A3"),
                               bb_charge(2, invoice="50701", amount="5000", account="A1")], accounts=BB_ACCOUNTS))
    view = fd.build_view(rd_, TODAY)
    computed = db.compute(rd_, view, copy([inv1(50700, card="30009"), inv1(50701, excl="5000")]),
                          {"30001": ["חברה א"], "30003": ["חברה ב"]})
    computed.update(state="ok", reasons=[], as_of=None, key="k")
    merged = db.merge(view, computed)
    gaps = [g["kind"] for m in merged["b2b"]["books"]["invoices"]["months"] for g in (m.get("sides") or {}).get("gaps", [])]
    assert gaps.count("amount_with_vat") == 1 and merged["summary"]["small"]["amount_with_vat"] == 1
    # the summary does not correct it: the charge's amount, as typed, is in the debts
    assert inv(merged["summary"], 1)["money"] == D("11800")


def test_no_books_part_leaves_the_summary_saying_nothing_of_the_books():
    v = built()
    assert v["summary"]["small"]["books"] is None and v["summary"]["small"]["amount_with_vat"] is None


# ---- 5. the gate ------------------------------------------------------------------------------------------------------------
def test_the_summary_goes_to_a_member_of_both_charge_boards_only():
    v = built()
    both = fd.visible_part(v, True, True)
    assert both["tabs"] == {"b2c": True, "b2b": True, "summary": True} and both["summary"]["state"] == "ok"
    for b2c, b2b in ((True, False), (False, True), (False, False)):
        got = fd.visible_part(v, b2c, b2b)
        assert got["tabs"]["summary"] is False and got["summary"] is None


SECRET_DEBTS = "54321"   # an amount only the companies' money holds (and so the summary's debts)


def test_through_the_routes_one_board_never_receives_the_summary_and_a_viewer_does(desk, monkeypatch):  # noqa: F811
    from app.desk import routes as dr

    monkeypatch.setattr(dr, "today_in", lambda _tz: TODAY)            # the desk's day, whatever the clock says
    rows = [charge(1, amount=SECRET_DEBTS, demand="2026-10-01")]
    served(monkeypatch, snap([sc(1, paid="7139.34", paid_date="2026-11-02")], rows, deals=DEALS, accounts=ACCOUNTS))
    body = desk.get(session_token(1)).json()
    s = body["view"]["summary"]
    assert body["view"]["tabs"]["summary"] is True and s["debts"]["money"] == SECRET_DEBTS
    assert s["months"][10]["students"] == "6050.29"                    # 7,139.34 before VAT: a students' number
    viewer = desk.get(session_token(1, is_view_only=True)).json()
    assert viewer["user"]["view_only"] is True and viewer["view"]["summary"]["debts"]["money"] == SECRET_DEBTS
    students = desk.get(session_token(2))                              # Student Charge only
    assert students.json()["view"]["summary"] is None and SECRET_DEBTS not in students.text
    companies = desk.get(session_token(3))                             # B2B Charge only
    assert companies.json()["view"]["summary"] is None and "6050.29" not in companies.text
    assert companies.json()["view"]["tabs"] == {"b2c": False, "b2b": True, "summary": False}
    desk.w.members_fail = {SC}                                         # Student Charge's members unreadable: fail closed
    import app.main as main
    main.app.state.desk.members._held.clear()
    failed = desk.get(session_token(1)).json()
    assert failed["tabs"]["b2c"] is None and failed["view"]["summary"] is None
    assert failed["view"]["tabs"]["summary"] is False


# ---- 6. its words, its legend -----------------------------------------------------------------------------------------------
LABELS = ("tab", "vat_note", "company", "all_companies", "no_company", "revenue", "revenue_b2b", "revenue_students",
          "revenue_month", "debts", "debts_late", "companies", "invoices", "expected", "to_be", "vouchers", "boxes",
          "by_customer", "all_invoices", "due", "all_due", "until", "col_company", "col_terms", "col_count",
          "col_money", "col_late", "col_next_due", "passed", "col_ref", "col_month", "col_open", "col_days", "no_ref",
          "no_month", "partial", "partial_unknown", "total", "months", "col_month_table", "col_b2b", "col_students",
          "col_total", "col_open_month", "col_open_late", "now", "year_total", "to_be_line", "small_vouchers",
          "vouchers_balance", "vouchers_approved", "refunds", "receipts", "receipts_oldest", "books", "books_students",
          "books_companies", "books_documents", "amount_with_vat", "voucher_billed", "books_unclear")
SENTENCES = ("boxes_about", "months_about", "vouchers_not_in", "days", "legend_about", "empty", "empty_run")


def test_every_word_the_page_draws_is_a_term_of_the_summarys_own_legend():
    for today in (TODAY, date(2026, 12, 2), date(2027, 1, 3)):
        s = part(today=today)
        terms = sm.legend_terms(s["legend"])
        assert set(s["words"]) == set(LABELS) | set(SENTENCES)
        missing = [k for k in LABELS if s["words"][k] not in terms]
        assert not missing, missing
        for label in [b["label"] for b in s["buckets"]] + [x["label"] for x in s["months_outside"]]:
            assert label in terms, label
        assert fd.NO_TERMS in terms and "אסמכתת חשבונית" in terms and "תנאי תשלום" in terms
        assert [p["title"] for p in s["legend"]] == [fd.LEGEND_TITLES[0], "מה לא נכנס", fd.LEGEND_TITLES[3]]
        assert all(set(x) == {"term", "text"} and x["term"] and x["text"] for p in s["legend"] for x in p["items"])
    # the words name what the two tabs name, in their own words
    w = part()["words"]
    assert w["refunds"] == fd.B2C_STATES["refund_to_execute"]["label"] and w["receipts"] == fd.RECEIPT_QUEUE_LABEL
    assert w["vouchers_balance"] == ch.BALANCE_WORD and ch.PARTS["approved"]["label"] in w["vouchers_approved"]
    assert w["no_company"] == "ללא חברה" == cust(part(), "none")["name"]


RETIRED = ["חשבונית זיכוי", "מספר חשבונית", "להפקה", "הפקת", "לפני מע\"מ", "פתוח לגבייה", "שולם עד כה", "נותר לגבות",
           "מועד דרישה\"", "מועד דרישה ", "מועד הדרישה", "הסכום ששולם", "כל הלקוחות", "\"לקוח אחד\"",
           "לקוחות עם משהו פתוח", "בכל השיבוצים", "בשאר השיבוצים"]


def test_what_the_summary_says_keeps_the_house_style_and_no_retired_word():
    s = part()
    texts = [t for p in s["legend"] for x in p["items"] for t in (x["term"], x["text"])]
    texts += list(s["words"].values()) + s["notes_said"] + [sm.CRASHED_SAID, sm.VOUCHERS_NOT_IN]
    texts += [b["label"] for b in s["buckets"]] + [x["label"] for x in s["months_outside"]]
    bad = [t for t in texts if "\u2014" in t or "\u2192" in t or "->" in t or re.search(r"MON-\d", t)]
    assert not bad, bad
    found = [(r, t) for t in texts for r in RETIRED if r in t]
    assert not found, found


def test_every_note_is_said_in_one_sentence_singular_or_plural_and_only_when_not_zero():
    notes = {k: 0 for k in sm.NOTE_ORDER}
    assert sm.notes_said(notes, TODAY) == []
    for k in sm.NOTE_ORDER:
        one, many = sm.notes_said(dict(notes, **{k: 1}), TODAY), sm.notes_said(dict(notes, **{k: 3}), TODAY)
        assert len(one) == len(many) == 1 and "3" in many[0] and "1" not in one[0].replace("2026", ""), k
    assert set(part()["notes"]) == set(sm.NOTE_ORDER)


# ---- 7. the usage words -------------------------------------------------------------------------------------------------------
def test_the_usage_vocabulary_keeps_the_summarys_tab_and_its_closed_words():
    assert "summary" in usage.TABS and usage.SUMMARY_BOXES == sm.BUCKETS
    assert usage.KINDS["sum_company"] == ("pick",) and usage.KINDS["sum_due"] == ("first", "last", "by")
    good = [{"k": "tab", "t": 5, "tab": "summary", "st": ""},
            {"k": "sum_company", "t": 6, "tab": "summary", "st": "", "d": {"pick": "one"}},
            {"k": "sum_company", "t": 7, "tab": "summary", "st": "", "d": {"pick": "all"}},
            {"k": "sum_due", "t": 8, "tab": "summary", "st": "", "d": {"first": "late", "last": "m2", "by": "select"}},
            {"k": "sum_due", "t": 9, "tab": "summary", "st": "", "d": {"first": "m1", "last": "m1", "by": "box"}},
            {"k": "sum_due", "t": 9, "tab": "summary", "st": "", "d": {"first": "", "last": "", "by": "all"}}]
    for kind, details in usage.SUMMARY_WORDS.items():
        for key, words in details.items():
            for word in words:
                assert usage._value_ok(key, word), (kind, key, word)
                good.append({"k": kind, "t": 10, "tab": "summary", "st": "", "d": {key: word}})
    rows, refused = usage.clean_batch({"desk": "finance", "session": "kqjwhxgyfzdtsuae", "events": good}, 7)
    assert refused == 0 and len(rows) == len(good) and {r["tab"] for r in rows} == {"summary"}
    bad = [{"k": "sum_company", "t": 1, "tab": "summary", "d": {"pick": "A1"}},             # never which company
           {"k": "sum_company", "t": 1, "tab": "summary", "d": {"pick": "5097721228"}},
           {"k": "sum_due", "t": 1, "tab": "summary", "d": {"first": "2026-12", "last": "m1", "by": "box"}},
           {"k": "sum_due", "t": 1, "tab": "summary", "d": {"first": "late", "last": "m9", "by": "box"}},
           {"k": "sum_due", "t": 1, "tab": "summary", "d": {"first": "late", "last": "m1", "by": "drag"}},
           {"k": "sum_due", "t": 1, "tab": "summary", "d": {"from": "late"}},
           {"k": "tab", "t": 1, "tab": "summery"}]
    rows, refused = usage.clean_batch({"desk": "finance", "session": "kqjwhxgyfzdtsuae", "events": bad}, 7)
    assert (rows, refused) == ([], len(bad))
    # a closed list narrows only its own keys: the words of before still pass under theirs
    assert usage._value_ok("from", "aging") and usage._value_ok("view", "cohorts") and usage._value_ok("state", "cohort")


def test_the_usage_doc_names_the_summarys_tab_kinds_and_words():
    text = (ROOT / "docs" / "usage-data.md").read_text(encoding="utf-8")
    rows = {line.split("|")[1].strip(): line for line in text.splitlines() if line.startswith("| `")}
    assert "`summary`" in text.split("## 1.")[1].split("|")[0]
    for kind in ("sum_company", "sum_due"):
        named = set(re.findall(r"`([a-z0-9_]+)`", rows["`%s`" % kind]))
        assert set(usage.KINDS[kind]) <= named, kind
        for key in usage.KINDS[kind]:
            assert set(w for w in usage.CHOICES[key] if w) <= named, (kind, key)
    for kind, details in usage.SUMMARY_WORDS.items():
        for words in details.values():
            assert set(words) <= set(re.findall(r"`([a-z0-9_]+)`", rows["`%s`" % kind])), kind


# ---- 8. the hostile review of 02.12: each confirmed finding with its test ------------------------------------------------
DEC2 = date(2026, 12, 2)


def _voucher_view(billing, payment, invoice="", paid="", read=True) -> dict:
    """One charge of the voucher cohort A700 (its balance 10,000 before VAT: one approved student, no payment) in a state."""
    rows = [charge(1, billing=billing, payment=payment, amount="10000", account="A1", demand="2026-11-20", invoice=invoice,
                   paid=paid, course="A700")]
    over = {} if read else {"cohorts_read": {"ok": False, "reason": "track_refused"}}
    return fd.build_view(reading(b2_rows=rows, sc_rows=[], cohorts=[coh("C1", "A700", price="11,800", roster=["E1"])],
                                 enrollments=[enr("E1", "C1", voucher="1")], **over), DEC2)


def test_review_a_billed_voucher_cohorts_charge_is_counted_once_in_what_is_expected():
    """Finding 1 (important): a "קוד קורס" of a priced voucher cohort kept its charge out of "עוד יידרש" only until it was
    billed; billed, its debt joined "חובות לקוחות" while the cohort's balance stayed in the vouchers, and "עוד צפוי
    להיגבות" held the ministry's 10,000 twice, with no word. Now every state gives the same expected, the debt is still a
    debt, and what was taken off is said - its own line and its own note."""
    states = {"pending": ("7", "2", "", ""), "approved": ("1", "2", "", ""), "billed": ("6", "2", "900", ""),
              "partial": ("6", "0", "900", "5900"), "paid": ("6", "1", "900", "")}
    views = {name: _voucher_view(*x) for name, x in states.items()}
    got = {name: v["summary"] for name, v in views.items()}
    # the one figure first: the ministry's 10,000 once, whatever the charge's state (billed, it was 20,000)
    assert {n: x["expected"]["money"] for n, x in got.items()} == {n: D("10000.00") for n in states}
    assert {n: x["vouchers"]["money"] for n, x in got.items()} == {n: D("10000.00") for n in states}
    for v in views.values():
        assert_ties(v, DEC2)
    billed, partial = got["billed"], got["partial"]
    assert billed["debts"]["money"] == D("10000") and inv(billed, 1)["money"] == D("10000")     # owed: still a debt
    assert billed["expected"]["voucher_billed"] == {"money": D("10000"), "count": 1}
    assert partial["debts"]["money"] == D("5000.00") == partial["expected"]["voucher_billed"]["money"]
    assert billed["notes"]["voucher_billed"] == 1 and billed["notes"]["voucher_excluded"] == 0
    assert got["pending"]["notes"]["voucher_excluded"] == 1 and got["pending"]["notes"]["voucher_billed"] == 0
    said = [x for x in billed["notes_said"] if "מחזור שוברים" in x]
    assert said == ['חשבונית פתוחה אחת של מחזור שוברים נספרה ב"חובות לקוחות", ולא נספרה שוב ב"עוד צפוי להיגבות": '
                    'היתרה של המחזור כבר ב"שוברים".']
    assert billed["words"]["voucher_billed"] in sm.legend_terms(billed["legend"])
    # the vouchers not in: nothing is in them twice, so the billed charge is a debt like any other in the expected
    unread = _voucher_view("6", "2", "900", read=False)["summary"]
    assert unread["expected"] == {"money": D("10000"), "vouchers_in": False, "voucher_billed": {"money": D(0), "count": 0}}
    assert unread["notes"]["voucher_billed"] == 0


def test_review_a_charge_not_billed_in_exception_is_in_no_sum_and_said_in_a_note_of_its_own():
    """Findings 2, 8 and 22: a charge not billed yet, with an amount, that the companies' tab puts in "חריג, לבדיקה" - an
    unknown "מצב חיוב", an unknown "סטטוס תשלום", or "שולם" before "חויב" - was in no figure and no note, while the legend
    said every charge not billed is in "עוד יידרש". Each is counted in a note of its own now, apart from the billed
    "status_unknown" (which counts billed charges only), and the legend says the exception."""
    rows = [charge(1, billing="5", amount="5000", demand="2026-12-10", invoice=""),
            charge(2, billing="1", payment="31", amount="3000", demand="2026-12-10", invoice=""),
            charge(3, billing="0", payment="1", amount="2000", demand="2026-12-10", invoice=""),
            charge(4, billing="1", amount="700", demand="2026-12-10", invoice="")]
    v = fd.build_view(reading(b2_rows=rows, sc_rows=[]), DEC2)
    s = v["summary"]
    assert [r["state"] for r in v["b2b"]["rows"]] == ["exception", "exception", "exception", "to_bill"]
    assert v["b2b"]["numbers"]["exception"] == {"count": 3, "money": D("10000")}
    assert s["to_be"] == {"money": D("700"), "count": 1} and s["debts"]["money"] == 0 and s["revenue"]["b2b"] == 0
    # said: nothing on the tab named the 10,000 before
    assert '3 חיובים שעוד לא חויבו נמצאים ב"חריג, לבדיקה" בלשונית הלקוחות העסקיים, ולא נספרו באף סכום כאן.' in s["notes_said"]
    assert (s["notes"].get("exception_not_billed"), s["notes"]["status_unknown"]) == (3, 0)
    assert_ties(v, DEC2)
    # the billed twin of an unknown label: its own note, and never this one
    twin = fd.build_view(reading(b2_rows=[charge(1, payment="31", amount="3000", demand="2026-11-10")], sc_rows=[]), DEC2)
    assert (twin["summary"]["notes"]["status_unknown"], twin["summary"]["notes"]["exception_not_billed"]) == (1, 0)
    # the reading of every edge holds one of each (23 and 24), and its one billed unknown label (19) alone in its note
    whole = part()
    assert (whole["notes"]["exception_not_billed"], whole["notes"]["status_unknown"]) == (2, 1)
    # the legend says it where it says what is "עוד יידרש", and lists it under what is not in
    texts = {x["term"]: x["text"] for p in s["legend"] for x in p["items"]}
    revenue = texts[" · ".join(s["words"][k] for k in ("revenue", "revenue_b2b", "revenue_students", "revenue_month"))]
    assert 'הוא ב"עוד יידרש", חוץ מחיוב ב"חריג, לבדיקה", שלא נספר כאן ונאמר בהערות שבתחתית.' in revenue
    apart = next(p for p in s["legend"] if p["title"] == "מה לא נכנס")
    assert any(x["term"] == 'חיובים שעוד לא חויבו ב"חריג, לבדיקה"' for x in apart["items"])


def test_review_a_company_monday_no_longer_returns_is_no_company_with_the_charges_of_none():
    """Finding 3: a charge whose account the reading did not return kept its id and was named "ללא חברה", so the filter
    offered "ללא חברה" twice, each with part of the money the legend gives the word. It is one company now, with the
    charges of no company; its line opens no single company, and each invoice opens its own."""
    rows = [charge(1, amount="1000", account="", deal_="", demand="2026-10-01", invoice="901"),
            charge(2, amount="2500", account="A99", demand="2026-10-01", invoice="902"),
            charge(3, amount="4000", account="A1", demand="2026-10-01", invoice="903")]
    v = fd.build_view(reading(b2_rows=rows, sc_rows=[]), DEC2)
    s = v["summary"]
    assert {r["account_id"]: r["account"] for r in v["b2b"]["rows"]} == {"none": "ללא חברה", "A99": "ללא חברה",
                                                                         "A1": "לקוח A1"}
    # one company of the name, with all of its money (two, each with part of it, before)
    assert [(c["key"], c["name"], c["money"]) for c in s["customers"]] == [("A1", "לקוח A1", D("4000")),
                                                                           ("none", "ללא חברה", D("3500"))]
    assert [c["opens"] for c in s["customers"]] == ["A1", ""]
    assert set(s["ranges"]) == {"*", "A1", "none"} and s["ranges"]["none"]["late:no_date"] == {"money": D("3500"), "count": 2}
    assert s["debts"]["customers"] == 2
    assert {i["id"]: i["account"] for i in cust(s, "none")["invoices"]} == {"1": "none", "2": "A99"}
    assert_ties(v, DEC2)
    # one kind alone: the line opens its one company in the companies' tab
    alone = fd.build_view(reading(b2_rows=rows[1:], sc_rows=[]), DEC2)["summary"]
    assert [(c["key"], c["name"], c["opens"]) for c in alone["customers"]] == [("A1", "לקוח A1", "A1"),
                                                                               ("none", "ללא חברה", "A99")]
    # an account the reading returned is its own company, terms or none (A2 has none, A3 "אחר")
    whole = part()
    assert (cust(whole, "A2")["opens"], cust(whole, "A3")["opens"], cust(whole, "none")["opens"]) == ("A2", "A3", "none")
    assert sm.account_missing(dict(v["b2b"]["rows"][1])) and not any(
        sm.account_missing(r) for r in built()["b2b"]["rows"])


def test_review_the_books_card_says_a_held_part_in_words_true_of_the_card():
    """Finding 9: the card carried the books part's own sentence, whose end ("מוצגים הסימונים והרשימות מהעותק השלם
    האחרון") is true beside the tabs' lists and false under the card's "-". The card says its reasons and that it counts
    nothing until the comparison is current; the tabs keep their sentence."""
    held, _v = _books("held")
    said = held["summary"]["small"]["books"]["said"]
    # what the card says of itself, before what it says of the two tabs: never that anything is shown
    head = said.split("בשתי הלשוניות")[0]
    assert "מוצגים" not in head and head.endswith("הסימונים לא נספרים כאן עד שההשוואה לחשבשבת תהיה עדכנית. ")
    assert said == db.REASONS["copy_stale"] + " " + sm.BOOKS_HELD_SAID
    assert held["books"]["said"] == db.said("held", ["copy_stale"]) == db.REASONS["copy_stale"] + " " + db.HELD_SAID
    # a part with no copy says what it says beside the tabs: nothing is shown anywhere
    assert db.said("none", ["never_completed"], held=sm.BOOKS_HELD_SAID) == db.said("none", ["never_completed"])


def test_review_the_part_that_failed_says_what_is_missing_never_that_its_tab_is_not_shown():
    """Finding 11: the sentence is drawn inside the tab "סיכום", chosen; it said that very tab was not shown."""
    assert sm.CRASHED_SAID == ('לא ניתן להציג את המספרים של "סיכום": החישוב שלהם נכשל. יש לפנות לנדב לבדיקת התקלה בשרת. '
                               'שתי הלשוניות האחרות מוצגות כרגיל.')
    assert "לא מוצגת" not in sm.CRASHED_SAID and sm.not_built(TODAY)["said"] == sm.CRASHED_SAID


def test_review_what_is_to_be_demanded_with_no_month_is_said_as_the_months_say_it():
    """Finding 12: a charge to be demanded with neither date was "ללא מועד" on the line under the months, which call the
    same condition "ללא חודש" - while the box "ללא מועד" holds the debts with no demand day, a month or not."""
    s = part()
    last = s["to_be_months"][-1]
    assert (last["key"], last["label"]) == ("no_month", sm.NO_MONTH_WORD) == ("no_month", s["months_outside"][2]["label"])
    assert sm.NO_DATE_BOX not in [x["label"] for x in s["to_be_months"]]
    text = next(x["text"] for p in s["legend"] for x in p["items"] if x["term"] == s["words"]["to_be_line"])
    assert 'ב"ללא חודש"' in text and sm.NO_DATE_BOX not in text


def _legend_of(s: dict, word: str) -> str:
    """The legend's text of the term that begins with `word`."""
    return next(x["text"] for p in s["legend"] for x in p["items"] if x["term"].startswith(word))


def test_review_the_vouchers_part_agrees_with_the_cards_label():
    """Finding 13: "מתוכה" (feminine, of a "יתרה" the card never draws) under the card's "שוברים פתוחים"; and the legend's
    "כל אחת" of a pair whose second is masculine."""
    s = part()
    w = s["words"]
    assert w["vouchers_approved"] == "מתוכם " + ch.PARTS["approved"]["label"]
    vouchers = _legend_of(s, w["small_vouchers"])
    assert "כל אחד מהם מחולק" in vouchers and "כל אחת" not in vouchers


def test_review_the_legend_says_all_that_a_company_chosen_takes_off_the_tab():
    """Finding 14: the legend said only the students' and the vouchers' parts leave when a company is chosen; the books'
    card, the other small numbers, the line of charges typed with VAT and the notes go too."""
    s = part()
    w = s["words"]
    company = _legend_of(s, w["company"])
    for gone in ("הסטודנטים והשוברים", w["amount_with_vat"], "ארבעת המספרים הקטנים", "פערים מול חשבשבת", "וההערות"):
        assert gone in company, gone


def test_review_the_legend_quotes_its_terms_inside_a_sentence():
    """Finding 15: "חובות לקוחות, ועוד עוד יידרש, ועוד שוברים." - a term pasted bare after "ועוד"."""
    s = part()
    assert not [x["text"] for p in s["legend"] for x in p["items"] if "ועוד עוד" in x["text"]]
    expected = _legend_of(s, s["words"]["expected"])
    assert expected.startswith('חובות לקוחות, ועוד "עוד יידרש", ועוד "שוברים".') and 'כבר ב"שוברים"' in expected


def test_review_the_summarys_legend_line_names_its_own_parts():
    """Finding 16: the line under "מקרא" is the two tabs' ("השיבוצים, הסימונים"); the summary sends its own, which names
    "מה לא נכנס", a part only its legend has."""
    s = part()
    w = s["words"]
    assert w["legend_about"] == ("המונחים והחישובים של הסיכום, מה לא נכנס בו, ומקור הנתונים במאנדיי. כל השאר נקרא כאן בשם "
                                 "שלו במאנדיי.")
    assert [p["title"] for p in s["legend"]][1] in w["legend_about"] and "השיבוצים" not in w["legend_about"]


def test_review_an_empty_list_says_the_run_chosen_as_a_definite_date():
    """Finding 17: the page pasted the filter's name into "אין חובות לקוחות במועד העברה צפוי שנבחר." The server sends both
    sentences, the second with "מועד ההעברה הצפוי"."""
    w = part()["words"]
    assert (w["empty"], w["empty_run"]) == ("אין חובות לקוחות.", "אין חובות לקוחות במועד ההעברה הצפוי שנבחר.")


def test_review_the_books_card_names_the_unclear_documents_apart():
    """Finding 10: the documents whose side is not clear were counted under the name of the two lists they are not in. They
    have a word of their own, a term of the legend that names their list, and the legend says the big number is the marks."""
    s = part()
    w, terms = s["words"], sm.legend_terms(s["legend"])
    books = _legend_of(s, w["books"])
    assert books.startswith("המספר הגדול: הסימונים") and '"%s"' % fd.BOOKS_UNCLEAR_TITLE in books
    assert w.get("books_unclear") == "מסמכים שלא ברור של מי הם" and w["books_unclear"] in terms
    merged, _v = _books(extra_docs=[_unclear_doc()])
    docs = merged["summary"]["small"]["books"]["documents"]
    assert docs["unclear"] == len(merged["books_unclear"]["documents"]) == 1
    assert (docs["b2c"], docs["b2b"]) == (len(merged["b2c"]["books"]["documents"]), len(merged["b2b"]["books"]["documents"]))


def _unclear_doc():
    from tests.test_desk_books import doc
    return doc(50403, doc_type=1, card="20009")   # a tax invoice on a card no Account names (tests/test_desk_books.py's)


def test_review_the_vouchers_balance_and_its_approved_part_are_two_numbers():
    """Finding 19: every fixture held one voucher student, approved, so the balance and its approved part were one number
    and a swap of the two passed every test. E2 is in another part now: they differ, and each is the cohorts' own."""
    v = built()
    s, totals = v["summary"], v["b2c"]["cohorts"]["totals"]
    assert (totals["balance"], totals["part_approved"]) == (D("18000"), D("8000"))
    assert s["vouchers"]["money"] == ex(totals["balance"]) == D("15254.24")
    assert s["vouchers"]["approved"] == ex(totals["part_approved"]) == D("6779.66")
    assert s["vouchers"]["money"] != s["vouchers"]["approved"]
    assert s["expected"]["money"] == s["debts"]["money"] + s["to_be"]["money"] + D("15254.24")


def test_review_a_payment_of_a_month_after_the_desks_is_said_apart_with_its_money():
    """Finding 20: no reading held a students' payment of a month after the current one, so its line's money could be
    dropped or moved with every test green. A cheque of 15.12 (1,180 with VAT) on the desk's 9.11."""
    s = part()
    out = {x["key"]: x for x in s["months_outside"]}
    assert out["later"]["students"] == ex(D("1180")) == D("1000.00")
    assert out["earlier"]["students"] == ex(D("1180")) == D("1000.00")          # sc(5), of 20.12.2025: its own line
    assert s["revenue"]["later"] == {"money": D("900") + D("1000.00"), "count": 3}
    assert s["revenue"]["students"] == sum((m["students"] for m in s["months"]), D(0))   # never in the year's


def test_review_the_charges_typed_with_vat_count_that_gap_alone():
    """Finding 21: the count of the charges typed with VAT was tested on a reading with one gap of any kind, so counting the
    rows of every gap passed. A charge whose amount differs from its invoice is a gap with rows too: it is not counted."""
    from tests.test_desk_b2b_books import ACCOUNTS as BB_ACCOUNTS
    from tests.test_desk_b2b_books import charge as bb_charge
    from tests.test_desk_b2b_books import inv1
    from tests.test_desk_books import copy

    rd_ = reading_of(snap([], [bb_charge(1, invoice="50700", amount="11800", account="A3"),
                               bb_charge(2, invoice="50701", amount="5000", account="A1"),
                               bb_charge(3, invoice="50702", amount="7000", account="A1")], accounts=BB_ACCOUNTS))
    view = fd.build_view(rd_, TODAY)
    computed = db.compute(rd_, view, copy([inv1(50700, card="30009"), inv1(50701, excl="5000"), inv1(50702, excl="5000")]),
                          {"30001": ["חברה א"], "30003": ["חברה ב"]})
    computed.update(state="ok", reasons=[], as_of=None, key="k")
    merged = db.merge(view, computed)
    gaps = [(g["kind"], sorted(x["id"] for x in g.get("rows") or [])) for m in merged["b2b"]["books"]["invoices"]["months"]
            for g in (m.get("sides") or {}).get("gaps", [])]
    assert ("amount_with_vat", ["1"]) in gaps and ("amount_differs", ["3"]) in gaps
    assert merged["summary"]["small"]["amount_with_vat"] == 1
