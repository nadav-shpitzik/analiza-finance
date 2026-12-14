"""FR-D3's third source (14.12; ADR-0211 in the docs repo; app/desk/b2b_paid.py rule 3b): a balanced match of invoices and
receipts on the customer's card, read from R-B, marks a tax invoice paid, the receipts named or not; a match that closes an
invoice without a receipt (a credit note) blocks every way of marking it, and one of journal lines only moves it and blocks
nothing; and none of it unless the reading is fresh. Synthetic fixtures: invented names and cards, no ID number."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from app.books import matches as mt
from app.books.matches import MatchRow
from app.desk import b2b_paid as bp
from app.desk import books as db
from app.desk import view as fd
from tests.desk_fixtures import TODAY, reading_of, snap
from tests.test_desk_b2b_paid import ACCOUNTS, KEYS, inv, rcpt, row_id, unpaid
from tests.test_desk_books import CFG, NOW, FakeCopy, Tick, copy, holder

D = Decimal
FRESH = NOW - timedelta(hours=1)
DAY = date(2026, 11, 3)
PAID_ON = date(2026, 11, 6)


def invoice(number, amount="11800", match=41, card="30001", day=DAY) -> MatchRow:
    return MatchRow(card, day, "חל", str(number), D(amount), D(0), match)


def receipt(amount="11800", match=41, card="30001", day=PAID_ON) -> MatchRow:
    return MatchRow(card, day, None, None, D(0), D(amount), match)


def credit(amount="11800", match=41, card="30001", ref="70041") -> MatchRow:
    return MatchRow(card, PAID_ON, "חז", ref, D(0), D(amount), match)


def journal(amount="11800", match=41, card="30001", ref=None, debit=False) -> MatchRow:
    a = D(amount)
    return MatchRow(card, PAID_ON, "", ref, a if debit else D(0), D(0) if debit else a, match)


def held(rows, read_at=FRESH) -> dict:
    return {"run_id": 3, "years": [2025, 2026], "sort_code": 106, "read_at": read_at, "rows": list(rows)}


def marked(docs, b2_rows, match_rows=(), state="ok") -> dict:
    reading = reading_of(snap([], list(b2_rows), accounts=list(ACCOUNTS)))
    view = fd.build_view(reading, TODAY)
    snapshot = copy(list(docs), matches=held(match_rows), matches_state=state)
    part = db.compute(reading, view, snapshot, KEYS)
    return {i: ms[0] for i, ms in part["marks"].items() if ms[0]["kind"] == bp.KIND}


ROW = [unpaid(1, "50600")]
ID = row_id(ROW, 0)


def test_a_match_of_the_invoice_and_a_receipt_marks_it_paid_though_no_receipt_names_it():
    m = marked([inv(50600)], ROW, [invoice(50600), receipt()])
    assert list(m) == [ID] and m[ID]["chip"] == "חשבשבת: שולם" and m[ID]["on"] == "2026-11-06"
    assert ("חשבונית מס 50600 על 11,800.00 ₪ כולל מע\"מ, שמותאמת בחשבשבת לקבלות (התאמה 41 בכרטיס 30001): "
            "קבלה מ-06.11.2026 על 11,800.00 ₪") in m[ID]["text"]
    # the same with no reading: no receipt names it, nothing marks it
    assert marked([inv(50600)], ROW) == {}


def test_two_invoices_and_their_receipts_in_one_match_each_says_the_other():
    rows = [unpaid(1, "50600"), unpaid(2, "50601", amount="5000")]
    m = marked([inv(50600), inv(50601, total="5900")], rows,
               [invoice(50600), invoice(50601, "5900"), receipt("10000"), receipt("7700", day=date(2026, 11, 8))])
    assert sorted(m) == sorted([row_id(rows, 0), row_id(rows, 1)])
    assert ", יחד עם חשבונית 50601): קבלה מ-06.11.2026 על 10,000.00 ₪; קבלה מ-08.11.2026 על 7,700.00 ₪" in \
        m[row_id(rows, 0)]["text"]
    assert m[row_id(rows, 0)]["on"] == "2026-11-08"


def test_only_a_fresh_reading_marks():
    rows = [invoice(50600), receipt()]
    for state in ("absent", "error", "stale"):
        assert marked([inv(50600)], ROW, rows, state=state) == {}, state


def test_only_the_documents_own_posting_on_the_customers_card():
    # the match on the Account's other card: not this document's posting
    assert marked([inv(50600)], ROW, [invoice(50600, card="30002"), receipt(card="30002")]) == {}
    # on a card of another Account
    assert marked([inv(50600, card="30003")], ROW, [invoice(50600, card="30003"), receipt(card="30003")]) == {}
    # the row's debit is not the document's total with VAT, to the agora
    assert marked([inv(50600)], ROW, [invoice(50600, "11799.99"), receipt("11799.99")]) == {}
    # the document before the window of B2B Charge (rule 1) is no document that counts
    assert marked([inv(50600, day="2025-11-01")], ROW, [invoice(50600, day=date(2025, 11, 1)), receipt()]) == {}


def test_a_match_that_does_not_balance_or_holds_more_than_invoices_and_receipts_pays_nothing():
    assert marked([inv(50600)], ROW, [invoice(50600), receipt("11000")]) == {}
    assert marked([inv(50600)], ROW, [invoice(50600), receipt("11000"), journal("800")]) == {}
    assert marked([inv(50600)], ROW, [invoice(50600), receipt("11000"), credit("800")]) == {}


def test_a_number_two_rows_of_the_reading_carry_is_not_judged_by_a_match():
    assert marked([inv(50600)], ROW, [invoice(50600), receipt(), journal("50", match=None, ref="50600", debit=True)]) == {}


def test_a_match_that_closes_the_invoice_blocks_the_receipt_that_names_it():
    docs = [inv(50600), rcpt(80600, "11800", ["50600"])]
    assert list(marked(docs, ROW)) == [ID]                                         # FR-L10 alone
    assert marked(docs, ROW, [invoice(50600), credit()]) == {}                     # closed by a credit note
    assert marked(docs, ROW, [invoice(50600), credit("800"), journal("11000")]) == {}   # a credit and a journal line
    # a reading that is not fresh blocks nothing either
    assert list(marked(docs, ROW, [invoice(50600), credit()], state="stale")) == [ID]


def test_a_match_of_the_invoice_and_journal_lines_only_moves_it_and_neither_marks_nor_blocks():
    """Rule 4b (read live 14.12: 19 of the 21 journal lines that closed an invoice moved it to another customer's card,
    13 of them paid there by a receipt, and 2 were against a bank): the receipt that names it marks it as before, and
    the match alone marks nothing."""
    docs = [inv(50600), rcpt(80600, "11800", ["50600"])]
    for rows in ([invoice(50600), journal()], [invoice(50600), journal("11000"), journal("800")]):
        m = marked(docs, ROW, rows)
        assert list(m) == [ID] and "קבלה 80600" in m[ID]["text"] and "התאמה" not in m[ID]["text"]
        assert marked([inv(50600)], ROW, rows) == {}


def test_receipts_that_name_the_invoice_come_first_and_an_invoice_receipt_still_pays_itself():
    docs = [inv(50600), rcpt(80600, "11800", ["50600"])]
    m = marked(docs, ROW, [invoice(50600), receipt()])
    assert "ששולמה: קבלה 80600 מ-20.11.2026" in m[ID]["text"] and "התאמה" not in m[ID]["text"]
    # an invoice-receipt matched with its own receipt half: the rule calls that closing, and nothing reads it so
    rows = [unpaid(1, "63000")]
    halves = [invoice(63000, match=46), MatchRow("30001", DAY, None, "63000", D(0), D("11800"), 46)]
    assert mt.MatchBook(halves).closed({"30001"}) == {"63000"}
    m = marked([inv(63000, doc_type=2)], rows, halves)
    assert "שמשלמת את עצמה" in m[row_id(rows, 0)]["text"]


def test_the_evidence_holds_the_match_so_one_made_again_brings_the_mark_back():
    one = marked([inv(50600)], ROW, [invoice(50600), receipt()])[ID]["evidence"]
    assert marked([inv(50600)], ROW, [invoice(50600), receipt()])[ID]["evidence"] == one
    assert marked([inv(50600)], ROW, [invoice(50600, match=52), receipt(match=52)])[ID]["evidence"] != one
    assert marked([inv(50600)], ROW, [invoice(50600), receipt(day=date(2026, 11, 7))])[ID]["evidence"] != one


def test_the_legend_says_the_third_source_and_its_freshness():
    said = {kind: text for kind, _chip, text in fd.LEGEND_FLAGS["b2b"]}[bp.KIND]
    assert "התאמה בכרטיס הלקוח בחשבשבת שמחברת אותה לקבלות בלבד ומתאזנת" in said
    assert "36 השעות האחרונות" in said and mt.STALE_S == 36 * 3600
    assert "חשבונית שהתאמה סוגרת בזיכוי לא מסומנת בשום דרך" in said
    assert "והתאמה שלה לפקודת יומן בלבד לא מסמנת אותה ולא מונעת מקבלה שמציינת אותה לסמן" in said


# ---- DeskBooks: a new reading, or one grown stale, is a new computation -------------------------------------------------


def test_a_new_reading_or_one_grown_stale_is_a_new_computation():
    reading = reading_of(snap([], list(ROW), accounts=list(ACCOUNTS)))
    view = fd.build_view(reading, TODAY)
    almost = NOW - timedelta(hours=35, minutes=59)
    store, tick, now = FakeCopy(copy([inv(50600)], matches=held([invoice(50600), receipt()], almost),
                                     matches_mark=(3, almost))), Tick(), [NOW]
    b = holder(store, keys=KEYS, clock=tick, now=lambda: now[0])
    part = b.answer(CFG, reading, view)
    assert part["state"] == "ok" and ID in part["marks"] and b.health()["matches"] == "ok"
    tick.t += db.RUN_CHECK_S + 1
    assert b.answer(CFG, reading, view) is part and store.snapshots == 1            # the same mark: nothing to compute
    now[0] = NOW + timedelta(minutes=2)                                              # 36 hours and a minute since it was read
    tick.t += db.RUN_CHECK_S + 1
    stale = b.answer(CFG, reading, view)
    assert stale is not part and store.snapshots == 2 and ID not in stale["marks"] and b.health()["matches"] == "stale"
    store.snapshot = copy([inv(50600)], matches=held([invoice(50600), receipt()], now[0]), matches_mark=(4, now[0]))
    tick.t += db.RUN_CHECK_S + 1
    again = b.answer(CFG, reading, view)
    assert store.snapshots == 3 and ID in again["marks"] and b.health()["matches"] == "ok"


def test_a_reading_that_cannot_be_read_marks_and_blocks_nothing_and_says_so():
    reading = reading_of(snap([], list(ROW), accounts=list(ACCOUNTS)))
    view = fd.build_view(reading, TODAY)
    docs = [inv(50600), rcpt(80600, "11800", ["50600"])]
    store = FakeCopy(copy(docs, matches={"error": "57014"}, matches_mark=("error", "57014")))
    b = holder(store, keys=KEYS)
    part = b.answer(CFG, reading, view)
    assert part["state"] == "ok" and ID in part["marks"] and b.health()["matches"] == "error"   # FR-L10, unblocked
