"""The companies' charges against the books (Nadav 02.12; app/desk/b2b_books.py): each rule of the module's docstring with
its test - the customer's cards by evidence (ADR-0086 §1-§3, never by a name and never another Account's key), FR-D2's one
number for a billed charge with none (the window, the cohort code, one candidate held by no other charge), the pairs a
credit cancels whole, and the months in two sides with every gap in its closed word. Fixtures are synthetic: invented
names, no ID number."""
from __future__ import annotations

from collections import Counter
from datetime import date
from decimal import Decimal

from app.desk import b2b_books as bb
from app.desk import invoices as inv
from app.desk import view as fd
from app.desk.b2b_paid import Books
from app.recon.cards import account_keys_of, card_sides
from tests.desk_fixtures import TODAY, b2, deal
from tests.test_desk_books import doc

D = Decimal
# A1's key names one card; A2 is another company with its own; A3 has none (ADR-0086 §2: a company of several cards)
ACCOUNTS = [{"id": "A1", "name": "חברה א", fd.AC["terms"]: "", fd.AC["hash_key"]: "30001"},
            {"id": "A2", "name": "חברה ב", fd.AC["terms"]: "", fd.AC["hash_key"]: "30003"},
            {"id": "A3", "name": "משרד בדוי", fd.AC["terms"]: "", fd.AC["hash_key"]: ""}]


def charge(id_, invoice="", amount="10000", billing="6", payment="2", account="A1", due="2026-11-05", name="חיוב",
           month=""):
    r = b2(id_, billing=billing, payment=payment, amount=amount, account=account, due=due, invoice=invoice)
    r["name"] = name
    r[fd.B2["month"]] = month
    return r


def inv1(number, excl="10000", card="30001", day="2026-11-03", codes=(), doc_type=1, name="חברה א", **kw):
    d = doc(number, total=str((D(excl) * D("1.18")).quantize(D("0.01"))), day=day, doc_type=doc_type, card=card,
            name=name, excl=excl, **kw)
    d["refs_in_text"], d["codes"] = [], list(codes)
    return d


def credit(number, excl, names=(), card="30001", day="2026-11-10", doc_type=3):
    d = inv1(number, excl=excl, card=card, day=day, doc_type=doc_type)
    d["refs_in_text"] = list(names)
    return d


def rows_of(raw, accounts=ACCOUNTS):
    rows, _ = fd.build_b2b(raw, [deal("D1", payer="A1")], accounts, TODAY, Counter())
    return rows


def run(raw, docs, accounts=ACCOUNTS, sc_cited=(), not_yet=()):
    """(the evidence, the proposals, the months) as app/desk/books.py compute makes them."""
    rows = rows_of(raw, accounts)
    books = Books(docs)
    ev = bb.evidence(rows, books, accounts, card_sides(docs, account_keys_of(accounts)), sc_cited)
    sides = card_sides(docs, bb.keys_with(account_keys_of(accounts), ev))
    cited = set(sc_cited)
    for r in rows:
        cited |= set(bb.refs_of(r)[0])
    fills = bb.proposals(rows, docs, books, ev, cited)
    months = bb.months(rows, docs, books, ev, lambda d: inv.where_of(d, sides), fills, cited, TODAY,
                       lambda n: n in set(not_yet), bb.keys_with(account_keys_of(accounts), ev))
    return ev, fills, months


def month(months, m="2026-11"):
    return next(x for x in months["months"] if x["month"] == m)


def gaps(months, m="2026-11"):
    return [g["kind"] for g in month(months, m)["gaps"]]


def proposed(fills):
    """FR-D2's proposals on billed charges."""
    return {i: f["values"]["number"] for i, f in fills.items() if f["billed"]}


def offered(fills):
    """The numbers offered to charges not billed yet (Nadav 02.12), for their "סימון חויב"."""
    return {i: f["values"]["number"] for i, f in fills.items() if not f["billed"]}


# ---- 1. the customer's cards by evidence -------------------------------------------------------------------------------
def test_a_card_the_companys_own_charges_cite_at_their_amount_is_its_card():
    ev, _f, _m = run([charge(1, invoice="50700")], [inv1(50700, card="30009")])
    assert ev["extra"] == {"A1": {"30009"}} and ev["cards"]["A1"] == {"30001", "30009"}
    assert bb.keys_with({"30001": ["חברה א"]}, ev) == {"30001": ["חברה א"], "30009": ["חברה א"]}


def test_a_charge_typed_with_vat_is_evidence_too():
    ev, _f, m = run([charge(1, invoice="50700", amount="11800", account="A3")], [inv1(50700, card="30009")])
    assert ev["extra"] == {"A3": {"30009"}}
    assert gaps(m) == ["amount_with_vat"]


def test_no_evidence_when_the_amounts_differ_or_the_number_is_held_twice_or_the_key_is_masked():
    assert run([charge(1, invoice="50700", amount="9000")], [inv1(50700, card="30009")])[0]["extra"] == {}
    twice = [inv1(50700, card="30009"), dict(inv1(50700, card="30010"), stock_id=99)]
    assert run([charge(1, invoice="50700")], twice)[0]["extra"] == {}
    assert run([charge(1, invoice="50700")], [inv1(50700, card="#")])[0]["extra"] == {}


def test_another_accounts_card_is_never_taken_and_its_charge_is_a_gap():
    ev, _f, m = run([charge(1, invoice="50700")], [inv1(50700, card="30003", name="חברה ב")])
    assert ev["extra"] == {}
    g = month(m)["gaps"][0]
    assert g["kind"] == "ref_other_company" and g["accounts"] == ["חברה ב"] and g["number"] == "50700"


def test_one_number_two_companies_cite_is_no_evidence():
    raw = [charge(1, invoice="50700", amount="5000"), charge(2, invoice="50700", amount="5000", account="A3")]
    assert run(raw, [inv1(50700, card="30009")])[0]["extra"] == {}


# ---- 2. FR-D2 ---------------------------------------------------------------------------------------------------------
def test_one_uncited_invoice_of_the_amount_in_the_window_is_proposed():
    _e, fills, m = run([charge(1), charge(2, invoice="50600")], [inv1(50600), inv1(50701, day="2026-11-20")])
    assert proposed(fills) == {"1": "50701"}
    g = month(m)["gaps"][0]
    assert g["kind"] == "billed_no_ref" and g["offer"]["number"] == "50701"
    shown = bb.shown_gaps(month(m)["gaps"], fills)
    assert [g["kind"] for g in shown] == ["billed_no_ref"]     # proposed: said under the charge, not on its own
    # the proposal dismissed, or not laid: the charge has none, and the invoice is one no charge cites
    assert [(g["kind"], "offer" in g) for g in bb.shown_gaps(month(m)["gaps"], {})] == [
        ("billed_no_ref", False), ("doc_no_row", False)]


def test_the_window_45_days_from_the_demand_or_the_b2b2c_month():
    assert proposed(run([charge(1)], [inv1(50701, day="2026-12-20")])[1]) == {"1": "50701"}       # 45 days
    assert proposed(run([charge(1)], [inv1(50701, day="2026-12-21")])[1]) == {}                   # 46
    assert proposed(run([charge(1, due="", month="2026-11")], [inv1(50701)])[1]) == {"1": "50701"}
    assert proposed(run([charge(1, due="", month="2026-10")], [inv1(50701)])[1]) == {}
    assert proposed(run([charge(1, due="")], [inv1(50701)])[1]) == {}                               # no day, no month


def test_a_number_a_row_of_either_board_cites_is_never_proposed():
    assert proposed(run([charge(1)], [inv1(50701)], sc_cited={"50701"})[1]) == {}
    assert proposed(run([charge(1), charge(2, invoice="50701 (נובמבר)")], [inv1(50701)])[1]) == {}   # unreadable, it may name it


def test_one_candidate_held_by_one_charge_only():
    assert proposed(run([charge(1), charge(2)], [inv1(50701)])[1]) == {}                 # two charges, one invoice
    assert proposed(run([charge(1)], [inv1(50701), inv1(50702)])[1]) == {}               # one charge, two invoices


def test_the_cohort_code_links_and_never_contradicts():
    raw = [charge(1, name="קורסי חברה - A584"), charge(2, name="קורסי חברה - A585")]
    docs = [inv1(50929, codes=["A584"]), inv1(50930, codes=["A585"])]
    assert proposed(run(raw, docs)[1]) == {"1": "50929", "2": "50930"}
    # a code of another cohort never goes to it, and a charge's own code wins over an uncoded twin
    assert proposed(run([charge(1, name="A584")], [inv1(50930, codes=["A585"])])[1]) == {}
    assert proposed(run([charge(1, name="A584")], [inv1(50929, codes=["A584"]), inv1(50931)])[1]) == {"1": "50929"}


def test_no_proposal_for_what_is_not_a_billed_charge_with_an_empty_cell_and_an_amount():
    docs = [inv1(50701)]
    assert proposed(run([charge(1, billing="0")], docs)[1]) == {}       # not billed yet: an offer instead (below)
    assert proposed(run([charge(1, billing="2")], docs)[1]) == offered(run([charge(1, billing="2")], docs)[1]) == {}
    assert proposed(run([charge(1, invoice="50600")], docs + [inv1(50600)])[1]) == {}
    assert proposed(run([charge(1, amount="")], docs)[1]) == {}
    assert proposed(run([charge(1, account="")], docs)[1]) == {}


def test_a_cancelled_or_missing_invoice_is_never_proposed():
    assert proposed(run([charge(1)], [inv1(50701), credit(70001, "10000", ["50701"])])[1]) == {}
    assert proposed(run([charge(1)], [inv1(50701, missing=True)])[1]) == {}


def test_a_card_evidence_adds_takes_proposals_too():
    raw = [charge(1, invoice="50700", account="A3"), charge(2, account="A3", amount="2500")]
    _e, fills, _m = run(raw, [inv1(50700, card="30009"), inv1(50702, excl="2500", card="30009")])
    assert proposed(fills) == {"2": "50702"}


# ---- 3. the months in two sides --------------------------------------------------------------------------------------
def test_a_credit_that_cancels_an_invoice_whole_makes_a_pair_said_apart_and_a_part_stays_a_credit():
    docs = [inv1(50701), credit(70001, "10000", ["50701"]), inv1(50702, excl="3000"), credit(70002, "500", ["50702"])]
    books = Books(docs)
    assert bb.cancelled_pairs(docs, books) == {"50701": "70001"}
    _e, _f, m = run([], docs)
    x = month(m)
    assert x["standing"] == {"count": 1, "total": D("3000")}
    assert x["cancelled"] == {"count": 1, "total": D("10000")}
    assert x["credits"] == {"count": 1, "total": D("500")}


def test_a_charge_is_in_its_invoices_month_else_its_demand_else_its_b2b2c_month_else_in_no_month():
    raw = [charge(1, invoice="50600", due="2026-11-02"), charge(2, due="2026-10-05"), charge(3, due="", month="2026-09"),
           charge(4, due="")]
    _e, _f, m = run(raw, [inv1(50600, day="2026-10-28")])
    assert month(m, "2026-10")["billed"]["count"] == 2       # 1 by its invoice's day, 2 by its demand
    assert month(m, "2026-09")["billed"]["count"] == 1
    assert m["no_month"]["billed"]["count"] == 1 and m["no_month"]["gaps"][0]["kind"] == "billed_no_ref"


def test_every_row_gap_in_its_word():
    docs = [inv1(50601), inv1(50602, status=9), inv1(50603), dict(inv1(50603, card="30001"), stock_id=77),
            inv1(50604, doc_type=31), inv1(50605), credit(70005, "10000", ["50605"]), inv1(50606, card="30777"),
            inv1(50607, excl="9000")]
    raw = [charge(1, invoice="50699"), charge(2, invoice="50602"), charge(3, invoice="50603"), charge(4, invoice="50604"),
           charge(5, invoice="50605"), charge(6, invoice="50606", amount="1"), charge(7, invoice="50607"),
           charge(8, invoice="506OO"), charge(9, invoice="50698")]
    _e, _f, m = run(raw, docs, not_yet={"50698"})
    by_row = {g["row"]["id"]: g["kind"] for g in month(m)["gaps"] if g.get("row")}
    assert by_row == {"1": "ref_not_found", "2": "ref_draft", "3": "ref_twice", "4": "ref_not_invoice",
                      "5": "ref_cancelled", "6": "ref_other_card", "7": "amount_differs", "8": "ref_unreadable"}
    assert "9" not in by_row                 # just past the end of its series: the next tick reads it


def test_a_credit_row_bills_its_credit_note_and_is_never_summed_as_billed():
    raw = [charge(1, invoice="70004", amount="-4000")]
    _e, _f, m = run(raw, [credit(70004, "4000")])
    assert gaps(m) == [] and month(m)["billed"]["count"] == 0
    _e, _f, m = run([charge(1, invoice="50601", amount="-4000")], [inv1(50601, excl="4000")])
    assert gaps(m) == ["ref_not_invoice"]


def test_the_books_gaps_an_invoice_no_charge_cites_a_credit_naming_nothing_and_an_outlier():
    docs = [inv1(50701), credit(70001, "2500"), inv1(50702, excl="2500"), inv1(50703, excl="21600000")]
    _e, _f, m = run([], docs, sc_cited={"50702"})
    kinds = gaps(m)
    assert kinds.count("doc_no_row") == 2 and "credit_names_nothing" in kinds and "outlier" in kinds
    g = next(g for g in month(m)["gaps"] if g["kind"] == "credit_names_nothing")
    assert "candidate" not in g              # 50702 is a student's row's: no twin
    _e, _f, m = run([], [inv1(50702, excl="2500"), credit(70001, "2500")])
    g = next(g for g in month(m)["gaps"] if g["kind"] == "credit_names_nothing")
    assert g["candidate"]["number"] == "50702"


def test_the_totals_sum_the_months_and_say_the_gaps():
    _e, _f, m = run([charge(1), charge(2, invoice="50600")], [inv1(50600)])
    assert m["totals"]["billed"] == {"count": 2, "total": D("20000")}
    assert m["totals"]["standing"] == {"count": 1, "total": D("10000")}
    assert m["totals"]["gap_count"] == 1
    assert [x["month"] for x in m["months"]][:2] == ["2026-11", "2026-10"]


def test_every_gap_kind_has_its_words_once():
    assert len(bb.GAP_WORDS) == len(bb.GAPS) and all(bb.GAP_WORDS.values())


def test_codes_are_cohort_codes_only():
    assert bb.codes_of("A584 בניית אתרים · פתיחת קורס 28.10.26 A583") == {"A584", "A583"}
    assert bb.codes_of("BA584 A5841 A58") == set()


def test_a_students_card_is_never_named_in_a_companys_gap():
    raw = [charge(1, invoice="63001", amount="4000")]
    _e, _f, m = run(raw, [doc(63001, total="4720", excl="4000", doc_type=2, card="20001", name="דנה לוי")])
    g = month(m)["gaps"][0]
    assert g["kind"] == "ref_other_card" and g["document"]["card"] == ""


def test_a_card_a_students_row_cites_is_never_a_companys():
    raw = [charge(1, invoice="50700")]
    assert run(raw, [inv1(50700, card="30009"), inv1(50800, card="30009")], sc_cited={"50800"})[0]["extra"] == {}


def test_a_card_its_documents_call_a_students_is_a_companys_only_by_a_tax_invoice():
    # Defence's 10067: invoice-receipts and no proforma, so a student's by its documents - a company's by its tax invoice
    docs = [inv1(50700, card="30009"), inv1(63002, excl="500", card="30009", doc_type=2)]
    assert run([charge(1, invoice="50700")], docs)[0]["extra"] == {"A1": {"30009"}}
    docs = [inv1(63001, card="30009", doc_type=2)]
    assert run([charge(1, invoice="63001")], docs)[0]["extra"] == {}


def test_a_card_found_by_evidence_is_shown_by_its_accounts_name():
    docs = [inv1(50700, card="30009", name="שם אחר בכרטיס"), inv1(50701, card="30001")]
    ev = run([charge(1, invoice="50700")], docs)[0]
    shown = {d["doc_number"]: d["account_name"] for d in bb.named_by_account(docs, ev)}
    assert shown == {"50700": "חברה א", "50701": "חברה א"} and docs[0]["account_name"] == "שם אחר בכרטיס"


# ---- the copy's snapshot: each document's cohort codes, found in the database (no text of the books leaves it) ----------
from tests.conftest import needs_pg  # noqa: E402
from tests.test_desk_books import ANALIZA, pg, seed  # noqa: E402,F401 - `pg` is the fixture


@needs_pg
def test_the_desks_snapshot_carries_each_documents_cohort_codes(pg):
    import psycopg

    from app.books.store import BooksStore

    seed(pg, [inv1(50914), inv1(50929), inv1(50930), inv1(50931)])
    with psycopg.connect(pg, autocommit=True) as conn:
        conn.execute("UPDATE books_documents SET remarks = 'פתיחת קורס 28.10.26 A583', details = 'BA584 A5841' "
                     "WHERE stock_id = 50914")
        for move, stock, item in ((1, 50929, "A584 בניית אתרים ואפליקציות"), (2, 50929, "A584 שוב, ו-A586"),
                                  (3, 50930, "קורס מוקלט - שם בדוי"), (4, 50931, "A5850 · XA585")):
            conn.execute("INSERT INTO books_lines (company, move_id, stock_id, item_name) VALUES (%s, %s, %s, %s)",
                         (ANALIZA, move, stock, item))
    got = {d["doc_number"]: d["codes"] for d in BooksStore(pg).desk_snapshot(ANALIZA)["documents"]}
    assert got == {"50914": ["A583"], "50929": ["A584", "A586"], "50930": [], "50931": []}
    # the same as the module's own reading of a text
    assert bb.codes_of("פתיחת קורס 28.10.26 A583 BA584 A5841") == {"A583"}


def test_a_charge_not_billed_yet_is_offered_the_invoice_the_books_hold_for_its_billed_mark():
    """Nadav 02.12: "סימון חויב" on a charge not billed yet holds the number of the invoice the books already hold for it,
    by FR-D2's own rule - and one invoice two charges could take, billed or not, goes to neither."""
    for billing in ("0", "1", "7", "9"):
        assert offered(run([charge(1, billing=billing)], [inv1(50701)])[1]) == {"1": "50701"}, billing
    # a billed charge claims first: what it could take is never offered to one not billed yet (the live copy of 02.12:
    # a monthly charge's next month took the billed month's invoice, and neither was proposed)
    both = run([charge(1, billing="0"), charge(2)], [inv1(50701)])[1]
    assert offered(both) == {} and proposed(both) == {"2": "50701"}
    two = run([charge(1, billing="0"), charge(2), charge(3)], [inv1(50701)])[1]
    assert offered(two) == {} and proposed(two) == {}       # two billed charges: neither, and not the one not billed
    _e, fills, m = run([charge(1, billing="0", name="A584")], [inv1(50701, codes=["A584"])])
    g = next(g for g in month(m)["gaps"] if g["kind"] == "doc_no_row")
    assert g["offered_to"]["id"] == "1"
    assert bb.shown_gaps([g], {})[0].get("offered_to") is None          # its offer not shown: said as before
    assert bb.shown_gaps([g], fills)[0]["offered_to"]["id"] == "1"
