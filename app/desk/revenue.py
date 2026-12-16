"""The month's revenue report, from the books (08.12, Chava's email "סיווג הכנסות במנדיי 11.26" to Pini and Nadav: the
summary should look like her report for November, at the end of every month). Slice 1 of the docs repo's spec
docs/design/finance-desk-summary-tab-spec.md §12.4: from the copy of the documents, no schema change. Read only, from the
copy the desk already holds (app/desk/books.py `compute`, one whole copy and one reading), never from monday's money: a
charge row is no document.

HER REPORT (the spec's §12.1), and what each part is here:
- (ב) the split by customer type, before VAT, with each part's share: `split`.
- (ג) the students with VAT: invoice-receipts, tax invoices, credits and the net, each a count and a sum: `students`.
- (ד) the business customers before VAT, one line per customer with its share of the side: `b2b["customers"]`.
- (ה) the credits' share of the students' income: `students["credits_share"]`. Her salary line is not here (ADR-0187: the
  salary codes are kept only merged), nor (א), the profit and loss by account: that is slice 2, from the ledger.
- Her three sheets of documents, one per kind: `documents`, each with its customer type, and on a credit what it is.

THE RULES.
1. THE DOCUMENTS are app/desk/invoices.py's, placed by its `_placed` - the same documents, by the same rules, as the
   summary's "חשבוניות שהופקו לפי חודש" (a test holds every month equal: that table's cells and the lines under it of a
   document of a million ₪ or more, which it says apart, backlog 0351): a valid tax invoice or invoice-receipt (type 1 or
   2) not below zero is an invoice; a valid credit note (type 3), or a type 1 or 2 below zero, is a credit (FR-4). A draft,
   a proforma, a receipt and the company's own invoices are in none. The month is the document's date (`value_date`).
2. THE SIDE is the desk's side of the document's card (`invoices.where_of`): a company's card (an Account's "מפתח חשבשבת",
   by its key or by evidence) and the vouchers' card are "לקוחות עסקיים"; a student's card is the students'; a card whose
   side is not clear is "לא ברור", a side of its own in every sum, never swallowed by another. A number a B2B Charge row
   cites is never a student's (`_placed`).
3. THE AMOUNTS are the books' own, a document's size signed by its kind: an invoice adds, a credit takes away (her credits
   are written below zero), whatever sign the books wrote it with - `invoices._entry`'s rule, so a line here
   is what the summary's months say. With VAT (`incl`) and before it (`excl`), each as the books hold it: nothing is
   converted here. A document with no total on a basis is counted and in no sum of that basis, and said (`no_incl`,
   `no_excl`). A document the books answered "not found" stays in every figure until a person confirms it gone (spec
   §4.2.5), and says so on its line (`missing`).
4. THE STUDENTS' lines (her ג): invoice-receipts (type 2), tax invoices (type 1), credits, and the net: the three summed,
   counts too (her "נטו" sums the three counts). `credits_share`: the credits with VAT over the two invoices' lines, a
   percent (her ה).
5. A BUSINESS CUSTOMER (her ד) is the Accounts that name the document's card, by key or by evidence (`invoices._entry`'s
   `accounts`, joined); a card no Account names (the vouchers' card while no Account owns it) is its own card's name. Its
   net before VAT; its share of the side's net. The largest first.
6. THE SPLIT (her ב): each side's net before VAT and its share of the three together. The students' net here is before
   VAT, the books' own `total_excl`, never their with-VAT net divided. Her file does divide: each document's total with
   VAT by 1.18, rounded to the agora. The two agree, since `total_excl` is after the document's own discount
   (app/books/parse.py `_after_discount`): read live 14.12, every document with VAT holds its total with VAT over 1.18 to
   the agora. Until that fix 23 of November 2026's students' documents stood 1.18 apart in all, which read as a method
   (Nadav 14.12: the books' own figure stands); it was the discount, so the month's gap is 1,271.19, as hers.
7. A SHARE is a percent to one decimal, half up, of a total above zero; else None (a month of credits alone has no
   shares). Each is rounded alone, so the shares of a whole may sum to 99.9 or 100.1.
8. A CREDIT'S MARK (`credit_marks`; the spec's §12.4), by evidence only - never by what is missing (the norm "היעדר
   תנועה אינו ראיה"; the hostile review of 08.12) - the first that fits:
   a. "החזר כספי" (`refund`): a Student Charge row cites it in "אסמכתת זיכוי" (`text_mm8fjzfj`, readable) and its
      status says the money went back - "תשלום הוחזר" or "הוחזר חלקי" by index.
   b. "החזר כספי, טרם הועבר" (`refund_pending`): such a row in "שולם" with a "סכום לזיכוי" above zero and no refund
      typed (the desk's "החזר לביצוע").
      A row the desk flags as contradicting itself - a refund amount or day on a status that says none went out, an
      approved amount on a status other than "שולם" - decides nothing (`row_contradicts`, view.py's exceptions).
   c. "ביטול חשבונית" (`cancelled`), by any of three:
      - a live B2B Charge row below zero cites it (`b2b_credit_row`: monday recorded the cancellation);
      - it names, in its own text (`refs_in_text`), tax invoices of its card (type 1, each the one valid document of its
        number) and is their sum within the tolerance (`cancels_invoice`) or less (`reduces_invoice`) - and for each of
        them there is evidence money did not come in: at least one charge row cites it in "אסמכתת חשבונית" and every
        one says "לא שולם" (`_invoice_rows`), no receipt names it, a range whole (`_paid_numbers`), and no other credit
        names it (`named_twice`: b2b_books' `cancelled_pairs` guard). With no row saying so it is not known
        (`invoice_payment_unknown`): a receipt that names no invoice is not seen here;
      - on its card, by the card's key, a new invoice of the same amount with VAT (within the tolerance) was issued after
        it, within REISSUE_DAYS (`reissued`): the invoice was cancelled and issued again. Each new invoice answers one
        credit, the earliest first. A masked key names no card (`card_of`), so a student's card - keyed by an ID number,
        masked in the copy - is never tried: two people of one name are two cards.
   d. "לא זוהה" (`unknown`), with why: a row cites it with no refund (`cited_without_refund`) or contradicts itself
      (`row_contradicts`); its number is carried by another document too, so a row citing it decides nothing (FR-3,
      `number_shared`); it names a document money came in on - an invoice-receipt, or one a receipt or a charge row says
      was paid (`credit_of_paid_document`: a refund or a cancellation, not known); a tax invoice whose payment is not
      known (`invoice_payment_unknown`) or that another credit names (`named_twice`); a range too long to read
      (`named_range_long`); a number the copy does not hold as one valid document (`named_not_in_copy`); or nothing
      (`no_evidence`).
   The lines in the books (`base_move_id`) are not read: what that field holds is not verified.

WHAT LEAVES: per month of the summary's table, its lines, its customers and its documents (number, date, type, side, the
customer's name, the card's key when the copy keeps it, the amounts, a credit's mark and why) - to a member of both charge
boards only, as the whole summary (app/desk/view.py `visible_part`). Counts and sums, and no ID number: the copy holds none
(a key of six digits or more is masked there, and shown here as none). Money is Decimal, as text in the answer
(view.json_safe); nothing is stored or logged.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Optional

from ..books.clean import MAX_RANGE
from ..books.doctypes import VALID_STATUS, role
from ..recon import receipt_dates as a1
from ..recon.cards import (INVOICE, INVOICE_RECEIPT, card_of, day_of, money_of, norm_key, norm_name, number_of,
                           side_card, side_of, type_name)
from .b2b_books import TOL, _live, _one, refs_of
from .b2b_paid import RANGE_MAX, Books, numbers_named
from .invoices import _placed, kind_of, label_of
from .reading import SC
from .view import BP_PAID, BP_PARTIAL, BP_UNPAID, MONEY_IN, P_PAID, P_UNPAID, REFUNDED, _q, amount, day

ZERO = Decimal("0")
TENTH = Decimal("0.1")
RECEIPT = "receipt"          # app/books/doctypes.py: type 31
REISSUE_DAYS = 14            # rule 8c: a new invoice of the same amount this many days after a credit at most

# rule 2: a document's side, by `invoices.where_of`'s part
SIDE_OF = {"companies": "b2b", "vouchers": "b2b", "students": "students", "unclear": "unclear"}
SIDES = ("b2b", "students", "unclear")
# the lines of a side (rule 4): the two kinds of invoice by type, then the credits; and the net of the three
LINES = ("invoice_receipts", "invoices", "credits")
LINE_OF_ROLE = {INVOICE_RECEIPT: "invoice_receipts", INVOICE: "invoices"}

# ---- the words: the page and the file say them (the summary's legend holds every label, summary.summary_legend) -------------
TITLE = "דוח הכנסות לפי חודש"
MONTH_WORD = "חודש"
SPLIT_TITLE = "פילוח לפי סוג לקוח"
SIDE_WORDS = {"b2b": "לקוחות עסקיים (B2B)", "students": "לקוחות פרטיים (סטודנטים), נטו אחרי זיכויים",
              "unclear": "לא ברור של מי"}
STUDENTS_TITLE = 'לקוחות פרטיים (כולל מע"מ)'
B2B_TITLE = 'לקוחות עסקיים (ללא מע"מ)'
LINE_WORDS = {"invoice_receipts": "חשבוניות מס/קבלה", "invoices": "חשבוניות מס", "credits": "זיכויים",
              "net": 'נטו כולל מע"מ'}
CREDITS_SHARE_WORD = "זיכויים מתוך הכנסות סטודנטים"
EXCL_WORD = 'ללא מע"מ'
INCL_WORD = 'כולל מע"מ'
SHARE_WORD = '% מסה"כ'
SHARE_B2B_WORD = "% מ-B2B"
DOCS_WORD = "מסמכים"
SUM_WORD = "סכום"
TOTAL_WORD = 'סה"כ'
TOTAL_B2B_WORD = 'סה"כ B2B'
# a customer type, as her sheets say it ("לקוח עסקי", "סטודנט"), and the third, which hers has not
CUSTOMER_TYPE = {"b2b": "לקוח עסקי", "students": "סטודנט", "unclear": "לא ברור"}
DOCUMENTS_TITLE = "המסמכים של החודש"
CREDITS_TITLE = "הזיכויים לפי מה שהם"
# the documents' columns (her sheets', in her order, then the desk's own)
COLUMNS = {"number": "אסמכתא", "date": "תאריך", "key": "מפתח חשבון", "card": "שם חשבון", "type_of": "סוג לקוח",
           "incl": 'סכום כולל מע"מ', "excl": 'סכום ללא מע"מ', "doc_type": "סוג מסמך", "customer": "לקוח",
           "mark": "סימון", "why": "למה"}
# a credit note's type as the summary says it (its legend's word, "זיכוי": "חשבונית זיכוי" is a word the summary retired,
# tests/test_desk_summary.py RETIRED); every other type as the desk says it (cards.type_name)
CREDIT_TYPE_WORD = "זיכוי"
MISSING_SAID = "לא נמצא בחשבשבת בבדיקה האחרונה"
NO_TOTAL_SAID = "אין לו סכום בעותק נתוני חשבשבת"
# rule 8: a credit's mark, and why
MARKS = ("refund", "refund_pending", "cancelled", "unknown")
MARK_WORDS = {"refund": "החזר כספי", "refund_pending": "החזר כספי, טרם הועבר", "cancelled": "ביטול חשבונית",
              "unknown": "לא זוהה"}
WHY = ("refund_row", "refund_approved", "b2b_credit_row", "cancels_invoice", "reduces_invoice", "reissued",
       "cited_without_refund", "row_contradicts", "number_shared", "credit_of_paid_document", "invoice_payment_unknown",
       "named_twice", "named_range_long", "named_not_in_copy", "named_does_not_fit", "no_evidence")
WHY_SAID = {
    "refund_row": "שורה בלוח Student Charge מפנה לזיכוי הזה ב\"אסמכתת זיכוי\", והסטטוס שלה אומר שהכסף הוחזר.",
    "refund_approved": "שורה בלוח Student Charge מפנה לזיכוי הזה ב\"אסמכתת זיכוי\". היא בסטטוס \"שולם\" ויש בה סכום "
                       "לזיכוי שאושר, אבל עוד לא סומן בה שהכסף הוחזר.",
    "b2b_credit_row": "שורת זיכוי (סכום שלילי) בלוח B2B Charge מפנה לזיכוי הזה.",
    "cancels_invoice": "הזיכוי מבטל במלואה את חשבונית המס %s באותו כרטיס. בלוחות החיובים היא מסומנת \"לא שולם\", ואף "
                       "קבלה לא מפנה אליה.",
    "reduces_invoice": "הזיכוי מקטין את חשבונית המס %s באותו כרטיס. בלוחות החיובים היא מסומנת \"לא שולם\", ואף קבלה "
                       "לא מפנה אליה.",
    "reissued": "אחרי הזיכוי הופק באותו כרטיס, לפי מפתח החשבון, מסמך חדש באותו סכום: %s מ-%s.",
    "cited_without_refund": "שורה בלוח Student Charge מפנה לזיכוי הזה, אבל אין בה החזר שבוצע ולא סכום לזיכוי.",
    "row_contradicts": "שורה בלוח Student Charge מפנה לזיכוי הזה, אבל הסטטוס שלה וההחזר שבה סותרים, והיא מסומנת "
                       "בשולחן כחריגה. אחד מהם לא נכון.",
    "number_shared": "מספר הזיכוי מופיע בעוד מסמך בעותק נתוני חשבשבת, ולכן שורה בלוחות החיובים שמפנה אליו לא מכריעה.",
    "credit_of_paid_document": "הזיכוי מפנה למסמך %s, שנכנס עליו כסף: חשבונית מס/קבלה, או מסמך שקבלה או שורה בלוחות "
                               "החיובים אומרות שהוא שולם. אין שורה שמפנה לזיכוי, ולכן לא ידוע אם הכסף הוחזר או שהחשבונית "
                               "בוטלה.",
    "invoice_payment_unknown": "הזיכוי מפנה לחשבונית המס %s באותו כרטיס, ולא ידוע אם נכנס עליה כסף: אין שורה בלוחות "
                               "החיובים שמסמנת אותה \"לא שולם\".",
    "named_twice": "הזיכוי מפנה לחשבונית המס %s, וגם זיכוי אחר מפנה אליה, ולכן לא ברור מה מבטל אותה.",
    "named_range_long": "הזיכוי מפנה בטקסט שלו לטווח של יותר מ-%d מספרים, והטווח לא נקרא." % RANGE_MAX,
    "named_not_in_copy": "הזיכוי מפנה למסמך %s, שאינו בעותק נתוני חשבשבת כמסמך תקף אחד, ואין שורה בלוחות החיובים "
                         "שמפנה לזיכוי.",
    "named_does_not_fit": "הזיכוי מפנה למסמך %s, אבל לא מבטל אותו לפי הכללים: המסמך בכרטיס אחר או מסוג אחר, או שהזיכוי "
                          "גדול ממנו. אין שורה בלוחות החיובים שמפנה לזיכוי.",
    "no_evidence": "אין שורה בלוחות החיובים שמפנה לזיכוי הזה, והוא לא מפנה בטקסט שלו לחשבונית שהוא מבטל.",
}
ABOUT = ("מחשבשבת, לפי תאריך המסמך: חשבוניות מס, חשבוניות מס/קבלה וזיכויים תקפים שהופקו בחודש. כרטיס של חברה מלוח החברות "
         "הוא לקוח עסקי, כרטיס של סטודנט/ית הוא לקוח פרטי, וכרטיס שלא ברור של מי הוא נספר בנפרד. סכום המסמכים יכול להיות "
         "שונה מרווח והפסד בחשבשבת, למשל בגלל פקודות יומן.")
# what each part of the report is, said once for the summary's legend and the file's "פרטים" (app/desk/summary.py,
# app/desk/revenue_export.py)
SPLIT_ABOUT = ("הסכום ללא מע\"מ של כל סוג לקוח בחודש, אחרי הזיכויים שלו, והחלק שלו מהסה\"כ. לקוחות עסקיים: כרטיס של חברה "
               "מלוח החברות, לפי מפתח חשבשבת שלה או לפי החיובים שלה, וגם כרטיס השוברים של משרד הביטחון. לקוחות פרטיים: "
               "כרטיס של סטודנט/ית, כמו בלשונית הסטודנטים. לא ברור של מי: כרטיס שאי אפשר לדעת אם הוא של חברה או של "
               "סטודנט/ית. הוא לא נספר באף אחד מהשניים, וליד כל מסמך שלו כתוב למה. כל אחוז מעוגל לבד, ולכן הסכום שלהם "
               "יכול לצאת 99.9 או 100.1, ובחודש שהסה\"כ שלו לא מעל אפס אין אחוזים.")
STUDENTS_ABOUT = ("הלקוחות הפרטיים כולל מע\"מ: כמה מסמכים מכל סוג, והסכום שלהם. זיכויים בסכום שלילי, וגם חשבונית מס או "
                  "חשבונית מס/קבלה בסכום שלילי נספרת כזיכוי. נטו: שלוש השורות יחד, גם הכמות. %s: הזיכויים, כחלק "
                  "מחשבוניות המס/קבלה וחשבוניות המס יחד." % _q(CREDITS_SHARE_WORD))
B2B_ABOUT = ("שורה לכל לקוח עסקי, ללא מע\"מ, אחרי הזיכויים שלו, והחלק שלו מסה\"כ הלקוחות העסקיים. הלקוח הוא החברה בלוח "
             "החברות שהכרטיס שלה; לכרטיס שאף חברה לא מחזיקה בו, השם של הכרטיס בחשבשבת. מהגדול לקטן. כל אחוז מעוגל לבד.")
MARKS_ABOUT = ("כל זיכוי של החודש מסומן לפי מה שיש עליו בנתונים, ולא לפי ניחוש או לפי מה שחסר. %s: שורה בלוח "
               "Student Charge מפנה אליו ב\"אסמכתת זיכוי\", והסטטוס שלה אומר שהכסף הוחזר. %s: שורה כזו בסטטוס \"שולם\", "
               "עם סכום לזיכוי שאושר. %s: שורת זיכוי בלוח B2B Charge מפנה אליו; או שהוא מפנה בטקסט שלו לחשבונית מס "
               "באותו כרטיס ומבטל אותה או חלק ממנה, ובלוחות החיובים היא מסומנת \"לא שולם\", אף קבלה לא מפנה אליה, "
               "וזיכוי אחר לא מפנה אליה; או שאחריו, עד %d ימים, הופק מסמך חדש באותו סכום באותו כרטיס, לפי מפתח "
               "החשבון. כרטיס שהמפתח שלו לא נשמר בעותק, כמו של סטודנט/ית, לא נבדק כך, כי שני אנשים באותו שם הם שני "
               "כרטיסים. %s: אף אחד מאלה, וליד הזיכוי כתוב למה. שורה בלוח שסותרת את עצמה לא מכריעה."
               % (_q(MARK_WORDS["refund"]), _q(MARK_WORDS["refund_pending"]), _q(MARK_WORDS["cancelled"]), REISSUE_DAYS,
                  _q(MARK_WORDS["unknown"])))
# a document on a student's card whose number a B2B Charge row cites (`invoices._placed`): unclear, and why
CITED_BY_B2B_SAID = ("הכרטיס נראה כמו של סטודנט/ית, אבל שורה בלוח B2B Charge מפנה למספר של המסמך, ולכן לא ברור של מי "
                     "הוא")
# what a month says under its report: its documents the books answered "not found", and those with no total (rule 3)
NOTES_SAID = {"missing": ("מסמך אחד לא נמצא בחשבשבת בבדיקה האחרונה, ונשאר בכל סכום עד שיתברר שבוטל",
                          "%d מסמכים לא נמצאו בחשבשבת בבדיקה האחרונה, ונשארים בכל סכום עד שיתברר שבוטלו"),
              "no_total": ("למסמך אחד חסר סכום בעותק נתוני חשבשבת: הוא נספר, ואינו בסכום שחסר לו",
                           "ל-%d מסמכים חסר סכום בעותק נתוני חשבשבת: הם נספרים, ואינם בסכום שחסר להם")}
OUTSIDE_SAID = {"undated": ("מסמך אחד בלי תאריך בעותק נתוני חשבשבת, ולכן לא באף חודש",
                            "%d מסמכים בלי תאריך בעותק נתוני חשבשבת, ולכן לא באף חודש"),
                "later": ("מסמך אחד בתאריך אחרי החודש הנוכחי, ולכן לא באף חודש",
                          "%d מסמכים בתאריך אחרי החודש הנוכחי, ולכן לא באף חודש")}


def _dmy(d: date) -> str:
    return "%02d.%02d.%04d" % (d.day, d.month, d.year)


def _count(n: int, one: str, many: str) -> str:
    return one if n == 1 else many % n


def share(part: Decimal, whole: Decimal) -> Optional[Decimal]:
    """Rule 7: `part` as a percent of `whole`, to one decimal, half up; None when `whole` is not above zero (the review
    of 08.12: a month of credits alone flipped every share's sign). Each is rounded alone, so shares may sum to 99.9."""
    if whole is None or whole <= 0:
        return None
    return (Decimal(part) * 100 / Decimal(whole)).quantize(TENTH, rounding=ROUND_HALF_UP)


def signed(doc: dict, kind: str) -> dict:
    """Rule 3: {"incl", "excl"}, each the document's size signed by its kind (a credit below zero), or None without one."""
    sign = 1 if kind == "invoice" else -1
    out = {}
    for basis in ("incl", "excl"):
        v = money_of(doc.get("total_" + basis))
        out[basis] = None if v is None else sign * abs(v)
    return out


# ---- rule 8: what a credit is -------------------------------------------------------------------------------------------
def _sc_citations(sc_raw: list) -> dict:
    """{credit number: the strongest a Student Charge row citing it says}, read as the desk reads the row (view.py's flags,
    the review of 08.12): "done" - its status says the money went back ("תשלום הוחזר" or "הוחזר חלקי" by index);
    "approved" - "שולם" with an approved "סכום לזיכוי" and no refund typed (the desk's "החזר לביצוע"); "contradicts" -
    a refund amount or day on a status that says none went out, or an approved amount on a status other than "שולם" (the
    desk's exceptions `refund_amount_on_status`, `refund_date_on_status`, `credit_on_status`: one of them is wrong, so the
    row decides nothing); else "cited". Only a readable "אסמכתת זיכוי" cites (A1's `parse_refs`): an unreadable cell is
    no evidence of what a credit is."""
    rank = {"cited": 0, "contradicts": 1, "approved": 2, "done": 3}
    out: dict = {}
    for r in sc_raw:
        refs = a1.parse_refs(r.get(SC["credit_ref"]))
        if not refs:
            continue
        s_idx = str(r.get(SC["status"] + "#") or "")
        typed = bool(amount(r.get(SC["refund"]))) or day(r.get(SC["refund_date"])) is not None   # a 0 is no amount
        approved = amount(r.get(SC["credit_approved"])) or ZERO
        said = ("done" if s_idx in REFUNDED else "contradicts" if typed or (approved > 0 and s_idx != P_PAID)
                else "approved" if approved > 0 else "cited")
        for n in refs:
            if rank[said] > rank.get(out.get(n), -1):
                out[n] = said
    return out


def _b2b_credit_rows(b2_rows: list) -> set:
    """The numbers a live B2B Charge row below zero cites, readable (b2b_books' `undone`, without an unreadable cell's
    loose numbers: here a citation is evidence, never a hold)."""
    out: set = set()
    for r in b2_rows:
        if _live(r) and (money_of(r.get("amount")) or ZERO) < 0:
            nums, readable = refs_of(r)
            if readable:
                out |= set(nums)
    return out


def _invoice_rows(sc_raw: list, b2_rows: list) -> dict:
    """{invoice number: what the charge rows citing it in "אסמכתת חשבונית" say of its money} (rule 8c, the review of
    08.12: "no receipt names it" alone is absence, never evidence): "unpaid" - "לא שולם" on either board; "paid" - money
    came in on the row (a Student Charge status of MONEY_IN; a B2B Charge payment "שולם" or "שולם חלקית"); "unknown" -
    any other status, and every number an unreadable cell may name (it may be this one). Only a live B2B charge, not
    below zero."""
    out: dict = defaultdict(set)

    def add(nums: Any, said: str) -> None:
        for n in nums or ():
            out[str(n)].add(said)

    for r in sc_raw:
        s_idx = str(r.get(SC["status"] + "#") or "")
        said = "paid" if s_idx in MONEY_IN else "unpaid" if s_idx == P_UNPAID else "unknown"
        refs = a1.parse_refs(r.get(SC["invoice"]))
        if refs is not None:
            add(refs, said)
        else:
            add(a1.loose_numbers(r.get(SC["invoice"])), "unknown")
    for r in b2_rows:
        if not _live(r) or (money_of(r.get("amount")) or ZERO) < 0:
            continue
        p_idx = str(r.get("payment_idx") or "")
        said = "paid" if p_idx in (BP_PAID, BP_PARTIAL) else "unpaid" if p_idx == BP_UNPAID else "unknown"
        nums, readable = refs_of(r)
        add(nums, said if readable else "unknown")
    return out


def _named_wide(refs: Any) -> set:
    """Every number a text names, a range's whole up to the copy's own bound (its cleaning keeps no longer range,
    clean.MAX_RANGE): what a receipt pays, where reading less would say less came in (the review of 08.12)."""
    out: set = set()
    for ref in refs or ():
        a, sep, b = str(ref).strip().partition("-")
        if sep and a.isdigit() and b.isdigit() and 0 <= int(b) - int(a) <= MAX_RANGE:
            out |= {str(n) for n in range(int(a), int(b) + 1)}
        elif not sep and a.isdigit():
            out.add(str(int(a)))
    return out


def _paid_numbers(documents: list) -> set:
    """The numbers a valid receipt (type 31) above zero names in its text, ranges whole: money came in on those."""
    out: set = set()
    for d in documents:
        if d.get("status") == VALID_STATUS and role(d.get("doc_type")) == RECEIPT \
                and (money_of(d.get("total_incl")) or ZERO) > 0:
            out |= _named_wide(d.get("refs_in_text"))
    return out


def _claims(credits: list) -> dict:
    """{number: the credits whose own text names it} - an invoice two credits name is cancelled by neither (the rule of
    b2b_books' `cancelled_pairs`, the review of 02.12, 7c; here a part counts too)."""
    out: dict = defaultdict(set)
    for c in credits:
        for n in numbers_named(c.get("refs_in_text")) or ():
            out[n].add(c.get("stock_id"))
    return out


def _named(c: dict, books: Books, paid: set, rows: dict, claims: dict) -> tuple:
    """What a credit's own text names (rule 8c and 8d): ("cancels_invoice" or "reduces_invoice", None, the numbers) when
    it names tax invoices of its card it is the sum of or less, each named by no other credit and marked "לא שולם" by
    every charge row citing it (at least one) with no receipt naming it; else (None, why it is not known, the numbers),
    or (None, None, []) when it names none."""
    named = numbers_named(c.get("refs_in_text"))
    if named is None:
        return None, "named_range_long", []
    if not named:
        return None, None, []
    docs = [(n, _one(books, n)) for n in named]
    absent = [n for n, d in docs if d is None]
    if absent:
        return None, "named_not_in_copy", absent
    paid_docs = [n for n, d in docs
                 if role(d.get("doc_type")) == INVOICE_RECEIPT or n in paid or "paid" in rows.get(n, ())]
    if paid_docs:
        return None, "credit_of_paid_document", paid_docs
    if any(kind_of(d) != "invoice" or role(d.get("doc_type")) != INVOICE or side_card(d) != side_card(c) for _n, d in docs):
        return None, "named_does_not_fit", named
    size, totals = money_of(c.get("total_excl")), [money_of(d.get("total_excl")) for _n, d in docs]
    if size is None or any(t is None for t in totals):
        return None, "named_does_not_fit", named
    whole = sum((abs(t) for t in totals), ZERO)
    how = ("cancels_invoice" if abs(abs(size) - whole) <= TOL * len(totals)
           else "reduces_invoice" if abs(size) < whole else None)
    if how is None:
        return None, "named_does_not_fit", named
    twice = [n for n in named if len(claims.get(n, ())) > 1]
    if twice:
        return None, "named_twice", twice
    unknown = [n for n in named if rows.get(n) != {"unpaid"}]
    if unknown:
        return None, "invoice_payment_unknown", unknown
    return how, None, named


def _order(d: dict) -> tuple:
    return (day_of(d.get("value_date")) or date.min, int(d.get("stock_id") or 0))


def credit_marks(documents: list, sc_raw: list, b2_rows: list) -> dict:
    """Rule 8: {stock id: {"mark", "why", "said"}} for every valid credit of the copy (FR-4's kind)."""
    books = Books(documents)
    cites, b2b_rows, paid = _sc_citations(sc_raw), _b2b_credit_rows(b2_rows), _paid_numbers(documents)
    rows = _invoice_rows(sc_raw, b2_rows)
    credits = sorted((d for d in documents if kind_of(d) == "credit"), key=_order)
    claims = _claims(credits)
    out: dict = {}
    later: list = []      # (credit, why it is not known) - rule 8c's reissue is tried on these, the earliest first
    for c in credits:
        n = number_of(c)
        # FR-3: a row cites a number, and a number two documents carry names neither (the review of 08.12)
        own = n is not None and (_one(books, n) or {}).get("stock_id") == c.get("stock_id")
        said = cites.get(n) if own else None
        shared = n is not None and not own and (n in cites or n in b2b_rows)
        if said == "done":
            out[c["stock_id"]] = _mark("refund", "refund_row")
            continue
        if said == "approved":
            out[c["stock_id"]] = _mark("refund_pending", "refund_approved")
            continue
        if own and n in b2b_rows:
            out[c["stock_id"]] = _mark("cancelled", "b2b_credit_row")
            continue
        how, why, numbers = _named(c, books, paid, rows, claims)
        if how:
            out[c["stock_id"]] = _mark("cancelled", how, ", ".join(numbers))
            continue
        row_why = {"cited": "cited_without_refund", "contradicts": "row_contradicts"}.get(said) or \
            ("number_shared" if shared else None)
        if row_why:
            why, numbers = row_why, []
        later.append((c, why or "no_evidence", numbers))
    used: set = set()
    by_card: dict = defaultdict(list)
    for d in documents:
        key = card_of(d)   # rule 8c by the card's key only: a masked key names no card, and a name is never a match
        if key is not None and kind_of(d) == "invoice" and not d.get("missing"):
            by_card[key].append(d)
    for card_docs in by_card.values():
        card_docs.sort(key=_order)
    for c, why, numbers in later:
        key = card_of(c)
        new = _reissue(c, by_card.get(key) or [], used) if key is not None else None
        if new is not None:
            used.add(new["stock_id"])
            out[c["stock_id"]] = _mark("cancelled", "reissued", str(new.get("doc_number") or ""),
                                       _dmy(day_of(new.get("value_date"))))
        else:
            out[c["stock_id"]] = _mark("unknown", why, *([", ".join(numbers)] if numbers else []))
    return out


def _reissue(c: dict, candidates: list, used: set) -> Optional[dict]:
    """Rule 8c: the first invoice on the credit's card, by its key (the review of 08.12: never by a name, as a masked
    key's side is judged), issued after it (a later id), within REISSUE_DAYS of its date, of its amount with VAT within
    the tolerance, that answers no other credit."""
    when, size = day_of(c.get("value_date")), money_of(c.get("total_incl"))
    if when is None or size is None or card_of(c) is None:
        return None
    for d in candidates:
        d_day, d_size = day_of(d.get("value_date")), money_of(d.get("total_incl"))
        if d["stock_id"] in used or int(d.get("stock_id") or 0) <= int(c.get("stock_id") or 0) \
                or d_day is None or d_size is None or not when <= d_day <= when + timedelta(days=REISSUE_DAYS):
            continue
        if abs(abs(d_size) - abs(size)) <= TOL:
            return d
    return None


def _mark(mark: str, why: str, *args: str) -> dict:
    text = WHY_SAID[why]
    return {"mark": mark, "why": why, "said": text % args if "%s" in text else text}


# ---- the month's report -------------------------------------------------------------------------------------------------
def _line() -> dict:
    return {"count": 0, "incl": ZERO, "excl": ZERO, "no_incl": 0, "no_excl": 0}


def _add(line: dict, amounts: dict) -> None:
    line["count"] += 1
    for basis, v in amounts.items():
        if v is None:
            line["no_" + basis] += 1
        else:
            line[basis] += v


def _net(lines: dict) -> dict:
    out = _line()
    for k in LINES:
        for f in out:
            out[f] += lines[k][f]
    return out


def _empty_month(month: str) -> dict:
    return {"month": month, "label": label_of(month), "sides": {s: {k: _line() for k in LINES} for s in SIDES},
            "customers": {}, "documents": [], "credits": {m: _line() for m in MARKS}, "missing": 0, "no_total": 0}


def _customer(doc: dict, keys: dict) -> tuple:
    """Rule 5: (the customer's key, its name, the Accounts) - the Accounts that name its card (by its key, as
    invoices._entry reads it), else the card's own name."""
    accounts = sorted(set(keys.get(norm_key(doc.get("account_key")), [])))
    if accounts:
        return "a:" + "|".join(accounts), " / ".join(accounts), accounts
    name = str(doc.get("account_name") or "").strip()
    return "c:" + (norm_name(name) or (card_of(doc) or "")), name, []


def month_reports(documents: list, sides: dict, keys: dict, months: list, b2b_cited: Optional[set] = None,
                  marks: Optional[dict] = None, unclear_why: Optional[dict] = None) -> dict:
    """{"months": [{key, label}] newest first, "by_month": {month: its report}, "outside": {"undated", "later"}} for the
    `months` given (the summary's table, oldest first). `marks`: `credit_marks` of the same copy; `unclear_why`: why a
    card's side is not clear, {code: sentence} (app/desk/books.py UNCLEAR_WHY)."""
    b2b_cited, marks, unclear_why = b2b_cited or set(), marks or {}, unclear_why or {}
    held = {m: _empty_month(m) for m in months}
    outside = {"undated": 0, "later": 0}
    last = months[-1] if months else None
    for d in documents:
        placed = _placed(d, sides, b2b_cited)
        if placed is None:
            continue
        kind, where, m = placed
        if m not in held:
            if m is None:
                outside["undated"] += 1
            elif last is not None and m > last:
                outside["later"] += 1
            continue
        side = SIDE_OF.get(where, "unclear")
        rep, amounts = held[m], signed(d, kind)
        line = "credits" if kind == "credit" else LINE_OF_ROLE.get(role(d.get("doc_type")), "invoices")
        _add(rep["sides"][side][line], amounts)
        key, name, accounts = _customer(d, keys)
        if side == "b2b":
            c = rep["customers"].setdefault(key, {"key": key, "name": name, "accounts": accounts, "count": 0,
                                                  "invoices": 0, "credits": 0, "incl": ZERO, "excl": ZERO,
                                                  "no_incl": 0, "no_excl": 0})
            c["count"] += 1
            c["credits" if kind == "credit" else "invoices"] += 1
            for basis, v in amounts.items():
                if v is None:
                    c["no_" + basis] += 1
                else:
                    c[basis] += v
        day_ = day_of(d.get("value_date"))
        doc = {"number": str(d.get("doc_number") or ""), "date": day_.isoformat() if day_ else "",
               "type": d.get("doc_type"), "kind": kind, "line": line,
               "type_name": CREDIT_TYPE_WORD if role(d.get("doc_type")) == "credit" else type_name(d.get("doc_type")),
               "side": side, "customer": name if side == "b2b" else str(d.get("account_name") or "").strip(),
               "card": str(d.get("account_name") or "").strip(), "key": card_of(d) or "",
               "incl": amounts["incl"], "excl": amounts["excl"]}
        if d.get("missing"):
            doc["missing"] = True
            rep["missing"] += 1
        if None in amounts.values():
            rep["no_total"] += 1
        if side == "unclear":   # why its card's side is not clear (cards.side_of), or that B2B Charge cites it
            seen, why = side_of(d, sides)
            doc["unclear_why"] = CITED_BY_B2B_SAID if seen == "student" else unclear_why.get(why, "")
        if kind == "credit":
            mk = marks.get(d.get("stock_id")) or _mark("unknown", "no_evidence")
            doc.update(mark=mk["mark"], why=mk["why"], said=mk["said"])
            _add(rep["credits"][mk["mark"]], amounts)
        rep["documents"].append(doc)
    by_month = {m: _finish(rep) for m, rep in held.items()}
    return {"months": [{"key": m, "label": label_of(m)} for m in reversed(months)], "by_month": by_month,
            "outside": outside, "outside_said": [_count(n, *OUTSIDE_SAID[k]) for k, n in outside.items() if n]}


def _doc_order(e: dict) -> tuple:
    n = e["number"]
    return (e["date"], int(n) if n.isdigit() else 0)


def _finish(rep: dict) -> dict:
    sides = {}
    for s in SIDES:
        lines = rep["sides"][s]
        sides[s] = dict(lines, net=_net(lines))
    st = sides["students"]
    gross = st["invoice_receipts"]["incl"] + st["invoices"]["incl"]
    st["credits_share"] = share(-st["credits"]["incl"], gross)
    b2b_net = sides["b2b"]["net"]["excl"]
    customers = sorted(rep["customers"].values(), key=lambda c: (-c["excl"], c["name"]))
    for c in customers:
        c["share"] = share(c["excl"], b2b_net)
    total = sum((sides[s]["net"]["excl"] for s in SIDES), ZERO)
    split = [{"side": s, "label": SIDE_WORDS[s], "excl": sides[s]["net"]["excl"], "count": sides[s]["net"]["count"],
              "no_excl": sides[s]["net"]["no_excl"], "share": share(sides[s]["net"]["excl"], total)} for s in SIDES]
    return {"month": rep["month"], "label": rep["label"], "students": st, "b2b": dict(sides["b2b"], customers=customers),
            "unclear": sides["unclear"], "split": split, "total_excl": total, "total_share": share(total, total),
            "credits": rep["credits"], "documents": sorted(rep["documents"], key=_doc_order), "missing": rep["missing"],
            "no_total": rep["no_total"], "count": sum(sides[s]["net"]["count"] for s in SIDES),
            "notes_said": [_count(rep[k], *NOTES_SAID[k]) for k in ("missing", "no_total") if rep[k]]}


def default_month(today: Any, months: list) -> Optional[str]:
    """The month the report opens on: the one before the desk's month (Chava closes a month after it ends), when the table
    holds it; else the table's newest."""
    if not months:
        return None
    d = today if isinstance(today, date) else date.fromisoformat(str(today))
    first = d.replace(day=1) - timedelta(days=1)
    key = "%04d-%02d" % (first.year, first.month)
    return key if key in months else months[-1]
