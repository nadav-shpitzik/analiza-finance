"""QA 16.12: a table's header stays at the top of the view while its rows scroll under it (`thead` sticky, finance.css).
In a table whose borders collapse, Chromium paints a horizontal border where the table had it, not where the stuck header
is: the rows showed through the header's top line and through the line between its two rows (the desk check of 0351 saw
it in "חשבוניות שהופקו לפי חודש" at 90%; every table had it, at every zoom). The header's lines are drawn inside its
cells now. Here every table of every tab and view is scrolled under its stuck header with its rows painted a colour no
header holds, at four of Chromium's pixel ratios: none of that colour inside the header, and no header cell keeps a
horizontal border for Chromium to misplace."""
from __future__ import annotations

import pytest

from tests.desk_page_view import summary_view
from tests.test_desk_browser import PW_ROOT, fake_sdk, qa_visit, serve  # noqa: F401 - `serve` is the fixture

# a colour no header holds: the rows behind the header are painted with it, and a header pixel of it is a row showing.
# Their lines keep their own colour: a vertical line of a header (the aging's bands, the summary's invoices and forecast)
# is still a collapsed border, so a stuck header shows in it the body's own line of the same column, the same colour
# (only the forecast's students' line, while its vouchers are not counted, is one cell across that column: it would show
# a sliver of itself there for the instant it passes under the header)
RED = ("table[data-red] tbody td, table[data-red] tfoot td { background: rgb(255, 0, 0) !important;"
       " color: rgb(255, 0, 0) !important; }")

SCRIPT = r"""
  await page.addStyleTag({ content: "body { padding-bottom: 3000px !important; }" });   // room to scroll every table under its header
  await page.addStyleTag({ content: process.env.RED_CSS });
  const dpr = await page.evaluate(() => window.devicePixelRatio);
  const frames = () => page.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));
  const seen = [];
  async function each(where) {
    const n = await page.$$eval("#fin-root table.fin-t", (ts) => ts.length);
    for (let i = 0; i < n; i++) {
      const t = await page.evaluate((i) => {
        const el = document.querySelectorAll("#fin-root table.fin-t")[i];
        if (!el.tHead || !el.tBodies.length || !el.tBodies[0].rows.length || !el.getClientRects().length) { return null; }
        const bordered = Array.from(el.tHead.querySelectorAll("th")).filter((th) => {
          const s = getComputedStyle(th);
          return parseFloat(s.borderTopWidth) > 0 || parseFloat(s.borderBottomWidth) > 0;
        }).map((th) => th.textContent.trim());
        el.setAttribute("data-red", "1");
        const r = el.getBoundingClientRect();
        return { cls: el.className, y: r.top + window.scrollY, h: r.height, hh: el.tHead.getBoundingClientRect().height, bordered };
      }, i);
      if (!t) { continue; }
      for (const k of [11, 37]) {
        if (t.hh + k + 24 > t.h) { continue; }   // a table too short to hold a row under its stuck header
        await page.evaluate((v) => window.scrollTo(0, v), t.y + t.hh + k);
        await frames();
        const box = await page.evaluate((i) => {
          const r = document.querySelectorAll("#fin-root table.fin-t")[i].tHead.getBoundingClientRect();
          return { x: r.x, y: r.y, w: r.width, h: r.height };
        }, i);
        if (Math.abs(box.y) > 0.5) { seen.push({ where, cls: t.cls, k, stuck: false }); continue; }
        const png = await page.screenshot({ clip: { x: box.x, y: 0, width: box.w, height: box.h } });
        // the header's last device row is its edge: at a fractional ratio the stuck header is laid on whole device pixels,
        // so that row may be the row under it
        const rows = Math.floor(box.h * dpr) - 1;
        const red = await page.evaluate(async ([b64, rows]) => {
          const img = new Image();
          img.src = "data:image/png;base64," + b64;
          await img.decode();
          const c = document.createElement("canvas");
          c.width = img.width; c.height = img.height;
          const g = c.getContext("2d");
          g.drawImage(img, 0, 0);
          const d = g.getImageData(0, 0, c.width, c.height).data;
          const out = [];
          for (let y = 0; y < Math.min(rows, c.height); y++) {
            let n = 0;
            for (let x = 0; x < c.width; x++) {
              const o = (y * c.width + x) * 4;
              if (d[o] > 200 && d[o + 1] < 90 && d[o + 2] < 90) { n++; }
            }
            if (n) { out.push([y, n]); }
          }
          return out;
        }, [png.toString("base64"), rows]);
        seen.push({ where, cls: t.cls, k, stuck: true, rows, red, bordered: t.bordered });
      }
      await page.evaluate((i) => document.querySelectorAll("#fin-root table.fin-t")[i].removeAttribute("data-red"), i);
    }
  }
  async function views(attr, list) {
    for (const v of list) {
      if (!(await page.$("[" + attr + '="' + v + '"]'))) { continue; }
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.click("[" + attr + '="' + v + '"]');
      await frames();
      await each(v);
    }
  }
  await views("data-scview", ["list", "cohorts", "invoices"]);
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.click('[data-fintab="b2b"]');
  await page.waitForSelector('.fin-tab.on[data-fintab="b2b"]');
  await views("data-b2view", ["list", "customers", "invoices"]);
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.click('[data-fintab="summary"]');
  await page.waitForSelector('.fin-tab.on[data-fintab="summary"]');
  await views("data-sum-sub", ["accounting", "cash"]);   // its two sub-tabs (16.12)
  out.steps[at] = { dpr, seen };
"""


@pytest.mark.skipif(PW_ROOT is None, reason="node with playwright is not installed")
@pytest.mark.parametrize("scale", [1, 1.125, 1.5, 2])
def test_qa_1612_no_row_shows_through_a_stuck_header_on_any_table_at_any_zoom(serve, scale, monkeypatch):  # noqa: F811
    monkeypatch.setenv("RED_CSS", RED)
    base, _log = serve(summary_view())
    got = qa_visit(SCRIPT, base, fake_sdk({}), sizes=((1354, 748),), scale=scale)
    assert got["errors"] == [], got["errors"]
    st = got["steps"]["1354x748"]
    assert st["dpr"] == scale, st["dpr"]
    stuck = [s for s in st["seen"] if s["stuck"]]
    # not vacuous: each kind of header was stuck with rows under it - one row (the lists, the billing forecast), two rows
    # (the aging, the summary's invoices and forecast), on each of the summary's sub-tabs
    tables = {(s["where"], s["cls"]) for s in stuck}
    for want in [("list", "fin-t"), ("customers", "fin-t fin-aging-t"), ("accounting", "fin-t fin-sum-t fin-sum-issued"),
                 ("accounting", "fin-t fin-sum-t fin-sum-bill"), ("accounting", "fin-t fin-sum-t fin-sum-months"),
                 ("cash", "fin-t fin-sum-t fin-sum-fc"), ("cash", "fin-t fin-sum-t fin-sum-months")]:
        assert want in tables, (want, sorted(tables))
    assert len(stuck) >= 12, len(stuck)
    for s in stuck:
        assert s["rows"] > 20 and s["red"] == [], s
        assert s["bordered"] == [], s
