"""The matches of the customers' cards (FR-L9 restated, 14.12; ADR-0211 in the docs repo): R-B read by year and kept as rows
(app/books/matches.py, app/books/matches_store.py, migrations/010), the route POST /api/books/matches/run and /health's
books.matches. Synthetic data only: two years of two companies' cards and one card keyed by an ID number, every match and
every count written out by hand below - never computed by the code under test."""

import copy
import json
import logging
import re
import time
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import httpx
import psycopg
import pytest

from app import config
from app.books import matches as mt
from app.books.ledger import _ABSENT
from app.books.matches import INVOICE, JOURNAL, OTHER, RECEIPT, CREDIT, MatchBook, MatchRow
from app.books.matches_store import MATCH_TABLES, MatchStore, held_rows
from tests.conftest import KEY, TEST_DATABASE_URL, FakeStore, needs_pg
from tests.test_ledger import DEFINITION, scan, targets
from tests.test_ledger_totals import DEMO, Books, pg, sql  # noqa: F401 - `pg` is the fixture

D = Decimal
SYNC_KEY = "matches-sync-key-0123456789abcdef"
AUTH = {"Authorization": f"Bearer {SYNC_KEY}"}
RUN_URL = "/api/books/matches/run"
# R-B's columns as Chava's External file names them (14.12), in its order
RB_CAPTIONS = ["אסמכתא 1", "מפתח חשבון", "קוד מיון", "סוג תנועה", "חובה שקל", "זכות שקל", "מספר תנועה",
               "מספר התאמה - התאמות בנקים", "מספר התאמה - ניתוח כרטיסים", "תאריך"]
RB_DEFINITION = dict(copy.deepcopy(DEFINITION),
                     columns_params=[{"id": f"COL{i}", "caption": c, "visible": True} for i, c in enumerate(RB_CAPTIONS)])
RB_SECRET = json.dumps(RB_DEFINITION, ensure_ascii=False)
PERSON = "039337423"   # a card keyed by an ID number (valid check digit): never kept, never said
YEARS = [2025, 2026]


def r(day, key, kind, debit="0", credit="0", ref=None, match=None, tn=4001, bank=None, code=106) -> dict:
    """One row as the vendor answers R-B, keyed by caption: a reference and a match number as numbers, none as null."""
    return {"אסמכתא 1": ref, "מפתח חשבון": key, "קוד מיון": code, "סוג תנועה": kind, "חובה שקל": D(debit),
            "זכות שקל": D(credit), "מספר תנועה": tn, "מספר התאמה - התאמות בנקים": bank,
            "מספר התאמה - ניתוח כרטיסים": match, "תאריך": f"{day}T00:00:00.000Z"}


ROWS_2025 = [
    r("2025-12-10", "30001", "חל", debit="11800.40", ref=50101, match=11, tn=84101, bank=97701),  # match 11 pays 50101
    r("2025-12-28", "30001", None, credit="11800.40", match=11, tn=84102),
    r("2025-11-05", "30002", "חל", debit="2950.17", ref=50090, match=0, tn=84103),              # no match (0 is none)
]
ROWS_2026 = [
    r("2026-01-05", "30001", "חל", debit="5900.10", ref=50102, match=12, tn=84201),  # match 12: two invoices, a receipt
    r("2026-01-05", "30001", "חל", debit="3540.20", ref=50103, match=12, tn=84202),
    r("2026-02-01", "30001", None, credit="9440.30", match=12, tn=84203),
    r("2026-02-10", "30001", "חל", debit="2360.50", ref=50104, match=13, tn=84204),  # match 13: closed by a credit note
    r("2026-02-20", "30001", "חז", credit="2360.50", ref=70001, match=13, tn=84205),
    r("2026-03-01", "30002", "חל", debit="1180.60", ref=50105, match=14, tn=84206),  # match 14: closed by a journal line
    r("2026-03-31", "30002", "", credit="1180.60", ref=50105, match=14, tn=84207),   # (which carries the number too)
    r("2026-03-02", "30002", "חל", debit="4720.70", ref=50106, match=15, tn=84208),  # match 15: does not balance
    r("2026-03-20", "30002", None, credit="4000.80", match=15, tn=84209),
    r("2026-04-01", "30001", "חל", debit="590.90", ref=60101, match=16, tn=84210),   # match 16: an invoice-receipt's halves
    r("2026-04-01", "30001", None, credit="590.90", ref=60101, match=16, tn=84211),
    r("2026-04-10", PERSON, "חל", debit="1100.11", ref=50108, match=17, tn=84212),   # a person's card: dropped, counted
    r("2026-04-12", PERSON, None, credit="1100.11", match=17, tn=84213),
    r("2026-05-01", "30002", "חס8", credit="350.13", ref=8, tn=84214),               # a type the rule does not know
    r("2026-05-03", "30001", "חל", debit="1000.12", ref=50109, match=18, tn=84215),  # match 18 pays 50109 ...
    r("2026-05-20", "30001", None, credit="1000.12", match=18, tn=84216),
    r("2026-06-01", "30002", "", debit="500.14", ref=50109, tn=84217),               # ... a number two rows carry (rule 5)
    r("2026-06-15", "30002", "", credit="300.15", ref=123456782, tn=84218),          # a reference of 9 digits: '#'
    r("2026-07-01", "30002", "חל", debit="-100.16", ref=50111, tn=84219),            # a negative invoice row: other
]
ELSEWHERE = [
    r("2024-12-30", "30001", "חל", debit="777.18", ref=50001, match=9, tn=83901),   # before the first year: never read
    r("2026-02-11", "20117", "חל", debit="999.19", ref=50112, match=19, tn=84220, code=105),  # a student's card (105)
]
ROWS = ROWS_2025 + ROWS_2026 + ELSEWHERE
EVERYTHING = targets([{k: v for k, v in x.items() if k not in ("קוד מיון", "תאריך")} for x in ROWS]) | {PERSON}


def kept(x: dict) -> MatchRow:
    """A row as the reading keeps it, written by hand from the fixture."""
    ref = x["אסמכתא 1"]
    match = x["מספר התאמה - ניתוח כרטיסים"]
    return MatchRow(x["מפתח חשבון"], date.fromisoformat(x["תאריך"][:10]), x["סוג תנועה"],
                    None if ref is None else ("#" if abs(ref) > 99_999 else str(ref)), x["חובה שקל"], x["זכות שקל"],
                    match or None)


KEPT_2025 = [kept(x) for x in ROWS_2025]
KEPT_2026 = [kept(x) for x in ROWS_2026 if x["מפתח חשבון"] != PERSON]
KEPT = KEPT_2025 + KEPT_2026
RULE = {"rows": 20, "by_kind": {INVOICE: 9, RECEIPT: 4, CREDIT: 1, JOURNAL: 3, OTHER: 3}, "matches": 7, "balanced": 6,
        "paying": 3, "closing": 2, "moving": 1, "crediting": 1, "invoices_paid": 3, "invoices_on_two_rows": 1}


def same(got, want) -> bool:
    """The same rows, whatever their order (the vendor answers each part by date; the store keeps the run's order)."""
    return len(got) == len(want) and Counter(got) == Counter(want)


def vendor(rows=ROWS, **over) -> Books:
    books = Books(rows=rows)
    for name, value in over.items():
        setattr(books, name, value)
    return books


def read(books, years=YEARS, box_s=60.0, text=RB_SECRET):
    definition, refused = mt._definition(text)
    assert refused is None
    return mt.read(books.client(), definition, years, 106, time.monotonic() + box_s)


def run(books, url, text=RB_SECRET, years=YEARS, box_s=60.0, dry=False):
    return mt.run(books.client(), None if dry else MatchStore(url), DEMO, text, years, 106, time.monotonic() + box_s,
                  trigger="test", dry=dry)


def test_the_fixture_is_what_the_tests_say():
    assert len(KEPT_2025) == 3 and len(KEPT_2026) == 17 and len(KEPT) == RULE["rows"]
    assert sum(1 for x in KEPT if x.match_no) == 15                      # 2 + 13 rows with a match, the person's out
    assert all(not re.fullmatch(r"\d{1,4}", v) for v in EVERYTHING)     # no fixture value a count could pass for
    assert {PERSON, "30001", "50101", "123456782", "11800.4", "11,800.40", "84101", "חס8"} <= EVERYTHING
    assert scan(json.dumps({"x": "a 11800.40 b"}), EVERYTHING) and scan(PERSON, EVERYTHING)   # the scan sees a leak


# ---- one cell, one row -----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("value, got", [
    ("חל", (True, "חל")), (" חז ", (True, "חז")), (None, (True, None)), ("", (True, "")), ("  ", (True, "")),
    (5, (True, "5")), ("חס8", (True, "חס8")), ("x" * 17, (False, None)), ("שורה 123456789", (False, None)),
    (True, (False, None)), (3.5, (False, None)), (_ABSENT, (False, None))])
def test_a_movement_type_is_kept_as_it_came_or_the_row_is_unreadable(value, got):
    assert mt.type_of(value) == got


@pytest.mark.parametrize("value, got", [
    (None, (True, None)), ("", (True, None)), (50101, (True, "50101")), ("50101", (True, "50101")), (0, (True, "0")),
    (99999, (True, "99999")), ("-50101", (True, "-50101")), (Decimal("50101"), (True, "50101")),
    (999999, (True, "#")), ("123456", (True, "#")), ("050101", (True, "#")), (" 050101 ", (True, "#")),
    (1000000, (True, "#")), ("123456782", (True, "#")), ("abc", (False, None)), (_ABSENT, (False, None))])
def test_a_reference_is_a_number_of_five_digits_or_the_mask_never_a_longer_one(value, got):
    """The review of 14.12, finding 7: a reference is kept only as the copy's cleaning would keep a number of its digits
    (MASK_DIGITS: six or more digits are masked unless in a known shape, and a reference has none), judged by the digits as
    they came - "050101" is six digits, never cut short into the five of 50101."""
    assert mt.reference_of(value) == got


@pytest.mark.parametrize("value, got", [
    (None, (True, None)), ("", (True, None)), (0, (True, None)), (12, (True, 12)), ("12", (True, 12)),
    (-1, (False, None)), ("x", (False, None)), (_ABSENT, (False, None))])
def test_a_match_number_is_a_whole_number_and_zero_is_none(value, got):
    assert mt.match_of(value) == got


def test_each_row_is_one_kind_and_nothing_is_guessed():
    kinds = [mt.kind_of(x) for x in KEPT]
    assert kinds == [INVOICE, RECEIPT, INVOICE,                                          # 2025
                     INVOICE, INVOICE, RECEIPT, INVOICE, CREDIT, INVOICE, JOURNAL, INVOICE, RECEIPT,
                     INVOICE, OTHER, OTHER, INVOICE, RECEIPT, JOURNAL, JOURNAL, OTHER]
    # an invoice row needs a document number above zero; a receipt row has no reference and no type
    assert mt.kind_of(MatchRow("30001", date(2026, 1, 1), "חל", "0", D(5), D(0), 1)) == OTHER
    assert mt.kind_of(MatchRow("30001", date(2026, 1, 1), "חל", None, D(5), D(0), 1)) == OTHER
    assert mt.kind_of(MatchRow("30001", date(2026, 1, 1), None, None, D(0), D(0), 1)) == OTHER
    assert mt.kind_of(MatchRow("30001", date(2026, 1, 1), None, None, D(5), D(0), 1)) == OTHER
    assert mt.kind_of(MatchRow("30001", date(2026, 1, 1), "חל", "50101", D(5), D(1), 1)) == OTHER


# ---- the rule --------------------------------------------------------------------------------------------------------------


def test_a_balanced_match_of_invoices_and_receipts_pays_one_with_a_credit_closes_one_with_journal_lines_only_moves():
    book = MatchBook(KEPT)
    got = {k: (m.balanced, m.pays, m.closes, m.moves) for k, m in book.matches.items()}
    assert got == {("30001", 11): (True, True, False, False), ("30001", 12): (True, True, False, False),
                   ("30001", 13): (True, False, True, False), ("30002", 14): (True, False, False, True),
                   ("30002", 15): (False, False, False, False), ("30001", 16): (True, False, True, False),
                   ("30001", 18): (True, True, False, False)}
    assert book.matches[("30001", 12)].invoices() == ["50102", "50103"]
    assert [x.day for x in book.matches[("30001", 12)].receipts()] == [date(2026, 2, 1)]


def test_an_invoice_is_paid_only_on_its_accounts_cards_and_only_when_one_row_carries_its_number():
    book = MatchBook(KEPT)
    row, match = book.paid("50101", {"30001"})
    assert (row.reference, match.number, match.key) == ("50101", 11, "30001")
    assert book.paid("50101", {"30002"}) is None                         # another Account's cards
    assert book.paid("50101", {" 30001 "}) is None                       # the cards come normalized (identity)
    assert book.paid("50109", {"30001"}) is None                         # rule 5: two rows carry 50109
    assert book.paid("50104", {"30001"}) is None and book.paid("50106", {"30002"}) is None   # closed; unbalanced
    assert book.paid("50090", {"30002"}) is None                         # in no match
    assert book.invoices({"30001"}) == ["50101", "50102", "50103", "50109"]
    assert book.invoices({"30002"}) == []
    # rule 4: closed whatever any other row says, and an invoice-receipt's own halves close it (nothing reads that: an
    # invoice-receipt pays itself, app/desk/b2b_paid.py rule 2); rule 4b: a journal line alone moves 50105, never closes it
    assert book.closed({"30001"}) == {"50104", "60101"} and book.closed({"30002"}) == set()
    assert book.closed({"30001", "30002"}) == {"50104", "60101"}


def test_journal_lines_move_an_invoice_only_alone_and_balanced():
    """Rule 4b, read live 14.12: a journal line that closes an invoice moved it, mostly to another customer's card where a
    receipt paid it - so a match of invoices and journal lines only neither closes nor pays. Anything beside them that
    is no journal line (a credit note, a negative invoice row, a type the rule does not know) closes it, as before."""
    day = date(2026, 3, 1)
    inv = MatchRow("30002", day, "חל", "50105", D("1180.60"), D(0), 14)

    def line(debit="0", credit="0", kind="", ref=None):
        return MatchRow("30002", day, kind, ref, D(debit), D(credit), 14)

    def judged(*rows):
        m = MatchBook([inv, *rows]).matches[("30002", 14)]
        return m.balanced, m.pays, m.closes, m.moves

    assert judged(line(credit="1180.60")) == (True, False, False, True)
    assert judged(line(credit="1000.00"), line(credit="180.60")) == (True, False, False, True)      # two lines
    assert judged(line(credit="1180.60"), line(debit="5", credit="5")) == (True, False, False, True)
    assert judged(line(credit="1180.59")) == (False, False, False, False)                           # not balanced
    assert judged(line(credit="1000.00"), line(credit="180.60", kind="חז")) == (True, False, True, False)
    assert judged(line(credit="1280.60"), line(debit="100", kind="חל", ref="50190")) == (True, False, False, True)
    assert judged(line(credit="1080.60"), line(credit="100", kind="חל", ref="50190")) == (True, False, True, False)
    assert judged(line(credit="1000.00"), line(credit="180.60", kind="חס8")) == (True, False, True, False)
    assert MatchBook([inv, line(credit="1180.60")]).closed({"30002"}) == set()
    assert MatchBook([inv, line(credit="1180.60"), MatchRow("30002", day, "חז", "70001", D(0), D(0), 14)]).closed(
        {"30002"}) == {"50105"}


def test_a_match_balances_to_the_agora_and_no_further():
    inv = MatchRow("30001", date(2026, 1, 1), "חל", "50101", D("100.00"), D(0), 5)
    for receipt, balanced in ((D("100.004"), True), (D("99.996"), True), (D("100.005"), False), (D("99.99"), False)):
        m = MatchBook([inv, MatchRow("30001", date(2026, 1, 2), None, None, D(0), receipt, 5)]).matches[("30001", 5)]
        assert (m.balanced, m.pays) == (balanced, balanced), receipt


def test_the_rules_counts_on_the_reading():
    assert mt.counts(KEPT) == RULE


# ---- the reading -------------------------------------------------------------------------------------------------------------


def test_each_year_is_read_whole_and_only_the_card_and_the_years_asked():
    books = vendor()
    reads = read(books)
    assert [y.year for y in reads] == YEARS and all(y.reason is None for y in reads)
    assert same(reads[0].rows, KEPT_2025) and same(reads[1].rows, KEPT_2026)
    assert [y.answer() for y in reads] == [
        {"read": True, "reason": None, "cut": False, "parts": 1, "rows": 3, "matched_rows": 2, "personal_keys": 0},
        {"read": True, "reason": None, "cut": False, "parts": 1, "rows": 17, "matched_rows": 13, "personal_keys": 1}]
    assert books.calls == [(106, 106, "2025-01-01", "2025-12-31"), (106, 106, "2026-01-01", "2026-12-31")]


def test_a_part_that_may_be_cut_is_split_by_months_and_read_whole(monkeypatch):
    monkeypatch.setattr(mt, "SPLIT_AT", 5)
    books = vendor()
    reads = read(books, years=[2026])
    assert reads[0].reason is None and same(reads[0].rows, KEPT_2026)
    # 2026 (19), Jan-Jun (18), Jan-Mar (9), Jan, Feb-Mar (7), Feb, Mar, Apr-Jun (9), Apr, May-Jun (5), May, Jun, Jul-Dec
    assert reads[0].parts == 13 and [c[2:] for c in books.calls][:4] == [
        ("2026-01-01", "2026-12-31"), ("2026-01-01", "2026-06-30"), ("2026-01-01", "2026-03-31"),
        ("2026-01-01", "2026-01-31")]


def test_one_month_that_may_be_cut_refuses_the_year_and_keeps_nothing(monkeypatch):
    monkeypatch.setattr(mt, "SPLIT_AT", 3)                               # February holds 3 rows
    reads = read(vendor(), years=[2026])
    assert (reads[0].reason, reads[0].cut) == ("cut", True)
    monkeypatch.setattr(mt, "SPLIT_AT", 900)
    monkeypatch.setattr(mt, "MAX_PARTS", 0)
    assert read(vendor(), years=[2026])[0].reason == "cut"


def test_a_row_that_cannot_be_read_refuses_its_year_and_says_the_field():
    for cell, value, field in (("מספר התאמה - ניתוח כרטיסים", "x", "match"), ("סוג תנועה", "שורה 123456789", "type"),
                               ("אסמכתא 1", "abc", "reference"), ("חובה שקל", "abc", "debit"),
                               ("מפתח חשבון", None, "key")):
        rows = copy.deepcopy(ROWS)
        rows[4][cell] = value                                            # a 2026 row (50103's)
        reads = read(vendor(rows))
        assert reads[0].reason is None and reads[1].reason == "unreadable", field
        assert reads[1].answer()["unreadable"] == {field: 1} and reads[1].rows == [], field
    rows = copy.deepcopy(ROWS)
    rows[4]["תאריך"] = "יום שני"                                        # no date: the vendor's cut never drops it
    reads = read(vendor(rows))
    assert [(y.reason, y.answer().get("unreadable")) for y in reads] == [("unreadable", {"date": 1})] * 2


def test_a_row_outside_the_card_or_the_year_asked_refuses_the_year():
    reads = read(vendor(ignore={"sort"}))
    assert reads[0].reason is None and reads[1].reason == "outside" and reads[1].answer()["outside"] == 1
    assert read(vendor(ignore={"date"}))[0].reason == "outside"


def test_columns_the_rule_reads_are_needed():
    data = copy.deepcopy(RB_DEFINITION)
    data["columns_params"] = [c for c in data["columns_params"] if c["caption"] != "מספר התאמה - ניתוח כרטיסים"]
    rows = [{k: v for k, v in x.items() if k != "מספר התאמה - ניתוח כרטיסים"} for x in ROWS]
    reads = read(vendor(rows), text=json.dumps(data, ensure_ascii=False))
    assert [y.reason for y in reads] == ["columns", "columns"]


def test_a_year_with_no_row_is_read_and_empty_in_both_of_the_vendors_forms():
    for empty in ("error", "status"):
        reads = read(vendor(ROWS_2026, empty=empty))
        assert reads[0].reason is None and reads[0].rows == [] and reads[0].parts == 1, empty


def test_a_vendor_failure_or_the_box_refuses_and_the_rest_wait():
    reads = read(vendor(fail=httpx.Response(500, text="boom")))
    assert [y.reason for y in reads] == ["wizcloud", "wizcloud"] and reads[0].answer()["kind"] == "http_error"
    reads = read(vendor(), box_s=0.0)
    assert [y.reason for y in reads] == ["out_of_time", "out_of_time"]


def test_a_card_that_may_be_a_persons_is_dropped_counted_and_never_said(caplog):
    caplog.set_level(logging.DEBUG)
    reads = read(vendor())
    assert reads[1].answer()["personal_keys"] == 1 and all(x.key != PERSON for x in reads[1].rows)
    said = json.dumps([y.answer() for y in reads], ensure_ascii=False) + repr(reads) + repr(reads[1].rows)
    assert scan(said, EVERYTHING) == [] and scan(caplog.text, EVERYTHING) == []


def test_years_from_the_first_to_this_one():
    assert mt.years_of(date(2026, 12, 14), 2025) == [2025, 2026]
    assert mt.years_of(date(2027, 1, 1), 2025) == [2025, 2026, 2027]
    assert mt.years_of(date(2024, 6, 1), 2025) == [2025]


def test_the_definition_is_the_secret_whole_with_its_limit():
    assert mt.definition_state("") == "missing" and mt.definition_state(RB_SECRET) == "set"
    assert mt.definition_state("{not json") == "bad"
    assert mt.definition_state(json.dumps(dict(RB_DEFINITION, limit=""), ensure_ascii=False)) == "bad"
    assert mt.run(None, None, DEMO, "", YEARS, 106, time.monotonic() + 5)["reasons"] == ["not_set"]
    assert mt.run(None, None, DEMO, json.dumps(dict(RB_DEFINITION, limit=""), ensure_ascii=False), YEARS, 106,
                  time.monotonic() + 5)["reasons"] == ["no_limit"]
    assert mt.run(None, None, DEMO, "{not json", YEARS, 106, time.monotonic() + 5)["reasons"] == ["bad_definition"]


def test_the_codes_are_fixed_in_code_never_a_secret():
    assert (config.MATCHES_SORT_CODE, config.MATCHES_FIRST_YEAR) == (106, 2025)
    assert config.load({"WIZ_MATCHES_REPORT": " x "}).matches_report == "x"
    assert "matches_report" not in repr(config.load({"WIZ_MATCHES_REPORT": RB_SECRET}))


def test_what_the_desk_may_take_of_a_reading_held():
    now = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)
    fresh, old = now - timedelta(hours=35, minutes=59), now - timedelta(hours=36)
    assert mt.desk_state(None, now) == "absent" and mt.desk_state({"error": "42P01"}, now) == "error"
    assert mt.desk_state({"read_at": fresh, "rows": []}, now) == "ok"
    assert mt.desk_state({"read_at": old, "rows": []}, now) == "stale"
    assert mt.desk_state({"read_at": fresh.replace(tzinfo=None), "rows": []}, now) == "stale"
    assert mt.desk_state({"read_at": now + timedelta(seconds=5), "rows": []}, now) == "ok"   # the database's clock ahead
    assert mt.mark_state(None, now) == "absent" and mt.mark_state(("error", "57014"), now) == "error"
    assert mt.mark_state((3, fresh), now) == "ok" and mt.mark_state((3, old), now) == "stale"


# ---- the run and the store ------------------------------------------------------------------------------------------------


@needs_pg
def test_a_run_keeps_every_year_read_whole_and_the_desk_reads_it_back(pg, caplog):
    caplog.set_level(logging.DEBUG)
    answer = run(vendor(), pg)
    assert answer["ok"] is True and answer["stored"] is True and answer["reasons"] == [] and answer["rule"] == RULE
    assert list(answer["years"]) == ["2025", "2026"] and answer["years"]["2026"]["personal_keys"] == 1
    with psycopg.connect(pg) as conn:
        held = held_rows(conn, DEMO)
    assert same(held["rows"], KEPT) and held["years"] == YEARS and held["sort_code"] == 106 and held["run_id"] == answer["run_id"]
    assert sql(pg, "SELECT ok, reasons, years FROM books_match_runs") == [(True, [], YEARS)]
    assert sql(pg, "SELECT row_count FROM books_match_readings") == [(20,)]
    tables = json.dumps(sql(pg, "SELECT * FROM books_match_rows"), default=str, ensure_ascii=False)
    assert PERSON not in tables and "123456782" not in tables and '"#"' in tables
    assert scan(json.dumps(answer, ensure_ascii=False), EVERYTHING) == [] and scan(caplog.text, EVERYTHING) == []


@needs_pg
def test_a_rerun_replaces_the_reading_whole_and_a_month_that_answers_nothing_is_doubted(pg):
    first = run(vendor(), pg)
    fewer = ROWS_2025 + ROWS_2026[:1] + ROWS_2026[2:]     # a row of January 2026 gone; January still answers one
    again = run(vendor(fewer), pg)
    assert again["stored"] is True and again["run_id"] > first["run_id"]
    with psycopg.connect(pg) as conn:
        assert same(held_rows(conn, DEMO)["rows"], KEPT_2025 + KEPT_2026[:1] + KEPT_2026[2:])
    # July 2026 held with a row, now answering none: the reading is kept as it was, and the run says why
    doubted = run(vendor(fewer[:-1]), pg)
    assert (doubted["ok"], doubted["stored"], doubted["reasons"]) == (False, False, ["emptied"])
    # and so is a year held with rows that answers none at all
    doubted = run(vendor(ROWS_2025), pg)
    assert (doubted["ok"], doubted["stored"], doubted["reasons"]) == (False, False, ["emptied"])
    with psycopg.connect(pg) as conn:
        assert held_rows(conn, DEMO)["run_id"] == again["run_id"]


@needs_pg
def test_a_year_not_read_whole_stores_nothing_and_the_reading_held_stays(pg):
    run(vendor(), pg)
    failed = run(vendor(fail=httpx.Response(500, text="boom")), pg)
    assert (failed["ok"], failed["stored"], failed["reasons"]) == (False, False, ["wizcloud"])
    with psycopg.connect(pg) as conn:
        assert same(held_rows(conn, DEMO)["rows"], KEPT)
    assert sql(pg, "SELECT ok, reasons FROM books_match_runs ORDER BY run_id") == [(True, []), (False, ["wizcloud"])]


@needs_pg
def test_a_dry_run_reads_and_counts_and_keeps_nothing(pg):
    answer = run(vendor(), pg, dry=True)
    assert answer["dry"] is True and answer["stored"] is False and answer["rule"] == RULE and answer["ok"] is True
    assert sql(pg, "SELECT count(*) FROM books_match_runs")[0][0] == 0
    assert sql(pg, "SELECT count(*) FROM books_match_rows")[0][0] == 0


@needs_pg
def test_a_second_run_of_the_company_is_skipped(pg):
    from app.books.matches_store import _lock_id

    with psycopg.connect(pg) as other:
        other.execute("SELECT pg_advisory_xact_lock(%s)", (_lock_id(DEMO),))
        answer = run(vendor(), pg)
    assert (answer["ok"], answer["skipped"], answer["stored"]) == (True, True, False)
    assert sql(pg, "SELECT count(*) FROM books_match_runs")[0][0] == 0


def test_a_database_out_of_reach_is_the_store_and_never_its_text():
    answer = run(vendor(), "postgresql://nobody:secret-pw@127.0.0.1:1/none")
    assert (answer["ok"], answer["stored"], answer["reasons"]) == (False, False, ["store"])
    assert "secret-pw" not in json.dumps(answer)


@needs_pg
def test_a_crash_finishes_the_runs_row_and_is_raised(pg, monkeypatch):
    def boom(*_a, **_k):
        raise ValueError("a row's value")

    monkeypatch.setattr(mt, "counts", boom)
    with pytest.raises(ValueError):
        run(vendor(), pg)
    assert sql(pg, "SELECT ok, reasons, note FROM books_match_runs") == [(False, ["crashed"],
                                                                          "the run stopped on ValueError")]


@needs_pg
@pytest.mark.parametrize("column, value", [
    ("account_key", "039337423"), ("account_key", "30001#"), ("account_key", "a1b2c3d4e5f6"), ("account_key", ""),
    ("entry_type", "x123456"), ("reference", "1234567"), ("reference", "12a"), ("match_no", 0)])
def test_the_table_refuses_what_may_be_an_id_number_or_is_no_match(pg, column, value):
    row = {"company": DEMO, "row_no": 1, "account_key": "30001", "value_date": date(2026, 1, 1), "entry_type": "חל",
           "reference": "50101", "debit": D(1), "credit": D(0), "match_no": 3, "run_id": 1}
    row[column] = value
    with pytest.raises(psycopg.errors.CheckViolation):
        sql(pg, "INSERT INTO books_match_rows (%s) VALUES (%s)" % (", ".join(row), ", ".join(["%s"] * len(row))),
            tuple(row.values()))


@needs_pg
def test_the_table_takes_the_mask_and_the_receipts_null_type(pg):
    sql(pg, "INSERT INTO books_match_rows (company, row_no, account_key, value_date, entry_type, reference, debit, credit, "
            "match_no, run_id) VALUES (%s, 1, '30001', '2026-01-01', NULL, '#', 0, 5, NULL, 1)", (DEMO,))
    assert sql(pg, "SELECT entry_type, reference FROM books_match_rows") == [(None, "#")]


# ---- the route and /health -------------------------------------------------------------------------------------------------


@pytest.fixture
def mapp(monkeypatch, clock, pg):
    from fastapi.testclient import TestClient

    from app import main

    books = vendor()
    monkeypatch.setenv("WIZ_PRIVATE_KEY", KEY)
    monkeypatch.setenv("BOOKS_SYNC_KEY", SYNC_KEY)
    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    monkeypatch.setenv("WIZ_MATCHES_REPORT", RB_SECRET)
    monkeypatch.delenv("WIZ_COMPANY", raising=False)
    monkeypatch.delenv("WIZ_SERVER", raising=False)
    main._cache.update(at=0.0, result=None)
    main._store_cache.update(at=0.0, key=None, value=None)
    main.app.state.transport = httpx.MockTransport(books.handler)
    main.app.state.clock = clock
    main.app.state.client = None
    main.app.state.store_factory = lambda cfg: FakeStore()
    clock.t = 1_797_249_600.0  # 2026-12-14 in Israel: the years are 2025 and 2026
    yield TestClient(main.app), books
    main.app.state.transport = None
    main.app.state.clock = time.time
    main.app.state.client = None
    main.app.state.store_factory = None
    main._cache.update(at=0.0, result=None)
    main._store_cache.update(at=0.0, key=None, value=None)


@needs_pg
def test_the_route_needs_the_sync_key_before_anything(mapp, pg):
    client, books = mapp
    for headers in ({}, {"Authorization": "Bearer wrong"}):
        assert client.post(RUN_URL, json={"dry": True}, headers=headers).status_code == 401
        assert client.post(RUN_URL, content=b"{not json", headers=headers).status_code == 401
    assert books.requests == [] and sql(pg, "SELECT count(*) FROM books_match_runs")[0][0] == 0


@needs_pg
def test_the_route_runs_this_year_and_the_one_before_and_says_counts_only(mapp, pg, caplog):
    client, books = mapp
    caplog.set_level(logging.DEBUG)
    dry = client.post(RUN_URL, json={"dry": True}, headers=AUTH)
    assert dry.status_code == 200 and dry.json()["dry"] is True and dry.json()["rule"] == RULE
    assert sql(pg, "SELECT count(*) FROM books_match_rows")[0][0] == 0
    r = client.post(RUN_URL, headers=AUTH)
    body = r.json()
    assert r.status_code == 200 and body["ok"] is True and body["stored"] is True and body["company"] == "demo"
    assert list(body["years"]) == ["2025", "2026"] and sql(pg, "SELECT count(*) FROM books_match_rows")[0][0] == 20
    assert scan(r.text + dry.text, EVERYTHING) == [] and scan(caplog.text, EVERYTHING) == [] and KEY not in caplog.text
    for bad in ({"dry": "yes"}, {"years": [2026]}, {"dry": True, "company": "analiza"}, [1]):
        got = client.post(RUN_URL, json=bad, headers=AUTH).json()
        assert got["reasons"] == ["bad_request"] and got["years"] == {}, bad
    assert client.post(RUN_URL, content=b"{not json", headers=AUTH).json()["reasons"] == ["bad_request"]


@needs_pg
def test_a_crash_in_the_route_is_a_200_with_its_class_only(mapp, pg, monkeypatch):
    client, _ = mapp

    def boom(*_a, **_k):
        raise ValueError("50101 30001")

    monkeypatch.setattr(mt, "counts", boom)
    r = client.post(RUN_URL, headers=AUTH)
    assert r.status_code == 200 and r.json()["reasons"] == ["crashed"] and r.json()["error"] == "ValueError"
    assert "50101" not in r.text


@needs_pg
def test_health_says_the_report_the_last_run_and_the_years_never_a_count(mapp, pg):
    from app import main

    client, _ = mapp
    h = client.get("/health").json()
    assert h["books"]["matches"] == {"report": "set", "last_run": None, "years": [], "read_at": None}
    assert {"books_match_runs", "books_match_readings", "books_match_rows"} <= {
        t for t, s in h["store"]["tables"].items() if s == "present"}
    client.post(RUN_URL, headers=AUTH)
    main._store_cache.update(at=0.0, key=None, value=None)
    m = client.get("/health").json()["books"]["matches"]
    assert m["report"] == "set" and m["last_run"]["ok"] is True and m["years"] == YEARS and m["read_at"]
    assert set(m) == {"report", "last_run", "years", "read_at"}
    assert set(m["last_run"]) == {"started_at", "finished_at", "ok", "reasons"}


@needs_pg
def test_health_before_the_tables_are_published_says_the_report_only(mapp, pg):
    from app import main

    client, _ = mapp
    sql(pg, "DROP TABLE " + ", ".join(MATCH_TABLES))
    main._store_cache.update(at=0.0, key=None, value=None)
    h = client.get("/health").json()
    assert h["books"]["matches"] == {"report": "set"} and set(MATCH_TABLES) <= set(h["store"]["missing_columns"])


# ---- the migration ---------------------------------------------------------------------------------------------------------


def test_the_migration_only_creates_and_names_the_stores_columns():
    from app.migrate import MIGRATIONS_DIR, checked_tables

    code = re.sub(r"--[^\n]*", "", (MIGRATIONS_DIR / "010_books_matches.sql").read_text(encoding="utf-8"))
    assert not re.search(r"\b(DROP|DELETE|UPDATE|INSERT|TRUNCATE|GRANT|COPY|RENAME|ALTER)\b", code.upper())
    statements = [s.strip() for s in code.split(";") if s.strip()]
    assert all(s.startswith(("CREATE TABLE IF NOT EXISTS", "CREATE INDEX IF NOT EXISTS")) for s in statements)
    for table, columns in MATCH_TABLES.items():
        body = code[code.index(f"CREATE TABLE IF NOT EXISTS {table} ("):]
        body = body[: body.index(";")]
        names = [line.split()[0] for line in body.splitlines()[1:]
                 if re.match(r"  [a-z_]+ ", line) and not line.startswith("  PRIMARY")]
        assert names == list(columns), table
        assert checked_tables()[table] == columns


@needs_pg
def test_the_migration_runs_twice_and_keeps_the_reading(pg):
    from app.migrate import MIGRATIONS_DIR, apply_migrations

    run(vendor(), pg)
    text = (MIGRATIONS_DIR / "010_books_matches.sql").read_text(encoding="utf-8")
    with psycopg.connect(pg, autocommit=True) as conn:
        conn.execute(text)
        conn.execute(text)
    assert apply_migrations(pg)["missing"] == [] and sql(pg, "SELECT count(*) FROM books_match_rows")[0][0] == 20


# ---- the hostile review of 14.12 (8ecaf08 and 98550a9): each finding with its test ---------------------------------------


class LosesFebruary(Books):
    """The fake vendor, answering "not found" for February 2026 alone - a fault of the vendor's, inside a year read in
    parts by months."""

    def handler(self, request):
        if request.url.path.endswith("ExportDataApi/exportData"):
            body = json.loads(request.read())
            value = {p["p_name"]: p["defVal"] for p in body["parameters"]}
            if (value["__MUSTACH_P2__"].strip("'"), value["__MUSTACH_P3__"].strip("'")) == ("2026-02-01", "2026-02-28"):
                return httpx.Response(200, json={"statusCode": 500, "status": {"errors": "Data not found"}})
        return super().handler(request)


@needs_pg
def test_review_a_month_a_split_year_answers_none_of_is_doubted_and_nothing_is_stored(pg, monkeypatch):
    """Finding 4: a year read in parts by months took a part the vendor answered "not found" for as a month with no rows,
    and the store's check was by the year, so a lost February was stored as whole - and with it the match that closed 50104
    by a credit note, so a receipt that names 50104 would mark it."""
    first = run(vendor(), pg)
    with psycopg.connect(pg) as conn:
        before = held_rows(conn, DEMO)
    assert "50104" in MatchBook(before["rows"]).closed({"30001"})
    monkeypatch.setattr(mt, "SPLIT_AT", 5)                                  # 2026 is read in parts by months
    again = run(LosesFebruary(rows=ROWS), pg)
    assert (again["ok"], again["stored"], again["reasons"]) == (False, False, ["emptied"])
    with psycopg.connect(pg) as conn:
        after = held_rows(conn, DEMO)
    assert after["run_id"] == first["run_id"] and same(after["rows"], before["rows"])
    # the same split, every month answered: stored
    assert run(vendor(), pg)["stored"] is True


def test_review_a_number_also_on_a_card_never_kept_is_judged_by_no_match():
    """Finding 6: rule 5 counted only the rows kept, so a number R-B also carries on a card that may be a person's (dropped
    before rule 5 counts) was judged as if on one row. Only the references of those rows are kept, apart."""
    rows = ROWS + [r("2025-12-15", PERSON, "", credit="11800.40", ref=50101, tn=84199)]
    reads = read(vendor(rows))
    kept_rows = [x for y in reads for x in y.rows]
    dropped = sorted({n for y in reads for n in y.dropped_refs})
    assert dropped == ["50101", "50108"]                                      # never a key, a day or an amount
    assert MatchBook(kept_rows).paid("50101", {"30001"}) is not None            # as it was
    assert MatchBook(kept_rows, dropped).paid("50101", {"30001"}) is None
    assert mt.counts(kept_rows, dropped)["invoices_paid"] == RULE["invoices_paid"] - 1
    # a long reference on such a row is never kept, as on any row
    masked = read(vendor(ROWS + [r("2025-12-15", PERSON, "", credit="1", ref=123456782, tn=84198)]))
    assert sorted({n for y in masked for n in y.dropped_refs}) == ["50108"]


@needs_pg
def test_review_the_references_of_cards_never_kept_are_stored_and_read_back_and_the_table_refuses_a_long_one(pg):
    rows = ROWS + [r("2025-12-15", PERSON, "", credit="11800.40", ref=50101, tn=84199)]
    assert run(vendor(rows), pg)["stored"] is True
    with psycopg.connect(pg) as conn:
        held = held_rows(conn, DEMO)
    assert held["dropped_refs"] == ["50101", "50108"]
    assert MatchBook(held["rows"], held["dropped_refs"]).paid("50101", {"30001"}) is None
    for bad in (["123456"], ["039337423"], ["#"], ["50101", "12a"]):
        with pytest.raises(psycopg.errors.CheckViolation):
            sql(pg, "UPDATE books_match_readings SET dropped_refs = %s WHERE company = %s", (bad, DEMO))
    sql(pg, "UPDATE books_match_readings SET dropped_refs = %s WHERE company = %s", (["-50101", "7"], DEMO))


@pytest.mark.parametrize("digits", range(1, 10))
def test_review_a_reference_is_kept_only_as_the_copys_cleaning_keeps_a_number_of_its_digits(digits):
    """Finding 7: six-digit references were kept while the copy's cleaning masks a plain number of six digits or more."""
    from app.books.clean import clean

    for text in ("123456789"[:digits], "0" + "23456789"[:digits - 1] if digits > 1 else "0"):
        masked_by_copy = clean(text)[0] == "#"
        assert (mt.reference_of(text)[1] == mt.REF_MASK) is masked_by_copy, text
        assert (mt.reference_of(int(text))[1] == mt.REF_MASK) is (len(str(int(text))) >= 6), text


@needs_pg
@pytest.mark.parametrize("value", ["123456", "999999", "-123456"])
def test_review_the_table_refuses_a_reference_of_six_digits(pg, value):
    with pytest.raises(psycopg.errors.CheckViolation):
        sql(pg, "INSERT INTO books_match_rows (company, row_no, account_key, value_date, entry_type, reference, debit, "
                "credit, match_no, run_id) VALUES (%s, 1, '30001', '2026-01-01', 'חל', %s, 1, 0, 3, 1)", (DEMO, value))


@pytest.mark.parametrize("ref", [None, "0", "#", "-5"])
def test_review_an_invoice_row_with_no_document_number_beside_journal_lines_closes_as_intended(ref):
    """Finding 8, pinned as intended: an invoice row whose reference is no document number is "other" (rule 1: nothing is
    guessed), so beside journal lines it makes the match close, not move - a receipt that names 50600 marks nothing. A mark
    missed, never one made; with a document number it moves (rule 4b)."""
    def invoice_row(n, debit="100"):
        return MatchRow("30001", date(2026, 11, 3), "חל", n, D(debit), D(0), 41)

    rows = [invoice_row("50600", "11800"), invoice_row(ref), MatchRow("30001", date(2026, 11, 6), "", None, D(0),
                                                                        D("11900"), 41)]
    m = MatchBook(rows).matches[("30001", 41)]
    assert (m.balanced, m.pays, m.closes, m.moves) == (True, False, True, False)
    assert MatchBook(rows).closed({"30001"}) == {"50600"}
    rows[1] = invoice_row("50190")
    m = MatchBook(rows).matches[("30001", 41)]
    assert (m.balanced, m.pays, m.closes, m.moves) == (True, False, False, True)
