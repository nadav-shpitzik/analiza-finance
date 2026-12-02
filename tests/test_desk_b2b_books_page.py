"""The companies' months in two sides on the page (Nadav 02.12; app/desk/b2b_books.py, frontend/finance.js its block "the
companies' months in two sides"): drawn from the server's own answer - the view, the books' part computed by
app/desk/books.py on a synthetic copy, laid by `merge`, cut by `visible_part`, sent as `json_safe` writes it. FR-D2's
proposal under its charge, in the months view and in the charge's details, written as the person by D4's batch of one row:
the row read live (what it writes, and what the proposal rests on), one confirmation, the number checked as cited by no
other charge, one write of exactly the number - into "אסמכתת חשבונית" of B2B Charge, nothing else. Fixtures are synthetic:
invented names, no ID number."""
from __future__ import annotations

import html as h
import json
import re

import pytest

from app.desk import books as db
from app.desk import view as fd
from app.desk.reading import B2, B2B_CHARGE
from app.desk.view import json_safe
from tests.desk_fixtures import TODAY, acct, b2, reading_of, snap
from tests.test_desk_books import copy
from tests.test_desk_b2b_books import inv1
from tests.test_desk_page import NODE, drive

pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")

ACCOUNTS = [dict(acct("A1"), name="חברה א", **{fd.AC["hash_key"]: "30001"})]
NUMBER_COL, BILLING_COL, AMOUNT_COL = B2["invoice"], B2["billing"], B2["amount"]
TAKEN, LATER = "2026-11-26T10:00:01+00:00", "2026-11-26T10:00:09+00:00"
WRITES = {"permissions": {"approvedScopes": ["boards:read", "boards:write"]}}


def charge(id_, invoice="", amount="10000", due="2026-11-05", name="חיוב"):
    r = b2(id_, billing="6", payment="2", amount=amount, due=due, invoice=invoice)
    r["name"] = name
    return r


ROWS = [charge(1, name="קורס בדוי A584"), charge(2, invoice="50600", name="קורס בדוי A583")]
DOCS = [inv1(50600, day="2026-11-02", codes=["A583"]), inv1(50701, day="2026-11-04", codes=["A584"]),
        inv1(50702, excl="2500", day="2026-11-06")]


def served(rows=ROWS, docs=DOCS, b2c=True, b2b=True) -> dict:
    reading = reading_of(snap([], list(rows), accounts=ACCOUNTS))
    view = fd.build_view(reading, TODAY)
    part = db.compute(reading, view, copy(list(docs)), {"30001": ["חברה א"]})
    part.update(state="ok", reasons=[], as_of="2026-11-09T08:00:00+00:00", key="k-1")
    return json_safe(fd.visible_part(db.merge(view, part), b2c, b2b))


def body(view: dict, taken: str = TAKEN) -> dict:
    return {"view": view, "taken_at": taken, "age_seconds": 0, "refreshing": False, "stale": False, "last_attempt": None}


def months_html(view: dict) -> str:
    got = drive(body(view), [{"show": {"tab": "b2b", "query": "", "b2": {"state": "tasks", "view": "invoices", "customer": "",
                                                                          "months": {"2026-11": True}}}}])
    return got["steps"][0]["html"]


def text_of(x: str) -> str:
    return re.sub(r"\s+", " ", h.unescape(re.sub(r"<[^>]+>", " ", x)).replace("‎", "").replace("‏", "")).strip()


def monday_of(**cells) -> dict:
    """B2B Charge as the person reads it now: each charge's number, "מצב חיוב" and amount as the desk read them."""
    board = {r["id"]: {"__name": r["name"], NUMBER_COL: r[NUMBER_COL],
                       BILLING_COL: {"text": r[BILLING_COL], "index": int(r[BILLING_COL + "#"]), "label": r[BILLING_COL]},
                       AMOUNT_COL: r[AMOUNT_COL]} for r in ROWS}
    for rid, c in cells.items():
        board[rid].update(c)
    return {"boards": {B2B_CHARGE: board}}


def run(steps, monday=None, refreshed=None) -> dict:
    v = served()
    return drive(steps=steps, monday=monday or monday_of(), context=WRITES,
                 answers={"GET /api/desk": [{"body": body(v)}], "POST /api/desk/refresh": [{"body": body(refreshed or v, LATER)}]})


def writes_of(got: dict) -> list:
    return [(s["variables"]["b"], s["variables"]["i"], json.loads(s["variables"]["v"])) for s in got["sent"]
            if s["kind"] == "mutation"]


INVOICES = {"tab": "b2b", "query": "", "b2": {"state": "tasks", "view": "invoices", "customer": "", "months": {"2026-11": True}}}


def test_the_month_says_monday_beside_the_books_and_the_charge_billed_with_no_number_with_its_proposal():
    html = months_html(served())
    row = re.findall(r'<tr class="fin-rowbtn[^"]*"[^>]*data-b2month="2026-11"[^>]*>(.*?)</tr>', html)[0]
    assert [text_of(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row)][1:] == [
        "נובמבר 2026", "20,000 ₪ (2)", "22,500 ₪ (3)", "-", "2"]
    gaps = [text_of(g) for g in re.findall(r'<td colspan="5" class="fin-gap">(.*?)</td>', html)]
    assert gaps[0].startswith("חויב במאנדיי, ואין אסמכתת חשבונית קורס בדוי A584 · חברה א · 10,000 ₪ הצעה: חשבונית מס 50701 · "
                              "חברה א · 04.11.26 · 10,000 ₪ ללא מע\"מ רישום מחשבשבת לא להציע")
    assert gaps[1].startswith("חשבונית בחשבשבת שאף חיוב במאנדיי לא מפנה אליה חשבונית מס 50702")
    # the proposed invoice is said under its charge, never as an invoice no charge cites
    assert "50701" not in gaps[1] and len(gaps) == 2
    assert 'data-books-fill="b2:1" data-books-from="list"' in html and 'data-nag="books_b2b_ref_fill:1"' in html


def test_the_charges_details_carry_the_chip_its_sentence_and_the_action():
    got = drive(body(served()), [{"show": {"tab": "b2b", "query": "", "b2": {"state": "", "view": "list", "customer": "",
                                                                             "open": {"1": True}}}}])
    page = h.unescape(got["steps"][0]["html"])
    assert "בחשבשבת: 50701" in page
    assert ("בחשבשבת יש חשבונית מס 50701 מ-04.11.2026 על 10,000.00 ₪ ללא מע\"מ, בכרטיס של החברה, ששום שורה בלוחות החיובים לא "
            "מפנה אליה: היחידה בסכום הזה בתוך 45 יום ממועד דרישת התשלום, עם קוד המחזור A584. רישום מחשבשבת מעדכן את המספר "
            "באסמכתת חשבונית.") in page
    assert 'data-books-fill="b2:1" data-books-from="detail"' in got["steps"][0]["html"]


def test_from_the_months_view_one_confirmation_one_write_of_exactly_the_number():
    got = run([{"show": INVOICES}, {"click": [{"booksFill": "b2:1", "booksFrom": "list"}]}, {"click": [{"batchGo": "1"}]}])
    shown, plan, done = got["steps"]
    assert plan["batch"]["phase"] == "confirm"
    assert plan["batch"]["items"] == [{"key": "b2:1", "verdict": "write", "why": "", "result": None}]
    page = h.unescape(plan["html"])
    assert '<li><b>קורס בדוי A584</b> · אסמכתת חשבונית: אין ערך כרגע, ייכתב "50701"</li>' in page
    # the box floats in this view, beside the proposal pressed
    assert page.index("<h2>חשבוניות לפי חודש</h2>") < page.index("fin-batch-plan fin-pop") < page.index("fin-sides-t")
    first, again, cited = [s for s in got["sent"] if s["kind"] == "query"]
    assert first["variables"] == {"i": ["1"], "c": [NUMBER_COL, BILLING_COL, AMOUNT_COL], "b": [B2B_CHARGE]}
    assert again["variables"] == first["variables"]
    assert cited["variables"] == {"b": B2B_CHARGE, "c": NUMBER_COL, "v": ["50701"]}
    assert writes_of(got) == [(B2B_CHARGE, "1", {NUMBER_COL: "50701"})]
    assert done["batch"]["phase"] == "done" and done["batch"]["items"][0]["result"] == "written"


def test_a_charge_changed_in_monday_since_the_reading_is_never_written():
    moved = {"text": "לאישור הנהלת חשבונות", "index": 0, "label": "לאישור הנהלת חשבונות"}
    for cells in ({NUMBER_COL: "50999"}, {BILLING_COL: moved}, {AMOUNT_COL: "9000"}):
        got = run([{"show": INVOICES}, {"click": [{"booksFill": "b2:1", "booksFrom": "list"}]}],
                  monday=monday_of(**{"1": cells}))
        plan = got["steps"][-1]
        assert plan["batch"]["items"][0]["verdict"] == "skip", cells
        assert writes_of(got) == []


def test_a_reader_of_student_charge_alone_is_told_nothing_of_the_companies_and_the_words_are_the_legends():
    v = served(b2b=False)
    assert v["b2b"] is None and "50701" not in json.dumps(v, ensure_ascii=False)
    # every gap's words are the legend's "פערים" (app/desk/view.py), and the chip's the legend's flags
    legend = " ".join(t for _term, t in fd.LEGEND["b2b"])
    for _k, _w, words in fd._GAPS_SAID:
        assert words in legend
    assert any(k == "books_b2b_ref_fill" for k, _c, _t in fd.LEGEND_FLAGS["b2b"])


def test_each_box_is_in_one_card_with_its_button_and_the_books_button_is_beside_its_sentence():
    """Nadav 02.12 ("עיצוב השדות שם יכול להיות טוב יותר"): a box between "סימון שולם" and "סימון שולם חלקית" read as
    either's. Each action with a box is a card of its own - its box, its button - and what the books propose is a box of
    its own: its sentence, "רישום מחשבשבת" and "לא להציע"."""
    got = drive(body(served()), [{"show": {"tab": "b2b", "query": "", "b2": {"state": "", "view": "list", "customer": "",
                                                                             "open": {"1": True}}}}])
    page = got["steps"][0]["html"]
    acts = page[page.index('<section class="fin-dx-block fin-acts"'):]
    acts = acts[:acts.index("</section>")]
    cards = re.findall(r'<div class="fin-act fin-act-card">(.*?)</button></div>', acts)
    assert len(cards) == 1 and 'data-act-input="b2:1:%s"' % B2["paid_so_far"] in cards[0] and "b2:1:b2b_partial" in cards[0]
    plain = acts[:acts.index("fin-act-card")]
    assert 'data-act="b2:1:b2b_paid"' in plain and "data-act-input" not in plain      # the button alone comes first
    books = acts[acts.index('<div class="fin-act-books">'):]
    assert books.index("fin-fill-said") < books.index('data-books-fill="b2:1"') and 'data-nag="books_b2b_ref_fill:1"' in books
