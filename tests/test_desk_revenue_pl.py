"""The profit and loss by account at the head of the month's revenue report (09.12; slice 2 of the docs repo's spec §12.4,
ADR-0206 §7; app/desk/revenue_pl.py), and how it reaches the desk: the revenue table read in the desk's one snapshot
(app/books/store.py `_revenue_held`, in a savepoint), the codes a run reads (ledger_revenue.desk_codes), the part laid by
app/desk/books.py `pl_of`, and a revenue run's mark in DeskBooks' key (a new computation, as a books run is).

What is held: a list not set, bad or beside a salary list that cannot be read says so and lays no number; before the
tables are published (`absent`) and when they could not be read (`error`), the same; a month read is her part א in her
order - accounts by code and key, a code's total under several, a code of one account its line with its code, a code of
none its total of zero, the month's total, the documents' total before VAT and the gap, the documents less the profit and
loss; a month not read, or read with other codes, says so and is never a zero; batch 9998 is said, never summed; no amount
moves to a customer's line; every line adds up (an oracle over random months)."""
from __future__ import annotations

import random
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.books import ledger_revenue as lr
from app.desk import books as db
from app.desk import revenue as rv
from app.desk import revenue_pl as rpl
from tests.desk_page_view import PL_ACCOUNTS, PL_CODES, SUMMARY_TODAY, books_summary, pl_snapshot, summary_reading
from tests.test_desk_books import ANALIZA, DOCS, ROWS, FakeCopy, Tick, copy, holder, reading_view

D = Decimal


def report(pl: dict | None = None, docs: list | None = None) -> dict:
    """The summary's month report as the server holds it (Decimals), laid from the page tests' synthetic copy."""
    from datetime import date

    from app.desk import view as fd

    reading = summary_reading()
    v = fd.build_view(reading, date.fromisoformat(SUMMARY_TODAY))
    return books_summary(v, reading, docs=docs, pl=pl)["month_report"]


def lines(m: dict) -> list:
    return [(x["kind"], x["label"], x["key"], x["code"], x["net"], x["share"]) for x in m["pl"]["lines"]]


# ---- 1. the part's state ----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("state", ["missing", "bad", "salary_bad"])
def test_a_list_not_set_bad_or_beside_a_bad_salary_list_says_so_and_lays_no_number(state):
    rep = report(pl_snapshot(state=state))
    assert rep["pl"] == {"state": state, "said": rpl.STATE_SAID[state], "codes": []}
    assert all("pl" not in m for m in rep["by_month"].values())


def test_without_a_list_the_part_says_the_codes_are_not_set_as_production_does_until_chava_answers():
    rep = report()
    assert rep["pl"]["state"] == "missing" and "לא הוגדרו" in rep["pl"]["said"]


def test_before_the_tables_are_published_and_when_they_could_not_be_read_the_part_says_so():
    absent = report(dict(pl_snapshot(), revenue=None))
    assert absent["pl"]["state"] == "absent" and all("pl" not in m for m in absent["by_month"].values())
    failed = report(dict(pl_snapshot(), revenue={"error": "57014"}))
    assert failed["pl"] == {"state": "error", "said": rpl.STATE_SAID["error"], "codes": []}
    # the documents' report is there all the same
    assert failed["by_month"]["2026-10"]["count"] == report()["by_month"]["2026-10"]["count"]


def test_desk_codes_are_a_runs_own_reading_of_the_lists():
    assert lr.desk_codes("710, 700", "") == ("set", [700, 710])
    assert lr.desk_codes("", "105") == ("missing", [])
    assert lr.desk_codes("70x", "") == ("bad", [])
    assert lr.desk_codes("105", "105") == ("bad", [])           # a salary code is never a revenue code
    assert lr.desk_codes("700", "1o5") == ("salary_bad", [])    # a salary list that cannot be read stops it


# ---- 2. a month read: her part א --------------------------------------------------------------------------------------------
def test_a_month_read_is_her_part_a_in_her_order():
    m = report(pl_snapshot())["by_month"]["2026-10"]
    total, docs = D("7350.50"), m["total_excl"]
    assert m["pl"]["state"] == "read" and m["pl"]["codes"] == PL_CODES
    assert lines(m) == [
        ("account", "הדרכות ערב", "70001", 700, D("4000.00"), rv.share(D("4000.00"), total)),
        ("account", "הדרכות בוקר", "70002", 700, D("2400.50"), rv.share(D("2400.50"), total)),
        ("account", "סדנאות", "70010", 700, D("300.00"), rv.share(D("300.00"), total)),
        ("code", 'סה"כ קבוצה 700', "", 700, D("6700.50"), rv.share(D("6700.50"), total)),
        ("account", "הרצאות (קבוצה 710)", "71001", 710, D("650.00"), rv.share(D("650.00"), total)),
        ("total", 'סה"כ הכנסות אוקטובר 2026', "", None, total, D("100.0")),
        ("documents", 'סכום המסמכים ללא מע"מ', "", None, docs, None),
        ("gap", "הפרש מול המסמכים", "", None, docs - total, None),
    ]
    assert (m["pl"]["total"], m["pl"]["documents"], m["pl"]["gap"]) == (total, docs, docs - total)


def test_a_code_of_one_account_is_its_line_and_a_code_of_none_its_total_of_zero():
    m = report(pl_snapshot())["by_month"]["2026-11"]
    assert [x[:4] for x in lines(m)][:2] == [("account", "הדרכות ערב (קבוצה 700)", "70001", 700),
                                             ("code", 'סה"כ קבוצה 710', "", 710)]
    assert lines(m)[1][4] == 0


def test_the_gap_is_the_documents_less_the_profit_and_loss_and_moves_to_no_customer():
    """ADR-0206 §7: the gap is a line of its own - every other part of the month is what it was without the ledger."""
    with_pl, without = report(pl_snapshot()), report()
    for key in with_pl["by_month"]:
        a, b = dict(with_pl["by_month"][key]), dict(without["by_month"][key])
        a.pop("pl", None)
        assert a == b, key
    m = with_pl["by_month"]["2026-10"]["pl"]
    assert m["gap"] == m["documents"] - m["total"] and m["gap"] < 0     # here the ledger holds more than the documents


def test_batch_9998_is_said_under_the_month_and_never_summed():
    m = report(pl_snapshot(closing=2))["by_month"]["2026-10"]["pl"]
    assert m["notes_said"] == ["2 שורות של פקודת סגירה (מנה 9998) לא נכללו בסכומים"]
    assert m["total"] == sum((D(a["credit"]) - D(a["debit"]) for a in PL_ACCOUNTS if a["month"] == "2026-10"), D(0))
    one = report(pl_snapshot(closing=1))["by_month"]["2026-10"]["pl"]
    assert one["notes_said"] == ["שורה אחת של פקודת סגירה (מנה 9998) לא נכללה בסכומים"]
    assert report(pl_snapshot(closing=0))["by_month"]["2026-10"]["pl"]["notes_said"] == []


def test_a_month_not_read_and_one_read_with_other_codes_say_so_and_are_never_zero():
    rep = report(pl_snapshot(months=("2026-10",)))
    sep = rep["by_month"]["2026-09"]["pl"]
    assert sep == {"state": "not_read", "said": rpl.MONTH_SAID["not_read"]} and "לא נקרא" in sep["said"]
    other = report(dict(pl_snapshot(), revenue_codes=("set", [700, 710, 720])))
    m = other["by_month"]["2026-10"]["pl"]
    assert m["state"] == "other_codes" and "lines" not in m and "total" not in m
    assert m["said"] == rpl.MONTH_SAID["other_codes"] % ("700, 710", "700, 710, 720")


def test_keys_are_in_number_order_within_a_code():
    accounts = [dict(PL_ACCOUNTS[0], key=k, name="ח" + k) for k in ("10", "9", "100", "A7")]
    m = report(pl_snapshot(accounts=accounts, closing=0))["by_month"]["2026-10"]
    assert [x[2] for x in lines(m) if x[0] == "account"] == ["9", "10", "100", "A7"]


def test_every_line_adds_up_over_random_months():
    rnd = random.Random(912)
    for _ in range(60):
        codes = sorted(rnd.sample([700, 710, 720, 730], rnd.randint(1, 4)))
        accounts = []
        for code in codes:
            for k in rnd.sample(range(1, 99), rnd.randint(0, 4)):
                debit, credit = D(rnd.randint(0, 50000)) / 100, D(rnd.randint(0, 900000)) / 100
                accounts.append({"month": "2026-10", "sort_code": code, "key": str(code * 100 + k), "name": "ח%d" % k,
                                 "debit": str(debit), "credit": str(credit), "rows": 1})
        m = rpl._month("2026-10", {"label": "אוקטובר 2026", "total_excl": D("1000.00")},
                       {"months": {"2026-10": {"codes": codes}}, "accounts": accounts}, codes)
        nets = {(a["sort_code"], a["key"]): D(a["credit"]) - D(a["debit"]) for a in accounts}
        total = sum(nets.values(), D(0))
        assert m["total"] == total and m["gap"] == D("1000.00") - total
        got = [x for x in m["lines"] if x["kind"] == "account"]
        assert sorted((x["code"], x["key"]) for x in got) == sorted(nets) and all(x["net"] == nets[(x["code"], x["key"])]
                                                                                  for x in got)
        for code in codes:
            mine = [x for x in got if x["code"] == code]
            sub = [x for x in m["lines"] if x["kind"] == "code" and x["code"] == code]
            if len(mine) == 1:
                assert sub == [] and mine[0]["label"].endswith("(קבוצה %d)" % code)
            else:
                assert len(sub) == 1 and sub[0]["net"] == sum((x["net"] for x in mine), D(0))
        assert [x["code"] for x in m["lines"] if x["code"] is not None] == sorted(x["code"] for x in m["lines"]
                                                                                  if x["code"] is not None)
        assert all(x["share"] == rv.share(x["net"], total) for x in m["lines"] if x["kind"] in ("account", "code", "total"))
        assert [x["kind"] for x in m["lines"]][-3:] == ["total", "documents", "gap"]


def test_a_report_that_failed_passes_through_and_a_part_that_cannot_be_laid_is_its_error():
    assert rpl.lay({"error": "ValueError"}, None, "set", [700]) == {"error": "ValueError"}
    broken = dict(pl_snapshot(), revenue={"months": {"2026-10": {"codes": PL_CODES}},
                                          "accounts": [dict(PL_ACCOUNTS[0], credit="not money")]})
    rep = report(broken)
    assert rep["pl"] == {"state": "error", "said": rpl.STATE_SAID["error"], "codes": []}
    assert rep["by_month"]["2026-10"]["count"] == report()["by_month"]["2026-10"]["count"]


# ---- 3. DeskBooks: a revenue run is a new computation -----------------------------------------------------------------------
CFG = SimpleNamespace(database_url="postgresql://books.test/db", company="analiza", db=ANALIZA,
                      ledger_revenue_codes="700,710", ledger_salary_codes="")


def test_a_revenue_run_is_a_new_computation_and_the_same_mark_is_not():
    held = pl_snapshot()
    store, tick = FakeCopy(copy(DOCS, revenue=held["revenue"], revenue_mark=(5, 2))), Tick()
    b = holder(store, clock=tick)
    reading, view = reading_view(ROWS)
    part = b.answer(CFG, reading, view)
    assert part["state"] == "ok" and part["month_report"]["pl"]["state"] == "set" and store.snapshots == 1
    tick.t += db.RUN_CHECK_S + 1
    assert b.answer(CFG, reading, view) is part and store.snapshots == 1            # the same mark: nothing to compute
    store.snapshot = copy(DOCS, revenue=pl_snapshot(months=("2026-10",))["revenue"], revenue_mark=(6, 1))
    tick.t += db.RUN_CHECK_S + 1
    moved = b.answer(CFG, reading, view)
    assert moved is not part and store.snapshots == 2 and moved["key"] != part["key"]
    assert moved["month_report"]["by_month"]["2026-11"]["pl"]["state"] == "not_read"


def test_the_codes_of_the_config_reach_the_part_and_never_its_log(caplog):
    store = FakeCopy(copy(DOCS, revenue=pl_snapshot()["revenue"], revenue_mark=(5, 2)))
    b = holder(store)
    reading, view = reading_view(ROWS)
    with caplog.at_level("DEBUG"):
        bad = b.answer(SimpleNamespace(**dict(vars(CFG), ledger_revenue_codes="700,105", ledger_salary_codes="105")),
                       reading, view)
    assert bad["month_report"]["pl"]["state"] == "bad"
    assert "105" not in caplog.text and "700" not in caplog.text


# ---- 4. the store: the revenue table in the desk's one snapshot (Postgres) ---------------------------------------------------
from tests.conftest import needs_pg  # noqa: E402
from tests.test_ledger_revenue import revenue_run  # noqa: E402
from tests.test_ledger_totals import DEMO, Books, pg, sql  # noqa: E402,F401 - `pg` is the fixture


@needs_pg
def test_the_desk_snapshot_holds_the_revenue_table_and_a_run_moves_the_mark(pg):
    from app.books.store import BooksStore

    store = BooksStore(pg)
    assert store.desk_marks(DEMO) == (None, (None, 0))
    assert store.desk_snapshot(DEMO)["revenue"] == {"months": {}, "accounts": []}
    books = Books()
    assert revenue_run(books, pg, ["2026-10"])["ok"]
    held = store.desk_snapshot(DEMO)["revenue"]
    assert list(held["months"]) == ["2026-10"] and held["months"]["2026-10"]["codes"] == [410]
    assert {(a["sort_code"], a["key"]) for a in held["accounts"]} == {(410, "40001"), (410, "40002"), (410, "40003")}
    first = store.desk_marks(DEMO)[1]
    assert first[1] == 1 and first[0] is not None
    assert revenue_run(books, pg, ["2026-10"])["ok"]
    assert store.desk_marks(DEMO)[1][0] > first[0]            # the same month again: a new run's id
    assert store.last_finished_run(DEMO) is None               # no books run in this database


@needs_pg
def test_before_the_tables_are_published_the_snapshot_and_the_mark_say_none(pg):
    from app.books.store import BooksStore

    sql(pg, "DROP TABLE ledger_revenue_accounts, ledger_revenue_months, ledger_revenue_runs")
    store = BooksStore(pg)
    snap = store.desk_snapshot(DEMO)
    assert snap["revenue"] is None and snap["documents"] == [] and store.desk_marks(DEMO) == (None, None)


@needs_pg
def test_a_revenue_read_that_fails_is_its_error_and_the_documents_are_read_all_the_same(pg, monkeypatch):
    from app.books import store as bs

    def failing(conn, company, first, last):
        conn.execute("SELECT 1 / 0")

    monkeypatch.setattr(bs, "revenue_rows", failing)
    snap = bs.BooksStore(pg).desk_snapshot(DEMO)
    assert snap["revenue"] == {"error": "22012"}
    # the snapshot's statement after it (the cohort codes) runs in a transaction the savepoint kept usable
    assert snap["documents"] == [] and snap["ever_completed"] is False and snap["retry_waiting"] == 0
