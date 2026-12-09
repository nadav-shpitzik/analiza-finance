"""The month's revenue report as an Excel file (08.12; app/desk/revenue_export.py, and the `summary_revenue` file of the
link and file routes in app/desk/routes.py): Chava's layout of November 2026 - a summary sheet, then the month's
documents in three sheets, one per kind - with the report's own numbers, in the desk's file conventions.

What is held: the sheets in her order, right to left; the summary's parts in her order and words, every number the
report's own value (never a formula) and each share a percent; her six columns first on every sheet of documents, each
sheet's rows the month's of its line and their totals the summary's; a credit's mark and why; every text a text, a masked
key empty; "פרטים" says the copy, the reading and each part's meaning, and when the screen showed another reading. Through
the routes: only a member of both charge boards, a month of the report and nothing else, the file named by its month; the
totals and the students' table refuse it."""
from __future__ import annotations

import io
from datetime import date, datetime
from decimal import Decimal

import openpyxl
import pytest

from app.desk import revenue as rv
from app.desk import revenue_export as rx
from app.desk import revenue_pl as rpl
from app.desk import view as fd
from app.desk.export import BOOKS_OTHER_SAID, HEADER_FILL, INFO_TITLE, MONEY_FMT, TOTAL_UNDER
from tests.desk_page_view import SUMMARY_TODAY, books_summary, issued_docs, pl_snapshot, summary_reading
from tests.test_desk_books import booked, doc, session_token  # noqa: F401 - `booked` is the fixture

HER_COLUMNS = ["אסמכתא", "תאריך", "מפתח חשבון", "שם חשבון", "סוג לקוח", 'סכום כולל מע"מ']


def report(docs: list | None = None, pl: dict | None = None) -> dict:
    """The summary's report as the server holds it (Decimals, before json_safe), from the page tests' synthetic copy;
    `pl`: the ledger's revenue accounts and codes (tests/desk_page_view.py pl_snapshot), none by default."""
    reading = summary_reading()
    v = fd.build_view(reading, date.fromisoformat(SUMMARY_TODAY))
    return books_summary(v, reading, docs=docs, pl=pl)["month_report"]


def book(month: str = "2026-11", about: dict | None = None, docs: list | None = None,
         pl: dict | None = None) -> openpyxl.Workbook:
    data = rx.revenue_workbook(report(docs, pl), month, about or {"taken_at": "09/11/2026 22:00:00"})
    return openpyxl.load_workbook(io.BytesIO(data))


def values(ws) -> list:
    return [[c.value for c in r] for r in ws.iter_rows()]


def d(x) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"))


# ---- 1. the sheets ---------------------------------------------------------------------------------------------------------
def test_the_file_is_her_four_sheets_in_her_order_then_details_all_right_to_left():
    wb = book()
    assert wb.sheetnames == ["הכנסות נובמבר 2026", "חשבוניות מס קבלה", "חשבוניות מס", "זיכויים", INFO_TITLE]
    assert all(ws.sheet_view.rightToLeft is True for ws in wb.worksheets)


def test_the_summary_sheet_is_her_parts_in_her_order_with_the_reports_own_numbers():
    m = report()["by_month"]["2026-11"]
    ws = book().worksheets[0]
    got = [[c for c in r if c is not None] for r in values(ws)]
    got = [r for r in got if r]
    assert got[0] == ["דוח הכנסות - נובמבר 2026"] and ws["A1"].font.bold
    at = got.index([rv.SPLIT_TITLE, rv.DOCS_WORD, rv.EXCL_WORD, rv.SHARE_WORD])
    split = got[at + 1:at + 1 + len(m["split"])]
    assert [(r[0], r[1], d(r[2]), Decimal(str(r[3])) * 100) for r in split] == \
        [(x["label"], x["count"], d(x["excl"]), Decimal(x["share"])) for x in m["split"]]
    assert got[at + 1 + len(m["split"])][:3] == [rv.TOTAL_WORD, m["count"], float(m["total_excl"])]
    at = got.index([rv.STUDENTS_TITLE, rv.DOCS_WORD, rv.SUM_WORD])
    st = m["students"]
    assert got[at + 1:at + 5] == [[rv.LINE_WORDS[k], st[k]["count"], float(st[k]["incl"])] for k in rv.LINES + ("net",)]
    at = got.index([rv.B2B_TITLE, rv.DOCS_WORD, rv.SUM_WORD, rv.SHARE_B2B_WORD])
    cust = m["b2b"]["customers"]
    assert [r[:3] for r in got[at + 1:at + 1 + len(cust)]] == [[c["name"], c["count"], float(c["excl"])] for c in cust]
    assert got[at + 1 + len(cust)] == [rv.TOTAL_B2B_WORD, m["b2b"]["net"]["count"], float(m["b2b"]["net"]["excl"])]
    share = next(r for r in got if r[0] == rv.CREDITS_SHARE_WORD)
    assert Decimal(str(share[1])) * 100 == st["credits_share"]
    at = got.index([rv.CREDITS_TITLE, rv.DOCS_WORD, rv.COLUMNS["incl"]])
    for k, r in zip(rv.MARKS, got[at + 1:at + 5]):
        x = m["credits"][k]
        assert r == [rv.MARK_WORDS[k], x["count"]] + ([float(x["incl"])] if x["count"] else []), (k, r)


# ---- 1b. her part א, the profit and loss by account (slice 2, 09.12; app/desk/revenue_pl.py) --------------------------------
PL_HEAD = [rpl.TITLE, rpl.KEY_WORD, rv.SUM_WORD, rv.SHARE_WORD]


def rows_of(ws) -> list:
    got = [[c for c in r if c is not None] for r in values(ws)]
    return [r for r in got if r]


def test_her_part_a_comes_first_with_the_reports_own_lines_and_her_bold():
    m = report(pl=pl_snapshot())["by_month"]["2026-10"]
    ws = book("2026-10", pl=pl_snapshot()).worksheets[0]
    got = rows_of(ws)
    assert got[1] == [rx.SOURCE_PL_LINE % rpl.TITLE] and got[2] == PL_HEAD
    want = [[x["label"]] + ([x["key"]] if x["key"] else []) + [float(x["net"])] +
            ([float(Decimal(x["share"]) / 100)] if x["share"] is not None else []) for x in m["pl"]["lines"]]
    assert got[3:3 + len(want)] == want
    assert got[3 + len(want):5 + len(want)] == [[m["pl"]["read_said"] + "."], [m["pl"]["notes_said"][0] + "."]]
    assert got[5 + len(want)][0] == rv.SPLIT_TITLE                     # then her part ב, as before
    keys = [c for row in ws.iter_rows() for c in row if c.column == 2 and c.value in ("70001", "71001")]
    assert keys and all(c.data_type == "s" for c in keys)              # an account's key is a text, as every key
    bold = {r[0].value: bool(r[0].font.bold) for r in ws.iter_rows() if r[0].value}
    for x in m["pl"]["lines"]:
        assert bold[x["label"]] == (x["kind"] in ("code", "total", "gap")), x["label"]


@pytest.mark.parametrize("month,pl,said", [("2026-09", True, rpl.MONTH_SAID["not_read"]),
                                           ("2026-10", False, rpl.STATE_SAID["missing"])])
def test_a_month_not_read_and_a_list_not_set_are_said_under_her_header_never_a_zero(month, pl, said):
    got = rows_of(book(month, pl=pl_snapshot() if pl else None).worksheets[0])
    at = got.index(PL_HEAD)
    assert got[at + 1] == [said] and got[at + 2][0] == rv.SPLIT_TITLE


def test_details_say_what_the_profit_and_loss_is_and_when_it_was_read():
    info = {r[0]: r[1] for r in values(book("2026-10", pl=pl_snapshot())[INFO_TITLE])}
    assert info[rpl.TITLE] == rpl.ABOUT and info[rpl.GAP_WORD] == rpl.GAP_ABOUT
    assert info[rx.PL_READ_AT] == "09/11/2026 01:00"                   # 23:00 UTC is the next day in Israel
    assert "רווח והפסד לפי חשבון" not in rx.NOT_HERE_SAID and "עלות השכר" in rx.NOT_HERE_SAID
    assert rx.PL_READ_AT not in {r[0] for r in values(book("2026-09", pl=pl_snapshot())[INFO_TITLE])}


def test_review_every_line_of_part_a_in_the_file_is_picked_from_the_part_never_added():
    """F5a: re-summing a code's total, the month's total and the gap from the account lines passed every test - the
    fixture's lines tie. Each line's amount and share a sentinel no sum of the others makes: written as it is."""
    rep = report(pl=pl_snapshot())
    lines_ = rep["by_month"]["2026-10"]["pl"]["lines"]
    for i, x in enumerate(lines_):
        x["net"] = Decimal("%d.%02d" % (700000 + 1013 * i, (37 * i) % 100))
        x["share"] = None if x["share"] is None else Decimal("1%d.%d" % (i, i))
    wb = openpyxl.load_workbook(io.BytesIO(rx.revenue_workbook(rep, "2026-10", {"taken_at": "09/11/2026 22:00:00"})))
    got = rows_of(wb.worksheets[0])
    at = got.index(PL_HEAD) + 1
    for x, row in zip(lines_, got[at:at + len(lines_)]):
        cells = row[2:] if x["key"] else row[1:]
        assert d(cells[0]) == x["net"], x["label"]
        assert (len(cells) == 1) if x["share"] is None else (Decimal(str(cells[1])) * 100).quantize(Decimal("0.1")) == x["share"]


def test_review_the_file_says_when_part_a_was_read_and_a_month_read_before_it_ended_in_bold():
    """F2 in the file: under the lines, the time each month was read, and a month read before it ended said in bold."""
    for month, partial in (("2026-10", False), ("2026-11", True)):
        m = report(pl=pl_snapshot())["by_month"][month]["pl"]
        ws = book(month, pl=pl_snapshot()).worksheets[0]
        got = rows_of(ws)
        at = got.index(PL_HEAD) + 1 + len(m["lines"])
        said = [m["read_said"] + "."] + ([m["partial_said"] + "."] if partial else []) + [n + "." for n in m["notes_said"]]
        assert got[at:at + len(said)] == [[x] for x in said] and got[at + len(said)][0] == rv.SPLIT_TITLE, month
        cell = next((c for r in ws.iter_rows() for c in r if c.value == rpl.PARTIAL_SAID + "."), None)
        assert (cell is not None and cell.font.bold) if partial else cell is None, month


def test_review_the_files_head_says_part_a_is_the_ledgers_by_the_rows_date():
    """The file's head said "by the document's date" over a part that is the ledger's, by the row's date."""
    with_pl, without = book("2026-10", pl=pl_snapshot()), book("2026-10")   # without: the list not set, no line read
    assert rows_of(with_pl.worksheets[0])[1] == [rx.SOURCE_PL_LINE % rpl.TITLE]
    assert rows_of(without.worksheets[0])[1] == [rx.SOURCE_LINE]
    assert rows_of(book("2026-09", pl=pl_snapshot()).worksheets[0])[1] == [rx.SOURCE_LINE]   # a month not read
    info = {r[0]: r[1] for r in values(with_pl[INFO_TITLE])}
    assert info["הקובץ"] == rx.FILE_PL_SAID % ("אוקטובר 2026", rpl.TITLE) and "לפי תאריך השורה" in info["הקובץ"]
    assert {r[0]: r[1] for r in values(without[INFO_TITLE])}["הקובץ"] == rx.FILE_SAID % "אוקטובר 2026"


def test_the_summary_sheet_writes_numbers_never_formulas_with_her_formats():
    ws = book().worksheets[0]
    kinds = {}
    for row in ws.iter_rows():
        for c in row:
            if c.value is None:
                continue
            assert not (isinstance(c.value, str) and c.value.startswith("=")), c.coordinate
            if isinstance(c.value, (int, float)):
                kinds.setdefault(c.number_format, 0)
                kinds[c.number_format] += 1
    assert set(kinds) == {"0", MONEY_FMT, "0.0%"}
    heads = [c for row in ws.iter_rows() for c in row if c.value == rv.SPLIT_TITLE]
    assert heads and heads[0].font.bold and heads[0].fill.fgColor.rgb == HEADER_FILL.fgColor.rgb


def test_her_six_columns_come_first_on_each_sheet_of_documents_and_each_holds_its_lines_documents():
    rep = report()
    m = rep["by_month"]["2026-11"]
    wb = book()
    for line, title in rx.DOC_SHEETS:
        ws = wb[title]
        heads = [c.value for c in ws[1]]
        assert heads[:6] == HER_COLUMNS, (title, heads)
        assert ws.freeze_panes == "A2" and ws.auto_filter.ref.startswith("A1:")
        mine = [e for e in m["documents"] if e["line"] == line]
        body = [r for r in values(ws)[1:len(mine) + 1]]
        assert [r[0] for r in body] == [e["number"] for e in mine]
        assert all(isinstance(r[1], datetime) for r in body)
        assert [r[4] for r in body] == [rv.CUSTOMER_TYPE[e["side"]] for e in mine]
        # each sheet's amounts are the summary's lines of its kind, every side together
        assert sum((d(r[5]) for r in body), Decimal(0)) == sum((rep["by_month"]["2026-11"][s][line]["incl"]
                                                               for s in ("students", "b2b", "unclear")), Decimal(0))
        # under the rows, the total that follows the filter
        under = values(ws)[len(mine) + 2]
        assert under[1] == TOTAL_UNDER and str(under[5]).startswith("=SUBTOTAL(109,F2:F")
        if line == "credits":
            assert heads[8:11] == [rv.COLUMNS["doc_type"], rv.COLUMNS["mark"], rv.COLUMNS["why"]]
            assert [(r[9], r[10]) for r in body] == [(rv.MARK_WORDS[e["mark"]], e["said"]) for e in mine]
            assert {r[8] for r in body} <= {rv.CREDIT_TYPE_WORD, "חשבונית מס", "חשבונית מס/קבלה"}


def test_a_month_with_no_documents_is_its_sheets_heads_and_zero_lines():
    wb = book("2026-09")
    for _line, title in rx.DOC_SHEETS:
        assert [c.value for c in wb[title][1]][:6] == HER_COLUMNS and wb[title].max_row <= 3


# ---- 2. the texts --------------------------------------------------------------------------------------------------------
def test_every_text_is_written_as_text_and_a_masked_key_is_empty():
    from app.books.clean import clean

    bad = '=HYPERLINK("http://x","a")'
    # the card's key as the copy holds it: its cleaning masks an ID number's nine digits as "#" (app/books/clean.py)
    masked = clean("123456789")[0]
    assert masked == "#"
    docs = issued_docs() + [doc(62700, card="20031", name=bad), doc(62701, card=masked, name="00123")]
    wb = book(docs=docs)
    ws = wb["חשבוניות מס קבלה"]
    rows = {r[0].value: r for r in ws.iter_rows(min_row=2) if r[0].value in ("62700", "62701")}
    assert rows["62700"][3].value == bad and rows["62700"][3].data_type == "s"
    assert rows["62700"][2].value == "20031" and rows["62700"][2].data_type == "s"
    assert rows["62701"][3].value == "00123" and rows["62701"][3].data_type == "s"
    # a masked key names no card: its cell is empty, never "#"
    assert rows["62701"][2].value is None
    assert not [c.coordinate for s in wb.worksheets for r in s.iter_rows() for c in r
                if isinstance(c.value, str) and ("123456789" in c.value or c.value == "#")]


def test_a_note_says_why_a_side_is_not_clear_a_document_not_found_and_a_missing_total():
    docs = issued_docs() + [doc(62702, missing=True), doc(62703, total=None)]
    wb = book(docs=docs)
    heads = [c.value for c in wb["חשבוניות מס קבלה"][1]]
    rows = {r[0]: r for r in values(wb["חשבוניות מס קבלה"])[1:] if r[0]}
    note = heads.index(rx.NOTE_WORD)
    assert rows["62702"][note] == rv.MISSING_SAID and rows["62703"][note] == rv.NO_TOTAL_SAID
    unclear = next(r for r in values(wb["חשבוניות מס"])[1:] if r[4] == rv.CUSTOMER_TYPE["unclear"])
    assert unclear[note] and unclear[note] != rv.MISSING_SAID
    info = {r[0]: r[1] for r in values(wb[INFO_TITLE])}
    assert any(r[0] == "לתשומת לב" and "לא נמצא בחשבשבת" in r[1] for r in values(wb[INFO_TITLE]))
    assert info[rv.SPLIT_TITLE] == rv.SPLIT_ABOUT and info[rv.CREDITS_TITLE] == rv.MARKS_ABOUT


def test_details_say_the_copy_the_reading_the_counts_and_what_the_file_is_not():
    about = {"taken_at": "09/11/2026 22:00:00", "screen_taken_at": "09/11/2026 21:00:00", "books_other": True,
             "books_lines": [("לפי הספרים", "נכון ל-09/11/2026 10:00")]}
    info = values(book(about=about)[INFO_TITLE])
    keys = [r[0] for r in info]
    assert keys[:2] == ["לתשומת לב", "לתשומת לב"]
    assert info[0][1] == rx.OTHER_READING_SAID % ("09/11/2026 22:00:00", "09/11/2026 21:00:00")
    assert info[1][1] == BOOKS_OTHER_SAID
    got = {r[0]: r[1] for r in info}
    assert got["חודש"] == "נובמבר 2026" and got["לפי הספרים"] == "נכון ל-09/11/2026 10:00"
    assert got["נקרא ממאנדיי"] == "09/11/2026 22:00:00" and got["לא בקובץ"] == rx.NOT_HERE_SAID
    m = report()["by_month"]["2026-11"]
    assert got[rv.DOCS_WORD] == m["count"] == sum(got[t] for _l, t in rx.DOC_SHEETS)


def test_the_files_words_keep_the_house_style():
    from tests.test_desk_summary import RETIRED

    texts = [rx.FILE_SAID, rx.SOURCE_LINE, rx.NOT_HERE_SAID, rx.OTHER_READING_SAID, rx.REPORT_WORD, rx.NOTE_WORD,
             rx.COMPANY_WORD, rx.PL_READ_AT] + [t for _l, t in rx.DOC_SHEETS]
    # slice 2's words (app/desk/revenue_pl.py), on the screen and in the file alike
    texts += [rpl.TITLE, rpl.KEY_WORD, rpl.CODE_TOTAL_WORD, rpl.ALONE_WORD, rpl.MONTH_TOTAL_WORD, rpl.DOCS_LINE_WORD,
              rpl.GAP_WORD, rpl.NOT_READ_WORD, rpl.ABOUT, rpl.GAP_ABOUT, *rpl.STATE_SAID.values(),
              *rpl.MONTH_SAID.values(), *rpl.CLOSING_SAID]
    assert not [t for t in texts if "—" in t or "→" in t or "->" in t]
    assert not [(r, t) for t in texts for r in RETIRED if r in t]
    assert rx.revenue_file_names("נובמבר 2026", "2026-11", date(2026, 12, 8)) == \
        ("דוח-הכנסות_נובמבר-2026_08.12.2026.xlsx", "finance-revenue-2026-11-2026-12-08.xlsx")


# ---- 3. through the routes -------------------------------------------------------------------------------------------------
def _auth(user: int) -> dict:
    return {"Authorization": "Bearer " + session_token(user)}


def _link(booked, user: int = 1, **body):  # noqa: F811
    taken = booked.get(1).json()["taken_at"]
    return booked.client.post("/api/desk/export-link", headers=_auth(user),
                              json={"tab": "summary_revenue", "taken": taken, **body})


def test_through_the_routes_a_member_of_both_boards_gets_the_months_file(booked):  # noqa: F811
    rep = booked.get(1).json()["view"]["summary"]["month_report"]
    assert rep["state"] == "ok" and rep["by_month"]["2026-11"]["count"] == 5
    r = _link(booked, period="2026-11")
    assert r.status_code == 200, r.text
    f = booked.client.get(r.json()["url"])
    assert f.status_code == 200 and 'filename="finance-revenue-2026-11-' in f.headers["content-disposition"]
    wb = openpyxl.load_workbook(io.BytesIO(f.content))
    assert wb.sheetnames == ["הכנסות נובמבר 2026", "חשבוניות מס קבלה", "חשבוניות מס", "זיכויים", INFO_TITLE]
    assert sorted(r[0].value for name in ("חשבוניות מס קבלה", "חשבוניות מס") for r in wb[name].iter_rows(min_row=2)
                  if r[0].value and r[0].value[0].isdigit()) == ["50500", "50501", "50502", "62502", "62503"]
    info = {r[0].value: r[1].value for r in wb[INFO_TITLE].iter_rows()}
    assert info["לפי הספרים"].startswith("נכון ל-25/11/2026 10:00")


@pytest.mark.parametrize("user", [2, 3])
def test_through_the_routes_a_member_of_one_board_is_refused_the_file(booked, user):  # noqa: F811
    r = _link(booked, user, period="2026-11")
    assert r.status_code == 403 and r.json()["error"] == "not_a_board_member"


@pytest.mark.parametrize("body", [{"period": "2026-13"}, {"period": ""}, {"period": "2026-11+2026-12"},
                                  {"period": "2026-11", "state": "tasks"}, {"period": "2026-11", "q": "דנה"},
                                  {"period": "2026-11", "customer": "701"}])
def test_through_the_routes_the_file_takes_a_month_and_nothing_else(booked, body):  # noqa: F811
    r = _link(booked, **body)
    assert r.status_code == 400 and r.json()["error"] == "bad_filter", body


def test_through_the_routes_a_month_outside_the_report_is_no_file(booked):  # noqa: F811
    r = _link(booked, period="2025-06")
    assert r.status_code == 200
    f = booked.client.get(r.json()["url"])
    assert f.status_code == 400 and f.json()["error"] == "bad_filter"


def test_through_the_routes_the_file_asks_both_boards_again_and_the_totals_and_the_table_refuse_it(booked, monkeypatch):  # noqa: F811
    url = _link(booked, period="2026-11").json()["url"]
    st = booked.client.app.state.desk
    real = st.members.member
    monkeypatch.setattr(st.members, "member", lambda u, board: False if board == dr_b2b() else real(u, board))
    f = booked.client.get(url)
    assert f.status_code == 403 and f.json()["error"] == "not_a_board_member"
    monkeypatch.setattr(st.members, "member", lambda u, board: None if board == dr_b2b() else real(u, board))
    assert booked.client.get(url).status_code == 503
    t = booked.client.get("/api/desk/totals?tab=summary_revenue&period=2026-11", headers=_auth(1))
    assert t.status_code == 400 and t.json()["error"] == "unknown_tab"
    j = booked.client.post("/api/desk/export.json", headers=_auth(1), json={"tab": "summary_revenue", "period": "2026-11"})
    assert j.status_code == 400 and j.json()["error"] == "unknown_tab"


def dr_b2b() -> str:
    from app.desk.reading import B2B_CHARGE

    return B2B_CHARGE
