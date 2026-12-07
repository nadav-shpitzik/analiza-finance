"""The summary's invoices issued by month (07.12, Chava for Pini: "כל חודש כמה יצאו חשבוניות ללקוחות עסקים וכמה
לסטודנטים בסיכום הפיננסי"), the server half: app/desk/summary.py rule 13 (`books_invoices`, laid by `with_books`) from
app/desk/invoices.py's `series`, computed in the same pass as the two tabs' months.

Each claim with its test: the same documents by the same rules as the tabs (a month both hold is the same numbers); the
companies' side holds the vouchers' card; every amount before VAT as the books hold it; the series reaches back past the
tabs' twelve months to the table's first; a held part is shown with its time, and a month it does not hold is empty, never
a zero, its year's total too; none, error and off; and what no cell holds is said under the table, never dropped.
Fixtures are synthetic: invented names, no ID number."""
from __future__ import annotations

import json
import re
from datetime import date
from decimal import Decimal

from app.desk import books as db
from app.desk import summary as sm
from app.desk import view as fd
from tests.desk_fixtures import TODAY, reading_of, snap
from tests.test_desk_books import copy, doc, run
from tests.test_desk_invoices import KEYS, company, student

D = Decimal
AS_OF = "2026-11-09T08:00:00+00:00"


def laid(part: dict, view: dict, state: str = "ok", reasons=()) -> dict:
    return db.merge(view, dict(part, state=state, reasons=list(reasons), as_of=AS_OF, key="k"))


def issued(merged: dict) -> dict:
    return merged["summary"]["invoices"]


def by_key(part: dict) -> dict:
    return {m["key"]: m for m in part["months"]}


def excl(d: dict) -> Decimal:
    return d["total_excl"]


# the copy of these tests: two months of each side, the vouchers' card, a credit of each side, an unclear card
DOCS = [company(50600, excl="10000"), company(50601, day="2026-10-02", excl="5000.50"),
        company(50602, card="10091", excl="7000"),                                          # the vouchers' card
        company(70601, doc_type=3, excl="1200", total="1416"),                              # a company's credit
        student(62600, total="4000"), student(62601, total="2500", card="20002", name="יואב שטרן", day="2026-10-20"),
        student(70600, doc_type=3, total="1000"),                                           # a student's credit
        doc(50603, doc_type=1, day="2026-11-06", card="20009", excl="4000")]               # only tax invoices: unclear


def test_each_month_is_its_companies_and_students_invoices_issued_before_vat_as_the_books_hold_it():
    part, view, _r = run([], DOCS, keys=KEYS)
    got = issued(laid(part, view))
    assert (got["state"], got["as_of"], got["said"]) == ("ok", AS_OF, "")
    # the table's months, in its order, the current one marked
    assert [m["key"] for m in got["months"]] == [m["key"] for m in view["summary"]["months"]] == [
        "2026-%02d" % n for n in range(1, 12)]
    assert [m["now"] for m in got["months"]] == [False] * 10 + [True]
    nov, oct_ = by_key(got)["2026-11"], by_key(got)["2026-10"]
    # the companies' side: the companies' cards and the vouchers' card (Defence's invoices are a company's)
    assert nov["b2b"] == {"count": 2, "money": D("17000")} and oct_["b2b"] == {"count": 1, "money": D("5000.50")}
    # the students' side: before VAT as the books hold it, never converted here
    assert nov["students"] == {"count": 1, "money": excl(student(62600, total="4000"))} == {"count": 1, "money": D("3389.83")}
    assert nov["total"] == D("17000") + D("3389.83") and oct_["total"] == D("5000.50") + D("2118.64")
    # a month with nothing issued is zero, and said so: the series holds it
    jan = by_key(got)["2026-01"]
    assert (jan["b2b"], jan["students"], jan["total"]) == ({"count": 0, "money": D(0)}, {"count": 0, "money": D(0)}, D(0))
    # the year's total is its months summed; no year before in 2026
    t = got["months_total"]
    assert t == {"b2b": {"count": 3, "money": D("22000.50")}, "students": {"count": 2, "money": D("5508.47")},
                 "total": D("27508.97")}
    assert got["last_year"] is None


def test_a_month_both_hold_is_the_same_numbers_as_the_two_tabs_months():
    """One pass, one placement (invoices._placed): the summary's month is the companies' tab's month and its vouchers, and
    the students' tab's month - their counts, and their sums before VAT."""
    part, view, _r = run([], DOCS, keys=KEYS)
    merged = laid(part, view)
    got = by_key(issued(merged))
    companies = {m["month"]: m for m in merged["b2b"]["books"]["invoices"]["months"]}
    students = {m["month"]: m for m in merged["b2c"]["books"]["invoices"]["months"]}
    both = set(got) & set(companies) & set(students)
    assert len(both) == 11
    for k in both:
        c, s = companies[k], students[k]
        assert got[k]["b2b"] == {"count": c["count"] + c["vouchers"]["count"],
                                 "money": c["total_excl"] + c["vouchers"]["total_excl"]}, k
        assert got[k]["students"] == {"count": s["count"], "money": s["total_excl"]}, k


def test_the_series_reaches_back_past_the_tabs_twelve_months_to_the_tables_first():
    """On 3.1.2027 the table holds 2026 and January 2027 (summary.table_months), the tabs twelve months from February 2026:
    January 2026 is in the summary's year before, never missing from it."""
    docs = [company(50600, excl="10000", day="2026-01-15"), company(50601, excl="300", day="2027-01-02"),
            student(62600, total="1180", day="2026-01-20")]
    reading = reading_of(snap([], []))
    view = fd.build_view(reading, date(2027, 1, 3))
    part = db.compute(reading, view, copy(docs), KEYS)
    merged = laid(part, view)
    got = issued(merged)
    assert [m["key"] for m in got["months"]] == ["2026-%02d" % n for n in range(1, 13)] + ["2027-01"]
    assert "2026-01" not in {m["month"] for m in merged["b2b"]["books"]["invoices"]["months"]}
    jan26 = by_key(got)["2026-01"]
    assert (jan26["b2b"], jan26["students"]) == ({"count": 1, "money": D("10000")}, {"count": 1, "money": D("1000")})
    assert got["last_year"] == {"b2b": {"count": 1, "money": D("10000")}, "students": {"count": 1, "money": D("1000")},
                                "total": D("11000"), "year": 2026, "label": 'סה"כ 2026'}
    assert got["months_total"] == {"b2b": {"count": 1, "money": D("300")}, "students": {"count": 0, "money": D(0)},
                                   "total": D("300")}


def test_a_held_part_is_shown_with_its_time_and_a_month_it_does_not_hold_is_empty_never_zero():
    part, view, _r = run([], DOCS, keys=KEYS)
    held = issued(laid(part, view, "held", ["copy_stale"]))
    assert held["state"] == "held" and held["as_of"] == AS_OF
    assert held["said"] == db.said("held", ["copy_stale"], held=sm.INV_HELD_SAID, none=sm.INV_NONE_SAID)
    assert sm.INV_HELD_SAID in held["said"] and by_key(held)["2026-11"]["b2b"] == {"count": 2, "money": D("17000")}
    # held from October's reading, shown on November's: November is not in its series - empty, and its year's total too
    reading = reading_of(snap([], []))
    october = fd.build_view(reading, date(2026, 10, 20))
    old = db.compute(reading, october, copy(DOCS), KEYS)
    got = issued(laid(old, view, "held", ["copy_stale"]))
    nov = by_key(got)["2026-11"]
    assert (nov["b2b"], nov["students"], nov["total"]) == (None, None, None)
    assert by_key(got)["2026-10"]["b2b"] == {"count": 1, "money": D("5000.50")}
    assert got["months_total"] is None
    # what is said under the table counts only the months it holds (November's credits are not in October's series), and
    # never "after the current month" of another month: those are the table's November, left empty
    assert {a["key"] for a in got["apart"]} == set()
    assert sum(old["invoices"]["series"]["outside"][p]["later"] for p in ("companies", "vouchers", "students", "unclear")) == 6


def test_none_and_error_say_why_never_a_zero_and_off_draws_nothing():
    part, view, _r = run([], DOCS, keys=KEYS)
    holder = db.DeskBooks(lambda _u: None, lambda: None)
    none = issued(db.merge(view, holder._made("none", ["never_completed"])))
    assert (none["state"], none["months"], none["months_total"], none["apart"]) == ("none", None, None, [])
    assert sm.INV_NONE_SAID in none["said"] and db.NONE_SAID not in none["said"]
    pending = issued(db.merge(view, holder._made("none", ["pending"])))
    assert pending["state"] == "none" and sm.INV_NONE_SAID not in pending["said"]
    assert issued(db.merge(view, holder._made("off", ["demo"]))) is None
    failed = issued(laid(dict(part, invoices={"error": "ZeroDivisionError"}), view))
    assert (failed["state"], failed["said"], failed["months"]) == ("error", sm.INV_FAILED_SAID, None)
    # a part with no computation of them at all
    missing = issued(laid(dict(part, invoices=None), view))
    assert (missing["state"], missing["said"], missing["months"]) == ("none", sm.INV_NOT_YET_SAID, None)
    # the books say the same on the tabs: the marks and the lists keep their own words
    assert db.said("none", ["never_completed"]) .endswith(db.NONE_SAID)


def test_what_no_cell_holds_is_said_under_the_table_never_dropped():
    docs = DOCS + [company(50604, total=None, day="2026-09-01"),                       # no total: counted, not summed
                   company(50605, day=None, excl="1"), student(62605, day="2026-12-01"),  # no date; after the month
                   doc(70603, doc_type=3, day="2026-11-06", card="20009", total="590")]   # an unclear card's credit
    part, view, _r = run([], docs, keys=KEYS)
    got = issued(laid(part, view))
    apart = {a["key"]: a for a in got["apart"]}
    assert [a["key"] for a in got["apart"]] == [k for k in sm.INV_APART if k in apart]       # in their order
    assert (apart["credits_b2b"]["count"], apart["credits_b2b"]["money"]) == (1, D("1200"))
    assert (apart["credits_students"]["count"], apart["credits_students"]["money"]) == (1, D("847.46"))
    assert (apart["unclear"]["count"], apart["unclear"]["money"]) == (1, D("4000"))
    assert (apart["credits_unclear"]["count"], apart["credits_unclear"]["money"]) == (1, D("500"))
    assert (apart["no_total"]["count"], apart["no_total"]["money"]) == (1, None)
    assert by_key(got)["2026-09"]["b2b"] == {"count": 1, "money": D(0)}                     # counted, never summed
    assert (apart["undated"]["count"], apart["later"]["count"]) == (1, 1)
    assert apart["undated"]["money"] is None and apart["later"]["money"] is None
    # each a sentence with its count, singular or plural, in the house's words
    assert apart["credits_b2b"]["said"] == "זיכוי אחד ללקוחות עסקיים, מחוץ לטבלה"
    two = sm.books_invoices(view["summary"]["months"], 2026, dict(part["invoices"], series=dict(
        part["invoices"]["series"], outside=dict(part["invoices"]["series"]["outside"], companies={"undated": 2, "later": 0}))),
        "ok", None, "")
    assert {a["key"]: a["said"] for a in two["apart"]}["undated"] == "2 מסמכים בלי תאריך בעותק נתוני חשבשבת, ולכן לא באף חודש"
    # nothing apart in a copy of plain invoices
    plain, view2, _r = run([], [company(50600, excl="10000"), student(62600)], keys=KEYS)
    assert issued(laid(plain, view2))["apart"] == []


def test_its_words_are_the_legends_and_keep_the_house_style():
    from tests.test_desk_summary import RETIRED

    w = sm.summary_words(TODAY)
    terms = sm.legend_terms(sm.summary_legend(TODAY))
    for key in ("inv_title", "inv_count", "inv_money", "col_month_table", "col_b2b", "col_students", "total"):
        assert w[key] in terms, key
    assert sm.INV_OUT in terms
    texts = [w["inv_about"], sm.INV_HELD_SAID, sm.INV_NONE_SAID, sm.INV_FAILED_SAID, sm.INV_NOT_YET_SAID] + [
        x for _p, _f, words in sm.INV_APART.values() for x in words]
    texts += [x["text"] for p in sm.summary_legend(TODAY) for x in p["items"]]
    assert not [t for t in texts if "—" in t or "→" in t or "->" in t]
    assert not [(r, t) for t in texts for r in RETIRED if r in t]
    # a company chosen takes the table off the tab too, and the legend says so
    company_text = [x["text"] for p in sm.summary_legend(TODAY) for x in p["items"] if x["term"].startswith(w["company"])][0]
    assert '"%s"' % sm.INV_TITLE in company_text


def test_money_leaves_as_text_and_nothing_of_a_document_leaves():
    part, view, _r = run([], DOCS, keys=KEYS)
    got = fd.json_safe(issued(laid(part, view)))
    assert got["months"][-1]["b2b"]["money"] == "17000" and isinstance(got["months_total"]["total"], str)
    text = json.dumps(got, ensure_ascii=False)
    # no document's number, card or name: counts and sums only
    for leak in ("50600", "50602", "62600", "10091", "20001", "דנה לוי", "חברה בדויה", "יואב"):
        assert leak not in text, leak
    assert not re.search(r"\d{8,}", text)
    # and only to a member of both charge boards, with the summary
    merged = laid(part, view)
    assert fd.visible_part(merged, b2c=True, b2b=False)["summary"] is None
    assert fd.visible_part(merged, b2c=False, b2b=True)["summary"] is None
    assert fd.visible_part(merged, b2c=True, b2b=True)["summary"]["invoices"]["state"] == "ok"


# ---- the page half (frontend/finance.js `sumIssued`) ------------------------------------------------------------------------
import copy as _copy  # noqa: E402

import pytest  # noqa: E402

from tests.desk_page_view import SUMMARY_AS_OF, issued_part, summary_reading, summary_view  # noqa: E402
from tests.test_desk_summary_page import case, cells, foot, money2, render, tab_body, table, text_of  # noqa: E402


@pytest.fixture(scope="module")
def page_view() -> dict:
    return summary_view()


def drawn_rows(tbl: str) -> list:
    """Each line of the table's body as a person reads it, in its order (the months, and the year before's total line)."""
    body = tbl[tbl.index("<tbody>"):tbl.index("</tbody>")]
    return [cells(r) for r in re.findall(r"<tr[^>]*>(.*?)</tr>", body, re.S)]


def side_cells(c) -> list:
    if c is None:
        return ["-", "-"]
    return [str(c["count"]), money2(c["money"]) if c["count"] else "-"]


def line_cells(label: str, m, now_word: str = "") -> list:
    any_ = m is not None and m["b2b"] is not None and (m["b2b"]["count"] or m["students"]["count"])
    total = money2(m["total"]) if any_ and m["total"] is not None else "-"
    return [label + (" " + now_word if now_word else "")] + side_cells(m and m["b2b"]) + side_cells(m and m["students"]) + [total]


def test_the_page_draws_each_month_and_the_years_total_as_the_part_sends_them(page_view):
    s = page_view["summary"]
    p, w = s["invoices"], s["words"]
    assert p["state"] == "ok" and any(m["b2b"]["count"] for m in p["months"]) and any(m["students"]["count"] for m in p["months"])
    html, = render([case()], page_view)
    body = tab_body(html)
    # under "הכנסות וחובות לפי חודש", before the four small numbers; its heading, its line and its time
    assert body.index("#sum-months") < body.index("#sum-issued") < body.index('class="fin-sum-small"')
    assert "<h2>%s</h2>" % w["inv_title"] in body and w["inv_about"] in text_of(body)
    assert "לפי הספרים נכון ל-" in text_of(body[body.index(w["inv_title"]):body.index("#sum-issued")])
    tbl = table(html, "issued")
    heads = [text_of(x) for x in re.findall(r"<th[^>]*>(.*?)</th>", tbl, re.S)]
    assert heads == [w["col_month_table"], w["col_b2b"], w["col_students"], w["total"], w["inv_count"], w["inv_money"],
                     w["inv_count"], w["inv_money"]]
    assert drawn_rows(tbl) == [line_cells(m["label"], m, w["now"] if m["now"] else "") for m in p["months"]]
    assert foot(tbl) == line_cells(w["year_total"], p["months_total"])
    # what no cell holds, under the table: each sentence with its money
    out = body[body.index("fin-sum-issued-out"):]
    for a in p["apart"]:
        assert text_of(a["said"] + ((": " + money2(a["money"])) if a["money"] is not None else "") + ".") in text_of(out), a["key"]
    assert {a["key"] for a in p["apart"]} >= {"credits_b2b", "credits_students", "unclear"}


def test_every_number_of_the_table_is_picked_from_the_part_never_added_in_the_page(page_view):
    """Each money of the part replaced by a sentinel no sum of the others makes: each is drawn where it belongs."""
    v = _copy.deepcopy(page_view)
    p, k = v["summary"]["invoices"], [0]

    def put(d: dict, key: str) -> str:
        k[0] += 1
        d[key] = str(D(7000000) + D(k[0]) * D("1013.07"))
        return d[key]

    for m in p["months"]:
        for side in ("b2b", "students"):
            m[side]["count"] = m[side]["count"] or 1
            put(m[side], "money")
        put(m, "total")
    for side in ("b2b", "students"):
        put(p["months_total"][side], "money")
    put(p["months_total"], "total")
    html, = render([case()], v)
    tbl = table(html, "issued")
    w = v["summary"]["words"]
    assert drawn_rows(tbl) == [line_cells(m["label"], m, w["now"] if m["now"] else "") for m in p["months"]]
    assert foot(tbl) == line_cells(w["year_total"], p["months_total"])


def test_a_month_the_part_does_not_hold_is_a_dash_in_its_count_and_so_is_its_years_total(page_view):
    v = _copy.deepcopy(page_view)
    p = v["summary"]["invoices"]
    p["months"][-1].update(b2b=None, students=None, total=None)
    p["months_total"] = None
    html, = render([case()], v)
    tbl = table(html, "issued")
    assert drawn_rows(tbl)[-1][1:] == ["-"] * 5 and foot(tbl)[1:] == ["-"] * 5
    # a month that holds none is 0, never "-": the count says the two apart
    zero = [r for r in drawn_rows(tbl)[:-1] if r[1] == "0" and r[3] == "0"]
    assert zero and all(r[2] == r[4] == r[5] == "-" for r in zero)


def test_a_held_part_is_drawn_with_its_time_in_red_and_one_not_computed_says_why_in_its_place(page_view):
    s = page_view["summary"]
    w = s["words"]
    reading = summary_reading()
    from datetime import date

    view = fd.build_view(reading, date(2026, 11, 9))
    held = fd.json_safe(issued_part(view, reading, state="held", reasons=["copy_stale"]))
    v = _copy.deepcopy(page_view)
    v["summary"]["invoices"] = held
    html, = render([case()], v)
    body = tab_body(html)
    asof = re.search(r'<p class="fin-books-asof fin-badtext">(.*?)</p>', body[body.index(w["inv_title"]):], re.S)
    assert asof and sm.INV_HELD_SAID in text_of(asof.group(1)) and "#sum-issued" in body
    for state, said in (("none", "עותק נתוני חשבשבת עוד לא הושלם אף פעם. " + sm.INV_NONE_SAID), ("error", sm.INV_FAILED_SAID)):
        v["summary"]["invoices"] = {"state": state, "as_of": None, "said": said, "months": None, "months_total": None,
                                    "last_year": None, "apart": []}
        html, = render([case()], v)
        body = tab_body(html)
        assert "<h2>%s</h2>" % w["inv_title"] in body and "#sum-issued" not in body and said in text_of(body), state
    # off (Demo, no database): nothing of it
    v["summary"]["invoices"] = None
    html, = render([case()], v)
    assert w["inv_title"] not in tab_body(html)


def test_a_company_chosen_takes_the_table_off_the_tab(page_view):
    s = page_view["summary"]
    every, one = render([case(), case(company=s["customers"][0]["key"])], page_view)
    assert "#sum-issued" in every and "#sum-issued" not in one and s["words"]["inv_title"] not in tab_body(one)


def test_in_january_the_year_before_is_its_months_then_its_total_line_then_the_years():
    from datetime import date

    reading = summary_reading()
    view = fd.build_view(reading, date(2027, 1, 3))
    docs = [company(50600, excl="10000", day="2026-01-15"), company(50601, excl="300", day="2027-01-02"),
            student(62600, total="1180", day="2026-12-20")]
    view["summary"] = dict(view["summary"], invoices=issued_part(view, reading, docs=docs))
    v = fd.json_safe(fd.visible_part(view, True, True))
    s = v["summary"]
    p, w = s["invoices"], s["words"]
    html, = render([case()], v)
    rows = drawn_rows(table(html, "issued"))
    assert len(rows) == 14 and rows[12] == line_cells(p["last_year"]["label"], p["last_year"])
    assert rows[0] == line_cells("ינואר 2026", p["months"][0]) and rows[0][1:3] == ["1", money2("10000")]
    assert rows[13][0] == "ינואר 2027 " + w["now"] and rows[13][1:3] == ["1", money2("300")]
    assert foot(table(html, "issued")) == line_cells(w["year_total"], p["months_total"]) and foot(table(html, "issued"))[0] == 'סה"כ 2027'


def test_review_0712_an_unclear_cards_invoice_with_no_amount_is_said_never_read_as_summed():
    """The hostile review of 07.12: the line of the unclear cards counts every invoice of theirs and sums only those with an
    amount, and "no_total" said the two sides' alone, so "2 חשבוניות ... ₪4,000" read as if both were summed."""
    docs = DOCS + [doc(50607, doc_type=1, day="2026-11-06", card="20009", total=None)]
    part, view, _r = run([], docs, keys=KEYS)
    apart = {a["key"]: a for a in issued(laid(part, view))["apart"]}
    assert (apart["unclear"]["count"], apart["unclear"]["money"]) == (2, D("4000"))
    assert (apart["no_total"]["count"], apart["no_total"]["money"]) == (1, None)
