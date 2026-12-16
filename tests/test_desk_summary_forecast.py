"""The summary's forecast and its month cut (09.12), the server half: app/desk/summary.py rules 14 and 15, and the route
GET /api/desk/summary. Nadav, 09.12: "את כל הטבלה של הפיגורים לפי לקוח אפשר לשים את זה בטאב של הסיכום יחד עם שורה של
B2C גם ואז יהיה אפשר לראות צפי הכנסות שלם של החברה!" and "בטאב סיכום - צריך להוסיף אפשרות לחתוך לפי חודשים (לפי תאריך
שיצאה החשבונית)".

Each claim with its test. The forecast: its columns, the days past the oldest first and then the boxes ahead; a debt in the
column of its expected date, a charge to be demanded in the column of the day it would be paid if billed on time; each
company's row sums to what is expected of it and its past cells to its late box; the students' row is the vouchers counted,
approved by the end of this month and at the head office by the end of the next; the total is "עוד צפוי להיגבות"; vouchers
not in leave the row empty and the total the companies'. The cut: the summary of the charges of its months alone; every
month of the table is the whole less what no month of it holds; the students by their payment day, said; the vouchers out,
said; "החודש עד כה" only with the current month in it; months not of the table refused; its words and legend; the books
laid as the whole part's, the invoices of its months only. The route: the tab's gate, the reading and the books' part on
the screen, a failure said in its own words. Fixtures are synthetic: invented names, no ID number."""
from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from urllib.parse import quote

import pytest

from app.desk import books as db
from app.desk import summary as sm
from app.desk import view as fd
from tests.desk_fixtures import TODAY, reading_of, served, snap
from tests.test_desk import desk, session_token  # noqa: F401 - `desk` is the fixture
from tests.test_desk_books import booked  # noqa: F401 - the fixture: the app with a books copy
from tests.test_desk_cohorts import coh, enr
from tests.test_desk_summary import (ACCOUNTS, B2_ROWS, COHORTS, DEALS, ENROLLMENTS, LABELS, SC_ROWS, built, ex, part)

D = Decimal
PAST = ("d90", "d61_90", "d31_60", "d1_30")
AHEAD = ("m0", "m1", "m2", "later", "no_date")
DAYS = (TODAY, date(2026, 12, 2), date(2027, 1, 3))


def total(cells: dict) -> Decimal:
    return sum((c["money"] for c in cells.values()), D(0))


def lines(s: dict) -> dict:
    """Every line a company's forecast row opens to, by its charge's id: its open invoices and its charges to be demanded."""
    return {x["id"]: x for c in s["customers"] for x in c["invoices"] + c["to_be_lines"]}


def cut_of(v: dict, first: str, last: str, today: date = TODAY) -> dict:
    """The part of a month cut of a built view, as the route builds it."""
    return sm.build_summary(v["b2c"]["rows"], v["b2c"]["periods"], v["b2b"]["rows"], v["b2c"]["cohorts"], today,
                            cut=(first, last))


# ---- rule 14: the forecast -------------------------------------------------------------------------------------------
def test_the_columns_are_the_days_past_the_oldest_first_then_the_boxes_ahead():
    f = part()["forecast"]
    assert [c["key"] for c in f["columns"]] == list(PAST + AHEAD) == list(sm.FORECAST)
    assert [c["past"] for c in f["columns"]] == [True] * 4 + [False] * 5
    labels = {c["key"]: c["label"] for c in f["columns"]}
    assert [labels[k] for k in PAST] == ["91+", "61-90", "31-60", "1-30"] == [fd.AGE_BANDS[k] for k in PAST]
    boxes = sm.bucket_labels(TODAY)
    assert [labels[k] for k in AHEAD] == [boxes[k] for k in AHEAD]
    assert labels["m0"] == "נובמבר 2026" and labels["m2"] == "ינואר 2027"


def test_a_debt_is_in_the_column_of_its_expected_date():
    got = lines(part())
    # due 30.10 (שוטף+30): 10 days past; due on its demand day 5.10 (no terms): 35 days; an earlier year's: 91+
    assert (got["1"]["col"], got["2"]["col"], got["17"]["col"]) == ("d1_30", "d31_60", "d90")
    # "אחר", and no company: due on the demand day, days past
    assert (got["22"]["col"], got["18"]["col"]) == ("d1_30", "d1_30")
    # due 30.11, this month; 1.12 (no terms) the next; 29.01 and 30.01.2027 two months on; billed with no demand day
    assert [got[i]["col"] for i in ("3", "9", "5", "8", "6", "7")] == ["m0", "m1", "m2", "m2", "no_date", "no_date"]
    # every open invoice is in the column its own expected date names, past or ahead
    for s in (part(today=t) for t in DAYS):
        for c in s["customers"]:
            for i in c["invoices"]:
                assert i["col"] == sm.fc_column(i["due"], date.fromisoformat(s["today"]))


def test_a_charge_to_be_demanded_is_in_the_column_of_the_day_it_would_be_paid_if_billed_on_time():
    s = part()
    tb = {x["id"]: x for c in s["customers"] for x in c["to_be_lines"]}
    # only what is to be demanded with an amount: never one in "חריג, לבדיקה", never one with no amount
    assert set(tb) == {"11", "12", "13", "15", "20"}
    # "לחיוב החודש", demand day 20.11, שוטף+30: paid by 30.12 if billed on time
    assert (tb["11"]["due"], tb["11"]["terms"], tb["11"]["col"], tb["11"]["money"]) == ("2026-12-30", "שוטף+30", "m1", D(700))
    # demand day 20.12: the end of December and thirty days
    assert (tb["12"]["due"], tb["12"]["col"], tb["12"]["month"]) == ("2027-01-30", "m2", "2026-12")
    # its demand day passed (10.10) and it was not billed: as if billed today, שוטף+60
    assert (tb["20"]["due"], tb["20"]["terms"], tb["20"]["col"]) == ("2027-01-29", "שוטף+60", "m2")
    # no demand day and no month ("אחר" counts no terms): no date, and no terms said
    assert (tb["13"]["due"], tb["13"]["terms"], tb["13"]["col"], tb["13"]["month_label"]) == ("", "", "no_date", sm.NO_MONTH_WORD)
    assert tb["15"]["col"] == "no_date"
    # a demand day that is this month, without terms: due that day, never before today
    assert sm.projected_due({"demand": "2026-11-03", "month": "", "account_terms": ""}, TODAY) == ("2026-11-09", False)
    assert sm.projected_due({"demand": "", "month": "2027-02", "account_terms": "שוטף"}, TODAY) == ("2027-02-28", True)
    assert sm.projected_due({"demand": "", "month": "not a month", "account_terms": ""}, TODAY) == ("", False)


@pytest.mark.parametrize("today", DAYS)
def test_every_company_row_sums_to_what_is_expected_of_it_and_its_past_cells_to_its_late_box(today):
    s = part(today=today)
    assert s["customers"]
    for c in s["customers"]:
        cells = c["forecast"]
        assert list(cells) == list(sm.FORECAST)
        assert total(cells) == c["expected"] == c["money"] + c["to_be"]
        assert sum(cells[k]["money"] for k in PAST) == c["buckets"]["late"]["money"]
        assert sum(cells[k]["count"] for k in PAST) == c["buckets"]["late"]["count"]
        for k in AHEAD:
            to_be = [x for x in c["to_be_lines"] if x["col"] == k]
            assert cells[k]["money"] == c["buckets"][k]["money"] + sum(x["money"] for x in to_be)
            assert cells[k]["count"] == c["buckets"][k]["count"] + len(to_be)
        assert sum(x["money"] for x in c["to_be_lines"]) == c["to_be"] and len(c["to_be_lines"]) == c["to_be_count"]
        # each line is in the cell of its column: the cells are their lines, to the agora
        for k in sm.FORECAST:
            assert cells[k]["money"] == sum(x["money"] for x in c["invoices"] + c["to_be_lines"] if x["col"] == k)


@pytest.mark.parametrize("today", DAYS)
def test_the_total_is_what_is_expected_the_companies_and_the_vouchers_counted(today):
    s = part(today=today)
    f = s["forecast"]
    assert sum(f["total"].values()) == f["money"] == s["expected"]["money"]
    for k in sm.FORECAST:
        assert f["companies"][k]["money"] == sum(c["forecast"][k]["money"] for c in s["customers"])
        assert f["total"][k] == f["companies"][k]["money"] + f["students"]["cells"][k]
    assert total(f["companies"]) == s["debts"]["money"] + s["to_be"]["money"]
    assert sum(f["students"]["cells"].values()) == f["students"]["money"] == s["vouchers"]["money"]


def test_the_students_row_is_the_vouchers_approved_by_the_end_of_this_month_and_at_the_head_office_by_the_next():
    cohorts = [coh("C1", "A700", price="10,000", roster=["E1", "E2", "E3"])]
    enrollments = [enr("E1", "C1", voucher="1"), enr("E2", "C1", voucher="0"), enr("E3", "C1", voucher="8")]
    v = built(cohorts=cohorts, enrollments=enrollments)
    s, totals = v["summary"], v["b2c"]["cohorts"]["totals"]
    row = s["forecast"]["students"]
    assert set(sm.VOUCHERS_DUE) == set(sm.VOUCHERS_COUNTED) and sm.VOUCHERS_DUE == {"approved": "m0", "hq": "m1"}
    assert row["state"] == "ok" and row["said"] == ""
    # 8,000 left of the approved one (a 2,000 deposit) this month; 10,000 at the head office the next; the submitted one apart
    assert row["cells"]["m0"] == ex(totals["part_approved"]) == ex(8000)
    assert row["cells"]["m1"] == s["vouchers"]["money"] - ex(8000) and row["cells"]["m1"] > 0
    assert sum(row["cells"].values()) == row["money"] == s["vouchers"]["money"] == ex(18000)
    assert all(v == 0 for k, v in row["cells"].items() if k not in ("m0", "m1"))
    assert [x["key"] for x in s["vouchers"]["apart"]] == ["submitted"]


@pytest.mark.parametrize("why", ["track_refused", "students_failed"])
def test_vouchers_not_in_leave_the_students_row_empty_with_why_and_the_total_the_companies(why):
    s = part(cohorts_read={"ok": False, "reason": why})
    row = s["forecast"]["students"]
    assert (row["state"], row["cells"], row["money"]) == ("unread", None, None) and row["said"] == s["vouchers"]["said"]
    assert row["said"]
    assert all(s["forecast"]["total"][k] == s["forecast"]["companies"][k]["money"] for k in sm.FORECAST)
    assert sum(s["forecast"]["total"].values()) == s["expected"]["money"] == s["debts"]["money"] + s["to_be"]["money"]


def test_a_company_chosen_reads_its_own_row_and_lines_and_a_company_of_nothing_owed_has_an_empty_row():
    s = part()
    a1 = next(c for c in s["customers"] if c["key"] == "A1")
    assert {k: v["money"] for k, v in a1["forecast"].items() if v["money"]} == {
        "d1_30": D(1000), "m0": D(2000), "m1": D(700), "m2": D(1200), "no_date": D(550)}
    # a company of one paid charge of an earlier year: nothing in the table, nothing owed, no row
    assert "A5" not in {c["key"] for c in s["customers"]}


# ---- rule 15: the month cut ------------------------------------------------------------------------------------------
@pytest.mark.parametrize("first,last", [("2026-10", "2026-10"), ("2026-09", "2026-11"), ("2026-01", "2026-06"),
                                        ("2026-11", "2026-11")])
def test_a_cut_is_the_summary_of_the_charges_of_its_months_alone(first, last):
    v = built()
    cut = cut_of(v, first, last)
    mine = [r for r in v["b2b"]["rows"] if first <= sm.charge_month(r) <= last]
    alone = sm.build_summary(v["b2c"]["rows"], v["b2c"]["periods"], mine, v["b2c"]["cohorts"], TODAY)
    assert cut["cut"] == {"from": first, "to": last, "label": sm.cut_label(first, last)}
    assert [m["key"] for m in cut["months"]] == [m for m in sm.table_months(TODAY) if first <= m <= last]
    assert cut["debts"] == alone["debts"] and cut["to_be"] == alone["to_be"]
    assert cut["buckets"] == alone["buckets"] and cut["ranges"]["*"] == alone["ranges"]["*"]
    assert cut["forecast"]["companies"] == alone["forecast"]["companies"]
    assert cut["bill"]["cells"] == alone["bill"]["cells"] and cut["bill"]["no_amount"] == alone["bill"]["no_amount"]
    assert [(c["key"], c["money"], c["to_be"], c["forecast"]) for c in cut["customers"]] == [
        (c["key"], c["money"], c["to_be"], c["forecast"]) for c in alone["customers"]]
    # its revenue: every month of it, the companies' by their demand month, the students' by their payment day
    whole = {m["key"]: m for m in v["summary"]["months"]}
    keys = [m["key"] for m in cut["months"]]
    assert cut["revenue"]["b2b"] == sum((whole[k]["b2b"] for k in keys), D(0))
    assert cut["revenue"]["students"] == sum((whole[k]["students"] for k in keys), D(0))
    assert cut["revenue"]["total"] == cut["revenue"]["b2b"] + cut["revenue"]["students"]
    assert [(m["key"], m["b2b"], m["students"], m["open"], m["late"]) for m in cut["months"]] == [
        (whole[k]["key"], whole[k]["b2b"], whole[k]["students"], whole[k]["open"], whole[k]["late"]) for k in keys]
    # what is expected: the cut's debts and what is to be demanded of its months, never a voucher
    assert cut["expected"] == {"money": cut["debts"]["money"] + cut["to_be"]["money"], "vouchers_in": False}
    assert sum(cut["forecast"]["total"].values()) == cut["expected"]["money"]


def test_a_cut_of_every_month_of_the_table_is_the_whole_less_what_no_month_of_it_holds():
    v = built()
    whole, months = v["summary"], sm.table_months(TODAY)
    cut = cut_of(v, months[0], months[-1])
    outside = [r for r in v["b2b"]["rows"] if sm.charge_month(r) not in months and r["bucket"] != "cancelled"]
    # the fixture holds an earlier year's, a later month's and charges of no month
    assert {sm.charge_month(r)[:4] or "none" for r in outside} >= {"2025", "none"}
    assert cut["debts"]["money"] == whole["debts"]["money"] - sum(sm.debt_of(r)[0] for r in outside)
    to_be_out = sum(r["amount"] for r in outside if r["state"] in sm.TO_BE_STATES and r["amount_known"])
    assert to_be_out and cut["to_be"]["money"] == whole["to_be"]["money"] - to_be_out
    assert cut["revenue"]["total"] == whole["revenue"]["total"] and cut["months"] == whole["months"]
    # nothing outside the table in a cut: its lines are empty
    assert all(o["count"] == 0 and o["total"] == 0 for o in cut["months_outside"])


def test_in_a_cut_the_students_are_by_their_payment_day_and_the_vouchers_are_out_and_said():
    v = built()
    cut = cut_of(v, "2026-10", "2026-10")
    assert cut["notes_said"]["revenue"][-1] == sm.CUT_STUDENTS_SAID
    vo = cut["vouchers"]
    assert (vo["state"], vo["money"], vo["apart"], vo["said"]) == ("cut", None, [], sm.VOUCHERS_CUT_SAID)
    # the small card is the whole desk's, as ever: its balance and approved part
    assert (vo["balance"], vo["approved"]) == (v["summary"]["vouchers"]["balance"], v["summary"]["vouchers"]["approved"])
    row = cut["forecast"]["students"]
    assert (row["state"], row["cells"], row["money"], row["said"]) == ("cut", None, None, sm.VOUCHERS_CUT_SAID)
    assert cut["words"]["vouchers_not_in"] == sm.VOUCHERS_CUT_SAID
    # the whole part says none of it
    assert sm.CUT_STUDENTS_SAID not in v["summary"]["notes_said"]["revenue"] and v["summary"]["cut"] is None


def test_this_months_revenue_is_said_only_when_the_cut_holds_the_current_month():
    v = built()
    now = v["summary"]["months"][-1]
    assert now["now"] and now["key"] == "2026-11"
    assert cut_of(v, "2026-10", "2026-10")["revenue"]["month"] is None
    assert cut_of(v, "2026-11", "2026-11")["revenue"]["month"] == now["total"]
    assert cut_of(v, "2026-03", "2026-11")["revenue"]["month"] == now["total"] == v["summary"]["revenue"]["month"]
    # and in January, a cut of the year before holds no current month
    jan = built(today=date(2027, 1, 3))
    assert cut_of(jan, "2026-01", "2026-12", date(2027, 1, 3))["revenue"]["month"] is None


@pytest.mark.parametrize("first,last", [("2025-12", "2026-01"), ("2026-11", "2026-10"), ("2026-12", "2026-12"),
                                        ("2026-1", "2026-01"), ("", ""), ("2026-10", ""), ("2026-10", "2026-10 ")])
def test_months_that_are_not_the_tables_or_a_cut_backwards_are_refused(first, last):
    with pytest.raises(ValueError):
        sm.cut_of(first, last, TODAY)
    with pytest.raises(ValueError):
        cut_of(built(), first, last)


def test_in_january_a_cut_reaches_the_year_before_with_its_total_line():
    jan = date(2027, 1, 3)
    v = built(today=jan)
    cut = cut_of(v, "2026-11", "2027-01", jan)
    assert [m["key"] for m in cut["months"]] == ["2026-11", "2026-12", "2027-01"]
    assert cut["last_year"]["year"] == 2026 and cut["last_year"]["b2b"] == sum(
        (m["b2b"] for m in cut["months"] if m["year"] == 2026), D(0))
    assert cut["months_total"]["b2b"] == sum((m["b2b"] for m in cut["months"] if m["year"] == 2027), D(0))
    assert cut["revenue"]["total"] == cut["last_year"]["total"] + cut["months_total"]["total"]


def test_a_cuts_words_and_legend_name_what_it_draws():
    v = built()
    for s in (v["summary"], cut_of(v, "2026-09", "2026-11")):
        terms = sm.legend_terms(s["legend"])
        missing = [k for k in LABELS if s["words"][k] not in terms]
        assert set(NEW_LABELS) <= set(LABELS)
        assert not missing, missing
        for c in s["forecast"]["columns"]:
            assert c["label"] in terms, c["label"]
    cut = cut_of(v, "2026-09", "2026-11")
    assert cut["words"]["revenue"] == sm.CUT_REVENUE_WORD != v["summary"]["words"]["revenue"]
    assert cut["cut"]["label"] == "ספטמבר 2026 עד נובמבר 2026" and sm.cut_label("2026-10", "2026-10") == "אוקטובר 2026"
    assert cut["legend"] == sm.summary_legend(TODAY, True) and v["summary"]["legend"] == sm.summary_legend(TODAY)


NEW_LABELS = ("forecast", "fc_past", "fc_ahead", "fc_students", "fc_to_be", "cut", "cut_all")


def test_the_cut_and_the_forecast_keep_the_house_style():
    v = built()
    texts = []
    for s in (v["summary"], cut_of(v, "2026-10", "2026-10")):
        texts += list(s["words"].values()) + [x["text"] for p in s["legend"] for x in p["items"]]
        texts += [x["term"] for p in s["legend"] for x in p["items"]] + [c["label"] for c in s["forecast"]["columns"]]
    texts += [sm.CUT_STUDENTS_SAID, sm.VOUCHERS_CUT_SAID]
    for t in texts:
        assert "—" not in t and "–" not in t.replace("הוגש – ממתין להחלטה", ""), t
        assert "->" not in t and "→" not in t, t


# ---- the books, laid on a cut as on the whole part -------------------------------------------------------------------
def test_the_books_are_laid_on_a_cut_as_on_the_whole_part_and_its_invoices_are_its_months():
    from tests.test_desk_books import run
    from tests.test_desk_invoices import KEYS
    from tests.test_desk_summary_invoices import AS_OF, DOCS

    part_, view, _r = run([], DOCS, keys=KEYS)
    part_ = dict(part_, state="ok", reasons=[], as_of=AS_OF, key="k")
    merged = db.merge(view, part_)
    cut = db.lay_summary(cut_of(view, "2026-10", "2026-11"), merged, part_)
    whole = merged["summary"]
    got, all_ = cut["invoices"], {m["key"]: m for m in whole["invoices"]["months"]}
    assert (got["state"], got["as_of"]) == ("ok", AS_OF)
    assert [m["key"] for m in got["months"]] == ["2026-10", "2026-11"]
    assert all(m == all_[m["key"]] for m in got["months"])
    assert got["months_total"]["total"] == sum((all_[k]["total"] for k in ("2026-10", "2026-11")), D(0))
    # what is in no month is in no cut; what a month holds apart is its months' alone
    assert not {a["key"] for a in got["apart"]} & {"undated", "later"}
    assert cut["small"]["books"] == whole["small"]["books"]
    # a part that is not "ok", and a view with no books laid, are returned as they are
    assert db.lay_summary(sm.not_built(TODAY), merged, part_)["state"] == "error"
    bare = cut_of(view, "2026-10", "2026-10")
    assert db.lay_summary(bare, view, part_) is bare


# ---- the route --------------------------------------------------------------------------------------------------------
def _auth(user: int = 1, **dat) -> dict:
    return {"Authorization": "Bearer " + session_token(user, **dat)}


@pytest.fixture
def cutting(desk, monkeypatch):  # noqa: F811
    from app.desk import routes as dr

    monkeypatch.setattr(dr, "today_in", lambda _tz: TODAY)
    s = snap(list(SC_ROWS), list(B2_ROWS), cohorts=list(COHORTS), enrollments=list(ENROLLMENTS), deals=DEALS,
             accounts=list(ACCOUNTS))
    served(monkeypatch, s)
    body = desk.get(session_token(1)).json()
    desk.desk_body, desk.taken = body, quote(body["taken_at"])
    desk.view = fd.build_view(reading_of(s, 1), TODAY)
    desk.cut = lambda q, user=1, **dat: desk.client.get("/api/desk/summary?" + q, headers=_auth(user, **dat))
    return desk


def test_through_the_route_a_cut_is_the_parts_of_its_months_of_the_reading_on_the_screen(cutting):
    got = cutting.cut("first=2026-10&last=2026-10&taken=" + cutting.taken)
    assert got.status_code == 200
    body = got.json()
    expect = json.loads(json.dumps(fd.json_safe(cut_of(cutting.view, "2026-10", "2026-10"))))
    # the books laid as on the answer's part (here none: no database, and said so), the rest the cut's own
    shown = cutting.desk_body["view"]["summary"]
    assert body["summary"]["small"] == shown["small"] and body["summary"]["invoices"] == shown["invoices"] is None
    assert shown["small"]["books"]["state"] == "off"
    # and no month's revenue report in a cut: it is of the whole desk, laid on the whole part only (summary.py rule 16)
    assert body["summary"] == dict(expect, small=shown["small"], month_report=None) and body["taken_at"] == cutting.view["read_at"]
    assert body["summary"]["cut"] == {"from": "2026-10", "to": "2026-10", "label": "אוקטובר 2026"}
    assert body["summary"]["debts"]["money"] == "7600.00" and body["summary"]["expected"]["money"] == "8250.00"
    # a viewer too, as the tab
    assert cutting.cut("first=2026-10&last=2026-10&taken=" + cutting.taken, is_view_only=True).status_code == 200


def test_through_the_route_a_member_of_one_board_is_refused_before_anything_is_built(cutting, monkeypatch):
    built_ = []
    monkeypatch.setattr(sm, "build_summary", lambda *a, **k: built_.append(1))
    for user in (2, 3):                                                # Student Charge only, B2B Charge only
        got = cutting.cut("first=2026-10&last=2026-10&taken=" + cutting.taken, user=user)
        assert got.status_code == 403 and got.json() == {"error": "not_a_board_member"}
        assert "7600" not in got.text
    assert built_ == []


@pytest.mark.parametrize("q", ["first=2025-12&last=2026-01", "first=2026-11&last=2026-10", "first=2026-12&last=2026-12",
                               "first=2026-13&last=2026-13", "first=&last=", "first=2026-10", "first=2026-100&last=2026-10"])
def test_through_the_route_months_that_are_not_the_tables_are_a_bad_filter(cutting, q):
    got = cutting.cut(q + "&taken=" + cutting.taken)
    assert got.status_code == 400 and got.json() == {"error": "bad_filter"}


def test_through_the_route_another_reading_or_books_part_is_said_never_a_cut_of_it(cutting):
    other = cutting.cut("first=2026-10&last=2026-10&taken=" + quote("2026-01-01T00:00:00+00:00")).json()
    assert other == {"other_reading": True, "taken_at": cutting.view["read_at"]}
    assert cutting.cut("first=2026-10&last=2026-10").json()["other_reading"] is True
    # no books' part held (no database): a page that names one is behind
    assert cutting.cut("first=2026-10&last=2026-10&books=k&taken=" + cutting.taken).json()["other_reading"] is True


def test_through_the_route_a_cut_that_cannot_be_built_says_so_in_its_words_never_a_500(cutting, monkeypatch, caplog):
    def boom(*_a, **_k):
        raise RuntimeError("7600 שם לקוח")

    monkeypatch.setattr(sm, "build_summary", boom)
    with caplog.at_level("ERROR"):
        got = cutting.cut("first=2026-10&last=2026-10&taken=" + cutting.taken)
    assert got.status_code == 200
    s = got.json()["summary"]
    assert (s["state"], s["reason"], s["said"]) == ("error", "crashed", sm.CRASHED_SAID)
    said = "\n".join(r.getMessage() for r in caplog.records)
    assert "RuntimeError" in said and "7600" not in said and "שם לקוח" not in said


def test_through_the_route_the_books_are_laid_on_a_cut_from_the_part_on_the_screen(booked):  # noqa: F811
    body = booked.get(1).json()
    shown = body["view"]["summary"]
    assert shown["invoices"]["state"] == "ok"
    keys = [m["key"] for m in shown["months"]]
    first, last = keys[-2], keys[-1]
    auth = {"Authorization": "Bearer " + session_token(1)}
    q = "/api/desk/summary?first=%s&last=%s&taken=%s&books=%s" % (first, last, quote(body["taken_at"]),
                                                                    quote(body["view"]["books"]["key"]))
    got = booked.client.get(q, headers=auth).json()["summary"]
    inv = got["invoices"]
    assert inv["state"] == "ok" and [m["key"] for m in inv["months"]] == [first, last]
    assert inv["months"] == [m for m in shown["invoices"]["months"] if m["key"] in (first, last)]
    assert got["small"]["books"] == shown["small"]["books"]
    # a newer books' part than the page's is the page's to ask again
    stale = booked.client.get(q.replace("books=", "books=x"), headers=auth).json()
    assert stale["other_reading"] is True


# ---- the hostile review of 09.12 -------------------------------------------------------------------------------------
def test_review_a_cut_lays_no_count_of_the_whole_desks_charges_typed_with_vat():
    """`with_books` counted the companies' months in two sides of the whole desk, and the cut's debts card drew that count
    as its own: a charge of November typed with VAT was said under October's debts. A cut lays none (None: not drawn); the
    whole part keeps its count."""
    from tests.test_desk_b2b_books import ACCOUNTS as BB_ACCOUNTS
    from tests.test_desk_b2b_books import charge as bb_charge
    from tests.test_desk_b2b_books import inv1
    from tests.test_desk_books import copy

    rd = reading_of(snap([], [bb_charge(1, invoice="50700", amount="11800", account="A3", due="2026-11-05"),
                              bb_charge(2, invoice="50701", amount="5000", account="A1", due="2026-10-05")],
                         accounts=BB_ACCOUNTS))
    v = fd.build_view(rd, TODAY)
    computed = db.compute(rd, v, copy([inv1(50700, card="30009"), inv1(50701, excl="5000", day="2026-10-03")]),
                          {"30001": ["חברה א"], "30003": ["חברה ב"]})
    computed.update(state="ok", reasons=[], as_of=None, key="k", reading_at=rd.get("read_at"))
    merged = db.merge(v, computed)
    assert merged["summary"]["small"]["amount_with_vat"] == 1
    for first, last in (("2026-10", "2026-10"), ("2026-11", "2026-11"), ("2026-09", "2026-11")):
        cut = sm.build_summary(v["b2c"]["rows"], v["b2c"]["periods"], v["b2b"]["rows"], v["b2c"].get("cohorts"), TODAY,
                               cut=(first, last))
        laid = db.lay_summary(cut, merged, computed)
        assert laid["state"] == "ok" and laid["small"]["amount_with_vat"] is None, (first, last)


def test_review_a_cuts_year_lines_say_they_are_of_the_months_chosen():
    """In a cut, 'סה"כ 2026' was the sum of the months chosen in 2026 drawn under the year's own label (27,750 against the
    year's 32,744.92 in the review). Every year line of a cut says it is of the months chosen - the months' table, the
    year before's, a company's, the invoices issued' - and is a term of its legend; the whole part's stay the year's."""
    v = built()
    assert v["summary"]["words"]["year_total"] == 'סה"כ 2026' == sm.year_total_label(2026)
    cut = cut_of(v, "2026-10", "2026-11")
    assert cut["words"]["year_total"] == 'סה"כ 2026 בחודשים שנבחרו' == sm.year_total_label(2026, True)
    assert cut["words"]["year_total"] in sm.legend_terms(cut["legend"])
    jan = date(2027, 1, 3)
    vj = built(today=jan)
    assert vj["summary"]["last_year"]["label"] == 'סה"כ 2026'
    cj = cut_of(vj, "2026-11", "2027-01", jan)
    assert cj["last_year"]["label"] == 'סה"כ 2026 בחודשים שנבחרו' and cj["words"]["year_total"] == 'סה"כ 2027 בחודשים שנבחרו'
    assert {cj["last_year"]["label"], cj["words"]["year_total"]} <= set(sm.legend_terms(cj["legend"]))
    assert all(c["last_year"]["label"] == cj["last_year"]["label"] for c in cj["customers"] if c["last_year"])
    from tests.desk_page_view import summary_cut
    issued = summary_cut("2026-11", "2027-01", today="2027-01-03")["invoices"]
    assert issued["last_year"]["label"] == 'סה"כ 2026 בחודשים שנבחרו'


def test_review_a_company_whose_columns_net_to_zero_still_has_its_money_in_its_columns():
    """A credit typed below zero beside a debt: the company's expected nets to zero while its columns hold money, and the
    total line holds them - the page lists a company by its columns (frontend/finance.js sumForecast), so the server keeps
    every cell, and the columns of the companies and the students still add up to the total line."""
    from tests.desk_fixtures import acct, b2

    today = date(2026, 11, 9)
    charges = [b2(1, billing="6", payment="2", amount="5000", account="A1", due="2026-09-01", invoice="501"),
               b2(2, billing="6", payment="2", amount="-5000", account="A1", due="2026-11-20", invoice="502"),
               b2(3, billing="6", payment="2", amount="1000", account="A2", due="2026-11-20", invoice="503")]
    for r in charges:
        r[fd.B2["course"]] = ""
        r[fd.B2["month"]] = ""
    s = fd.build_view(snap([], charges, accounts=[acct("A1", "שוטף+30"), acct("A2", "שוטף+30")]), today)["summary"]
    a1 = next(c for c in s["customers"] if c["key"] == "A1")
    assert a1["expected"] == 0 and any(x["money"] for x in a1["forecast"].values())
    for k in sm.FORECAST:
        assert s["forecast"]["total"][k] == sum((c["forecast"][k]["money"] for c in s["customers"] if c.get("forecast")),
                                                D(0)) + ((s["forecast"]["students"].get("cells") or {}).get(k) or D(0))
