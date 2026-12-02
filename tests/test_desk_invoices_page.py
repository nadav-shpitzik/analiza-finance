"""The invoices by month on the page (Chava and Pini 30.11): frontend/finance.js, its block "חשבוניות לפי חודש", drawn from the
server's own answer - the view built by app/desk/view.py, the books' part computed by app/desk/books.py on a synthetic copy,
laid by `merge`, cut by `visible_part` and sent as `json_safe` writes it - so the page is held to the shape the server
really sends. In node (tests/test_desk_page.py's harness) and in a browser (Playwright, the widths of monday)."""
from __future__ import annotations

import re
from html import unescape

import pytest

from app.desk import books as db
from app.desk import invoices as inv
from app.desk import view as fd
from tests.desk_fixtures import b2
from tests.desk_page_view import answer
from tests.test_desk_books import doc, run
from tests.test_desk_page import NODE, drive

pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")
KEYS = {"30001": ["חברה בדויה"], "30002": ["חברה שנייה"]}


def company(number, excl, day="2026-11-03", doc_type=1, card="30001", **kw) -> dict:
    total = str(round(float(excl) * 1.18, 2)) if excl is not None else None
    return doc(number, total=total, excl=excl, day=day, doc_type=doc_type, card=card, name="חברה בדויה", **kw)


DOCS = [company(50600, "10000"), company(50601, "2500.50", day="2026-11-05", card="30002"),
        company(70500, "1000", doc_type=3, day="2026-11-06"),
        company(50590, "7000", day="2026-10-20"),
        company(50591, "3000", day="2026-09-02", card="10091"),                     # the vouchers': apart
        doc(50592, doc_type=1, day="2026-11-07", card="20009", excl="4000")]        # a card not clear: apart


def served(docs=DOCS, state="ok", b2c=True, b2b=True, **part_over) -> dict:
    """GET /api/desk's answer as the server builds it for a reader of these boards."""
    part, view, _r = run([], docs, [b2(1, invoice="50600")], keys=KEYS)
    part = dict(part, state=state, reasons=[], as_of="2026-11-09T08:00:00+00:00", key="k-1", **part_over)
    return answer(fd.json_safe(fd.visible_part(db.merge(view, part), b2c, b2b)))


def b2b_html(body: dict, **b2) -> str:
    got = drive(body, [{"show": {"tab": "b2b", "query": "", "b2": dict({"state": "tasks", "view": "list", "customer": ""}, **b2)}}])
    return got["steps"][0]["html"]


def text_of(html: str) -> str:
    """The words a person reads: no tags, one space, and no direction mark (he-IL writes one before a negative number)."""
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html)).replace("\u200e", "").replace("\u200f", "")).strip()


def fig(html: str, title: str) -> str:
    head = "<dt>%s</dt><dd>" % title
    return text_of(html[html.index(head) + len(head):].split("</dd>")[0])


def test_beside_the_open_balance_the_desks_month_its_sum_and_how_many_and_the_view_is_offered():
    html = b2b_html(served())
    # as the table writes it, agorot where it has them (the review of 30.11)
    assert fig(html, "חשבוניות שהופקו החודש") == "12,500.50 ₪ (2 חשבוניות)"
    assert 'data-b2view="invoices"' in html and "חשבוניות לפי חודש</button>" in html
    # the open balance's figure is where it was, first
    assert html.index("<dt>יתרה פתוחה</dt>") < html.index("<dt>חשבוניות שהופקו החודש</dt>")


def test_the_view_is_the_servers_twelve_months_with_their_sums_and_total_and_what_was_counted_apart():
    body = served()
    html = b2b_html(body, view="invoices")
    p = body["view"]["b2b"]["books"]["invoices"]
    assert "<h2>חשבוניות לפי חודש</h2>" in html and inv.ABOUT in unescape(html)
    rows = re.findall(r'<tr class="fin-(?:rowbtn|inv-none)[^"]*"[^>]*>(.*?)</tr>', html)
    assert len(rows) == 12
    cells = [[text_of(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", r)][1:] for r in rows]
    # Nadav 02.12: beside the books' side, monday's, and the gaps between them (app/desk/b2b_books.py)
    assert [h for h in re.findall(r'<th class="k-[a-z]+[^"]*">([^<]*)</th>', html) if h] == [
        "חודש", "חויבו במאנדיי", "הופקו בחשבשבת", "הפרש", "זיכויים", "פערים"]
    # the month's difference (monday less the books, b2b_books.difference) and its gaps by group (gap_split)
    assert cells[0] == ["נובמבר 2026", "1,000 ₪ (1)", "12,500.50 ₪ (2)", "-11,500.50 ₪", "1,000 ₪ (1)", "3 לבדיקה"]
    assert cells[1] == ["אוקטובר 2026", "-", "7,000 ₪ (1)", "-7,000 ₪", "-", "1 לבדיקה"]
    assert cells[2][:3] == ["ספטמבר 2026", "-", "-"]          # the vouchers' month: nothing of the companies'
    assert cells[-1][0] == "דצמבר 2025"
    foot = text_of(html[html.index("<tfoot>"):html.index("</tfoot>")])
    assert foot == "סה\"כ 12 החודשים 1,000 ₪ (1) 19,500.50 ₪ (3) -18,500.50 ₪ 1,000 ₪ (1) 4 לבדיקה"
    assert p["totals"]["count"] == 3
    page = text_of(html)
    assert "בכרטיס 10091 בחשבשבת (השוברים של משרד הביטחון), מחוץ לטבלה: חשבונית אחת, 3,000.00 ₪." in page
    assert "בכרטיסים שלא ברור אם הם של סטודנט/ית או של חברה, מחוץ לטבלה: חשבונית אחת, 4,000.00 ₪." in page
    # no tile is the current one outside the list (a tile is "fin-state"; the current one "fin-state on", aria-pressed)
    assert 'class="fin-state' in html and 'class="fin-state on' not in html and 'aria-pressed="true" data-b2state' not in html


def test_a_month_opened_lists_its_documents_a_credit_under_credits_and_what_it_counted_apart():
    html = b2b_html(served(), view="invoices", months={"2026-11": True, "2026-09": True})
    sub = re.findall(r'<tr class="fin-subrow(?! fin-gap)[^"]*">(.*?)</tr>', html)
    docs = [[text_of(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", r)] for r in sub]
    # one line each, the company named once when its card says the same (Nadav 02.12: "יש המון טקסט")
    assert docs[0] == ["", "70500 חשבונית זיכוי · חברה בדויה · 06.11.26", "", "", "", "-1,000 ₪", ""]
    assert docs[1] == ["", "50601 חשבונית מס · חברה בדויה · חברה שנייה · 05.11.26", "", "2,500.50 ₪", "", "", ""]
    assert docs[2] == ["", "50600 חשבונית מס · חברה בדויה · 03.11.26", "", "10,000 ₪", "", "", ""]
    # the month's gaps first, each in its words (Nadav 02.12)
    gaps = [text_of(g) for g in re.findall(r'<span class="fin-gap-words">(.*?)</span>', html)]
    assert gaps == ["החשבונית באסמכתת חשבונית בכרטיס של חברה אחרת", "חשבונית בחשבשבת שאף חיוב במאנדיי לא מפנה אליה",
                    "חשבונית זיכוי שלא מציינת איזו חשבונית ביטלה"]
    assert html.index("fin-gaprow") < html.index('<bdi dir="ltr">70500</bdi> <span')
    notes = [text_of(c) for c in re.findall(r'<td colspan="7" class="fin-subnote">(.*?)</td>', html)]
    assert notes == ["בכרטיסים שלא ברור אם הם של סטודנט/ית או של חברה, מחוץ לטבלה: חשבונית אחת, 4,000.00 ₪",
                     "בכרטיס 10091 בחשבשבת (השוברים של משרד הביטחון), מחוץ לטבלה: חשבונית אחת, 3,000.00 ₪"]


def test_a_reader_of_b2b_charge_alone_is_never_told_of_the_unclear_cards():
    html = b2b_html(served(b2c=False), view="invoices", months={"2026-11": True})
    assert "שלא ברור אם הם של סטודנט/ית או של חברה" not in unescape(html)
    assert "השוברים של משרד הביטחון" in unescape(html)


def test_a_search_opens_the_months_holding_what_it_finds_marks_it_and_changes_no_number():
    body = served()
    got = drive(body, [{"show": {"tab": "b2b", "b2": {"state": "tasks", "view": "invoices", "customer": ""}}},
                       {"type": "50590"}])
    html = got["steps"][-1]["html"]
    assert '<mark class="fin-mark"><bdi dir="ltr">50590</bdi></mark>' in html
    assert 'data-b2month="2026-10" tabindex="0" aria-expanded="true"' in html
    assert 'data-b2month="2026-11" tabindex="0" aria-expanded="false"' in html
    assert "חשבונית אחת מתאימה לחיפוש. הסכומים בטבלה הם של החודשים כולם" in text_of(html)
    foot = text_of(html[html.index("<tfoot>"):html.index("</tfoot>")])
    assert foot.startswith("סה\"כ 12 החודשים 1,000 ₪ (1) 19,500.50 ₪ (3)")


def test_without_the_books_no_figure_and_no_view_and_a_failure_is_said_where_the_view_is():
    off = served(state="off")
    off["view"]["books"] = dict(off["view"]["books"], state="off")
    html = b2b_html(off)
    assert "חשבוניות שהופקו" not in html and 'data-b2view="invoices"' not in html
    # asked for while off (a state kept from before): the list, and "רשימה" the button pressed
    html = b2b_html(off, view="invoices")
    assert "<h2>חשבוניות לפי חודש</h2>" not in html
    assert 'aria-pressed="true" data-b2view="list"' in html
    failed = served(invoices={"error": "ZeroDivisionError"})
    html = b2b_html(failed, view="invoices")
    assert "חשבוניות שהופקו" not in html
    assert "לא הצלחנו לחשב עכשיו את החשבוניות לפי חודש מעותק נתוני חשבשבת. שאר המסך מעודכן." in unescape(html)


def test_the_views_words_are_the_legends():
    terms = " ".join(term for term, _text in fd.LEGEND["b2b"])
    for word in ("חשבוניות לפי חודש", "חשבוניות שהופקו", "זיכויים", "נטו (ללא מע\"מ)"):
        assert word in terms, word
    legend = dict(fd.LEGEND["b2b"])
    said = next(t for k, t in legend.items() if k.startswith("יתרה פתוחה"))
    assert "נקראת מסטטוס התשלום במאנדיי, ולא מחשבשבת" in said


def test_the_view_is_sent_as_its_own_usage_word_and_leaves_a_chosen_company():
    body = served()
    got = drive(body, [{"show": {"tab": "b2b", "b2": {"state": "tasks", "view": "list", "customer": ""}}},
                       {"click": [{"b2view": "invoices"}]}], useFlushMs=0)
    events = [e for b in got["usage"] for e in b["body"]["events"]]
    assert [e["d"] for e in events if e["k"] == "view"] == [{"view": "invoices"}]
    assert "<h2>חשבוניות לפי חודש</h2>" in got["steps"][-1]["html"]


# ---- in a browser, at monday's widths -----------------------------------------------------------------------------------
from tests.test_desk_browser import PW_ROOT, fake_sdk, qa_visit, serve  # noqa: E402,F401 - `serve` is the fixture


@pytest.mark.skipif(PW_ROOT is None, reason="node with playwright is not installed")
def test_in_a_browser_the_view_fits_monday_a_click_and_enter_open_a_month_and_nothing_errs(serve):  # noqa: F811
    base, _log = serve(served()["view"])
    got = qa_visit(r"""
  await page.click('[data-fintab="b2b"]');
  await page.click('[data-b2view="invoices"]');
  await page.waitForSelector(".fin-inv-t");
  await page.click('[data-b2month="2026-11"]');
  await page.waitForSelector("tr.fin-subrow");
  out.steps[at] = await page.evaluate(() => {
    const t = document.querySelector(".fin-inv-t"), tw = t.closest(".fin-tw");
    return { fits: t.getBoundingClientRect().width <= tw.getBoundingClientRect().width && tw.scrollWidth <= tw.clientWidth,
      sub: document.querySelectorAll(".fin-inv-t tr.fin-subrow").length,
      open: document.querySelector('[data-b2month="2026-11"]').getAttribute("aria-expanded"),
      figures: [...document.querySelectorAll(".fin-figs dt")].map((x) => x.textContent),
      pressed: (document.querySelector('[data-b2view="invoices"]') || {}).getAttribute("aria-pressed") };
  });
  await page.focus('[data-b2month="2026-10"]');
  await page.keyboard.press("Enter");
  await page.waitForSelector('[data-b2month="2026-10"][aria-expanded="true"]');
  out.steps[at].kb = await page.$eval('[data-b2month="2026-10"]', (el) => el.getAttribute("aria-expanded"));
  await page.click('[data-b2month="2026-11"]');
  out.steps[at].closed = await page.$eval('[data-b2month="2026-11"]', (el) => el.getAttribute("aria-expanded"));
""", base, fake_sdk({}), sizes=((1280, 748), (1400, 748)))
    assert got["errors"] == [], got["errors"]
    for size in ("1280x748", "1400x748"):
        s = got["steps"][size]
        assert s["fits"] and s["open"] == "true" and s["pressed"] == "true", (size, s)
        # November's three gaps under the one word of their group, "לבדיקה" (Nadav 02.12), its three documents and its
        # line of what it counted apart (the unclear card: a member of both boards)
        assert s["sub"] == 8, (size, s)
        assert "חשבוניות שהופקו החודש" in s["figures"]
        assert s["kb"] == "true" and s["closed"] == "false", (size, s)


def test_a_document_without_a_total_or_not_found_is_said_on_its_line_and_its_month():
    docs = [company(50600, "10000", missing=True), company(50601, None)]
    docs[1]["total_excl"] = None
    html = b2b_html(served(docs), view="invoices", months={"2026-11": True})
    page = text_of(html)
    assert "חשבשבת ענתה שלא נמצא בקריאה האחרונה. נספר עד שיתברר שנמחק" in page
    assert "מסמך אחד: אין לו בעותק נתוני חשבשבת סכום ללא מע\"מ, ולכן הוא לא בסכום" in page
    row = re.findall(r'<tr class="fin-rowbtn[^"]*"[^>]*data-b2month="2026-11"[^>]*>(.*?)</tr>', html)[0]
    assert [text_of(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row)][1:4] == ["נובמבר 2026", "1,000 ₪ (1)", "10,000 ₪ (2)"]


def test_a_part_held_from_the_month_before_is_not_this_months_figure_and_an_undated_document_is_said():
    body = served()
    body["view"]["today"] = "2026-12-01"          # the reading of a new month, the books' part still November's
    html = b2b_html(body)
    assert "חשבוניות שהופקו החודש" not in html and 'data-b2view="invoices"' in html
    body = served()
    body["view"]["b2b"]["books"]["invoices"]["totals"]["undated"] = 2
    assert "2 מסמכים של חברות בלי תאריך בעותק נתוני חשבשבת, ולכן לא באף חודש." in text_of(b2b_html(body, view="invoices"))


def test_what_was_counted_apart_is_said_whole_its_credits_and_its_documents_in_no_month():
    """The review of 30.11 (3, 4): a part counted apart says its credits and its documents that fall in no month, each a
    clause of its own; and a company's document dated after the desk's month is said under the table, never lost."""
    docs = DOCS + [company(70501, "500", doc_type=3, card="10091"), company(50620, "100", day="2026-12-02"),
                   company(50621, "100", day=None, card="10091")]
    page = text_of(b2b_html(served(docs), view="invoices"))
    assert ("בכרטיס 10091 בחשבשבת (השוברים של משרד הביטחון), מחוץ לטבלה: חשבונית אחת, 3,000.00 ₪; זיכוי אחד, 500.00 ₪; "
            "מסמך אחד בלי תאריך בעותק נתוני חשבשבת.") in page
    assert "מסמך אחד של חברה בתאריך אחרי החודש הנוכחי, ולכן לא באף חודש בטבלה." in page


def test_a_search_marks_what_it_found_the_number_or_the_card_and_its_companies():
    got = drive(served(), [{"show": {"tab": "b2b", "b2": {"state": "tasks", "view": "invoices", "customer": ""}}},
                           {"type": "חברה שנייה"}])
    html = got["steps"][-1]["html"]
    assert '<mark class="fin-mark">חברה בדויה · חברה שנייה</mark>' in html
    assert '<mark class="fin-mark"><bdi dir="ltr">50601</bdi></mark>' not in html


def test_a_figure_from_a_part_that_is_not_fresh_says_the_books_time():
    body = served(state="held")
    html = b2b_html(body)
    assert "(לפי הספרים נכון ל-" in fig(html, "חשבוניות שהופקו החודש")
    assert "(לפי הספרים" not in fig(b2b_html(served()), "חשבוניות שהופקו החודש")


# ---- the students' tab (30.11, Chava: "תוכל לעשות אותו דבר בי טו סי?") ---------------------------------------------------
STUDENT_DOCS = [doc(62600, total="4000", day="2026-11-04", doc_type=2, card="20001", name="דנה לוי"),
                doc(62601, total="2500.50", day="2026-11-05", doc_type=2, card="20002", name="יואב שטרן"),
                doc(70600, total="1000", day="2026-11-06", doc_type=3, card="20001", name="דנה לוי"),
                doc(62590, total="3000", day="2026-10-20", doc_type=2, card="20003", name="מאיה גולן")]


def b2c_html(body: dict, **sc) -> str:
    got = drive(body, [{"show": {"tab": "b2c", "query": "", "sc": dict({"state": "tasks", "period": "", "view": "list",
                                                                         "open": {}}, **sc)}}])
    return got["steps"][0]["html"]


def test_on_the_students_tab_the_figure_and_the_view_with_vat():
    body = served(DOCS + STUDENT_DOCS)
    html = b2c_html(body)
    assert fig(html, "חשבוניות שהופקו החודש") == "6,500.50 ₪ (2 חשבוניות)"
    assert 'data-scview="invoices"' in html and "חשבוניות לפי חודש</button>" in html
    html = b2c_html(body, view="invoices", months={"2026-11": True})
    heads = [text_of(h) for h in re.findall(r"<th[^>]*>(.*?)</th>", html)]
    assert heads[1:] == ["חודש", "חשבוניות", "סכום (כולל מע\"מ)", "זיכויים", "נטו (כולל מע\"מ)"], heads
    rows = re.findall(r'<tr class="fin-(?:rowbtn|inv-none)[^"]*"[^>]*>(.*?)</tr>', html)
    cells = [[text_of(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", r)][1:] for r in rows]
    assert cells[0] == ["נובמבר 2026", "2", "6,500.50 ₪", "1,000 ₪ (1)", "5,500.50 ₪"]
    assert cells[1] == ["אוקטובר 2026", "1", "3,000 ₪", "-", "3,000 ₪"]
    sub = [[text_of(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", r)] for r in re.findall(r'<tr class="fin-subrow[^"]*">(.*?)</tr>', html)]
    assert sub[0][1:5] == ["70600 חשבונית זיכוי דנה לוי", "06.11.26", "", "-1,000 ₪"]
    assert 'data-scmonth="2026-11" tabindex="0" aria-expanded="true"' in html
    # the companies' tab keeps its own, before VAT
    assert fig(b2b_html(body), "חשבוניות שהופקו החודש") == "12,500.50 ₪ (2 חשבוניות)"


def test_a_reader_of_student_charge_alone_gets_the_students_view_and_never_the_companies():
    body = served(DOCS + STUDENT_DOCS, b2b=False)
    assert body["view"]["b2b"] is None and body["view"]["books_unclear"] is None
    html = b2c_html(body, view="invoices")
    assert "חשבוניות לפי חודש</h2>" in html and "שלא ברור אם הם של סטודנט/ית או של חברה" not in unescape(html)


@pytest.mark.skipif(PW_ROOT is None, reason="node with playwright is not installed")
def test_in_a_browser_the_students_view_fits_monday_and_a_month_opens(serve):  # noqa: F811
    base, _log = serve(served(DOCS + STUDENT_DOCS)["view"])
    got = qa_visit(r"""
  await page.click('[data-fintab="b2c"]');
  await page.click('[data-scview="invoices"]');
  await page.waitForSelector(".fin-inv-t");
  await page.click('[data-scmonth="2026-11"]');
  await page.waitForSelector("tr.fin-subrow");
  out.steps[at] = await page.evaluate(() => {
    const t = document.querySelector(".fin-inv-t"), tw = t.closest(".fin-tw");
    return { fits: t.getBoundingClientRect().width <= tw.getBoundingClientRect().width && tw.scrollWidth <= tw.clientWidth,
      sub: document.querySelectorAll(".fin-inv-t tr.fin-subrow").length,
      figures: [...document.querySelectorAll(".fin-figs dt")].map((x) => x.textContent) };
  });
""", base, fake_sdk({}), sizes=((1280, 748), (1400, 748)))
    assert got["errors"] == [], got["errors"]
    for size in ("1280x748", "1400x748"):
        s = got["steps"][size]
        # November's three documents and its line of the unclear card (a member of both boards)
        assert s["fits"] and s["sub"] == 4 and "חשבוניות שהופקו החודש" in s["figures"], (size, s)
