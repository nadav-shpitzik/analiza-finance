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
        if r["paid_so_far"] is not None and r["amount_known"]:
            # what is left before VAT, as B2B Charge's "יתרה לתשלום (ללא מע"מ)" (07.12): the amount less the paid / 1.18
            return max(r["amount"] - r["paid_so_far"] / D("1.18"), D(0)).quantize(D("0.01"), rounding=ROUND_HALF_UP)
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


def window(today: date) -> list:
    """The table's months, written here again: January of the year before (never before January 2026) to the current one."""
    first_year = max(today.year - 1, 2026) if today.year >= 2026 else today.year
    return ["%d-%02d" % (y, m) for y in range(first_year, today.year + 1) for m in range(1, 13)
            if (y, m) <= (today.year, today.month)]


def oracle(v: dict, today: date) -> dict:
    """What the contract says each figure is, from the view's rows and periods alone."""
    months = window(today)
    live = [r for r in v["b2b"]["rows"] if r["bucket"] != "cancelled"]
    by_customer = v["b2b"]["by_customer"]

    def key_of(r: dict) -> str:
        """Rule 11: an account the reading did not return (no billing details of its own) is "ללא חברה"."""
        return "none" if by_customer[r["account_id"]]["billing"] is None else r["account_id"]
    revenue = {m: D(0) for m in months}
    opened, late = {m: D(0) for m in months}, {m: D(0) for m in months}
    debts, boxes, no_terms = [], defaultdict(lambda: [D(0), 0]), defaultdict(lambda: [D(0), 0])
    to_be, to_be_rows = D(0), []
    not_billed = 0
    notes = defaultdict(lambda: defaultdict(int))     # {company: {note: count}}
    for r in live:
        m = month_of(r)
        k = key_of(r)
        if r["billing_idx"] == "6" and r["amount_known"] and m in revenue:
            revenue[m] += r["amount"]
        if r["state"] == "exception" and r["billing_idx"] != "6" and r["amount_known"]:
            not_billed += 1
            notes[k]["exception_not_billed"] += 1
        if not r["amount_known"]:
            notes[k]["no_amount_billed" if r["billing_idx"] == "6" else "no_amount"] += 1
        if r["billing_idx"] == "6" and "status_unknown" in r["flags"]:
            notes[k]["status_unknown"] += 1
        debt = debt_of(r)
        if debt:
            debts.append((r, debt))
            box = box_of(r["due"], today)
            boxes[box][0] += debt
            boxes[box][1] += 1
            # rule 5: a date that is the demand day for want of terms (view.due_by_terms leaves `terms` empty)
            if r["due"] and not r["terms"]:
                no_terms[box][0] += debt
                no_terms[box][1] += 1
                notes[k]["terms_missing"] += 1
            if not r["invoice"]:
                notes[k]["ref_missing"] += 1
            if r["bucket"] == "partial" and r["balance"] is None:
                notes[k]["partial_unknown"] += 1
            if m in opened:
                opened[m] += debt
                late[m] += debt if box == "late" else 0
        # rule 8: every charge not billed yet with an amount, its "קוד קורס" never read (QA 03.12)
        if r["state"] in ("to_bill", "planned", "pending") and r["amount_known"]:
            to_be += r["amount"]
            to_be_rows.append(r)
    students = {}
    for p in v["b2c"]["periods"]:
        if p["kind"] == "month" and p["key"] in revenue:
            students[p["key"]] = ex(p["money_in"] - p["refunded"])
    keys = {key_of(r) for r, _d in debts} | {key_of(r) for r in to_be_rows} | {
        key_of(r) for r in live if r["billing_idx"] == "6" and r["amount_known"] and month_of(r) in revenue} | {
        key_of(r) for r in live if not r["amount_known"] and r["billing_idx"] != "6"}     # rule 18 (16.12)
    # the students' money outside the table: each month's own, converted once; and the payments of no month, once
    converted = {p["key"]: ex(p["money_in"] - p["refunded"]) for p in v["b2c"]["periods"] if p["kind"] == "month"}
    undated = [r for r in v["b2c"]["rows"] if not r.get("month")]
    apart = {"earlier": sum((x for k, x in converted.items() if k < months[0]), D(0)),
             "later": sum((x for k, x in converted.items() if k > months[-1]), D(0)),
             "no_month": ex(sum((r["money_in"] - r["refunded"] for r in undated), D(0)))}
    return {"months": months, "revenue": revenue, "students": students, "open": opened, "late": late, "debts": debts,
            "boxes": boxes, "no_terms": no_terms, "to_be": to_be, "to_be_rows": to_be_rows, "keys": keys,
            "key_of": key_of, "not_billed": not_billed, "apart": apart, "live": live, "notes": notes}


NOTE_COUNTS = ("terms_missing", "ref_missing", "partial_unknown", "status_unknown", "exception_not_billed", "no_amount",
               "no_amount_billed")


def assert_ties(v: dict, today: date) -> None:
    """Every tie and invariant of the contract's §4, for one view."""
    s, o = v["summary"], oracle(v, today)
    assert s["state"] == "ok" and s["year"] == today.year and s["today"] == today.isoformat()
    # the months: the table's (rule 1), each the oracle's, its current month the last
    assert [m["key"] for m in s["months"]] == o["months"] and [m["now"] for m in s["months"]] == [False] * (
        len(o["months"]) - 1) + [True]
    for m in s["months"]:
        assert m["b2b"] == o["revenue"][m["key"]] and m["students"] == o["students"].get(m["key"], D(0)), m["key"]
        assert m["total"] == m["b2b"] + m["students"] and m["open"] == o["open"][m["key"]], m["key"]
        assert m["late"] == o["late"][m["key"]] and m["year"] == int(m["key"][:4]), m["key"]
    # the year is the sum of its months; the year before, when the table holds it, the sum of its own
    year = [m for m in s["months"] if m["year"] == today.year]
    before = [m for m in s["months"] if m["year"] < today.year]
    for k in ("b2b", "students", "total", "open", "late"):
        assert s["months_total"][k] == sum((m[k] for m in year), D(0)), k
        if before:
            assert s["last_year"][k] == sum((m[k] for m in before), D(0)), k
    assert (s["last_year"] is None) == (not before) and (not before or s["last_year"]["year"] == today.year - 1)
    held = [s["months_total"]] + ([s["last_year"]] if before else [])
    r = s["revenue"]
    assert (r["total"], r["b2b"], r["students"]) == (s["months_total"]["total"], s["months_total"]["b2b"],
                                                     s["months_total"]["students"])
    assert r["month"] == s["months"][-1]["total"]
    # the debts: the companies' "יתרה פתוחה", which holds the partly paid remainders since 07.12, every one in one box,
    # one month line - and the oracle's remainders, computed here from the amount and the paid, are the tab's
    debts = s["debts"]
    assert debts["money"] == v["b2b"]["open"] == sum((d for _r, d in o["debts"]), D(0))
    for row, d in o["debts"]:
        assert row["open_money"] == d, row["id"]
    assert debts["invoices"] == len(o["debts"])
    assert [b["key"] for b in s["buckets"]] == list(sm.BUCKETS)
    for b in s["buckets"]:
        assert (b["money"], b["count"]) == tuple(o["boxes"].get(b["key"], [D(0), 0])), b["key"]
        # rule 7: how much of each box is dated by its demand day for want of terms
        assert (b["no_terms"]["money"], b["no_terms"]["count"]) == tuple(o["no_terms"].get(b["key"], [D(0), 0])), b["key"]
    assert s["buckets"][-1]["no_terms"]["count"] == 0                     # no date is no demand day either
    assert sum(b["no_terms"]["count"] for b in s["buckets"]) == s["notes"]["terms_missing"]
    assert sum((b["money"] for b in s["buckets"]), D(0)) == debts["money"]
    assert sum(b["count"] for b in s["buckets"]) == debts["invoices"]
    assert s["buckets"][0]["money"] == debts["late"]
    assert sum((x["open"] for x in held + s["months_outside"]), D(0)) == debts["money"]
    assert sum((x["late"] for x in held + s["months_outside"]), D(0)) == debts["late"]
    billed = [x for x in v["b2b"]["rows"] if x["billing_idx"] == "6" and x["amount_known"]]
    assert sum((x["b2b"] for x in held + s["months_outside"]), D(0)) == sum((x["amount"] for x in billed), D(0))
    # what is to be demanded, by its month, and the expected: the debts, the to be demanded, the vouchers when in
    assert s["to_be"] == {"money": o["to_be"], "count": len(o["to_be_rows"])}
    _bill_tie(s["bill"], s["to_be"]["money"], s["to_be"]["count"], s["notes"]["no_amount"], today)
    assert s["notes"]["exception_not_billed"] == o["not_billed"]
    vin = s["vouchers"]["state"] == "ok"
    assert s["expected"] == {"money": debts["money"] + s["to_be"]["money"] + (s["vouchers"]["money"] if vin else 0),
                             "vouchers_in": vin}
    # the notes: every count the oracle's, each said under the figure it qualifies
    for k in NOTE_COUNTS:
        assert s["notes"][k] == sum(n[k] for n in o["notes"].values()), k
    assert s["notes_said"] == sm.notes_said(s["notes"]) and set(s["notes_said"]) == set(sm.NOTE_PARTS)
    # the vouchers (Chava 07.12, Nadav 09.12): approved or at the head office is in the expected, every other part with
    # money apart, its own; the
    # whole balance and its approved part are the card's - each converted once (the review of 02.12)
    if vin:
        totals, vo = v["b2c"]["cohorts"]["totals"], s["vouchers"]
        assert (vo["balance"], vo["approved"]) == (ex(totals["balance"]), ex(totals["part_approved"]))
        assert vo["money"] == ex(sum((totals["part_" + k] for k in ("approved", "hq")), D(0)))
        assert vo["apart"] == [{"key": k, "label": ch.PARTS[k]["label"], "money": ex(totals["part_" + k])}
                               for k in ("submitted", "not_submitted", "settled", "no_status") if totals["part_" + k]]
        # the parts are the balance, to within an agora a converted figure
        assert abs(vo["money"] + sum((a["money"] for a in vo["apart"]), D(0)) - vo["balance"]) <= D("0.01") * (2 + len(vo["apart"]))
    # the students' money outside the table, each line from its own months (the review of 02.12: the later one was untested)
    for x in s["months_outside"]:
        assert x["students"] == o["apart"][x["key"]] and x["total"] == x["b2b"] + x["students"], x["key"]
        assert s["revenue"][x["key"]]["money"] == x["total"], x["key"]
        assert s["notes"][x["key"]] == x["count"] == s["revenue"][x["key"]]["count"], x["key"]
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
        mine = [c["months_total"]] + ([c["last_year"]] if before else [])
        assert (c["last_year"] is None) == (not before)
        assert sum((x["open"] for x in mine + c["months_outside"]), D(0)) == c["money"]
        assert c["revenue"] == c["months_total"]["b2b"] == sum((m["b2b"] for m in c["months"] if m["year"] == today.year), D(0))
        assert [i["due"] or "~" for i in c["invoices"]] == sorted(i["due"] or "~" for i in c["invoices"])
        assert {k: c["notes"][k] for k in NOTE_COUNTS} == {k: o["notes"][c["key"]][k] for k in NOTE_COUNTS}, c["key"]
        assert c["notes_said"] == sm.notes_said(c["notes"])
        _bill_tie(c["bill"], c["to_be"], c["to_be_count"], c["notes"]["no_amount"], today)
        for k in sm.BUCKETS:                                              # its no-terms share, from its own invoices
            mine_nt = [i for i in c["invoices"] if i["bucket"] == k and i["due"] and not i["terms"]]
            assert c["buckets"][k]["no_terms"] == {"money": sum((i["money"] for i in mine_nt), D(0)), "count": len(mine_nt)}
        boxes = [dict(c["buckets"][k], key=k) for k in sm.BUCKETS]
        _ranges_tie(s["ranges"][c["key"]], boxes)
        for key, cell in s["ranges"][c["key"]].items():   # and straight from the invoices
            first, last = key.split(":")
            run = sm.BUCKETS[sm.BUCKETS.index(first):sm.BUCKETS.index(last) + 1]
            mine_run = [i for i in c["invoices"] if i["bucket"] in run]
            assert cell == {"money": sum((i["money"] for i in mine_run), D(0)), "count": len(mine_run)}, (c["key"], key)
    for k, total in (("money", debts["money"]), ("revenue", r["b2b"]), ("to_be", s["to_be"]["money"])):
        assert sum((c[k] for c in s["customers"]), D(0)) == total, k
    assert sum(c["count"] for c in s["customers"]) == debts["invoices"]
    for b in s["buckets"]:
        assert sum((c["buckets"][b["key"]]["money"] for c in s["customers"]), D(0)) == b["money"]
        assert sum((c["buckets"][b["key"]]["no_terms"]["money"] for c in s["customers"]), D(0)) == b["no_terms"]["money"]
    for i, m in enumerate(s["months"]):
        for k in ("b2b", "open", "late"):
            assert sum((c["months"][i][k] for c in s["customers"]), D(0)) == m[k], (m["key"], k)
    if before:
        for k in ("b2b", "open", "late"):
            assert sum((c["last_year"][k] for c in s["customers"]), D(0)) == s["last_year"][k], k
    for i, x in enumerate(s["months_outside"]):
        for k in ("open", "late"):    # every debt's company is listed; a company of an earlier year's revenue alone is not
            assert sum((c["months_outside"][i][k] for c in s["customers"]), D(0)) == x[k], (x["key"], k)
        apart = [row for row in billed if _where(month_of(row), o["months"]) == x["key"]]
        assert x["b2b"] == sum((row["amount"] for row in apart), D(0)), x["key"]
        assert sum((c["months_outside"][i]["b2b"] for c in s["customers"]), D(0)) == sum(
            (row["amount"] for row in apart if o["key_of"](row) in o["keys"]), D(0)), x["key"]
    every = [i["id"] for c in s["customers"] for i in c["invoices"]]
    assert sorted(every) == sorted(row["id"] for row, _d in o["debts"])          # each debt once, under its company
    # rule 18: the companies' billing forecasts are the whole's, cell by cell, and every charge it counts is a line of one
    for k in sm.BILL_COLUMNS:
        for f in ("money", "count", "no_amount"):
            assert sum((c["bill"]["cells"][k][f] for c in s["customers"]), D(0)) == s["bill"]["cells"][k][f], (k, f)
    lines = [x["id"] for c in s["customers"] for x in c["bill"]["lines"]]
    assert sorted(lines) == sorted(r["id"] for r in o["live"] if r in o["to_be_rows"] or (
        not r["amount_known"] and r["billing_idx"] != "6"))
    # rule 11: one company per key, never two of one name; each line opens its one account, and each invoice its own
    rows = {r["id"]: r for r in o["live"]}
    assert len({c["name"] for c in s["customers"]}) == len(s["customers"])
    for c in s["customers"]:
        ids = {r["account_id"] for r in o["live"] if o["key_of"](r) == c["key"]}
        assert c["opens"] == (next(iter(ids)) if len(ids) == 1 else ""), c["key"]
        assert all(i["account"] == rows[i["id"]]["account_id"] and o["key_of"](rows[i["id"]]) == c["key"]
                   for i in c["invoices"]), c["key"]


def bill_column_of(month: str, today: date) -> str:
    """Rule 18's column, written here again: a month before the current one, the current, the next two, later, none."""
    if not month:
        return "no_month"
    ahead = (int(month[:4]) - today.year) * 12 + int(month[5:7]) - today.month
    return "past" if ahead < 0 else {0: "m0", 1: "m1", 2: "m2"}.get(ahead, "later")


def _bill_tie(bill: dict, money, count: int, no_amount: int, today: date) -> None:
    """Rule 18's ties for one billing forecast (the whole's or a company's): its cells sum to what is to be demanded and to
    the note `no_amount`; each line is in its cell by its month, its money the cell's, and "ללא סכום" (None) only for a
    charge of no amount."""
    cells = bill["cells"]
    assert list(cells) == list(sm.BILL_COLUMNS)
    assert sum((x["money"] for x in cells.values()), D(0)) == money
    assert sum(x["count"] for x in cells.values()) == count
    assert sum(x["no_amount"] for x in cells.values()) == no_amount
    if "lines" in bill:
        for k in sm.BILL_COLUMNS:
            mine = [x for x in bill["lines"] if x["col"] == k]
            assert all(bill_column_of(x["month"], today) == k for x in mine), k
            priced = [x for x in mine if x["money"] is not None]
            assert sum((x["money"] for x in priced), D(0)) == cells[k]["money"] and len(priced) == cells[k]["count"], k
            assert len(mine) - len(priced) == cells[k]["no_amount"], k
        cols = [sm.BILL_COLUMNS.index(x["col"]) for x in bill["lines"]]
        assert cols == sorted(cols)                                        # in the columns' order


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
    # 3, 4 and 9 came in in October; 4's refund has no "תאריך החזר", so it is October's too, and 3's went back on 05.11:
    # November's (Chava 15.12, a refund in the month it went out), beside 2 and 6 that came in then
    assert s["months"][9]["students"] == ex(D("3540") + D("118") - D("1180"))
    assert s["months"][10]["students"] == ex(D("2360") + D("590") - D("1180"))
    assert s["debts"]["money"] == D(
        "1000") + D("5000.00") + D("2000") + D("4000") + D("250") + D("300") + D("400") + D("250.00") + D("1500") + D(
        "600") + D("200")
    # 11, 12, 13, 20 - and 15, of a voucher cohort's course: the ministry's money, to be demanded like any other (QA 03.12)
    assert s["to_be"] == {"money": D("700") + D("800") + D("900") + D("650") + D("1200"), "count": 5}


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
def test_debts_are_the_companies_open_balance_itself_with_each_partly_paid_remainder_once():
    """Until 07.12 the companies' "יתרה פתוחה" left the partly paid out, and the summary added their remainders converted
    from VAT. Since, that tab holds them before VAT (the board's "יתרה לתשלום (ללא מע"מ)"), and the debts are its figure."""
    s, v = part(), built()
    assert inv(s, 2)["money"] == D("10000") - D("5900") / D("1.18") == D("5000.00")
    assert (inv(s, 2)["partial"], inv(s, 2)["whole"]) == ("balance", D("10000"))
    assert s["debts"]["money"] == v["b2b"]["open"]
    rows = {r["id"]: r for r in v["b2b"]["rows"]}
    assert [rows[i]["open_money"] for i in ("2", "3", "9")] == [D("5000.00"), D("2000"), D("250.00")]   # 9: an exception


def test_a_partly_paid_charge_without_its_paid_amount_counts_whole_and_is_said():
    s = part()
    assert (inv(s, 3)["money"], inv(s, 3)["partial"]) == (D("2000"), "unknown")
    assert s["notes"]["partial_unknown"] == 1
    assert any("לא הוקלד סכום ששולם" in x for x in s["notes_said"]["debts"])     # said under the debts it changes


def test_a_charge_in_exception_counts_by_its_bucket_and_one_without_an_amount_by_none():
    s, v = part(), built()
    states = {r["id"]: r["state"] for r in v["b2b"]["rows"]}
    assert [states[str(i)] for i in (6, 8, 9, 10)] == ["exception"] * 4
    assert inv(s, 8)["money"] == D("400") and inv(s, 9)["money"] == D("250.00") and inv(s, 6)["money"] == D("250")
    assert not any(i["id"] == "10" for c in s["customers"] for i in c["invoices"])    # billed, no amount: no debt
    assert (s["notes"]["no_amount_billed"], s["notes"]["no_amount"]) == (1, 1)       # 10 billed, 14 not billed yet


def test_a_billed_charge_with_no_demand_day_has_no_date_and_its_month_falls_back_to_b2b2c_month():
    s = part()
    assert (inv(s, 6)["bucket"], inv(s, 6)["due"], inv(s, 6)["month"]) == ("no_date", "", "")
    assert inv(s, 6)["month_label"] == sm.NO_MONTH_WORD
    assert (inv(s, 7)["bucket"], inv(s, 7)["month"], inv(s, 7)["month_label"]) == ("no_date", "2026-08", "אוגוסט 2026")
    assert s["months"][7]["b2b"] == D("300") and s["months"][7]["open"] == D("300")         # August
    no_month = {x["key"]: x for x in s["months_outside"]}["no_month"]
    assert (no_month["b2b"], no_month["open"], no_month["count"]) == (D("250"), D("250"), 1)
    assert s["buckets"][5] == {"key": "no_date", "label": "ללא מועד", "money": D("550"), "count": 2,
                               "no_terms": {"money": D(0), "count": 0}}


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


def test_past_due_holds_partial_remainders_and_is_the_companies_overdue_since_07_12():
    """"עבר המועד" holds a partly paid remainder past its date. Since 07.12 so does the companies' "מתוכה בפיגור"
    (view.past_due_money, the hostile review of 07.12), so the two are one sum, and more than the state "בפיגור"."""
    s, v = part(), built()
    late = [i for c in s["customers"] for i in c["invoices"] if i["bucket"] == "late"]
    assert {i["state"] for i in late} >= {"overdue", "partial"}
    assert s["debts"]["late"] == sum((i["money"] for i in late), D(0)) == v["b2b"]["overdue"]
    assert s["debts"]["late"] > v["b2b"]["numbers"]["overdue"]["money"]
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
    # November: 2 and 6 came in, and 3's refund went out on 05.11 (15.12: a refund in the month of its "תאריך החזר")
    assert s["revenue"]["month"] == s["months"][10]["total"] == D("4200") + ex(D("2360") + D("590") - D("1180"))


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


def test_qa_a_voucher_cohorts_charge_is_to_be_demanded_like_any_other():
    """QA 03.12 (important): a charge whose "קוד קורס" named a priced voucher cohort was kept out of "עוד יידרש", and once
    billed its debt was taken off "עוד צפוי להיגבות", both "because the cohort's balance is in the vouchers already". On the
    live reading all 15 such charges were the ministry's share per graduate ("לפי מסיימי קורס"): its money to Analiza, while
    the cohort's "יתרה לגבייה" is what the students owe of the price. Two payers, two sums. The code is not read now: such
    a charge is to be demanded, owed and expected like any other, and no word says its money is in the vouchers."""
    s = part()
    # charge 15 (pending, 1,200, of cohort A700, priced, on the track): in "עוד יידרש", under "ללא חודש" (no date at all)
    assert s["to_be"] == {"money": D("4250"), "count": 5}
    assert s["bill"]["cells"]["no_month"] == {"money": D("2100"), "count": 2, "no_amount": 1}
    assert cust(s, "A3")["to_be"] == D("900") + D("1200")
    # the vouchers counted (here the approved part: E2's request waits for a decision and is apart, Nadav 09.12), and the
    # expected is the three, nothing taken off
    assert s["vouchers"]["money"] == ex(D("8000")) == s["vouchers"]["approved"]
    assert [(a["key"], a["money"]) for a in s["vouchers"]["apart"]] == [("submitted", ex(D("10000")))]
    assert s["expected"] == {"money": s["debts"]["money"] + D("4250") + ex(D("8000")), "vouchers_in": True}
    # the code is not read: off the track, or no code at all, the same figures
    off = part(cohorts=[coh("C1", "A700", price="10,000", roster=["E1"], flow_="1")])
    plain = part(b2_rows=[dict(r, **{fd.B2["course"]: ""}) for r in B2_ROWS])
    assert off["to_be"] == plain["to_be"] == s["to_be"] and plain["debts"] == s["debts"]
    # nothing on the tab says a charge's money is counted in the vouchers
    texts = [x["text"] for p in s["legend"] for x in p["items"]] + list(s["words"].values()) + [
        n for part_ in s["notes_said"].values() for n in part_]
    assert not [x for x in texts if 'כבר ב"שוברים"' in x or "מחזור שוברים" in x or "פחות חובות" in x]
    assert {"voucher_excluded", "voucher_billed"}.isdisjoint(s["notes"]) and "voucher_billed" not in s["expected"]


def test_the_expected_counts_the_vouchers_approved_or_at_the_head_office_and_says_every_other_part_apart_in_no_sum():
    """Chava 07.12: "לגבי היתרת חוב של הסטודנטים שיהיה רק מה שזה מאושר ממתין לתשלום וגם מה שזה בטיפול מטה. מה שלא הוגש
    לא צריך הכנס ליתרת החוב של הסטודנטים. שנוכל לדעת בודאות עוד כמה כסף צפוי להכנס לנו מהסטודנטים." And 26.11: "טרם
    הוגש: צפי לא ודאי. בכל זאת תציג את זה בנפרד ואל תמחק". Nadav 09.12: "מניחים שתהיה השלמת תשלום רק לסטטוסים מתקדמים
    כמו מאושר מחכה לגבייה או בטיפול מטה" - the build of 07.12 counted "הוגש – ממתין להחלטה" too. One student of 10,000 in
    each voucher status: the expected holds the three at an advanced stage (approved, at HQ, waiting for budget), and the
    four others are said apart, each its own."""
    statuses = {"V1": "1", "V2": "0", "V3": "8", "V4": "9", "V5": "17", "V6": "4", "V7": ""}
    v = built(cohorts=[coh("C9", "A900", price="10,000", roster=list(statuses))],
              enrollments=[enr(i, "C9", voucher=x) for i, x in statuses.items()])
    t, s = v["b2c"]["cohorts"]["totals"], v["summary"]
    # "לפי מחזור" is as it was: every part, the balance the whole
    assert {k: t["part_" + k] for k in ch.PARTS} == {"approved": D(10000), "submitted": D(10000), "hq": D(20000),
                                                    "not_submitted": D(10000), "settled": D(10000), "no_status": D(10000)}
    vo = s["vouchers"]
    assert vo["money"] == ex(D(30000)) == D("25423.73")
    assert [(a["key"], a["label"], a["money"]) for a in vo["apart"]] == [
        (k, ch.PARTS[k]["label"], D("8474.58")) for k in ("submitted", "not_submitted", "settled", "no_status")]
    assert (vo["balance"], vo["approved"]) == (ex(D(70000)), ex(D(10000)))     # the small card's, as "לפי מחזור"
    assert s["expected"] == {"money": s["debts"]["money"] + s["to_be"]["money"] + D("25423.73"), "vouchers_in": True}
    assert_ties(v, TODAY)
    # a part with no money is not said; with every voucher approved or at the head office, nothing is
    v = built(cohorts=[coh("C9", "A900", price="10,000", roster=["V1", "V5"])],
              enrollments=[enr("V1", "C9", voucher="1"), enr("V5", "C9", voucher="17")])
    assert [a["key"] for a in v["summary"]["vouchers"]["apart"]] == ["not_submitted"]
    v = built(cohorts=[coh("C9", "A900", price="10,000", roster=["V1", "V3", "V4"])],
              enrollments=[enr("V1", "C9", voucher="1"), enr("V3", "C9", voucher="8"), enr("V4", "C9", voucher="9")])
    assert v["summary"]["vouchers"]["apart"] == []
    assert v["summary"]["vouchers"]["money"] == ex(D(30000))
    # the legend says which parts are in, and that the rest are said apart
    text = next(x["text"] for p in part()["legend"] for x in p["items"] if sm.VOUCHERS_APART_WORD in x["term"])
    assert all('"%s"' % ch.PARTS[k]["label"] in text for k in ch.PARTS)


@pytest.mark.parametrize("why", ["track_refused", "students_failed"])
def test_the_cohorts_unread_leave_the_vouchers_out_said_in_their_own_words_and_exclude_nothing(why):
    v = built(cohorts_read={"ok": False, "reason": why})
    s = v["summary"]
    assert s["vouchers"] == {"state": "unread", "money": None, "balance": None, "approved": None, "apart": [],
                             "said": v["b2c"]["cohorts"]["said"]}
    assert s["expected"] == {"money": s["debts"]["money"] + s["to_be"]["money"], "vouchers_in": False}
    assert s["to_be"]["count"] == 5 == part()["to_be"]["count"]       # the vouchers read or not, the same charges
    assert_ties(v, TODAY)


def test_the_cohorts_crashed_leave_the_vouchers_out_and_the_summary_stands(monkeypatch):
    def boom(*_a, **_k):
        raise ZeroDivisionError("x")
    monkeypatch.setattr(ch, "build_cohorts", boom)
    v = built()
    assert v["b2c"]["cohorts"]["state"] == "error" and v["summary"]["state"] == "ok"
    assert v["summary"]["vouchers"] == {"state": "error", "money": None, "balance": None, "approved": None, "apart": [],
                                        "said": ch.CRASHED_SAID}
    assert v["summary"]["expected"]["vouchers_in"] is False


def test_a_cohort_line_that_does_not_tie_keeps_its_money_and_says_so():
    v = built()
    cohorts = dict(v["b2c"]["cohorts"], checks={"ties": False})
    got = sm.build_summary(v["b2c"]["rows"], v["b2c"]["periods"], v["b2b"]["rows"], cohorts, TODAY)
    assert got["vouchers"]["money"] == ex(D("8000")) and got["vouchers"]["said"] == ch.NOT_TIED


def test_to_be_demanded_by_its_month_a_passed_one_said_and_no_month_last():
    """Rule 18 (16.12): the billing forecast's columns, the same every day, their months' names the day's; what is to be
    demanded in its demand month's (else its "B2B2C Month"'s), a passed one in "מחודשים שעברו", neither date last."""
    s = part()
    assert [(x["key"], x["label"], x["past"]) for x in s["bill"]["columns"]] == [
        ("past", "מחודשים שעברו", True), ("m0", "נובמבר 2026", False), ("m1", "דצמבר 2026", False),
        ("m2", "ינואר 2027", False), ("later", "מאוחר יותר", False), ("no_month", "ללא חודש", False)]
    assert {k: (x["money"], x["count"], x["no_amount"]) for k, x in s["bill"]["cells"].items()} == {
        "past": (D("650"), 1, 0), "m0": (D("700"), 1, 0), "m1": (D("800"), 1, 0), "m2": (D(0), 0, 0),
        "later": (D(0), 0, 0), "no_month": (D("2100"), 2, 1)}
    assert (s["bill"]["money"], s["bill"]["count"], s["bill"]["no_amount"]) == (D("4250"), 5, 1)
    a4 = cust(s, "A4")["bill"]
    assert a4["cells"]["past"] == {"money": D("650"), "count": 1, "no_amount": 0} and cust(s, "A4")["to_be"] == D("650")
    assert [(x["id"], x["col"], x["month_label"], x["billing"]) for x in a4["lines"]] == [
        ("20", "past", "אוקטובר 2026", "מאושר לחיוב")]
    # the columns on the first day of a year: December past, January the current
    cols = part(today=date(2027, 1, 3))["bill"]["columns"]
    assert [x["label"] for x in cols][1:4] == ["ינואר 2027", "פברואר 2027", "מרץ 2027"]


def test_rule_18_counts_by_month_what_has_no_amount_yet_and_lists_a_company_of_such_charges_alone():
    """Nadav 16.12: "להוסיף בחשבונאי צפי לחודש של מה שאין לו עדיין סכומים כמה כאלה יהיו ללקוח". A charge not billed yet
    with no amount ("בספירת תלמידים", "ממתין לסכום", or approved with none) is counted in its month's cell of its company,
    never summed; a cancelled one and a billed one are not here; a company of such charges alone is listed."""
    extra = [
        charge(30, billing="7", amount="", account="A6", demand="2026-12-05", invoice=""),      # December: m1
        charge(31, billing="9", amount="", account="A6", demand="", invoice="", month="2027-03"),  # its B2B2C Month: later
        charge(32, billing="7", amount="", account="A6", demand="2026-08-01", invoice=""),      # a month passed
        charge(33, billing="2", amount="", account="A6", demand="2026-12-05", invoice=""),      # cancelled: nowhere
        charge(34, billing="1", amount="", account="A1", demand="2026-11-15", invoice=""),      # approved with none
    ]
    v = built(b2_rows=B2_ROWS + extra, accounts=ACCOUNTS + [acct("A6")])
    assert_ties(v, TODAY)
    s = v["summary"]
    a6 = cust(s, "A6")
    assert (a6["name"], a6["money"], a6["revenue"], a6["to_be"], a6["count"]) == ("לקוח A6", D(0), D(0), D(0), 0)
    assert {k: (x["money"], x["count"], x["no_amount"]) for k, x in a6["bill"]["cells"].items()} == {
        "past": (D(0), 0, 1), "m0": (D(0), 0, 0), "m1": (D(0), 0, 1), "m2": (D(0), 0, 0), "later": (D(0), 0, 1),
        "no_month": (D(0), 0, 0)}
    assert [(x["id"], x["col"], x["money"], x["billing"], x["month_label"]) for x in a6["bill"]["lines"]] == [
        ("32", "past", None, "בספירת תלמידים", "אוגוסט 2026"), ("30", "m1", None, "בספירת תלמידים", "דצמבר 2026"),
        ("31", "later", None, "ממתין לסכום", "מרץ 2027")]
    assert a6["bill"]["no_amount"] == 3 == a6["notes"]["no_amount"] and a6["bill"]["said"] == []
    # the approved one with no amount: in "חריג, לבדיקה" on the companies' tab, and here in its month's count
    a1 = cust(s, "A1")["bill"]
    assert a1["cells"]["m0"] == {"money": D("700"), "count": 1, "no_amount": 1}
    assert [x["id"] for x in a1["lines"]] == ["34", "11", "12"]          # by column, then month, then demand day
    # the whole: every company's counts, its money what is to be demanded, the exceptions with an amount said under it
    assert (s["bill"]["no_amount"], s["bill"]["money"], s["bill"]["count"]) == (5, s["to_be"]["money"], 5)
    assert s["bill"]["said"] == sm.notes_said({"exception_not_billed": 2})["expected"] and len(s["bill"]["said"]) == 1
    # with nothing to bill and nothing without an amount, a company is not listed for it
    gone = built(b2_rows=B2_ROWS + [extra[3]], accounts=ACCOUNTS + [acct("A6")])["summary"]
    assert "A6" not in {c["key"] for c in gone["customers"]}


def test_review_1612_a_lines_billing_state_is_read_by_its_index_never_by_its_labels_text():
    """The review of 16.12, finding 1: a line of the billing forecast said its "מצב חיוב" by the label's text, so a label
    renamed in monday (its index the same: the desk counts it as drift and reads it by its index) said "חריג, לבדיקה"
    while its charge was counted in its column, and an index whose label has no name said the same. Read by its index:
    the desk's word for a known index whatever its text, "חריג, לבדיקה" for an index the desk does not know, and for none
    its own word, "ללא מצב חיוב" (the desk check of 16.12: a line with no word read as a state the page had missed). And
    each line names its charge (the review of 16.12: lines of one company in one column read alike)."""
    renamed = charge(40, billing="9", amount="", account="A6", demand="2026-11-20", invoice="")
    renamed[fd.B2["billing"]] = "ממתין לנתונים"            # the same index, another text: drift
    unnamed = charge(41, billing="7", amount="", account="A6", demand="2026-12-05", invoice="")
    unnamed[fd.B2["billing"]] = ""                        # an index whose label has no name
    unknown = charge(42, billing="31", amount="", account="A6", demand="2026-12-10", invoice="")
    blank = charge(43, billing="", amount="", account="A6", demand="2026-12-12", invoice="")
    for r, name in zip((renamed, unnamed, unknown, blank), ("קורס א · מקדמה", "קורס א · 2026-12", "קורס ב", "קורס ג")):
        r["name"] = name
    v = built(b2_rows=B2_ROWS + [renamed, unnamed, unknown, blank], accounts=ACCOUNTS + [acct("A6")])
    assert_ties(v, TODAY)
    s = v["summary"]
    a6 = cust(s, "A6")["bill"]
    assert [(x["id"], x["col"], x["billing"], x["name"]) for x in a6["lines"]] == [
        ("40", "m0", "ממתין לסכום", "קורס א · מקדמה"), ("41", "m1", "בספירת תלמידים", "קורס א · 2026-12"),
        ("42", "m1", "חריג, לבדיקה", "קורס ב"), ("43", "m1", sm.BILL_NO_STATE_WORD, "קורס ג")]
    # each counted in its month's cell, whatever its label says
    assert (a6["cells"]["m0"]["no_amount"], a6["cells"]["m1"]["no_amount"], a6["no_amount"]) == (1, 3, 4)
    # every word a line says is a term of the legend
    terms = sm.legend_terms(s["legend"])
    assert {x["billing"] for x in a6["lines"]} <= terms
    assert [sm.bill_chip(i) for i in ("0", "1", "7", "9", "31", "")] == [
        fd.BILLING["0"], fd.BILLING["1"], fd.BILLING["7"], fd.BILLING["9"], fd.B2B_STATES["exception"]["label"],
        "ללא מצב חיוב"]
    assert set(sm.BILL_LABELS) | {sm.BILL_NO_STATE_WORD} <= terms
    # the legend says what the word means and where the companies' tab holds such a charge
    item = [i for part in s["legend"] for i in part["items"] if sm.BILL_NO_STATE_WORD in i["term"].split(" · ")]
    assert len(item) == 1
    assert '"ללא מצב חיוב": מצב החיוב ריק בלוח' in item[0]["text"]
    assert 'ב"%s"' % fd.B2B_STATES["pending"]["label"] in item[0]["text"]
    assert "בלי מילה לידו" not in item[0]["text"]


def test_review_1612_the_legend_and_the_lines_under_the_titles_say_what_the_tab_does():
    """Findings 3, 4, 5, 8, 9 and 10: "תזרים" read as the whole cash flow; "חשבונאי" was both a sub-tab and the books
    card's basis; the line under the billing forecast's title said a month with no fallback; the legend of the rows outside
    the table did not say the revenue's months count them; "חשבונאי" did not name its two small cards; and the charges in
    "חריג, לבדיקה" are said under the billing forecast too."""
    w = sm.summary_words(TODAY)
    items = {x["term"]: x["text"] for p in sm.summary_legend(TODAY) for x in p["items"]}
    cash, books = items[sm.BASIS_CASH], items[sm.BASIS_BOOKS]
    assert "תזרים מלא הוא כל הכסף שנכנס ויוצא בפועל" in cash and "ההוצאות עוד לא כאן" in cash
    assert 'והכרטיסים "%s" ו"%s"' % (w["receipts"], w["books"]) in books
    assert w["revenue_books_basis"] == "לפי תאריך המסמך." and sm.BASIS_BOOKS not in w["revenue_books_basis"]
    assert "(ובלעדיו, החודש שב-B2B2C Month)" in w["bill_about"]
    outside, = [x for x in items.values() if x.startswith("מתחת לטבלה, כשיש בהן משהו")]
    assert 'מתחת ל"%s" גם כמה שורות יש בכל אחת.' % w["months"] in outside
    apart, = [x for k, x in items.items() if k.startswith("חיובים שעוד לא חויבו ב")]
    assert 'מתחת ל"%s" ומתחת ל"%s"' % (w["expected"], w["bill"]) in apart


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
        assert c["buckets"] == {b["key"]: {k: b[k] for k in ("money", "count", "no_terms")} for b in alone["buckets"]}
        assert c["last_year"] == alone["last_year"] is None and c["notes_said"] == alone["notes_said"]
        assert {k: c["notes"][k] for k in c["notes"]} == {k: alone["notes"][k] for k in c["notes"]}, c["key"]
        assert s["ranges"][c["key"]] == alone["ranges"]["*"]
        assert c["bill"]["cells"] == alone["bill"]["cells"] and c["bill"]["no_amount"] == alone["bill"]["no_amount"]
        assert c["bill"]["lines"] == alone["customers"][0]["bill"]["lines"] and c["bill"]["said"] == alone["bill"]["said"]
        assert [(m["key"], m["b2b"], m["open"], m["late"]) for m in c["months"]] == [
            (m["key"], m["b2b"], m["open"], m["late"]) for m in alone["months"]]
        assert [(x["key"], x["b2b"], x["open"], x["late"]) for x in c["months_outside"]] == [
            (x["key"], x["b2b"], x["open"], x["late"]) for x in alone["months_outside"]]
        assert c["invoices"] == alone["customers"][0]["invoices"]


def test_an_invoice_says_its_number_its_month_its_date_and_how_its_money_was_counted():
    s = part()
    assert inv(s, 1) == {"id": "1", "account": "A1", "ref": "501", "month": "2026-09", "month_label": "ספטמבר 2026", "money": D("1000"),
                         "whole": D("1000"), "partial": "", "due": "2026-10-30", "terms": "שוטף+30", "days_late": 10,
                         "bucket": "late", "state": "overdue", "col": "d1_30"}
    assert inv(s, 7)["ref"] == "" and s["notes"]["ref_missing"] == 1
    assert {i["partial"] for c in s["customers"] for i in c["invoices"]} == set(sm.PARTIAL_WORDS)


def test_a_payment_label_the_desk_does_not_know_is_revenue_but_no_debt_and_is_said():
    s = part()
    assert not any(i["id"] == "19" for c in s["customers"] for i in c["invoices"])
    assert s["notes"]["status_unknown"] == 1 and any("תווית שהמסך לא מכיר" in x for x in s["notes_said"]["debts"])


def test_the_small_numbers_are_the_students_tabs_own_converted_once():
    s, v = part(), built()
    whole = v["b2c"]["periods"][0]["states"]
    assert s["small"]["refunds"] == {"count": whole["refund_to_execute"]["count"],
                                     "money": ex(whole["refund_to_execute"]["money"])} == {"count": 1, "money": D("200.00")}
    # 6 (of 1.11) and 9 (made 20.10) have waited a week or more; 9 the longest
    assert s["small"]["receipts"] == {"count": whole["receipt_pending"]["count"], "late": 2, "oldest_days": 20}
    assert (s["small"]["books"], s["small"]["amount_with_vat"]) == (None, None)    # no books part laid: not known
    none = part(sc_rows=[sc(1)])
    assert none["small"]["receipts"] == {"count": 0, "late": 0, "oldest_days": None}


def test_qa_on_the_year_turn_the_closed_year_stays_in_the_table_with_its_own_total():
    """QA 03.12 (important): on 1 January the table restarted - "הכנסות 2027" was the new year's few days, the months table
    one row, and all of 2026 one line "לפני 2027" added to 2025's, so the closed year's revenue could be read nowhere and its
    debts by month were one line; a company with 2026's revenue alone left "חברה". The table holds the year before now
    (never before January 2026), its months and its own total, beside the new year; the line before it is before 2026."""
    jan = date(2027, 1, 3)
    rows = B2_ROWS + [charge(30, payment="1", amount="7000", account="A6", demand="2026-05-10", invoice="530")]
    accounts = ACCOUNTS + [acct("A6", "שוטף+30")]
    v = built(today=jan, b2_rows=rows, accounts=accounts)
    s = v["summary"]
    assert [m["key"] for m in s["months"]] == ["2026-%02d" % m for m in range(1, 13)] + ["2027-01"]
    assert [m["now"] for m in s["months"]] == [False] * 12 + [True] and s["words"]["revenue"] == "הכנסות 2027"
    # the year's revenue is the new year's; the closed year's is its own total line, the same as on its last day
    assert s["revenue"]["total"] == s["months"][-1]["total"] == s["months_total"]["total"]
    dec31 = built(today=date(2026, 12, 31), b2_rows=rows, accounts=accounts)["summary"]
    assert s["last_year"]["label"] == 'סה"כ 2026' and s["last_year"]["year"] == 2026
    for k in ("b2b", "students", "total", "open"):
        assert s["last_year"][k] == dec31["months_total"][k], k
    assert s["last_year"]["total"] > 0 and dec31["last_year"] is None
    # the line before the table is 2025's alone - never 2025 and 2026 added together - and it counts its own rows
    earlier = {x["key"]: x for x in s["months_outside"]}["earlier"]
    before = {x["key"]: x for x in part(b2_rows=rows, accounts=accounts)["months_outside"]}["earlier"]
    assert earlier["label"] == "לפני 2026" and s["notes"]["earlier"] == earlier["count"] == 3
    assert {k: earlier[k] for k in ("b2b", "students", "open", "count")} == {k: before[k] for k in ("b2b", "students", "open", "count")}
    # a company with 2026's revenue alone is still in "חברה", its months and its year's total its own
    a6 = cust(s, "A6")
    assert (a6["revenue"], a6["last_year"]["b2b"], a6["months"][4]["b2b"]) == (D(0), D("7000"), D("7000"))
    assert_ties(v, jan)
    # two years at most: in 2028 the table starts with 2027, and 2026 is said before it
    later = built(today=date(2028, 3, 1))["summary"]
    assert [later["months"][0]["key"], later["months"][-1]["key"], len(later["months"])] == ["2027-01", "2028-03", 15]
    assert later["months_outside"][0]["label"] == "לפני 2027" and later["last_year"]["label"] == 'סה"כ 2027'
    # in 2026 the table is the year's alone, as before
    assert part()["last_year"] is None and [m["key"] for m in part()["months"]] == ["2026-%02d" % m for m in range(1, 12)]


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
          "col_total", "col_open_month", "col_open_late", "now", "year_total", "small_vouchers",
          "vouchers_balance", "vouchers_approved", "refunds", "receipts", "receipts_oldest", "books", "books_students",
          "books_companies", "books_documents", "amount_with_vat", "books_unclear", "no_terms_short", "receipts_late_one",
          "receipts_late", "vouchers_apart", "inv_title", "inv_count", "inv_money",
          # the month's revenue report (rule 16; 08.12, Chava)
          "rev_title", "rev_month", "rev_split", "rev_excl", "rev_share", "rev_students", "rev_docs", "rev_sum", "rev_b2b",
          "rev_share_b2b", "rev_total", "rev_total_b2b", "rev_credits", "rev_credits_share", "rev_documents",
          "rev_side_b2b", "rev_side_students", "rev_side_unclear", "rev_line_invoice_receipts", "rev_line_invoices",
          "rev_line_credits", "rev_line_net", "rev_mark_refund", "rev_mark_refund_pending", "rev_mark_cancelled",
          "rev_mark_unknown", "rev_type_b2b", "rev_type_students", "rev_type_unclear", "rev_col_number", "rev_col_date",
          "rev_col_key", "rev_col_card", "rev_col_type_of", "rev_col_incl", "rev_col_excl", "rev_col_doc_type",
          "rev_col_customer", "rev_col_mark", "rev_col_why",
          # 09.12, slice 2: the profit and loss by account at the report's head (app/desk/revenue_pl.py)
          "rev_pl_title", "rev_pl_key", "rev_pl_not_read", "rev_pl_docs", "rev_pl_gap",
          # 09.12: the forecast and the month cut (tests/test_desk_summary_forecast.py)
          "forecast", "fc_past", "fc_ahead", "fc_students", "fc_to_be", "cut", "cut_all",
          # 15.12: the books' revenue at the tab's head (rule 17)
          "revenue_books",
          # 16.12: the two sub-tabs, the months drawn twice, the billing forecast (rule 18; Pini, Nadav)
          "sub_accounting", "sub_cash", "months_debts", "bill", "bill_past", "no_amount")
SENTENCES = ("boxes_about", "months_about", "vouchers_not_in", "days", "legend_about", "empty", "empty_run", "rows",
             "inv_about", "rev_about", "rev_missing", "rev_no_total", "forecast_about", "cut_wait", "cut_failed", "cut_again",
             "fc_empty", "cut_none_company",
             # 15.12: how each revenue card counts, a line of its own (rule 17; its terms are the legend's, BASES)
             "revenue_basis", "revenue_basis_company", "revenue_books_basis",
             # 16.12: the two sub-tabs (rule 18)
             "months_debts_about", "months_about_company", "bill_about", "bill_empty", "bill_empty_company")


def test_every_word_the_page_draws_is_a_term_of_the_summarys_own_legend():
    for today in (TODAY, date(2026, 12, 2), date(2027, 1, 3)):
        s = part(today=today)
        terms = sm.legend_terms(s["legend"])
        assert set(s["words"]) == set(LABELS) | set(SENTENCES)
        missing = [k for k in LABELS if s["words"][k] not in terms]
        assert not missing, missing
        for label in [b["label"] for b in s["buckets"]] + [x["label"] for x in s["months_outside"]] + (
                [s["last_year"]["label"]] if s["last_year"] else []):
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
    texts += list(s["words"].values()) + [n for x in s["notes_said"].values() for n in x] + [sm.CRASHED_SAID,
                                                                                            sm.VOUCHERS_NOT_IN]
    texts += [b["label"] for b in s["buckets"]] + [x["label"] for x in s["months_outside"]]
    bad = [t for t in texts if "\u2014" in t or "\u2192" in t or "->" in t or re.search(r"MON-\d", t)]
    assert not bad, bad
    found = [(r, t) for t in texts for r in RETIRED if r in t]
    assert not found, found


def test_every_note_is_said_in_one_sentence_singular_or_plural_and_only_when_not_zero():
    notes = {k: 0 for k in sm.NOTE_ORDER}
    assert sm.notes_said(notes) == {"revenue": [], "debts": [], "expected": []}
    said = dict(sm.NOTE_SAID)
    for k in sm.NOTE_ORDER:
        one, many = sm.notes_said(dict(notes, **{k: 1})), sm.notes_said(dict(notes, **{k: 3}))
        if k not in said:      # counted, and said by the tab elsewhere: its row, its box, its line under the table
            assert one == many == sm.notes_said(notes), k
            continue
        assert [len(x) for x in one.values()] == [len(x) for x in many.values()] == [
            int(p == said[k]) for p in sm.NOTE_PARTS], k
        assert "3" in many[said[k]][0] and "1" not in one[said[k]][0], k
    assert set(part()["notes"]) == set(sm.NOTE_ORDER) and set(said) <= set(sm.NOTE_ORDER)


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
    # 16.12: every event of the tab carries its sub-tab as `st`, and a sub-tab pressed is a `state` event
    assert usage.SUMMARY_SUBS == tuple(k for k, _w in sm.SUBS)
    good += [dict(e, st=sub) for e in good for sub in usage.SUMMARY_SUBS]
    good += [{"k": "state", "t": 11, "tab": "summary", "st": sub} for sub in usage.SUMMARY_SUBS]
    rows, refused = usage.clean_batch({"desk": "finance", "session": "kqjwhxgyfzdtsuae", "events": good}, 7)
    assert refused == 0 and len(rows) == len(good) and {r["tab"] for r in rows} == {"summary"}
    assert {r["state"] for r in rows} == {""} | set(usage.SUMMARY_SUBS)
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
    # the sub-tabs (16.12): named where `state` is, and in the `state` kind's line
    head = text.split("## 1.")[1].split("|")[0]
    assert all("`%s`" % sub in head and "`%s`" % sub in rows["`state`"] for sub in usage.SUMMARY_SUBS)


# ---- 8. the hostile review of 02.12: each confirmed finding with its test ------------------------------------------------
DEC2 = date(2026, 12, 2)


def _voucher_view(billing, payment, invoice="", paid="", read=True) -> dict:
    """One charge of the voucher cohort A700 (its balance 10,000 before VAT: one approved student, no payment) in a state."""
    rows = [charge(1, billing=billing, payment=payment, amount="10000", account="A1", demand="2026-11-20", invoice=invoice,
                   paid=paid, course="A700")]
    over = {} if read else {"cohorts_read": {"ok": False, "reason": "track_refused"}}
    return fd.build_view(reading(b2_rows=rows, sc_rows=[], cohorts=[coh("C1", "A700", price="11,800", roster=["E1"])],
                                 enrollments=[enr("E1", "C1", voucher="1")], **over), DEC2)


def test_qa_the_ministrys_charge_of_a_voucher_cohort_is_counted_in_every_state():
    """QA 03.12 (important), on the review's own fixture of 02.12: one charge of 10,000 of the voucher cohort A700 (whose
    balance is 10,000: one approved student who paid nothing). The review held "עוד צפוי להיגבות" at 10,000 in every state,
    the charge's money taken as the cohort's; it is the ministry's money beside the students' balance, so the expected holds
    both while it is owed - 20,000 to be demanded or billed, 15,000 once 5,900 of its 11,800 came in - and the vouchers'
    10,000 alone once it is paid (it is revenue then). The vouchers' card never moves with the charge."""
    states = {"pending": ("7", "2", "", ""), "approved": ("1", "2", "", ""), "billed": ("6", "2", "900", ""),
              "partial": ("6", "0", "900", "5900"), "paid": ("6", "1", "900", "")}
    views = {name: _voucher_view(*x) for name, x in states.items()}
    got = {name: v["summary"] for name, v in views.items()}
    assert {n: x["expected"]["money"] for n, x in got.items()} == {
        "pending": D("20000.00"), "approved": D("20000.00"), "billed": D("20000.00"), "partial": D("15000.00"),
        "paid": D("10000.00")}
    assert {n: x["vouchers"]["money"] for n, x in got.items()} == {n: D("10000.00") for n in states}
    for v in views.values():
        assert_ties(v, DEC2)
    assert got["pending"]["to_be"] == got["approved"]["to_be"] == {"money": D("10000"), "count": 1}
    assert got["billed"]["debts"]["money"] == D("10000") and got["partial"]["debts"]["money"] == D("5000.00")
    assert got["paid"]["debts"]["money"] == 0 and got["paid"]["revenue"]["b2b"] == D("10000")
    # the vouchers not in: the charge alone, as any charge
    unread = _voucher_view("6", "2", "900", read=False)["summary"]
    assert unread["expected"] == {"money": D("10000"), "vouchers_in": False}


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
    assert s["notes_said"]["expected"] == [
        '3 חיובים שעוד לא חויבו נמצאים ב"חריג, לבדיקה" בלשונית הלקוחות העסקיים, ולא נספרו באף סכום כאן.']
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
    assert ('הוא ב"עוד יידרש", חוץ מחיוב ב"חריג, לבדיקה", שלא נספר כאן ונאמר מתחת ל"עוד צפוי להיגבות" ומתחת ל"%s".'
            % s["words"]["bill"]) in revenue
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
    assert sm.CRASHED_SAID == ('לא ניתן להציג את המספרים של "סיכום": החישוב שלהם נכשל. יש לפתוח פנייה בפורטל אנליזה לבדיקת התקלה בשרת. '
                               'שתי הלשוניות האחרות מוצגות כרגיל.')
    assert "לא מוצגת" not in sm.CRASHED_SAID and sm.not_built(TODAY)["said"] == sm.CRASHED_SAID


def test_review_what_is_to_be_demanded_with_no_month_is_said_as_the_months_say_it():
    """Finding 12: a charge to be demanded with neither date was "ללא מועד" on the line under the months, which call the
    same condition "ללא חודש" - while the box "ללא מועד" holds the debts with no demand day, a month or not."""
    s = part()
    last = s["bill"]["columns"][-1]
    assert (last["key"], last["label"]) == ("no_month", sm.NO_MONTH_WORD) == ("no_month", s["months_outside"][2]["label"])
    assert sm.NO_DATE_BOX not in [x["label"] for x in s["bill"]["columns"]]
    # since 16.12 the line under the months is the billing forecast (rule 18), its legend's entry the one that says it
    text = _legend_of(s, s["words"]["bill"])
    assert '"ללא חודש"' in text and sm.NO_DATE_BOX not in text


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
    for gone in ("הסטודנטים והשוברים", w["amount_with_vat"], "והמספרים הקטנים", "פערים מול חשבשבת"):
        assert gone in company, gone
    # QA 03.12: what is said under the figures stays, the company's own (its line carries its notes)
    assert "וגם מה שכתוב מתחת למספרים שלמעלה הוא שלה" in company and "וההערות" not in company


def test_review_the_legend_quotes_its_terms_inside_a_sentence():
    """Finding 15: "חובות לקוחות, ועוד עוד יידרש, ועוד שוברים." - a term pasted bare after "ועוד"."""
    s = part()
    assert not [x["text"] for p in s["legend"] for x in p["items"] if "ועוד עוד" in x["text"]]
    expected = _legend_of(s, s["words"]["expected"])
    assert expected.startswith('חובות לקוחות, ועוד "עוד יידרש", ועוד "שוברים".') and 'שב"שוברים"' in expected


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
    assert s["vouchers"]["balance"] == ex(totals["balance"]) == D("15254.24")
    assert s["vouchers"]["approved"] == ex(totals["part_approved"]) == D("6779.66")
    assert s["vouchers"]["balance"] != s["vouchers"]["approved"]
    # what is expected is the parts counted (rule 9): here the approved one alone, E2's request waits for a decision
    assert s["vouchers"]["money"] == D("6779.66") != s["vouchers"]["balance"]
    assert s["expected"]["money"] == s["debts"]["money"] + s["to_be"]["money"] + D("6779.66")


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


# ---- 9. the QA of 03.12 (Pini's eyes, the real reading): each confirmed improvement with its test -------------------------
def test_qa_the_past_due_says_how_much_of_it_is_dated_by_the_demand_day_for_want_of_terms():
    """QA 03.12 (important): a company with no "תנאי תשלום" has its expected date on the demand day, so each invoice of it
    is past due the day after - 6 of the 10 in the live "כבר עבר", while the words over the boxes said every date was what
    the agreement says. Each box carries how much of it is so dated (`no_terms`), for all and for each company, by the rule
    of the date itself: no terms, "אחר" (or a word the desk does not know), and a charge of no company alike."""
    s, v = part(), built()
    late = s["buckets"][0]
    # 2 and 17 (A2, no terms), 22 (A3, "אחר") and 18 (no company): four of the five past due; 1 (A1, שוטף+30) is not
    assert (late["money"], late["count"]) == (D("8300.00"), 5)
    assert late["no_terms"] == {"money": D("5000.00") + D("1500") + D("200") + D("600"), "count": 4}
    assert {c["key"]: c["buckets"]["late"]["no_terms"]["count"] for c in s["customers"]} == {
        "A1": 0, "A2": 2, "A3": 1, "A4": 0, "none": 1}
    # a box of the future holds such dates too (9: A2's, due its demand day, 1.12): said in its own box, never lost
    assert s["buckets"][2]["no_terms"] == {"money": D("250.00"), "count": 1}
    assert sum(b["no_terms"]["count"] for b in s["buckets"]) == s["notes"]["terms_missing"] == 5
    # the companies' own flag counts fewer (A2's alone): the summary counts by the date, as its legend says
    flagged = sum(1 for r in v["b2b"]["rows"] if "terms_missing" in r["flags"] and debt_of(r) and r["due"] and r["due"] < "2026-11-09")
    assert flagged == 2 < late["no_terms"]["count"]
    # the words: the boxes' sentence true of both kinds of date, and the label a term whose text names every kind
    w, terms = s["words"], sm.legend_terms(s["legend"])
    assert w["boxes_about"] == ("לפי מועד העברה צפוי: מה שמגיע לפי ההסכם עם החברה, ולחברה בלי תנאי תשלום - מועד דרישת "
                                "התשלום. לא תחזית. לחיצה על תיבה מסננת את הרשימה שמתחת.")
    assert w["no_terms_short"] == "בלי תנאי תשלום" and {w["no_terms_short"], fd.NO_TERMS} <= terms
    said = _legend_of(s, fd.NO_TERMS)
    assert '"אחר"' in said and "בלי חברה" in said and "מועד דרישת התשלום עצמו" in said and '"מתוכם עבר המועד"' in said
    due = _legend_of(s, w["due"])
    assert "וייתכן שההסכם נותן לה יותר זמן" in due and "זה מה שמגיע לפי ההסכם, לא תחזית" not in due
    # terms filled in, the share is gone: every number corrects itself
    filled = part(accounts=[acct("A1", "שוטף+30"), acct("A2", "שוטף+30"), acct("A3", "שוטף+30"), acct("A4", "שוטף+60"),
                            acct("A5", "שוטף")], b2_rows=[r for r in B2_ROWS if str(r["id"]) != "18"])
    assert sum(b["no_terms"]["count"] for b in filled["buckets"]) == 0


def test_qa_each_note_is_said_under_the_figure_it_qualifies_for_all_and_for_each_company():
    """QA 03.12 (important): every note was one grey paragraph at the foot of the tab, a screen below the figures they
    qualify, among notes that mean nothing to Pini. Each is said under its figure now (the spec's rule 4): a billed charge
    with no amount under the revenue, a partly paid one counted whole and an unknown payment label under the debts, what is
    not billed yet and in no sum under the expected; a company chosen reads its own. What the tab says elsewhere - the
    number missing on its row, the date in its box, a row outside the table on its line - is counted and not said."""
    s = part()
    assert s["notes_said"] == {
        "revenue": ['חיוב אחד שחויב בלי סכום לחיוב (ללא מע"מ) לא נספר בהכנסות ובחובות לקוחות.'],
        "debts": ['בחשבונית אחת ששולמה חלקית לא הוקלד סכום ששולם (כולל מע"מ), ולכן נספר בה כל הסכום.',
                  "בחשבונית אחת יש בסטטוס תשלום תווית שהמסך לא מכיר, ולכן החוב שלה לא נספר."],
        "expected": ['2 חיובים שעוד לא חויבו נמצאים ב"חריג, לבדיקה" בלשונית הלקוחות העסקיים, ולא נספרו באף סכום כאן.',
                     'לא כולל חיוב אחד שעוד לא חויב ואין לו סכום לחיוב (ללא מע"מ).']}
    # counted, said by the tab elsewhere
    assert (s["notes"]["ref_missing"], s["notes"]["terms_missing"]) == (1, 5)
    assert [(x["key"], x["count"]) for x in s["months_outside"]] == [("earlier", 3), ("later", 3), ("no_month", 1)]
    said = " ".join(n for x in s["notes_said"].values() for n in x)
    assert "ללא מספר" not in said and "מתחת לטבלה" not in said and "תנאי תשלום" not in said
    # each company its own: A1 holds 3, 10, 19, 23 and 24; A3 its 14; A2 nothing said
    a1, a3, a2 = (cust(s, k)["notes_said"] for k in ("A1", "A3", "A2"))
    assert a1 == {"revenue": s["notes_said"]["revenue"], "debts": s["notes_said"]["debts"],
                  "expected": s["notes_said"]["expected"][:1]}
    assert a3 == {"revenue": [], "debts": [], "expected": s["notes_said"]["expected"][1:]}
    assert a2 == {"revenue": [], "debts": [], "expected": []}
    # no word of the legend points at notes at the foot of the tab any more
    texts = [x["text"] for p in s["legend"] for x in p["items"]]
    assert not [x for x in texts if "בתחתית" in x and "הערות" in x or "ההערות שמתחתם" in x]
    assert any(x["term"] == "חיובים בלי סכום" for p in s["legend"] for x in p["items"])


def test_qa_the_receipts_card_counts_those_waiting_a_week_or_more_as_the_list_marks_them():
    """QA 03.12 (minor): the card's one qualifier was the oldest wait, so one stuck row of 311 days read as a queue ten
    months behind, beside 13 of a day or two. It counts those waiting a week or more (`late`), from WAIT_LATE_DAYS - the
    page's own, so the number is the red marks of the list it opens - with the oldest beside it."""
    page = (ROOT / "frontend" / "finance.js").read_text(encoding="utf-8")
    assert re.search(r"\bvar WAIT_LATE_DAYS = (\d+);", page).group(1) == str(sm.WAIT_LATE_DAYS) == "7"
    rows = [sc(1, receipt="0", paid="590", paid_date="2026-11-02"),       # 7 days on 9.11: late, from a week on
            sc(2, receipt="0", paid="590", paid_date="2026-11-03"),       # 6 days: not yet
            sc(3, receipt="0", paid="590", paid_date="2026-11-09"),       # today
            sc(4, receipt="0", paid="590", paid_date="2026-11-12"),       # a cheque dated ahead: no wait
            sc(5, receipt="0", paid="118", created="2026-01-25T10:00:00Z")]   # a stuck one, by the day it was made
    got = part(sc_rows=rows)["small"]["receipts"]
    assert got == {"count": 5, "late": 2, "oldest_days": 288}
    w = part()["words"]
    assert (w["receipts_late_one"], w["receipts_late"]) == ("ממתין שבוע ומעלה", "ממתינים שבוע ומעלה")
    receipts = _legend_of(part(), w["receipts"])
    assert "שבוע ומעלה" in receipts and "באדום כמו ברשימה" in receipts
