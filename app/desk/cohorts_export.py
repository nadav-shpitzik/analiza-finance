"""The students by cohort as an Excel file (D4, Analiza-Monday backlog 0313): the view "לפי מחזור" exactly as the page
filters it (app/desk/cohorts.py `filter_cohorts`, the search box), in the desk's file conventions - app/desk/export.py's
own workbook, reused, never forked: right to left, the header frozen with a filter on it, amounts as numbers, every text
as text, a total under the rows that follows the filter, and "פרטים" saying what the file is.

THE SHEETS (24.12, Chava: "אני רוצה לראות את הנתונים בעמודות"; until then the file opened on the cohorts and the students
were its third sheet, each balance repeated in a column of its part, and she did not find them):
1. "סטודנטים", which the file opens on: a row per student in each cohort - who, the cohort, what they should pay ("צפי
   תשלום", her "שווי העסקה"), what they paid and their balance; then their two statuses, and a note (`_note`: waived or
   out and why, and the page's chips). The page's words, not hers, so one thing has one name. The balance's part is the
   voucher status, which the filter picks, so the parts are columns of the next sheet only. Each of the three money
   columns of a cohort's students sums to that cohort's line (backlog 0313: "סכומי הסטודנטים שווים לשורת המחזור") - but
   "שולם בפועל", whose line holds the money no student holds too. What a waived or an out student paid is in "שולם
   בפועל" and their expected, as on the line (the review of D4). Under it, what the sheet is, and whom it does not hold.
2. "לפי מחזור": a line per cohort, the page's columns in the page's order (`columns_for`: an optional part only when a
   cohort in the file has money in it), then what the page says beside a line: the waived and the out, what was paid over
   the price, the payments with no enrollment and those of several students (both in the line's "שולם בפועל", QA 26.11).
3. "פרטים": what the file is; its totals are the cohorts' sheet's, so they are the page's.
4. "בלי מחיר": the cohorts the view lists without money, and why.
No ID number: the reading never holds one (NEVER_READ).
"""
from __future__ import annotations

from datetime import date

from .cohorts import (BALANCE_WORD, ENROLLMENT_STATUS_WORD, EXPECTED_WORD, OUT_WORD, OVERPAID_WORD, PAID_WORD, PARTS,
                      SHARED_WORD, STUDENTS_WORD, UNLINKED_WORD, UNPRICED_TITLE, VIEW_WORD, WAIVED_WORD, columns_for)
from .export import TOTAL_UNDER, book, file_part, write
from .view import FLOW_LABEL

_PRICE_H = "מחיר"
STUDENTS_SHEET, UNPRICED_SHEET = "סטודנטים", "בלי מחיר"
NOTE_WORD = "הערה"
WIDTH = {"cohort": 9, "price": 11, "students": 9}


def _money(key: str):
    """A figure of a cohort's line or of a student; no money is a blank cell, as the page's "-"."""
    return lambda x: x[key] or None


def cohort_columns(lines: list) -> list:
    """The cohorts' sheet's columns: the page's own, the cohort as its code and its name, and after them what the page says
    beside a line."""
    out: list = []
    for col in columns_for(lines):
        key = col["key"]
        if key == "cohort":
            out += [("מחזור", lambda x: x["code"], "text", 9), ("שם המחזור", lambda x: x["title"], "text", 30),
                    (FLOW_LABEL, lambda x: x["flow"], "text", 18)]
        elif key == "price":
            out.append((col["header"], lambda x: x["price"], "amount", WIDTH["price"]))
        elif key == "students":
            out.append((col["header"], lambda x: x["students"], "int", WIDTH["students"]))
        else:
            out.append((col["header"], _money(key), "money", 15))
    return out + [(WAIVED_WORD, lambda x: x["waived"], "int", 8), (OUT_WORD, lambda x: x["out"], "int", 10),
                  (OVERPAID_WORD, lambda x: x["overpaid"] or None, "money", 14),
                  (UNLINKED_WORD, lambda x: x["unlinked"]["money"] or None, "money", 15),
                  (SHARED_WORD, lambda x: x["shared"]["money"] or None, "money", 15)]


def _note(s: dict) -> str:
    """What a student's row says beside its money: waived or out, and why; the page's chips; and a balance the voucher
    status says was paid (the part "settled", a column of its own on the page)."""
    settled = [PARTS["settled"]["label"]] if s["part"] == "settled" and s["balance"] else []
    return " · ".join([s["said"]] * bool(s["said"]) + settled + list(s["notes"]))


STUDENT_COLUMNS: list = [
    ("סטודנט/ית", lambda s: s["name"], "text", 26), ("מחזור", lambda s: s["code"], "text", 9),
    ("שם המחזור", lambda s: s["title"], "text", 30), (EXPECTED_WORD, _money("expected"), "money", 15),
    (PAID_WORD, _money("paid"), "money", 15), (BALANCE_WORD, _money("balance"), "money", 15),
    ("סטטוס שובר משה\"ע", lambda s: s["voucher"], "text", 24),
    (ENROLLMENT_STATUS_WORD, lambda s: s["status"], "text", 14), (NOTE_WORD, _note, "text", 40),
    ("מזהה במאנדיי", lambda s: s["id"], "text", 13)]


UNPRICED_COLUMNS: list = [("מחזור", lambda x: x["code"], "text", 9), ("שם המחזור", lambda x: x["title"], "text", 30),
                          (FLOW_LABEL, lambda x: x["flow"], "text", 18), ("Status", lambda x: x["status"], "text", 12),
                          ("למה", lambda x: x["why_text"], "text", 22), (_PRICE_H, lambda x: x["price_text"], "text", 16)]


def students_of(lines: list) -> list:
    """Every student of these cohorts, in the page's order, with their cohort's code and name."""
    return [dict(s, code=x["code"], title=x["title"]) for x in lines for s in x["students_list"]]


# under the students' sheet: whom it does not hold, what its money is, and how it ties to the cohorts' sheet
STUDENTS_SAID = [
    "הגיליון כולל רק סטודנטים במחזורי שוברים שיש להם מחיר במאנדיי. סטודנטים במחזורים אחרים אינם מופיעים בו.",
    "%s: המחיר המלא של המחזור לסטודנט/ית. %s: %s פחות %s, ולא פחות מ-0; תא ריק אומר שאין יתרה."
    % (EXPECTED_WORD, BALANCE_WORD, EXPECTED_WORD, PAID_WORD),
    "סטודנטים עם %s או %s: %s הוא מה ששילמו, ואין להם יתרה. הסיבה כתובה בעמודה \"%s\"."
    % (WAIVED_WORD, OUT_WORD, EXPECTED_WORD, NOTE_WORD),
    "סכומי הסטודנטים של כל מחזור, בכל עמודת כסף, שווים לשורת המחזור בגיליון \"%s\", חוץ מ\"%s\": בשורת המחזור הוא "
    "כולל גם \"%s\" ו\"%s\", שלא נספרים לאף סטודנט/ית." % (VIEW_WORD, PAID_WORD, UNLINKED_WORD, SHARED_WORD)]


def cohorts_book(lines: list, unpriced: list, about: dict) -> dict:
    """The file as data (export.py `book`): `book`'s own file of the cohorts' lines - so "פרטים" and its totals are the
    page's - with the students' sheet put first, its total and its lines under it."""
    students = students_of(lines)
    out = book(VIEW_WORD, cohort_columns(lines), lines, about, "הסטודנטים לפי מחזור מתוך \"פיננסים\"",
               [("הסכומים", "כולל מע\"מ, כמו בלוח Student Charge. %s: המחיר כפול %s, ועוד מה ששילמו סטודנטים "
                            "עם %s או %s. %s: כל מה שנכנס, גם %s ו%s. %s: %s פחות %s לכל סטודנט/ית, ולא פחות "
                            "מ-0, מחולקת לפי סטטוס השובר" % (EXPECTED_WORD, STUDENTS_WORD, WAIVED_WORD, OUT_WORD,
                                                            PAID_WORD, UNLINKED_WORD, SHARED_WORD, BALANCE_WORD,
                                                            _PRICE_H, PAID_WORD)),
                ("החלקים", " · ".join(p["label"] for p in PARTS.values())),
                (STUDENTS_SHEET, "%d בגיליון \"%s\"" % (len(students), STUDENTS_SHEET)),
                (UNPRICED_TITLE, "%d בגיליון \"%s\"" % (len(unpriced), UNPRICED_SHEET))],
               sheets=[(STUDENTS_SHEET, STUDENT_COLUMNS, students, STUDENTS_SAID),
                       (UNPRICED_SHEET, UNPRICED_COLUMNS, list(unpriced),
                        ["%s: מוצגים בלי %s ובלי %s." % (UNPRICED_TITLE, EXPECTED_WORD, BALANCE_WORD)])])
    by_cohort, info, theirs, without = out["sheets"]
    # "שורות" counts the cohorts, and the file opens on the students: it says of which sheet it is, as the lines of the two do
    info = dict(info, pairs=[[k, "%d בגיליון \"%s\"" % (v, VIEW_WORD), "text"] if k == "שורות" else [k, v, kind]
                             for k, v, kind in info["pairs"]])
    return {"sheets": [dict(theirs, total=TOTAL_UNDER), by_cohort, info, without]}


def cohorts_workbook(lines: list, unpriced: list, about: dict) -> bytes:
    """lines: the cohorts with a price the page shows (cohorts.filter_cohorts); unpriced: those without one it lists. about:
    the reading and the filter, for "פרטים"."""
    return write(cohorts_book(lines, unpriced, about))


def cohorts_file_names(q: str, today: date) -> tuple:
    """The file's name names its view, and its search when there is one (the page's other files name their list)."""
    return ("לפי-מחזור_%s%s.xlsx" % (("חיפוש-" + file_part(q) + "_") if q.strip() else "", today.strftime("%d.%m.%Y")),
            "finance-by-cohort-%s.xlsx" % today.isoformat())
