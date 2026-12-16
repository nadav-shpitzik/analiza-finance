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
    assert ("חשבונית מס 50600 על 11,800.00\u00a0₪ כולל מע\"מ, שמותאמת בחשבשבת לקבלות (התאמה 41 בכרטיס 30001): "
            "קבלה מ-06.11.2026 על 11,800.00\u00a0₪") in m[ID]["text"]
    # the same with no reading: no receipt names it, nothing marks it
    assert marked([inv(50600)], ROW) == {}


def test_two_invoices_and_their_receipts_in_one_match_each_says_the_other():
    rows = [unpaid(1, "50600"), unpaid(2, "50601", amount="5000")]
    m = marked([inv(50600), inv(50601, total="5900")], rows,
               [invoice(50600), invoice(50601, "5900"), receipt("10000"), receipt("7700", day=date(2026, 11, 8))])
    assert sorted(m) == sorted([row_id(rows, 0), row_id(rows, 1)])
    assert ", יחד עם חשבונית 50601): קבלה מ-06.11.2026 על 10,000.00\u00a0₪; קבלה מ-08.11.2026 על 7,700.00\u00a0₪" in \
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
    # rule 3c (the review of 14.12): one receipt never pays two invoices, and the legend says what it then marks
    assert "קבלה שמציינת חשבונית אחת, ובחשבשבת היא בהתאמה של חשבונית אחרת, לא מסמנת אף אחת מהן" in said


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


# ---- the hostile review of 14.12 (8ecaf08 and 98550a9): each finding with its test ---------------------------------------


def _half(number, amount="11800", match=46, kind=None) -> MatchRow:
    """An invoice-receipt's own receipt half as R-B carries it (read live 14.12: no type, its own number, a credit)."""
    return MatchRow("30001", DAY, kind, str(number), D(0), D(amount), match)


def test_review_an_invoice_receipt_a_match_credits_does_not_pay_itself():
    """Finding 1: rule 2 ("itself") never asked the matches, so an invoice-receipt the bookkeeper matched with a credit
    note (its text names no number, so rule 1 does not see it) was still marked paid by itself."""
    rows = [unpaid(1, "63000")]
    docs = [inv(63000, doc_type=2), inv(70041, doc_type=3)]          # the credit note names nothing
    by_credit = [invoice(63000, match=46), credit("11800", match=46, ref="70041")]
    assert mt.MatchBook(by_credit).credited({"30001"}) == {"63000"}
    assert marked(docs, rows, by_credit) == {}
    # nor with a row that is not its own: a negative invoice row of another number settles it the same way
    by_other = [invoice(63000, match=46), MatchRow("30001", DAY, "חל", "63500", D(0), D("11800"), 46)]
    assert marked(docs, rows, by_other) == {}
    # the same reading stale: no match credits anything, and it pays itself
    assert list(marked(docs, rows, by_credit, state="stale")) == [row_id(rows, 0)]


def test_review_an_invoice_receipt_matched_with_its_own_halves_still_pays_itself():
    """Finding 1's other side: an invoice-receipt's own receipt half is "other" (it carries its number), so its own match
    closes it (rule 4) - that is no credit, and it pays itself. Read live 14.12: three invoice-receipts matched with their
    halves in one match; and the half's type as R-B gives it (none) or any other word."""
    rows = [unpaid(1, "63000"), unpaid(2, "63001"), unpaid(3, "63002")]
    docs = [inv(63000, doc_type=2), inv(63001, doc_type=2), inv(63002, doc_type=2)]
    three = [invoice(n, match=46) for n in (63000, 63001, 63002)] + [_half(n) for n in (63000, 63001, 63002)]
    book = mt.MatchBook(three)
    assert book.closed({"30001"}) == {"63000", "63001", "63002"} and book.credited({"30001"}) == set()
    assert sorted(marked(docs, rows, three)) == sorted(row_id(rows, i) for i in range(3))
    one = [invoice(63000, match=46), _half(63000, kind="קב")]
    assert list(marked(docs[:1], rows[:1], one)) == [row_id(rows, 0)]


def test_review_two_receipts_of_one_amount_on_one_day_in_a_match_mark_nothing():
    """Finding 2: the matched branch skipped FR-A2, so two receipt rows of one amount on one day - which rule 4 reads as one
    payment recorded twice when the receipts name the invoice - marked it through a match."""
    named = [inv(50600), rcpt(80600, "5900", ["50600"], day="2026-11-06"), rcpt(80601, "5900", ["50600"], day="2026-11-06")]
    assert marked(named, ROW) == {}
    twice = [invoice(50600), receipt("5900"), receipt("5900")]
    assert mt.MatchBook(twice).paid("50600", {"30001"}) is not None      # the match pays: the desk refuses it
    assert marked([inv(50600)], ROW, twice) == {}
    apart = [invoice(50600), receipt("5900"), receipt("5900", day=date(2026, 11, 9))]
    assert list(marked([inv(50600)], ROW, apart)) == [ID]               # two days apart: two payments


def test_review_one_receipt_never_pays_two_invoices_once_by_its_text_and_once_by_a_match():
    """Finding 3: a receipt of 11,800 names 50600, while the bookkeeper matched its row to 50601 (R-B's receipt rows carry
    no number): both charges were marked paid by one payment while the card still owes 11,800. Its row is found by its
    card, amount and day (rule 6; a receipt's value date is its row's day, 163 of 163 read live 14.12)."""
    rows = [unpaid(1, "50600"), unpaid(2, "50601")]
    docs = [inv(50600), inv(50601), rcpt(80600, "11800", ["50600"], day="2026-11-06")]
    reading = [invoice(50600, match=None), invoice(50601, match=41), receipt("11800", match=41)]
    assert sum(x.debit - x.credit for x in reading) == 11800                 # one invoice still owed
    assert marked(docs, rows, reading) == {}
    # its text and its match agree: the receipt marks 50600 (rule 3), as it would with no reading
    agree = [invoice(50600, match=41), receipt("11800", match=41)]
    assert list(marked(docs[:1] + docs[2:], rows[:1], agree)) == [row_id(rows, 0)]
    # a receipt that names no invoice that counts (a proforma's number, say) claims none: the match marks 50601
    proforma = [inv(50601), rcpt(80600, "11800", ["99901"], day="2026-11-06")]
    assert list(marked(proforma, rows[1:], [invoice(50601, match=41), receipt("11800", match=41)])) == [row_id(rows, 1)]
    # a receipt whose own row is not on its day (never seen live) is looked for near it: the same, none marked
    near = [inv(50600), inv(50601), rcpt(80600, "11800", ["50600"], day="2026-11-20")]
    assert marked(near, rows, reading) == {}
    # and a receipt of another amount, or one whose own row is on its day, is another payment
    other = [inv(50600), inv(50601), rcpt(80600, "11800", ["50600"], day="2026-11-20")]
    own_day = reading + [receipt("11800", match=None, day=date(2026, 11, 20))]
    assert sorted(marked(other, rows, own_day)) == sorted(row_id(rows, i) for i in range(2))
    far = [inv(50600), inv(50601), rcpt(80600, "11800", ["50600"], day="2026-12-20")]
    assert sorted(marked(far, rows, reading)) == sorted(row_id(rows, i) for i in range(2))


def test_review_a_match_naming_some_of_what_a_receipt_names_marks_none_of_either():
    """Finding 3, the receipt that names two invoices: its text pays 50600 and 50601, its row sits in a match of 50600 and
    50602. Each of the three is said paid by one of two readings of one payment: none is marked."""
    rows = [unpaid(1, "50600", amount="5000"), unpaid(2, "50601", amount="5000"), unpaid(3, "50602", amount="5000")]
    docs = [inv(50600, total="5900"), inv(50601, total="5900"), inv(50602, total="5900"),
            rcpt(80600, "11800", ["50600", "50601"], day="2026-11-06")]
    reading = [invoice(50600, "5900"), invoice(50602, "5900"), receipt("11800")]
    assert marked(docs, rows, reading) == {}


def test_review_a_mark_by_a_match_leaves_a_part_shown_once_the_reading_is_stale():
    """Finding 5: a part held (the copy's last run failed) and the part the totals and the files take (`current`) kept a
    mark made by a match after its reading grew past STALE_S. A mark made by a receipt stays."""
    rows = [unpaid(1, "50600"), unpaid(2, "50601")]
    reading = reading_of(snap([], list(rows), accounts=list(ACCOUNTS)))
    view = fd.build_view(reading, TODAY)
    read_at = NOW - timedelta(hours=1)
    docs = [inv(50600), inv(50601), rcpt(80601, "11800", ["50601"])]
    on_card = [invoice(50600), receipt(), receipt(match=None, day=date(2026, 11, 20))]     # 80601's own row, on its day
    store = FakeCopy(copy(docs, matches=held(on_card, read_at), matches_mark=(3, read_at)))
    tick, now = Tick(), [NOW]
    b = holder(store, keys=KEYS, clock=tick, now=lambda: now[0])
    part = b.answer(CFG, reading, view)
    by_match, by_receipt = row_id(rows, 0), row_id(rows, 1)
    assert {by_match, by_receipt} <= set(part["marks"]) and part["marks"][by_match][0]["by_match"] is True
    assert part["marks"][by_receipt][0]["by_match"] is False
    now[0] = NOW + timedelta(hours=40)                                      # the reading is 41 hours old
    shown = b.current(CFG)
    assert by_match not in shown["marks"] and by_receipt in shown["marks"] and shown["key"] != part["key"]
    assert b.current(CFG)["key"] == shown["key"]                            # one part, one key
    store.snapshot = dict(store.snapshot, last_run_ok=False)                # the copy's last run failed meanwhile
    tick.t += db.RUN_CHECK_S + 1
    held_part = b.answer(CFG, reading, view)
    assert held_part["state"] == "held" and by_match not in held_part["marks"] and by_receipt in held_part["marks"]
    # fresh, a held part keeps it: it is the reading's age that takes it off, not the state
    now[0] = NOW
    b2 = holder(FakeCopy(copy(docs, matches=held(on_card, read_at), matches_mark=(3, read_at))),
                keys=KEYS, clock=Tick(), now=lambda: now[0])
    b2.answer(CFG, reading, view)
    b2.make_store = lambda url: FakeCopy(dict(copy(docs), last_run_ok=False))
    b2._checked_at = None
    assert by_match in b2.answer(CFG, reading, view)["marks"]
