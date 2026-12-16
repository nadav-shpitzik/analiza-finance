"""FR-D3 as a mark (30.11; Nadav: "מה שאפשר לחבר לחשבשבת בוודאות גבוהה שווה לחבר"): app/desk/b2b_paid.py, laid by
app/desk/books.py `compute` and `merge`. Each rule of the module's docstring with its test: an invoice-receipt pays itself
(FR-L12); a receipt that names its invoice on the same customer's card pays it (FR-L10), one that names several only when
its amount is theirs together (FR-L11); paid in full or no mark; every number of a row or no mark; the era; what of the open
balance the books say was paid; "לטיפול"; "לא פער". Fixtures are synthetic: invented names, no ID number."""
from __future__ import annotations

from decimal import Decimal

from app.desk import b2b_paid as bp
from app.desk import books as db
from app.desk import dismissals as dz
from app.desk import view as fd
from tests.desk_fixtures import TODAY, b2, reading_of, snap
from tests.test_desk_books import copy, doc

D = Decimal
KEYS = {"30001": ["חברה בדויה"], "30002": ["חברה בדויה"], "30003": ["חברה אחרת"]}
# the charges' Account as the desk's reading holds it (tests/desk_fixtures.b2's "A1"): its "מפתח חשבשבת" names two cards
# (MON-43: a cell may name more than one); 30003 is another Account's
ACCOUNTS = [{"id": "A1", "name": "לקוח A1", fd.AC["terms"]: "", fd.AC["hash_key"]: "30001, 30002"}]


def run(sc_rows, docs, b2_rows=(), keys=None, accounts=None):
    """(the part, the view, the reading) for these rows and this copy, the charges' Account with its keys."""
    reading = reading_of(snap(list(sc_rows), list(b2_rows), accounts=list(accounts or ACCOUNTS)))
    view = fd.build_view(reading, TODAY)
    return db.compute(reading, view, copy(list(docs)), keys or {}), view, reading


def inv(number, total="11800", card="30001", day="2026-11-03", doc_type=1, **kw) -> dict:
    return doc(number, total=total, day=day, doc_type=doc_type, card=card, name="חברה בדויה", **kw)


def rcpt(number, total, names, card="30001", day="2026-11-20", **kw) -> dict:
    d = doc(number, total=total, day=day, doc_type=31, card=card, name="חברה בדויה", **kw)
    d["refs_in_text"] = list(names)
    return d


def unpaid(id_, invoice, payment="2", billing="6", amount="10000", **kw) -> dict:
    return b2(id_, billing=billing, payment=payment, amount=amount, invoice=invoice, **kw)


def marked(docs, b2_rows, keys=KEYS) -> dict:
    part, _v, _r = run([], docs, b2_rows, keys=keys)
    return {i: ms[0] for i, ms in part["marks"].items() if ms[0]["kind"] == bp.KIND}


def ids(docs, b2_rows, keys=KEYS) -> list:
    return sorted(marked(docs, b2_rows, keys))


def row_id(b2_rows, i) -> str:
    return str(b2_rows[i]["id"])


def test_an_invoice_receipt_pays_itself_fr_l12():
    rows = [unpaid(1, "63000")]
    m = marked([inv(63000, doc_type=2)], rows)
    assert list(m) == [row_id(rows, 0)]
    assert m[row_id(rows, 0)]["chip"] == "חשבשבת: שולם"
    assert "חשבונית מס/קבלה 63000 מ-03.11.2026 על 11,800.00\u00a0₪ כולל מע\"מ, שמשלמת את עצמה" in m[row_id(rows, 0)]["text"]


def test_a_receipt_that_names_its_invoice_on_the_same_card_and_covers_it_pays_it_fr_l10():
    rows = [unpaid(1, "50600")]
    m = marked([inv(50600), rcpt(80600, "11800", ["50600"])], rows)
    text = m[row_id(rows, 0)]["text"]
    assert "חשבונית מס 50600 על 11,800.00\u00a0₪ כולל מע\"מ, ששולמה: קבלה 80600 מ-20.11.2026 על 11,800.00\u00a0₪" in text
    assert text.endswith("סטטוס התשלום בשורה \"לא שולם\".")
    # two receipts that together cover it, within the tolerance of a shekel
    assert ids([inv(50600), rcpt(80600, "5000", ["50600"]), rcpt(80601, "6799.50", ["50600"])], rows) == [row_id(rows, 0)]


def test_less_than_the_whole_invoice_is_no_mark():
    rows = [unpaid(1, "50600")]
    assert ids([inv(50600), rcpt(80600, "11798.99", ["50600"])], rows) == []      # short by more than a shekel
    assert ids([inv(50600), rcpt(80600, "6000", ["50600"])], rows) == []          # a part paid: the bookkeeper's


def test_only_the_same_customer_a_card_or_two_cards_one_account_names():
    rows = [unpaid(1, "50600")]
    # another card of the same Account (Defence pays across its cards)
    assert ids([inv(50600), rcpt(80600, "11800", ["50600"], card="30002")], rows) == [row_id(rows, 0)]
    # a card of another Account, a card no Account names, a masked key: no certainty
    for card in ("30003", "20009", "#"):
        assert ids([inv(50600), rcpt(80600, "11800", ["50600"], card=card)], rows) == [], card
    # the invoice itself on a masked key
    assert ids([inv(50600, card="#"), rcpt(80600, "11800", ["50600"], card="#")], rows) == []


def test_a_receipt_that_names_several_pays_them_only_when_its_amount_is_theirs_together_fr_l11():
    rows = [unpaid(1, "50600"), unpaid(2, "50601", amount="5000")]
    docs = [inv(50600, total="11800"), inv(50601, total="5900")]
    assert ids(docs + [rcpt(80600, "17700.50", ["50600", "50601"])], rows) == sorted([row_id(rows, 0), row_id(rows, 1)])
    # its amount is not theirs together: how it was split is the bookkeeper's, and it pays neither here
    assert ids(docs + [rcpt(80600, "11800", ["50600", "50601"])], rows) == []
    # a range it names is its numbers
    assert ids(docs + [rcpt(80600, "17700", ["50600-50601"])], rows) == sorted([row_id(rows, 0), row_id(rows, 1)])


def test_every_number_a_row_cites_or_no_mark_and_only_a_billed_row_whose_status_claims_it_unpaid():
    paid = [n for k in range(2, 9) for n in (inv(50600 + k), rcpt(80600 + k, "11800", [str(50600 + k)]))]
    docs = [inv(50600), rcpt(80600, "11800", ["50600"]), inv(50601)] + paid
    rows = [unpaid(1, "50600, 50601", amount="20000"),  # one of its two is not paid
            unpaid(2, "50602", payment="1"),            # "שולם" already
            unpaid(3, "50603", billing="1"),            # "מאושר לחיוב": not billed
            unpaid(4, "50604", payment="0"),            # "שולם חלקית": the books say in full
            unpaid(5, "50605", payment=""),             # empty status
            unpaid(6, "50606 or so"),                   # an unreadable cell
            unpaid(7, ""),                              # no number
            unpaid(8, "50608", payment="5")]            # a label the desk does not know: no claim it is unpaid
    assert ids(docs, rows) == sorted([row_id(rows, 3), row_id(rows, 4)])


def test_a_number_two_valid_documents_carry_or_a_draft_pays_nothing_fr_3_fr_2():
    rows = [unpaid(1, "50600")]
    assert ids([inv(50600), inv(50600), rcpt(80600, "11800", ["50600"])], rows) == []
    assert ids([inv(50600), rcpt(80600, "11800", ["50600"], status=0)], rows) == []
    assert ids([inv(50600, status=0), rcpt(80600, "11800", ["50600"])], rows) == []


# ---- laid over the view --------------------------------------------------------------------------------------------------
def laid(docs, rows, keys=KEYS, live=()):
    part, view, _r = run([], docs, rows, keys=keys)
    part = dict(part, state="ok", reasons=[], as_of="2026-11-25T08:00:00+00:00", key="k")
    if live:
        part = dz.hide(part, live)
    return db.merge(view, part), view


def test_on_its_row_a_chip_and_its_words_and_tasks_from_the_era_by_the_day_the_money_came_in():
    rows = [unpaid(1, "50600", due="2026-11-01"), unpaid(2, "50601", due="2026-09-01")]
    docs = [inv(50600), rcpt(80600, "11800", ["50600"], day="2026-11-20"),
            inv(50601, day="2026-09-01"), rcpt(80601, "11800", ["50601"], day="2026-09-20")]
    merged, _v = laid(docs, rows)
    got = {r["id"]: r for r in merged["b2b"]["rows"]}
    new, old = got[row_id(rows, 0)], got[row_id(rows, 1)]
    assert "books_b2b_paid" in new["flags"] and new["books"][0]["chip"] == "חשבשבת: שולם" and new["books_task"] is True
    assert "books_b2b_paid" in old["flags"] and old["books_task"] is False       # the money came in before the era
    assert new["state"] in ("open", "overdue") and fd.row_reasons("b2b", new)[0].startswith("בחשבשבת החשבונית שולמה")


def test_what_of_the_open_balance_the_books_say_was_paid_and_tasks_beyond_its_states():
    rows = [unpaid(1, "50600", amount="10000", due="2026-11-09"),        # due today: "חויב, ממתין לפירעון", no task
            unpaid(2, "50601", amount="5000", due="2026-10-01"),         # overdue: a task already
            unpaid(3, "50602", amount="7000", payment="0", paid="1000")]  # partly paid: its remainder is open money
    docs = [inv(50600), rcpt(80600, "11800", ["50600"]), inv(50601, total="5900"), rcpt(80601, "5900", ["50601"]),
            inv(50602, total="8260"), rcpt(80602, "8260", ["50602"])]
    merged, _v = laid(docs, rows)
    states = {r["id"]: r["state"] for r in merged["b2b"]["rows"]}
    assert [states[row_id(rows, i)] for i in range(3)] == ["open", "overdue", "partial"]
    b = merged["b2b"]["books"]
    # since 07.12 a partly paid charge's remainder before VAT is in "יתרה פתוחה" (view.remainder: 7000 - 1000 / 1.18 =
    # 6152.54), so what of it the books say was paid holds that remainder too, never its whole amount
    assert b["open_paid"] == {"count": 3, "money": D("21152.54")}
    assert b["tasks_extra"]["all"] == 1                                   # row 1 only: the others are tasks already
    tasks = fd.filter_b2b(merged["b2b"], "tasks", "", "")
    assert {r["id"] for r in tasks} >= {row_id(rows, 0), row_id(rows, 1)}


def test_not_a_gap_hides_it_under_the_companies_tab_and_it_comes_back_when_its_evidence_moves():
    rows = [unpaid(1, "50600")]
    docs = [inv(50600), rcpt(80600, "11800", ["50600"])]
    merged, _v = laid(docs, rows)
    mark = {r["id"]: r for r in merged["b2b"]["rows"]}[row_id(rows, 0)]["books"][0]
    live = [{"id": 1, "kind": bp.KIND, "subject": row_id(rows, 0), "evidence": mark["evidence"], "by": 7,
             "at": "2026-11-30T10:00:00+00:00"}]
    hidden, _v = laid(docs, rows, live=live)
    row = {r["id"]: r for r in hidden["b2b"]["rows"]}[row_id(rows, 0)]
    assert "books_b2b_paid" not in row["flags"] and not row.get("books")
    assert [(x["kind"], x["subject"]) for x in hidden["b2b"]["books"]["hidden"]] == [(bp.KIND, row_id(rows, 0))]
    assert hidden["b2b"]["books"]["open_paid"]["count"] == 0
    # its status moved ("שולם חלקית"): the evidence moved, the mark is back, and says it was hidden
    back, _v = laid(docs, [unpaid(1, "50600", payment="0")], live=live)
    row = {r["id"]: r for r in back["b2b"]["rows"]}[row_id(rows, 0)]
    assert row["books"][0]["returned"]["by"] == 7


def test_the_kind_is_the_companies_and_its_evidence_is_its_list():
    assert dz.BOARDS[bp.KIND] == ("b2b",) and dz.TAB[bp.KIND] == "b2b" and dz.WORD[bp.KIND] == fd.NAG_WORD
    rows = [unpaid(1, "50600")]
    paid = bp.paid_in_full(bp.Books([inv(50600), rcpt(80600, "11800", ["50600"])]), {"30001"})
    view_row = {"id": row_id(rows, 0), "billing_idx": "6", "payment_idx": "2"}
    assert tuple(bp.evidence(row_id(rows, 0), view_row, ["50600"], paid)) == dz.EVIDENCE[bp.KIND]



# ---- the rules the hostile review of 30.11 added, each with the case it proved (tests/test_review_b2b_paid.py) ---------
def test_the_customer_is_the_charges_own_account_by_its_id_never_a_name():
    """The cards are the charge's own Account's "מפתח חשבשבת", read with the desk's reading by the Account's id: an invoice
    and its receipt on another Account's card pay nothing of this charge, whatever the Accounts are named."""
    rows = [unpaid(1, "50600")]
    other = [{"id": "A1", "name": "לקוח A1", fd.AC["terms"]: "", fd.AC["hash_key"]: "30001"},
             {"id": "A9", "name": "לקוח A1", fd.AC["terms"]: "", fd.AC["hash_key"]: "30003"}]
    part, _v, _r = run([], [inv(50600, card="30003"), rcpt(80600, "11800", ["50600"], card="30003")], rows, accounts=other)
    assert part["marks"] == {}
    # an Account with no key names no card: nothing is certain
    part, _v, _r = run([], [inv(50600), rcpt(80600, "11800", ["50600"])], rows,
                       accounts=[{"id": "A1", "name": "לקוח A1", fd.AC["hash_key"]: ""}])
    assert part["marks"] == {}


def test_more_than_the_invoice_or_one_payment_recorded_twice_is_not_certain():
    rows = [unpaid(1, "50600")]
    assert ids([inv(50600), rcpt(80600, "11800", ["50600"]), rcpt(80601, "50", ["50600"])], rows) == []
    # FR-A2: two receipts of one amount on one day, each half: a payment recorded twice, or two halves - not certain
    assert ids([inv(50600), rcpt(80600, "5900", ["50600"]), rcpt(80601, "5900", ["50600"])], rows) == []
    assert ids([inv(50600), rcpt(80600, "5900", ["50600"]), rcpt(80601, "5900", ["50600"], day="2026-11-21")], rows) == [
        row_id(rows, 0)]


def test_before_the_window_of_b2b_charge_nothing_counts_fr_7():
    rows = [unpaid(1, "50600")]
    assert ids([inv(50600, day="2025-11-26"), rcpt(80600, "11800", ["50600"])], rows) == []
    assert ids([inv(50600, day="2025-11-27"), rcpt(80600, "11800", ["50600"], day="2025-12-01")], rows) == [row_id(rows, 0)]


def test_a_receipt_that_names_a_number_of_another_kind_pays_nothing():
    """A receipt that names a proforma, a credit or another receipt beside the invoice: what it pays is not certain."""
    rows = [unpaid(1, "50600")]
    for other in (doc(40520, doc_type=78, card="30001", name="חברה בדויה"),
                  doc(80599, doc_type=31, card="30001", name="חברה בדויה")):
        n = other["doc_number"]
        assert ids([inv(50600), other, rcpt(80600, "11800", ["50600", n])], rows) == [], n
    # a number no document of the copy carries (a cheque's, a bank's) is not a document: it is not read
    assert ids([inv(50600), rcpt(80600, "11800", ["50600", "77777"])], rows) == [row_id(rows, 0)]
