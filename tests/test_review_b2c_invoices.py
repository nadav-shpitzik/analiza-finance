"""A hostile review of the students' invoices by month (6db804b, and 340c312 after it: app/desk/invoices.py, its wiring in
app/desk/books.py and view.py, and frontend/finance.js's block "חשבוניות לפי חודש" serving the students' tab). Each test
below failed against the code as it stood when written; each names the rule it holds the feature to. Fixtures are
synthetic: invented names, no ID number."""
from __future__ import annotations

import json
import re
from decimal import Decimal

import pytest

from app.desk import view as fd
from tests.desk_fixtures import b2
from tests.test_desk_books import doc
from tests.test_desk_books_fill_page import (DATE_COL, NUMBER_COL, SC_BOARD, TASKS as FILL_TASKS, WROTE_ONE,
                                             after_view, monday_of, writes_of)
from tests.test_desk_books_fill_page import run as fill_run
from tests.test_desk_invoices import KEYS, laid, run
from tests.test_desk_invoices_page import DOCS, STUDENT_DOCS, served
from tests.test_desk_page import NODE, drive

needs_node = pytest.mark.skipif(NODE is None, reason="node is not installed")

INVOICES_HEAD = "<h2>חשבוניות לפי חודש</h2>"


# ---- 1. the gate, and 2. counting: a document a B2B Charge row cites is no student's --------------------------------------
def test_a_document_a_b2b_charge_row_cites_is_never_a_students_invoice_nor_sent_to_student_charge_alone():
    """`by_month` puts a document in the students' part by its card's side alone (FR-6's interim rule: an invoice-receipt
    and no proforma), never asking whether a charge row cites it - the desk's own `place_of` asks that first, and a number
    cited is a match (the rules' §5). So a company's invoice-receipt that a B2B Charge row cites, on a card no Account's
    "מפתח חשבשבת" names - and a company keyed by its ח.פ never can be named: the copy masks the key ("#"), and its side is
    judged by its name - is counted as an invoice to a student, and its number, its company's name and its amount are sent
    to a member of Student Charge alone. Before 6db804b that answer held neither (a cited document is in no list); the
    companies' tab does not count it either."""
    docs = [doc(62600, total="4000", day="2026-11-04", card="20001", name="דנה לוי"),
            doc(63500, total="23600", day="2026-11-10", doc_type=2, card="#", name="חברה-בכרטיס-חפ")]
    part, view, _r = run([], docs, [b2(1, invoice="63500")], keys=KEYS)
    assert part["places"][63500] == "cited"                  # the desk's own place: a B2B Charge row cites it
    merged = laid(part, view)
    nov = merged["b2c"]["books"]["invoices"]["months"][0]
    assert [e["number"] for e in nov["documents"]] == ["62600"], nov["documents"]
    assert (nov["count"], nov["total_incl"]) == (1, Decimal("4000"))
    text = json.dumps(fd.json_safe(fd.visible_part(merged, b2c=True, b2b=False)), ensure_ascii=False)
    assert "חברה-בכרטיס-חפ" not in text and "63500" not in text


# ---- 3. the page: the list's tiles under a view that is not the list ---------------------------------------------------
@needs_node
def test_on_the_students_invoices_view_no_tile_is_pressed_and_a_tile_pressed_shows_its_list():
    """The students' "חשבוניות לפי חודש" draws the list's tiles (`statesHtml`) under it, and `tile()` marks the tile of
    `state.sc.state` pressed ("לטיפול", aria-pressed="true") although no list is on the screen. Pressing a tile then sets
    the state of a list that stays hidden: the view does not change, only the pressed tile moves. The companies' tab, in
    the same block, does neither (`b2Tiles`: no tile is the current one outside the list, and a tile pressed sets the view
    back to "list" - its own invoices view goes to the tile's list)."""
    body = served(DOCS + STUDENT_DOCS)
    got = drive(body, [{"show": {"tab": "b2c", "query": "", "sc": {"state": "tasks", "period": "", "view": "invoices",
                                                                   "open": {}}}},
                       {"click": [{"bstate": "receipt_pending"}]}])
    shown, after = got["steps"][0]["html"], got["steps"][1]["html"]
    assert INVOICES_HEAD in shown
    pressed = re.findall(r'aria-pressed="true" data-bstate="([^"]*)"', shown)
    assert pressed == [], pressed                         # a tile pressed over a list that is not shown
    assert INVOICES_HEAD not in after, re.findall(r"<h2>(.*?)</h2>", after)   # the tile pressed shows nothing of its list


# ---- 3. the page: a write's report while the students' list is off the screen ----------------------------------------
@needs_node
def test_a_batch_that_lands_while_the_students_invoices_view_is_shown_is_said():
    """A batch's report is its box, drawn with the students' list; a flash says it "only while that list is not on the
    screen" (`batchShown`, QA 26.11 (1)). `batchShown` still knows only "לפי מחזור" as the students' tab without its list:
    in the new "חשבוניות לפי חודש" it answers that the list is shown. So "שמירה" pressed in the books' list, and the view
    switched while the write is on its way: the write lands in monday as the person, and nothing says so - no box (the
    view draws none) and no flash. The same steps in "לפי מחזור" flash it
    (tests/test_desk_books_fill_page.py, `where` "cohorts")."""
    got = fill_run([{"show": FILL_TASKS}, {"click": [{"booksFill": "sc:1", "booksFrom": "list"}]},
                    {"click": [{"batchGo": "1"}]}, {"show": {"sc": {"view": "invoices"}}}, {"unpark": "write"},
                    {"land": "POST /api/desk/refresh"}],
                   monday=dict(monday_of(), answers=[{}, {}, {}, {"park": "write"}]),
                   refreshed=after_view({"1": {NUMBER_COL: "62601", DATE_COL: "2026-11-12"}}), hold=True)
    done = got["steps"][-2]
    assert done["batch"]["phase"] == "done" and done["batch"]["items"][0]["result"] == "written"
    assert writes_of(got) == [(SC_BOARD, "1", {NUMBER_COL: "62601", DATE_COL: {"date": "2026-11-12"}})]
    assert INVOICES_HEAD in done["html"] and "fin-batch-done" not in done["html"]     # no box on the screen
    said = [t for t in got["toasts"] if t.startswith(WROTE_ONE)]
    assert said == [WROTE_ONE + ". התצוגה מתעדכנת."], got["toasts"]
