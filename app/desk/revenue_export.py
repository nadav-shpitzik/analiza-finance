"""The month's revenue report as an Excel file ("דוח הכנסות", 08.12; slice 1 of the docs repo's spec
docs/design/finance-desk-summary-tab-spec.md §12.4): Chava's own file of November 2026 ("סיווג הכנסות במנדיי 11.26"), its
layout kept - a summary sheet, then the month's documents in three sheets, one per kind - with the desk's numbers: the
summary's revenue report as the page shows it (app/desk/revenue.py), never computed here. The desk's file conventions
(app/desk/export.py, reused, never forked): right to left, a list's header bold on its fill, frozen, with a filter on it
and a total under it that follows the filter, dates as dates, amounts as numbers, every text as text (`_text`), and
"פרטים" saying what the file is - last here, after her four sheets.

THE SHEETS:
1. "הכנסות <month>": her summary, its parts in her order and her words - her first part, the profit and loss by account
   (slice 2, 09.12, ADR-0206; app/desk/revenue_pl.py: the ledger's revenue accounts, a total under a code of several, the
   month's total, the documents' total before VAT and "הפרש מול המסמכים"; a month not read says so in its sentence, never
   a zero); the split by customer type before VAT with each part's share, "לא ברור של מי" a line of its own; the students
   with VAT, three lines and the net; the business customers before VAT, a line each with its share of the side; the
   credits' share of the students' income - and after hers, the desk's own: the credits by what they are. Her salary lines
   are not here: the salary codes are kept only merged (ADR-0187). Every number is the report's own value, never a
   formula: the file says what the screen says.
2-4. "חשבוניות מס קבלה", "חשבוניות מס", "זיכויים": the month's documents of each line of the report (revenue.LINES), her six
   columns in her order, then the amount before VAT, the company (the Accounts that name a company's card), on a credit
   its type, its mark and why, and a note (why a card's side is not clear, a document the books did not find, a missing
   total).
5. "פרטים": what the file is, of which copy of the books and which reading of monday, and what each part means (the
   summary legend's own sentences, revenue.SPLIT_ABOUT and the rest).
No ID number: the copy holds none (a key of six digits or more is masked there, and its cell is empty here).
"""
from __future__ import annotations

import io
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from . import revenue as rv
from . import revenue_pl as rpl
from .export import (BOOKS_OTHER_SAID, HEADER_FILL, INFO_TITLE, INFO_WIDTHS, MONEY_FMT, TOTAL_UNDER, _cell, _described,
                     _list_sheet, _pairs_sheet, _sheet_base, _text, file_part)
from .view import LOCAL_TZ, day

# the summary sheet: its name (hers, "הכנסות נובמבר 2026"), its four columns' widths, and how a cell of each kind is shown
SUMMARY_SHEET = "הכנסות %s"
REPORT_WORD = "דוח הכנסות"   # her title, "דוח הכנסות - נובמבר 2026", and the page's export button names the file so
REPORT_WIDTHS = (46, 10, 17, 12)
FORMATS = {"int": "0", "money": MONEY_FMT, "pct": "0.0%"}
# her three sheets of documents, by the line of the report each holds, in her order and with her names
DOC_SHEETS = (("invoice_receipts", "חשבוניות מס קבלה"), ("invoices", "חשבוניות מס"), ("credits", "זיכויים"))
COMPANY_WORD = "חברה"
NOTE_WORD = "הערה"
FILE_SAID = "דוח ההכנסות של %s מתוך \"פיננסים\": מחשבשבת, לפי תאריך המסמך"
SOURCE_LINE = "מחשבשבת, לפי תאריך המסמך. מה כל חלק אומר, וממה הוא בנוי: בגיליון \"%s\"." % INFO_TITLE
# with her part א (slice 2): its lines are the ledger's, by the row's date, and every other part the documents' (the review
# of 09.12: the file's head said "by the document's date" over a part that is not)
FILE_PL_SAID = ("דוח ההכנסות של %s מתוך \"פיננסים\": \"%s\" מהכרטסת של חשבשבת, לפי תאריך השורה, וכל השאר מהמסמכים "
                "בחשבשבת, לפי תאריך המסמך")
SOURCE_PL_LINE = ("מחשבשבת: \"%s\" מהכרטסת, לפי תאריך השורה, וכל השאר מהמסמכים, לפי תאריך המסמך. מה כל חלק אומר, וממה הוא "
                  "בנוי: בגיליון \"%s\"." % ("%s", INFO_TITLE))
NOT_HERE_SAID = ("עלות השכר, שבדוח של חווה, לא בקובץ הזה: היא לא במסמכים, ושורות השכר בכרטסת לא נקראות לפי חשבון. "
                 "סכום המסמכים יכול להיות שונה מרווח והפסד בחשבשבת, למשל בגלל פקודות יומן, וההפרש בשורה משלו.")
PL_READ_AT = "ההכנסות לפי חשבון נקראו מחשבשבת"
# her sheets of documents hold every customer type; the key and the name are the books' (the review of 08.12)
SHEETS_SAID = ("בכל גיליון מסמכים יש את כל סוגי הלקוחות, והסינון לפי \"%s\" נותן את השורה של כל אחד בגיליון הסיכום. "
               "\"%s\" הוא השם בחשבשבת, וכרטיס שנמצא לפי החיובים של חברה מוצג בשם החברה. \"%s\" של שש ספרות ומעלה, כמו מספר "
               "זהות, לא נשמר בעותק נתוני חשבשבת, ולכן התא שלו ריק." % (rv.COLUMNS["type_of"], rv.COLUMNS["card"],
                                                                     rv.COLUMNS["key"]))
OTHER_READING_SAID = ("הקובץ נבנה מקריאה של %s, והמסך הציג קריאה של %s: ייתכן שסימוני הזיכויים בקובץ שונים מהמסך.")


def _t(v: Any, style: str = "") -> list:
    return [v, "text", style]


def _n(v: Any, style: str = "") -> list | None:
    return None if v is None else [v, "int", style]


def _m(v: Any, style: str = "") -> list | None:
    return None if v is None else [v, "money", style]


def _p(v: Any, style: str = "") -> list | None:
    """A share, a percent to one decimal (revenue.share), as the file holds a percent: its fraction, shown "0.0%"."""
    return None if v is None else [Decimal(v) / 100, "pct", style]


def pl_said(rev: dict, m: dict) -> str:
    """Why the month shows no profit and loss (revenue_pl.py rules 1-2), in the part's own sentence; "" when it is read."""
    pl = rev.get("pl") or {}
    if pl.get("state") != "set":
        return pl.get("said") or rpl.STATE_SAID["error"]
    x = m.get("pl") or {}
    return "" if x.get("state") == "read" else (x.get("said") or rpl.STATE_SAID["error"])


def pl_read(rev: dict, m: dict) -> bool:
    """Whether her part א holds the month's lines from the ledger (read, by its codes now): then the file's head says the
    part is the ledger's, by the row's date, and every other part the documents', by the document's date."""
    return bool(rev.get("pl")) and not pl_said(rev, m)


def pl_rows(rev: dict, m: dict) -> list:
    """Her part א (slice 2, 09.12): its header, then the lines as the report holds them (revenue_pl.py rule 4) - a code's
    total, the month's and the gap bold - with what the month says under them; or, when the month is not read, its sentence
    under the header. Nothing when the report carries no part (a report of before slice 2)."""
    if not rev.get("pl"):
        return []
    rows: list = [[_t(rpl.TITLE, "head"), _t(rpl.KEY_WORD, "head"), _t(rv.SUM_WORD, "head"), _t(rv.SHARE_WORD, "head")]]
    said = pl_said(rev, m)
    if said:
        return rows + [[_t(said)], []]
    x = m["pl"]
    for line in x["lines"]:
        style = "bold" if line["kind"] in ("code", "total", "gap") else ""
        rows.append([_t(line["label"], style), _t(line["key"], style) if line.get("key") else None,
                     _m(line["net"], style), _p(line["share"], style)])
    # when it was read, and a month read before it ended (revenue_pl.py rule 6), then what else the month says
    said = [x.get("read_said") or "", x.get("partial_said") or ""] + list(x.get("notes_said") or [])
    rows += [[_t(n + ".", "bold" if n == x.get("partial_said") else "")] for n in said if n]
    return rows + [[]]


def report_rows(m: dict, rev: dict | None = None) -> list:
    """The summary sheet's rows, each a list of cells: None, or [value, kind, style] - kind "text", "int", "money" or "pct";
    style "head" (a part's header, bold on the fill), "bold" (a total, the title) or "". `rev`: the report the month is of,
    for her part א (`pl_rows`)."""
    source = SOURCE_PL_LINE % rpl.TITLE if pl_read(rev or {}, m) else SOURCE_LINE
    rows: list = [[_t("%s - %s" % (REPORT_WORD, m["label"]), "bold")], [_t(source)], []]
    rows += pl_rows(rev or {}, m)
    rows.append([_t(rv.SPLIT_TITLE, "head"), _t(rv.DOCS_WORD, "head"), _t(rv.EXCL_WORD, "head"), _t(rv.SHARE_WORD, "head")])
    for x in m["split"]:
        rows.append([_t(x["label"]), _n(x["count"]), _m(x["excl"]), _p(x["share"])])
    rows += [[_t(rv.TOTAL_WORD, "bold"), _n(m["count"], "bold"), _m(m["total_excl"], "bold"), _p(m["total_share"], "bold")],
             []]
    st = m["students"]
    rows.append([_t(rv.STUDENTS_TITLE, "head"), _t(rv.DOCS_WORD, "head"), _t(rv.SUM_WORD, "head")])
    for k in rv.LINES:
        rows.append([_t(rv.LINE_WORDS[k]), _n(st[k]["count"]), _m(st[k]["incl"])])
    rows += [[_t(rv.LINE_WORDS["net"], "bold"), _n(st["net"]["count"], "bold"), _m(st["net"]["incl"], "bold")], []]
    b = m["b2b"]
    rows.append([_t(rv.B2B_TITLE, "head"), _t(rv.DOCS_WORD, "head"), _t(rv.SUM_WORD, "head"),
                 _t(rv.SHARE_B2B_WORD, "head")])
    for c in b["customers"]:
        rows.append([_t(c["name"]), _n(c["count"]), _m(c["excl"]), _p(c["share"])])
    rows += [[_t(rv.TOTAL_B2B_WORD, "bold"), _n(b["net"]["count"], "bold"), _m(b["net"]["excl"], "bold")], [],
             [_t(rv.CREDITS_SHARE_WORD), None, _p(st["credits_share"])], []]
    rows.append([_t(rv.CREDITS_TITLE, "head"), _t(rv.DOCS_WORD, "head"), _t(rv.COLUMNS["incl"], "head")])
    for k in rv.MARKS:
        x = m["credits"][k]
        rows.append([_t(rv.MARK_WORDS[k]), _n(x["count"]), _m(x["incl"] if x["count"] else None)])
    notes = list(m.get("notes_said") or [])
    if notes:
        rows.append([])
        rows += [[_t(x + ".")] for x in notes]
    return rows


def _stamp(at: Any) -> str:
    """An ISO time as the files say one: "dd/mm/YYYY HH:MM" in Israel's time; the text itself when it is not one."""
    try:
        return datetime.fromisoformat(str(at)).astimezone(LOCAL_TZ).strftime("%d/%m/%Y %H:%M")
    except (TypeError, ValueError):
        return str(at or "")


def _note(e: dict) -> str:
    """What a document's line says beside its numbers: why its card's side is not clear, that the books did not find it in
    their last check, that a total is missing - the page's words (revenue.py)."""
    out = []
    if e.get("side") == "unclear" and e.get("unclear_why"):
        out.append(e["unclear_why"])
    if e.get("missing"):
        out.append(rv.MISSING_SAID)
    if e.get("incl") is None or e.get("excl") is None:
        out.append(rv.NO_TOTAL_SAID)
    return "; ".join(out)


def doc_columns(line: str) -> list:
    """A sheet of documents: her six columns in her order (her "סכום כולל מע"מ" last of them), then the desk's own."""
    col = rv.COLUMNS
    out = [(col["number"], lambda e: e["number"], "text", 10),
           (col["date"], lambda e: day(e["date"]), "date", 11),
           (col["key"], lambda e: e["key"], "text", 11),
           (col["card"], lambda e: e["card"], "text", 36),
           (col["type_of"], lambda e: rv.CUSTOMER_TYPE.get(e["side"], ""), "text", 11),
           (col["incl"], lambda e: e["incl"], "money", 15),
           (col["excl"], lambda e: e["excl"], "money", 15),
           (COMPANY_WORD, lambda e: e["customer"] if e["side"] == "b2b" else "", "text", 30)]
    if line == "credits":
        out += [(col["doc_type"], lambda e: e["type_name"], "text", 16),
                (col["mark"], lambda e: rv.MARK_WORDS.get(e.get("mark"), ""), "text", 20),
                (col["why"], lambda e: e.get("said") or "", "text", 70)]
    return out + [(NOTE_WORD, _note, "text", 44)]


def _pairs(rev: dict, m: dict, about: dict) -> list:
    """"פרטים": [[key, value, kind]], a value's kind "int" for a count, else "text"."""
    lines: list = []
    if about.get("screen_taken_at"):
        lines.append(("לתשומת לב", OTHER_READING_SAID % (about.get("taken_at"), about.get("screen_taken_at"))))
    if about.get("books_other"):
        lines.append(("לתשומת לב", BOOKS_OTHER_SAID))
    counts = {k: sum(1 for e in m["documents"] if e["line"] == k) for k, _title in DOC_SHEETS}
    lines += [
        ("הקובץ", FILE_PL_SAID % (m["label"], rpl.TITLE) if pl_read(rev, m) else FILE_SAID % m["label"]),
        (rv.MONTH_WORD, m["label"]),
        *(about.get("books_lines") or []),
        *([(rv.TITLE, rev["said"])] if rev.get("said") else []),
        ("נקרא ממאנדיי", about.get("taken_at") or ""),
        ("הופק", datetime.now(LOCAL_TZ).strftime("%d/%m/%Y %H:%M")),
        (rv.DOCS_WORD, m["count"]),
        *[(title, counts[k]) for k, title in DOC_SHEETS],
        ("גיליונות המסמכים", SHEETS_SAID),
        ("מה בדוח", rv.ABOUT),
        *([(rpl.TITLE, rpl.ABOUT), (rpl.GAP_WORD, rpl.GAP_ABOUT)] if rev.get("pl") else []),
        *([(PL_READ_AT, _stamp((m.get("pl") or {}).get("computed_at")))]
          if pl_read(rev, m) and (m.get("pl") or {}).get("computed_at") else []),
        (rv.SPLIT_TITLE, rv.SPLIT_ABOUT),
        (rv.STUDENTS_TITLE, rv.STUDENTS_ABOUT),
        (rv.B2B_TITLE, rv.B2B_ABOUT),
        (rv.CREDITS_TITLE, rv.MARKS_ABOUT),
        ("לא בקובץ", NOT_HERE_SAID),
        *[("לתשומת לב", x + ".") for x in list(rev.get("outside_said") or []) + list(m.get("notes_said") or [])],
    ]
    return [[k, v, "int" if isinstance(v, int) else "text"] for k, v in lines]


def revenue_book(rev: dict, month: str, about: dict) -> dict:
    """The file as data: {"sheets": [the summary ({title, report, widths}), her three lists ({title, columns, rows,
    total}), "פרטים" ({title, pairs, widths})]}. `rev`: the summary's `month_report` part (summary.books_revenue)
    holding `month` in its `by_month`; `about`: the reading and the books' part, as app/desk/routes.py `_export_parts`
    says them."""
    m = rev["by_month"][month]
    sheets: list = [{"title": SUMMARY_SHEET % m["label"], "report": report_rows(m, rev), "widths": list(REPORT_WIDTHS)}]
    for line, title in DOC_SHEETS:
        cols = doc_columns(line)
        sheets.append({"title": title, "columns": _described(cols), "total": TOTAL_UNDER,
                       "rows": [[_cell(kind, fn(e)) for _h, fn, kind, _w in cols]
                                for e in m["documents"] if e["line"] == line]})
    sheets.append({"title": INFO_TITLE, "pairs": _pairs(rev, m, about), "widths": list(INFO_WIDTHS)})
    return {"sheets": sheets}


def _report_sheet(ws, sheet: dict) -> None:
    ws.title = sheet["title"]
    _sheet_base(ws)
    bold = Font(bold=True)
    for i, row in enumerate(sheet["report"], start=1):
        for c, cell in enumerate(row, start=1):
            if cell is None:
                continue
            v, kind, style = cell
            x = ws.cell(row=i, column=c)
            if kind == "text":
                _text(x, v)
            else:
                x.value = v
                x.number_format = FORMATS[kind]
            if style:
                x.font = bold
            if style == "head":
                x.fill = HEADER_FILL
    for c, width in enumerate(sheet["widths"], start=1):
        ws.column_dimensions[get_column_letter(c)].width = width


def revenue_write(b: dict) -> bytes:
    """The file of `revenue_book`'s description, with openpyxl: the summary, the three lists (export.py `_list_sheet`),
    "פרטים" (`_pairs_sheet`)."""
    wb = Workbook()
    for i, sheet in enumerate(b["sheets"]):
        ws = wb.active if i == 0 else wb.create_sheet(sheet["title"])
        if "report" in sheet:
            _report_sheet(ws, sheet)
        elif "pairs" in sheet:
            _pairs_sheet(ws, sheet)
        else:
            _list_sheet(ws, sheet)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def revenue_workbook(rev: dict, month: str, about: dict) -> bytes:
    return revenue_write(revenue_book(rev, month, about))


def revenue_file_names(label: str, month: str, today: date) -> tuple:
    """Her file's name was the month's ("סיווג הכנסות ... 11.26"); this one says the report, its month and the day."""
    return ("דוח-הכנסות_%s_%s.xlsx" % (file_part(label), today.strftime("%d.%m.%Y")),
            "finance-revenue-%s-%s.xlsx" % (month, today.isoformat()))
