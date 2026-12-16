"""Hostile review of FR-D3 as a mark (e9cdd51: app/desk/b2b_paid.py, laid by app/desk/books.py `compute` and `merge`).

Each test here fails against the code as it stands and proves one finding: a path where "חשבשבת: שולם" appears while the
books do not prove that the charge was paid in full, or where the desk says two things of one charge. Fixtures are
synthetic, built with the feature's own helpers: invented names, no ID number."""
from __future__ import annotations

from datetime import timedelta

import pytest

from app.desk import b2b_paid as bp
from app.desk import books as db
from app.desk import view as fd
from app.desk.reading import AC
from app.recon.cards import account_keys_of
from tests.desk_fixtures import TODAY, reading_of, snap
from tests.test_desk_b2b_paid import ACCOUNTS, KEYS, ids, inv, laid, marked, rcpt, row_id, run, unpaid
from tests.test_desk_books import AS_OF, CFG, FakeCopy, Tick, copy, doc, holder
from tests.test_desk_page import NODE, drive

DUE_TODAY = "2026-11-09"   # tests/desk_fixtures.TODAY: "חויב, ממתין לפירעון", no task by its state


def b2_row(merged: dict, item_id: str) -> dict:
    return next(r for r in merged["b2b"]["rows"] if r["id"] == item_id)


def kinds(part: dict) -> list:
    return [m["kind"] for ms in part["marks"].values() for m in ms]


# ---- 1. FR-L11: a receipt that names several invoices pays none of them unless its amount is theirs together -------------
@pytest.mark.parametrize("other, names", [
    # the second invoice it names is on a card a masked key names (a card keyed by a ח.פ): whose it is, is not certain
    ([inv(50601, card="#")], ["50600", "50601"]),
    # the second number it names is carried by two valid documents (FR-3): which invoice it is, is not certain
    ([inv(50601), inv(50601, card="30002")], ["50600", "50601"]),
    # the second invoice it names is another Account's
    ([inv(50601, card="30003")], ["50600", "50601"]),
    # it also names a range longer than RANGE_MAX (the copy keeps ranges up to 1,000), which holds 50601 of the same card
    ([inv(50601)], ["50600", "50601-50700"]),
], ids=["masked_card", "ambiguous_number", "another_account", "long_range"])
def test_a_receipt_naming_two_invoices_never_pays_the_one_left_its_whole_amount(other, names):
    """The receipt names 50600 and 50601 and its amount (11,800) is not theirs together. The rule (module docstring 2;
    the legend: "קבלה שמציינת כמה חשבוניות נספרת רק כשהסכום שלה שווה לסכום כולן"): how it was split is the bookkeeper's,
    and it pays none of them. The code drops every named number that fails a check before it counts them, so the receipt
    is read as naming 50600 alone and pays it in full."""
    rows = [unpaid(1, "50600")]
    docs = [inv(50600, total="11800")] + other + [rcpt(80600, "11800", names)]
    assert ids(docs, rows) == []


# ---- 2. the charge, not only its invoice ---------------------------------------------------------------------------------
@pytest.mark.parametrize("rows, invoice_total", [
    # a charge of 10,000 (11,800 with VAT) that cites one paid invoice of 5,000 (5,900 with VAT): half of it
    ([unpaid(1, "50600", amount="10000", due=DUE_TODAY)], "5900"),
    # two charges of 10,000 that cite one paid invoice of 10,000 (FR-C1's 63109: one invoice cited by two rows is a gap)
    ([unpaid(1, "50600", amount="10000", due=DUE_TODAY), unpaid(2, "50600", amount="10000", due=DUE_TODAY)], "11800"),
], ids=["invoice_covers_half_the_charge", "one_invoice_two_charges"])
def test_the_books_say_a_charge_was_paid_only_when_its_invoices_bill_it(rows, invoice_total):
    """b2b_paid never compares a row's "סכום לחיוב (ללא מע\"מ)" with what its invoices bill (FR-D1: the rows citing a
    document sum to its total_excl). Both rows here are marked "לפי חשבשבת החיוב שולם", and beside "יתרה פתוחה" the page
    says 10,000 or 20,000 "שולמו לפי חשבשבת" where the books hold 5,000 or 10,000 paid."""
    docs = [inv(50600, total=invoice_total), rcpt(80600, invoice_total, ["50600"])]
    merged, _v = laid(docs, rows)
    paid_excl = sum(d["total_excl"] for d in docs if d["doc_type"] == 1)
    assert merged["b2b"]["books"]["open_paid"]["money"] <= paid_excl


# ---- 3. a document the books answered "not found" proves nothing -------------------------------------------------------
@pytest.mark.parametrize("cited, docs", [
    ("63000", [inv(63000, doc_type=2, missing=True)]),                                  # the invoice-receipt itself
    ("50600", [inv(50600, missing=True), rcpt(80600, "11800", ["50600"])]),             # the invoice
    ("50600", [inv(50600), rcpt(80600, "11800", ["50600"], missing=True)]),             # the only receipt
], ids=["invoice_receipt", "invoice", "receipt"])
def test_a_document_the_books_answered_not_found_proves_no_payment(cited, docs):
    """A document that answered "not found" stays in the copy until a person confirms it gone (spec §4.2.5), and every
    other proof of the desk refuses it: A1's `document_missing`, the students' "חשבשבת: שולם" (`receipt_unpaid_facts`:
    "not answered 'not found'"), the receipts' "הופקה בחשבשבת". FR-D3 counts it as payment."""
    assert ids(docs, [unpaid(1, cited)]) == []


# ---- 4. a credit or a cancellation that names the document -------------------------------------------------------------
@pytest.mark.parametrize("undone", [
    dict(doc(63001, total="-11800", doc_type=2, card="30001", name="חברה בדויה"), refs_in_text=["63000"]),   # FR-4
    dict(doc(70400, total="11800", doc_type=3, card="30001", name="חברה בדויה"), refs_in_text=["63000"]),    # a credit
], ids=["negative_invoice_receipt", "credit_note"])
def test_an_invoice_receipt_the_books_cancelled_in_full_does_not_pay_itself(undone):
    """Invoice-receipt 63000 of 11,800 and, on its card, a document of 11,800 that cancels it and names it (how a credit
    names what it cancels: app/books/parse.py). The legend: "תשלום חלקי, קבלה בלי מספר חשבונית וזיכוי לא מסמנים"; the
    module: "a part credited ... is the bookkeeper's ... never a guess here". Rule 1 never looks: it is "paid in full"."""
    assert ids([inv(63000, doc_type=2), undone], [unpaid(1, "63000")]) == []


def test_a_receipt_the_books_cancelled_pays_nothing():
    """Receipt 80600 of 11,800 names 50600, and receipt 80601 of -11,800 - its cancellation, which copies its remark -
    names it too. The receipts that name 50600 net to nothing ("paid in full means the receipts naming an invoice cover
    its total"), but the code skips a receipt below zero instead of counting it, and 80600 alone pays 50600 in full."""
    docs = [inv(50600), rcpt(80600, "11800", ["50600"]), rcpt(80601, "-11800", ["50600", "80600"])]
    assert ids(docs, [unpaid(1, "50600")]) == []


# ---- 5. whose charge it is ---------------------------------------------------------------------------------------------
def test_a_charge_that_cites_another_accounts_invoice_is_not_told_it_was_paid():
    """FR-D1: each number a B2B Charge row cites must be a document on one of its Account's cards. A row of the Account
    "לקוח A1" (card 30001; its deal's payer is A1 too) cites 50600 - another Account's invoice, on card 30003, which that
    Account paid. The mark tells A1's charge "לפי חשבשבת החיוב שולם": nothing compares the invoice's card with the row's."""
    keys = {"30001": ["לקוח A1"], "30003": ["חברה אחרת"]}
    docs = [inv(50600, card="30003"), rcpt(80600, "11800", ["50600"], card="30003")]
    rows = [unpaid(1, "50600")]                      # its "חברה" is A1 (tests/desk_fixtures.b2), named "לקוח A1"
    # (since the fix the cards are the row's own Account's, from the desk's reading: A1 holds 30001, 30002)
    part, view, _r = run([], docs, rows, keys=keys)
    assert b2_row(view, row_id(rows, 0))["account"] == "לקוח A1"
    assert kinds(part) == []


def test_two_accounts_that_share_a_name_are_not_one_customer():
    """"Same customer: the same card, or two cards one Account names" (the legend: "בכרטיס של אותה חברה"). `keys` holds
    each card's Accounts by NAME and `same_customer` intersects the names, so two Accounts with one name (two branches,
    a duplicate) are one customer: a receipt on the second Account's card pays the first one's invoice."""
    accounts = [{"id": "901", "name": "רשת בדויה", AC["hash_key"]: "30001"},
                {"id": "902", "name": "רשת בדויה", AC["hash_key"]: "30003"}]
    docs = [inv(50600, card="30001"), rcpt(80600, "11800", ["50600"], card="30003")]
    assert ids(docs, [unpaid(1, "50600")], account_keys_of(accounts)) == []


def test_an_unknown_payment_label_is_no_claim_that_the_charge_is_unpaid():
    """A payment label the desk does not know may well be paid (app/desk/view.py `_b2b_row`: "an unknown payment may well
    be paid"), and the students' "חשבשבת: שולם" is never of an unknown label (app/desk/books.py UNPAID_STATUSES, the
    review of dfa967b: noise). FR-D3 marks it: 'סטטוס התשלום בשורה "תווית חדשה"'."""
    rows = [unpaid(1, "50600", payment="5")]
    part, view, _r = run([], [inv(50600), rcpt(80600, "11800", ["50600"])], rows, keys=KEYS)
    assert "status_unknown" in b2_row(view, "1")["flags"]
    assert kinds(part) == []


# ---- 6. a held part over a newer reading ------------------------------------------------------------------------------
def test_a_held_mark_never_puts_a_charge_marked_paid_since_into_tasks():
    """Chava presses "סימון שולם" on the marked charge; the next reading has it "שולם" while the copy is not whole (ids
    wait in books_retry), so the part shown is the last whole one, `held`, computed on the reading before. merge lays its
    mark on the row as it is now: the paid charge says 'סטטוס התשלום בשורה "לא שולם"', joins "לטיפול" (`books_task`,
    `tasks_extra`) and stays there until the copy is whole again."""
    docs = [inv(50600), rcpt(80600, "11800", ["50600"], day="2026-11-20")]
    before = [unpaid(1, "50600", due=DUE_TODAY)]
    after = [unpaid(1, "50600", payment="1", due=DUE_TODAY)]
    store, tick = FakeCopy(copy(docs)), Tick()
    b = holder(store, keys=KEYS, clock=tick, now=lambda: AS_OF + timedelta(minutes=30))
    r1 = reading_of(snap([], before, accounts=ACCOUNTS), 1)
    ok = b.answer(CFG, r1, fd.build_view(r1, TODAY))
    assert ok["state"] == "ok" and set(ok["marks"]) == {row_id(before, 0)}
    store.snapshot = copy(docs, last_run_id=8, retry_waiting=1)
    tick.t += db.RUN_CHECK_S + 1
    r2 = reading_of(snap([], after, accounts=ACCOUNTS), 2)
    v2 = fd.build_view(r2, TODAY)
    held = b.answer(CFG, r2, v2)
    assert (held["state"], held["reasons"]) == ("held", ["retry_waiting"])
    merged = db.merge(v2, held)
    row = b2_row(merged, row_id(after, 0))
    assert row["state"] == "paid"
    assert "books_b2b_paid" not in row["flags"] and not row.get("books_task")
    assert row_id(after, 0) not in [r["id"] for r in fd.filter_b2b(merged["b2b"], "tasks", "", "")]
    assert merged["b2b"]["books"]["tasks_extra"]["all"] == 0


# ---- 7. one count of "לטיפול" ----------------------------------------------------------------------------------------
def test_the_aging_by_customer_counts_the_tasks_its_ledger_lists():
    """"לפי לקוח" (the page's table, its total row and its Excel file: view.b2b_customers' `tasks`) counts a company's
    "לטיפול" by state only; the company's "לטיפול" tile and list (tasks_extra, filter_b2b) hold the marked charge too."""
    rows = [unpaid(1, "50600", due=DUE_TODAY)]               # "חויב, ממתין לפירעון": a task by its mark only
    merged, _v = laid([inv(50600), rcpt(80600, "11800", ["50600"], day="2026-11-20")], rows)
    listed = fd.filter_b2b(merged["b2b"], "tasks", "A1", "")
    assert [r["id"] for r in listed] == [row_id(rows, 0)]
    assert merged["b2b"]["books"]["tasks_extra"]["by_customer"] == {"A1": 1}
    company = next(c for c in merged["b2b"]["customers"] if c["id"] == "A1")
    assert company["tasks"] == len(listed)


# ---- 8. "לא פער" ----------------------------------------------------------------------------------------------------
def test_retyping_the_same_numbers_in_another_order_keeps_a_dismissed_mark_hidden():
    """The evidence's own contract (app/desk/dismissals.py: "ids and numbers sorted"; mark_evidence sorts `cited`):
    b2b_paid.evidence keeps the numbers in the order typed, so "50601, 50600" brings back what "50600, 50601" hid."""
    docs = [inv(50600), rcpt(80600, "11800", ["50600"]), inv(50601), rcpt(80601, "11800", ["50601"])]
    # (the charge bills what its two invoices bill, 20,000: since the fix a charge is marked only so, FR-D1)
    merged, _v = laid(docs, [unpaid(1, "50600, 50601", amount="20000")])
    mark = b2_row(merged, "1")["books"][0]
    live = [{"id": 1, "kind": bp.KIND, "subject": "1", "evidence": mark["evidence"], "by": 7,
             "at": "2026-11-30T10:00:00+00:00"}]
    again, _v = laid(docs, [unpaid(1, "50601, 50600", amount="20000")], live=live)
    assert not b2_row(again, "1").get("books")


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_the_confirmation_names_only_what_brings_the_mark_back():
    """The confirmation of "לא פער" on this mark is the students' sentence (NAG_SAID.mark): it promises that a change in
    "סכום ששולם" brings the mark back. B2B Charge has a "סכום ששולם (כולל מע\"מ)", and the mark's evidence
    (b2b_paid.evidence) does not hold it: a partly paid charge whose paid amount is retyped stays hidden."""
    docs = [inv(50600), rcpt(80600, "11800", ["50600"])]
    one = marked(docs, [unpaid(1, "50600", payment="0", paid="1000")])["1"]["evidence"]
    other = marked(docs, [unpaid(1, "50600", payment="0", paid="5000")])["1"]["evidence"]
    assert one == other                                    # "סכום ששולם" is not in the evidence
    from tests.test_desk_b2b_paid_page import served
    got = drive(served(), [{"show": {"tab": "b2b", "query": "", "b2": {"state": "open", "view": "list", "customer": "",
                                                                        "open": {"1": True}}}},
                           {"click": [{"nag": "books_b2b_paid:1", "nagFrom": "detail"}]}])
    html = got["steps"][1]["html"]
    box = html[html.index('class="fin-nag-box'):]
    box = box[:box.index("</div>")]
    assert "סכום ששולם" not in box, box


def test_the_details_say_a_receipts_own_amount():
    """A receipt of 17,700.50 that pays 50600 (11,800) and 50601 (5,900) together is said "קבלה 80600 ... על 11,800.00
    ₪" in 50600's sentence: its share, worded as its amount - a receipt Chava will not find so in Hashavshevet."""
    docs = [inv(50600, total="11800"), inv(50601, total="5900"), rcpt(80600, "17700.50", ["50600", "50601"])]
    text = marked(docs, [unpaid(1, "50600")])["1"]["text"]
    assert "קבלה 80600 מ-20.11.2026 על 17,700.50\u00a0₪" in text, text
