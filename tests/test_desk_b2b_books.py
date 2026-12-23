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


def run(raw, docs, accounts=ACCOUNTS, sc_cited=(), not_yet=(), keys=None, elsewhere=()):
    """(the evidence, the proposals, the months) as app/desk/books.py compute makes them."""
    rows = rows_of(raw, accounts)
    books = Books(docs)
    ev = bb.evidence(rows, books, accounts, dict(account_keys_of(accounts), **(keys or {})), sc_cited)
    sides = card_sides(docs, bb.keys_with(dict(account_keys_of(accounts), **(keys or {})), ev))
    cited = set(sc_cited)
    for r in rows:
        cited |= set(bb.refs_of(r)[0])
    fills = bb.proposals(rows, docs, books, ev, cited, elsewhere)
    fills.pop(None)
    months = bb.months(rows, docs, books, ev, lambda d: inv.where_of(d, sides), fills, cited, TODAY,
                       lambda n: n in set(not_yet), bb.keys_with(dict(account_keys_of(accounts), **(keys or {})), ev))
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
    raw = [charge(1, name="קורסי חברה - A784"), charge(2, name="קורסי חברה - A785")]
    docs = [inv1(51929, codes=["A784"]), inv1(51930, codes=["A785"])]
    assert proposed(run(raw, docs)[1]) == {"1": "51929", "2": "51930"}
    # a code of another cohort never goes to it, and a charge's own code wins over an uncoded twin
    assert proposed(run([charge(1, name="A784")], [inv1(51930, codes=["A785"])])[1]) == {}
    assert proposed(run([charge(1, name="A784")], [inv1(51929, codes=["A784"]), inv1(51931)])[1]) == {"1": "51929"}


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


# ---- 2b. FR-D4, the demand day from its invoice (03.12) ------------------------------------------------------------------
def dated(raw, docs, accounts=ACCOUNTS, today=TODAY):
    """FR-D2's proposals to billed charges with FR-D4's days, as app/desk/books.py `b2b_part` makes them: {item id: values}."""
    rows = rows_of(raw, accounts)
    books = Books(docs)
    ev = bb.evidence(rows, books, accounts, account_keys_of(accounts))
    cited = {n for r in rows for n in bb.refs_of(r)[0]}
    fills = bb.proposals(rows, docs, books, ev, cited)
    fills.pop(None)
    fills.update(bb.date_fills(rows, books, ev, fills, today))
    return {i: f["values"] for i, f in fills.items() if f["billed"]}


def test_fr_d4_a_billed_charge_citing_its_invoice_with_no_demand_day_is_proposed_the_invoices_day():
    """The email to Chava of 03.12: "מועד דרישת תשלום: מקלידים בשורה את תאריך החשבונית. בקרוב "פיננסים" יציע אותו לבד"."""
    assert dated([charge(1, invoice="50700", due="")], [inv1(50700, day="2026-11-03")]) == {"1": {"date": "2026-11-03"}}
    # an invoice-receipt is an invoice too
    assert dated([charge(1, invoice="50700", due="")], [inv1(50700, doc_type=2)]) == {"1": {"date": "2026-11-03"}}
    # with the number FR-D2 proposes, one proposal writes both (its window the B2B2C Month when there is no demand day)
    assert dated([charge(1, due="", month="2026-11")], [inv1(50701, day="2026-11-04")]) == {
        "1": {"number": "50701", "date": "2026-11-04"}}
    # a demand day typed: the number alone, as before, and nothing to a charge citing its invoice
    assert dated([charge(1)], [inv1(50701, day="2026-11-04")]) == {"1": {"number": "50701"}}
    assert dated([charge(1, invoice="50700")], [inv1(50700)]) == {}


def test_fr_d4_several_invoices_the_earliest_and_an_invoice_billed_in_parts_each_of_its_charges():
    two = [inv1(50700, excl="6000", day="2026-11-06"), inv1(50701, excl="4000", day="2026-10-28")]
    assert dated([charge(1, invoice="50700, 50701", due="")], two) == {"1": {"date": "2026-10-28"}}
    # one invoice two charges of the company bill in parts: each is proposed its day; one with a demand day keeps it
    split = [charge(1, invoice="50700", amount="6000", due=""), charge(2, invoice="50700", amount="4000", due="")]
    assert dated(split, [inv1(50700)]) == {"1": {"date": "2026-11-03"}, "2": {"date": "2026-11-03"}}
    split[0] = charge(1, invoice="50700", amount="6000", due="2026-11-01")
    assert dated(split, [inv1(50700)]) == {"2": {"date": "2026-11-03"}}


def test_fr_d4_no_day_unless_the_invoices_are_the_charges_beyond_doubt():
    one = [inv1(50700)]
    for kw in ({"amount": "9000"}, {"amount": "11800"}, {"amount": ""}, {"amount": "0"}, {"billing": "1"},
               {"billing": "8"}, {"account": ""}, {"invoice": "ראו מייל 50700"}, {"invoice": "50700, 50799"}):
        assert dated([charge(1, **dict({"invoice": "50700", "due": ""}, **kw))], one) == {}, kw
    for docs in ([inv1(50700, card="30003", name="חברה ב")],                 # another company's card
                 [inv1(50700, day="2026-11-12")],                            # after today
                 [inv1(50700, status=2)],                                    # not a valid document
                 [dict(inv1(50700), missing=True)],                          # the books answered "not found"
                 [inv1(50700, doc_type=3)],                                  # a credit is no invoice
                 [inv1(50700), dict(inv1(50700), stock_id=99)],              # one number, two documents (FR-3)
                 [inv1(50700), credit(50710, "10000", names=["50700"])],     # cancelled by a credit
                 [inv1(50700, day="2025-11-20")]):                           # before the books' window
        assert dated([charge(1, invoice="50700", due="")], docs) == {}, docs
    # the group: a charge of another company citing the same invoice, or one whose amount is not typed - none for either
    other = [charge(1, invoice="50700", amount="6000", due=""), charge(2, invoice="50700", amount="4000", due="",
                                                                       account="A3")]
    assert dated(other, one) == {}
    unknown = [charge(1, invoice="50700", amount="6000", due=""), charge(2, invoice="50700", amount="", due="")]
    assert dated(unknown, one) == {}


def test_fr_d4_with_fr_d2s_number_the_day_only_when_it_is_not_after_today():
    assert dated([charge(1, due="", month="2026-11")], [inv1(50701, day="2026-11-12")]) == {"1": {"number": "50701"}}
    assert dated([charge(1, due="", month="2026-11")], [inv1(50701, day="2026-11-09")]) == {
        "1": {"number": "50701", "date": "2026-11-09"}}


def test_fr_d4_is_laid_only_on_a_charge_that_still_reads_as_it_was_proposed_for():
    rows = rows_of([charge(1, invoice="50700", due=""), charge(2, due="", month="2026-11")])
    alone = {"values": {"date": "2026-11-03"}, "documents": ["50700"]}
    both = {"values": {"number": "50701", "date": "2026-11-04"}, "documents": ["50701"]}
    assert bb.still_proposed(alone, rows[0]) and bb.still_proposed(both, rows[1])
    later = rows_of([charge(1, invoice="50700, 50702", due=""), charge(2, due="2026-11-04", month="2026-11")])
    assert not bb.still_proposed(alone, later[0]) and not bb.still_proposed(both, later[1])
    typed = rows_of([charge(1, invoice="50700", due="2026-11-03")])
    assert not bb.still_proposed(alone, typed[0])
    assert bb.still_proposed({"values": {"number": "50701"}, "documents": ["50701"]}, later[1])


def test_fr_d4_says_the_invoices_and_the_day_and_never_a_name():
    mark = bb.date_mark({"values": {"date": "2026-11-03"}, "documents": ["50700"], "doc": inv1(50700)}, {})
    assert (mark["kind"], mark["chip"], mark["documents"]) == ("books_b2b_date_fill", "תאריך מחשבשבת: 03.11.2026", ["50700"])
    assert mark["text"] == ("באסמכתת חשבונית: חשבונית מס 50700 מ-03.11.2026 על 10,000.00\u00a0₪ ללא מע\"מ, תקפה בכרטיס של החברה "
                            "ובסכום של החיובים שמפנים אליה. מועד דרישת תשלום ריק, ורישום מחשבשבת מעדכן בו את התאריך הזה.")
    two = bb.date_mark({"values": {"date": "2026-10-28"}, "documents": ["50700", "50701"],
                        "doc": inv1(50701, day="2026-10-28")}, {})
    assert two["text"] == ("באסמכתת חשבונית: 50700, 50701, חשבוניות תקפות בכרטיס של החברה ובסכום של החיובים שמפנים "
                           "אליהן; המוקדמת מהן, חשבונית מס 50701, מ-28.10.2026. מועד דרישת תשלום ריק, ורישום מחשבשבת "
                           "מעדכן בו את התאריך הזה.")
    assert "חברה א" not in mark["text"] + two["text"]
    with_day = bb.fill_mark({"values": {"number": "50701", "date": "2026-11-04"}, "doc": inv1(50701, day="2026-11-04")},
                            rows_of([charge(1, due="", month="2026-11")])[0])
    assert with_day["text"].endswith("רישום מחשבשבת מעדכן את המספר באסמכתת חשבונית ואת התאריך שלה במועד דרישת תשלום.")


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
    assert bb.codes_of("A784 בניית אתרים · פתיחת קורס 28.10.26 A783") == {"A784", "A783"}
    assert bb.codes_of("BA784 A7841 A58") == set()


def test_a_students_card_is_never_named_in_a_companys_gap():
    raw = [charge(1, invoice="63001", amount="4000")]
    _e, _f, m = run(raw, [doc(63001, total="4720", excl="4000", doc_type=2, card="20001", name="דנה לוי")])
    g = month(m)["gaps"][0]
    # its number alone: never its kind, day, amount or card (the hostile review of 02.12, 2a)
    assert g["kind"] == "ref_other_card" and g["document"] == {"number": "63001"}


def test_a_card_a_students_row_cites_is_never_a_companys():
    raw = [charge(1, invoice="50700")]
    assert run(raw, [inv1(50700, card="30009"), inv1(50800, card="30009")], sc_cited={"50800"})[0]["extra"] == {}


def test_a_card_its_documents_call_a_students_is_a_companys_only_by_a_tax_invoice():
    # a company's card of invoice-receipts and no proforma: a student's by its documents - a company's by its tax invoice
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


def test_vouchers_card_is_its_accounts_once_its_charges_cite_it():
    """FR-D1 since 03.12 (cards.vouchers_apart; Nadav: the vouchers are B2B Charge rows of משרד הביטחון, "צריך להיות
    במקום אחד"): charges of an Account citing tax invoices on card 10091 at their amounts make the card the Account's by
    evidence, so its month counts those invoices on the books' side beside the charges that bill them. Before, the card was
    apart whatever named it: the month billed the charges with nothing on the books' side and no gap to say why (live,
    03.12: 1,200 in August, 2,300 in September and 1,200 in October of משרד הביטחון). An invoice of the card no charge
    cites is a gap of that Account's month, as any company's; with no charge citing the card it stays apart."""
    docs = [inv1(50831, excl="1200", card="10091", name="שוברים"), inv1(50854, excl="450", card="10091", name="שוברים"),
            inv1(50890, excl="650", card="10091", name="שוברים")]
    raw = [charge(1, invoice="50831", amount="1200", account="A3"), charge(2, invoice="50854", amount="450", account="A3")]
    ev, _f, months = run(raw, docs)
    assert ev["extra"] == {"A3": {"10091"}}
    nov = month(months)
    assert (nov["billed"]["total"], nov["standing"]["count"], nov["standing"]["total"]) == (D("1650"), 3, D("2300"))
    assert gaps(months) == ["doc_no_row"] and nov["difference"] == D("-650")
    _ev, _f, months = run([], docs)
    assert (month(months)["standing"]["count"], gaps(months), month(months)["difference"]) == (0, [], D("0"))


from tests.conftest import needs_pg  # noqa: E402
from tests.test_desk_books import ANALIZA, pg, seed  # noqa: E402,F401 - `pg` is the fixture


@needs_pg
def test_the_desks_snapshot_carries_each_documents_cohort_codes(pg):
    import psycopg

    from app.books.store import BooksStore

    seed(pg, [inv1(51914), inv1(51929), inv1(51930), inv1(51931)])
    with psycopg.connect(pg, autocommit=True) as conn:
        conn.execute("UPDATE books_documents SET remarks = 'פתיחת קורס 28.10.26 A783', details = 'BA784 A7841' "
                     "WHERE stock_id = 51914")
        for move, stock, item in ((1, 51929, "A784 בניית אתרים ואפליקציות"), (2, 51929, "A784 שוב, ו-A786"),
                                  (3, 51930, "קורס מוקלט - שם בדוי"), (4, 51931, "A7850 · XA785")):
            conn.execute("INSERT INTO books_lines (company, move_id, stock_id, item_name) VALUES (%s, %s, %s, %s)",
                         (ANALIZA, move, stock, item))
    got = {d["doc_number"]: d["codes"] for d in BooksStore(pg).desk_snapshot(ANALIZA)["documents"]}
    assert got == {"51914": ["A783"], "51929": ["A784", "A786"], "51930": [], "51931": []}
    # the same as the module's own reading of a text
    assert bb.codes_of("פתיחת קורס 28.10.26 A783 BA784 A7841") == {"A783"}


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
    _e, fills, m = run([charge(1, billing="0", name="A784")], [inv1(50701, codes=["A784"])])
    g = next(g for g in month(m)["gaps"] if g["kind"] == "doc_no_row")
    assert g["offered_to"]["id"] == "1"
    assert bb.shown_gaps([g], {})[0].get("offered_to") is None          # its offer not shown: said as before
    assert bb.shown_gaps([g], fills)[0]["offered_to"]["id"] == "1"



# ---- the hostile review of 02.12: each finding with its test --------------------------------------------------------------
def test_review_1_another_accounts_key_on_the_whole_board_is_never_taken():
    """The reading holds only the charges' Accounts; a key of a company with no charge is on the whole board alone."""
    keys = {"30007": ["חברה ז"]}
    raw = [charge(1, invoice="50700"), charge(2)]
    ev, fills, m = run(raw, [inv1(50700, card="30007", name="חברה ז"), inv1(50701, card="30007", name="חברה ז")], keys=keys)
    assert ev["extra"] == {} and proposed(fills) == {}
    g = next(g for g in month(m)["gaps"] if g.get("row", {}).get("id") == "1")
    assert g["kind"] == "ref_other_company" and g["accounts"] == ["חברה ז"]


def test_review_2b_a_card_of_invoice_receipts_alone_is_never_taken_by_evidence():
    docs = [inv1(63001, card="20005", doc_type=2), inv1(63003, excl="1000", card="20005", doc_type=2),
            inv1(70001, excl="9", card="20005", doc_type=78)]
    ev, _f, m = run([charge(1, invoice="63001")], docs)
    assert ev["extra"] == {}
    assert month(m)["gaps"][0]["kind"] == "ref_other_card" and month(m)["gaps"][0]["document"] == {"number": "63001"}


def test_review_2c_a_number_d4_proposes_to_a_student_is_never_proposed_to_a_company_and_said_back():
    rows, docs = rows_of([charge(1)]), [inv1(50701)]
    books = Books(docs)
    ev = bb.evidence(rows, books, ACCOUNTS, account_keys_of(ACCOUNTS))
    assert bb.proposals(rows, docs, books, ev, set())["1"]["values"] == {"number": "50701"}
    fills = bb.proposals(rows, docs, books, ev, set(), {"50701"})
    assert fills.pop(None) == {"50701"} and fills == {}


def test_review_3_a_cancelled_charge_is_no_evidence_and_bills_nothing():
    raw = [charge(1, invoice="50700", billing="2"), charge(2)]
    ev, fills, _m = run(raw, [inv1(50700, card="30009"), inv1(50701, card="30009")])
    assert ev["extra"] == {} and proposed(fills) == {}
    _e, _f, m = run([charge(1, invoice="50700"), charge(2, invoice="50700", billing="2")], [inv1(50700)])
    assert "amount_differs" not in gaps(m)


def test_review_4_a_charge_not_billed_that_cites_a_standing_invoice_is_a_gap():
    for billing in ("1", "2", "7"):
        _e, _f, m = run([charge(1, invoice="50700", billing=billing)], [inv1(50700)])
        g = month(m)["gaps"]
        assert [x["kind"] for x in g] == ["ref_not_billed"], billing
        assert g[0]["row"]["billing"] == fd.BILLING[billing]
    # its invoice cancelled whole: nothing to say
    _e, _f, m = run([charge(1, invoice="50700", billing="2")], [inv1(50700), credit(70001, "10000", ["50700"])])
    assert "ref_not_billed" not in gaps(m)


def test_review_5_one_card_two_companies_evidence_names_is_neither_companys():
    raw = [charge(1, invoice="50700"), charge(2, invoice="50710", account="A3"), charge(3)]
    docs = [inv1(50700, card="30009"), inv1(50710, card="30009"), inv1(50711, card="30009", day="2026-11-10")]
    ev, fills, _m = run(raw, docs)
    assert ev["extra"] == {} and proposed(fills) == {}


def test_review_6_a_number_not_yet_in_the_copy_hides_no_other_numbers_gap():
    for cell in ("50606, 50698", "50698, 50606"):
        _e, _f, m = run([charge(1, invoice=cell)], [inv1(50606, card="30777")], not_yet={"50698"})
        assert gaps(m) == ["ref_other_card"], cell


def test_review_7a_a_charge_is_in_its_proposed_invoices_month_and_never_lost():
    _e, fills, m = run([charge(1, due="2026-12-05")], [inv1(50701, day="2026-11-20")])
    assert proposed(fills) == {"1": "50701"}
    shown = bb.shown_gaps(month(m)["gaps"], fills)
    assert [g["kind"] for g in shown] == ["billed_no_ref"] and shown[0]["offer"]["number"] == "50701"
    assert m["later"]["count"] == 0


def test_review_7b_a_credit_cancelling_an_invoice_before_the_view_is_a_credit_of_its_month():
    docs = [inv1(50500, day="2025-11-20"), credit(70001, "10000", ["50500"], day="2025-12-10")]
    _e, _f, m = run([], docs)
    assert month(m, "2025-12")["credits"] == {"count": 1, "total": D("10000")}
    assert month(m, "2025-12")["cancelled"]["count"] == 0


def test_review_7c_an_invoice_two_credits_cancel_whole_is_cancelled_by_neither_whatever_the_order():
    docs = [inv1(50701), inv1(50702, excl="3000"), credit(70001, "13000", ["50701", "50702"]),
            credit(70002, "10000", ["50701"])]
    for order in (docs, list(reversed(docs))):
        books = Books(order)
        assert bb.cancelled_pairs(order, books) == {}
        _e, _f, m = run([], order)
        x = month(m)
        assert x["standing"]["total"] == D("13000") and x["cancelled"]["count"] == 0 and x["credits"]["total"] == D("23000")


def test_review_9_an_unreadable_cell_with_no_number_a_masked_card_and_an_amount_of_zero():
    _e, _f, m = run([charge(1, invoice="ראה מייל")], [])
    assert gaps(m) == ["ref_unreadable"]
    _e, _f, m = run([charge(1, invoice="50700")], [inv1(50700, card="#")])
    assert gaps(m) == []                   # whose the card is the desk cannot know: no card gap
    v = rows_of([charge(1, billing="0", amount="0")])[0]
    assert v["actions"] == [] and v["bill_blocked"] == "no_amount"


def test_review_9b_another_accounts_unreadable_cell_naming_the_number_is_no_evidence():
    raw = [charge(1, invoice="50700"), charge(2, invoice="50700 (נובמבר)", account="A3")]
    assert run(raw, [inv1(50700, card="30009")])[0]["extra"] == {}


# ---- Nadav 02.12, "יש המון טקסט": the month's difference, and its gaps in two groups -------------------------------------
def test_the_month_says_its_difference_and_none_within_a_shekel():
    # a charge with no number and no invoice of its own: monday billed 10,000 more than the books issued
    _e, _f, m = run([charge(1), charge(2, invoice="50600")], [inv1(50600)])
    assert month(m)["difference"] == D("10000") and m["totals"]["difference"] == D("10000")
    # an invoice no charge cites: the books issued more - below zero
    _e, _f, m = run([charge(2, invoice="50600")], [inv1(50600), inv1(50702, excl="2500", day="2026-11-06")])
    assert month(m)["difference"] == D("-2500")
    # a charge and its invoice within a shekel is rounding, never a difference (FR-D1's tolerance); past it, the whole
    _e, _f, m = run([charge(2, invoice="50600")], [inv1(50600, excl="10000.37")])
    assert month(m)["difference"] == D("0")
    _e, _f, m = run([charge(2, invoice="50600")], [inv1(50600, excl="10001.50")])
    assert month(m)["difference"] == D("-1.50") and gaps(m) == ["amount_differs"]
    # a month with nothing on either side
    assert month(m, "2026-10")["difference"] == D("0")


def test_the_gaps_split_into_what_a_press_writes_and_what_a_person_checks():
    raw = [charge(1, name="A784"), charge(3, amount="777", name="A999")]
    docs = [inv1(50701, codes=["A784"], day="2026-11-04"), inv1(50702, excl="2500", day="2026-11-06")]
    _e, fills, m = run(raw, docs)
    assert proposed(fills) == {"1": "50701"}
    # laid: charge 1 is "לרישום"; charge 3 (no invoice) and 50702 (no charge) "לבדיקה". The proposed 50701 is said under
    # its charge, never as an invoice no charge cites
    shown = bb.shown_gaps(month(m)["gaps"], fills)
    assert sorted(g["kind"] for g in shown) == ["billed_no_ref", "billed_no_ref", "doc_no_row"]
    assert bb.gap_split(shown) == {"gap_count": 3, "fill_count": 1, "check_count": 2}
    # not laid (dismissed, or computed on another reading): nothing a press writes; 50701 is an invoice no charge cites
    shown = bb.shown_gaps(month(m)["gaps"], {})
    assert bb.gap_split(shown) == {"gap_count": 4, "fill_count": 0, "check_count": 4}


# ---- the hostile review of 02.12 ("less text"): the month's "הפרש" is made of its gaps alone -------------------------------
def test_review_less_text_1_rounding_of_several_pairs_is_no_difference():
    raw = [charge(1, invoice="50601", name="A"), charge(2, invoice="50602", name="B"), charge(3, invoice="50603", name="C")]
    docs = [inv1(50601, excl="10000.60"), inv1(50602, excl="10000.60", day="2026-11-04"),
            inv1(50603, excl="10000.60", day="2026-11-05")]
    _e, _f, m = run(raw, docs)
    assert gaps(m) == [] and month(m)["difference"] == D("0")


def test_review_less_text_1b_the_totals_are_the_months_differences():
    raw = [charge(1, invoice="50601", name="A", due="2026-11-05"), charge(2, invoice="50602", name="B", due="2026-10-05"),
           charge(3, invoice="50603", name="C", due="2026-09-05")]
    docs = [inv1(50601, excl="10000.90", day="2026-11-03"), inv1(50602, excl="10000.90", day="2026-10-03"),
            inv1(50603, excl="10000.90", day="2026-09-03")]
    _e, _f, m = run(raw, docs)
    assert [month(m, x)["difference"] for x in ("2026-11", "2026-10", "2026-09")] == [D("0")] * 3
    assert m["totals"]["difference"] == D("0")
    # one charge billing two invoices within their tolerance (FR-D1: a shekel per document) is no difference either
    _e, _f, m = run([charge(1, invoice="50601, 50602", amount="20001.80")],
                    [inv1(50601, excl="10000"), inv1(50602, excl="10000", day="2026-11-04")])
    assert gaps(m) == [] and month(m)["difference"] == D("0")


def test_review_less_text_2_what_no_gap_says_is_no_difference():
    # a charge billing invoices of two months (it balances): neither month has a difference
    _e, _f, m = run([charge(1, invoice="50601, 50602", amount="20000")],
                    [inv1(50601, excl="10000", day="2026-10-20"), inv1(50602, excl="10000", day="2026-11-03")])
    assert gaps(m) == gaps(m, "2026-10") == []
    assert (month(m, "2026-10")["difference"], month(m)["difference"]) == (D("0"), D("0"))
    # a billed charge with its amount left empty: in no sum, so in no difference
    _e, _f, m = run([charge(1, invoice="50601", amount="")], [inv1(50601, excl="10000")])
    assert gaps(m) == [] and month(m)["difference"] == D("0")
    # a number not yet in the copy is no gap (the legend), so no difference
    _e, _f, m = run([charge(1, invoice="50602")], [], not_yet=["50602"])
    assert gaps(m) == [] and month(m)["difference"] == D("0")


def test_review_less_text_3_a_cancellation_recorded_on_both_sides_is_no_gap():
    # monday: +10,000 citing the invoice and its credit row -10,000 citing the credit that cancels it whole; the books:
    # the invoice and that credit. Both sides are net zero: no gap, no difference
    raw = [charge(1, invoice="50601", name="A"), charge(2, invoice="70501", amount="-10000", name="B")]
    docs = [inv1(50601, excl="10000"), credit(70501, "10000", names=["50601"])]
    _e, _f, m = run(raw, docs)
    assert gaps(m) == [] and month(m)["difference"] == D("0")
    # without monday's credit row the charge still bills an invoice the books cancelled: a gap, and its share
    _e, _f, m = run([charge(1, invoice="50601", name="A")], docs)
    assert gaps(m) == ["ref_cancelled"] and month(m)["difference"] == D("10000")


def test_review_less_text_every_gap_says_its_share_once():
    # a proposal and its invoice are one share (the charge's), never the invoice's again; an invoice of another company's
    # card the charge cites is the charge's share less that invoice; a charge not billed citing a standing invoice is
    # the books' side only
    raw = [charge(1, name="A784"), charge(2, invoice="50703", amount="7000", name="X"),
           charge(3, invoice="50704", amount="3000", billing="0", name="Y")]
    accounts = ACCOUNTS + [{"id": "A2", "name": "חברה ב", fd.AC["terms"]: "", fd.AC["hash_key"]: "30002"}]
    docs = [inv1(50701, codes=["A784"], day="2026-11-04", excl="10000.40"), inv1(50703, excl="7000", card="30002",
            name="חברה ב"), inv1(50704, excl="3000", day="2026-11-08")]
    _e, fills, m = run(raw, docs, accounts=accounts)
    assert proposed(fills) == {"1": "50701"}
    # the proposed invoice is still a raw gap here (shown_gaps says it under its charge), its share nothing
    assert sorted(gaps(m)) == ["billed_no_ref", "doc_no_row", "ref_not_billed", "ref_other_company"]
    # 10,000 - 10,000.40 (rounding: none) + 7,000 - 7,000 (none) - 3,000; billed less standing would say -3,000.40
    assert month(m)["difference"] == D("-3000")


# ---- the scan of 22.12 (FIN02-1): a charge's money and a document's are said once in a month's "הפרש" -----------------
def _diff(raw, docs, m="2026-11", **kw):
    _e, _f, months = run(raw, docs, **kw)
    x = month(months, m)
    return x, months["totals"]["difference"]


def test_scan_2212_a_cancelled_row_citing_the_billed_charges_invoice_leaves_the_difference_alone():
    # the fixture of test_review_3: billed 10,000 against a standing 10,000; the cancelled row is still said, with no share
    x, total = _diff([charge(1, invoice="50700", name="new"), charge(2, invoice="50700", billing="2", name="old")],
                     [inv1(50700)])
    assert x["billed"]["total"] == x["standing"]["total"] == D("10000")
    assert [(g["kind"], g["row"]["id"]) for g in x["gaps"]] == [("ref_not_billed", "2")]
    assert x["difference"] == 0 and total == 0


def test_scan_2212_two_charges_not_billed_citing_one_invoice_say_it_once():
    x, total = _diff([charge(i, invoice="50700", amount="5000", billing="1", name="c%d" % i) for i in (1, 2)],
                     [inv1(50700)])
    assert [g["kind"] for g in x["gaps"]] == ["ref_not_billed", "ref_not_billed"]
    assert x["billed"]["total"] == 0 and x["standing"]["total"] == D("10000")
    assert x["difference"] == D("-10000") and total == D("-10000")


def test_scan_2212_two_companies_billing_one_invoice_in_parts_balance():
    # A1 and A3 bill half each of one invoice on A1's card: the card is not A3's (a gap), and nothing is missing
    x, total = _diff([charge(1, invoice="50700", amount="5000", name="a"),
                      charge(2, invoice="50700", amount="5000", account="A3", name="b")], [inv1(50700)])
    assert x["billed"]["total"] == x["standing"]["total"] == D("10000")
    assert [(g["kind"], g["row"]["id"]) for g in x["gaps"]] == [("ref_other_company", "2")]
    assert x["difference"] == 0 and total == 0


def test_scan_2212_three_charges_citing_one_invoice_of_another_companys_card_balance():
    accounts = ACCOUNTS[:1] + [{"id": "A2", "name": "חברה ב", fd.AC["terms"]: "", fd.AC["hash_key"]: "30002"}] + ACCOUNTS[2:]
    x, total = _diff([charge(i, invoice="50703", amount="10000", name="c%d" % i) for i in (1, 2, 3)],
                     [inv1(50703, excl="30000", card="30002", name="חברה ב")], accounts=accounts)
    assert x["billed"]["total"] == x["standing"]["total"] == D("30000")
    assert [g["kind"] for g in x["gaps"]] == ["ref_other_company"] * 3
    assert x["difference"] == 0 and total == 0


def test_scan_2212_a_billed_part_and_a_part_not_billed_of_one_invoice_say_what_is_not_billed():
    # 4,000 billed and 6,000 not billed yet of one invoice of 10,000: the month lacks the 6,000, not the whole invoice
    x, total = _diff([charge(1, invoice="50700", amount="4000", name="a"),
                      charge(2, invoice="50700", amount="6000", billing="1", name="b")], [inv1(50700)])
    assert x["billed"]["total"] == D("4000") and x["standing"]["total"] == D("10000")
    assert [(g["kind"], g["row"]["id"]) for g in x["gaps"]] == [("ref_not_billed", "2")]
    assert x["difference"] == D("-6000") and total == D("-6000")


def test_scan_2212_an_amount_gap_and_a_row_not_billed_of_one_invoice_are_one_share():
    # 6,000 billed and 4,000 not billed against an invoice of 9,000: two lines, and together billed less standing
    x, total = _diff([charge(1, invoice="50700", amount="6000", name="a"),
                      charge(2, invoice="50700", amount="4000", billing="1", name="b")], [inv1(50700, excl="9000")])
    assert sorted(g["kind"] for g in x["gaps"]) == ["amount_differs", "ref_not_billed"]
    assert x["difference"] == D("-3000") and total == D("-3000")


def test_scan_2212_a_cancelled_row_joining_two_billed_charges_through_their_invoices_balances():
    x, total = _diff([charge(1, invoice="50700", name="a"), charge(2, invoice="50702", amount="4000", name="b"),
                      charge(3, invoice="50700, 50702", billing="2", name="old")],
                     [inv1(50700), inv1(50702, excl="4000", day="2026-11-09")])
    assert x["billed"]["total"] == x["standing"]["total"] == D("14000")
    assert [g["kind"] for g in x["gaps"]] == ["ref_not_billed", "ref_not_billed"]
    assert x["difference"] == 0 and total == 0


def test_scan_2212_what_one_row_said_alone_it_still_says():
    # guards, true before the fix too: one row not billed citing invoices of two months says each in its own month ...
    raw = [charge(1, invoice="50700, 50702", billing="1")]
    docs = [inv1(50700), inv1(50702, excl="4000", day="2026-10-05")]
    x, total = _diff(raw, docs)
    assert x["difference"] == D("-10000") and total == D("-14000")
    assert _diff(raw, docs, m="2026-10")[0]["difference"] == D("-4000")
    # ... and charges whose only gap is their amount keep it: billed less what the documents bill
    x, total = _diff([charge(1, invoice="50700", amount="5000", name="a"), charge(2, invoice="50700", amount="4000", name="b")],
                     [inv1(50700)])
    assert [g["kind"] for g in x["gaps"]] == ["amount_differs"] and x["difference"] == D("-1000") == total
    # ... and a set billed in two months keeps each month's own money: the row not billed is said in its invoice's month
    x, _t = _diff([charge(1, invoice="50702", amount="4000", name="a"), charge(2, invoice="50700, 50702", billing="1", name="b")],
                  [inv1(50700), inv1(50702, excl="4000", day="2026-10-05")], m="2026-11")
    assert x["difference"] == D("-10000")


def test_scan_2212_a_months_difference_is_billed_less_standing_whenever_its_gaps_say_all_of_it():
    """An oracle from the month's own columns. With every document a company's standing invoice of one month and every
    amount typed, each shekel of billed less standing is some line's: a charge with no invoice, an invoice with no
    billed charge, an amount that differs. So the gaps' shares must add up to it, however the charges share numbers."""
    import random
    rnd = random.Random(2212)
    numbers = ["50700", "50702", "50704"]
    shared = 0
    for case in range(400):
        docs = [inv1(int(n), excl=str(rnd.choice((3000, 4000, 9000, 10000))), card=rnd.choice(("30001", "30003")),
                     name="חברה") for n in numbers[:rnd.randint(1, 3)]]
        held = [str(d["number"]) for d in docs] if "number" in docs[0] else numbers[:len(docs)]
        raw = []
        for i in range(1, rnd.randint(1, 4) + 1):
            cites = rnd.sample(held, rnd.randint(0, len(held)))
            raw.append(charge(i, invoice=", ".join(cites), amount=str(rnd.choice((3000, 4000, 5000, 6000, 10000))),
                              billing=rnd.choice(("6", "6", "1", "2")), account=rnd.choice(("A1", "A2")), name="c%d" % i))
        cited = [n for r in raw for n in bb.refs_of({"invoice": r[fd.B2["invoice"]]})[0]]
        shared += len(cited) != len(set(cited))
        x, total = _diff(raw, docs)
        assert x["difference"] == x["billed"]["total"] - x["standing"]["total"] == total, (case, raw, docs, x["gaps"])
    assert shared > 100      # the charges do share numbers in these readings
