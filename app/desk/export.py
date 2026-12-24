"""The finance desk's Excel files (Analiza-Monday backlog 0301 D2; analiza-metrics backlog 0280, Nadav 10.11: "וכמובן
יכולת ייצוא לאקסל!").

Ported on 24.11 from analiza-metrics `app/finance_export.py` at `da671b2`, unchanged but for the ID number: the students'
file carries none (below).

WHAT IT IS. The students list exactly as the page filters it (`view.filter_b2c`: a state, a period, the
search box), as an .xlsx a bookkeeper opens in Excel: a right-to-left sheet, the header frozen with a filter
on it, dates as dates, amounts as numbers, references as text, and under the rows a total that follows the
filter (SUBTOTAL 109). A second sheet says what the file is: when monday was read, which filter, how many rows, and
each total again as a number, the file's as made (QA 24.11: a preview, on a phone, may show the formula empty).
The companies list (`view.filter_b2b`) and the aging by customer (`view.b2b_customers`) the same way; since 24.12 the
aging's file opens on the open invoices behind it, a row each (`customers_book`).

The conventions, and why not CSV, are in the knowledge repo:
docs/research/2026-11-10-finance-desk-bookkeeper-practice.md §4.

WHAT IT CARRIES AND LEAVES OUT. No ID number. analiza-metrics' file had a "ת.ז" column, read live from monday for the
rows it exported (Nadav 10.11: "כדאי שתהיה"); this service never reads one (NEVER_READ in app/monday/client.py; ADR-0173
§1, an ID number is never stored server side), so the column is gone and the file says so in its second sheet, at its
head (`ID_NUMBERS_NOT_IN_FILE`). The page shows a payment's ID number read in the browser as the person. Bank details
are out: they belong to the refund, in monday. Amounts are as the board holds them, including VAT; no VAT column is
computed here.

THE FILE WITH THE ID NUMBER (D4, 26.11; the owner's go that day: Chava finds a student's card in Hashavshevet by it). It is
built in the person's browser, as the person: `b2c_table` describes this very file - `book`, the description every file
here is written from (`write`) - with an empty "ת.ז" column where analiza-metrics' file had it and each row's leads, and
the page (frontend/finance.js, "ייצוא לאקסל עם ת.ז") reads the numbers from monday as the person, fills the column and
writes the file itself (frontend/xlsx.js). The server never sees a number, here as everywhere (NEVER_READ).

NAMES (round 3, 11.11, the one-name norm): a column that holds a monday column is headed by that column's monday
name, exactly; only what the desk computes keeps its own word ("שיבוץ", "מועד פירעון", "מועד אחרון להחזר", the aging
bands), the same word as on the page and in its legend. A refund row carries its two dates side by side:
"מועד אחרון להחזר" (the legal day) and "מועד העברה מתוכנן" (the transfer round).

WHAT IS WRONG WITH A ROW (QA 24.11): the column "מה לבדוק", on every row that has something and not only in "חריג",
says it in the page's chips (view.row_reasons: their words, their order, all of them where the page shows five).
"סכום החזר" is monday's own, as typed (a 6,000 refund on a 5,000 payment is 6,000: that is why its row is in "חריג");
the refund the desk counts, capped and with a full refund's amount where none was typed, is beside it under the
page's own word for it, "הוחזרו", and the totals count that one, as the page does.
"""
from __future__ import annotations

import io
import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Callable
from urllib.parse import quote

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .view import (AGE_BANDS, AGING_BANDS_GROUP, B2B_STATES, B2C_STATES, BOOKS_AS_OF_WORD, BOOKS_CANDIDATE, BOOKS_DOC_HEADS, BOOKS_SUM_WORD,
                   BOOKS_UNCLEAR_WHY, DUE_RULE,
                   FLOW_LABEL, LAST_DAY_LABEL, LOCAL_TZ, MONEY_IN, NO_TERMS, P_PART, P_REFUNDED, PAY, PLANNED_LABEL,
                   REFUND_DUE_DAYS, REFUNDED_WORD, UNNAMED_LABEL, aging_columns, aging_file_header, aging_value,
                   band_heading, day, is_refund_row, row_reasons)

MONEY_FMT = "#,##0.00"
DATE_FMT = "dd/mm/yyyy"
HEADER_FILL = PatternFill("solid", fgColor="E8ECF4")
ZERO = Decimal("0")
# The students' file's line about the ID number, at the head of its second sheet: the column analiza-metrics had is gone
ID_NUMBERS_NOT_IN_FILE = ("מספרי ת.ז אינם בקובץ: השרת של השולחן לא קורא אותם ולא שומר אותם. ת.ז של תקבול מוצגת "
                          "בפרטים שלו בשולחן, ונקראת ממאנדיי בשמך.")
# D4 (26.11): the students' file with the ID number, built in the browser (`b2c_table`): its column, where analiza-metrics'
# file had it (app/finance_export.py B2C_COLUMNS at da671b2: right after "סטודנט/ית"), and its line at the same place
ID_HEAD = "ת.ז"
ID_AFTER = "סטודנט/ית"
ID_NUMBERS_IN_FILE = ("מספרי ת.ז בקובץ נקראו ממאנדיי בשמך, בדפדפן, כשהקובץ נבנה: לכל תקבול, הראשון מהלידים שלו "
                      "שיש בו ת.ז. השרת של השולחן לא קרא אותם ולא שמר אותם, והם לא נשלחו לשום מקום.")


def _money_or_blank(v: Decimal) -> Decimal | None:
    return v if v else None


def _refund_day(field: str) -> Callable[[dict], Any]:
    """A refund's date, on a refund row only (view.is_refund_row): elsewhere it would read as a deadline."""
    return lambda r: day(r[field]) if is_refund_row(r) else None


def _counted_paid(r: dict) -> Decimal | None:
    """"סכום ששולם" where it counts: a status that brought money in, with the amount typed, and in a period's file only
    when it came in in that period (`period_in`, view.filter_b2c: a refund of the period on a payment of another). Elsewhere
    blank, so no total counts it - as a cancelled company charge is (the page shows such an amount struck through)."""
    if not r.get("period_in", True):
        return None
    return r["money_in"] if r["status_idx"] in MONEY_IN and r["paid_typed"] is not None else None


def _counted_refund(r: dict) -> Decimal | None:
    """"הוחזרו", in a period's file only when it went back in that period (`period_out`)."""
    return _money_or_blank(r["refunded"]) if r.get("period_out", True) else None


def _label(field: str) -> Callable[[dict], str]:
    """A status cell as the page writes it: its label, or "תווית בלי שם" where monday holds a value whose label has no name
    (the row's `unnamed`). QA 24.11, 2829373007: the page said so in "ערוץ תשלום", and the file's cell was empty."""
    return lambda r: UNNAMED_LABEL if field in (r.get("unnamed") or ()) else r[field]


def _terms(r: dict) -> str:
    """The company's "תנאי תשלום", or "אין תנאי תשלום" where its cell is empty, as the page writes beside it (QA 24.11: the
    ledger file of a company without terms had the column empty on every row). A charge with no company has none."""
    return r["account_terms"] or (NO_TERMS if r["account_no_terms"] else "")


def _reasons(tab: str) -> Callable[[dict], str]:
    """The row's "מה לבדוק": every chip the page would show on it, in its order, one after the other."""
    return lambda r: " · ".join(row_reasons(tab, r))


def _what_to_check(word: str, states: dict) -> tuple[str, str]:
    """The second sheet's line on "מה לבדוק" (`word`: a payment, a charge; `states`: its tab's)."""
    return ("מה לבדוק", "מה המסך מצא ב%s, באותן מילים ובאותו סדר כמו בעמודה \"מה לבדוק\" במסך, ובכל שורה שיש בה משהו, "
                        "לא רק ב\"%s\". במסך מוצגים עד חמישה, וכאן כולם." % (word, states["exception"]["label"]))


# (header, value of a row, kind, width) - in the order of her ledger card in Hashavshevet: date, reference, who, amount.
# A kind: "money" is an amount with a total under the rows; "amount" an amount without one (monday's own value, where
# the total is of what the desk counts, in a column of its own); "date", "int", "text".
B2C_COLUMNS: list[tuple[str, Callable[[dict], Any], str, int]] = [
    # monday's "תאריך תקבול", as on the page: where it was not typed, the day the row was created, and the next column
    # says so in the page's word for it ("תאריך יצירה", QA 11.11, 2.5: "תאריך" held two things under one name)
    ("תאריך תקבול", lambda r: day(r["date"]), "date", 12),
    ("מקור התאריך", lambda r: "הוקלד" if r["date_from"] == "paid" else "תאריך יצירה", "text", 13),
    ("אסמכתת חשבונית", lambda r: r["invoice"], "text", 15),
    ("סטודנט/ית", lambda r: r["name"], "text", 26),
    # no "ת.ז" here: analiza-metrics read it live for the file, and this service never reads one (ID_NUMBERS_NOT_IN_FILE);
    # the file with it is built in the browser, its column placed here by b2c_columns (D4)
    # Student Charge's "נציג מכירות", next to the name as on her board (17.11): the lead's current Owner
    ("נציג מכירות", lambda r: r.get("rep", ""), "text", 16),
    ("סכום ששולם", _counted_paid, "money", 14),
    ("ערוץ תשלום", _label("channel"), "text", 13),
    ("סוג חיוב", _label("type"), "text", 13),
    ("מחזור", lambda r: r["cohort_code"], "text", 9),
    ("שם המחזור", lambda r: r["cohort_title"], "text", 30),
    # the cohort's "Registration Flow", by the name the same field carries on the Deals board (17.11, view.FLOW_LABEL)
    (FLOW_LABEL, lambda r: r["flow"], "text", 18),
    ("שיבוץ", lambda r: B2C_STATES[r["state"]]["label"], "text", 28),
    ("מה לבדוק", _reasons("b2c"), "text", 40),
    ("סטטוס תשלום", _label("status"), "text", 13),
    ("שליחת קבלה", _label("receipt"), "text", 11),
    # monday's "סכום החזר" as typed, 0 too (QA 24.11: the file wrote the counted refund under monday's name); what the
    # desk counts of it is the next column, under the page's word for it, and the total is that one's
    ("סכום החזר", lambda r: r["refund_typed"], "amount", 13),
    (REFUNDED_WORD, _counted_refund, "money", 13),
    ("תאריך החזר", lambda r: day(r["refund_date"]), "date", 12),
    ("אופן החזר", _label("refund_method"), "text", 12),
    ("אסמכתת זיכוי", lambda r: r["credit_ref"], "text", 14),
    ("סכום לזיכוי", lambda r: _money_or_blank(r["credit_approved"]), "money", 13),
    ("תאריך בקשת ביטול", _refund_day("asked_date"), "date", 12),
    (LAST_DAY_LABEL, _refund_day("refund_last_day"), "date", 12),
    (PLANNED_LABEL, _refund_day("planned"), "date", 12),
    ("סטטוס שובר משה\"ע", lambda r: r["voucher"], "text", 22),
    ("מזהה במאנדיי", lambda r: r["id"], "text", 13),
]


# what a company still owes on a charge, under the tab's own word for it (view.py `open_money`, 07.12)
OPEN_WORD = "יתרה פתוחה (ללא מע\"מ)"
# the companies list, in the order of a ledger card: date, customer, what, amount; then the states and the collecting; and
# since 24.12 what the page says of a charge in its open details alone (finance.js b2Detail), after the columns she knows
B2B_COLUMNS: list[tuple[str, Callable[[dict], Any], str, int]] = [
    ("מועד דרישת תשלום", lambda r: day(r["demand"]), "date", 12),
    ("חברה", lambda r: r["account"], "text", 26),
    ("עסקה", lambda r: r["deal"], "text", 30),
    ("חיוב", lambda r: r["name"], "text", 30),
    ("קוד קורס", lambda r: r["course"], "text", 10),
    # a cancelled charge's amount, or one never typed, is not money: blank, so no total counts it (review 10.11)
    ("סכום לחיוב (ללא מע\"מ)", lambda r: r["amount"] if r["amount_known"] and r["state"] != "cancelled" else None, "money", 15),
    ("שיבוץ", lambda r: B2B_STATES[r["state"]]["label"], "text", 22),
    ("מה לבדוק", _reasons("b2b"), "text", 40),
    ("מצב חיוב", _label("billing"), "text", 18),
    ("סטטוס תשלום", _label("payment"), "text", 13),
    ("מועד פירעון", lambda r: day(r["due"]), "date", 12),
    # the account's own "תנאי תשלום", as monday holds it ("אחר" too); the due date counts only the four it knows
    ("תנאי תשלום", _terms, "text", 14),   # as wide as "אין תנאי תשלום", as in "לפי לקוח"
    ("ימים בפיגור", lambda r: r["days_late"], "int", 10),
    ("אסמכתת חשבונית", lambda r: r["invoice"], "text", 15),
    ("סכום ששולם (כולל מע\"מ)", lambda r: r["paid_so_far"], "money", 16),
    ("יתרה לגבייה (ללא מע\"מ)", lambda r: r["balance"], "money", 16),
    # of every charge, where "יתרה לגבייה" is a partly paid one's alone; its total is the list's on the page (open_money)
    (OPEN_WORD, lambda r: r["open_money"] or None, "money", 16),
    ("סוג רכיב", _label("component"), "text", 16),
    ("B2B2C Month", lambda r: r["month"], "text", 13),
    # the deal's: its status says whose it is, as "סטטוס ההרשמה" does; its value repeats on each of its charges, so the
    # column has no total ("amount", never "money")
    ("סטטוס העסקה", lambda r: r["deal_stage"], "text", 16),
    ("שווי עסקה", lambda r: r["deal_value"], "amount", 14),
    ("Account משלם", lambda r: r["payer"], "text", 26),
    ("מזהה במאנדיי", lambda r: r["id"], "text", 13),
]

# the open invoices behind "לפי לקוח" (24.12): the companies list's own columns, by who owes and until when, with the
# aging's band of each - so a company's rows, filtered by a band, sum to its cell under that band
OPEN_SHEET = "חשבוניות פתוחות"
_B2B_BY_HEAD = {c[0]: c for c in B2B_COLUMNS}
OPEN_COLUMNS: list[tuple[str, Callable[[dict], Any], str, int]] = [
    *[_B2B_BY_HEAD[h] for h in ("חברה", "אסמכתת חשבונית", "עסקה", "חיוב", "מועד דרישת תשלום", "מועד פירעון", "תנאי תשלום",
                                "ימים בפיגור")],
    (AGING_BANDS_GROUP, lambda r: band_heading(r["age_band"], AGE_BANDS[r["age_band"]]), "text", 18),
    *[_B2B_BY_HEAD[h] for h in ("סכום לחיוב (ללא מע\"מ)", "סכום ששולם (כולל מע\"מ)", OPEN_WORD, "מה לבדוק", "מזהה במאנדיי")]]


def customer_columns(customers: list[dict]) -> list[tuple[str, Callable[[dict], Any], str, int]]:
    """The aging by customer - the "לפי לקוח" view as a file, its columns the page's own (view.AGING_COLUMNS, QA 11.11,
    2.12): the same columns in the same order, each headed as the page heads it - a grouped one as "group: header", since
    the file has one header row (its filter sits on it). An optional column is in the file when it is on the page."""
    width = {"name": 28, "terms": 14, "tasks": 9}

    def value(key: str, kind: str) -> Callable[[dict], Any]:
        if key == "terms":   # as the page marks it: a company whose "תנאי תשלום" is empty
            return lambda c: c["terms"] or (NO_TERMS if c.get("terms_missing") else "")
        if kind == "money":  # no money is a blank cell, as the page's "-", so no total counts a zero
            return lambda c: aging_value(c, key) or None
        return lambda c: aging_value(c, key)   # a name, and a count the page shows as 0 too
    return [(aging_file_header(col), value(col["key"], col["kind"]), col["kind"], width.get(col["key"], 16))
            for col in aging_columns(customers)]


def _sheet_base(ws) -> None:
    ws.sheet_view.rightToLeft = True


def file_text(v: Any) -> str:
    """A text as every file holds it: without the characters a file may not carry (openpyxl's own list), and every line
    break a line feed - "\r\n" and a lone "\r" become "\n". openpyxl writes a carriage return as a character reference
    with lxml and raw without it (CI and, by requirements.txt, the deployment have none), and XML reads a raw one back as a
    line feed; so the file never depends on which, and the browser's writer (frontend/xlsx.js `clean`) does the same (the
    review of 26.11, then CI)."""
    text = _NONCHARACTERS.sub("", ILLEGAL_CHARACTERS_RE.sub("", "" if v is None else str(v)))
    return text.replace("\r\n", "\n").replace("\r", "\n") if "\r" in text else text


# what XML 1.0 cannot hold beyond openpyxl's list: half of a surrogate pair alone, U+FFFE and U+FFFF - with lxml the file was
# refused (500), without it written broken; the browser's writer drops them too (frontend/xlsx.js `clean`; the second
# review of 26.11)
_NONCHARACTERS = re.compile("[\ud800-\udfff\ufffe\uffff]")


def _text(cell, v: Any) -> None:
    """A text from monday is written as text, always. openpyxl reads a string that opens with "=" as a formula
    and "#N/A" as an error, and refuses control characters outright; a student name comes from a public form,
    so neither may reach the file (hostile review 10.11: a name became a live HYPERLINK formula)."""
    text = file_text(v)
    if not text:
        return
    cell.value = text
    cell.data_type = "s"
    cell.number_format = "@"   # and a reference like 00123 stays a reference


# D3 (app/desk/books.py): "לטיפול" of a tab carries its list of the books' documents with no charge on monday, as a sheet of
# its own after "פרטים" - the students', the companies' (with the line of the vouchers' card), and the unclear documents for
# a member of both charge boards only. The card's name is the books', cleaned of ID numbers before it was ever stored (spec
# §3.4); there is no ID column, and a candidate by name is said as one, never as a match.
_NUMBER_H, _TYPE_H, _DATE_H, _CARD_H = BOOKS_DOC_HEADS
_SUM_INCL, _SUM_EXCL = BOOKS_SUM_WORD + " (כולל מע\"מ)", BOOKS_SUM_WORD + " (ללא מע\"מ)"


def _candidates(e: dict) -> str:
    """A document's candidates by name: each row's name, its state and its "סטטוס תשלום", why the books propose nothing
    for it when they do not (D4, QA 26.11), and how many more."""
    out = ["%s (%s, %s%s)" % (c.get("name") or "", B2C_STATES.get(c.get("state"), {}).get("label", c.get("state") or ""),
                              c.get("status") or "ריק", "; " + c["why"] if c.get("why") else "")
           for c in e.get("candidates") or []]
    if e.get("candidates_more"):
        out.append("ועוד %d" % e["candidates_more"])
    return " · ".join(out)


_DOC_COLUMNS = [(_NUMBER_H, lambda e: e["number"], "text", 12), (_TYPE_H, lambda e: e["type_name"], "text", 16),
                (_DATE_H, lambda e: day(e["date"]), "date", 12)]
BOOKS_SHEETS = {
    "b2c": ("מסמכים בלי חיוב", _DOC_COLUMNS + [(_SUM_INCL, lambda e: e["total_incl"], "money", 16),
                                             (_CARD_H, lambda e: e["card"], "text", 26),
                                             (BOOKS_CANDIDATE, _candidates, "text", 50)]),
    "b2b": ("מסמכים בלי חיוב", _DOC_COLUMNS + [(_SUM_EXCL, lambda e: e["total_excl"], "money", 16),
                                             (_SUM_INCL, lambda e: e["total_incl"], "money", 16),
                                             (_CARD_H, lambda e: e["card"], "text", 26),
                                             ("חברה", lambda e: " · ".join(e.get("accounts") or []), "text", 26)]),
    "unclear": ("לא ברור של מי", _DOC_COLUMNS + [(_SUM_EXCL, lambda e: e["total_excl"], "money", 16),
                                               (_SUM_INCL, lambda e: e["total_incl"], "money", 16),
                                               (_CARD_H, lambda e: e["card"], "text", 26),
                                               (BOOKS_UNCLEAR_WHY, lambda e: e.get("why_text") or "", "text", 50)]),
}


# what "פרטים" says when the file's part of the books is not the one the page showed (its key, D3)
BOOKS_OTHER_SAID = ("הסימונים והרשימות של חשבשבת בקובץ הם מהשוואה לספרים אחרת מזו שהמסך הציג (עותק נתוני חשבשבת או הנתונים "
                    "ממאנדיי התעדכנו בינתיים): ייתכן שהם שונים מהמסך.")


def books_sheet(kind: str, part: dict) -> tuple:
    """(title, columns, entries, lines under them) of one list of the books (the view's `books` of a tab, or its
    `books_unclear`): its title and sentence under the rows, and the companies' line of the vouchers' card."""
    title, columns = BOOKS_SHEETS[kind]
    lines = [part.get("title") or "", part.get("about") or "", part.get("vouchers_said") or ""]
    return title, columns, list(part.get("documents") or []), [x for x in lines if x]


def books_lines(books: Any, local: Callable[[Any], str]) -> list:
    """The line of "פרטים" that says which copy of the books the file's marks and lists are of: "נכון ל-" its time, and
    why it is not newer; or why there is none. `local` writes a time as the file writes the reading's."""
    if not isinstance(books, dict) or not books.get("state"):
        return []
    try:
        at = local(datetime.fromisoformat(books["as_of"])) if books.get("as_of") else ""
    except (TypeError, ValueError):
        at = ""
    text = ("נכון ל-%s" % at if at else "") + ((". " if at else "") + books["said"] if books.get("said") else "")
    return [(BOOKS_AS_OF_WORD, text)] if text else []


def b2c_workbook(rows: list[dict], about: dict[str, Any], sheets: list | None = None) -> bytes:
    """rows: the filtered student payments (view.filter_b2c). about: the filter and the reading, for sheet 2, whose head
    says that the file carries no ID number. sheets: the books' lists of "לטיפול" (D3, `books_sheet`)."""
    return write(b2c_book(rows, about, sheets))


def b2c_columns(with_id: bool = False) -> list:
    """The students' file's columns; with the ID number (D4), its column where analiza-metrics' file had it: right after
    the student's name (ID_AFTER), as text, 12 wide. Its cells are empty here: the page fills them, as the person."""
    if not with_id:
        return B2C_COLUMNS
    at = [c[0] for c in B2C_COLUMNS].index(ID_AFTER) + 1
    return B2C_COLUMNS[:at] + [(ID_HEAD, lambda r: None, "text", 12)] + B2C_COLUMNS[at:]


def b2c_table(rows: list[dict], about: dict[str, Any], sheets: list | None = None) -> dict:
    """D4 (26.11): the students' file with the ID number, as data for the page to write in the person's browser
    (frontend/finance.js "ייצוא לאקסל עם ת.ז", frontend/xlsx.js) - `b2c_book` of the same rows, so it is the file
    b2c_workbook writes but for one column and one line: "ת.ז" after the name, every cell of it empty (`id_column`, its
    index), and "פרטים"'s line about it (ID_NUMBERS_IN_FILE). Each row's item id and its leads, in monday's order (`keys`),
    are what the page reads the number by. No ID number is here, nor anywhere on the server (NEVER_READ)."""
    out = b2c_book(rows, about, sheets, with_id=True)
    main = out["sheets"][0]
    main["id_column"] = [c["head"] for c in main["columns"]].index(ID_HEAD)
    main["keys"] = [{"id": str(r["id"]), "lead_ids": [str(x) for x in r.get("lead_ids") or []]} for r in rows]
    return out


# a period's file (view.filter_b2c marks its rows): which date each amount is counted by, and why a cell may be empty
PERIOD_SAID = ("בתקופה שנבחרה", "סכום ששולם לפי תאריך תקבול, ו%s לפי תאריך החזר. תקבול שהתקבל בתקופה אחרת "
                                "או הוחזר בתקופה אחרת נמצא בקובץ, והסכום של התקופה האחרת ריק בו ולא נספר."
               % REFUNDED_WORD)


def b2c_book(rows: list[dict], about: dict[str, Any], sheets: list | None = None, with_id: bool = False) -> dict:
    """The students' file as data (`book`): its rows, "פרטים" and the books' lists; `with_id` its "ת.ז" column, empty."""
    return book("תקבולים", b2c_columns(with_id), rows, about, "תקבולי סטודנטים מתוך \"פיננסים\"",
                     ([PERIOD_SAID] if any("period_in" in r for r in rows) else []) +
                     [("הסכומים", "כפי שהם בלוח Student Charge, כולל מע\"מ"),
                      ("תאריך תקבול", "כפי שהוקלד בלוח; כשלא הוקלד, היום שבו נוצרה השורה במאנדיי, ואז במקור "
                                      "התאריך כתוב \"תאריך יצירה\""),
                      ("שיבוץ", "הרשימה שהמסך שם בה את התקבול, כמו במסך ובמקרא שלו"),
                      ("נציג מכירות", "בעל הליד מקור כפי שהוא היום, כמו בלוח: מי שמטפל בליד עכשיו, לא בהכרח מי "
                                      "שמכר"),
                      ("סכום ששולם", "בתקבולים שנכנס בהם כסף בלבד; בסטטוס תשלום \"לא שולם\", \"יש בעיה\" או "
                                     "\"מלגת אנליזה\" התא ריק ולא נספר"),
                      ("סכום החזר", "כפי שהוא במאנדיי: גם 0, וגם כשהוא גדול מסכום ששולם או בסטטוס תשלום שלא אומר "
                                    "שהוחזר. אין לו סה\"כ: את ההחזר שהמסך סופר סוכמת העמודה \"%s\"" % REFUNDED_WORD),
                      (REFUNDED_WORD, "ההחזר כפי שהמסך סופר אותו ב\"%s\": רק בסטטוס תשלום \"%s\" או \"%s\"; ב\"%s\" "
                                      "בלי סכום החזר או עם 0, כל סכום ששולם; ולעולם לא יותר מסכום ששולם. ממנה סה\"כ "
                                      "ההחזרים, כמו במסך"
                       % (REFUNDED_WORD, PAY[P_REFUNDED], PAY[P_PART], PAY[P_REFUNDED])),
                      _what_to_check("תקבול", B2C_STATES),
                      (LAST_DAY_LABEL, "תאריך בקשת ביטול בהרשמה ועוד %d יום, בשורות של החזר בלבד, ליד %s"
                       % (REFUND_DUE_DAYS, PLANNED_LABEL))],
                     head_lines=[(ID_HEAD, ID_NUMBERS_IN_FILE if with_id else ID_NUMBERS_NOT_IN_FILE)], sheets=sheets)


# what "יתרה פתוחה" holds, charge by charge: in the companies' file and under the open invoices' sheet
OPEN_SAID = ("בחיוב שחויב ולא שולם: כל סכום לחיוב (ללא מע\"מ). בחיוב ששולם חלקית: היתרה לגבייה שלו, או כל סכום לחיוב "
             "(ללא מע\"מ) כשסכום ששולם (כולל מע\"מ) לא הוקלד")


def b2b_workbook(rows: list[dict], about: dict[str, Any], sheets: list | None = None) -> bytes:
    """rows: the filtered company charges (view.filter_b2b). Partly paid charges whose paid amount is not typed have no
    balance, and the page gives "סכום ששולם (כולל מע\"מ)" and "יתרה לגבייה" no total while one is in its list ("חסר ב-N",
    view.list_totals): the file's totals of the two are without them, and its second sheet says so beside them. sheets:
    the books' lists of "לטיפול" (D3, `books_sheet`)."""
    # every row the file shows: a partly paid charge with no paid amount, in "חריג, לבדיקה" too (the hostile review of 07.12)
    unknown = sum(1 for r in rows if r["bucket"] == "partial" and r["paid_so_far"] is None)
    which = ("חיוב אחד", "בלעדיו") if unknown == 1 else ("%d חיובים" % unknown, "בלעדיהם")
    return _workbook("חיובים", B2B_COLUMNS, rows, about, "חיובי לקוחות עסקיים מתוך \"פיננסים\"",
                     ([("לתשומת לב", "%s ב\"%s\" בלי סכום ששולם (כולל מע\"מ), ולכן בלי יתרה לגבייה: בקובץ, הסה\"כ של סכום "
                                   "ששולם (כולל מע\"מ) ושל יתרה לגבייה (ללא מע\"מ) הוא %s, ובמסך אין לשתי העמודות סה\"כ"
                        % (which[0], B2B_STATES["partial"]["label"], which[1]))] if unknown else []) +
                     [("הסכומים", "סכום לחיוב (ללא מע\"מ), כמו בלוח B2B Charge; סכום ששולם (כולל מע\"מ); יתרה "
                                  "לגבייה (ללא מע\"מ): סכום לחיוב (ללא מע\"מ) פחות סכום ששולם (כולל מע\"מ) חלקי 1.18, "
                                  "כמו העמודה \"יתרה לתשלום (ללא מע\"מ)\" בלוח"),
                      (OPEN_WORD, OPEN_SAID + ". תא ריק: אין יתרה פתוחה, או שהמסך לא מכיר את סטטוס התשלום ולא סופר את החיוב"),
                      ("שווי עסקה", "של העסקה כולה, ולכן הוא חוזר בכל חיוב שלה ואין לו סה\"כ"),
                      ("מועד פירעון", DUE_RULE), _what_to_check("חיוב", B2B_STATES)], sheets=sheets)


# The second sheet's totals (QA 24.11): the row under the list is a SUBTOTAL formula, which follows Excel's filter and which
# Excel computes on opening the file; a preview (a phone, Quick Look) may show it empty. So each total is also written as a
# number, summed from the very cells the formula sums, under a line that says they are the file's as made.
FILE_TOTALS = ("סכומי הקובץ כפי שהופק", "סה\"כ כל עמודת סכום בכל שורות הקובץ, בלי סינון. שורת הסיכום שמתחת לשורות "
                                        "בגיליון \"%s\" היא נוסחה שמתעדכנת לפי הסינון באקסל, ותצוגה מקדימה (בטלפון, "
                                        "למשל) עשויה להציג אותה ריקה")


def total_label(head: str) -> str:
    """A column's total in the second sheet: 'סה"כ' and its header, which may say it already."""
    return head if head.startswith("סה\"כ") else "סה\"כ " + head


def _workbook(title: str, columns: list, rows: list[dict], about: dict[str, Any], what: str, totals: list,
              head_lines: list | None = None, sheets: list | None = None) -> bytes:
    """The file of `book`'s description, written by `write`."""
    return write(book(title, columns, rows, about, what, totals, head_lines, sheets))


# D4 (26.11): a file is described as data first (`book`), and then written - here with openpyxl (`write`), and for the
# students' file with the ID number in the person's browser (frontend/xlsx.js, from `b2c_table`), so the two files are one
# description, never two copies of its rules.
NUMBER_FORMATS = {"money": MONEY_FMT, "amount": MONEY_FMT, "date": DATE_FMT, "int": "0"}
# the row under a list, whose totals follow the filter; and the second sheet, its name and its two columns' widths (a
# total's name, as long as its column's header; then the text)
TOTAL_UNDER = "סה\"כ לפי הסינון"
INFO_TITLE = "פרטים"
INFO_WIDTHS = (34, 60)


def _cell(kind: str, v: Any) -> Any:
    """A cell's value as the file holds it: a text cleaned of the characters a file may not carry (openpyxl's own list;
    None when nothing is left), anything else as it is - a Decimal, a date, an int, or None."""
    if kind == "text":
        return file_text(v) or None
    return v


def _described(columns: list) -> list:
    return [{"head": head, "kind": kind, "width": width} for head, _fn, kind, width in columns]


def book(title: str, columns: list, rows: list[dict], about: dict[str, Any], what: str, totals: list,
         head_lines: list | None = None, sheets: list | None = None) -> dict:
    """A file as data: {"sheets": [the list, "פרטים", the books' lists]}. A list is {title, columns: [{head, kind, width}],
    rows: [[cell, ...]], total: the label of the row under it, or lines: the texts under it}; "פרטים" is {title, pairs:
    [[key, value, kind]], widths}, a value's kind "money" for a Decimal, "int" for a count, else "text".
    `head_lines`: lines said right under what the file is, before when it was read (the students' file: its ID number).
    `totals`: the lines after the file's own totals (FILE_TOTALS), which this sums from its cells. `sheets`: the books'
    lists (D3), each a sheet of its own after "פרטים"."""
    cells = [[_cell(kind, fn(r)) for _head, fn, kind, _width in columns] for r in rows]
    sums = {c: ZERO for c, (_head, _fn, kind, _width) in enumerate(columns) if kind == "money"}
    for row in cells:
        for c in sums:
            if row[c] is not None:
                sums[c] += row[c]
    lines = []
    if not about.get("complete", True):
        lines.append(("לתשומת לב", "הנתונים ממאנדיי חלקיים. אין להסתמך על הסכומים בקובץ. יש לרענן את \"פיננסים\" ולהפיק קובץ חדש."))
    if about.get("screen_taken_at"):   # set only when the page showed another reading
        lines.append(("לתשומת לב", "הקובץ נבנה מקריאה של %s, והמסך הציג קריאה של %s: ייתכן שהשורות שונות מהמסך."
                      % (about.get("taken_at"), about.get("screen_taken_at"))))
    if about.get("books_other"):   # D3: set only when the page showed another part of the books
        lines.append(("לתשומת לב", BOOKS_OTHER_SAID))
    lines += [
        ("הקובץ", what),
        *(head_lines or []),
        ("נקרא ממאנדיי", about.get("taken_at") or ""),
        *(about.get("books_lines") or []),
        ("הופק", datetime.now(LOCAL_TZ).strftime("%d/%m/%Y %H:%M")),
        ("רשימה", about.get("state_label") or "הכל"),
        ("סינון", about.get("period_label") or "כל התקופה"),
        ("חיפוש", file_text(about.get("q")) or "-"),
        ("שורות", len(rows)),
        (FILE_TOTALS[0], FILE_TOTALS[1] % title),
        *[(total_label(columns[c][0]), v) for c, v in sums.items()],
    ] + totals
    pairs = [[k, v, "money" if isinstance(v, Decimal) else "int" if isinstance(v, int) else "text"] for k, v in lines]
    return {"sheets": [{"title": title, "columns": _described(columns), "rows": cells, "total": TOTAL_UNDER},
                       {"title": INFO_TITLE, "pairs": pairs, "widths": list(INFO_WIDTHS)}] +
                      [{"title": t, "columns": _described(cols), "rows": [[_cell(kind, fn(e)) for _h, fn, kind, _w in cols]
                                                                           for e in entries], "lines": list(under)}
                       for t, cols, entries, under in sheets or []]}


def write(b: dict) -> bytes:
    """The file of a description (`book`), with openpyxl, its sheets in the description's order and the file opening on the
    first: every list right to left, its header bold on its fill, frozen, with a filter on it, dates as dates, amounts as
    numbers, every text as text (`_text`); under it its total that follows the filter, then its lines, whichever it has;
    "פרטים" (a sheet of `pairs`) its key in bold and its value."""
    wb = Workbook()
    for i, sheet in enumerate(b["sheets"]):
        ws = wb.active if i == 0 else wb.create_sheet(sheet["title"])
        (_pairs_sheet if "pairs" in sheet else _list_sheet)(ws, sheet)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _list_sheet(ws, sheet: dict) -> None:
    ws.title = sheet["title"]
    _sheet_base(ws)
    bold = Font(bold=True)
    columns, rows = sheet["columns"], sheet["rows"]
    for c, col in enumerate(columns, start=1):
        cell = ws.cell(row=1, column=c, value=col["head"])
        cell.font, cell.fill = bold, HEADER_FILL
        cell.alignment = Alignment(horizontal="right", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(c)].width = col["width"]
    for i, row in enumerate(rows, start=2):
        for c, (col, v) in enumerate(zip(columns, row), start=1):
            cell = ws.cell(row=i, column=c)
            if col["kind"] == "text":
                _text(cell, v)
                continue
            cell.value = v
            cell.number_format = NUMBER_FORMATS[col["kind"]]
    last = len(rows) + 1
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = "A1:%s%d" % (get_column_letter(len(columns)), max(last, 1))
    under = last + 2
    if sheet.get("total"):
        # the total, one row below the data and outside the filter, follows whatever the filter hides
        ws.cell(row=under, column=2, value=sheet["total"]).font = bold
        for c, col in enumerate(columns, start=1):
            if col["kind"] == "money" and rows:
                letter = get_column_letter(c)
                cell = ws.cell(row=under, column=c, value="=SUBTOTAL(109,%s2:%s%d)" % (letter, letter, last))
                cell.number_format, cell.font = MONEY_FMT, bold
        under += 1   # a list's lines start under its total, as the browser's writer puts them (frontend/xlsx.js)
    for k, text in enumerate(sheet.get("lines") or [], start=under):
        _text(ws.cell(row=k, column=1), text)


def _pairs_sheet(ws, sheet: dict) -> None:
    _sheet_base(ws)
    bold = Font(bold=True)
    for i, (k, v, kind) in enumerate(sheet["pairs"], start=1):
        ws.cell(row=i, column=1, value=k).font = bold
        cell = ws.cell(row=i, column=2)
        if kind == "text":
            _text(cell, v)
            continue
        cell.value = v
        if kind == "money":
            cell.number_format = MONEY_FMT
    for c, width in enumerate(sheet["widths"], start=1):
        ws.column_dimensions[get_column_letter(c)].width = width


def download_headers(name: str, ascii_name: str) -> dict[str, str]:
    """RFC 6266: a plain ASCII name for old clients, and the Hebrew one in filename* for everyone else - UTF-8, no
    language, every byte outside RFC 8187's attr-char percent-encoded (`safe=""`: quote() leaves "/" as it is by default).
    QA 24.11 saw a name end "24.11.2026.xlsx" without its Hebrew letters: that date is the Hebrew name's alone (the ASCII
    one says 2026-11-24), so the downloader had read filename* and dropped the letters itself."""
    return {"Content-Disposition": "attachment; filename=\"%s\"; filename*=UTF-8''%s" % (ascii_name, quote(name, safe="")),
            "Cache-Control": "no-store"}


def opening_on_detail(b: dict) -> dict:
    """A description (`book`) of a list whose first extra sheet is the rows behind it, in the order it is opened in: that
    sheet first, with a total under it that follows the filter, then the list, "פרטים" and the rest. "שורות" in "פרטים"
    counts the list's rows, and the file opens on another sheet, so it says which one it is of."""
    listed, info, detail, *rest = b["sheets"]
    info = dict(info, pairs=[[k, "%d בגיליון \"%s\"" % (v, listed["title"]), "text"] if k == "שורות" else [k, v, kind]
                             for k, v, kind in info["pairs"]])
    return {"sheets": [dict(detail, total=TOTAL_UNDER), listed, info, *rest]}


CUSTOMERS_SHEET = "לפי לקוח"
# under the open invoices' sheet: which charges it holds, what their money is, and how it ties to the companies' sheet
OPEN_SHEET_SAID = [
    "שורה לכל חיוב שיש לו יתרה פתוחה, לפי סדר החברות בגיליון \"%s\". חברה בלי יתרה פתוחה מופיעה רק שם." % CUSTOMERS_SHEET,
    "%s: %s." % (OPEN_WORD, OPEN_SAID),
    "היתרות הפתוחות של כל חברה, בסך הכול ולפי מועד פירעון, שוות לשורה שלה בגיליון \"%s\"." % CUSTOMERS_SHEET]


def customers_book(rows: list[dict], charges: list[dict], about: dict[str, Any]) -> dict:
    """The aging by customer as data. rows: the companies the page shows (view.b2b_customers, filtered), oldest arrears
    first; charges: their open charges (view.open_charges). The file opens on the charges (24.12: it held the companies'
    lines alone, so what a debt is made of was exported a company at a time), then the companies as on the page."""
    return opening_on_detail(book(
        CUSTOMERS_SHEET, customer_columns(rows), rows, about, "לפי לקוח: כל חברה עם חיוב פתוח, מתוך \"פיננסים\"",
        [("הסכומים", "לחיוב החודש, סה\"כ יתרה פתוחה והעמודות שתחת \"לפי מועד פירעון\": סכום לחיוב (ללא "
                     "מע\"מ), כמו בלוח B2B Charge. בחיוב ששולם חלקית: היתרה לגבייה שלו, ללא מע\"מ, כמו "
                     "העמודה \"יתרה לתשלום (ללא מע\"מ)\" בלוח, או כל סכום לחיוב (ללא מע\"מ) שלו כשסכום "
                     "ששולם (כולל מע\"מ) לא הוקלד"),
         ("לפי מועד פירעון", "היתרה הפתוחה לפי הימים שעברו ממועד הפירעון; סכום העמודות הוא סה\"כ "
                             "יתרה פתוחה"),
         ("מועד פירעון", DUE_RULE),
         ("מי ברשימה", "רק חברות עם חיוב לחודש הנוכחי, יתרה פתוחה, חיוב ששולם חלקית או חיוב ב\"חריג, לבדיקה\""),
         ("סדר", "מהפיגור הוותיק ביותר, כמו במסך"),
         ("העמודות", "כמו במסך, באותו סדר ובאותם שמות; עמודה שתחת כותרת במסך כתובה כאן אחרי שם "
                     "הכותרת ונקודתיים"),
         (OPEN_SHEET, "%d בגיליון \"%s\"" % (len(charges), OPEN_SHEET))],
        sheets=[(OPEN_SHEET, OPEN_COLUMNS, charges, OPEN_SHEET_SAID)]))


def customers_workbook(rows: list[dict], charges: list[dict], about: dict[str, Any]) -> bytes:
    """The Excel file of `customers_book`."""
    return write(customers_book(rows, charges, about))


# The files' names (QA 11.11, 2.12: every students' file was "תקבולים-סטודנטים_הכל_<date>", whatever its list, so a few
# exports came back as (1), (2), and only the second sheet said which list each one held): each names its list as the page
# does - "לטיפול", a state's label, "הכל" - and its period, or its company when one is chosen. The aging file is named by
# the view's own name, "לפי לקוח" (the page has no "גיול"). The ASCII name, for old clients, says the same in keys.
def file_part(text: str) -> str:
    """A part of a file name, safe on every system: "שולם, קבלה לטיפול" is "שולם-שליחת-קבלה-טרם", a company
    "מרכז רפואי העמק/כללית" is "מרכז-רפואי-העמק-כללית", and a quote mark is dropped ('צה"ל' is "צהל")."""
    text = re.sub(r"[\"'\u05f3\u05f4\x00-\x1f\x7f]", "", text or "")
    text = re.sub(r"[\\/:*?<>|,.\s]+", "-", text)
    return re.sub(r"-{2,}", "-", text).strip("-")[:60] or "-"


def b2c_file_names(list_label: str, state: str, period_label: str, period: str, today: date) -> tuple[str, str]:
    return ("תקבולים-סטודנטים_%s_%s_%s.xlsx" % (file_part(list_label), file_part(period_label), today.strftime("%d.%m.%Y")),
            "finance-students-%s-%s-%s.xlsx" % (state or "all", period.replace("+", "_") or "all", today.isoformat()))


def b2b_file_names(list_label: str, state: str, customer_name: str, customer: str, today: date) -> tuple[str, str]:
    # a company the reading no longer holds is named by its id rather than by nothing
    return ("חיובים-לקוחות-עסקיים_%s%s_%s.xlsx" % (file_part(list_label), ("_" + file_part(customer_name or customer)) if customer else "",
                                                 today.strftime("%d.%m.%Y")),
            "finance-companies-%s%s-%s.xlsx" % (state or "all", ("-" + customer) if customer else "", today.isoformat()))


def customers_file_names(today: date) -> tuple[str, str]:
    return ("לפי-לקוח_%s.xlsx" % today.strftime("%d.%m.%Y"), "finance-by-customer-%s.xlsx" % today.isoformat())
