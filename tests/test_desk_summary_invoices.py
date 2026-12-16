"""The summary's invoices issued by month (07.12, Chava for Pini: "כל חודש כמה יצאו חשבוניות ללקוחות עסקים וכמה
לסטודנטים בסיכום הפיננסי"), the server half: app/desk/summary.py rule 13 (`books_invoices`, laid by `with_books`) from
app/desk/invoices.py's `series`, computed in the same pass as the two tabs' months.

Each claim with its test: the same documents by the same rules as the tabs (a month both hold is the same numbers, but
for a document of a million ₪ or more, which the tabs keep in its month and the summary says under its table: backlog
0351); the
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
from app.desk import invoices as invoices_mod
from app.desk import summary as sm
from app.desk import view as fd
from tests.desk_fixtures import TODAY, reading_of, snap
from tests.test_desk_books import copy, doc, pay, run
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
    the students' tab's month - their counts, and their sums before VAT. A document of a million ₪ or more is the one
    difference (backlog 0351): the tabs keep it in its month, the summary says it under its table, in its month's line, so
    the cell and that line together are the tabs' month (the hostile review of 16.12: the claim held only without one)."""
    big = [company(50696, excl="2000000", total="2360000", day="2026-04-02"),
           company(50697, card="10091", excl="1500000", total="1770000", day="2026-04-03"),
           student(62696, total="1416000", day="2026-03-04")]
    for docs in (DOCS, DOCS + big):
        part, view, _r = run([], docs, keys=KEYS)
        merged = laid(part, view)
        inv = issued(merged)
        got = by_key(inv)
        lines = {(a["key"], a.get("month")): a for a in inv["apart"]}
        companies = {m["month"]: m for m in merged["b2b"]["books"]["invoices"]["months"]}
        students = {m["month"]: m for m in merged["b2c"]["books"]["invoices"]["months"]}
        both = set(got) & set(companies) & set(students)
        assert len(both) == 11
        for k in both:
            c, s = companies[k], students[k]
            out_b2b = lines.get(("outliers_b2b", k), {"count": 0, "money": D(0)})
            out_st = lines.get(("outliers_students", k), {"count": 0, "money": D(0)})
            assert {"count": got[k]["b2b"]["count"] + out_b2b["count"],
                    "money": got[k]["b2b"]["money"] + out_b2b["money"]} == {
                "count": c["count"] + c["vouchers"]["count"], "money": c["total_excl"] + c["vouchers"]["total_excl"]}, k
            assert {"count": got[k]["students"]["count"] + out_st["count"],
                    "money": got[k]["students"]["money"] + out_st["money"]} == {
                "count": s["count"], "money": s["total_excl"]}, k
    # and with them the April cell is the tabs' April less the two, March's the students' March less theirs
    assert got["2026-04"]["b2b"] == {"count": 0, "money": D(0)} and got["2026-03"]["students"] == {"count": 0, "money": D(0)}
    assert (lines[("outliers_b2b", "2026-04")]["count"], lines[("outliers_students", "2026-03")]["money"]) == (
        2, D("1200000"))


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
    html, = render([case(sub="accounting")], page_view)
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
    # what no cell holds, under the table: each sentence with its money, an amount on one line with its ₪ (0351)
    out = body[body.index("fin-sum-issued-out"):]
    for a in p["apart"]:
        money_html = ': <bdi class="fin-nw">%s</bdi>' % money2(a["money"]) if a["money"] is not None else ""
        said = "".join({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}.get(c, c) for c in a["said"])
        assert "<p>%s%s.</p>" % (said, money_html) in out, a["key"]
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
    html, = render([case(sub="accounting")], v)
    tbl = table(html, "issued")
    w = v["summary"]["words"]
    assert drawn_rows(tbl) == [line_cells(m["label"], m, w["now"] if m["now"] else "") for m in p["months"]]
    assert foot(tbl) == line_cells(w["year_total"], p["months_total"])


def test_a_month_the_part_does_not_hold_is_a_dash_in_its_count_and_so_is_its_years_total(page_view):
    v = _copy.deepcopy(page_view)
    p = v["summary"]["invoices"]
    p["months"][-1].update(b2b=None, students=None, total=None)
    p["months_total"] = None
    html, = render([case(sub="accounting")], v)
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
    html, = render([case(sub="accounting")], v)
    body = tab_body(html)
    asof = re.search(r'<p class="fin-books-asof fin-badtext">(.*?)</p>', body[body.index(w["inv_title"]):], re.S)
    assert asof and sm.INV_HELD_SAID in text_of(asof.group(1)) and "#sum-issued" in body
    for state, said in (("none", "עותק נתוני חשבשבת עוד לא הושלם אף פעם. " + sm.INV_NONE_SAID), ("error", sm.INV_FAILED_SAID)):
        v["summary"]["invoices"] = {"state": state, "as_of": None, "said": said, "months": None, "months_total": None,
                                    "last_year": None, "apart": []}
        html, = render([case(sub="accounting")], v)
        body = tab_body(html)
        assert "<h2>%s</h2>" % w["inv_title"] in body and "#sum-issued" not in body and said in text_of(body), state
    # off (Demo, no database): nothing of it
    v["summary"]["invoices"] = None
    html, = render([case(sub="accounting")], v)
    assert w["inv_title"] not in tab_body(html)


def test_a_company_chosen_takes_the_table_off_the_tab(page_view):
    s = page_view["summary"]
    every, one = render([case(sub="accounting"), case(sub="accounting", company=s["customers"][0]["key"])], page_view)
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
    html, = render([case(sub="accounting")], v)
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


# ---- backlog 0351 (16.12): a document of a million ₪ or more before VAT is in no cell, said under the table with its month ----
# A quantity typed a thousand times over made a month's cell many times its real invoices, and the credit that undoes it names
# another invoice, so nothing pairs the two (the alignment of 03.12, §16.4). Synthetic amounts, never the books' own.
BIG = [company(50690, excl="12000000", total="14160000", day="2026-05-31"),                  # an invoice typed too big
       company(70690, doc_type=3, excl="12000000", total="14160000", day="2026-05-31")]      # the credit that undoes it


def test_0351_a_document_of_a_million_or_more_is_in_no_cell_and_said_under_the_table_with_its_month():
    plain, view, _r = run([], DOCS, keys=KEYS)
    part, _v, _r2 = run([], DOCS + BIG, keys=KEYS)
    before, got = issued(laid(plain, view)), issued(laid(part, view))
    # every cell, the year's total and every line said before are as they were without the two
    assert got["months"] == before["months"] and got["months_total"] == before["months_total"]
    assert by_key(got)["2026-05"]["b2b"] == {"count": 0, "money": D(0)}
    old = {a["key"]: a for a in before["apart"]}
    apart = {a["key"]: a for a in got["apart"]}
    assert {k: apart[k] for k in old} == old
    # each in a line of its own, its side and kind, with its month and its sum
    assert set(apart) - set(old) == {"outliers_b2b", "outlier_credits_b2b"}
    assert (apart["outliers_b2b"]["count"], apart["outliers_b2b"]["money"]) == (1, D("12000000"))
    assert (apart["outlier_credits_b2b"]["count"], apart["outlier_credits_b2b"]["money"]) == (1, D("12000000"))
    assert apart["outliers_b2b"]["month"] == apart["outlier_credits_b2b"]["month"] == "2026-05"
    assert apart["outliers_b2b"]["said"] == "חשבונית אחת של מיליון ₪ ומעלה ללקוחות עסקיים, מחוץ לטבלה (מאי 2026)"
    assert apart["outlier_credits_b2b"]["said"] == "זיכוי אחד של מיליון ₪ ומעלה ללקוחות עסקיים, מחוץ לטבלה (מאי 2026)"
    # in their place among the lines: after the unclear cards', before what has no total
    assert [a["key"] for a in got["apart"]] == [k for k in sm.INV_APART if k in apart]
    # this is the summary's table alone: the companies' tab's months keep them, as before 0351 (its months in two sides say
    # such a document as a gap, `outlier`)
    may = {m["month"]: m for m in part["invoices"]["months"]}["2026-05"]
    assert (may["count"], may["credits"], may["total_excl"]) == (1, 1, D("12000000"))


def test_0351_every_document_is_in_a_cell_or_a_line_under_the_table_once():
    """Of each side, the cells, its credits' line and its outliers' lines are every document of the series' months, the
    month's revenue report's own count: nothing lost, nothing twice. Of every size, every side, both kinds, and on the
    boundary: a million exactly is out, a million less an agora in."""
    docs = DOCS + BIG + [
        company(50691, excl="999999.99", total="1179999.99", day="2026-06-10"),                 # in its cell
        company(50692, excl="1000000", total="1180000", day="2026-06-11"),                     # out: a million exactly
        company(50693, card="10091", excl="2500000", total="2950000", day="2026-07-01"),       # the vouchers' card, b2b
        student(62690, total="2360000", day="2026-08-02"),                                     # a student's, 2M before VAT
        student(70691, doc_type=3, total="1416000", day="2026-08-03"),                         # a student's credit, 1.2M
        doc(50694, doc_type=1, day="2026-09-06", card="20009", excl="3000000", total="3540000"),   # an unclear card's
        doc(70692, doc_type=3, day="2026-09-07", card="20009", excl="1500000", total="1770000"),   # and its credit
        company(50695, total="-1180000", excl="-1000000", day="2026-10-05")]                   # a type 1 below zero: a credit
    part, view, _r = run([], docs, keys=KEYS)
    got = issued(laid(part, view))
    # a line per side, kind and month, each its own month's sum (the hostile review of 16.12: a line of several months
    # summed them), in INV_APART's order and then the months'
    big = [(a["key"], a["month"], a["count"], a["money"]) for a in got["apart"] if "outlier" in a["key"]]
    assert big == [("outliers_b2b", "2026-05", 1, D("12000000")), ("outliers_b2b", "2026-06", 1, D("1000000")),
                   ("outliers_b2b", "2026-07", 1, D("2500000")),
                   ("outlier_credits_b2b", "2026-05", 1, D("12000000")), ("outlier_credits_b2b", "2026-10", 1, D("1000000")),
                   ("outliers_students", "2026-08", 1, D("2000000")), ("outlier_credits_students", "2026-08", 1, D("1200000")),
                   ("outliers_unclear", "2026-09", 1, D("3000000")), ("outlier_credits_unclear", "2026-09", 1, D("1500000"))]
    order = list(sm.INV_APART)
    assert [(order.index(a["key"]), a.get("month") or "") for a in got["apart"]] == sorted(
        (order.index(a["key"]), a.get("month") or "") for a in got["apart"])
    said = {(a["key"], a.get("month")): a["said"] for a in got["apart"]}
    assert said[("outliers_b2b", "2026-06")] == "חשבונית אחת של מיליון ₪ ומעלה ללקוחות עסקיים, מחוץ לטבלה (יוני 2026)"
    assert said[("outlier_credits_b2b", "2026-10")] == "זיכוי אחד של מיליון ₪ ומעלה ללקוחות עסקיים, מחוץ לטבלה (אוקטובר 2026)"
    assert said[("outliers_unclear", "2026-09")] == (
        "חשבונית אחת של מיליון ₪ ומעלה בכרטיס שלא ברור של מי הוא, מחוץ לטבלה (ספטמבר 2026)")
    jun = by_key(got)["2026-06"]["b2b"]
    assert jun == {"count": 1, "money": D("999999.99")}
    apart = {}
    for a in got["apart"]:   # each key's lines summed, every month
        x = apart.setdefault(a["key"], {"count": 0, "money": D(0) if a["money"] is not None else None})
        x["count"] += a["count"]
        if a["money"] is not None:
            x["money"] += a["money"]
    # by side: the cells and the lines under the table are the documents of the year's months, each once
    reports = part["month_report"]["by_month"]
    months = [m["key"] for m in got["months"]]
    for side, cell, credits, out_inv, out_cr in (("b2b", "b2b", "credits_b2b", "outliers_b2b", "outlier_credits_b2b"),
                                                 ("students", "students", "credits_students", "outliers_students",
                                                  "outlier_credits_students")):
        listed = [e for k in months for e in reports[k]["documents"] if e["side"] == side]
        invoices = [e for e in listed if e["kind"] != "credit"]
        credits_ = [e for e in listed if e["kind"] == "credit"]
        assert sum(by_key(got)[k][cell]["count"] for k in months) + apart[out_inv]["count"] == len(invoices), side
        assert apart.get(credits, {"count": 0})["count"] + apart[out_cr]["count"] == len(credits_), side
        assert sum((by_key(got)[k][cell]["money"] for k in months), D(0)) + apart[out_inv]["money"] == sum(
            (abs(e["excl"]) for e in invoices), D(0)), side
        # the credits' money too, not their count alone (the hostile review of 16.12)
        assert apart.get(credits, {"money": D(0)})["money"] + apart[out_cr]["money"] == sum(
            (abs(e["excl"]) for e in credits_), D(0)), side
    unclear = [e for k in months for e in reports[k]["documents"] if e["side"] == "unclear"]
    for line, out, kind in (("unclear", "outliers_unclear", "invoice"), ("credits_unclear", "outlier_credits_unclear", "credit")):
        mine = [e for e in unclear if (e["kind"] == "credit") == (kind == "credit")]
        assert apart.get(line, {"count": 0})["count"] + apart[out]["count"] == len(mine), line
        assert apart.get(line, {"money": D(0)})["money"] + apart[out]["money"] == sum((abs(e["excl"]) for e in mine), D(0)), line


def test_0351_a_held_part_a_cut_and_a_part_of_before_0351():
    part, view, _r = run([], DOCS + BIG, keys=KEYS)
    # held: said as when current
    held = issued(laid(part, view, "held", ["copy_stale"]))
    assert {a["key"] for a in held["apart"]} >= {"outliers_b2b", "outlier_credits_b2b"}
    # a month cut (rule 15) without May says nothing of it; one with May says it
    rows = view["summary"]["months"]
    june_on = [r for r in rows if r["key"] >= "2026-06"]
    cut = sm.books_invoices(june_on, 2026, part["invoices"], "ok", None, "", cut=True)
    assert not [a for a in cut["apart"] if "outlier" in a["key"]]
    may = [r for r in rows if r["key"] == "2026-05"]
    cut = sm.books_invoices(may, 2026, part["invoices"], "ok", None, "", cut=True)
    assert {a["key"]: a["count"] for a in cut["apart"] if "outlier" in a["key"]} == {"outliers_b2b": 1, "outlier_credits_b2b": 1}
    # a series computed before 0351 held its outliers in its cells, and no `outliers`: May's cell holds the two, as it did,
    # and no line says them (the hostile review of 16.12: dropping `outliers` from a new series lost them, and passed)
    series = part["invoices"]["series"]
    cells = {p: {m: dict(c) for m, c in series[p].items()} for p in invoices_mod.SERIES_PARTS}
    for p_ in invoices_mod.SERIES_PARTS:
        for m, c in series["outliers"][p_].items():
            for f, v in c.items():
                cells[p_][m][f] += v
    old = dict(part["invoices"], series=dict({k: v for k, v in series.items() if k != "outliers"}, **cells))
    got = sm.books_invoices(rows, 2026, old, "ok", None, "")
    assert by_key(got)["2026-05"]["b2b"] == {"count": 1, "money": D("12000000")}
    assert {a["key"]: (a["count"], a["money"]) for a in got["apart"] if a["key"] == "credits_b2b"}["credits_b2b"][0] == (
        1 + {a["key"]: a["count"] for a in issued(laid(part, view))["apart"]}["credits_b2b"])
    assert not [a for a in got["apart"] if "outlier" in a["key"]]


def test_review_1612_an_undated_or_later_document_of_a_million_is_counted_in_those_lines_never_in_a_months_line():
    """The hostile review of 16.12: the legend said every document of a million ₪ or more is in its own line with its
    month. One with no date, or dated after the current month, has none: it is counted in those two lines, as any
    document, and summed nowhere; the legend now says so."""
    docs = DOCS + [company(50698, excl="5000000", total="5900000", day=None),
                   company(50699, excl="4000000", total="4720000", day="2026-12-02")]
    part, view, _r = run([], docs, keys=KEYS)
    got = issued(laid(part, view))
    plain = issued(laid(run([], DOCS, keys=KEYS)[0], view))
    assert got["months"] == plain["months"] and not [a for a in got["apart"] if "outlier" in a["key"]]
    lines = {a["key"]: a for a in got["apart"]}
    assert (lines["undated"]["count"], lines["undated"]["money"]) == (1, None)
    assert (lines["later"]["count"], lines["later"]["money"]) == (
        {a["key"]: a["count"] for a in plain["apart"]}.get("later", 0) + 1, None)
    legend = {i["term"]: i["text"] for part_ in sm.summary_legend(TODAY) for i in part_["items"]}[sm.INV_OUT]
    assert "באחד מחודשי הטבלה" in legend and "נספרים, ולא בסכום, גם של מיליון ₪ ומעלה" in legend


def test_review_1612_a_held_part_of_last_month_says_nothing_of_a_million_in_the_current_month():
    """A part held from October's reading, shown in November: November is not in its series (an empty column), its
    documents were "after the current month" then. One of a million ₪ or more there is in no line - none of the series'
    months holds it, and the "later" line of another month is not said (its later is the table's November)."""
    docs = DOCS + [company(50698, excl="5000000", total="5900000", day="2026-11-03")]
    reading = reading_of(snap([], []))
    october = fd.build_view(reading, date(2026, 10, 20))
    old = db.compute(reading, october, copy(docs), KEYS)
    _p, view, _r = run([], DOCS, keys=KEYS)
    got = issued(laid(old, view, "held", ["copy_stale"]))
    assert by_key(got)["2026-11"]["b2b"] is None
    assert not [a for a in got["apart"] if "outlier" in a["key"] or a["key"] == "later"]
    # and the same document in a part of November is November's line
    now, view2, _r2 = run([], docs, keys=KEYS)
    lines = [(a["key"], a["month"], a["money"]) for a in issued(laid(now, view2))["apart"] if "outlier" in a["key"]]
    assert lines == [("outliers_b2b", "2026-11", D("5000000"))]


def test_0351_the_words_say_a_million_as_the_rule_counts_it():
    """INV_BIG says cards.OUTLIER in words: the two move together."""
    from app.recon import cards

    assert cards.OUTLIER == D(1000000) and sm.INV_BIG == "של מיליון ₪ ומעלה"
    assert cards.outlier({"total_excl": D("1000000")}) and cards.outlier({"total_excl": D("-1000000")})
    assert not cards.outlier({"total_excl": D("999999.99")}) and not cards.outlier({"total_excl": None, "total_incl": D(9e9)})
    for key, (_p, field, words) in sm.INV_APART.items():
        assert ("outlier" in key) == (field in sm.INV_OUTLIER_FIELDS) == all(sm.INV_BIG in w for w in words), key
    # the legend says it where the table and the books' revenue are explained
    texts = {x["term"]: x["text"] for p in sm.summary_legend(TODAY) for x in p["items"]}
    w = sm.summary_words(TODAY)
    assert "מיליון ₪ ומעלה" in texts[sm.INV_OUT] and "מיליון ₪ ומעלה" in texts[w["revenue_books"]]
    assert "מיליון ₪ ומעלה" in [t for k, t in texts.items() if k.startswith(sm.INV_TITLE)][0]


def test_0351_nothing_of_a_document_leaves_in_its_lines():
    part, view, _r = run([], DOCS + BIG, keys=KEYS)
    text = json.dumps(fd.json_safe(issued(laid(part, view))), ensure_ascii=False)
    for leak in ("50690", "70690", "30001", "חברה בדויה"):
        assert leak not in text, leak


# ---- 0351, the page: the line of a million or more under the table, and every amount on one line with its ₪ ----------------
def big_view(page_view: dict) -> dict:
    """The page's view with the invoice typed too big and its credit, in May (BIG), laid on its summary's invoices."""
    from datetime import date

    from tests.desk_page_view import issued_docs

    reading = summary_reading()
    view = fd.build_view(reading, date(2026, 11, 9))
    v = _copy.deepcopy(page_view)
    v["summary"]["invoices"] = fd.json_safe(issued_part(view, reading, docs=issued_docs() + BIG))
    return v


def test_0351_the_page_draws_the_line_of_a_million_or_more_under_the_table_and_may_as_a_month(page_view):
    v = big_view(page_view)
    p = v["summary"]["invoices"]
    html, = render([case(sub="accounting")], v)
    body = tab_body(html)
    out = body[body.index("fin-sum-issued-out"):]
    assert ('<p>חשבונית אחת של מיליון ₪ ומעלה ללקוחות עסקיים, מחוץ לטבלה (מאי 2026): '
            '<bdi class="fin-nw">12,000,000.00 ₪</bdi>.</p>') in out
    assert ('<p>זיכוי אחד של מיליון ₪ ומעלה ללקוחות עסקיים, מחוץ לטבלה (מאי 2026): '
            '<bdi class="fin-nw">12,000,000.00 ₪</bdi>.</p>') in out
    # May's line is the month's own invoices: none here, its count 0 and its sum "-"
    may = [r for r in drawn_rows(table(html, "issued")) if r[0] == "מאי 2026"][0]
    assert may[1:3] == ["0", "-"] and "12,000,000" not in text_of(table(html, "issued"))
    assert drawn_rows(table(html, "issued")) == [line_cells(m["label"], m, v["summary"]["words"]["now"] if m["now"] else "")
                                                 for m in p["months"]]


from tests.test_desk_browser import PW_ROOT, fake_sdk, qa_visit, serve  # noqa: E402,F401 - `serve` is the fixture


@pytest.mark.skipif(PW_ROOT is None, reason="node with playwright is not installed")
def test_0351_in_a_browser_every_amount_keeps_its_shekel_on_its_line_on_every_tab(serve, page_view):  # noqa: F811
    """QA 16.12: "8,051" at the end of a line under "עוד צפוי להיגבות" and its ₪ on the next. Every amount the page draws
    with `money` or `money2` is one unbreakable piece (`fin-nw`): on each tab, at both of monday's widths, each is nowrap in
    the page's own CSS and one box on the screen. And no other amount on the page - one written into a sentence, by the
    page (`amountText`) or by the server (cards.money_text) - has a breakable space before its ₪ (the hostile review of
    16.12: the browser test saw the `bdi`s alone)."""
    base, _log = serve(big_view(page_view))
    got = qa_visit(r"""
  const amounts = () => page.evaluate(() => {
    const out = { n: 0, wrapped: [], free: [] };
    for (const el of document.querySelectorAll("#fin-root bdi")) {
      if (!/₪$/.test(el.textContent.trim()) || !el.getClientRects().length) { continue; }
      out.n += 1;
      if (getComputedStyle(el).whiteSpace !== "nowrap") { out.free.push(el.textContent); }
      if (el.getClientRects().length !== 1) { out.wrapped.push(el.textContent); }
    }
    // every other amount: no ordinary space between a digit and its shekel, in the text or in a title
    const rest = document.querySelector("#fin-root").innerHTML.replace(/<bdi class="fin-nw">[^<]*<\/bdi>/g, "");
    out.plain = rest.match(/.{0,40}\d ₪/g) || [];
    out.sentences = (rest.match(/\d&nbsp;₪/g) || []).length;
    return out;
  });
  out.steps[at] = {};
  for (const tab of ["b2c", "b2b", "summary"]) {
    await page.click('[data-fintab="' + tab + '"]');
    await page.waitForSelector('.fin-tab.on[data-fintab="' + tab + '"]');
    out.steps[at][tab] = await amounts();
  }
  out.steps[at].out = await page.$eval(".fin-sum-issued-out", (el) => el.innerText);
""", base, fake_sdk({}), sizes=((1280, 748), (1400, 748)))
    assert got["errors"] == [], got["errors"]
    for size in ("1280x748", "1400x748"):
        st = got["steps"][size]
        for tab in ("b2c", "b2b", "summary"):
            x = st[tab]
            assert x["n"] > 3 and x["free"] == [] and x["wrapped"] == [] and x["plain"] == [], (size, tab, x)
        # the sentences with an amount are there to be seen: the details' and the lists' (cohorts' notes, the books' marks)
        assert sum(st[tab]["sentences"] for tab in ("b2c", "b2b", "summary")) > 0, st
        assert "של מיליון ₪ ומעלה ללקוחות עסקיים, מחוץ לטבלה (מאי 2026): 12,000,000.00 ₪" in st["out"], (size, st["out"])


def test_review_1612_every_amount_the_server_writes_into_a_sentence_keeps_its_shekel_on_its_line():
    """The hostile review of 16.12 found the page's sentences (`amountText`) breaking a line between an amount and its ₪;
    the server's sentences wrote them so too - a mark's whole words and its sentence, a proposal's, a payment's evidence.
    One helper writes them all, with a no-break space (cards.money_text), and no other format in the server writes an
    amount before a ₪."""
    import pathlib

    from app.recon import cards

    assert cards.money_text(D("1234.5")) == "1,234.50\u00a0₪" and db.money_text is cards.money_text
    part, _v, _r = run([pay(1, "62700", paid="4000")], [doc(62700, total="3000")])
    words = [w for m in part["marks"]["1"] for w in (m["long"], m["text"])]
    assert words and all("4,000.00\u00a0₪" in w or "3,000.00\u00a0₪" in w for w in words)
    assert not [w for w in words if re.search(r"\d ₪", w)]
    fmt = re.compile(r"(\}|%[sdf]) ₪")
    hits = [(str(f), i) for f in sorted(pathlib.Path("app").rglob("*.py"))
            for i, line in enumerate(f.read_text(encoding="utf-8").split("\n"), 1) if fmt.search(line)]
    assert hits == []
