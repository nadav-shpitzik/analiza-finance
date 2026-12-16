"""The month's revenue report on the page (08.12, Chava's "סיווג הכנסות במנדיי 11.26"; slice 1 of the docs repo's spec
§12.4): frontend/finance.js `sumRevenue`, under the summary's invoices issued, drawn from the server's own answer - the view
tests/desk_page_view.py `summary_view` builds, with the report app/desk/books.py `merge` lays from a synthetic copy - so
the page is held to the shape the server really sends. In node (tests/test_desk_page.py's harness) and in Chromium at
monday's widths.

What is held: it opens on the server's default month (the month before the desk's), and a month chosen draws that month;
every number is the part's own, a total too (the page picks, never adds); the month's documents open and close under
their press, each with its mark and why; the part held, none or failed says its sentence; a choice a newer part does not
hold falls back to the default; a company chosen takes the report off the screen, as the invoices issued; every label is a
term of the summary's own legend; every value is escaped; the usage events are the server's closed words, never a document
or an amount; its file is asked of the server by the month alone, of the reading on the screen."""
from __future__ import annotations

import copy
import json
import re

import pytest

from app.desk import revenue as rv
from app.desk import revenue_pl as rpl
from app.desk import summary as sm
from app.desk import usage
from tests.desk_page_view import answer, pl_snapshot, summary_view
from tests.test_desk_page import NODE, drive
from tests.test_desk_summary_page import money2, render, summary_labels, text_of

pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")


@pytest.fixture(scope="module")
def page_view() -> dict:
    return summary_view()


def rcase(month: str = "", docs: bool = False, company: str = "", query: str = "", legend: bool = False) -> dict:
    return {"tab": "summary", "query": query, "legend": legend,
            "sum": {"company": company, "from": "", "to": "", "view": "by_customer", "open": {}, "rev": month,
                    "revDocs": docs, "sub": "accounting"}}


def report_of(v: dict) -> dict:
    return v["summary"]["month_report"]


def panel(html: str) -> str:
    """The report's panel: from its title to the small cards drawn after it."""
    start = html.index("<h2>%s</h2>" % rv.TITLE)
    return html[start:html.index('class="fin-sum-small"', start)]


def tables(p: str) -> list:
    return re.findall(r'<table class="fin-t fin-sum-t fin-sum-rev">(.*?)</table>', p, re.S)


def rows(tbl: str) -> list:
    return [[text_of(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)] for r in re.findall(r"<tr[^>]*>(.*?)</tr>", tbl, re.S)
            if "<td" in r]


def pct(x) -> str:
    return "-" if x is None else "%s%%" % x


def count(n: int) -> str:
    return "{:,}".format(n)


def doc_rows(p: str) -> list:
    tbl = p[p.index('<table class="fin-t fin-sum-t fin-sum-revdocs">'):]
    return rows(tbl[:tbl.index("</table>")])


def expected_tables(m: dict) -> list:
    """The four tables as a person reads them, from the part's month (the page's own order and formats)."""
    split = [[x["label"], money2(x["excl"]), pct(x["share"])] for x in m["split"]] + \
        [[rv.TOTAL_WORD, money2(m["total_excl"]), pct(m["total_share"])]]
    st = m["students"]
    students = [[rv.LINE_WORDS[k], count(st[k]["count"]), money2(st[k]["incl"])] for k in rv.LINES] + \
        [[rv.LINE_WORDS["net"], count(st["net"]["count"]), money2(st["net"]["incl"])]]
    b = m["b2b"]
    b2b = ([[c["name"], count(c["count"]), money2(c["excl"]), pct(c["share"])] for c in b["customers"]] or [["-"]]) + \
        [[rv.TOTAL_B2B_WORD, count(b["net"]["count"]), money2(b["net"]["excl"]), ""]]
    credits = [[rv.MARK_WORDS[k], count(m["credits"][k]["count"]),
                money2(m["credits"][k]["incl"]) if m["credits"][k]["count"] else "-"] for k in rv.MARKS]
    return [split, students, b2b, credits]


# ---- 1. the month: the server's default, and one chosen ------------------------------------------------------------------
def test_the_report_opens_on_the_servers_default_month_and_draws_the_parts_numbers(page_view):
    r = report_of(page_view)
    assert r["state"] == "ok" and r["default"] == "2026-10"
    p = panel(render([rcase()], page_view)[0])
    options = re.findall(r'<option value="([^"]*)"( selected)?>([^<]*)</option>', p)
    assert [(k, label) for k, _s, label in options] == [(m["key"], m["label"]) for m in r["months"]]
    assert [k for k, s, _l in options if s] == ["2026-10"]
    assert [rows(t) for t in tables(p)] == expected_tables(r["by_month"]["2026-10"])
    # the credits' share under the students' table, with its label
    said = re.search(r'<p class="fin-sum-rev-said">(.*?)</p>', p, re.S).group(1)
    assert text_of(said) == "%s %s" % (rv.CREDITS_SHARE_WORD, pct(r["by_month"]["2026-10"]["students"]["credits_share"]))


def test_a_month_chosen_draws_that_month_and_every_month_is_the_parts(page_view):
    r = report_of(page_view)
    keys = [m["key"] for m in r["months"]]
    for key, html in zip(keys, render([rcase(k) for k in keys], page_view)):
        p = panel(html)
        assert re.findall(r'<option value="([^"]*)" selected>', p) == [key]
        assert [rows(t) for t in tables(p)] == expected_tables(r["by_month"][key]), key
    nov = r["by_month"]["2026-11"]
    # the fixture's November holds every side, a credit of each side, and a card whose side is not clear
    assert {x["side"] for x in nov["split"] if x["count"]} == {"b2b", "students", "unclear"}
    assert nov["credits"]["unknown"]["count"] == 2 and len(nov["b2b"]["customers"]) == 2


def test_a_month_a_newer_part_does_not_hold_falls_back_to_its_default(page_view):
    p = panel(render([rcase("2024-01")], page_view)[0])
    assert re.findall(r'<option value="([^"]*)" selected>', p) == [report_of(page_view)["default"]]


# ---- 2. the documents ------------------------------------------------------------------------------------------------------
def test_the_months_documents_open_under_their_press_each_with_its_mark_and_why(page_view):
    r = report_of(page_view)
    nov = r["by_month"]["2026-11"]
    shut, opened = (panel(h) for h in render([rcase("2026-11"), rcase("2026-11", docs=True)], page_view))
    press = '<button type="button" class="fin-linkbtn" data-sum-rev-docs="1" aria-expanded="%s">%s (%d)</button>'
    assert press % ("false", rv.DOCUMENTS_TITLE, len(nov["documents"])) in shut and "fin-sum-revdocs" not in shut
    assert press % ("true", rv.DOCUMENTS_TITLE, len(nov["documents"])) in opened
    got = doc_rows(opened)
    assert len(got) == len(nov["documents"]) == nov["count"]
    for e, cells in zip(nov["documents"], got):
        y, mo, dd = e["date"].split("-")
        assert cells[:7] == [e["number"], "%s.%s.%s" % (dd, mo, y[2:]), e["type_name"], e["customer"], rv.CUSTOMER_TYPE[e["side"]],
                             money2(e["incl"]), money2(e["excl"])], cells
        if e["kind"] == "credit":
            assert cells[7] == "%s %s" % (rv.MARK_WORDS[e["mark"]], e["said"])
        elif e["side"] == "unclear":
            assert cells[7] == e["unclear_why"] and e["unclear_why"]
        else:
            assert cells[7] == ""
    # a credit's chip says why on hover too, and an unknown one is the warning chip
    unknown = next(e for e in nov["documents"] if e.get("mark") == "unknown")
    assert '<span class="fin-chip bad" title="%s">%s</span>' % (unknown["said"].replace('"', "&quot;"), rv.MARK_WORDS["unknown"]) in opened


def test_review_an_unclear_credit_says_its_mark_and_why_its_side_is_not_clear(page_view):
    """The hostile review of 08.12, 9: a credit on a card whose side is not clear drew its mark alone, while the file's note
    says why its side is not clear too."""
    v = copy.deepcopy(page_view)
    nov = report_of(v)["by_month"]["2026-11"]
    at = next(i for i, e in enumerate(nov["documents"]) if e["kind"] == "credit")
    nov["documents"][at].update(side="unclear", unclear_why="סיבה <בדויה>")
    cells = doc_rows(panel(render([rcase("2026-11", docs=True)], v)[0]))[at]
    e = nov["documents"][at]
    assert cells[4] == rv.CUSTOMER_TYPE["unclear"]
    assert cells[7] == "%s %s %s" % (rv.MARK_WORDS[e["mark"]], e["said"], "סיבה <בדויה>")


def test_a_document_the_books_did_not_find_or_with_no_total_says_so_on_its_line_and_the_month_under_it(page_view):
    v = copy.deepcopy(page_view)
    nov = report_of(v)["by_month"]["2026-11"]
    nov["documents"][0]["missing"] = True
    nov["documents"][1]["incl"] = None
    nov["notes_said"] = ["מסמך אחד לא נמצא בחשבשבת בבדיקה האחרונה, ונשאר בכל סכום עד שיתברר שבוטל"]
    p = panel(render([rcase("2026-11", docs=True)], v)[0])
    got = doc_rows(p)
    assert rv.MISSING_SAID in got[0][7] and got[1][5] == "-" and rv.NO_TOTAL_SAID in got[1][7]
    assert "<p>%s.</p>" % nov["notes_said"][0] in p


# ---- 3. the states of the part ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("state,said", [("none", sm.REV_NONE_SAID), ("error", sm.REV_FAILED_SAID)])
@pytest.mark.parametrize("months", [None, []])
def test_a_part_with_no_report_says_its_sentence_and_draws_no_month_no_table_and_no_file(page_view, state, said, months):
    v = copy.deepcopy(page_view)
    v["summary"]["month_report"] = {"state": state, "as_of": None, "said": said, "months": months, "default": None,
                                    "by_month": None, "outside_said": []}
    p = panel(render([rcase("2026-11")], v)[0])
    assert '<p class="fin-books-asof fin-badtext">%s</p>' % said in p
    assert "data-sum-rev-month" not in p and not tables(p) and "data-export=\"summary_revenue\"" not in p
    assert "data-sum-rev-docs" not in p


def test_a_held_part_draws_its_months_with_its_sentence_in_red(page_view):
    v = copy.deepcopy(page_view)
    r = report_of(v)
    r.update(state="held", said=sm.REV_HELD_SAID)
    p = panel(render([rcase()], v)[0])
    said = re.search(r'<p class="fin-books-asof fin-badtext">(.*?)</p>', p).group(1)
    assert said.endswith(" " + sm.REV_HELD_SAID) and "נכון ל-" in said and tables(p)


def test_a_company_chosen_takes_the_report_off_the_screen_as_the_invoices_issued(page_view):
    html = render([rcase(company="A1")], page_view)[0]
    assert "<h2>%s</h2>" % rv.TITLE not in html and "data-sum-rev-month" not in html


def test_a_month_cut_keeps_the_whole_desks_report_its_month_its_own(page_view):
    """A month cut (rule 15) is laid with no report (rule 16: never in a cut, a year of documents in every cut's answer):
    the page draws the whole part's, its month chosen apart from the months cut, every number as the uncut tab draws it."""
    from tests.desk_page_view import summary_cut
    cut = summary_cut("2026-11", "2026-11")
    assert cut["state"] == "ok" and cut["cut"] is not None and cut["month_report"] is None
    r = report_of(page_view)
    for month in ("2026-10", "2026-11"):
        uncut = render([rcase(month)], page_view)[0]
        c = rcase(month)
        c["sum"].update(mfrom="2026-11", mto="2026-11")
        c["cut"] = {"state": "ok", "part": cut}
        html = render([c], page_view)[0]
        assert "fin-sum-small" not in html   # the cut is drawn: no small numbers
        start = html.index("<h2>%s</h2>" % rv.TITLE)
        p = html[start:]
        assert re.findall(r'<option value="([^"]*)" selected>', p) == [month]
        assert [rows(t) for t in tables(p)] == [rows(t) for t in tables(panel(uncut))] == \
            expected_tables(r["by_month"][month]), month


# ---- 4. the page picks, never adds -----------------------------------------------------------------------------------------
def test_review_every_number_of_the_report_is_picked_from_the_part_never_added_in_the_page(page_view):
    """Every sum of the report set to a sentinel no sum of its parts makes: each is drawn where it belongs, so a page that
    added its lines up would draw another number (the review of 02.12's method, for the summary's other totals)."""
    v = copy.deepcopy(page_view)
    m = report_of(v)["by_month"]["2026-11"]
    seen = iter(range(1, 1000))

    def sentinel() -> str:
        return "%d.%02d" % (900000 + next(seen) * 1013, next(seen) % 100)

    for x in m["split"]:
        x.update(excl=sentinel(), share="12.3")
    m["total_excl"] = sentinel()
    for k in ("invoice_receipts", "invoices", "credits", "net"):
        m["students"][k]["incl"] = sentinel()
        m["students"][k]["count"] = next(seen)
    for c in m["b2b"]["customers"]:
        c["excl"] = sentinel()
    m["b2b"]["net"].update(excl=sentinel(), count=next(seen))
    for k in rv.MARKS:
        m["credits"][k].update(count=next(seen), incl=sentinel())
    p = panel(render([rcase("2026-11")], v)[0])
    assert [rows(t) for t in tables(p)] == expected_tables(m)


# ---- 5. the words ---------------------------------------------------------------------------------------------------------
def test_every_label_the_report_draws_is_a_term_of_the_summarys_legend(page_view):
    terms = sm.legend_terms(page_view["summary"]["legend"])
    cases = [rcase(), rcase("2026-11"), rcase("2026-11", docs=True), rcase("2026-03", docs=True)]
    missing = {x for html in render(cases, page_view) for x in summary_labels(html) if x not in terms}
    assert not missing, sorted(missing)


def test_what_the_report_draws_holds_no_retired_word_and_keeps_the_house_style(page_view):
    from tests.test_desk_summary import RETIRED

    for html in render([rcase("2026-11", docs=True), rcase()], page_view):
        words = text_of(panel(html))
        assert not [x for x in RETIRED if x in words], [x for x in RETIRED if x in words]
        assert "—" not in words and "→" not in words and "->" not in words


def test_every_value_of_the_report_is_escaped_into_the_page(page_view):
    bad = '<img src=x onerror="alert(1)">'
    v = copy.deepcopy(page_view)
    r = report_of(v)
    r["said"] = bad
    r["outside_said"] = [bad]
    for m in r["months"]:
        m["label"] = bad
    for rep in r["by_month"].values():
        rep["notes_said"] = [bad]
        for x in rep["split"]:
            x["label"] = bad
        for c in rep["b2b"]["customers"]:
            c["name"] = bad
        for e in rep["documents"]:
            e.update(number=bad, type_name=bad, customer=bad, said=bad, unclear_why=bad)
    for html in render([rcase("2026-11", docs=True), rcase()], v):
        assert "<img" not in html and 'onerror="' not in html
        assert "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;" in html


# ---- 6. usage and the file --------------------------------------------------------------------------------------------------
def test_choosing_a_month_opening_its_documents_and_its_file_send_closed_words_and_ask_the_server_by_the_month(page_view):
    steps = [{"click": [{"fintab": "summary"}]},
             {"choose": [{"sumRevMonth": "1"}, "2026-11"]},
             {"click": [{"sumRevDocs": "1"}]},
             {"click": [{"sumRevDocs": "1"}]},
             {"click": [{"export": "summary_revenue"}]},
             {"wait": 50},
             {"hide": True}]
    got = drive(answer(page_view), steps,
                answers={"GET /api/desk": [{"body": answer(page_view)}],
                         "POST /api/desk/export-link": [{"body": {"url": "/api/desk/export.xlsx?x=1", "expires_in": 120}}]})
    assert 'value="2026-11" selected' in got["steps"][1]["html"]
    assert 'data-sum-rev-docs="1" aria-expanded="true"' in got["steps"][2]["html"]
    assert 'data-sum-rev-docs="1" aria-expanded="false"' in got["steps"][3]["html"]
    events = [e for b in got["usage"] for e in b["body"]["events"]]
    rows_, refused = usage.clean_batch(dict(got["usage"][0]["body"], events=events), 7)
    assert refused == 0 and [x["detail"] for x in rows_] == [e.get("d", {}) for e in events]
    mine = [(e["k"], e.get("d")) for e in events if e["k"] in ("sum_revenue", "export")]
    assert mine == [("sum_revenue", {"period": "2026-11"}), ("sum_revenue", {"open": True}), ("sum_revenue", {"open": False}),
                    ("export", {"list": "summary_revenue"})]
    link = [p[1] for p in got["posts"] if p[0] == "/api/desk/export-link"]
    taken = answer(page_view)["taken_at"]
    assert link == [{"tab": "summary_revenue", "state": "", "period": "2026-11", "customer": "", "q": "", "taken": taken}]
    # never a document's number, a customer or an amount
    text = json.dumps([dict({k: x for k, x in e.items() if k != "t"}, d=e.get("d", {})) for e in events], ensure_ascii=False)
    nov = report_of(page_view)["by_month"]["2026-11"]
    for secret in [e["number"] for e in nov["documents"]] + [c["name"] for c in nov["b2b"]["customers"]]:
        assert secret not in text, secret


def test_the_file_is_offered_only_for_a_month_with_documents(page_view):
    r = report_of(page_view)
    empty = next(m["key"] for m in r["months"] if not r["by_month"][m["key"]]["count"])
    full, none = (panel(h) for h in render([rcase("2026-11"), rcase(empty)], page_view))
    assert '<button class="fin-btn" type="button" data-export="summary_revenue">' in full
    assert '<button class="fin-btn" type="button" data-export="summary_revenue" disabled>' in none


# ---- 7. in a browser, at monday's widths -----------------------------------------------------------------------------------
from tests.test_desk_browser import PW_ROOT, fake_sdk, qa_visit, serve  # noqa: E402,F401 - `serve` is the fixture

REV_FITS = r"""
  const fits = () => page.evaluate(() => {
    const out = { page: document.documentElement.scrollWidth - document.documentElement.clientWidth, over: [], parts: [] };
    const wrap = document.querySelector(".fin-wrap").getBoundingClientRect();
    for (const el of document.querySelectorAll(".fin-sum-revgrid, .fin-sum-revpart, .fin-sum-rev-docs")) {
      const r = el.getBoundingClientRect();
      if (r.left < wrap.left - 1 || r.right > wrap.right + 1 || el.scrollWidth > el.clientWidth + 1) { out.over.push(el.className); }
    }
    for (const part of document.querySelectorAll(".fin-sum-revpart")) {
      const t = part.querySelector("table");
      out.parts.push([Math.round(t.getBoundingClientRect().width), Math.round(part.getBoundingClientRect().width)]);
    }
    const tw = document.querySelector(".fin-sum-revdocs") && document.querySelector(".fin-sum-revdocs").closest(".fin-tw");
    out.docs = tw ? tw.scrollWidth - tw.clientWidth : null;
    return out;
  });
"""


@pytest.mark.skipif(PW_ROOT is None, reason="node with playwright is not installed")
def test_in_a_browser_the_report_fits_both_widths_and_its_month_and_documents_work_by_click_and_key(serve, page_view):  # noqa: F811
    base, _log = serve(page_view)
    got = qa_visit(REV_FITS + r"""
  await page.click('[data-fintab="summary"]');
  await page.waitForSelector("[data-sum-rev-month]");
  out.steps[at] = { first: await fits(), month: await page.$eval("[data-sum-rev-month]", (el) => el.value) };
  await page.selectOption("[data-sum-rev-month]", "2026-11");
  await page.waitForFunction(() => document.querySelector("[data-sum-rev-month]").value === "2026-11" &&
    /\(6\)/.test(document.querySelector("[data-sum-rev-docs]").innerText));
  out.steps[at].chosen = await fits();
  await page.focus("[data-sum-rev-docs]");
  await page.keyboard.press("Enter");
  await page.waitForSelector(".fin-sum-revdocs");
  out.steps[at].opened = await fits();
  out.steps[at].rows = await page.$$eval(".fin-sum-revdocs tbody tr", (r) => r.length);
  out.steps[at].focused = await page.evaluate(() => document.activeElement && document.activeElement.dataset.sumRevDocs);
  await page.click("[data-sum-rev-docs]");
  await page.waitForFunction(() => !document.querySelector(".fin-sum-revdocs"));
  await page.focus("[data-sum-rev-month]");
  await page.keyboard.press("ArrowDown");
  await page.waitForTimeout(1300);
  out.steps[at].keyed = await page.$eval("[data-sum-rev-month]", (el) => el.value);
""", base, fake_sdk({}), sizes=((1280, 748), (1400, 748)))
    assert got["errors"] == [], got["errors"]
    for size in ("1280x748", "1400x748"):
        st = got["steps"][size]
        assert st["month"] == "2026-10", (size, st)
        for name in ("first", "chosen", "opened"):
            x = st[name]
            assert x["page"] <= 0 and not x["over"], (size, name, x)
            # five parts since slice 2: her part א first, here saying the codes are not set (as production, until they are)
            assert len(x["parts"]) == 5 and all(t <= w for t, w in x["parts"]), (size, name, x)
        assert st["opened"]["docs"] == 0 and st["rows"] == 6 and st["focused"] == "1", (size, st)
        assert st["keyed"] == "2026-10", (size, st)


# ---- 8. her part א, the profit and loss by account (slice 2, 09.12; app/desk/revenue_pl.py) ----------------------------------
@pytest.fixture(scope="module")
def pl_view() -> dict:
    return summary_view(pl=pl_snapshot())


PL_TABLE = re.compile(r'<table class="fin-t fin-sum-t fin-sum-rev fin-sum-revpl" data-pl="([^"]*)">(.*?)</table>', re.S)


def pl_table(p: str) -> tuple:
    """(its state, its heads, its rows) of part א on the panel `p`."""
    m = PL_TABLE.search(p)
    assert m, "no part א"
    heads = [text_of(h) for h in re.findall(r"<th[^>]*>(.*?)</th>", m.group(2), re.S)]
    return m.group(1), heads, rows(m.group(2))


def pl_expected(m: dict) -> list:
    """Part א as a person reads it, from the part's month: each line as the server wrote it."""
    return [[x["label"], x["key"] or "", money2(x["net"]), "" if x["kind"] in ("documents", "gap") else pct(x["share"])]
            for x in m["pl"]["lines"]]


def test_her_part_a_heads_the_report_with_the_servers_lines(pl_view):
    r = report_of(pl_view)
    assert r["pl"] == {"state": "set", "said": "", "codes": [700, 710]}
    for month in ("2026-10", "2026-11"):
        p = panel(render([rcase(month)], pl_view)[0])
        state, heads, got = pl_table(p)
        assert state == "read" and heads == [rpl.TITLE, rpl.KEY_WORD, rv.SUM_WORD, rv.SHARE_WORD]
        assert got == pl_expected(r["by_month"][month]), month
        # her part א first: before the split, which is her part ב
        assert p.index("fin-sum-revpl") < p.index("<th>%s</th>" % rv.SPLIT_TITLE)
    oct_ = panel(render([rcase("2026-10")], pl_view)[0])
    tbl = PL_TABLE.search(oct_).group(2)
    foot = tbl[tbl.index("<tfoot>"):]
    assert [k for k in re.findall(r'<tr class="k-pl-(\w+)"', foot)] == ["total", "documents", "gap"]
    gap = r["by_month"]["2026-10"]["pl"]["gap"]
    gap_row = re.search(r'<tr class="k-pl-gap">(.*?)</tr>', tbl, re.S).group(1)
    docs_row = re.search(r'<tr class="k-pl-documents">(.*?)</tr>', tbl, re.S).group(1)
    assert "<b>" in gap_row and money2(gap) in text_of(gap_row) and "<b>" not in docs_row
    said = re.findall(r'<p class="fin-sum-rev-said">(.*?)</p>', oct_, re.S)
    assert "2 שורות של פקודת סגירה (מנה 9998) לא נכללו בסכומים." in [text_of(x) for x in said]


@pytest.mark.parametrize("which", ["not_read", "missing", "other_codes"])
def test_a_month_not_read_and_a_list_not_set_say_their_sentence_and_never_a_zero(pl_view, page_view, which):
    v, month = {"not_read": (pl_view, "2026-09"), "missing": (page_view, "2026-10"),
                "other_codes": (summary_view(pl=dict(pl_snapshot(), revenue_codes=("set", [700, 710, 720]))), "2026-10")}[which]
    p = panel(render([rcase(month)], v)[0])
    state, heads, got = pl_table(p)
    said = {"not_read": rpl.MONTH_SAID["not_read"], "missing": rpl.STATE_SAID["missing"],
            "other_codes": rpl.MONTH_SAID["other_codes"] % ("700, 710", "700, 710, 720")}[which]
    assert state == which and got == [[said]]
    assert "₪" not in "".join(sum(got, []))


def test_review_every_line_of_part_a_is_picked_from_the_part_never_added_in_the_page(pl_view):
    """Each line's amount and share set to a sentinel no sum of the others makes: drawn where it is, as it is."""
    v = copy.deepcopy(pl_view)
    m = report_of(v)["by_month"]["2026-10"]
    for i, x in enumerate(m["pl"]["lines"]):
        x.update(net="%d.%02d" % (700000 + 1013 * i, (37 * i) % 100), share=None if x["share"] is None else "1%d.%d" % (i, i))
    _s, _h, got = pl_table(panel(render([rcase("2026-10")], v)[0]))
    assert got == pl_expected(m)


def test_every_value_of_part_a_is_escaped_into_the_page(pl_view):
    v = copy.deepcopy(pl_view)
    m = report_of(v)["by_month"]["2026-10"]
    m["pl"]["lines"][0].update(label='<img src=x onerror="alert(1)">', key="<b>7</b>")
    m["pl"]["notes_said"] = ['<script>alert(2)</script>']
    p = panel(render([rcase("2026-10")], v)[0])
    assert "<img src=x" not in p and "<b>7</b>" not in p and "<script>alert(2)" not in p
    assert "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;" in p


def pl_notes(p: str) -> list:
    """Each line under part א, in order, as (its class beyond the line's own, whether it is marked partial, its text):
    from its table's end to its part's."""
    m = PL_TABLE.search(p)
    tail = p[m.end():p.index("</div>", m.end())]
    return [(cls.strip(), bool(mark), text_of(t))
            for cls, mark, t in re.findall(r'<p class="fin-sum-rev-said([^"]*)"( data-pl-partial="1")?>(.*?)</p>', tail, re.S)]


def test_review_each_month_says_when_it_was_read_and_one_read_before_it_ended_says_so_in_red(pl_view):
    """The gap sets documents the copy reads every hour against a ledger read when a run read it (the review of 09.12):
    each month says when its accounts were read, in Israel's time, and a month read before it ended says, in red, that
    its accounts are partial - the line the page draws is the server's, never one of its own."""
    r = report_of(pl_view)
    oct_, nov = (r["by_month"][m]["pl"] for m in ("2026-10", "2026-11"))
    assert oct_["read_said"] == nov["read_said"] == rpl.READ_SAID % "09/11/2026 01:00"   # 23:00 UTC is 01:00 in winter
    assert (oct_["partial"], nov["partial"]) == (False, True) and oct_["partial_said"] == ""
    assert pl_notes(panel(render([rcase("2026-10")], pl_view)[0])) == (
        [("", False, oct_["read_said"] + ".")] + [("", False, n + ".") for n in oct_["notes_said"]])
    assert pl_notes(panel(render([rcase("2026-11")], pl_view)[0])) == (
        [("", False, nov["read_said"] + "."), ("fin-badtext", True, rpl.PARTIAL_SAID + ".")]
        + [("", False, n + ".") for n in nov["notes_said"]])
    v = copy.deepcopy(pl_view)   # a month the server says nothing of when: no line, never an empty one
    report_of(v)["by_month"]["2026-10"]["pl"].update(read_said="", notes_said=[])
    assert pl_notes(panel(render([rcase("2026-10")], v)[0])) == []


def test_review_the_read_time_and_the_partial_line_are_escaped_into_the_page(pl_view):
    v = copy.deepcopy(pl_view)
    m = report_of(v)["by_month"]["2026-11"]["pl"]
    m.update(read_said='<img src=x onerror="alert(3)">', partial_said="<script>alert(4)</script>")
    p = panel(render([rcase("2026-11")], v)[0])
    assert "<img src=x" not in p and "<script>alert(4)" not in p
    assert "&lt;img src=x onerror=&quot;alert(3)&quot;&gt;." in p and "&lt;script&gt;alert(4)&lt;/script&gt;." in p


def test_every_label_part_a_draws_is_a_term_of_the_summarys_legend(pl_view, page_view):
    terms = sm.legend_terms(pl_view["summary"]["legend"])
    htmls = render([rcase("2026-10"), rcase("2026-09")], pl_view) + render([rcase("2026-10")], page_view)
    missing = {x for html in htmls for x in summary_labels(html) if x not in terms}
    assert not missing, sorted(missing)
    for word in (rpl.NOT_READ_WORD, rpl.DOCS_LINE_WORD, rpl.GAP_WORD):
        assert word in terms, word


@pytest.mark.skipif(PW_ROOT is None, reason="node with playwright is not installed")
def test_in_a_browser_part_a_fits_both_widths_with_a_long_account_name(serve, pl_view):  # noqa: F811
    v = copy.deepcopy(pl_view)
    first = report_of(v)["by_month"]["2026-10"]["pl"]["lines"][0]
    first["label"] = "הכנסות מהדרכות ארוכות מאוד לקורסי ערב של תוכנית ההסבה המלאה, כולל סדנאות המשך"
    base, _log = serve(v)
    got = qa_visit(REV_FITS + r"""
  await page.click('[data-fintab="summary"]');
  await page.waitForSelector(".fin-sum-revpl");
  out.steps[at] = { first: await fits(),
    pl: await page.$$eval(".fin-sum-revpl tbody tr, .fin-sum-revpl tfoot tr", (r) => r.length),
    weight: await page.$eval(".fin-sum-revpl tr.k-pl-documents td", (td) => getComputedStyle(td).fontWeight),
    code: await page.$eval(".fin-sum-revpl tr.k-pl-code td", (td) => getComputedStyle(td).fontWeight) };
""", base, fake_sdk({}), sizes=((1280, 748), (1400, 748)))
    assert got["errors"] == [], got["errors"]
    n = len(report_of(v)["by_month"]["2026-10"]["pl"]["lines"])
    for size in ("1280x748", "1400x748"):
        st = got["steps"][size]
        x = st["first"]
        assert x["page"] <= 0 and not x["over"], (size, x)
        assert len(x["parts"]) == 5 and all(t <= w for t, w in x["parts"]), (size, x)
        assert st["pl"] == n and st["weight"] == "400" and st["code"] == "600", (size, st)
