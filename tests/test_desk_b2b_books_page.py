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
from app.desk import usage
from app.desk import view as fd
from app.desk.reading import B2, B2B_CHARGE
from app.desk.view import json_safe
from tests.desk_fixtures import TODAY, acct, b2, reading_of, snap
from tests.test_desk_books import copy
from tests.test_desk_b2b_books import inv1
from tests.test_desk_page import NODE, PAGE, drive

pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")

ACCOUNTS = [dict(acct("A1"), name="חברה א", **{fd.AC["hash_key"]: "30001"})]
NUMBER_COL, BILLING_COL, AMOUNT_COL, DUE_COL = B2["invoice"], B2["billing"], B2["amount"], B2["due"]
TAKEN, LATER = "2026-11-26T10:00:01+00:00", "2026-11-26T10:00:09+00:00"
WRITES = {"permissions": {"approvedScopes": ["boards:read", "boards:write"]}}


def charge(id_, invoice="", amount="10000", due="2026-11-05", name="חיוב"):
    r = b2(id_, billing="6", payment="2", amount=amount, due=due, invoice=invoice)
    r["name"] = name
    return r


ROWS = [charge(1, name="קורס בדוי A784"), charge(2, invoice="50600", name="קורס בדוי A783")]
DOCS = [inv1(50600, day="2026-11-02", codes=["A783"]), inv1(50701, day="2026-11-04", codes=["A784"]),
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
    """B2B Charge as the person reads it now: each charge's number, "מועד דרישת תשלום" (FR-D4 writes it too, 03.12), "מצב
    חיוב" and amount as the desk read them."""
    board = {r["id"]: {"__name": r["name"], NUMBER_COL: r[NUMBER_COL], DUE_COL: r[DUE_COL],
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
    # Nadav 02.12 ("יש המון טקסט"): the month's difference, its gaps counted in two groups
    assert [text_of(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row)][1:] == [
        "נובמבר 2026", "20,000 ₪ (2)", "22,500 ₪ (3)", "-2,500 ₪", "-", "1 לרישום 1 לבדיקה"]
    gaps = [text_of(g) for g in re.findall(r'<td colspan="6" class="fin-gap">(.*?)</td>', html)]
    # the charge and the invoice the books hold for it, under "לרישום": no gap words on its line (the group says them), and
    # the invoice's card unsaid when it is the charge's company the line above names
    assert gaps[0] == "קורס בדוי A784 · חברה א · 10,000 ₪ חשבונית מס 50701 · 04.11.26 · 10,000 ₪ רישום מחשבשבת זו לא החשבונית"
    assert gaps[1].startswith("חשבונית בחשבשבת שאף חיוב במאנדיי לא מפנה אליה חשבונית מס 50702")
    # the proposed invoice is said under its charge, never as an invoice no charge cites
    assert "50701" not in gaps[1] and len(gaps) == 2
    assert 'data-books-fill="b2:1" data-books-from="list"' in html and 'data-nag="books_b2b_ref_fill:1"' in html


def test_the_charges_details_carry_the_chip_its_sentence_and_the_action():
    got = drive(body(served()), [{"show": {"tab": "b2b", "query": "", "b2": {"state": "", "view": "list", "customer": "",
                                                                             "open": {"1": True}}}}])
    page = h.unescape(got["steps"][0]["html"])
    assert "בחשבשבת: 50701" in page
    assert ("בחשבשבת יש חשבונית מס 50701 מ-04.11.2026 על 10,000.00\u00a0₪ ללא מע\"מ, בכרטיס של החברה, ששום שורה בלוחות החיובים לא "
            "מפנה אליה: היחידה בסכום הזה בתוך 45 יום ממועד דרישת התשלום, עם קוד המחזור A784. רישום מחשבשבת מעדכן את המספר "
            "באסמכתת חשבונית.") in page
    assert 'data-books-fill="b2:1" data-books-from="detail"' in got["steps"][0]["html"]


def test_from_the_months_view_one_confirmation_one_write_of_exactly_the_number():
    got = run([{"show": INVOICES}, {"click": [{"booksFill": "b2:1", "booksFrom": "list"}]}, {"click": [{"batchGo": "1"}]}])
    shown, plan, done = got["steps"]
    assert plan["batch"]["phase"] == "confirm"
    assert plan["batch"]["items"] == [{"key": "b2:1", "verdict": "write", "why": "", "result": None}]
    page = h.unescape(plan["html"])
    assert '<li><b>קורס בדוי A784</b> · אסמכתת חשבונית: אין ערך כרגע, ייכתב "50701"</li>' in page
    # the box floats in this view, beside the proposal pressed
    assert page.index("<h2>חשבוניות לפי חודש</h2>") < page.index("fin-batch-plan fin-pop") < page.index("fin-sides-t")
    first, again, cited = [s for s in got["sent"] if s["kind"] == "query"]
    assert first["variables"] == {"i": ["1"], "c": [NUMBER_COL, DUE_COL, BILLING_COL, AMOUNT_COL], "b": [B2B_CHARGE]}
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
    its own: its sentence, "רישום מחשבשבת" and "זו לא החשבונית"."""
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


# ---- the hostile review of 02.12, the page: each finding with its test ----------------------------------------------------
from app.desk import dismissals as dz  # noqa: E402
from tests.desk_fixtures import TODAY as _TODAY  # noqa: E402,F401

OPEN5 = {"tab": "b2b", "query": "", "b2": {"state": "", "view": "list", "customer": "", "open": {"5": True}}}


def notbilled(id_, name="קורס בדוי", invoice="", billing="1"):
    r = b2(id_, billing=billing, payment="2", amount="10000", due="2026-11-05", invoice=invoice)
    r["name"] = name
    return r


def board_of(number="", other=""):
    lab = dict(fd.BILLING)
    return {"boards": {B2B_CHARGE: {"5": {"__name": "קורס בדוי", NUMBER_COL: number, AMOUNT_COL: "10000", DUE_COL: "2026-11-05",
                                          BILLING_COL: {"text": lab["1"], "index": 1, "label": lab["1"]}},
                                    "6": {"__name": "חיוב אחר", NUMBER_COL: other, AMOUNT_COL: "10000",
                                          BILLING_COL: {"text": lab["6"], "index": 6, "label": lab["6"]}}}},
            "labels": {B2B_CHARGE: {BILLING_COL: lab}}}


def mutations(got):
    return [(s["variables"]["i"], json.loads(s["variables"]["v"])) for s in got["sent"] if s["kind"] == "mutation"]


def test_review_1_billed_never_writes_the_books_number_a_newer_reading_withdrew_or_another_charge_cites():
    v = served(rows=[notbilled(5)], docs=[inv1(50801, day="2026-11-04")])
    assert next(r for r in v["b2b"]["rows"] if r["id"] == "5")["bill_offer"]["number"] == "50801"
    v2 = served(rows=[notbilled(5), notbilled(6, name="חיוב אחר", invoice="50801", billing="6")],
                docs=[inv1(50801, day="2026-11-04")])
    # a newer reading while the confirmation is open: it closes, says why, and nothing is written
    got = drive(steps=[{"show": OPEN5}, {"click": [{"act": "b2:5:billed"}]}, {"click": [{"refresh": "1"}]},
                       {"click": [{"actGo": "1"}]}], monday=board_of(), context=WRITES,
                answers={"GET /api/desk": [{"body": body(v)}], "POST /api/desk/refresh": [{"body": body(v2, LATER)}]})
    assert got["steps"][1]["phase"] == "confirm" and got["steps"][2]["phase"] == "invalid"
    assert "כבר אין הצעה מחשבשבת" in h.unescape(got["steps"][2]["html"]) and mutations(got) == []
    # no newer reading, but another charge cites it in monday now: the check right before the write stops it
    got = drive(steps=[{"show": OPEN5}, {"click": [{"act": "b2:5:billed"}]}, {"click": [{"actGo": "1"}]}],
                monday=board_of(other="50801"), context=WRITES, answers={"GET /api/desk": [{"body": body(v)}]})
    assert mutations(got) == [] and got["steps"][-1]["phase"] == "invalid"
    assert 'כבר יש "50801" באסמכתת חשבונית של שורה אחרת במאנדיי' in h.unescape(got["steps"][-1]["html"])
    # neither: written with the status, as before
    got = drive(steps=[{"show": OPEN5}, {"click": [{"act": "b2:5:billed"}]}, {"click": [{"actGo": "1"}]}],
                monday=board_of(), context=WRITES, answers={"GET /api/desk": [{"body": body(v)}]})
    assert mutations(got) == [("5", {BILLING_COL: {"index": 6}, NUMBER_COL: "50801"})]


def test_review_3_the_books_number_never_overwrites_a_reference_typed_in_monday_since():
    v = served(rows=[notbilled(5)], docs=[inv1(50801, day="2026-11-04")])
    got = drive(steps=[{"show": OPEN5}, {"click": [{"act": "b2:5:billed"}]}, {"click": [{"actGo": "1"}]}],
                monday=board_of(number="49999"), context=WRITES, answers={"GET /api/desk": [{"body": body(v)}]})
    assert mutations(got) == [("5", {BILLING_COL: {"index": 6}})]


def test_review_2_a_member_of_b2b_charge_alone_writes_a_proposal_without_an_error():
    v = served(b2c=False)
    got = run_view(v, [{"show": INVOICES}, {"click": [{"booksFill": "b2:1", "booksFrom": "list"}]}])
    assert got["steps"][-1]["batch"]["phase"] == "confirm" and not got.get("errors")


def run_view(v, steps, monday=None):
    return drive(steps=steps, monday=monday or monday_of(), context=WRITES, answers={"GET /api/desk": [{"body": body(v)}]})


def test_review_4_the_search_counts_invoices_and_charges_apart():
    def head(q):
        got = drive(body(served()), [{"show": dict(INVOICES, query=q)}])
        return text_of(re.search(r'<h2>חשבוניות לפי חודש</h2><div class="fin-subtle">(.*?)</div>', got["steps"][0]["html"]).group(1))
    assert head("50701").startswith("חשבונית אחת וחיוב אחד מתאימים לחיפוש")
    assert head("חברה א").startswith("3 חשבוניות וחיוב אחד מתאימים לחיפוש")
    assert head("50702").startswith("חשבונית אחת מתאימה לחיפוש")


def test_review_5_a_hidden_proposal_is_listed_once_where_proposals_are():
    reading = reading_of(snap([], list(ROWS), accounts=ACCOUNTS))
    view = fd.build_view(reading, TODAY)
    part = db.compute(reading, view, copy(list(DOCS)), {"30001": ["חברה א"]})
    live = [{"id": 1, "kind": "books_b2b_ref_fill", "subject": "1", "evidence": part["b2b_fills"]["1"]["mark"]["evidence"],
             "by": 7, "at": "2026-11-26T10:00:00+00:00"}]
    part = dict(dz.hide(part, live), state="ok", reasons=[], as_of="2026-11-26T10:00:00+00:00", key="k-1")
    v = json_safe(fd.visible_part(db.merge(view, part), True, True))
    got = drive(body(v), [{"show": {"tab": "b2b", "query": "", "b2": {"state": "tasks", "view": "list", "customer": ""}}}])
    assert len(re.findall(r'data-nag-list="[^"]+"[^>]*>הוסתרו כלא פער \(1\)', got["steps"][0]["html"])) == 1


def test_review_6_a_charge_with_no_month_and_no_amount_is_said():
    rows = list(ROWS) + [charge(3, amount="", due="", name="חיוב בלי סכום ובלי חודש")]
    got = drive(body(served(rows=rows)), [{"show": INVOICES}])
    assert "חיוב בלי סכום ובלי חודש" in h.unescape(got["steps"][0]["html"])


def test_review_8_a_confirmation_stays_on_the_screen_when_a_newer_reading_has_no_months_in_two_sides():
    import copy as cp
    v = served()
    v2 = cp.deepcopy(v)
    v2["b2b"]["books"]["invoices"]["sides_error"] = "ValueError"
    for m in v2["b2b"]["books"]["invoices"]["months"]:
        m.pop("sides", None)
    got = drive(steps=[{"show": INVOICES}, {"click": [{"booksFill": "b2:1", "booksFrom": "list"}]}, {"click": [{"refresh": "1"}]}],
                monday=monday_of(), context=WRITES,
                answers={"GET /api/desk": [{"body": body(v)}], "POST /api/desk/refresh": [{"body": body(v2, LATER)}]})
    last = got["steps"][-1]
    assert last["batch"]["phase"] == "confirm" and "fin-batch-plan fin-pop" in last["html"]


def test_review_7_the_proposals_line_says_saved_only_once_its_number_was_written():
    pay_col = B2["payment"]
    board = monday_of(**{"1": {pay_col: {"text": fd.B2B_PAY["2"], "index": 2, "label": fd.B2B_PAY["2"]}}})
    board["labels"] = {B2B_CHARGE: {pay_col: dict(fd.B2B_PAY)}}
    got = drive(steps=[{"show": {"tab": "b2b", "query": "", "b2": {"state": "", "view": "list", "customer": "", "open": {"1": True}}}},
                       {"click": [{"act": "b2:1:b2b_paid"}]}, {"click": [{"actGo": "1"}]}, {"show": INVOICES}],
                monday=board, context=WRITES, answers={"GET /api/desk": [{"body": body(served())}]})
    line = re.findall(r'<div class="fin-fill" data-books-at="b2:1">(.*?)</div>', got["steps"][-1]["html"])
    assert mutations(got) == [("1", {pay_col: {"index": 1}})] and line and "נשמר, מתעדכן" not in line[0]


# ---- Nadav 02.12: "יש המון טקסט, וזה מרגיש לא טבעי"; "לא להוסיף הסברים שפתוחים כל הזמן" ---------------------------------
TWO_ROWS = [charge(1, name="קורס בדוי A784"), charge(3, amount="5000", name="קורס בדוי A785"),
            charge(2, invoice="50600", name="קורס בדוי A783")]
TWO_DOCS = DOCS + [inv1(50703, excl="5000", day="2026-11-07", codes=["A785"])]


def groups_of(html: str) -> list:
    """Each line under the month opened, in its order: a group's word, or a gap (its class, its text)."""
    out = []
    for cls, title, cells in re.findall(r'<tr class="fin-subrow (fin-gapgroup|fin-gaprow[^"]*)"( title="[^"]*")?>(.*?)</tr>', html):
        out.append(("group" if cls == "fin-gapgroup" else cls.strip(), text_of(cells)))
    return out


def test_the_gaps_are_in_two_groups_under_one_word_each_what_a_press_writes_first():
    html = months_html(served())
    got = groups_of(html)
    assert [x[0] for x in got] == ["group", "fin-gaprow fin-gaprow-fill", "group", "fin-gaprow"]
    assert got[0][1] == "לרישום" and got[2][1] == "לבדיקה"
    # the words of a gap under "לרישום" are its line's hover, never on the screen
    fill_row = re.findall(r'<tr class="fin-subrow fin-gaprow fin-gaprow-fill"([^>]*)>(.*?)</tr>', html)[0]
    assert 'title="חויב במאנדיי, ואין אסמכתת חשבונית"' in fill_row[0] and "fin-gap-words" not in fill_row[1]
    # every other gap keeps its words, in red as before
    assert html.count('<span class="fin-gap-words">') == 1
    # the server counts both groups (b2b_books.gap_split), the month's difference too (b2b_books.difference)
    sides = served()["b2b"]["books"]["invoices"]["months"][0]["sides"]
    assert (sides["gap_count"], sides["fill_count"], sides["check_count"], sides["difference"]) == (2, 1, 1, "-2500")
    totals = served()["b2b"]["books"]["invoices"]["totals"]["sides"]
    assert (totals["gap_count"], totals["fill_count"], totals["check_count"], totals["difference"]) == (2, 1, 1, "-2500")


def test_one_press_writes_the_months_proposals_each_checked_beside_the_months_button():
    v = served(rows=TWO_ROWS, docs=TWO_DOCS)
    board = {r["id"]: {"__name": r["name"], NUMBER_COL: r[NUMBER_COL], DUE_COL: r[DUE_COL],
                       BILLING_COL: {"text": r[BILLING_COL], "index": int(r[BILLING_COL + "#"]), "label": r[BILLING_COL]},
                       AMOUNT_COL: r[AMOUNT_COL]} for r in TWO_ROWS}
    got = drive(steps=[{"show": INVOICES}, {"click": [{"booksMonth": "2026-11"}]}, {"click": [{"batchGo": "1"}]}],
                monday={"boards": {B2B_CHARGE: board}}, context=WRITES, useFlushMs=0,
                answers={"GET /api/desk": [{"body": body(v)}], "POST /api/desk/refresh": [{"body": body(v, LATER)}]})
    shown, plan, done = got["steps"]
    # its usage: the press, from the month, and how many rows - closed words and a count, passing the server's check
    events = [e for b in got["usage"] for e in b["body"]["events"]]
    assert [e["d"] for e in events if e["k"] == "books_fill"] == [{"from": "month", "rows": 2}]
    kept, refused = usage.clean_batch(dict(got["usage"][0]["body"], events=events), 7)
    assert refused == 0 and len(kept) == len(events)
    assert ('data-books-month="2026-11">לרשום את כל ההצעות <span class="fin-subtle">(2)</span></button>'
            in shown["html"])
    assert plan["batch"]["phase"] == "confirm"
    assert [(i["key"], i["verdict"]) for i in plan["batch"]["items"]] == [("b2:1", "write"), ("b2:3", "write")]
    page = h.unescape(plan["html"])
    # the box floats in the months view, beside the month's press
    assert page.index("<h2>חשבוניות לפי חודש</h2>") < page.index("fin-batch-plan fin-pop") < page.index("fin-sides-t")
    reads = [s for s in got["sent"] if s["kind"] == "query"]
    assert reads[0]["variables"] == {"i": ["1", "3"], "c": [NUMBER_COL, DUE_COL, BILLING_COL, AMOUNT_COL], "b": [B2B_CHARGE]}
    cited = sorted(s["variables"]["v"][0] for s in reads if "v" in s["variables"])
    assert cited == ["50701", "50703"]       # each number checked as cited by no other charge, right before its write
    assert writes_of(got) == [(B2B_CHARGE, "1", {NUMBER_COL: "50701"}), (B2B_CHARGE, "3", {NUMBER_COL: "50703"})]
    assert done["batch"]["phase"] == "done"
    assert [i["result"] for i in done["batch"]["items"]] == ["written", "written"]


def test_a_month_with_one_proposal_has_no_press_for_the_month():
    html = months_html(served())
    assert "data-books-month=" not in html and 'data-books-fill="b2:1" data-books-from="list"' in html


def test_the_pages_two_words_are_the_legends():
    src = PAGE.read_text(encoding="utf-8")
    words = re.search(r'var GAP_FILL = "([^"]+)", GAP_CHECK = "([^"]+)";', src).groups()
    assert words == (fd.GAP_FILL_WORD, fd.GAP_CHECK_WORD)
    legend = dict(fd.LEGEND["b2b"])
    term = "חויבו במאנדיי · הופקו בחשבשבת · הפרש · זיכויים · פערים"
    assert all(w in legend[term] for w in words) and "הפרש: סכום הפערים של החודש" in legend[term]
    assert [c for c in re.findall(r'\["([a-z]+)", "([^"]+)"\]', src[src.index("var SIDE_COLS"):src.index("var GAP_FILL")])] == [
        ("month", "חודש"), ("billed", "חויבו במאנדיי"), ("standing", "הופקו בחשבשבת"), ("difference", "הפרש"),
        ("credits", "זיכויים"), ("gaps", "פערים")]


def test_a_proposals_card_is_said_when_it_is_not_the_charges_company():
    # a card the Account's key names, with another name in the books: said, since the line above names the company
    docs = [inv1(50600, day="2026-11-02", codes=["A783"]), inv1(50701, day="2026-11-04", codes=["A784"], name="שם אחר בכרטיס"),
            inv1(50702, excl="2500", day="2026-11-06")]
    gaps = [text_of(g) for g in re.findall(r'<td colspan="6" class="fin-gap">(.*?)</td>', months_html(served(docs=docs)))]
    assert gaps[0] == ("קורס בדוי A784 · חברה א · 10,000 ₪ חשבונית מס 50701 · שם אחר בכרטיס · 04.11.26 · 10,000 ₪ רישום "
                       "מחשבשבת זו לא החשבונית")


def test_a_proposals_press_says_what_it_is_not_and_its_box_says_a_number_alone():
    # Nadav 02.12: "'לא להציע' זה מאוד מוזר ולא יגיד לחווה כלום" - the press says what the proposal is not, and its box
    # what keeps it hidden: its number alone (the day FR-D4 writes beside it since 03.12 is that invoice's own)
    got = run([{"show": INVOICES}, {"click": [{"nag": "books_b2b_ref_fill:1", "nagFrom": "list"}]}])
    shown, box = got["steps"][0]["html"], got["steps"][1]["html"]
    assert 'data-nag="books_b2b_ref_fill:1" data-nag-from="list"' in shown and ">זו לא החשבונית</button>" in shown
    assert "לא להציע" not in h.unescape(shown)
    pop = h.unescape(box[box.index('class="fin-nag-box'):])
    assert 'aria-label="זו לא החשבונית"' in pop[:200]
    assert "ההצעה תוסתר לכל המשתמשים כל עוד המספר המוצע לחיוב לא השתנה." in pop and "והתאריך" not in pop


# ---- FR-D4 (03.12; the email to Chava: "בקרוב "פיננסים" יציע אותו לבד"): the demand day from the invoice it cites ----------
OPEN7 = {"tab": "b2b", "query": "", "b2": {"state": "", "view": "list", "customer": "", "open": {"7": True}}}
D4_ROWS = [charge(7, invoice="50600", due="", name="קורס בדוי A783")]


def monday7(**cells) -> dict:
    lab = dict(fd.BILLING)
    row = {"__name": "קורס בדוי A783", NUMBER_COL: "50600", DUE_COL: "", AMOUNT_COL: "10000",
           BILLING_COL: {"text": lab["6"], "index": 6, "label": lab["6"]}}
    row.update(cells)
    return {"boards": {B2B_CHARGE: {"7": row}}}


def run7(steps, monday=None) -> dict:
    v = served(rows=D4_ROWS, docs=DOCS)
    return drive(steps=steps, monday=monday or monday7(), context=WRITES,
                 answers={"GET /api/desk": [{"body": body(v)}], "POST /api/desk/refresh": [{"body": body(v, LATER)}]})


def test_fr_d4_the_charges_details_say_the_day_proposed_its_press_and_what_it_is_not():
    v = served(rows=D4_ROWS, docs=DOCS)
    row = next(r for r in v["b2b"]["rows"] if r["id"] == "7")
    assert row["books_fill"] == {"date": "2026-11-02"} and "books_b2b_date_fill" in row["flags"]
    assert row["actions"][-1] == "b2b_ref_fill"
    got = drive(body(v), [{"show": OPEN7}])
    html = got["steps"][0]["html"]
    page = h.unescape(html)
    assert "תאריך מחשבשבת: 02.11.2026" in page
    assert ("באסמכתת חשבונית: חשבונית מס 50600 מ-02.11.2026 על 10,000.00\u00a0₪ ללא מע\"מ, תקפה בכרטיס של החברה ובסכום של "
            "החיובים שמפנים אליה. מועד דרישת תשלום ריק, ורישום מחשבשבת מעדכן בו את התאריך הזה.") in page
    assert 'data-books-fill="b2:7" data-books-from="detail"' in html
    nag = re.search(r'<button[^>]*data-nag="books_b2b_date_fill:7"[^>]*>(.*?)</button>', page)
    assert nag and nag.group(1) == "זה לא התאריך"
    assert 'title="ההצעה תוסתר לכל המשתמשים כל עוד התאריך המוצע לחיוב לא השתנה. הצעה חדשה תוצג."' in nag.group(0)
    # pressed: its confirmation says what it is not and what keeps it hidden - the day alone
    got = drive(body(v), [{"show": OPEN7}, {"click": [{"nag": "books_b2b_date_fill:7", "nagFrom": "detail"}]}])
    box = got["steps"][1]["html"]
    pop = h.unescape(box[box.index('class="fin-nag-box'):])
    assert 'aria-label="זה לא התאריך"' in pop[:200]
    assert "ההצעה תוסתר לכל המשתמשים כל עוד התאריך המוצע לחיוב לא השתנה." in pop and "המספר" not in pop[:400]


def test_fr_d4_one_confirmation_one_write_of_exactly_the_day_and_no_number_checked():
    got = run7([{"show": OPEN7}, {"click": [{"booksFill": "b2:7", "booksFrom": "detail"}]}, {"click": [{"batchGo": "1"}]}])
    shown, plan, done = got["steps"]
    assert plan["batch"]["phase"] == "confirm"
    assert plan["batch"]["items"] == [{"key": "b2:7", "verdict": "write", "why": "", "result": None}]
    assert '<li><b>קורס בדוי A783</b> · מועד דרישת תשלום: אין ערך כרגע, ייכתב 02.11.26</li>' in h.unescape(plan["html"])
    reads = [s for s in got["sent"] if s["kind"] == "query"]
    assert reads[0]["variables"] == {"i": ["7"], "c": [NUMBER_COL, DUE_COL, BILLING_COL, AMOUNT_COL], "b": [B2B_CHARGE]}
    assert not [s for s in reads if "v" in s["variables"]]       # no number is written, so none is checked as cited
    assert writes_of(got) == [(B2B_CHARGE, "7", {DUE_COL: {"date": "2026-11-02"}})]
    assert done["batch"]["phase"] == "done" and done["batch"]["items"][0]["result"] == "written"


def test_fr_d4_a_charge_whose_invoice_or_demand_day_moved_in_monday_since_is_never_written():
    # the day rests on the invoice the charge cites, and goes only into an empty cell
    for cells, said in (({NUMBER_COL: "50600, 50601"}, "אסמכתת חשבונית"), ({DUE_COL: "2026-11-20"}, "מועד דרישת תשלום"),
                        ({AMOUNT_COL: "9000"}, "סכום לחיוב")):
        got = run7([{"show": OPEN7}, {"click": [{"booksFill": "b2:7", "booksFrom": "detail"}]}], monday7(**cells))
        plan = got["steps"][-1]["batch"]
        assert [(i["key"], i["verdict"]) for i in plan["items"]] == [("b2:7", "skip")], cells
        assert said in plan["items"][0]["why"] and "השתנתה במאנדיי מאז הקריאה" in plan["items"][0]["why"], cells
        assert writes_of(got) == []


def test_fr_d4_with_fr_d2s_number_one_press_writes_both_and_checks_the_number():
    r = charge(8, due="", name="קורס בדוי A784")
    r[fd.B2["month"]] = "2026-11"
    v = served(rows=[r], docs=DOCS)
    row = next(x for x in v["b2b"]["rows"] if x["id"] == "8")
    assert row["books_fill"] == {"number": "50701", "date": "2026-11-04"}
    lab = dict(fd.BILLING)
    board = {"8": {"__name": "קורס בדוי A784", NUMBER_COL: "", DUE_COL: "", AMOUNT_COL: "10000",
                   BILLING_COL: {"text": lab["6"], "index": 6, "label": lab["6"]}}}
    open8 = {"tab": "b2b", "query": "", "b2": {"state": "", "view": "list", "customer": "", "open": {"8": True}}}
    got = drive(steps=[{"show": open8}, {"click": [{"booksFill": "b2:8", "booksFrom": "detail"}]}, {"click": [{"batchGo": "1"}]}],
                monday={"boards": {B2B_CHARGE: board}}, context=WRITES,
                answers={"GET /api/desk": [{"body": body(v)}], "POST /api/desk/refresh": [{"body": body(v, LATER)}]})
    shown, plan, done = got["steps"]
    assert ("רישום מחשבשבת מעדכן את המספר באסמכתת חשבונית ואת התאריך שלה במועד דרישת תשלום."
            in h.unescape(shown["html"]))
    assert ('<li><b>קורס בדוי A784</b> · אסמכתת חשבונית: אין ערך כרגע, ייכתב "50701" · מועד דרישת תשלום: אין ערך כרגע, '
            'ייכתב 04.11.26</li>') in h.unescape(plan["html"])
    cited = [s["variables"]["v"] for s in got["sent"] if s["kind"] == "query" and "v" in s["variables"]]
    assert cited == [["50701"]]
    assert writes_of(got) == [(B2B_CHARGE, "8", {NUMBER_COL: "50701", DUE_COL: {"date": "2026-11-04"}})]
