"""The revenue accounts of the ledger report (ADR-0206 in the docs repo; the summary-tab spec §12.4, slice 2): each revenue
code read alone for each month, summed by account and replaced whole (app/books/ledger_revenue.py, the store's revenue half
in app/books/ledger_store.py, migrations/009); B3 leaving those codes out of every line, its merged line too
(app/books/ledger_totals.py); the routes POST /api/books/revenue/run and GET /api/books/revenue/accounts; /health's
books.revenue. B3's synthetic books (tests/test_ledger_totals.py): 410 "הכנסות" is the revenue code, three accounts, and
720, VAT, two; the expected sums are written out by hand below - never computed by the code under test."""

import json
import logging
import re
import time
from decimal import Decimal

import httpx
import psycopg
import pytest

from app.books import ledger_revenue, ledger_store, ledger_totals
from app.books.ledger_store import LEDGER_TABLES, REVENUE_TABLES, LedgerStore
from app.books.ledger_totals import MERGED_CODE, revenue_codes
from tests.conftest import KEY, TEST_DATABASE_URL, needs_pg
from tests.test_ledger import CAPTIONS, SECRET, scan, targets
from tests.test_ledger_totals import (ACCOUNTS, AUTH, DEMO, OCTOBER, OCTOBER_COUNTS, OCTOBER_LINES, PRIVATE, ROWS,
                                      SALARY, SEPTEMBER, TOTALS, Books, app, counts, every_table, lines, month_row, pg,
                                      secret, sql, stored, tx)

D = Decimal
REVENUE = "410"
# October's revenue accounts, by hand: (sort code, key) -> (name, debit, credit, rows). Each took one invoice-receipt.
OCTOBER_410 = {
    (410, "40001"): ("קורסים ערב", D("0"), D("3003.23"), 1),
    (410, "40002"): ("סדנאות בוקר", D("0"), D("2500.99"), 1),
    (410, "40003"): ("הרצאות חוץ", D("0"), D("1002.77"), 1),
}
# VAT, 720, as a second code: 70010 took two invoices' VAT (540.58 + 450.18), 70011 the voucher's.
OCTOBER_720 = {
    (720, "70010"): ("עסקאות לתשלום", D("0"), D("990.76"), 2),
    (720, "70011"): ("תשומות שוטפות", D("0"), D("180.50"), 1),
}
# The year's end, for the tests of batch 9998: the three revenue accounts zeroed into the profit and loss account.
TRANSFER = tx("2026-10-31", 88420, 9998, [("40001", D("3003.23"), None), ("40002", D("2500.99"), None),
                                          ("40003", D("1002.77"), None), ("89999", None, D("6506.99"))],
              "העברת הכנסות לרווח והפסד", "")
RUN_URL = "/api/books/revenue/run"
ACCOUNTS_URL = "/api/books/revenue/accounts"
# What the revenue half says by design: the revenue accounts' keys and names, and their sums.
SAID = targets([{"key": key, "name": name, "debit": d, "credit": c}
                for (_, key), (name, d, c, _) in {**OCTOBER_410, **OCTOBER_720}.items()])  # each amount in every form


def listed(url, codes=REVENUE, salary=SALARY, months=("2026-10",)):
    """A dry listing of these codes, ended whole, in the run log: what lets a run store them (rule 7)."""
    got = ledger_revenue._codes(codes, salary)[0]
    if got is not None:
        ledger_store.record_listing(url, DEMO, list(months), got, True, [])


def revenue_run(books, url, months, codes=REVENUE, salary=SALARY, text=SECRET, box_s=60.0, listing=True):
    if listing:
        listed(url, codes, salary, months)
    return ledger_revenue.run(books.client(), LedgerStore(url), DEMO, months, text, time.monotonic() + box_s, trigger="test",
                              revenue_text=codes, salary_text=salary)


def revenue_dry(books, months, codes=REVENUE, salary=SALARY, text=SECRET, box_s=60.0):
    return ledger_revenue.listing(books.client(), months, text, time.monotonic() + box_s, revenue_text=codes,
                                  salary_text=salary)


def b3(books, url, months, revenue=None, salary=SALARY):
    return ledger_totals.run(books.client(), LedgerStore(url), DEMO, months, SECRET, time.monotonic() + 60.0,
                             trigger="test", salary_text=salary, revenue_text=revenue)


def accounts(url, month="2026-10") -> dict:
    return {(r[0], r[1]): tuple(r[2:]) for r in sql(
        url, "SELECT sort_code, account_key, name, debit, credit, row_count FROM ledger_revenue_accounts "
             "WHERE company = %s AND month = %s ORDER BY sort_code, account_key", (DEMO, ledger_store.first_day(month)))}


def revenue_month(url, month="2026-10"):
    rows = sql(url, "SELECT codes, row_count, account_count, batch_9998_rows, batch_9998_debit, batch_9998_credit, parts, "
                    "run_id FROM ledger_revenue_months WHERE company = %s AND month = %s",
               (DEMO, ledger_store.first_day(month)))
    return rows[0] if rows else None


def excluded(url, month="2026-10"):
    rows = sql(url, "SELECT excluded_codes FROM ledger_months WHERE company = %s AND month = %s",
               (DEMO, ledger_store.first_day(month)))
    return rows[0][0] if rows else None


def net(held: dict) -> Decimal:
    """debit - credit over a month's B3 lines (debit, credit, rows, accounts, masked) or revenue accounts (name, debit,
    credit, rows)."""
    return sum(((v[0] - v[1]) if len(v) == 5 else (v[1] - v[2]) for v in held.values()), D(0))


def code_net(month: str, codes) -> Decimal:
    """debit - credit of the fixture's rows of these codes in the month, batch 9998 apart: by hand, from the rows."""
    return sum(((r["חובה שקל"] or D(0)) - (r["זכות שקל"] or D(0)) for r in ROWS
                if r["תאריך"].startswith(month) and r["קוד מיון"] in codes and r["מספר מנה"] != 9998), D(0))


def with_row(match, **cells) -> list:
    """ROWS with one row's cells changed: `match(row)` picks it."""
    return [dict(r, **cells) if match(r) else r for r in ROWS]


def the_40003_row(r) -> bool:
    return r["מספר תנועה"] == 88408 and r["מפתח חשבון"] == "40003"


# ---- the list --------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("text,salary,state,codes", [
    ("410", frozenset(), "set", {410}), (" 700, 710 ", frozenset({731}), "set", {700, 710}), ("", frozenset(), "missing", set()),
    (None, frozenset(), "missing", set()), ("70x", frozenset(), "bad", set()), ("-1", frozenset(), "bad", set()),
    ("731,410", frozenset({731, 610}), "bad", set()),  # a code on the salary list too: never both
    (",".join(str(c) for c in range(700, 717)), frozenset(), "bad", set()),  # 17 codes: 17 calls a month
    (",".join(str(c) for c in range(700, 716)), frozenset(), "set", set(range(700, 716))),
])
def test_the_revenue_codes_are_an_explicit_list_never_a_salary_code(text, salary, state, codes):
    assert revenue_codes(text, salary) == (state, frozenset(codes))


def test_the_list_state_for_health_reads_the_salary_list_too():
    assert ledger_revenue.codes_state("410", SALARY) == "set"
    assert ledger_revenue.codes_state("410,731", SALARY) == "bad"
    assert ledger_revenue.codes_state("410,731", "") == "set"  # no salary list yet: nothing to overlap
    assert ledger_revenue.codes_state("", SALARY) == "missing"


# ---- a month, by account -------------------------------------------------------------------------------------------------


@needs_pg
def test_each_revenue_code_is_read_alone_and_summed_by_account(pg):
    books = Books()
    out = revenue_run(books, pg, ["2026-10"], codes="720, 410")
    assert (out["ok"], out["skipped"], out["reasons"], out["codes"]) == (True, False, [], [410, 720])
    assert out["months"]["2026-10"] == {"stored": True, "reason": None, "cut": False, "parts": 2, "rows": 6, "accounts": 5,
                                        "personal_keys": 0, "batch_9998_rows": 0}
    # one call per code, from and to the same code: no other code's row - no salary row - is asked for
    assert books.calls == [(410, 410, "2026-10-01", "2026-10-31"), (720, 720, "2026-10-01", "2026-10-31")]
    assert accounts(pg) == {**OCTOBER_410, **OCTOBER_720}
    assert revenue_month(pg)[:7] == ([410, 720], 6, 5, 0, D("0"), D("0"), 2)
    assert counts(pg, *LEDGER_TABLES) == dict.fromkeys(LEDGER_TABLES, 0)  # B3's tables untouched
    # nothing else of a row is kept: no details, reference, counter-account (a student's ID card), cost code or number
    assert scan(every_table(pg), PRIVATE - SAID) == []


@needs_pg
def test_a_rerun_replaces_the_month_whole(pg):
    first = revenue_run(Books(), pg, ["2026-10"], codes="410,720")
    second = revenue_run(Books(), pg, ["2026-10"])  # the list lost 720: it leaves the month
    assert accounts(pg) == OCTOBER_410 and revenue_month(pg)[0] == [410] and revenue_month(pg)[7] == second["run_id"]
    assert sql(pg, "SELECT DISTINCT run_id FROM ledger_revenue_accounts") == [(second["run_id"],)] != [(first["run_id"],)]
    changed = with_row(the_40003_row, **{"זכות שקל": D("1000.00")})  # a corrected amount
    revenue_run(Books(changed), pg, ["2026-10"])
    assert accounts(pg)[(410, "40003")] == ("הרצאות חוץ", D("0"), D("1000.00"), 1)
    assert sql(pg, "SELECT count(*) FROM ledger_revenue_accounts")[0][0] == 3


@needs_pg
def test_batch_9998_is_counted_apart_and_never_in_an_account(pg):
    out = revenue_run(Books(ROWS + TRANSFER), pg, ["2026-10"])
    assert out["ok"] and out["months"]["2026-10"]["batch_9998_rows"] == 3 and out["months"]["2026-10"]["rows"] == 6
    assert accounts(pg) == OCTOBER_410  # the year's end would zero them: it is apart
    assert revenue_month(pg)[3:6] == (3, D("6506.99"), D("0"))


@needs_pg
def test_a_month_of_no_revenue_is_stored_empty_and_a_month_held_that_answers_nothing_is_doubted(pg):
    out = revenue_run(Books(SEPTEMBER), pg, ["2026-09"])
    assert out["ok"] and out["months"]["2026-09"]["accounts"] == 0 and revenue_month(pg, "2026-09")[1:3] == (0, 0)
    revenue_run(Books(), pg, ["2026-10"])
    out = revenue_run(Books(SEPTEMBER), pg, ["2026-10"])  # October held with rows now answers none
    assert (out["ok"], out["reasons"], out["months"]["2026-10"]["stored"]) == (False, ["emptied"], False)
    assert accounts(pg) == OCTOBER_410


# ---- the company's accounts only (ADR-0206 §4) ---------------------------------------------------------------------------


@needs_pg
@pytest.mark.parametrize("key", ["039337423", "200150", "", "51-234567-8", "AB#12"])
def test_a_key_that_may_be_a_persons_card_refuses_the_month_and_is_never_said(pg, key, caplog):
    caplog.set_level(logging.DEBUG)
    revenue_run(Books(), pg, ["2026-10"])
    rows = with_row(the_40003_row, **{"מפתח חשבון": key, "שם חשבון": "יעל אברהמי"})
    out = revenue_run(Books(rows), pg, ["2026-10"])
    month = out["months"]["2026-10"]
    assert (out["ok"], out["reasons"], month["stored"], month["personal_keys"]) == (False, ["personal_key"], False, 1)
    assert accounts(pg) == OCTOBER_410  # what was stored stays
    text = json.dumps(out, ensure_ascii=False) + caplog.text
    assert "יעל" not in text and (not key or key not in text)


@needs_pg
def test_the_students_code_as_a_revenue_code_is_refused_by_both_runs(pg):
    """105 carries the students' cards, keyed by ID numbers: listed as revenue by mistake, no run stores a month of it."""
    out = revenue_run(Books(), pg, ["2026-10"], codes="105")
    assert out["reasons"] == ["personal_key"] and out["months"]["2026-10"]["personal_keys"] == 2
    assert sql(pg, "SELECT count(*) FROM ledger_revenue_accounts")[0][0] == 0
    out = b3(Books(), pg, ["2026-10"], revenue="105")
    assert out["reasons"] == ["personal_key"] and lines(pg) == {} and month_row(pg) is None


@needs_pg
def test_the_database_refuses_a_key_that_could_be_an_id(pg):
    insert = ("INSERT INTO ledger_revenue_accounts (company, month, sort_code, account_key, name, debit, credit, row_count, "
              "run_id) VALUES (%s, '2026-10-01', 410, %s, NULL, 0, 1, 1, 1)")
    for key in ("039337423", "200150", "AB#12", "", "1 2 3 4 5 6"):
        with pytest.raises(psycopg.errors.CheckViolation):
            sql(pg, insert, (DEMO, key))
    sql(pg, insert, (DEMO, "40001"))
    with pytest.raises(psycopg.errors.CheckViolation):
        sql(pg, "INSERT INTO ledger_revenue_months (company, month, codes, row_count, account_count, batch_9998_rows, "
                "batch_9998_debit, batch_9998_credit, parts, run_id) VALUES (%s, '2026-10-02', '{410}', 0, 0, 0, 0, 0, 1, 1)",
            (DEMO,))


# ---- whole or nothing (ADR-0206 §5) --------------------------------------------------------------------------------------


@needs_pg
def test_rows_outside_the_month_or_the_code_asked_are_never_summed(pg):
    books = Books()
    books.ignore = {"sort"}  # the vendor answers every code of the month
    out = revenue_run(books, pg, ["2026-10"])
    assert (out["reasons"], out["months"]["2026-10"]["outside"]) == (["outside"], 42 - 3)
    books.ignore = {"date"}
    out = revenue_run(books, pg, ["2026-09"])  # September has no revenue: October's three come anyway
    assert (out["reasons"], out["months"]["2026-09"]["outside"]) == (["outside"], 3)
    assert sql(pg, "SELECT count(*) FROM ledger_revenue_accounts")[0][0] == 0


@needs_pg
def test_a_code_at_the_limit_is_cut_and_never_split(pg):
    books = Books(cap=3)
    out = revenue_run(books, pg, ["2026-10"], text=secret(limit="3"))  # 410 holds three rows: at the limit
    assert (out["reasons"], out["months"]["2026-10"]["cut"], len(books.calls)) == (["cut"], True, 1)
    assert revenue_run(Books(cap=4), pg, ["2026-10"], text=secret(limit="4"))["ok"] is True


@needs_pg
@pytest.mark.parametrize("change,field", [({"זכות שקל": "abc"}, "credit"), ({"תאריך": "31/02/2026"}, "date"),
                                          ({"מספר מנה": "x"}, "batch"), ({"קוד מיון": "x"}, "sort_code")])
def test_a_row_that_cannot_be_read_stores_nothing_and_says_which_field(pg, change, field):
    out = revenue_run(Books(with_row(the_40003_row, **change)), pg, ["2026-10"])
    assert (out["reasons"], out["months"]["2026-10"]["unreadable"]) == (["unreadable"], {field: 1})
    assert sql(pg, "SELECT count(*) FROM ledger_revenue_accounts")[0][0] == 0


@needs_pg
def test_rows_without_a_column_read_store_nothing_and_the_name_is_not_needed(pg):
    rows = [{k: v for k, v in r.items() if k != "מספר מנה"} for r in ROWS]  # batch 9998 could not be told apart
    assert revenue_run(Books(rows), pg, ["2026-10"])["reasons"] == ["columns"]
    rows = [{k: v for k, v in r.items() if k != "שם חשבון"} for r in ROWS]
    assert revenue_run(Books(rows), pg, ["2026-10"])["ok"] is True
    assert accounts(pg) == {k: (None,) + v[1:] for k, v in OCTOBER_410.items()}


@needs_pg
def test_vendor_failures_and_the_box_store_nothing_and_say_a_closed_word(pg):
    books = Books()
    books.fail = httpx.Response(502, text="bad gateway")
    out = revenue_run(books, pg, ["2026-10"])
    assert out["reasons"] == ["wizcloud"] and out["months"]["2026-10"]["kind"] == "http_error"
    books.fail = httpx.Response(200, json={"statusCode": 200, "status": "No Permission"})
    out = revenue_run(books, pg, ["2026-10"])
    assert (out["months"]["2026-10"]["reason"], out["months"]["2026-10"]["vendor"]) == ("bad_answer", "no_permission")
    books.fail = None
    out = revenue_run(books, pg, ["2026-09", "2026-10"], box_s=0.5)
    assert out["reasons"] == ["out_of_time"] and all(m["reason"] == "out_of_time" for m in out["months"].values())
    assert sql(pg, "SELECT count(*) FROM ledger_revenue_months")[0][0] == 0
    assert sql(pg, "SELECT ok, reasons, codes, finished_at IS NOT NULL FROM ledger_revenue_runs ORDER BY run_id DESC "
                   "LIMIT 1") == [(False, ["out_of_time"], [410], True)]


@needs_pg
def test_a_run_that_cannot_run_opens_no_session_and_writes_nothing(pg):
    books = Books()
    for kwargs, reason in (({"text": None}, "not_set"), ({"text": "{}"}, "bad_definition"),
                           ({"codes": ""}, "revenue_codes_not_set"), ({"codes": "41x"}, "revenue_codes_bad"),
                           ({"codes": "410,731"}, "revenue_codes_bad"), ({"salary": "731,x"}, "salary_codes_bad")):
        out = revenue_run(books, pg, ["2026-10"], **kwargs)
        assert (out["ok"], out["reasons"]) == (False, [reason]), kwargs
        assert revenue_dry(books, ["2026-10"], **kwargs)["reasons"] == [reason]
    assert books.requests == [] and sql(pg, "SELECT count(*) FROM ledger_revenue_runs WHERE trigger <> 'dry'")[0][0] == 0
    assert revenue_run(books, pg, ["2026-10"], salary=None)["ok"] is True  # no salary list yet stops nothing (§2)


@needs_pg
def test_a_crash_finishes_the_runs_row_and_says_its_class(pg, monkeypatch):
    def boom(*args, **kwargs):
        raise ValueError("קורסים ערב 3003.23")

    monkeypatch.setattr(ledger_revenue, "read_month", boom)
    with pytest.raises(ValueError):
        revenue_run(Books(), pg, ["2026-10"])
    assert sql(pg, "SELECT ok, reasons, note FROM ledger_revenue_runs WHERE trigger <> 'dry'") == [
        (False, ["crashed"], "the run stopped on ValueError")]


# ---- B3 leaves the revenue codes out (ADR-0206 §6) -----------------------------------------------------------------------


@needs_pg
def test_b3_keeps_no_line_of_a_revenue_code_and_its_lines_net_to_minus_the_codes_left_out(pg):
    out = b3(Books(), pg, ["2026-10"], revenue=REVENUE)
    want = {code: line for code, line in OCTOBER_LINES.items() if code != 410}  # 410 stood alone: it simply leaves
    assert out["ok"] and lines(pg) == want and excluded(pg) == [410]
    assert out["months"]["2026-10"] == stored({**OCTOBER_COUNTS, "parts": 1, "kept_lines": 3, "excluded_codes": [410]})
    assert net(lines(pg)) == D("6506.99")  # minus 410's net, 0 - 6506.99, which the revenue table keeps by account


@needs_pg
def test_a_revenue_code_b3_would_merge_leaves_the_merged_line_and_it_stands_without_it(pg):
    """720 (two accounts) went into October's merged line as small. Left out, the merged line loses its two accounts and its
    three rows, 540.58 + 450.18 + 180.50 = 1171.26 of credit, and still stands: by hand, its credit 87978.84 over seven
    accounts, the two largest 37151.21 + 36124.04 = 73275.25, the rest 14703.59 against a tenth of 8797.88."""
    out = b3(Books(), pg, ["2026-10"], revenue="720")
    assert lines(pg) == {**{c: v for c, v in OCTOBER_LINES.items() if c != MERGED_CODE},
                         MERGED_CODE: (D("92695.01"), D("87978.84"), 23, 14, 2)}
    assert out["months"]["2026-10"]["merged_by"] == {"salary": 3, "small": 1, "side": 2, "balance": 0}
    assert net(lines(pg)) == D("1171.26")  # minus 720's net, 0 - 1171.26


@needs_pg
def test_the_revenue_run_refuses_a_month_b3_holds_with_its_codes_in_a_line_until_b3_runs_it_again(pg):
    b3(Books(), pg, ["2026-09", "2026-10"])  # before the list: 410 is a line of October's
    out = revenue_run(Books(), pg, ["2026-09", "2026-10", "2026-11"])
    assert out["reasons"] == ["ledger_month_stale"]
    assert out["months"]["2026-10"] == {"stored": False, "reason": "ledger_month_stale", "cut": False, "parts": 0,
                                        "rows": 0, "accounts": None, "personal_keys": 0, "batch_9998_rows": 0,
                                        "stale_codes": [410]}
    assert out["months"]["2026-09"]["reason"] == "ledger_month_stale"  # 410 carries nothing there, and still
    assert out["months"]["2026-11"]["stored"] is True  # a month B3 does not hold
    assert accounts(pg) == {} and 410 in lines(pg)
    b3(Books(), pg, ["2026-09", "2026-10"], revenue=REVENUE)
    out = revenue_run(Books(), pg, ["2026-09", "2026-10"])
    assert out["ok"] and accounts(pg) == OCTOBER_410 and 410 not in lines(pg)


@needs_pg
def test_b3_leaves_out_what_the_revenue_table_holds_even_when_the_list_no_longer_names_it(pg):
    revenue_run(Books(), pg, ["2026-10"], codes="410,720")
    out = b3(Books(), pg, ["2026-10"], revenue=None)  # the list was taken away: the table still holds both
    assert out["ok"] and excluded(pg) == [410, 720] and not {410, 720} & set(lines(pg))
    assert net(lines(pg)) == -net(accounts(pg))  # every line of the month: B3's and the accounts' net to zero


@needs_pg
def test_b3_refuses_a_month_whose_revenue_accounts_hold_a_code_now_on_the_salary_list(pg):
    revenue_run(Books(), pg, ["2026-10"], codes="410")
    out = b3(Books(), pg, ["2026-10"], revenue="410", salary=SALARY + ",410")
    assert out["reasons"] == ["revenue_codes_bad"] and lines(pg) == {} and month_row(pg) is None


@needs_pg
def test_no_month_ever_holds_a_code_by_account_and_inside_b3s_lines(pg):
    """Every order of the two runs and of the list's changes: whatever both tables hold, a code the revenue table holds for
    a month is one B3's month left out, and the two tables' nets sum to zero."""
    steps = [("b3", None), ("rev", "410"), ("b3", "410"), ("rev", "410"), ("rev", "410,720"), ("b3", "410"),
             ("rev", "410,720"), ("b3", "410,720"), ("rev", "410,720"), ("rev", "720"), ("b3", None), ("b3", "720"),
             ("rev", "410")]
    for kind, codes in steps:
        if kind == "b3":
            b3(Books(), pg, ["2026-09", "2026-10"], revenue=codes)
        else:
            revenue_run(Books(), pg, ["2026-09", "2026-10"], codes=codes)
        for month in ("2026-09", "2026-10"):
            held = {code for code, _ in accounts(pg, month)}
            left_out = excluded(pg, month)
            if left_out is not None:
                assert held <= set(left_out), (kind, codes, month)
                assert not set(left_out) & set(lines(pg, month)), (kind, codes, month)
                # B3's lines, the accounts held and what B3 left out that the table does not hold: the month, whole
                rest = code_net(month, set(left_out) - held)
                assert net(lines(pg, month)) + net(accounts(pg, month)) + rest == 0, (kind, codes, month)
    # where the steps left October: 720 by account since step 10, so B3 left it out; 410 a line of B3's again (step 11), so
    # the last revenue run, asking 410, was refused - and let October go, since it held 720, which the list no longer names
    # (the review of 09.12: kept, a code moved to the salary list would hold both runs off the month for good)
    assert accounts(pg) == {} and excluded(pg) == [720] and 410 in lines(pg)
    assert sql(pg, "SELECT reasons FROM ledger_revenue_runs ORDER BY run_id DESC LIMIT 1") == [(["ledger_month_stale"],)]
    # and one round of each brings it where the list says: 410 by account, 720 back in B3's merged line (two accounts)
    without_410 = {code: line for code, line in OCTOBER_LINES.items() if code != 410}
    b3(Books(), pg, ["2026-09", "2026-10"], revenue="410")
    assert lines(pg) == without_410 and excluded(pg) == [410]
    assert revenue_run(Books(), pg, ["2026-09", "2026-10"], codes="410")["ok"] is True
    assert accounts(pg) == OCTOBER_410 and lines(pg) == without_410


@needs_pg
def test_both_runs_share_one_lock(pg):
    with LedgerStore(pg).session(DEMO) as held:
        assert held is not None
        out = revenue_run(Books(), pg, ["2026-10"])
        assert (out["ok"], out["skipped"]) == (True, True)
    with LedgerStore(pg).session(DEMO):
        pass
    assert revenue_run(Books(), pg, ["2026-10"])["skipped"] is False


@needs_pg
def test_b3s_dry_listing_says_which_codes_are_revenue_once_a_list_is_given(pg):
    out = ledger_totals.listing(Books().client(), ["2026-10"], SECRET, time.monotonic() + 60, salary_text=SALARY,
                                revenue_text="410")
    assert out["revenue_codes"] == "set" and {c["sort_code"] for c in out["codes"] if c["revenue"]} == {410}
    out = ledger_totals.listing(Books().client(), ["2026-10"], SECRET, time.monotonic() + 60, salary_text=SALARY,
                                revenue_text="410,731")
    assert out["revenue_codes"] == "bad" and all("revenue" not in c for c in out["codes"])


# ---- the dry listing (ADR-0206 §4) ---------------------------------------------------------------------------------------


@needs_pg
def test_the_dry_listing_names_each_codes_accounts_and_stores_nothing(pg):
    out = revenue_dry(Books(ROWS + TRANSFER), ["2026-09", "2026-10"], codes="410,720")
    assert (out["ok"], out["dry"], out["reasons"]) == (True, True, [])
    assert out["codes"] == [
        {"sort_code": 410, "accounts": [{"key": "40001", "name": "קורסים ערב"}, {"key": "40002", "name": "סדנאות בוקר"},
                                        {"key": "40003", "name": "הרצאות חוץ"}], "personal_keys": 0},
        {"sort_code": 720, "accounts": [{"key": "70010", "name": "עסקאות לתשלום"},
                                        {"key": "70011", "name": "תשומות שוטפות"}], "personal_keys": 0}]
    assert out["months"]["2026-10"] == {"read": True, "reason": None, "cut": False, "parts": 2, "rows": 9, "accounts": 5,
                                        "personal_keys": 0}
    assert counts(pg, *REVENUE_TABLES) == dict.fromkeys(REVENUE_TABLES, 0)
    text = json.dumps(out, ensure_ascii=False)
    assert not re.search(r"\d\.\d", text) and [t for t in TOTALS if t in text] == []  # no amount at all
    assert scan(text, PRIVATE - SAID) == []


@needs_pg
def test_the_dry_listing_counts_a_key_that_may_be_a_persons_and_never_says_it(pg):
    rows = with_row(the_40003_row, **{"מפתח חשבון": "039337423", "שם חשבון": "יעל אברהמי"})
    out = revenue_dry(Books(rows), ["2026-10"])
    assert out["reasons"] == ["personal_key"] and out["codes"][0]["personal_keys"] == 1
    assert [a["key"] for a in out["codes"][0]["accounts"]] == ["40001", "40002"]  # what was read is listed beside it
    text = json.dumps(out, ensure_ascii=False)
    assert "039337423" not in text and "יעל" not in text


# ---- the routes and /health ------------------------------------------------------------------------------------------------


@pytest.fixture
def rapp(app, pg, monkeypatch):
    monkeypatch.setenv("LEDGER_REVENUE_CODES", REVENUE)
    listed(pg, months=("2026-09", "2026-10", "2026-11"))  # the list was listed (rule 7), of the months the routes run
    return app


@needs_pg
def test_both_routes_need_the_sync_key_before_anything(rapp, pg):
    client, books = rapp
    for headers in ({}, {"Authorization": "Bearer wrong"}):
        assert client.post(RUN_URL, json={"months": ["2026-10"]}, headers=headers).status_code == 401
        assert client.post(RUN_URL, content=b"{not json", headers=headers).status_code == 401
        assert client.get(ACCOUNTS_URL + "?from=2026-10", headers=headers).status_code == 401
    assert books.requests == [] and sql(pg, "SELECT count(*) FROM ledger_revenue_runs WHERE trigger <> 'dry'")[0][0] == 0


@needs_pg
def test_the_run_route_runs_the_last_two_months_and_says_counts_only(rapp, pg, caplog):
    client, books = rapp
    caplog.set_level(logging.DEBUG)
    r = client.post(RUN_URL, headers=AUTH)
    body = r.json()
    assert r.status_code == 200 and body["ok"] is True and body["company"] == "demo" and body["codes"] == [410]
    assert list(body["months"]) == ["2026-10", "2026-11"] and body["months"]["2026-10"]["accounts"] == 3
    assert accounts(pg) == OCTOBER_410
    assert scan(r.text, PRIVATE) == [] and scan(caplog.text, PRIVATE) == [] and KEY not in caplog.text
    body = client.post(RUN_URL, json={"months": ["2026-10"], "dry": True}, headers=AUTH).json()
    assert body["dry"] is True and [a["key"] for a in body["codes"][0]["accounts"]] == ["40001", "40002", "40003"]
    assert client.post(RUN_URL, json={"months": ["2026-10"], "x": 1}, headers=AUTH).json()["reasons"] == ["bad_request"]


@needs_pg
def test_a_crash_in_the_route_is_a_200_with_its_class_only(rapp, pg, monkeypatch):
    client, _ = rapp

    def boom(*args, **kwargs):
        raise ValueError("קורסים ערב 3003.23")

    monkeypatch.setattr(ledger_revenue, "read_month", boom)
    for payload in ({"months": ["2026-10"]}, {"months": ["2026-10"], "dry": True}):
        r = client.post(RUN_URL, json=payload, headers=AUTH)
        assert r.status_code == 200 and (r.json()["reasons"], r.json()["error"]) == (["crashed"], "ValueError")
        assert "3003" not in r.text and "קורסים" not in r.text


@needs_pg
def test_the_accounts_route_says_each_account_and_never_another_value_of_a_row(rapp, pg, caplog):
    client, books = rapp
    caplog.set_level(logging.DEBUG)
    books.rows = ROWS + TRANSFER
    client.post(RUN_URL, json={"months": ["2026-09", "2026-10"]}, headers=AUTH)
    r = client.get(ACCOUNTS_URL + "?from=2026-09&to=2026-10", headers=AUTH)
    body = r.json()
    assert body["ok"] is True and set(body["months"]) == {"2026-09", "2026-10"}
    got = {(a["sort_code"], a["key"]): (a["name"], D(a["debit"]), D(a["credit"]), a["rows"]) for a in body["accounts"]}
    assert got == OCTOBER_410 and {a["month"] for a in body["accounts"]} == {"2026-10"}
    october = body["months"]["2026-10"]
    assert (october["codes"], october["accounts"], october["batch_9998_rows"], october["batch_9998_debit"]) == (
        [410], 3, 3, "6506.99")
    assert body["months"]["2026-09"]["accounts"] == 0  # read, and none: a month not read is absent instead
    assert client.get(ACCOUNTS_URL + "?from=2026-11", headers=AUTH).json()["months"] == {}
    assert scan(r.text, PRIVATE - SAID - {"6506.99"}) == [] and scan(caplog.text, PRIVATE) == []
    assert client.get(ACCOUNTS_URL + "?from=2026-13", headers=AUTH).json()["error"] == "bad_request"


@needs_pg
def test_health_says_the_list_set_the_last_run_and_the_months_never_a_total(rapp, pg, monkeypatch):
    from app import main

    client, books = rapp
    r = client.get("/health")
    assert r.json()["books"]["revenue"] == {"revenue_codes": "set", "last_run": None, "months": []}
    assert {t: r.json()["store"]["tables"][t] for t in REVENUE_TABLES} == dict.fromkeys(REVENUE_TABLES, "present")
    assert "ledger_months.excluded_codes" not in r.json()["store"]["missing_columns"]
    client.post(RUN_URL, json={"months": ["2026-10"]}, headers=AUTH)
    main._store_cache.update(at=0.0, key=None, value=None)
    r = client.get("/health")
    block = r.json()["books"]["revenue"]
    assert block["months"] == ["2026-10"] and block["last_run"]["ok"] is True and block["last_run"]["finished_at"]
    assert scan(r.text, PRIVATE) == [] and "3003.23" not in r.text and "6506.99" not in r.text
    for value, state in (("", "missing"), ("41x", "bad"), ("410,731", "bad"), ("410", "set")):
        monkeypatch.setenv("LEDGER_REVENUE_CODES", value)
        assert client.get("/health").json()["books"]["revenue"]["revenue_codes"] == state


@needs_pg
def test_health_without_the_revenue_tables_says_them_absent_and_still_says_the_list(rapp, pg):
    from app import main

    client, _ = rapp
    sql(pg, "DROP TABLE " + ", ".join(REVENUE_TABLES))
    sql(pg, "ALTER TABLE ledger_months DROP COLUMN excluded_codes")
    main._store_cache.update(at=0.0, key=None, value=None)
    h = client.get("/health").json()
    assert h["books"]["revenue"] == {"revenue_codes": "set"}
    assert set(REVENUE_TABLES) | {"ledger_months.excluded_codes"} <= set(h["store"]["missing_columns"])


# ---- the migration ---------------------------------------------------------------------------------------------------------


def test_the_migration_only_adds_and_creates_and_names_the_stores_columns():
    from app.migrate import MIGRATIONS_DIR, checked_tables

    code = re.sub(r"--[^\n]*", "", (MIGRATIONS_DIR / "009_ledger_revenue.sql").read_text(encoding="utf-8"))
    assert not re.search(r"\b(DROP|DELETE|UPDATE|INSERT|TRUNCATE|GRANT|COPY|RENAME)\b", code.upper())
    statements = [s.strip() for s in code.split(";") if s.strip()]
    assert statements[:2] == ["ALTER TABLE ledger_months ADD COLUMN IF NOT EXISTS excluded_codes integer[] NOT NULL "
                              "DEFAULT '{}'", "ALTER TABLE ledger_months ADD COLUMN IF NOT EXISTS excluded_run bigint"]
    assert all(s.startswith(("CREATE TABLE IF NOT EXISTS", "CREATE INDEX IF NOT EXISTS")) for s in statements[2:])
    for table, columns in REVENUE_TABLES.items():
        body = code[code.index(f"CREATE TABLE IF NOT EXISTS {table} ("):]
        body = body[: body.index(";")]
        assert [line.split()[0] for line in body.splitlines()[1:] if line.startswith("  ") and not line.startswith("  PRIMARY")
                and not line.lstrip().startswith(("AND", "CHECK"))] == list(columns), table
        assert checked_tables()[table] == columns
    assert checked_tables()["ledger_months"][-2:] == ("excluded_codes", "excluded_run") == ledger_store.ADDED_BY_009[
        "ledger_months"]
    assert "account_key !~ '([^0-9]*[0-9]){6}'" in code


@needs_pg
def test_the_migration_runs_twice_and_keeps_b3s_months(pg):
    from app.migrate import MIGRATIONS_DIR, apply_migrations

    b3(Books(), pg, ["2026-10"])
    sql_text = (MIGRATIONS_DIR / "009_ledger_revenue.sql").read_text(encoding="utf-8")
    with psycopg.connect(pg, autocommit=True) as conn:
        conn.execute(sql_text)
        conn.execute(sql_text)
    assert apply_migrations(pg)["missing"] == [] and lines(pg) == OCTOBER_LINES and excluded(pg) == []


def test_the_fixture_is_what_the_tests_say():
    october = [r for r in OCTOBER if r["קוד מיון"] == 410]
    assert {(410, r["מפתח חשבון"]): r["זכות שקל"] for r in october} == {k: v[2] for k, v in OCTOBER_410.items()}
    assert sum(v[2] for v in OCTOBER_410.values()) == D("6506.99") == -net(OCTOBER_410)
    assert sum(v[2] for v in OCTOBER_720.values()) == D("1171.26")
    assert all(ACCOUNTS[key][0] == code for code, key in {**OCTOBER_410, **OCTOBER_720})
    assert "שם חשבון" in CAPTIONS and TEST_DATABASE_URL is not None


# ---- the review of 09.12: each finding with its test ---------------------------------------------------------------------


def without_720(month="2026-10") -> list:
    """ROWS without 720's rows in the month: the vendor answers that code's call nothing (each code is its own call)."""
    return [r for r in ROWS if not (r["קוד מיון"] == 720 and r["תאריך"].startswith(month))]


@needs_pg
def test_review_a_code_held_by_rows_that_answers_none_refuses_the_month_though_another_code_answered(pg):
    """S1: the emptied test saw the month's rows only, so 410's three hid 720's answer of none, and the month was stored
    without 720's accounts. A code held by rows, named by both lists, that answers none is doubted alone."""
    revenue_run(Books(), pg, ["2026-10"], codes="410,720")
    out = revenue_run(Books(without_720()), pg, ["2026-10"], codes="410,720")
    month = out["months"]["2026-10"]
    assert (out["ok"], out["reasons"], month["stored"], month["emptied_codes"]) == (False, ["emptied"], False, [720])
    assert accounts(pg) == {**OCTOBER_410, **OCTOBER_720}  # kept as it was


@needs_pg
def test_review_a_code_new_to_the_list_or_held_without_rows_that_answers_none_is_stored_never_doubted(pg):
    """S5: only a code held by rows and named by both lists is doubted; one the list newly names, or one held with no rows,
    answering none is a fact, and a code the list no longer names leaves the month by the list."""
    revenue_run(Books(), pg, ["2026-10"])  # 410 only
    out = revenue_run(Books(without_720()), pg, ["2026-10"], codes="410,720")  # 720 new to the list: none
    assert out["ok"] and accounts(pg) == OCTOBER_410 and revenue_month(pg)[0] == [410, 720]
    out = revenue_run(Books(without_720()), pg, ["2026-10"], codes="410,720")  # held, with no rows: none again
    assert out["ok"] and accounts(pg) == OCTOBER_410
    out = revenue_run(Books(without_720()), pg, ["2026-10"], codes="720")  # the list moved to 720: 410 leaves by it
    assert out["ok"] and accounts(pg) == {} and revenue_month(pg)[:3] == ([720], 0, 0)


@needs_pg
def test_review_a_code_moved_to_the_salary_list_never_holds_both_runs_off_the_month(pg):
    """S2: 720 was revenue, by account; then it moved to the salary list and 410 took its place. B3 refuses a month the
    table holds a salary code of, and the revenue run refused the month B3 still held without 410: neither would ever
    move. The refused run lets the month go when it holds a code the list no longer names, and one round of each lands."""
    b3(Books(), pg, ["2026-10"], revenue="720")
    revenue_run(Books(), pg, ["2026-10"], codes="720")
    assert accounts(pg) == OCTOBER_720 and excluded(pg) == [720]
    salary = SALARY + ",720"
    assert b3(Books(), pg, ["2026-10"], revenue="410", salary=salary)["reasons"] == ["revenue_codes_bad"]
    out = revenue_run(Books(), pg, ["2026-10"], codes="410", salary=salary)
    assert out["months"]["2026-10"] == {"stored": False, "reason": "ledger_month_stale", "cut": False, "parts": 0,
                                        "rows": 0, "accounts": None, "personal_keys": 0, "batch_9998_rows": 0,
                                        "stale_codes": [410], "dropped": True}
    assert accounts(pg) == {} and revenue_month(pg) is None
    assert b3(Books(), pg, ["2026-10"], revenue="410", salary=salary)["ok"] is True  # 720 in the merged line, as salary
    assert revenue_run(Books(), pg, ["2026-10"], codes="410", salary=salary)["ok"] is True
    assert accounts(pg) == OCTOBER_410 and excluded(pg) == [410] and 410 not in lines(pg)
    # a month refused stale that holds only codes the list names is kept: letting go is for a code it no longer names
    b3(Books(), pg, ["2026-10"], revenue=None, salary=salary)  # the table holds 410: B3 leaves it out all the same
    held = revenue_month(pg)
    sql(pg, "UPDATE ledger_months SET excluded_codes = '{}'")  # as if B3 had kept 410 in a line
    out = revenue_run(Books(), pg, ["2026-10"], codes="410", salary=salary)
    assert out["months"]["2026-10"]["reason"] == "ledger_month_stale" and "dropped" not in out["months"]["2026-10"]
    assert revenue_month(pg) == held and accounts(pg) == OCTOBER_410


@needs_pg
def test_review_the_stale_check_runs_again_inside_the_replacing_transaction(pg, monkeypatch):
    """S3: B3 may compute the month between the run's first check and its write. The first check is passed here by hand;
    the one inside the transaction refuses, after the read, and stores nothing."""
    b3(Books(), pg, ["2026-10"])  # 410 a line of B3's
    monkeypatch.setattr(LedgerStore, "totals_excluded", lambda self, company, month: frozenset({410}))
    out = revenue_run(Books(), pg, ["2026-10"])
    month = out["months"]["2026-10"]
    assert (out["reasons"], month["stored"], month["stale_codes"], month["parts"]) == (
        ["ledger_month_stale"], False, [410], 1)
    assert accounts(pg) == {} and revenue_month(pg) is None and 410 in lines(pg)


@needs_pg
@pytest.mark.parametrize("write", [
    "UPDATE ledger_months SET run_id = run_id + 1000",  # a B3 of before 009 computed the month again: the column as it was
    "UPDATE ledger_months SET excluded_run = NULL",  # a month 009's ADD gave the column to
])
def test_review_what_b3_left_out_counts_only_when_its_own_run_wrote_it(pg, write):
    """S4: a B3 of before 009 (a rollback past it) overwrites the month - 410 a line again - and leaves excluded_codes as
    they were. Believed, the revenue run would store 410 by account beside B3's line of it."""
    b3(Books(), pg, ["2026-10"], revenue=REVENUE)
    sql(pg, write)
    out = revenue_run(Books(), pg, ["2026-10"])
    assert (out["reasons"], out["months"]["2026-10"]["stale_codes"]) == (["ledger_month_stale"], [410])
    assert accounts(pg) == {}
    b3(Books(), pg, ["2026-10"], revenue=REVENUE)  # this code's B3 again: believed
    assert revenue_run(Books(), pg, ["2026-10"])["ok"] is True and accounts(pg) == OCTOBER_410


@needs_pg
def test_review_b3_reads_again_in_its_transaction_what_the_revenue_table_holds(pg, monkeypatch):
    """Should the run's lock be lost, a revenue run may write the month after B3 read what the table holds. B3 reads it
    again under the month's lock and refuses (`revenue_changed`) rather than keep 410 in a line beside its accounts."""
    revenue_run(Books(), pg, ["2026-10"])  # B3 holds no October yet: stored by account
    monkeypatch.setattr(LedgerStore, "revenue_held", lambda self, company, month: frozenset())  # as read before that
    out = b3(Books(), pg, ["2026-10"])
    assert (out["reasons"], out["months"]["2026-10"]["reason"]) == (["revenue_changed"], "revenue_changed")
    assert lines(pg) == {} and month_row(pg) is None and accounts(pg) == OCTOBER_410


@needs_pg
def test_review_each_replacing_transaction_waits_for_the_months_own_lock(pg):
    """Should the run's lock be lost, the month's own lock still keeps the two runs from writing one month at once: while
    another transaction holds October's, neither run writes it (the box ends the wait, `store`), and both do once free."""
    from datetime import date

    with psycopg.connect(pg) as other:  # a transaction holding October's lock, as the other run's replacing one would
        ledger_store._month_lock(other.cursor(), DEMO, date(2026, 10, 1))
        out = revenue_run(Books(), pg, ["2026-10"], box_s=3.0)  # the wait is the box's: the statement's timeout
        assert out["months"]["2026-10"]["reason"] == "store"
        assert revenue_run(Books(), pg, ["2026-11"])["ok"] is True  # another month's lock is another
        out = ledger_totals.run(Books().client(), LedgerStore(pg), DEMO, ["2026-10"], SECRET, time.monotonic() + 3.0,
                                trigger="test", salary_text=SALARY, revenue_text=REVENUE)
        assert out["months"]["2026-10"]["reason"] == "store"
        assert accounts(pg) == {} and lines(pg) == {}
    assert b3(Books(), pg, ["2026-10"], revenue=REVENUE)["ok"] is True
    assert revenue_run(Books(), pg, ["2026-10"])["ok"] is True and accounts(pg) == OCTOBER_410


@needs_pg
def test_review_a_run_stores_nothing_until_a_dry_listing_of_exactly_its_codes_ended_whole(pg):
    """A salary code typed into the list while LEDGER_SALARY_CODES is not set passes the overlap test: a run stores only a
    list whose accounts, key and name, a dry listing has shown (rule 7)."""
    books = Books()
    out = revenue_run(books, pg, ["2026-10"], listing=False)
    assert (out["ok"], out["reasons"], out["months"]) == (False, ["revenue_codes_not_listed"], {})
    assert books.calls == [] and accounts(pg) == {}
    assert sql(pg, "SELECT ok, reasons FROM ledger_revenue_runs WHERE trigger <> 'dry'") == [
        (False, ["revenue_codes_not_listed"])]
    listed(pg, codes="410,720")  # another list's listing
    ledger_store.record_listing(pg, DEMO, ["2026-10"], [410], False, ["cut"])  # one that did not end whole
    ledger_store.record_listing(pg, "wizdb2245n5", ["2026-10"], [410], True, [])  # another company's
    assert revenue_run(books, pg, ["2026-10"], listing=False)["reasons"] == ["revenue_codes_not_listed"]
    out = ledger_revenue.listing(books.client(), ["2026-10"], SECRET, time.monotonic() + 60, revenue_text=REVENUE,
                                 salary_text=SALARY, store_url=pg, company=DEMO)
    assert (out["whole"], out["recorded"]) == (True, True)
    assert sql(pg, "SELECT months, codes, ok, reasons, note FROM ledger_revenue_runs WHERE trigger = 'dry' AND ok "
                   "AND codes = '{410}' AND company = %s", (DEMO,)) == [(["2026-10"], [410], True, [], "dry listing")]
    assert scan(every_table(pg), PRIVATE) == []  # the listing's row holds no account, key, name or amount
    assert revenue_run(books, pg, ["2026-10"], listing=False)["ok"] is True and accounts(pg) == OCTOBER_410


def dry_listing(url, months, rows=ROWS) -> dict:
    """The dry listing of REVENUE for these months, its row in the run log."""
    return ledger_revenue.listing(Books(rows).client(), months, SECRET, time.monotonic() + 60, revenue_text=REVENUE,
                                  salary_text=SALARY, store_url=url, company=DEMO)


@needs_pg
def test_review_a_listing_over_other_months_does_not_open_the_gate_for_these_months(pg):
    """A listing shows the accounts of the months it read: one of October let a run of any months store, a year's backfill
    included, though no one saw those months' names. A run stores only months one whole listing of its codes read."""
    assert dry_listing(pg, ["2026-10"])["whole"] is True
    books = Books()
    for months in (["2026-11"], ["2026-10", "2026-11"], ["2026-06", "2026-07", "2026-08", "2026-09", "2026-10"]):
        out = revenue_run(books, pg, months, listing=False)
        assert (out["ok"], out["reasons"], out["months"]) == (False, ["revenue_codes_not_listed"], {})
    assert books.calls == [] and accounts(pg) == {} and revenue_month(pg) is None
    with LedgerStore(pg).session(DEMO) as held:  # the store's own question: the listing's months hold the run's
        assert held.listed(DEMO, [410], ["2026-10"]) is True
        assert held.listed(DEMO, [410], ["2026-10", "2026-11"]) is held.listed(DEMO, [410], ["2026-11"]) is False
        assert held.listed(DEMO, [410, 720], ["2026-10"]) is False  # exactly its codes, as before
    assert dry_listing(pg, ["2026-10", "2026-11"])["whole"] is True  # a proper listing still opens it
    assert revenue_run(books, pg, ["2026-11"], listing=False)["ok"] is True
    assert revenue_run(books, pg, ["2026-10", "2026-11"], listing=False)["ok"] is True and accounts(pg) == OCTOBER_410


@needs_pg
def test_review_a_listing_that_named_no_account_does_not_open_the_gate(pg):
    """A listing of a quiet or a future month, or of one whose every key may be a person's, names no account: it showed no
    name, so it lets no run store, of that month or of any other."""
    masked = [dict(r, **{"מפתח חשבון": "039337423"}) if r["קוד מיון"] == 410 else r for r in ROWS]
    for months, rows, reasons in ((["2027-05"], ROWS, []), (["2026-11"], ROWS, []),
                                  (["2026-10"], masked, ["personal_key"])):
        out = dry_listing(pg, months, rows)
        assert (out["whole"], out["reasons"], out["recorded"]) == (False, reasons, True)
        assert [c["accounts"] for c in out["codes"]] == [[]]
    assert sql(pg, "SELECT months, ok FROM ledger_revenue_runs WHERE trigger = 'dry' ORDER BY run_id") == [
        (["2027-05"], False), (["2026-11"], False), (["2026-10"], False)]
    books = Books()
    for months in (["2027-05"], ["2026-11"], ["2026-10"]):
        assert revenue_run(books, pg, months, listing=False)["reasons"] == ["revenue_codes_not_listed"]
    assert books.calls == [] and accounts(pg) == {}
    assert dry_listing(pg, ["2026-10"])["whole"] is True  # a listing that named the accounts still opens it
    assert revenue_run(books, pg, ["2026-10"], listing=False)["ok"] is True and accounts(pg) == OCTOBER_410


@needs_pg
def test_review_a_listing_that_cannot_list_a_month_is_not_whole(pg):
    books = Books(cap=3)
    out = ledger_revenue.listing(books.client(), ["2026-09", "2026-10"], secret(limit="3"), time.monotonic() + 60,
                                 revenue_text=REVENUE, salary_text=SALARY, store_url=pg, company=DEMO)
    assert (out["whole"], out["reasons"], out["recorded"]) == (False, ["cut"], True)
    assert revenue_run(Books(), pg, ["2026-10"], listing=False)["reasons"] == ["revenue_codes_not_listed"]
    rows = with_row(the_40003_row, **{"מפתח חשבון": "039337423"})  # a month refused for a key alone still lists
    out = ledger_revenue.listing(Books(rows).client(), ["2026-10"], SECRET, time.monotonic() + 60, revenue_text=REVENUE,
                                 salary_text=SALARY, store_url=pg, company=DEMO)
    assert (out["whole"], out["reasons"]) == (True, ["personal_key"])  # and the run refuses that month by itself
    assert revenue_run(Books(rows), pg, ["2026-10"], listing=False)["reasons"] == ["personal_key"]


@needs_pg
def test_review_the_routes_dry_listing_is_what_lets_the_run_store_and_is_no_run(app, pg, monkeypatch):
    from app import main

    client, books = app
    monkeypatch.setenv("LEDGER_REVENUE_CODES", REVENUE)
    body = client.post(RUN_URL, json={"months": ["2026-10"]}, headers=AUTH).json()
    assert body["reasons"] == ["revenue_codes_not_listed"] and accounts(pg) == {}
    body = client.post(RUN_URL, json={"months": ["2026-10"], "dry": True}, headers=AUTH).json()
    assert (body["whole"], body["recorded"]) == (True, True)
    assert sql(pg, "SELECT company, months, codes, ok FROM ledger_revenue_runs WHERE trigger = 'dry'") == [
        (DEMO, ["2026-10"], [410], True)]
    main._store_cache.update(at=0.0, key=None, value=None)
    assert client.get("/health").json()["books"]["revenue"]["last_run"]["reasons"] == ["revenue_codes_not_listed"]
    body = client.post(RUN_URL, json={"months": ["2026-10"]}, headers=AUTH).json()
    assert body["ok"] is True and accounts(pg) == OCTOBER_410


@needs_pg
def test_review_health_says_a_salary_list_that_cannot_be_read_as_the_desk_does(rapp, pg, monkeypatch):
    """S6: every run refuses while LEDGER_SALARY_CODES cannot be read (`salary_codes_bad`), and /health said "set"."""
    assert ledger_revenue.codes_state("410", "731,x") == "salary_bad" == ledger_revenue.desk_codes("410", "731,x")[0]
    assert ledger_revenue.codes_state("", "731,x") == "salary_bad"  # read first, as a run reads it
    client, _ = rapp
    monkeypatch.setenv("LEDGER_SALARY_CODES", "731,x")
    assert client.get("/health").json()["books"]["revenue"]["revenue_codes"] == "salary_bad"
    assert set(ledger_revenue.CODES_STATES) == {"set", "missing", "bad", "salary_bad"}


@needs_pg
def test_review_rows_finer_than_an_agora_are_counted_and_kept_as_the_books_hold_them(pg):
    out = revenue_run(Books(with_row(the_40003_row, **{"זכות שקל": D("1002.775")})), pg, ["2026-10"])
    assert out["ok"] and out["months"]["2026-10"]["fine_rows"] == 1
    assert accounts(pg)[(410, "40003")] == ("הרצאות חוץ", D("0"), D("1002.775"), 1)
    assert "fine_rows" not in revenue_run(Books(), pg, ["2026-10"])["months"]["2026-10"]
