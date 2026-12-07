"""FR-D3 as a mark on the page (30.11): frontend/finance.js draws what app/desk/b2b_paid.py and books.merge send - the chip
under the charge's name in every list of the companies' tab, its sentence and "לא פער" in the details, "לטיפול" and its
tile, what of "יתרה פתוחה" the books say was paid, and the marks hidden as "לא פער" under "לטיפול". Drawn from the server's
own answer (the view, the part computed on a synthetic copy, merge, visible_part, json_safe), in node and in a browser."""
from __future__ import annotations

import re
from html import unescape

import pytest

from app.desk import books as db
from app.desk import dismissals as dz
from app.desk import view as fd
from tests.desk_fixtures import b2
from tests.desk_page_view import answer
from tests.test_desk_b2b_paid import run
from tests.test_desk_books import doc
from tests.test_desk_page import NODE, drive

pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")
KEYS = {"30001": ["חברה בדויה"]}


def inv(number, total="11800", day="2026-11-03"):
    return doc(number, total=total, day=day, doc_type=1, card="30001", name="חברה בדויה")


def rcpt(number, total, names, day="2026-11-05"):
    return dict(doc(number, total=total, day=day, doc_type=31, card="30001", name="חברה בדויה"), refs_in_text=list(names))


ROWS = [b2(1, billing="6", payment="2", amount="10000", invoice="50600", due="2026-11-09"),    # "חויב, ממתין לפירעון"
        b2(2, billing="6", payment="2", amount="5000", invoice="50601", due="2026-10-01"),     # "בפיגור"
        b2(3, billing="6", payment="2", amount="7000", invoice="50602", due="2026-10-01")]     # overdue, not paid
DOCS = [inv(50600), rcpt(80600, "11800", ["50600"]), inv(50601, total="5900"), rcpt(80601, "5900", ["50601"]),
        inv(50602, total="8260")]


def served(live=(), b2c=True, b2b=True) -> dict:
    part, view, _r = run([], DOCS, ROWS, keys=KEYS)
    part = dict(part, state="ok", reasons=[], as_of="2026-11-09T08:00:00+00:00", key="k-1")
    if live:
        part = dz.hide(part, live)
    return answer(fd.json_safe(fd.visible_part(db.merge(view, part), b2c, b2b)))


def html_of(body, **b2_state) -> str:
    got = drive(body, [{"show": {"tab": "b2b", "query": "", "b2": dict({"state": "tasks", "view": "list", "customer": "",
                                                                         "open": {}}, **b2_state)}}])
    return got["steps"][0]["html"]


def text_of(html: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html)).replace("‎", "").replace("‏", "")).strip()


def row_html(html: str, item_id: str) -> str:
    start = html.index('data-row="b2:%s"' % item_id) if 'data-row="b2:%s"' % item_id in html else html.index('data-row="%s"' % item_id)
    return html[html.rindex("<tr", 0, start):html.index("</tr>", start)]


def test_the_chip_is_under_the_charges_name_in_every_list_and_only_on_a_marked_row():
    body = served()
    for st in ("tasks", "open", "overdue", ""):
        html = html_of(body, state=st)
        for item_id, marked in (("1", st in ("tasks", "open", "")), ("2", st in ("tasks", "overdue", "")),
                                ("3", False)):
            if 'data-row="%s"' % item_id not in html and 'data-row="b2:%s"' % item_id not in html:
                continue
            got = row_html(html, item_id)
            assert ('<span class="fin-chip bad"' in got and "חשבשבת: שולם" in got) == marked, (st, item_id)


def test_tasks_hold_a_marked_charge_from_the_era_and_its_tile_counts_it():
    html = html_of(served())
    assert 'data-row="1"' in html or 'data-row="b2:1"' in html      # "חויב, ממתין לפירעון", in "לטיפול" by its mark
    tile = re.search(r'data-b2state="tasks"[^>]*>(.*?)</button>', html, re.S).group(1)
    # the overdue two are tasks by their state; the open one by its mark: 3
    assert re.search(r">\s*3\s*<", tile), tile


def test_beside_the_open_balance_what_of_it_the_books_say_was_paid():
    html = html_of(served())
    head = "<dt>יתרה פתוחה</dt><dd>"
    fig = text_of(html[html.index(head) + len(head):].split("</dd>")[0])
    # since 07.12 the open balance holds the partly paid too, and says nothing of them unless one has no paid amount typed
    assert fig == "22,000 ₪ מזה 15,000 ₪ שולמו לפי חשבשבת (2 חיובים)", fig


def test_the_details_say_which_document_paid_it_and_offer_not_a_gap():
    html = html_of(served(), state="open", open={"1": True})
    page = text_of(html)
    assert ("לפי חשבשבת החיוב שולם: חשבונית מס 50600 על 11,800.00 ₪ כולל מע\"מ, ששולמה: קבלה 80600 מ-05.11.2026 על "
            "11,800.00 ₪. סטטוס התשלום בשורה \"לא שולם\".") in page
    assert 'data-nag="books_b2b_paid:1"' in html


def test_a_mark_hidden_as_not_a_gap_is_listed_under_tasks_and_gone_from_its_row():
    body = served()
    ev = next(m["evidence"] for r in body["view"]["b2b"]["rows"] if r["id"] == "1" for m in r["books"])
    live = [{"id": 4, "kind": "books_b2b_paid", "subject": "1", "evidence": ev, "by": 1, "at": "2026-11-30T10:00:00+00:00"}]
    html = html_of(served(live=live))
    assert 'data-nag-list="b2b_marks"' in html and "הוסתרו כלא פער (1)" in html
    if 'data-row="1"' in html:
        assert "חשבשבת: שולם" not in row_html(html, "1")
    assert "מזה 5,000 ₪ שולמו לפי חשבשבת (חיוב אחד)" in text_of(html)


def test_the_marks_words_are_the_legends():
    terms = {k for k, _t, _x in fd.LEGEND_FLAGS["b2b"]}
    assert "books_b2b_paid" in terms
    said = next(t for k, t in fd.LEGEND["b2b"] if k.startswith("יתרה פתוחה"))
    assert "\"שולמו לפי חשבשבת\"" in said


# ---- in a browser, at monday's widths -----------------------------------------------------------------------------------
from tests.test_desk_browser import PW_ROOT, fake_sdk, qa_visit, serve  # noqa: E402,F401 - `serve` is the fixture


@pytest.mark.skipif(PW_ROOT is None, reason="node with playwright is not installed")
def test_in_a_browser_the_lists_fit_monday_with_the_chip_and_not_a_gap_opens_its_confirmation(serve):  # noqa: F811
    base, _log = serve(served()["view"])
    got = qa_visit(r"""
  out.steps[at] = {};
  await page.click('[data-fintab="b2b"]');
  for (const st of ["tasks", "overdue", "open"]) {
    await page.click('[data-b2state="' + st + '"]');
    await page.waitForSelector(".fin-tw table");
    out.steps[at][st] = await page.evaluate(() => {
      const tw = document.querySelector(".fin-tw"), t = tw.querySelector("table");
      const chips = [...document.querySelectorAll("td .fin-books-chips .fin-chip.bad")];
      return { fits: t.getBoundingClientRect().width <= tw.getBoundingClientRect().width && tw.scrollWidth <= tw.clientWidth,
        chips: chips.length, lines: chips.map((c) => { const r = document.createRange(); r.selectNodeContents(c);
          const tops = [...r.getClientRects()].map((x) => x.top).sort((a, b) => a - b);
          return 1 + tops.filter((t, i) => i && t - tops[i - 1] > 8).length; }) };
    });
  }
  await page.click('[data-b2state="open"]');
  await page.click('tr[data-row="1"] td.k-amount');
  await page.waitForSelector('[data-nag="books_b2b_paid:1"]');
  await page.click('[data-nag="books_b2b_paid:1"]');
  await page.waitForSelector(".fin-pop");
  out.steps[at].confirm = await page.$eval(".fin-pop", (el) => el.innerText);
""", base, fake_sdk({}), sizes=((1280, 748), (1400, 748)))
    assert got["errors"] == [], got["errors"]
    for size in ("1280x748", "1400x748"):
        s = got["steps"][size]
        assert s["tasks"]["fits"] and s["overdue"]["fits"] and s["open"]["fits"], (size, s)
        assert (s["tasks"]["chips"], s["overdue"]["chips"], s["open"]["chips"]) == (2, 1, 1), (size, s)
        assert all(n <= 2 for st in ("tasks", "overdue", "open") for n in s[st]["lines"]), (size, s)
        assert "בחשבשבת החשבונית שולמה (50600)" in s["confirm"], s["confirm"]


def test_the_pages_tasks_are_the_servers_filter_b2b_row_for_row():
    """The page's "לטיפול" of the companies (b2Filter) and the server's (filter_b2b, which the totals and the Excel file
    use) hold the same rows: the marked charge in its own state too."""
    body = served()
    html = html_of(body)
    page_ids = re.findall(r'<tr class="fin-rowbtn[^"]*"[^>]*data-row="(?:b2:)?(\d+)"', html)
    server_ids = [r["id"] for r in fd.filter_b2b(body["view"]["b2b"], "tasks", "", "")]
    assert sorted(page_ids) == sorted(server_ids) and "1" in server_ids, (page_ids, server_ids)
