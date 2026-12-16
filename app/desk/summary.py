"""The summary tab, "סיכום" - the server half (02.12.2026; Analiza-Monday backlog 0328, the spec
docs/design/finance-desk-summary-tab-spec.md version 2, and the build contract of the same day). Nadav 02.12: "פיני אמר
בצדק שיש טאב ל-B2B ול-B2C וזה נחמד - אבל אנחנו צריכים גם טאב סיכומי"; and "הכל ללא מע"מ", "זה לא תזרים, זה לפי מועד
דרישת תשלום". What Pini asks, in one tab: how much came in this year, how much is owed, when it is due, and who owes it.

WHAT IT IS. One part of the desk's answer, `view["summary"]`, built once per reading in app/desk/view.py `build_view`
(`_summary_of`, guarded as the cohorts are) from the very rows and parts the two tabs show: the companies' rows
(`build_b2b`), the students' periods (`b2c_periods`) and rows, and the students by cohort (app/desk/cohorts.py). It reads
nothing of its own - no monday, no books, no wall clock: `today` is the view's - writes nothing, and changes no schema. What
the books say is laid on it by app/desk/books.py `merge` (`with_books`), from the books part shown. It reaches a member of
both charge boards only (view.visible_part, as the unclear documents); a viewer sees it, for it has no action. The page
(frontend/finance.js) draws it as sent: every total it shows, a filtered one included, is a number of this part - the page
picks, it never adds money up.

THE RULES. Every amount before VAT. A VAT-inclusive amount is converted ONCE, by view.VAT_RATE, to the agora, half up: here
(`ex_vat`) a month of the students' money, the vouchers' balance, the refunds to execute; a partly paid charge's remainder
in view.remainder, as the companies' tab counts it, and taken here as it is (rule 4).
This is the one place the desk adds student money to company money (view.py's truth rule 4, amended 02.12), and only after
that conversion.
1. THE YEAR is the desk's day's (`today`, Israel's): its revenue is of its months, January to the current month. THE TABLE
   holds more: the months from January of the year before - never before FIRST_MONTH, January 2026, the desk's first (the
   spec's 4.5) - to the current month, each year with its total line (`months_total` the year's, `last_year` the year
   before's), so on 1 January the closed year stays on the tab, its months and its total, beside the new one (QA 03.12: on
   1 January the year's revenue was the new year's first days, the closed year's could be read nowhere, and its debts by
   month were one line). Two years at most: the table never grows past them (`table_months`).
2. A CHARGE'S MONTH is the month of its "מועד דרישת תשלום"; without one, its "B2B2C Month" when that is a month
   (b2b_books.MONTH); with neither, none. That is b2b_books.row_month's fallback without its first choice: the month of the
   invoice a charge cites needs the books, and answers another question (the companies' "חשבוניות לפי חודש", ADR-0197). A
   payment's money is in the months the students' tab counts it in (view.in_period, 15.12): what came in by its "תאריך
   תקבול" (`month`, else the day it was made), what went back by its "תאריך החזר" (`refund_month`, else its `month`).
3. REVENUE ("הכנסות"): a charge whose "מצב חיוב" is "חויב" by index (view.B_BILLED), with "סכום לחיוב (ללא מע"מ)" typed,
   whatever its payment status, in its month: its amount. A charge not billed yet is no revenue, its demand day come or not
   (it is "עוד יידרש"). And the students: each month's "התקבלו" less "הוחזרו" - its period of the students' tab, the same
   rows and rules - converted once per month. The year's revenue is the sum of its months as shown; a month of the year
   before is in the table under its own total, never in the year's revenue. A charge or a payment of a month before the
   table, after the current month, or of no month is in no year's revenue: each is said in its own line under the table,
   with how many rows it holds (`months_outside`, `revenue.earlier` / `later` / `no_month`), never dropped.
4. A CHARGE'S DEBT ("חוב"), billed only: its `open_money`, the companies' "יתרה פתוחה" (view._b2b_row): unpaid - its amount
   (0 when a status label is one the desk does not know, said in `status_unknown`); partly paid with "סכום ששולם (כולל מע"מ)"
   typed - its `balance`, the remainder before VAT (view.remainder, the board's "יתרה לתשלום (ללא מע"מ)"); partly paid
   without it - its whole amount (`partial_unknown`); paid - nothing. A charge in "חריג, לבדיקה" counts by the same rule.
   "חובות לקוחות" is the sum of the debts, which is the companies' "יתרה פתוחה" itself since 07.12 (until then it left the
   remainders out, and this tab added them converted), every month and year (a debt of last year is owed today). A debt row
   is an "invoice" ("חשבונית", Pini's word): a billed charge, named by its "אסמכתת חשבונית" or "ללא מספר".
5. THE EXPECTED TRANSFER DATE ("מועד העברה צפוי") is the row's `due`, the companies' "מועד פירעון" (view.due_by_terms):
   the end of the demand month plus the company's terms; without known terms ("", "אחר", a word the desk does not know, no
   company) the demand day itself, so such an invoice is past its date the day after its demand, while the agreement may
   give it more: said per company (`terms_said`, `by_terms`), and in every box and beside the past due by how much of it
   (`no_terms`, rule 7; QA 03.12: 6 of the 10 past-due invoices were such, and the words over the boxes said every date was
   the agreement's); no demand day, no date. With terms it is what the agreement says; in no case a forecast of when the
   company pays.
6. PAST DUE ("עבר המועד"): a debt whose expected date is before today - a partly paid remainder and a charge in "חריג,
   לבדיקה" too. The summary's own name for the companies' "מתוכה בפיגור", which since 07.12 is the same money
   (view.past_due_money: every open amount past its due date); the state "בפיגור" counts the unpaid ones alone.
7. THE BOXES, in this order (BUCKETS): `late` (before today, this month's too), `m0` (the rest of the current month), `m1`
   and `m2` (the next two calendar months), `later`, `no_date`. Every debt is in exactly one box; the boxes sum to the debts,
   for all companies and for each. Each box carries `no_terms` ({money, count}): its debts whose expected date is the demand
   day for want of terms (rule 5). `ranges` holds every contiguous run of boxes, "<first>:<last>", summed here, for all
   companies ("*") and for each listed one: the filter "מועד העברה צפוי" picks one, never adds.
8. TO BE DEMANDED ("עוד יידרש"): a charge not billed yet - "לחיוב החודש", "לחיוב בחודש הבא ואילך", or "ממתין לנתונים" with
   an amount typed - by its month (rule 2; none is "ללא חודש", the billing forecast's column, rule 18). Its "קוד קורס" is not
   read: a charge of a voucher cohort's course is the ministry's money to Analiza (its share per graduate, "לפי מסיימי
   קורס"), not the students' balance the vouchers count, so it is to be demanded and owed like any other charge (QA 03.12:
   the exclusion of 02.12 kept all 15 such charges out of "עוד יידרש", said they were in "שוברים", and would have kept their
   amounts out once typed). A live charge with no amount typed is in no sum (`no_amount`, and `no_amount_billed` for one
   billed); one not billed yet that the companies' tab puts in "חריג, לבדיקה" - "שולם" before "חויב", or a label the desk
   does not know - is in none either, and is said (`exception_not_billed`; the review of 02.12).
9. THE VOUCHERS ("שוברים"): of the students by cohort's "יתרה לגבייה", the parts whose voucher is at an advanced stage
   (`VOUCHERS_COUNTED`: "אושר - ממתין לתשלום", "בטיפול מטה / ממתין לתקציב"), converted once - only when that part is `ok`;
   otherwise no money, and its own sentence (`said`) in its place. Chava 07.12: "שיהיה רק מה שזה מאושר ממתין לתשלום וגם
   מה שזה בטיפול מטה. מה שלא הוגש לא צריך הכנס ליתרת החוב של הסטודנטים", "שנוכל לדעת בודאות עוד כמה כסף צפוי להכנס לנו
   מהסטודנטים"; the build of that day read her second sentence and counted "הוגש – ממתין להחלטה" too, until Nadav 09.12:
   "מניחים שתהיה השלמת תשלום רק לסטטוסים מתקדמים כמו מאושר מחכה לגבייה או בטיפול מטה" (a request waiting for a decision
   may yet be refused). On 26.11 she had asked that "טרם הוגש" be shown apart and never dropped: every other part with
   money - "הוגש – ממתין להחלטה", "טרם הוגש", an approved voucher whose balance is said paid but missing in the payments, a
   voucher of no known status - is `apart`, each with its own money, in no sum. The whole balance (`balance`) and its approved part are the small card's, as "לפי מחזור"
   shows them.
10. EXPECTED ("עוד צפוי להיגבות"): the debts, plus what is to be demanded, plus the vouchers' `money` when they are in
    (`vouchers_in`) - never their `apart`.
11. THE COMPANIES: the rows of one "חברה" (its account id; `NO_ACCOUNT` "none" is one company, "ללא חברה"), listed when it
    has a revenue row in the table's months (a charge billed with an amount), a debt, something to be demanded, or since
    16.12 a charge not billed yet with no amount (rule 18: the billing forecast counts it under its company); in the
    order of their debt, the largest first. Each carries its own figures in the same rules, so a company chosen in the
    filter reads every number from its own line, its notes too. The sums of the companies are the totals (of revenue: of
    the table's rows, every one of which is a listed company's). A charge whose account the reading did not return
    (deleted, moved, out of sight: view.build_b2b names it "ללא חברה" under its own id) is "ללא חברה" here too, one company
    with the charges of no company, as the legend says the word (the review of 02.12: two companies of one name, each with
    part of the money). Such a line names the one company it opens in the companies' tab (`opens`, "" when it holds
    several), and each invoice its own (`account`).
12. THE SMALL NUMBERS: the students' "החזר לביצוע" (count, and its "סכום לזיכוי" converted) and "שולם, קבלה לטיפול" (count,
    how many have waited a week or more - `late`, from WAIT_LATE_DAYS, the page's own - and the days the oldest has waited,
    from the date the page counts from; QA 03.12: one row of 311 days read as a queue ten months behind, beside 13 of a day
    or two); the books' gaps and the charges typed with VAT, laid by `merge` (`with_books`) only from a books part that is
    current - held or missing is said, never a zero, in words true of this card (`BOOKS_HELD_SAID`: the tabs show a held
    part's marks, the card counts none).
13. THE INVOICES ISSUED (07.12, Chava for Pini: "כל חודש כמה יצאו חשבוניות ללקוחות עסקים וכמה לסטודנטים בסיכום
    הפיננסי"): from the books, never from monday - app/desk/invoices.py's rules 1-5, its `series` over this table's months,
    laid by `merge` (`with_books`, `books_invoices`) from the books part shown, held too, with its time, as the two tabs
    show their invoices by month. Per month and side its invoices' count and their sum before VAT as the books hold it
    (`total_excl`: no conversion here, the books know it): "לקוחות עסקיים" the companies' cards and the vouchers' card
    (Defence's: its invoices are invoices to a company, while the companies' tab counts it apart until an Account owns it),
    "סטודנטים" the students' cards; `total` the two. A year's total holds its months, and none (None) when a month of it is
    not in the part's series (a held part of another month). What no cell holds is said under the table, never dropped
    (`apart`, INV_APART): the credits of each side, the cards whose side is not clear, a document with no total before VAT
    (counted, never summed), and one with no date or dated after the current month. A document of a million ₪ or more
    before VAT (cards.OUTLIER; backlog 0351, 16.12) in one of the table's months is in no cell and in none of those lines:
    a line of its own for each side, kind (invoices, credits) and month, with its count and its sum (invoices.py `series`'
    `outliers`; one line per month since the hostile review of 16.12: a line of two months summed both), so a quantity
    typed a thousand times over never passes for a month's invoices. One with no date or after the current month is in
    those two lines, as any document (`outside`: counted, never summed). On Demo and without a database (`off`)
    nothing; a part not computed yet (`none`) or a computation that failed (`error`) says why, never a zero.
14. THE FORECAST ("צפי גבייה לפי חודש", 09.12; Nadav: "את כל הטבלה של הפיגורים לפי לקוח אפשר לשים את זה בטאב של
    הסיכום יחד עם שורה של B2C גם ואז יהיה אפשר לראות צפי הכנסות שלם של החברה"): "עוד צפוי להיגבות" by company and by the
    column its money is expected in (`FORECAST`). A debt past its expected date by how many days, in the companies' aging
    bands (view.age_band: 91+, 61-90, 31-60, 1-30, the oldest first); one not past, in its box of rule 7 (the rest of the
    current month, the next two, later); one with no date, "ללא מועד". A charge to be demanded (rule 8) as if billed on
    time (`projected_due`): its demand day, else the first of its "B2B2C Month", never before today (one whose day passed
    is billed today at the earliest), plus its company's terms (view.due_by_terms; without known terms, that day itself),
    so never past due; with neither date, "ללא מועד". The students' row is the vouchers' money (rule 9) by Nadav's word of
    09.12, "סטודנטים בסטטוס אושר ממתין לתשלום עד סוף החודש, סטודנטים בסטטוס בטיפול מטה עד סוף החודש הבא"
    (`VOUCHERS_DUE`): the last part's cell is the vouchers' money less the others', so the row is that figure to the
    agora. Vouchers not in (not ok, or a month cut): the row says why, and holds no money. Each company's cells sum to its
    `expected`, its past-due cells to its "עבר המועד"; the companies' and the students' cells to "עוד צפוי להיגבות"
    (tests hold each). A company's line opens to its invoices (each with its `col`) and its charges to be demanded
    (`to_be_lines`), each in its column. The columns are the same every day, their months' names the day's.
15. THE MONTH CUT (09.12; Nadav: "צריך להוסיף אפשרות לחתוך לפי חודשים (לפי תאריך שיצאה החשבונית)"): `cut`, the first and
    the last month chosen of the table's, and the whole part built again over them, on the server (app/desk/routes.py
    GET /api/desk/summary, from the reading the page shows; the page never adds). A charge is in when its month is - rule
    2: its "מועד דרישת תשלום", the day its invoice went out, else its "B2B2C Month"; a charge of no month is in no cut.
    Revenue, the debts, the boxes and their runs, the companies, the forecast, "עוד יידרש" and the months table are those
    charges'; the revenue is every month of the cut (both years' when it spans two), and "החודש עד כה" only when the
    current month is one of them (else None). The students' money is of the payments of those months by their "תאריך
    תקבול" - they have no invoice date in monday - and that is said under the revenue. The vouchers have no month at all:
    out of a cut (`state` "cut"), said where they stand. The books' invoices issued (rule 13) are laid over the cut's
    months, by `with_books`. Nothing outside the table's months, and no line outside the table, in a cut.
16. THE MONTH'S REVENUE REPORT (08.12, Chava's "סיווג הכנסות במנדיי 11.26"; on main since 09.12, Pini's priority):
    app/desk/revenue.py, its docstring the rules, laid by `with_books` as `month_report` from the books part shown (never
    `revenue`, the year's figure); of the whole desk, its month its own, so never in a month cut (rule 15). At its head
    since slice 2 (09.12, ADR-0206), Chava's part א, the profit and loss by account from the ledger: app/desk/revenue_pl.py,
    its docstring the rules - the part's state as `pl`, each month's lines on its month in `by_month`.
17. THE BOOKS' REVENUE ("הכנסות 2026 לפי חשבשבת", 15.12; Nadav: "תוסיף בראש הלשונית את סך ההכנסות מחשבשבת ואם אפשר
    שאיפשהו יופיעו המונחים"), beside the year's revenue: the same documents as rule 16's report, by the same rules - each
    month's "סה"כ" of its split by customer type, the invoices less the credits before VAT as the books hold them
    (revenue.py rules 1-3, 6), every side, "לא ברור" too - summed over the year's months (a cut's: its months), and the
    current month's ("החודש עד כה") when it is one of them. Laid by `with_books` from the books part shown, held too, with
    its time (`books_year`), a month cut included (rule 15: over its months, from the same report, never sent whole). A
    month the part does not hold leaves no total (None, said): never a sum that passes for the year without it. Not per
    company: a document's customer is an Account's name (revenue.py rule 5), never the account a company is chosen by, so
    the page leaves the figure off with a company chosen. It is the accounting count (by the document's date, paid or
    not), beside the year's revenue's two others: the companies' by their demand month, the students' by what came in
    (rule 3) - each card says its own basis in a line (`revenue_basis`, `revenue_books_basis`), and the legend says the
    four words (`BASES`: those three, and "תזרים", which no figure on the tab is). What it says beside its time (the hostile
    review of 15.12): the part's reasons, then BYR_HELD_SAID only beside a total it shows; a part computed before the current
    month began has no total (BYR_MONTHS_SAID), never "the last whole copy's sum is shown"; "שאר המסך מעודכן" only beside a
    current part; and never the marks' window note (books.NOTES: the students' marks end with their year, this figure
    counts the students' documents of any year). It differs from "חשבוניות שהופקו לפי חודש", whose table leaves the credits
    and the unclear cards out, and the legend says so. It counts a document of a million ₪ or more before VAT, which that
    table says apart (rule 13), and says how many it holds and their net under it (`big`, BYR_BIG: the hostile review of
    16.12 - a typing error and the credit undoing it in two months moved a cut's figure by their size, and nothing said
    so).
18. THE BILLING FORECAST ("צפי חיובים לפי חודש", 16.12; Nadav: "להוסיף בחשבונאי צפי לחודש של מה שאין לו עדיין סכומים
    כמה כאלה יהיו ללקוח"): the charges not billed yet, by company and by the column of their month (rule 2) against the
    current one (`BILL_COLUMNS`: a month already past, the current month, the next two, later, none). In each cell the
    money of rule 8's charges to be demanded (`money`, `count`) and how many charges not billed yet have no amount typed
    (`no_amount`: the very charges the note `no_amount` counts - "בספירת תלמידים" and "ממתין לסכום" mostly, read live
    16.12 - counted, never summed). Each company's cells sum to its "עוד יידרש" and to its note's count, and the
    companies' to the part's (tests hold each). A company's line opens to its charges (`bill.lines`), each in its column
    with its name and its "מצב חיוב" read by its index (`bill_chip`: a label renamed in monday is still its word; the
    review of 16.12). A charge not billed yet in "חריג, לבדיקה" with an amount is in no cell, as in rule 8, and is said
    under the table (`bill.said`). In a month cut, the cut's months only (rule 15).

THE TWO SUB-TABS (16.12; Pini, through Nadav: "כרגע העמוד סיכום מבלבל תזרים וסיכום חשבונאי"; Nadav: "להפריד מה שיש לשני
תת טאבים, אחד זה חשבונאי אחד תזרים ... לא לכתוב מאנדיי או חשבשבת - זה לא רק או רק"). The page draws the part in two,
"חשבונאי" (what was billed and issued, in the month it belongs to, and what is still to be billed: rules 3, 13, 16-18) and
"תזרים" (what is owed and when it is expected to come in: rules 4-10 and 14), each its own figures, tables and small
numbers, the company and the month cut above both; the months table is drawn twice, its revenue in the first and its
debts in the second (`months_debts`). Nothing in the part is computed for one of them alone: the split is the page's.
The words name neither monday nor the books: each sub-tab holds both (`SUBS`).

THE NOTES. What no sum holds, or holds otherwise, is counted (`notes`) and said under the figure it qualifies (`notes_said`,
{part: [sentences]} for "revenue", "debts" and "expected": the spec's rule 4, said under its own part; QA 03.12: one grey
paragraph at the foot of the tab held them all, a screen below the figures), for all companies and for each - a company
chosen reads its own. What the tab already says elsewhere is counted and not said again: an invoice with no number ("ללא
מספר" on its row), an expected date that is the demand day (`no_terms`, in its box and beside the past due), a row outside
the table (its line under the table, with its count).

A FAILURE of this module is its part's alone: `not_built` (state "error", its sentence), logged by class in view.py,
never `view_error` for the two tabs.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Optional

from ..recon.cards import OUTLIER
from . import cohorts as ch
from . import revenue as rv
from . import revenue_pl as rpl
from .b2b_books import MONTH
from .dismissals import B2B_MARK_KINDS, MARK_KINDS
from .view import (AGE_BANDS, B2B_STATES, B2C_STATES, B_BILLED, B2B_PAY, BILLABLE, BILLING, BOOKS_ERA_SAID, BOOKS_LIST_TITLE,
                   BOOKS_UNCLEAR_TITLE, BP_PAID, BP_PARTIAL, BP_UNPAID, HE_MONTHS, LEGEND_TITLES, NO_ACCOUNT, NO_TERMS,
                   PAST_DUE_BANDS, RECEIPT_QUEUE_LABEL, TERMS_DAYS, VAT_RATE, ZERO, _dsum, _q, _quoted, age_band, day,
                   due_by_terms)

CENT = Decimal("0.01")
# the table's first month, ever (rule 1): the desk's window starts with January 2026 (the spec's 4.5; B2B Charge's first
# charge is of 27.11.2025, and what comes before it is said apart, "לפני 2026")
FIRST_MONTH = "2026-01"
# from a week on, a receipt's wait is late (rule 12): the page's own WAIT_LATE_DAYS (frontend/finance.js), held equal by a
# test, so the count on the card is the number of red marks in the list it opens
WAIT_LATE_DAYS = 7
# The boxes of "מתי החובות צפויים להיכנס", in their order (app/desk/usage.py SUMMARY_BOXES holds the same, by a test)
BUCKETS = ("late", "m0", "m1", "m2", "later", "no_date")
# what the months table says apart, under its totals: a month before the table, after the current month, or none
OUTSIDE = ("earlier", "later", "no_month")
# the companies' states not billed yet: to be demanded (rule 8)
TO_BE_STATES = ("to_bill", "planned", "pending")
# rule 14: the forecast's columns, in their order - past due by days, the oldest first (view.PAST_DUE_BANDS reversed),
# then the boxes ahead of rule 7, then no date
PAST_COLUMNS = tuple(reversed(PAST_DUE_BANDS))
FORECAST = PAST_COLUMNS + ("m0", "m1", "m2", "later", "no_date")
# rule 14: the column each counted part of the vouchers is expected in (Nadav 09.12) - a key for every VOUCHERS_COUNTED
VOUCHERS_DUE = {"approved": "m0", "hq": "m1"}
# rule 9: the parts of the students by cohort that are in what is expected - the voucher approved, or at the ministry's
# head office (Chava 07.12, Nadav 09.12); "הוגש – ממתין להחלטה" is apart, with the parts not submitted
VOUCHERS_COUNTED = ("approved", "hq")
# how a debt was counted (an invoice's `partial`): "" unpaid, the balance of a partly paid charge, or its whole amount
PARTIAL_WORDS = ("", "balance", "unknown")
# rule 18: the billing forecast's columns, in their order - a charge's month (rule 2) already past, the current month,
# the next two, later, and no month at all
BILL_COLUMNS = ("past", "m0", "m1", "m2", "later", "no_month")
# the "מצב חיוב" labels a charge not billed yet holds, said beside its line as monday has them (rule 18, `bill_chip`)
BILL_LABELS = tuple(BILLING[k] for k in BILLABLE)

# ---------------------------------------------------------------- the words (the page draws them as sent)
TAB_WORD = "סיכום"
ALL_COMPANIES = "כל החברות"
NO_COMPANY = "ללא חברה"            # the companies' tab's own word for a charge with no company (view.build_b2b)
DEBTS_WORD = "חובות לקוחות"
LATE_SAID = "עבר המועד"
DUE_WORD = "מועד העברה צפוי"
TO_BE_WORD = "עוד יידרש"
EXPECTED_WORD = "עוד צפוי להיגבות"
VOUCHERS_WORD = "שוברים"
VOUCHERS_APART_WORD = "שוברים שלא נכללו"   # rule 9: the parts not counted, said under "עוד צפוי להיגבות" (Chava 07.12)
# rule 14: the forecast's heading, its two groups of columns and the students' row
FORECAST_WORD = "צפי גבייה לפי חודש"
FC_PAST_WORD = "עבר המועד, לפי ימים"
FC_AHEAD_WORD = "צפוי להיכנס"
FC_STUDENTS_WORD = "סטודנטים - שוברים"
FC_TO_BE_WORD = "לחיוב"
# rule 18: the billing forecast's heading, its column of the months already past, and what a cell says of the charges
# with no amount yet ("3 ללא סכום")
BILL_WORD = "צפי חיובים לפי חודש"
BILL_PAST_WORD = "מחודשים שעברו"
NO_AMOUNT_WORD = "ללא סכום"
# beside a line of the billing forecast whose "מצב חיוב" is empty (the desk check of 16.12 read a line with no word as a
# state the page had missed); the companies' tab holds such a charge in "ממתין לנתונים"
BILL_NO_STATE_WORD = "ללא מצב חיוב"
# rule 15: the month cut - its select, "every month", the revenue's name in a cut, and what a cut says of the students'
# money and of the vouchers
CUT_WORD = "חודש החשבונית"
CUT_ALL_WORD = "כל החודשים"
CUT_REVENUE_WORD = "הכנסות בחודשים שנבחרו"
CUT_TOTAL_WORD = "בחודשים שנבחרו"   # after a year's total line in a cut (year_total_label)
CUT_STUDENTS_SAID = "סטודנטים: התקבולים לפי תאריך התקבול וההחזרים לפי תאריך ההחזר, כי אין להם תאריך חשבונית במאנדיי."
VOUCHERS_CUT_SAID = "השוברים לא נכללים כשנבחר %s: אין להם תאריך חשבונית." % CUT_WORD
LATE_BOX, LATER_BOX, NO_DATE_BOX = "כבר עבר", "מאוחר יותר", "ללא מועד"
NO_MONTH_WORD = "ללא חודש"
NO_REF_WORD = "ללא מספר"
# how much of the past due, or of a box, has an expected date that is the demand day for want of terms (rule 5): written
# after "מזה" and an amount, and as a box's line, so the companies' chip NO_TERMS ("אין תנאי תשלום") in another form; the
# legend holds both under one entry
NO_TERMS_SHORT = "בלי תנאי תשלום"
# the books' card: the documents of the list view.BOOKS_UNCLEAR_TITLE, under a word a small card can hold
BOOKS_UNCLEAR_WORD = "מסמכים שלא ברור של מי הם"
VAT_SAID = 'כל הסכומים ללא מע"מ'
# said when the vouchers are not in "עוד צפוי להיגבות" (the cohorts part could not be read or computed)
VOUCHERS_NOT_IN = "השוברים לא נכללו בסכום, כי התצוגה %s לא מוצגת בקריאה הזו." % _q(ch.VIEW_WORD)
# said in the tab when its own computation failed (view.py `_summary_of`): a fault of the server's. The tab itself is
# drawn and chosen, so it says what is missing, never that the tab is (the review of 02.12)
CRASHED_SAID = ("לא ניתן להציג את המספרים של %s: החישוב שלהם נכשל. יש לפתוח פנייה בפורטל אנליזה לבדיקת התקלה בשרת. שתי הלשוניות "
                "האחרות מוצגות כרגיל." % _q(TAB_WORD))
# what the books' card says after a held part's reasons: books.HELD_SAID ("מוצגים הסימונים...") is true beside the tabs'
# lists, where it is drawn, and not on this card, which counts nothing of a held part (the review of 02.12)
BOOKS_HELD_SAID = ("הסימונים לא נספרים כאן עד שההשוואה לחשבשבת תהיה עדכנית. בשתי הלשוניות מוצגים הסימונים והרשימות "
                   "מהעותק השלם האחרון.")
# rule 13: the invoices issued, by month (07.12, Chava for Pini). Its heading and its two words of a side's columns
INV_TITLE = "חשבוניות שהופקו לפי חודש"
INV_COUNT = "חשבוניות"
INV_MONEY = "סכום"
# what the part says after its reasons (books.said): shown held, as the tabs' invoices by month; none, said
INV_HELD_SAID = "מוצגות החשבוניות מהעותק השלם האחרון."
INV_NONE_SAID = "לכן אין כאן חשבוניות מהספרים."
INV_FAILED_SAID = "לא הצלחנו לחשב עכשיו את החשבוניות מעותק נתוני חשבשבת. שאר המסך מעודכן."
INV_NOT_YET_SAID = "אין עדיין חישוב של החשבוניות מעותק נתוני חשבשבת."
# rule 16: the month's revenue report (08.12, Chava), what the part says after its reasons, as the invoices' (books.said)
REV_HELD_SAID = "מוצג הדוח מהעותק השלם האחרון."
REV_NONE_SAID = "לכן אין כאן דוח הכנסות מהספרים."
REV_FAILED_SAID = "לא הצלחנו לחשב עכשיו את דוח ההכנסות מעותק נתוני חשבשבת. שאר המסך מעודכן."
REV_NOT_YET_SAID = "אין עדיין חישוב של דוח ההכנסות מעותק נתוני חשבשבת."
# rule 17: the books' revenue, what its card says after its reasons (books.said), as the report's
BYR_HELD_SAID = "מוצג הסכום מהעותק השלם האחרון."
BYR_NONE_SAID = "לכן אין כאן סכום מהספרים."
BYR_FAILED_SAID = "לא הצלחנו לחשב עכשיו את ההכנסות מעותק נתוני חשבשבת."
BYR_REST_FRESH_SAID = "שאר המסך מעודכן."   # only beside a part that is current (the review of 15.12)
BYR_NOT_YET_SAID = "אין עדיין חישוב של ההכנסות מעותק נתוני חשבשבת."
BYR_MONTHS_SAID = "החישוב האחרון מעותק נתוני חשבשבת נעשה לפני החודש הנוכחי, ולכן אין כאן סכום עד החישוב הבא."
# rule 17: the four ways of counting the tab's words name, each a legend term (summary_legend): the companies' revenue by
# their demand month, the students' by what came in, the books' by the document's date, and the cash flow none of them is
BASIS_DEMAND = "לפי מועד דרישת תשלום"
BASIS_RECEIPTS = "תקבולים"
BASIS_BOOKS = "חשבונאי"
BASIS_CASH = "תזרים"
BASES = (BASIS_DEMAND, BASIS_RECEIPTS, BASIS_BOOKS, BASIS_CASH)
# THE TWO SUB-TABS (16.12): their keys, in the page's order, and their names - the last two ways of counting (the page's
# SUM_SUBS holds the same keys, and the usage events carry the key as their `st`)
SUBS = (("accounting", BASIS_BOOKS), ("cash", BASIS_CASH))
# each side of the table and the parts of the books it holds (app/desk/invoices.py SERIES_PARTS)
INV_SIDES = {"b2b": ("companies", "vouchers"), "students": ("students",)}
# what no cell holds, said under the table in this order, each a sentence with its count (the page adds its money after a
# colon): {key: (the parts, what is counted, (one, many))}. "זיכוי", never "חשבונית זיכוי" (the page's word, a retired term)
INV_OUT = "מחוץ לטבלה"
# a document of cards.OUTLIER or more before VAT, in the words of its lines under the table (a million: OUTLIER, a test
# holds the two together)
INV_BIG = "של מיליון ₪ ומעלה"
# the outliers' fields of INV_APART: (the count's field in the series' `outliers`, its money's)
INV_OUTLIER_FIELDS = {"outliers": ("count", "total_excl"), "outlier_credits": ("credits", "credits_excl")}
# rule 17: the books' revenue counts them, and says how many and their net under it, the page adding the money after a
# colon (one, many)
BYR_BIG = ("הסכום כולל מסמך אחד %s, שמתחת לטבלה %s בשורה משלו" % (INV_BIG, _q(INV_TITLE)),
           "הסכום כולל %%d מסמכים %s, שמתחת לטבלה %s בשורות משלהם, נטו" % (INV_BIG, _q(INV_TITLE)))
INV_APART = {
    "credits_b2b": (INV_SIDES["b2b"], "credits", ("זיכוי אחד ללקוחות עסקיים, %s" % INV_OUT,
                                                  "%%d זיכויים ללקוחות עסקיים, %s" % INV_OUT)),
    "credits_students": (INV_SIDES["students"], "credits", ("זיכוי אחד לסטודנטים, %s" % INV_OUT,
                                                            "%%d זיכויים לסטודנטים, %s" % INV_OUT)),
    "unclear": (("unclear",), "count", ("חשבונית אחת בכרטיס שלא ברור של מי הוא, %s" % INV_OUT,
                                        "%%d חשבוניות בכרטיסים שלא ברור של מי הם, %s" % INV_OUT)),
    "credits_unclear": (("unclear",), "credits", ("זיכוי אחד בכרטיס שלא ברור של מי הוא, %s" % INV_OUT,
                                                  "%%d זיכויים בכרטיסים שלא ברור של מי הם, %s" % INV_OUT)),
    # a document of a million ₪ or more before VAT (cards.OUTLIER; backlog 0351, 16.12): out of every cell and every line
    # above, here with its months (`INV_OUTLIER_FIELDS`), each side and kind its own line, so the sum it would have taken is
    # read whole and nothing passes for a month's invoices that a typing error made
    "outliers_b2b": (INV_SIDES["b2b"], "outliers", ("חשבונית אחת %s ללקוחות עסקיים, %s" % (INV_BIG, INV_OUT),
                                                    "%%d חשבוניות %s ללקוחות עסקיים, %s" % (INV_BIG, INV_OUT))),
    "outlier_credits_b2b": (INV_SIDES["b2b"], "outlier_credits", ("זיכוי אחד %s ללקוחות עסקיים, %s" % (INV_BIG, INV_OUT),
                                                                  "%%d זיכויים %s ללקוחות עסקיים, %s" % (INV_BIG, INV_OUT))),
    "outliers_students": (INV_SIDES["students"], "outliers", ("חשבונית אחת %s לסטודנטים, %s" % (INV_BIG, INV_OUT),
                                                              "%%d חשבוניות %s לסטודנטים, %s" % (INV_BIG, INV_OUT))),
    "outlier_credits_students": (INV_SIDES["students"], "outlier_credits",
                                 ("זיכוי אחד %s לסטודנטים, %s" % (INV_BIG, INV_OUT),
                                  "%%d זיכויים %s לסטודנטים, %s" % (INV_BIG, INV_OUT))),
    "outliers_unclear": (("unclear",), "outliers", ("חשבונית אחת %s בכרטיס שלא ברור של מי הוא, %s" % (INV_BIG, INV_OUT),
                                                    "%%d חשבוניות %s בכרטיסים שלא ברור של מי הם, %s" % (INV_BIG, INV_OUT))),
    "outlier_credits_unclear": (("unclear",), "outlier_credits",
                                ("זיכוי אחד %s בכרטיס שלא ברור של מי הוא, %s" % (INV_BIG, INV_OUT),
                                 "%%d זיכויים %s בכרטיסים שלא ברור של מי הם, %s" % (INV_BIG, INV_OUT))),
    # the unclear cards' too: their line counts an invoice with no amount and sums none for it (the hostile review of 07.12)
    "no_total": (INV_SIDES["b2b"] + INV_SIDES["students"] + ("unclear",), "no_total_excl",
                 ('מסמך אחד בלי סכום ללא מע"מ בעותק נתוני חשבשבת: נספר, ולא בסכום',
                  '%d מסמכים בלי סכום ללא מע"מ בעותק נתוני חשבשבת: נספרו, ולא בסכום')),
    "undated": (("companies", "vouchers", "students", "unclear"), "undated",
                ("מסמך אחד בלי תאריך בעותק נתוני חשבשבת, ולכן לא באף חודש",
                 "%d מסמכים בלי תאריך בעותק נתוני חשבשבת, ולכן לא באף חודש")),
    "later": (("companies", "vouchers", "students", "unclear"), "later",
              ("מסמך אחד בתאריך אחרי החודש הנוכחי, ולכן לא באף חודש",
               "%d מסמכים בתאריך אחרי החודש הנוכחי, ולכן לא באף חודש")),
}


def ex_vat(x: Decimal) -> Decimal:
    """An amount that includes VAT, before it: divided by VAT_RATE once, to the agora, half up (rule: one conversion)."""
    return (Decimal(x) / VAT_RATE).quantize(CENT, rounding=ROUND_HALF_UP)


def month_key(d: date) -> str:
    return "%04d-%02d" % (d.year, d.month)


def month_after(key: str, n: int = 1) -> str:
    """The month n months after `key` ("2026-12", 1 is "2027-01")."""
    y, m = int(key[:4]), int(key[5:7]) - 1 + n
    return "%04d-%02d" % (y + m // 12, m % 12 + 1)


def month_label(key: str) -> str:
    """"2027-01" as the desk says a month: "ינואר 2027" (view.b2c_periods' words)."""
    return "%s %d" % (HE_MONTHS[int(key[5:7]) - 1], int(key[:4]))


def table_months(today: date) -> list[str]:
    """The months of the table (rule 1): from January of the year before the desk's day - never before FIRST_MONTH - to the
    current month. A desk day before FIRST_MONTH (none in production) has its own year's months only."""
    now = month_key(today)
    first = max("%04d-01" % (today.year - 1), FIRST_MONTH)
    if first > now:
        first = "%04d-01" % today.year
    out = [first]
    while out[-1] < now:
        out.append(month_after(out[-1]))
    return out


def charge_month(row: dict) -> str:
    """A charge's month (rule 2): its demand day's, else its "B2B2C Month" when that is a month, else ""."""
    if row.get("demand"):
        return str(row["demand"])[:7]
    month = str(row.get("month") or "").strip()
    return month if MONTH.fullmatch(month) else ""


def where_of(month: str, months: list[str]) -> str:
    """Where a month stands against the table: "table", "earlier", "later", or "no_month"."""
    if not month:
        return "no_month"
    if month < months[0]:
        return "earlier"
    return "later" if month > months[-1] else "table"


def due_bucket(due_iso: str, today: date) -> str:
    """The box of an expected date (rule 7)."""
    due = day(due_iso)
    if due is None:
        return "no_date"
    if due < today:
        return "late"
    now = month_key(today)
    return {now: "m0", month_after(now, 1): "m1", month_after(now, 2): "m2"}.get(month_key(due), "later")


def bill_column(month: str, today: date) -> str:
    """The billing forecast's column of a charge's month (rule 18): before the current month "past", the current one and
    the next two by their boxes' keys (rule 7's "m0".."m2"), after them "later", and no month "no_month"."""
    if not month:
        return "no_month"
    now = month_key(today)
    if month < now:
        return "past"
    return {now: "m0", month_after(now, 1): "m1", month_after(now, 2): "m2"}.get(month, "later")


def bill_labels(today: date) -> dict[str, str]:
    """Each billing column's label (rule 18): the three months by name and year, as the boxes' (bucket_labels)."""
    boxes = bucket_labels(today)
    return {"past": BILL_PAST_WORD, "m0": boxes["m0"], "m1": boxes["m1"], "m2": boxes["m2"], "later": LATER_BOX,
            "no_month": NO_MONTH_WORD}


def fc_column(due_iso: str, today: date) -> str:
    """The forecast's column of an expected date (rule 14): past it, the companies' aging band of its days; else its box
    of rule 7 (the rest of the current month, the next two, later); no date, "no_date"."""
    box = due_bucket(due_iso, today)
    return age_band(due_iso, today) if box == "late" else box


def projected_due(row: dict, today: date) -> tuple[str, bool]:
    """(the expected date of a charge not billed yet, as if billed on time; whether its company's terms counted it) - rule
    14: its demand day, else the first of its "B2B2C Month", never before today, then view.due_by_terms by its company's
    terms (without known terms, that day itself). ("", False) with neither date."""
    demand = day(row.get("demand"))
    if demand is None:
        month = str(row.get("month") or "").strip()
        if MONTH.fullmatch(month):
            demand = date(int(month[:4]), int(month[5:7]), 1)
    if demand is None:
        return "", False
    due, by_terms = due_by_terms(max(demand, today), (row.get("account_terms") or "").strip())
    return (due.isoformat() if due else ""), by_terms


def cut_of(first: str, last: str, today: date) -> tuple[str, str]:
    """Rule 15: (first, last) when both are months of the table and the first is not after the last; else ValueError."""
    months = table_months(today)
    if first not in months or last not in months or last < first:
        raise ValueError("bad_cut")
    return first, last


def debt_of(row: dict) -> tuple[Decimal, str]:
    """(a charge's debt before VAT, how it was counted: "" its open money, "balance" a partly paid remainder, "unknown" the
    whole amount of a partly paid charge whose paid amount is not typed) - rule 4. A charge that owes nothing: (0, "").
    The money is always the row's `open_money`, the companies' own, so "חובות לקוחות" is their "יתרה פתוחה" to the agora."""
    if row.get("billing_idx") != B_BILLED:
        return ZERO, ""
    if row["bucket"] == "unpaid":
        return row["open_money"], ""
    if row["bucket"] == "partial":
        if row.get("balance") is not None:
            return row["open_money"], "balance"
        if row.get("paid_so_far") is None and row.get("amount_known"):
            return row["open_money"], "unknown"
    return ZERO, ""


def bucket_labels(today: date) -> dict[str, str]:
    """Each box's label: its words, and a month's name and year for the three months (Pini's "ינואר 2027")."""
    now = month_key(today)
    return {"late": LATE_BOX, "m0": month_label(now), "m1": month_label(month_after(now, 1)),
            "m2": month_label(month_after(now, 2)), "later": LATER_BOX, "no_date": NO_DATE_BOX}


def outside_labels(today: date) -> dict[str, str]:
    """The lines under the table: before its first year (in January 2027, "לפני 2026": 2025 is never added to 2026), after
    the current month, of no month."""
    return {"earlier": "לפני %d" % int(table_months(today)[0][:4]), "later": "אחרי %s" % month_label(month_key(today)),
            "no_month": NO_MONTH_WORD}


def year_total_label(year: int, cut: bool = False) -> str:
    """A year's total line in the table: 'סה"כ 2026'; in a month cut (rule 15) the sum of the months chosen in that year
    only, so said: 'סה"כ 2026 בחודשים שנבחרו' (the hostile review of 09.12: under the year's own label it read as the
    year's total)."""
    return 'סה"כ %d' % year + (" " + CUT_TOTAL_WORD if cut else "")


def terms_said(terms: str) -> tuple[str, bool]:
    """(what the summary says of a company's terms, whether its expected dates are counted by them): a known term as it
    is; none, "אין תנאי תשלום"; "אחר" or a word the desk does not know as monday has it - its dates are the demand days."""
    terms = (terms or "").strip()
    if terms in TERMS_DAYS:
        return terms, True
    return (terms or NO_TERMS), False


# ---------------------------------------------------------------- one row's facts, once
def account_missing(row: dict) -> bool:
    """A charge that names an account the reading did not return (deleted, moved, or out of the reader's sight): view.build_b2b
    keeps its id and names it "ללא חברה". Read off the row as build_b2b wrote it: an account it returned has its terms, or
    is marked as having none (`account_no_terms`); one it did not return has neither (rule 11)."""
    return (row["account_id"] != NO_ACCOUNT and not row.get("account_no_terms")
            and not (row.get("account_terms") or "").strip())


def _facts(brows: list[dict], months: list[str], today: date) -> list[dict]:
    """Each live charge (not "בוטל") with what the summary reads of it: its company (rule 11), its month and where that
    stands against the table, its revenue (or None), its debt and how, its box, whether that box's date is its demand day
    for want of terms (`no_terms`, rule 5), and whether it is to be demanded, has no amount (billed or not), or is in
    "חריג, לבדיקה" before it was billed."""
    out = []
    for r in brows:
        if r["bucket"] == "cancelled":
            continue
        month = charge_month(r)
        debt, how = debt_of(r)
        billed = r["billing_idx"] == B_BILLED
        to_be = r["state"] in TO_BE_STATES and r["amount_known"]
        pdue, pby = projected_due(r, today) if to_be else ("", False)
        out.append({"row": r, "key": NO_ACCOUNT if account_missing(r) else r["account_id"], "month": month,
                    "where": where_of(month, months),
                    "revenue": r["amount"] if billed and r["amount_known"] else None,
                    "debt": debt, "how": how, "is_debt": debt != 0,
                    "bucket": due_bucket(r["due"], today) if debt != 0 else "",
                    # an expected date that is the demand day: view.due_by_terms leaves `terms` empty when it did not count
                    "no_terms": debt != 0 and bool(r["due"]) and not r["terms"],
                    "to_be": to_be, "to_be_money": r["amount"] if to_be else ZERO,
                    # rule 14: the forecast's column - a debt's by its expected date, a charge to be demanded's by the date
                    # it would have billed on time (`pdue`, and its company's terms when they counted it)
                    "col": fc_column(r["due"], today) if debt != 0 else fc_column(pdue, today) if to_be else "",
                    "pdue": pdue, "pterms": (r.get("account_terms") or "").strip() if pby else "",
                    # rule 18: the billing forecast's column, of a charge to be demanded or not billed yet with no amount
                    "bill": bill_column(month, today) if to_be or not (r["amount_known"] or billed) else "",
                    "no_amount": not r["amount_known"] and not billed,
                    "no_amount_billed": not r["amount_known"] and billed,
                    "status_unknown": billed and "status_unknown" in r["flags"],
                    "exception_not_billed": r["state"] == "exception" and not billed and r["amount_known"]})
    return out


def _cell(rows: list[dict], field: str = "debt") -> dict:
    return {"money": _dsum(f[field] for f in rows), "count": len(rows)}


def _box(debts: list[dict]) -> dict:
    """A box's debts, and how much of them has an expected date that is the demand day for want of terms (rule 7)."""
    return dict(_cell(debts), no_terms=_cell([f for f in debts if f["no_terms"]]))


def _buckets(debts: list[dict]) -> dict[str, dict]:
    return {k: _box([f for f in debts if f["bucket"] == k]) for k in BUCKETS}


def _ranges(boxes: dict[str, dict]) -> dict[str, dict]:
    """Every contiguous run of boxes, "<first>:<last>" with first <= last, summed from the boxes."""
    out = {}
    for i, first in enumerate(BUCKETS):
        for last in BUCKETS[i:]:
            run = BUCKETS[i:BUCKETS.index(last) + 1]
            out["%s:%s" % (first, last)] = {"money": _dsum(boxes[k]["money"] for k in run),
                                            "count": sum(boxes[k]["count"] for k in run)}
    return out


def _invoice(f: dict, today: date) -> dict:
    r = f["row"]
    due = day(r["due"])
    # `account`: the company the invoice opens in the companies' tab - its own, which "ללא חברה" may hold several of
    return {"id": r["id"], "account": r["account_id"], "ref": r["invoice"], "month": f["month"],
            "month_label": month_label(f["month"]) if f["month"] else NO_MONTH_WORD,
            "money": f["debt"], "whole": r["amount"], "partial": f["how"], "due": r["due"], "terms": r["terms"],
            "days_late": (today - due).days if due and due < today else None, "bucket": f["bucket"],
            "col": f["col"], "state": r["state"]}


def _to_be_line(f: dict) -> dict:
    """A charge to be demanded as the forecast opens its company (rule 14): its month, its amount, the date it is expected
    by as if billed on time (with the terms that counted it, "" when none did), and its column."""
    r = f["row"]
    return {"id": r["id"], "account": r["account_id"], "month": f["month"],
            "month_label": month_label(f["month"]) if f["month"] else NO_MONTH_WORD, "money": f["to_be_money"],
            "due": f["pdue"], "terms": f["pterms"], "col": f["col"], "state": r["state"]}


def _fc_cells(facts: list[dict]) -> dict:
    """The forecast's cells of a set of charges (rule 14): {column: {money, count}} for every column of FORECAST - a debt's
    money, or the amount of a charge to be demanded - so they sum to its debts and what is to be demanded."""
    out = {k: {"money": ZERO, "count": 0} for k in FORECAST}
    for f in facts:
        if f["is_debt"] or f["to_be"]:
            cell = out[f["col"]]
            cell["money"] += f["debt"] if f["is_debt"] else f["to_be_money"]
            cell["count"] += 1
    return out


def _bill_cells(facts: list[dict]) -> dict:
    """The billing forecast's cells of a set of charges (rule 18): {column: {money, count, no_amount}} for every column of
    BILL_COLUMNS - the amounts and the count of the charges to be demanded (rule 8), and how many charges not billed yet
    have no amount - so they sum to its "עוד יידרש" and to its note `no_amount`."""
    out = {k: {"money": ZERO, "count": 0, "no_amount": 0} for k in BILL_COLUMNS}
    for f in facts:
        if f["to_be"]:
            out[f["bill"]]["money"] += f["to_be_money"]
            out[f["bill"]]["count"] += 1
        elif f["no_amount"]:
            out[f["bill"]]["no_amount"] += 1
    return out


def bill_chip(idx: str) -> str:
    """The word beside a line of the billing forecast (rule 18): its "מצב חיוב" read by its index, as the desk reads every
    status (view._check_label: a label renamed in monday is counted as drift and still read by its index; the review of
    16.12 found a renamed "ממתין לסכום" called "חריג, לבדיקה" here while it was counted in its cell) - the desk's own word
    of one of the four a charge not billed yet holds (`BILL_LABELS`), every one a term of the legend; an index the desk
    does not know is its state's, "חריג, לבדיקה"; none set says so, `BILL_NO_STATE_WORD` (the desk check of 16.12: a line
    with no word beside it read as a state the page had missed). Never a word of the board the legend does not define."""
    if idx in BILLABLE:
        return BILLING[idx]
    return B2B_STATES["exception"]["label"] if idx else BILL_NO_STATE_WORD


def _bill_line(f: dict) -> dict:
    """A charge not billed yet as the billing forecast opens its company (rule 18): its name (the item's, as the companies'
    tab names it: a charge has no invoice number yet, and its name says which course and which part it is - the review of
    16.12: lines of one company in one column read alike), its month, its amount (None when it has none), its "מועד
    דרישת תשלום", its "מצב חיוב" (`bill_chip`), and its column."""
    r = f["row"]
    return {"id": r["id"], "name": r["name"], "account": r["account_id"], "month": f["month"],
            "month_label": month_label(f["month"]) if f["month"] else NO_MONTH_WORD,
            "money": f["to_be_money"] if f["to_be"] else None, "demand": r["demand"], "billing": bill_chip(r["billing_idx"]),
            "col": f["bill"], "state": r["state"]}


def _bill_order(f: dict) -> tuple:
    return (BILL_COLUMNS.index(f["bill"]), f["month"] or "~", f["row"]["demand"] or "~", f["row"]["id"])


def _bill_said(notes: dict) -> list:
    """What the billing forecast says under its table (rule 18): the charges not billed yet that no cell holds, in "חריג,
    לבדיקה" with an amount - the note `exception_not_billed`'s own sentence."""
    return notes_said({"exception_not_billed": notes["exception_not_billed"]})["expected"]


def _fc_order(f: dict) -> tuple:
    return (FORECAST.index(f["col"]), (f["row"]["due"] if f["is_debt"] else f["pdue"]) or "~", f["row"]["id"])


def fc_labels(today: date) -> dict[str, str]:
    """Each column's label (rule 14): the aging band's words ("91+"), a box's (rule 7: a month's name and year)."""
    boxes = bucket_labels(today)
    return {k: AGE_BANDS[k] if k in PAST_COLUMNS else boxes[k] for k in FORECAST}


def _fc_students(vouchers: dict, part: Optional[dict]) -> dict:
    """The forecast's students' row (rule 14): the vouchers' counted parts, each in the column it is expected in
    (VOUCHERS_DUE); the last part's cell is the vouchers' money less the others', so the row is "שוברים" to the agora.
    Vouchers not in: no cells, and their sentence."""
    if vouchers["state"] != "ok":
        return {"state": vouchers["state"], "cells": None, "money": None, "said": vouchers["said"]}
    totals = (part or {}).get("totals") or {}
    cells = {k: ZERO for k in FORECAST}
    left = vouchers["money"]
    for i, k in enumerate(VOUCHERS_COUNTED):
        v = left if i == len(VOUCHERS_COUNTED) - 1 else ex_vat(totals["part_" + k])
        cells[VOUCHERS_DUE[k]] += v
        left -= v
    return {"state": "ok", "cells": cells, "money": vouchers["money"], "said": vouchers["said"]}


MONTH_SUMS = ("b2b", "open", "late")


def _sums(rows: list[dict], keys: tuple = MONTH_SUMS) -> dict:
    return {k: _dsum(x[k] for x in rows) for k in keys}


def _notes(facts: list[dict]) -> dict:
    """What a set of charges holds that no sum holds, or holds otherwise (THE NOTES): counts, for all or one company."""
    debts = [f for f in facts if f["is_debt"]]
    return {
        # an invoice whose expected date is its demand day: its company has no terms the desk counts by (rule 5)
        "terms_missing": sum(1 for f in debts if f["no_terms"]),
        "ref_missing": sum(1 for f in debts if not f["row"]["invoice"]),
        "partial_unknown": sum(1 for f in debts if f["how"] == "unknown"),
        "status_unknown": sum(1 for f in facts if f["status_unknown"]),
        "exception_not_billed": sum(1 for f in facts if f["exception_not_billed"]),
        "no_amount": sum(1 for f in facts if f["no_amount"]),
        "no_amount_billed": sum(1 for f in facts if f["no_amount_billed"]),
    }


def _scope(facts: list[dict], months: list[str], today: date, labels: dict, every_month: bool = False) -> dict:
    """The companies' figures of a set of charges (all of them, or one company's), in the rules above: the year's (its
    revenue, `months_total`), the year before's when the table holds it (`last_year`), and the table's months. In a month
    cut (`every_month`, rule 15) the revenue is every month's of `months`, the year before's too."""
    debts = [f for f in facts if f["is_debt"]]
    to_be = [f for f in facts if f["to_be"]]
    by_month: dict[str, list] = defaultdict(list)
    for f in facts:
        by_month[f["month"]].append(f)
    month_rows = []
    for m in months:
        fs = by_month.get(m, [])
        month_rows.append({"key": m, "label": month_label(m), "year": int(m[:4]),
                           "b2b": _dsum(f["revenue"] for f in fs if f["revenue"] is not None),
                           "open": _dsum(f["debt"] for f in fs if f["is_debt"]),
                           "late": _dsum(f["debt"] for f in fs if f["is_debt"] and f["bucket"] == "late"),
                           "now": m == month_key(today)})
    year = [x for x in month_rows if x["year"] == today.year]
    before = [x for x in month_rows if x["year"] < today.year]
    outside = []
    for key in OUTSIDE:
        fs = [f for f in facts if f["where"] == key and (f["revenue"] is not None or f["is_debt"])]
        outside.append({"key": key, "label": labels[key], "b2b": _dsum(f["revenue"] for f in fs if f["revenue"] is not None),
                        "open": _dsum(f["debt"] for f in fs if f["is_debt"]),
                        "late": _dsum(f["debt"] for f in fs if f["is_debt"] and f["bucket"] == "late"), "count": len(fs)})
    boxes = _buckets(debts)
    dues = sorted(f["row"]["due"] for f in debts if f["row"]["due"])
    invoices = sorted(debts, key=lambda f: (f["row"]["due"] or "~", f["row"]["id"]))
    return {"revenue": _dsum(x["b2b"] for x in (month_rows if every_month else year)),
            "table_count": sum(1 for f in facts if f["revenue"] is not None and f["where"] == "table"),
            "money": _dsum(f["debt"] for f in debts),
            "late": boxes["late"]["money"], "count": len(debts),
            "next_due": dues[0] if dues else "", "next_late": bool(dues) and dues[0] < today.isoformat(),
            "to_be": _dsum(f["to_be_money"] for f in to_be), "to_be_count": len(to_be),
            "boxes": boxes, "months": month_rows, "months_total": _sums(year),
            "last_year": (dict(_sums(before), year=today.year - 1, label=year_total_label(today.year - 1, every_month))
                          if before else None),
            "months_outside": outside,
            "invoices": [_invoice(f, today) for f in invoices], "notes": _notes(facts),
            # rule 14: the forecast's cells, and the charges to be demanded each in its column
            "forecast": _fc_cells(facts), "to_be_lines": [_to_be_line(f) for f in sorted(to_be, key=_fc_order)],
            # rule 18: the billing forecast's cells, and every charge not billed yet that it counts, each in its column
            "bill": {"cells": _bill_cells(facts),
                     "lines": [_bill_line(f) for f in sorted((f for f in facts if f["bill"]), key=_bill_order)]}}


# ---------------------------------------------------------------- the part
def build_summary(srows: list[dict], periods: list[dict], brows: list[dict], cohorts_part: Optional[dict],
                  today: date, cut: Optional[tuple] = None) -> dict:
    """The part `view["summary"]` of a reading's built rows and parts (view.build_view): the rules of this module's
    docstring. `srows` and `periods` are the students' tab's, `brows` the companies' tab's, `cohorts_part` the students by
    cohort; `today` the view's day. `cut` (rule 15): the first and the last month of a month cut, the part of those months
    only (app/desk/routes.py GET /api/desk/summary); ValueError for months that are not the table's."""
    months = table_months(today)
    labels = outside_labels(today)
    if cut is not None:
        cut_from, cut_to = cut_of(cut[0], cut[1], today)
    shown = months if cut is None else [m for m in months if cut_from <= m <= cut_to]
    vouchers = _vouchers(cohorts_part) if cut is None else _vouchers_cut(cohorts_part)
    facts = _facts(brows, months, today)
    if cut is not None:   # rule 15: a charge of a month of the cut; one of no month is in no cut
        facts = [f for f in facts if f["month"] and cut_from <= f["month"] <= cut_to]
    whole = _scope(facts, shown, today, labels, every_month=cut is not None)

    # the students: each month's money of its period (rule 3), converted once per month
    by_period = {p["key"]: p for p in periods if p.get("kind") == "month"}
    student_money = {k: ex_vat(p["money_in"] - p["refunded"]) for k, p in by_period.items()}
    counted: dict[str, int] = defaultdict(int)
    apart_students = {k: ZERO for k in OUTSIDE}   # rule 15: nothing outside the table in a cut
    if cut is None:
        for r in srows:   # a payment once in each place its money is (15.12: a refund by its own month)
            where = {where_of(r.get("month") or "", months)} if r.get("counted") else set()
            if r.get("refunded"):
                where.add(where_of(r.get("refund_month") or "", months))
            for w in where:
                counted[w] += 1
        # what came in with no month less what went back with no month (a refund's month is its payment's without a
        # "תאריך החזר", so the two are the same rows in practice: a row is never without its day of making)
        apart_students = {"earlier": _dsum(v for k, v in student_money.items() if k < months[0]),
                          "later": _dsum(v for k, v in student_money.items() if k > months[-1]),
                          "no_month": ex_vat(_dsum(r["money_in"] for r in srows if not r.get("month"))
                                             - _dsum(r["refunded"] for r in srows if not r.get("refund_month")))}
    month_rows = []
    for m in whole["months"]:
        students = student_money.get(m["key"], ZERO)
        month_rows.append({"key": m["key"], "label": m["label"], "year": m["year"], "b2b": m["b2b"], "students": students,
                           "total": m["b2b"] + students, "open": m["open"], "late": m["late"], "now": m["now"]})
    every = ("b2b", "students", "total", "open", "late")
    months_total = _sums([m for m in month_rows if m["year"] == today.year], every)
    before = [m for m in month_rows if m["year"] < today.year]
    last_year = (dict(_sums(before, every), year=today.year - 1, label=year_total_label(today.year - 1, cut is not None))
                 if before else None)
    outside = [{"key": o["key"], "label": o["label"], "b2b": o["b2b"], "students": apart_students[o["key"]],
                "total": o["b2b"] + apart_students[o["key"]], "open": o["open"], "late": o["late"],
                "count": o["count"] + counted.get(o["key"], 0)} for o in whole["months_outside"]]

    # the companies, each in the same rules (rule 11)
    groups: dict[str, list] = defaultdict(list)
    for f in facts:
        groups[f["key"]].append(f)
    customers = []
    for key, fs in groups.items():
        mine = _scope(fs, shown, today, labels, every_month=cut is not None)
        if not (mine["table_count"] or mine["count"] or mine["to_be_count"] or mine["notes"]["no_amount"]):
            # a company of nothing in the table: no revenue row, no debt, nothing to be demanded, and no charge not billed
            # yet with no amount (rule 18 counts it under its company, so it is listed since 16.12)
            continue
        first = fs[0]["row"]
        said, by_terms = terms_said(first.get("account_terms") or "")
        ids = sorted({f["row"]["account_id"] for f in fs})
        customers.append({
            "key": key, "name": NO_COMPANY if key == NO_ACCOUNT else first.get("account") or NO_COMPANY,
            # the one company it opens in the companies' tab, or "" for "ללא חברה" holding several (its invoices open theirs)
            "opens": ids[0] if len(ids) == 1 else "",
            "terms": (first.get("account_terms") or "").strip(), "terms_said": said, "by_terms": by_terms,
            "revenue": mine["revenue"], "money": mine["money"], "late": mine["late"], "count": mine["count"],
            "next_due": mine["next_due"], "next_late": mine["next_late"],
            "to_be": mine["to_be"], "to_be_count": mine["to_be_count"], "expected": mine["money"] + mine["to_be"],
            "buckets": mine["boxes"],
            "months": [{k: m[k] for k in ("key", "label", "year", "b2b", "open", "late", "now")} for m in mine["months"]],
            "months_total": mine["months_total"], "last_year": mine["last_year"], "months_outside": mine["months_outside"],
            "invoices": mine["invoices"],
            "forecast": mine["forecast"], "to_be_lines": mine["to_be_lines"],
            "bill": dict(mine["bill"], no_amount=mine["notes"]["no_amount"], said=_bill_said(mine["notes"])),
            "notes": mine["notes"], "notes_said": notes_said(mine["notes"]), "_ranges": _ranges(mine["boxes"])})
    customers.sort(key=lambda c: (-c["money"], -c["revenue"], -c["to_be"], c["name"], c["key"]))
    ranges = {"*": _ranges(whole["boxes"])}
    ranges.update({c["key"]: c.pop("_ranges") for c in customers})

    blabels = bucket_labels(today)
    vouchers_in = vouchers["state"] == "ok"
    debts = {"money": whole["money"], "late": whole["late"], "customers": sum(1 for c in customers if c["count"]),
             "invoices": whole["count"]}
    to_be = {"money": whole["to_be"], "count": whole["to_be_count"]}
    # the year's months; in a cut every month of it (rule 15), and "החודש עד כה" only when the desk's month is one of them
    rev = months_total if cut is None else _sums(month_rows, every)
    now_row = month_rows[-1] if month_rows and month_rows[-1]["now"] else None
    revenue = {"total": rev["total"], "b2b": rev["b2b"], "students": rev["students"],
               "month": now_row["total"] if now_row else None}
    revenue.update({o["key"]: {"money": o["total"], "count": o["count"]} for o in outside})
    # the year's edges are counted on their lines under the table (`months_outside`), and here for the record
    notes = dict(whole["notes"], earlier=revenue["earlier"]["count"], later=revenue["later"]["count"],
                 no_month=revenue["no_month"]["count"])
    words = summary_words(today, cut is not None)
    said = notes_said(notes)
    if cut is not None:   # rule 15: the students' money of a cut is by its payment day, said under the revenue
        said["revenue"].append(CUT_STUDENTS_SAID)
    expected = whole["money"] + whole["to_be"] + (vouchers["money"] if vouchers_in else ZERO)
    # rule 14: the forecast, the companies' cells and the students' row, and every column's total
    students_row = _fc_students(vouchers, cohorts_part)
    labels_fc = fc_labels(today)
    forecast = {"columns": [{"key": k, "label": labels_fc[k], "past": k in PAST_COLUMNS} for k in FORECAST],
                "companies": whole["forecast"], "students": students_row,
                "total": {k: whole["forecast"][k]["money"] + (students_row["cells"][k] if students_row["cells"] else ZERO)
                          for k in FORECAST},
                "money": expected}
    # rule 18: the billing forecast - its columns, the companies' cells summed, and what no cell holds
    labels_bill = bill_labels(today)
    bill = {"columns": [{"key": k, "label": labels_bill[k], "past": k == "past"} for k in BILL_COLUMNS],
            "cells": whole["bill"]["cells"], "money": whole["to_be"], "count": whole["to_be_count"],
            "no_amount": whole["notes"]["no_amount"], "said": _bill_said(whole["notes"])}
    return {
        "state": "ok", "reason": "", "said": "", "year": today.year, "today": today.isoformat(),
        "cut": None if cut is None else {"from": cut_from, "to": cut_to, "label": cut_label(cut_from, cut_to)},
        "revenue": revenue, "debts": debts, "to_be": to_be, "vouchers": vouchers,
        "expected": {"money": expected, "vouchers_in": vouchers_in}, "forecast": forecast, "bill": bill,
        "buckets": [dict(whole["boxes"][k], key=k, label=blabels[k]) for k in BUCKETS],
        "ranges": ranges, "customers": customers,
        "months": month_rows, "months_total": months_total, "last_year": last_year, "months_outside": outside,
        "small": {"refunds": _refunds(periods), "receipts": _receipts(periods, srows, today), "books": None,
                  "amount_with_vat": None},
        # rule 13: laid by app/desk/books.py merge (`with_books`), never computed from the reading; and rule 17's figure
        "invoices": None, "revenue_books": None,
        "notes": notes, "notes_said": said, "words": words, "legend": summary_legend(today, cut is not None),
    }


def cut_label(first: str, last: str) -> str:
    """A month cut as the tab says it (rule 15): one month, or "<first> עד <last>"."""
    return month_label(first) if first == last else "%s עד %s" % (month_label(first), month_label(last))


def _vouchers(part: Optional[dict]) -> dict:
    """The students by cohort's money (rule 9), each figure converted once: `money` the parts at an advanced stage, which are in
    what is expected; `apart` every other part with money, its key, label and money, in the order of "לפי מחזור"; `balance` the
    whole and `approved` its first part, the small card's. Not ok: its own sentence, no money."""
    if not part or part.get("state") != "ok":
        state = (part or {}).get("state") or "error"
        return {"state": state if state in ("unread", "error") else "error", "money": None, "balance": None,
                "approved": None, "apart": [], "said": (part or {}).get("said") or ch.CRASHED_SAID}
    totals = part["totals"]
    apart = [{"key": k, "label": ch.PARTS[k]["label"], "money": ex_vat(totals["part_" + k])}
             for k in ch.PARTS if k not in VOUCHERS_COUNTED and totals.get("part_" + k)]
    return {"state": "ok", "money": ex_vat(_dsum(totals["part_" + k] for k in VOUCHERS_COUNTED)),
            "balance": ex_vat(totals["balance"]), "approved": ex_vat(totals["part_approved"]), "apart": apart,
            "said": "" if (part.get("checks") or {}).get("ties") else ch.NOT_TIED}


def _vouchers_cut(part: Optional[dict]) -> dict:
    """The vouchers in a month cut (rule 15): they have no month, so they are out of it - no money in what is expected and
    nothing apart, and why; the small card's whole balance and its approved part as ever."""
    return dict(_vouchers(part), state="cut", money=None, apart=[], said=VOUCHERS_CUT_SAID)


def _refunds(periods: list[dict]) -> dict:
    st = periods[0]["states"]["refund_to_execute"]
    return {"count": st["count"], "money": ex_vat(st["money"])}


def _receipts(periods: list[dict], srows: list[dict], today: date) -> dict:
    """The queue "שולם, קבלה לטיפול": how many (the tab's own count, its whole period); how many have waited a week or
    more (`late`: WAIT_LATE_DAYS, the page's red in the list it opens); and how many days the oldest has waited since its
    date - the date the page's "ממתין N ימים" counts from: "תאריך תקבול", else the day the row was made - never below 0;
    None when no row of it has a date."""
    dates = sorted(d for d in (day(r.get("date")) for r in srows if r["state"] == "receipt_pending") if d)
    return {"count": periods[0]["states"]["receipt_pending"]["count"],
            "late": sum(1 for d in dates if (today - d).days >= WAIT_LATE_DAYS),
            "oldest_days": max((today - dates[0]).days, 0) if dates else None}


def not_built(today: date) -> dict:
    """The part when its own computation failed (view.py `_summary_of`): no number, and why in its own words."""
    out: dict[str, Any] = {"state": "error", "reason": "crashed", "said": CRASHED_SAID, "year": today.year,
                           "today": today.isoformat()}
    try:
        out.update(words=summary_words(today), legend=summary_legend(today))
    except Exception:  # noqa: BLE001 - the part that says the failure never fails itself
        out.update(words={"tab": TAB_WORD}, legend=[])
    return out


# ---------------------------------------------------------------- the books, laid by books.merge
def with_books(summary: dict, merged: dict, state: str, as_of: Any, said: str, laid: bool,
               invoices: Optional[dict] = None, invoices_said: str = "", report: Optional[dict] = None,
               report_said: str = "", year_said: str = "") -> dict:
    """The summary with what the books say (rule 12), from the books part `merge` laid on `merged` (its state, its copy's
    time and its sentence): the marks of the era on each tab's rows - what "לטיפול" holds of the books - and the documents
    with no charge under each list, counted only when the part is current ("ok"); and how many charges the companies' months
    in two sides say were typed with VAT (b2b_books' gap "amount_with_vat"), only from a part laid on this very reading
    (`laid`) and never in a month cut. Otherwise None: held or missing is said, never a zero. And the invoices issued by
    month (rule 13), from the part's `invoices` (app/desk/invoices.py by_month, its `series`), held too, with
    `invoices_said`; and the month's revenue report (rule 16), from the part's `month_report` (app/desk/revenue.py), held
    too, with `report_said`, as the summary's `month_report` - never its `revenue`, the year's figure, which a key of that
    name here once replaced - and never in a month cut (rule 15): the report is of the whole desk, its month its own, and
    a year of documents in every cut's answer would weigh about 0.7 MB. And the books' revenue (rule 17), summed from that
    report over the summary's months, a cut's too, as `revenue_books`, with `year_said`. A new dict: the view a reading
    cached is never changed."""
    books = {"state": state, "as_of": as_of, "said": said, "b2c": None, "b2b": None, "documents": None}
    if state == "ok":
        b2c_rows = (merged.get("b2c") or {}).get("rows") or []
        b2b_rows = (merged.get("b2b") or {}).get("rows") or []
        books.update(
            b2c=sum(1 for r in b2c_rows if r.get("books_task") and set(r["flags"]) & set(MARK_KINDS)),
            b2b=sum(1 for r in b2b_rows if r.get("books_task") and set(r["flags"]) & set(B2B_MARK_KINDS)),
            documents={"b2c": len(((merged.get("b2c") or {}).get("books") or {}).get("documents") or []),
                       "b2b": len(((merged.get("b2b") or {}).get("books") or {}).get("documents") or []),
                       "unclear": len((merged.get("books_unclear") or {}).get("documents") or [])})
    awv = None
    sides = ((merged.get("b2b") or {}).get("books") or {}).get("invoices")   # the companies' months in two sides
    # never in a month cut (rule 15): the months in two sides place a charge by its cited invoice's month first, not by
    # rule 2's, so their count is the whole desk's, and under the cut's debts it read as theirs (the hostile review of 09.12)
    if laid and state == "ok" and sides and "no_month" in sides and "error" not in sides and summary.get("cut") is None:
        gaps = list(sides["no_month"].get("gaps") or []) + [
            g for m in sides.get("months") or [] for g in ((m.get("sides") or {}).get("gaps") or [])]
        awv = len({str(x["id"]) for g in gaps if g.get("kind") == "amount_with_vat" for x in g.get("rows") or []})
    return dict(summary, small=dict(summary["small"], books=books, amount_with_vat=awv),
                invoices=books_invoices(summary["months"], summary["year"], invoices, state, as_of, invoices_said,
                                        cut=summary.get("cut") is not None),
                month_report=None if summary.get("cut") is not None else books_revenue(report, state, as_of, report_said),
                revenue_books=books_year(summary["months"], summary["year"], report, state, as_of, year_said,
                                         cut=summary.get("cut") is not None))


def books_revenue(revenue: Optional[dict], state: str, as_of: Any, said: str) -> Optional[dict]:
    """Rule 16: the month's revenue report (app/desk/revenue.py `month_reports`) as the part shown holds it, held too, or
    None on Demo and without a database (`off`): {state, as_of, said, months (newest first), default, by_month,
    outside_said, pl}. `pl` (slice 2, 09.12): the profit and loss part's state (app/desk/revenue_pl.py), each month's lines
    on its month in `by_month`. A part not computed yet (`none`) or a computation that failed (`error`) carries no month, and says why."""
    if state == "off":
        return None
    out = {"state": state, "as_of": as_of, "said": said, "months": None, "default": None, "by_month": None,
           "outside_said": [], "pl": None}
    if state not in ("ok", "held"):
        return dict(out, state="none")
    if not revenue:   # a part with no computation of it (none in production: books.revenue_of always answers)
        return dict(out, state="none", said=REV_NOT_YET_SAID)
    if "error" in revenue or not isinstance(revenue.get("by_month"), dict):
        return dict(out, state="error", said=REV_FAILED_SAID)
    return dict(out, months=revenue["months"], default=revenue.get("default"), by_month=revenue["by_month"],
                outside_said=list(revenue.get("outside_said") or []), pl=revenue.get("pl"))


def books_year(rows: list[dict], year: int, report: Optional[dict], state: str, as_of: Any, said: str,
               cut: bool = False) -> Optional[dict]:
    """Rule 17: the books' revenue over the summary's months - `rows`, its month lines: those of `year`, or every month of
    a cut (`cut`) - from the month's revenue report of the part shown (app/desk/revenue.py `month_reports`, `by_month`),
    held too; None on Demo and without a database (`off`). {state, as_of, said, total, sides ({b2b, students, unclear},
    each {money, count}: they sum to the total), month (the current month's, or None when it is not one of them),
    notes_said, big}. A part not computed yet (`none`) or a computation that failed (`error`) carries no total and says why; so
    does a part whose report lacks one of the months (BYR_MONTHS_SAID: a part held from another month): never a sum that
    passes for the year's without it. `said` is the part's reasons alone (books.lay_summary: no held sentence, no window
    note); this adds BYR_HELD_SAID beside a held total. Its notes, each a sentence: the documents counted with no total
    before VAT, which the sum lacks, and those the books answered "not found", which it keeps (revenue.py rule 3). `big`:
    the documents of cards.OUTLIER or more it holds, which the invoices table says apart - {count, said, money: their net
    before VAT} or None (BYR_BIG; the page adds the money)."""
    if state == "off":
        return None
    out = {"state": state, "as_of": as_of, "said": said, "total": None, "sides": None, "month": None, "notes_said": [],
           "big": None}
    if state not in ("ok", "held"):
        return dict(out, state="none")
    if not report:   # a part with no computation of it (none in production: books.revenue_of always answers)
        return dict(out, state="none", said=BYR_NOT_YET_SAID)
    by = report.get("by_month")
    if "error" in report or not isinstance(by, dict):
        return dict(out, state="error", said=_said(said, BYR_FAILED_SAID, BYR_REST_FRESH_SAID if state == "ok" else ""))
    keys = [r["key"] for r in rows if cut or r["year"] == year]
    if not keys or any(k not in by for k in keys):
        return dict(out, said=_said(said, BYR_MONTHS_SAID))
    reps = [by[k] for k in keys]
    big = [d["excl"] for rep in reps for d in rep.get("documents") or ()
           if d.get("excl") is not None and abs(d["excl"]) >= OUTLIER]
    sides = {s: {"money": ZERO, "count": 0} for s in rv.SIDES}
    no_excl = 0
    for rep in reps:
        for x in rep["split"]:
            sides[x["side"]]["money"] += x["excl"]
            sides[x["side"]]["count"] += x["count"]
            no_excl += x["no_excl"]
    missing = sum(rep["missing"] for rep in reps)
    notes = []
    if no_excl:
        notes.append(_count(no_excl, *INV_APART["no_total"][2]) + ".")
    if missing:
        notes.append(_count(missing, *rv.NOTES_SAID["missing"]) + ".")
    now = rows[-1]["key"] if rows and rows[-1]["now"] and rows[-1]["key"] in keys else None
    return dict(out, said=_said(said, BYR_HELD_SAID if state == "held" else ""),
                total=_dsum(rep["total_excl"] for rep in reps), sides=sides,
                month=by[now]["total_excl"] if now else None, notes_said=notes,
                big={"count": len(big), "said": _count(len(big), *BYR_BIG), "money": _dsum(big)} if big else None)


def _said(*parts: str) -> str:
    return " ".join(p for p in parts if p)


def _inv_side(series: dict, month: str, parts: tuple) -> Optional[dict]:
    """A side's cell of a month: its invoices' count and their sum before VAT, or None when the series holds no such month."""
    if month not in series["months"]:
        return None
    sums = [series[p][month] for p in parts]
    return {"count": sum(x["count"] for x in sums), "money": _dsum(x["total_excl"] for x in sums)}


def _inv_total(months: list[dict]) -> Optional[dict]:
    """A year's line of the table: its months summed, or None when one of them is unknown (never a total that passes for
    whole without it)."""
    if not months or any(m["b2b"] is None or m["students"] is None for m in months):
        return None
    out = {side: {"count": sum(m[side]["count"] for m in months), "money": _dsum(m[side]["money"] for m in months)}
           for side in INV_SIDES}
    out["total"] = out["b2b"]["money"] + out["students"]["money"]
    return out


def books_invoices(rows: list[dict], year: int, invoices: Optional[dict], state: str, as_of: Any,
                   said: str, cut: bool = False) -> Optional[dict]:
    """Rule 13: the invoices issued by month for the table's months (`rows`, the summary's own month lines), or None on
    Demo and without a database (`off`): {state, as_of, said, months, months_total (the year's), last_year (the year
    before's, when the table holds it), apart}. From the part shown, held too; `none` and `error` carry no months. In a
    month cut (`cut`, rule 15) the rows are its months, and a document of no month or after the current one is in none."""
    if state == "off":
        return None
    out = {"state": state, "as_of": as_of, "said": said, "months": None, "months_total": None, "last_year": None,
           "apart": []}
    if state not in ("ok", "held"):
        return dict(out, state="none")
    if not invoices:   # a part with no computation of them (none in production: books.invoices_of always answers)
        return dict(out, state="none", said=INV_NOT_YET_SAID)
    series = invoices.get("series")
    if "error" in invoices or not isinstance(series, dict):
        return dict(out, state="error", said=INV_FAILED_SAID)
    months = []
    for r in rows:
        b2b, students = (_inv_side(series, r["key"], INV_SIDES[k]) for k in ("b2b", "students"))
        months.append({"key": r["key"], "label": r["label"], "year": r["year"], "now": r["now"], "b2b": b2b,
                       "students": students,
                       "total": None if b2b is None or students is None else b2b["money"] + students["money"]})
    before = [m for m in months if m["year"] < year]
    last_year = _inv_total(before)
    if last_year is not None:
        last_year.update(year=year - 1, label=year_total_label(year - 1, cut))
    held = [r["key"] for r in rows if r["key"] in series["months"]]
    outside = series.get("outside") or {}
    apart = []
    for key, (parts, field, words) in INV_APART.items():
        if field == "later" and series["months"][-1:] != [rows[-1]["key"]]:
            continue   # a part held from another month: its "after the current month" is a month of the table, left empty
        if cut and field in ("undated", "later"):
            continue   # rule 15: in no month, so in no cut
        if field in INV_OUTLIER_FIELDS:
            # one line per month, its own sum (the hostile review of 16.12: a line of two months summed both); none in a
            # series of before 0351, whose cells held them
            f, fm = INV_OUTLIER_FIELDS[field]
            big = series.get("outliers") or {}
            for m in held:
                cells = [c for c in ((big.get(p) or {}).get(m) for p in parts) if c]
                n = sum(c[f] for c in cells)
                if n:
                    apart.append({"key": key, "month": m, "count": n, "money": _dsum(c[fm] for c in cells),
                                  "said": "%s (%s)" % (_count(n, *words), month_label(m))})
            continue
        if field in ("undated", "later"):
            count, money = sum(int((outside.get(p) or {}).get(field) or 0) for p in parts), None
        else:
            count = sum(series[p][m][field] for p in parts for m in held)
            money = (None if field == "no_total_excl" else
                     _dsum(series[p][m]["total_excl" if field == "count" else "credits_excl"] for p in parts for m in held))
        if count:
            apart.append({"key": key, "count": count, "said": _count(count, *words), "money": money})
    return dict(out, months=months, months_total=_inv_total([m for m in months if m["year"] == year]),
                last_year=last_year, apart=apart)


# ---------------------------------------------------------------- the words and the legend
def summary_words(today: date, cut: bool = False) -> dict:
    """Every word the page draws on the tab, flat: {key: words}. Each one the page draws as a label - a figure, a column, a
    box, a heading, a chip - is a term of `summary_legend` (tests/test_desk_summary.py holds it); the `*_about` and
    `vouchers_not_in` are sentences. A box's and a month line's label come with its numbers (`buckets`, `months_outside`).
    `cut`: the words of a month cut's part (rule 15) - its revenue's and why the vouchers are not in."""
    year = today.year
    out = {
        "tab": TAB_WORD, "vat_note": VAT_SAID,
        # the two sub-tabs (16.12), by their keys (SUBS)
        **{"sub_" + k: word for k, word in SUBS},
        # the legend's line under its heading on this tab: its own parts (legendHtml draws it in place of the tabs')
        "legend_about": "המונחים והחישובים של הסיכום, מה לא נכנס בו, ומקור הנתונים במאנדיי. כל השאר נקרא כאן בשם שלו "
                        "במאנדיי.",
        # the filter at the top
        "company": "חברה", "all_companies": ALL_COMPANIES, "no_company": NO_COMPANY,
        # the three figures, and the lines under them
        "revenue": "הכנסות %d" % year, "revenue_b2b": "לקוחות עסקיים", "revenue_students": "סטודנטים",
        "revenue_month": "החודש עד כה",
        # rule 17: the books' revenue beside it, and each card's basis in a line (sentences; their words are the legend's)
        "revenue_books": "הכנסות %d לפי חשבשבת" % year,
        "revenue_basis": "לקוחות עסקיים %s, סטודנטים לפי %s." % (BASIS_DEMAND, BASIS_RECEIPTS),
        "revenue_basis_company": "%s." % BASIS_DEMAND,
        "revenue_books_basis": "לפי תאריך המסמך.",
        "debts": DEBTS_WORD, "debts_late": "מתוכם " + LATE_SAID, "companies": "חברות", "invoices": "חשבוניות",
        "expected": EXPECTED_WORD, "to_be": TO_BE_WORD, "vouchers": VOUCHERS_WORD, "vouchers_not_in": VOUCHERS_NOT_IN,
        "vouchers_apart": VOUCHERS_APART_WORD,
        # how much of the past due and of each box has an expected date that is the demand day (rule 5; QA 03.12)
        "no_terms_short": NO_TERMS_SHORT,
        # the boxes (QA 03.12: "מה שמגיע לפי ההסכם" was false of an invoice of a company with no terms)
        "boxes": "מתי החובות צפויים להיכנס",
        "boxes_about": ("לפי %s: מה שמגיע לפי ההסכם עם החברה, ולחברה %s - מועד דרישת התשלום. לא תחזית. לחיצה על תיבה "
                        "מסננת את הרשימה שמתחת." % (DUE_WORD, NO_TERMS_SHORT)),
        # the two views of the same debts, and their filter; what an empty list says (the review of 02.12: the run is the
        # one chosen, so "מועד ההעברה הצפוי", never the filter's name pasted in)
        "by_customer": "חובות לפי לקוח", "all_invoices": "כל החשבוניות הפתוחות",
        "due": DUE_WORD, "all_due": "כל המועדים", "until": "עד",
        "empty": "אין %s." % DEBTS_WORD, "empty_run": "אין %s במועד ההעברה הצפוי שנבחר." % DEBTS_WORD,
        "col_company": "חברה", "col_terms": "תנאי תשלום", "col_count": "חשבוניות", "col_money": "חוב פתוח",
        "col_late": "מתוכו " + LATE_SAID, "col_next_due": "מועד ההעברה הקרוב", "passed": "עבר",
        "col_ref": "אסמכתת חשבונית", "col_month": "חודש דרישת התשלום", "col_open": "סכום פתוח",
        "col_days": "ימים אחרי המועד", "no_ref": NO_REF_WORD, "no_month": NO_MONTH_WORD,
        "partial": "יתרה אחרי תשלום חלקי", "partial_unknown": "שולם חלקית, בלי סכום ששולם", "total": 'סה"כ',
        # the months: drawn twice since 16.12, the revenue under "חשבונאי" and the debts under "תזרים"
        "months": "הכנסות לפי חודש",
        "months_about": "לקוחות עסקיים: כל חשבונית בחודש של מועד דרישת התשלום שלה. סטודנטים: מה שהתקבל בחודש, פחות מה שהוחזר בו.",
        "months_about_company": "כל חשבונית בחודש של מועד דרישת התשלום שלה.",
        "months_debts": "חובות לפי חודש",
        "months_debts_about": ("%s: מה שעוד לא שולם מהחשבוניות של כל חודש, לפי מועד דרישת התשלום שלהן, ומתוכו מה שכבר "
                               "עבר המועד." % _q("עדיין פתוח")),
        "col_month_table": "חודש", "col_b2b": "לקוחות עסקיים", "col_students": "סטודנטים", "col_total": 'סה"כ הכנסות',
        "col_open_month": "עדיין פתוח", "col_open_late": "מתוכו " + LATE_SAID, "now": "החודש",
        "year_total": year_total_label(year, cut),
        # the billing forecast (rule 18): its heading and line, its column of past months, a cell's words of the charges
        # with no amount ("3 ללא סכום"), and what an empty one says
        "bill": BILL_WORD,
        "bill_about": ("חיובים שעוד לא חויבו, לפי החודש של מועד דרישת התשלום שלהם (ובלעדיו, החודש שב-B2B2C Month). "
                       "בכל תא: הסכום של החיובים שיש להם סכום, ומתחתיו כמה חיובים עוד %s." % NO_AMOUNT_WORD),
        "bill_past": BILL_PAST_WORD, "no_amount": NO_AMOUNT_WORD,
        "bill_empty": "אין חיובים שעוד לא חויבו.", "bill_empty_company": "אין לחברה הזו חיובים שעוד לא חויבו.",
        # the invoices issued, by month (rule 13; Chava for Pini 07.12): its heading, its line, a side's two columns
        "inv_title": INV_TITLE,
        "inv_about": ('מחשבשבת, לפי תאריך המסמך: חשבוניות מס וחשבוניות מס/קבלה תקפות, והסכום שלהן ללא מע"מ. לא '
                      "ההכנסות שבטבלה שמעליה, שנספרות לפי מועד דרישת התשלום במאנדיי."),
        "inv_count": INV_COUNT, "inv_money": INV_MONEY,
        # the month's revenue report (rule 16; 08.12, Chava): its heading, its month, its four tables and the documents
        "rev_title": rv.TITLE, "rev_about": rv.ABOUT, "rev_month": rv.MONTH_WORD, "rev_split": rv.SPLIT_TITLE,
        "rev_excl": rv.EXCL_WORD, "rev_share": rv.SHARE_WORD, "rev_students": rv.STUDENTS_TITLE,
        "rev_docs": rv.DOCS_WORD, "rev_sum": rv.SUM_WORD, "rev_b2b": rv.B2B_TITLE, "rev_share_b2b": rv.SHARE_B2B_WORD,
        "rev_total": rv.TOTAL_WORD, "rev_total_b2b": rv.TOTAL_B2B_WORD, "rev_credits": rv.CREDITS_TITLE,
        "rev_credits_share": rv.CREDITS_SHARE_WORD, "rev_documents": rv.DOCUMENTS_TITLE, "rev_missing": rv.MISSING_SAID,
        "rev_no_total": rv.NO_TOTAL_SAID,
        # slice 2 (09.12, ADR-0206): the profit and loss by account at the report's head (app/desk/revenue_pl.py)
        "rev_pl_title": rpl.TITLE, "rev_pl_key": rpl.KEY_WORD, "rev_pl_not_read": rpl.NOT_READ_WORD,
        "rev_pl_docs": rpl.DOCS_LINE_WORD, "rev_pl_gap": rpl.GAP_WORD,
        **{"rev_side_" + k: v for k, v in rv.SIDE_WORDS.items()},
        **{"rev_line_" + k: v for k, v in rv.LINE_WORDS.items()},
        **{"rev_mark_" + k: v for k, v in rv.MARK_WORDS.items()},
        **{"rev_type_" + k: v for k, v in rv.CUSTOMER_TYPE.items()},
        **{"rev_col_" + k: v for k, v in rv.COLUMNS.items()},
        # the four small numbers ("מתוכם": of the card's "שוברים פתוחים", the review of 02.12)
        "small_vouchers": "שוברים פתוחים", "vouchers_balance": ch.BALANCE_WORD,
        "vouchers_approved": "מתוכם " + ch.PARTS["approved"]["label"],
        "refunds": B2C_STATES["refund_to_execute"]["label"], "receipts": RECEIPT_QUEUE_LABEL,
        "receipts_oldest": "הוותיק ממתין", "days": "ימים",
        # how many of the queue have waited a week or more (rule 12; QA 03.12), one or several
        "receipts_late_one": "ממתין שבוע ומעלה", "receipts_late": "ממתינים שבוע ומעלה",
        # how many rows a line under the table holds (its count; QA 03.12: said in a note at the foot of the tab before)
        "rows": "שורות",
        # the documents with no charge: the two lists of that name, and apart the list of those whose side is not clear
        # (view.BOOKS_UNCLEAR_TITLE), each under its own word (the review of 02.12)
        "books": "פערים מול חשבשבת", "books_students": "סטודנטים", "books_companies": "חברות",
        "books_documents": BOOKS_LIST_TITLE, "books_unclear": BOOKS_UNCLEAR_WORD,
        "amount_with_vat": 'חיובים שהוקלדו כנראה כולל מע"מ',
        # the forecast (rule 14): its heading and line, its two groups of columns, the students' row, a charge's chip
        "forecast": FORECAST_WORD,
        "forecast_about": ("כל חוב לפי %s שלו, וכל חיוב ש%s לפי המועד שבו הכסף צפוי להיכנס אם יחויב בזמן. %s: %s עד "
                           "סוף החודש, %s עד סוף החודש הבא. הסה\"כ הוא %s."
                           % (DUE_WORD, _q(TO_BE_WORD), VOUCHERS_WORD, _q(ch.PARTS["approved"]["label"]),
                              _q(ch.PARTS["hq"]["label"]), _q(EXPECTED_WORD))),
        "fc_past": FC_PAST_WORD, "fc_ahead": FC_AHEAD_WORD, "fc_students": FC_STUDENTS_WORD, "fc_to_be": FC_TO_BE_WORD,
        # the month cut (rule 15): its two lists, and what the tab says while it is computed or when it failed
        "cut": CUT_WORD, "cut_all": CUT_ALL_WORD,
        "cut_wait": "מחשב את החודשים שנבחרו...",
        "cut_failed": "החישוב של החודשים שנבחרו לא הצליח.",
        "cut_again": "לנסות שוב",
        # a company chosen with nothing expected, and one with no charge in the months of a cut
        "fc_empty": "אין לחברה הזו חוב פתוח או חיוב שעוד יידרש.",
        "cut_none_company": "אין לחברה הזו חיובים בחודשים שנבחרו.",
    }
    if cut:
        out.update(revenue=CUT_REVENUE_WORD, revenue_books="%s לפי חשבשבת" % CUT_REVENUE_WORD, vouchers_not_in=VOUCHERS_CUT_SAID,
                   fc_empty="אין לחברה הזו חוב פתוח או חיוב שעוד יידרש בחודשים שנבחרו.",
                   bill_empty="אין חיובים שעוד לא חויבו בחודשים שנבחרו.",
                   bill_empty_company="אין לחברה הזו חיובים שעוד לא חויבו בחודשים שנבחרו.")
    return out


def _count(n: int, one: str, many: str) -> str:
    return one if n == 1 else many % n


# the parts a note is said under, in their order on the tab
NOTE_PARTS = ("revenue", "debts", "expected")
# the notes said, each under the figure it qualifies, in the order they are said there (THE NOTES): a billed charge with no
# amount is in neither revenue nor the debts, so under the first; a partly paid one counted whole and an unknown payment
# label change the debts; what is not billed yet and in no sum changes what is expected
NOTE_SAID = (("no_amount_billed", "revenue"), ("partial_unknown", "debts"), ("status_unknown", "debts"),
             ("exception_not_billed", "expected"), ("no_amount", "expected"))
# every count of `notes`: those said, and those the tab says elsewhere - an invoice with no number on its row, a date that
# is the demand day in its box, a row outside the table on its line
NOTE_ORDER = ("terms_missing", "ref_missing", "partial_unknown", "status_unknown", "exception_not_billed", "no_amount",
              "no_amount_billed", "earlier", "later", "no_month")


def notes_said(notes: dict) -> dict:
    """The notes as the page says them: {part: [sentences]} for every part of NOTE_PARTS, only those that are not zero,
    each a sentence of its own, under the figure it qualifies."""
    exception = _q(B2B_STATES["exception"]["label"])
    said = {
        "no_amount_billed": ('חיוב אחד שחויב בלי סכום לחיוב (ללא מע"מ) לא נספר בהכנסות ובחובות לקוחות.',
                             '%d חיובים שחויבו בלי סכום לחיוב (ללא מע"מ) לא נספרו בהכנסות ובחובות לקוחות.'),
        "partial_unknown": ('בחשבונית אחת ששולמה חלקית לא הוקלד סכום ששולם (כולל מע"מ), ולכן נספר בה כל הסכום.',
                            'ב-%d חשבוניות ששולמו חלקית לא הוקלד סכום ששולם (כולל מע"מ), ולכן נספר בהן כל הסכום.'),
        "status_unknown": ("בחשבונית אחת יש בסטטוס תשלום תווית שהמסך לא מכיר, ולכן החוב שלה לא נספר.",
                           "ב-%d חשבוניות יש בסטטוס תשלום תווית שהמסך לא מכיר, ולכן החוב שלהן לא נספר."),
        "exception_not_billed": ("חיוב אחד שעוד לא חויב נמצא ב%s בלשונית הלקוחות העסקיים, ולא נספר באף סכום כאן." % exception,
                                 "%%d חיובים שעוד לא חויבו נמצאים ב%s בלשונית הלקוחות העסקיים, ולא נספרו באף סכום כאן."
                                 % exception),
        "no_amount": ('לא כולל חיוב אחד שעוד לא חויב ואין לו סכום לחיוב (ללא מע"מ).',
                      'לא כולל %d חיובים שעוד לא חויבו ואין להם סכום לחיוב (ללא מע"מ).'),
    }
    out: dict[str, list] = {part: [] for part in NOTE_PARTS}
    for key, part in NOTE_SAID:
        if notes.get(key):
            out[part].append(_count(notes[key], *said[key]))
    return out


def summary_legend(today: date, cut: bool = False) -> list[dict]:
    """The tab's legend, in the shape of the two tabs' (view._legend_out): parts of {title, items: [{term, text}]}. Every
    word the page draws on the tab as a label is a term here; a term of several words separates them with " · ". `cut`:
    a month cut's (rule 15), its revenue's term and words."""
    w = summary_words(today, cut)
    year, vat = today.year, VAT_RATE
    billed, unpaid = _q(BILLING[B_BILLED]), _q(B2B_PAY[BP_UNPAID])
    boxes, outside = bucket_labels(today), outside_labels(today)
    exception = _q(B2B_STATES["exception"]["label"])
    first = int(FIRST_MONTH[:4])
    # the year before's total line, when the table holds it (rule 1)
    closed = [year_total_label(today.year - 1, cut)] if table_months(today)[0][:4] < str(today.year) else []

    def term(*keys: str) -> str:
        return " · ".join(w[k] for k in keys)

    words = [
        (term("tab", "vat_note"),
         "מה ששתי הלשוניות האחרות כבר מחשבות, מאותה קריאה של הלוחות, במספרים של שנה אחת, בשתי תת-לשוניות: %s - כמה "
         "הכנסנו ומה עוד יחויב; %s - כמה חייבים לנו, מתי זה צפוי להיכנס, ומי חייב. החברה והחודשים שנבחרו בראש הלשונית "
         "חלים על שתיהן. כל הסכומים ללא מע\"מ: סכום שנשמר כולל מע\"מ מחולק ב-%s פעם אחת, ומעוגל לאגורה. "
         "המספרים חיים: כשמשהו משתנה במאנדיי, הוא משתנה כאן בקריאה הבאה, גם בחודשים שעברו. מוצגת רק למי שחבר בשני "
         "לוחות החיובים." % (BASIS_BOOKS, BASIS_CASH, vat)),
        (term("company", "all_companies", "no_company"),
         "הבחירה בראש הלשונית. חברה אחת: החלקים של הלקוחות העסקיים מציגים רק אותה, וגם מה שכתוב מתחת למספרים שלמעלה הוא "
         "שלה. אלה יורדים מהמסך עד שחוזרים ל%s: הסטודנטים והשוברים, %s, %s, %s, %s, והמספרים הקטנים "
         "שבתחתית (גם פערים מול חשבשבת). %s: חיובים שאין להם חברה בלוח החברות, וחיובים שהחברה שלהם כבר לא מוחזרת "
         "ממאנדיי, יחד בשורה אחת. כשהם של יותר מחברה אחת במאנדיי, השם לא נפתח בלשונית הלקוחות העסקיים, וכל חשבונית "
         "נפתחת בחברה שלה."
         % (_q(ALL_COMPANIES), _q(w["revenue_books"]), w["amount_with_vat"], _q(INV_TITLE), _q(rv.TITLE), NO_COMPANY)),
        (term("revenue", "revenue_b2b", "revenue_students", "revenue_month"),
         ("בחודשים שנבחרו ב%s." % _q(CUT_WORD) if cut else "מינואר %d ועד החודש הנוכחי." % year)
         + " לקוחות עסקיים: סכום לחיוב (ללא מע\"מ) של כל חיוב במצב חיוב %s, בכל סטטוס תשלום, "
         "בחודש של מועד דרישת התשלום שלו (ובלעדיו, בחודש שב-B2B2C Month). חיוב שחויב בלי סכום לא נספר, ונאמר מתחת "
         "להכנסות. חיוב שעוד לא חויב אינו הכנסה: הוא ב%s, חוץ מחיוב ב%s, שלא נספר כאן ונאמר מתחת ל%s ומתחת ל%s. "
         "סטודנטים: %s (לפי תאריך תקבול) פחות %s (לפי תאריך החזר) של כל חודש בלשונית הסטודנטים, מחולק ב-%s פעם אחת לכל חודש. הסכום של השנה הוא סכום "
         "החודשים שלה בטבלה. החודש עד כה: החודש הנוכחי. זה לא תזרים: חיוב נספר בחודש שבו נדרש התשלום, שולם או לא."
         % (billed, _q(TO_BE_WORD), exception, _q(EXPECTED_WORD), _q(BILL_WORD), _q("התקבלו"), _q("הוחזרו"), vat)),
        # rule 17: the books' revenue, then the four ways of counting the tab's words name (Nadav 15.12)
        (w["revenue_books"],
         ("בחודשים שנבחרו ב%s." % _q(CUT_WORD) if cut else "מינואר %d ועד החודש הנוכחי." % year)
         + " מחשבשבת ולא ממאנדיי, מעותק הנתונים שהשולחן קורא: החשבוניות התקפות שהופקו, לפי תאריך המסמך, פחות "
         "הזיכויים, ללא מע\"מ כפי שנרשם בחשבשבת. אלה המסמכים של %s: הסכום של כל חודש הוא השורה %s של %s שם. "
         "לקוחות עסקיים, סטודנטים ו%s לפי הכרטיס של המסמך, כמו שם, ושלושתם יחד הם הסכום (במסך כל סכום מעוגל לשקל). "
         "הסכום של %s באותם חודשים שונה ממנו, כי שם הזיכויים, החשבוניות בכרטיסים שלא ברור של מי הם, והמסמכים של "
         "מיליון ₪ ומעלה %s, וכמה מסמכים כאלה הסכום כולל נאמר מתחתיו. החודש עד כה: "
         "המסמכים של החודש הנוכחי. כשההשוואה לחשבשבת לא עדכנית, מוצג הסכום מהעותק השלם האחרון והשעה שלו. אם החישוב "
         "האחרון נעשה לפני החודש הנוכחי, אין כאן סכום עד החישוב הבא."
         % (_q(rv.TITLE), _q(rv.TOTAL_WORD), _q(rv.SPLIT_TITLE), _q(rv.CUSTOMER_TYPE["unclear"]), _q(INV_TITLE), INV_OUT)),
        (BASIS_DEMAND,
         "חיוב נספר בחודש של מועד דרישת התשלום שלו, שולם או לא. כך נספרות ההכנסות מלקוחות עסקיים ב%s ובטבלה %s."
         % (_q(w["revenue"]), _q(w["months"]))),
        (BASIS_RECEIPTS,
         "הכסף שנכנס בפועל, בחודש של תאריך התקבול, פחות מה שהוחזר, בחודש של תאריך ההחזר. כך נספרות ההכנסות מסטודנטים "
         "ב%s ובטבלה %s." % (_q(w["revenue"]), _q(w["months"]))),
        (BASIS_BOOKS,
         "תת-הלשונית של מה שחויב והופק, בחודש שאליו הוא שייך, ושל מה שעוד יחויב: %s, %s, %s, %s, %s ו%s, והכרטיסים "
         "%s ו%s. בה שתי "
         "ספירות של הכנסות. ב%s: לקוחות עסקיים %s, סטודנטים לפי %s. ב%s: לפי תאריך המסמך בחשבשבת, כלומר חשבונית נספרת בחודש "
         "שבו הופקה, שולמה או לא. כך נספרים %s, %s (מסמך של מיליון ₪ "
         "ומעלה מתחת לטבלה, בשורה של החודש שלו) ו%s. הספירה החשבונאית המלאה היא %s "
         "שבראש הדוח, מהכרטסת: יש בה גם פקודות יומן, וההפרש בינה לבין המסמכים בשורה משלו שם."
         % (_q(w["revenue"]), _q(w["revenue_books"]), _q(BILL_WORD), _q(w["months"]), _q(INV_TITLE), _q(rv.TITLE),
            _q(w["receipts"]), _q(w["books"]),
            _q(w["revenue"]), BASIS_DEMAND, _q(BASIS_RECEIPTS), _q(w["revenue_books"]),
            _q(w["revenue_books"]), _q(INV_TITLE), _q(rv.TITLE), _q(rpl.TITLE))),
        (BASIS_CASH,
         "תת-הלשונית של הכסף שעוד צפוי להיכנס: %s, %s, %s, %s, %s ו%s, והכרטיסים %s ו%s. תזרים מלא הוא כל הכסף "
         "שנכנס ויוצא בפועל, לפי התאריך שבו זז. מה שכבר נכנס מסטודנטים נמצא ב%s ב%s. מה ששילמו לקוחות עסקיים, לפי "
         "התאריך שבו שילמו, וההוצאות עוד לא כאן."
         % (_q(DEBTS_WORD), _q(EXPECTED_WORD), _q(FORECAST_WORD), _q(w["boxes"]), _q(w["by_customer"]),
            _q(w["months_debts"]), _q(w["small_vouchers"]), _q(w["refunds"]), _q(w["revenue"]), _q(BASIS_BOOKS))),
        ("חשבונית · %s" % w["invoices"],
         "בלשונית הזו: חיוב במצב חיוב %s, שורה אחת בלוח B2B Charge, עם המספר שבאסמכתת חשבונית שלו." % billed),
        (term("debts", "col_money"),
         "מה שחויב ועוד לא שולם: היתרה הפתוחה של לשונית הלקוחות העסקיים. היא סכום לחיוב (ללא מע\"מ) של חיוב במצב "
         "חיוב %s וסטטוס תשלום %s או ריק, ושל חיוב ש%s היתרה שלו: סכום לחיוב (ללא מע\"מ) פחות סכום ששולם (כולל "
         "מע\"מ) חלקי %s, כמו בעמודה \"יתרה לתשלום (ללא מע\"מ)\" בלוח B2B Charge. חיוב ששולם חלקית בלי סכום ששולם "
         "(כולל מע\"מ) נספר בכל הסכום שלו. גם חיובים ב%s נספרים כך. חיוב שבסטטוס התשלום שלו תווית שהמסך לא מכיר לא "
         "נספר, כי ייתכן שהוא שולם. כמה חיובים כאלה יש כתוב מתחת לחובות. חוב של שנה קודמת נספר כאן, כי הוא עדיין חוב. "
         "לידו: כמה חברות חייבות, וכמה חשבוניות."
         % (billed, unpaid, B2B_PAY[BP_PARTIAL], vat, exception)),
        (w["due"],
         "מועד הפירעון של לשונית הלקוחות העסקיים: סוף החודש של מועד דרישת התשלום ועוד תנאי התשלום של החברה (%s); "
         "בלי תנאי תשלום, או %s, מועד דרישת התשלום עצמו. כשיש לחברה תנאי תשלום, זה מה שמגיע לפי ההסכם; כשאין, זה מועד "
         "דרישת התשלום, וייתכן שההסכם נותן לה יותר זמן. בשני המקרים זו לא תחזית של מתי החברה באמת תשלם."
         % (_quoted(list(TERMS_DAYS)), _q("אחר"))),
        (" · ".join((LATE_SAID, w["debts_late"], w["col_late"], w["passed"], w["col_days"])),
         "חוב שמועד ההעברה הצפוי שלו לפני היום, גם יתרה של חיוב ששולם חלקית וגם חיוב ב%s. בכל החברות יחד, זה %s "
         "של לשונית הלקוחות העסקיים, ולכן הוא יכול להיות גדול מהשיבוץ %s שם, שבו רק חיובים שלא שולמו. ימים אחרי "
         "המועד: כמה ימים עברו ממועד ההעברה הצפוי."
         % (exception, _q("מתוכה בפיגור"), _q(B2B_STATES["overdue"]["label"]))),
        (" · ".join((NO_TERMS, w["no_terms_short"])),
         "חברה בלי תנאי תשלום בלוח החברות, בתנאי תשלום %s או במילה שהשולחן לא מכיר, וחיוב בלי חברה: מועד ההעברה הצפוי "
         "של החשבונית הוא מועד דרישת התשלום עצמו, ולכן היא עוברת את המועד כבר למחרת, גם כשההסכם נותן לחברה יותר זמן. "
         "ליד %s ובכל תיבה כתוב כמה מהן כאלה: ייתכן שהן עוד לא באיחור לפי ההסכם. כשימולאו תנאי התשלום בלוח החברות, "
         "המספרים יתוקנו מעצמם." % (_q("אחר"), _q(w["debts_late"]))),
        (term("expected", "to_be", "vouchers", "vouchers_apart"),
         "%s, ועוד %s, ועוד %s. %s: סכום לחיוב (ללא מע\"מ) של חיובים שעוד לא חויבו - %s, %s, ו%s עם סכום. גם חיוב "
         "של קורס במסלול %s נספר בו כמו כל חיוב: חיוב בלוח B2B Charge הוא כסף שחברה או משרד משלמים לאנליזה, ולא היתרה "
         "של הסטודנטים שב%s. %s: מתוך %s של %s בלשונית הסטודנטים, רק מה שהשובר שלו כבר בשלב מתקדם - %s - מחולק ב-%s. "
         "%s: כל השאר, מתחת לסכום ולא בתוכו, כל חלק עם הסכום שלו. %s ו%s: אין ודאות שהכסף ייכנס. %s ו%s: לבדיקה, ובדרך "
         "כלל אין בהם כסף. כשהתצוגה %s לא מוצגת, השוברים לא נכללים, וכתוב למה. מתחת לסכום: כמה חיובים לא נכללו בו, כי "
         "אין להם סכום או שהם ב%s."
         % (DEBTS_WORD, _q(TO_BE_WORD), _q(VOUCHERS_WORD), TO_BE_WORD, _q(B2B_STATES["to_bill"]["label"]),
            _q(B2B_STATES["planned"]["label"]), _q(B2B_STATES["pending"]["label"]), _q(ch.TRACK_LABEL),
            _q(VOUCHERS_WORD), VOUCHERS_WORD, ch.BALANCE_WORD, _q(ch.VIEW_WORD),
            " ו".join(_q(ch.PARTS[k]["label"]) for k in VOUCHERS_COUNTED), vat, VOUCHERS_APART_WORD,
            _q(ch.PARTS["submitted"]["label"]), _q(ch.PARTS["not_submitted"]["label"]), _q(ch.PARTS["settled"]["label"]), _q(ch.PARTS["no_status"]["label"]),
            _q(ch.VIEW_WORD), exception)),
        (" · ".join([w["forecast"], w["fc_past"]] + [AGE_BANDS[k] for k in PAST_COLUMNS]
                    + [w["fc_ahead"], w["fc_students"], w["fc_to_be"]]),
         "טבלה של %s לפי מתי הכסף צפוי להיכנס: שורה לכל חברה, שורה לסטודנטים, ושורת סה\"כ. חוב: לפי %s שלו. כשהוא כבר "
         "עבר, בעמודה של מספר הימים שעברו ממנו, כמו בגיול החובות של לשונית הלקוחות העסקיים; אחרת בתיבה של %s שלו. חיוב "
         "ש%s: לפי המועד שבו הכסף צפוי להיכנס אם יחויב בזמן - סוף החודש של מועד דרישת התשלום שלו ועוד תנאי התשלום של "
         "החברה, ובלי תנאי תשלום מועד דרישת התשלום עצמו. כשמועד דרישת התשלום כבר עבר, כאילו יחויב היום, ובלעדיו, הראשון "
         "של החודש שב-B2B2C Month. %s: %s עד סוף החודש הנוכחי, ו%s עד סוף החודש הבא; שאר חלקי השוברים לא נכללים, כמו "
         "ב%s. הסה\"כ של שורת חברה הוא החוב שלה ועוד מה שיידרש ממנה, והסה\"כ של הטבלה הוא %s. לחיצה על חברה פותחת "
         "את החשבוניות הפתוחות שלה ואת החיובים שלה %s, כל אחד בעמודה שלו. זה מה שמגיע לפי ההסכם, ולא תחזית של מתי "
         "ישלמו בפועל."
         % (_q(EXPECTED_WORD), DUE_WORD, DUE_WORD, _q(TO_BE_WORD), FC_STUDENTS_WORD, _q(ch.PARTS["approved"]["label"]),
            _q(ch.PARTS["hq"]["label"]), _q(EXPECTED_WORD), _q(EXPECTED_WORD), _q(FC_TO_BE_WORD))),
        (term("cut", "cut_all"),
         "הבחירה בראש הלשונית, ליד %s: חודש אחד או טווח של חודשים, לפי החודש של מועד דרישת התשלום של החיוב (ובלעדיו "
         "החודש שב-B2B2C Month). כשנבחרו חודשים, ההכנסות, חובות לקוחות, %s, %s, %s ו%s הם של החיובים של החודשים "
         "האלה בלבד, וכך גם %s. ההכנסות של הסטודנטים: התקבולים לפי תאריך התקבול וההחזרים לפי תאריך ההחזר, כי אין להם תאריך חשבונית "
         "במאנדיי. השוברים לא "
         "נכללים, כי אין להם תאריך חשבונית. החיתוך מחושב בשרת לכל בחירה."
         % (_q(w["company"]), _q(TO_BE_WORD), _q(EXPECTED_WORD), _q(FORECAST_WORD), _q(INV_TITLE), _q(BILL_WORD))),
        (" · ".join([w["boxes"]] + [boxes[k] for k in BUCKETS]),
         "חובות לקוחות לפי מועד ההעברה הצפוי, בתיבות: %s (המועד לפני היום, גם בחודש הזה), שאר החודש הנוכחי, שני "
         "החודשים הבאים, %s, ו%s: חיוב שחויב בלי מועד דרישת תשלום. כל חוב בתיבה אחת, וסכום התיבות הוא חובות לקוחות. "
         "בתיבה כתוב גם כמה מהחשבוניות שבה %s. לחיצה על תיבה מסננת את הרשימה שמתחת. לשוברים אין מועד, והם לא כאן."
         % (LATE_BOX, LATER_BOX, NO_DATE_BOX, NO_TERMS_SHORT)),
        (term("by_customer", "all_invoices", "all_due", "until"),
         "שתי תצוגות של אותם חובות. חובות לפי לקוח: שורה לכל חברה עם חוב - החברה בלוח החברות, תנאי התשלום שלה, כמה "
         "חשבוניות פתוחות יש לה והחוב שלהן - שנפתחת לחשבוניות הפתוחות שלה. כל החשבוניות "
         "הפתוחות: שורה לכל חוב, ממועד ההעברה הצפוי הקרוב. בשתיהן אפשר לבחור מועד העברה צפוי: תיבה אחת, טווח של "
         "תיבות, או כל המועדים. הסה\"כ הוא של מה שהבחירה משאירה, והוא מחושב בשרת. לחיצה על חברה או על חשבונית פותחת "
         "את החברה בלשונית הלקוחות העסקיים, וממנה חוזרים לכאן."),
        (w["col_next_due"], "המוקדם מבין מועדי ההעברה הצפויים של החשבוניות הפתוחות של החברה. כשהוא עבר: באדום, וכתוב "
                            "לידו %s." % _q(w["passed"])),
        (term("col_month", "no_month"),
         "החודש של מועד דרישת התשלום, ובלעדיו החודש שב-B2B2C Month. %s: אין לחיוב אף אחד מהם. זה לא %s של לשונית "
         "הלקוחות העסקיים, ששם חיוב נספר בחודש של החשבונית שהוא מפנה אליה: חיוב שנדרש ב-30.11 עם חשבונית מ-1.12 נמצא "
         "כאן בנובמבר ושם בדצמבר." % (NO_MONTH_WORD, _q("חשבוניות לפי חודש"))),
        (term("col_open", "no_ref", "partial", "partial_unknown"),
         "בשורה של חשבונית. סכום פתוח: החוב שלה. %s: אין לה אסמכתת חשבונית במאנדיי. %s: היא שולמה חלקית, והסכום הוא מה "
         "שנשאר, ללא מע\"מ. %s: היא שולמה חלקית, וסכום ששולם (כולל מע\"מ) לא הוקלד, ולכן נספר כל הסכום לחיוב."
         % (NO_REF_WORD, w["partial"], w["partial_unknown"])),
        (" · ".join([w["months"], w["months_debts"], w["col_month_table"], w["col_total"], w["col_open_month"], w["now"]]
                    + closed + [w["year_total"]]),
         "שתי טבלאות של אותם חודשים: %s ב%s ו%s ב%s. "
         "שורה לכל חודש מינואר של השנה שעברה ועד החודש הנוכחי, אבל לא לפני ינואר %d, ושורת סה\"כ לכל שנה: כך ב-1 "
         "בינואר השנה שנסגרה נשארת כאן, החודשים שלה והסה\"כ שלה, ליד השנה החדשה. לקוחות עסקיים וסטודנטים: ההכנסות של "
         "החודש, וסה\"כ הכנסות שתיהן יחד. עדיין פתוח: החוב של החשבוניות שמועד דרישת התשלום שלהן באותו חודש, ומתוכו "
         "עבר המועד. %s שלמעלה הן של %d בלבד. כשנבחרה חברה: רק היא, בלי סטודנטים."
         % (_q(w["months"]), _q(BASIS_BOOKS), _q(w["months_debts"]), _q(BASIS_CASH), first, w["revenue"], year)
         + (" כשנבחרו חודשים ב%s: רק הם בטבלה, ושורת הסה\"כ של כל שנה היא של החודשים שנבחרו בה בלבד." % _q(CUT_WORD)
            if cut else "")),
        (" · ".join(outside[k] for k in OUTSIDE),
         "מתחת לטבלה, כשיש בהן משהו: חשבוניות ותקבולים שהחודש שלהם לפני הטבלה, אחרי החודש הנוכחי, או בלי חודש. מתחת ל%s "
         "גם כמה שורות יש בכל אחת. הם לא בהכנסות של אף שנה, והחוב שלהם כן בחובות לקוחות." % _q(w["months"])),
        (" · ".join((w["bill"], w["bill_past"], w["no_amount"])),
         "חיובים שעוד לא חויבו, לפי החודש שבו יידרש התשלום: החודש של מועד דרישת התשלום, ובלעדיו החודש שב-B2B2C Month. "
         "שורה לכל חברה, ושורת סה\"כ. העמודות: %s (החודש כבר עבר, והחיוב עוד לא חויב), החודש הנוכחי, שני החודשים "
         "הבאים, %s, ו%s. בכל תא הסכום לחיוב (ללא מע\"מ) של החיובים שיש להם סכום - %s, %s, ו%s עם סכום - ומתחתיו כמה "
         "חיובים שעוד לא חויבו אין להם עדיין סכום, למשל %s או %s: הם נספרים, ולא נכנסים לסכום. הסכום של הטבלה הוא %s. "
         "לחיצה על חברה פותחת את החיובים שלה, כל אחד בעמודה שלו עם מצב החיוב שלו, וכל חיוב נפתח בלשונית הלקוחות "
         "העסקיים. חיוב שעוד לא חויב ב%s עם סכום לא נכלל, ונאמר מתחת לטבלה."
         % (_q(BILL_PAST_WORD), _q(LATER_BOX), _q(NO_MONTH_WORD), _q(B2B_STATES["to_bill"]["label"]),
            _q(B2B_STATES["planned"]["label"]),
            _q(B2B_STATES["pending"]["label"]), _q(BILLING["7"]), _q(BILLING["9"]), _q(TO_BE_WORD), exception)),
        (" · ".join(BILL_LABELS + (B2B_STATES["exception"]["label"], BILL_NO_STATE_WORD)),
         "ליד כל חיוב שנפתח ב%s: מצב החיוב שלו בלוח B2B Charge. %s ו%s: עבר להנהלת החשבונות, ומחכה לחיוב. %s ו%s: "
         "עוד לא הגיע ל%s, ולרוב עוד אין לו סכום. %s: מצב חיוב שהמסך לא מכיר, וליד החיוב בלשונית הלקוחות העסקיים כתוב "
         "מה לבדוק. %s: מצב החיוב ריק בלוח, ובלשונית הלקוחות העסקיים חיוב כזה נמצא ב%s."
         % (_q(BILL_WORD), _q(BILLING[BILLABLE[0]]), _q(BILLING[BILLABLE[1]]), _q(BILLING[BILLABLE[2]]),
            _q(BILLING[BILLABLE[3]]), _q(BILLING[BILLABLE[0]]), _q(B2B_STATES["exception"]["label"]),
            _q(BILL_NO_STATE_WORD), _q(B2B_STATES["pending"]["label"]))),
        (term("inv_title", "inv_count", "inv_money"),
         "מחשבשבת ולא ממאנדיי, מעותק הנתונים שהשולחן קורא: בכל חודש, לפי תאריך המסמך, כמה חשבוניות מס וחשבוניות "
         "מס/קבלה תקפות הופקו לכל צד, והסכום שלהן ללא מע\"מ כפי שנרשם בחשבשבת. לקוחות עסקיים: בכרטיס של חברה, כמו "
         "בלשונית הלקוחות העסקיים, וגם בכרטיס השוברים של משרד הביטחון, שבלשונית הלקוחות העסקיים נספר בנפרד כל עוד אף "
         "חברה לא מחזיקה בו. סטודנטים: בכרטיס של סטודנט/ית, כמו בלשונית הסטודנטים, שם הסכומים כוללים מע\"מ. טיוטות, "
         "חשבונות עסקה וקבלות לא נספרים. מסמך של מיליון ₪ ומעלה ללא מע\"מ לא נכנס לחודש שלו בטבלה, כדי שטעות "
         "הקלדה לא תנפח חודש שלם: הוא מתחת לטבלה, בשורה של הצד, הסוג (חשבוניות או זיכויים) והחודש שלו, עם הסכום. "
         "זה לא ההכנסות שבטבלה שמעליה: שם חיוב נספר בחודש של מועד דרישת התשלום שלו, "
         "ותקבול של סטודנט/ית בחודש שלו. כשההשוואה לחשבשבת לא עדכנית, מוצגות החשבוניות מהעותק השלם האחרון והשעה "
         "שלו; חודש שאינו בעותק הזה מסומן במקף, וגם הסה\"כ של השנה שלו."),
        (INV_OUT,
         "מתחת לטבלה של %s, כשיש בהם משהו: הזיכויים של כל צד (חשבוניות זיכוי, וחשבונית בסכום שלילי), שלא מקטינים "
         "את מספר החשבוניות ואת הסכום שלהן; חשבוניות וזיכויים בכרטיסים שלא ברור אם הם של חברה או של סטודנט/ית; "
         "חשבוניות וזיכויים של מיליון ₪ ומעלה ללא מע\"מ באחד מחודשי הטבלה, שורה לכל צד, סוג וחודש, ולא באף שורה "
         "אחרת; ומסמכים שבעותק נתוני חשבשבת אין להם סכום ללא מע\"מ (נספרים, ולא בסכום), אין להם תאריך, או שהתאריך "
         "שלהם אחרי החודש הנוכחי (נספרים, ולא בסכום, גם של מיליון ₪ ומעלה)." % _q(INV_TITLE)),
        (term("rev_title", "rev_month"),
         "הדוח שחווה מכינה בסוף כל חודש, מחשבשבת ולא ממאנדיי. בראשו %s, ההכנסות לפי חשבון מהכרטסת, כמו ברווח והפסד. "
         "מתחתיו, מעותק הנתונים שהשולחן קורא, כל המסמכים התקפים שהופקו בחודש שנבחר, לפי תאריך המסמך - חשבוניות מס, "
         "חשבוניות מס/קבלה וזיכויים. בפתיחה מוצג החודש הקודם. הסכומים כפי שנרשמו בחשבשבת, בלי חישוב מע\"מ. סכום "
         "המסמכים יכול להיות שונה מרווח והפסד, למשל בגלל פקודות יומן, וההפרש ביניהם בשורה משלו. כשההשוואה לחשבשבת לא "
         "עדכנית, מוצג הדוח מהעותק השלם האחרון והשעה שלו." % _q(rpl.TITLE)),
        (term("rev_pl_title", "rev_pl_key", "rev_pl_not_read"), rpl.ABOUT),
        (term("rev_pl_docs", "rev_pl_gap"), rpl.GAP_ABOUT),
        (term("rev_split", "rev_excl", "rev_share", "rev_side_b2b", "rev_side_students", "rev_side_unclear", "rev_total"),
         rv.SPLIT_ABOUT),
        (term("rev_students", "rev_docs", "rev_sum", "rev_line_invoice_receipts", "rev_line_invoices",
              "rev_line_credits", "rev_line_net", "rev_credits_share"), rv.STUDENTS_ABOUT),
        (term("rev_b2b", "rev_share_b2b", "rev_total_b2b"), rv.B2B_ABOUT),
        (term("rev_credits", "rev_mark_refund", "rev_mark_refund_pending", "rev_mark_cancelled", "rev_mark_unknown"),
         rv.MARKS_ABOUT),
        (term("rev_documents", "rev_col_number", "rev_col_date", "rev_col_doc_type", "rev_col_customer",
              "rev_col_type_of", "rev_type_b2b", "rev_type_students", "rev_type_unclear", "rev_col_incl", "rev_col_excl",
              "rev_col_mark", "rev_col_why", "rev_col_key", "rev_col_card"),
         "כל המסמכים של החודש, לפי התאריך: המספר בחשבשבת, הסוג, הלקוח (חברה מלוח החברות, או השם של הכרטיס), סוג הלקוח, "
         "והסכום כולל מע\"מ וללא מע\"מ, זיכוי בסכום שלילי. ליד זיכוי: הסימון שלו ולמה. מסמך שחשבשבת לא מצאה בבדיקה "
         "האחרונה נשאר בכל הסכומים עד שאדם מאשר שהוא באמת לא קיים, וכתוב לידו. קובץ האקסל של הדוח בנוי כמו הקובץ של "
         "חווה: גיליון סיכום, ושלושה גיליונות של מסמכים, אחד לכל סוג, עם מפתח החשבון ושם החשבון בחשבשבת. כרטיס שנמצא "
         "לפי החיובים של חברה מוצג בשם החברה. מפתח של שש ספרות ומעלה, כמו מספר זהות, לא נשמר בעותק, ולכן התא שלו "
         "ריק. בכל גיליון מסמכים יש את כל סוגי הלקוחות, והסינון לפי \"סוג לקוח\" נותן את השורה של כל אחד."),
        (term("small_vouchers", "vouchers_balance", "vouchers_approved"),
         "%s של %s בלשונית הסטודנטים, ומתוכה החלק %s, כל אחד מהם מחולק ב-%s: רק מחזורים עם מחיר במסלול %s. זו כל "
         "היתרה, בכל סטטוס של השובר; ב%s נכללים רק %s."
         % (ch.BALANCE_WORD, _q(ch.VIEW_WORD), _q(ch.PARTS["approved"]["label"]), vat, _q(ch.TRACK_LABEL),
            _q(EXPECTED_WORD), " ו".join(_q(ch.PARTS[k]["label"]) for k in VOUCHERS_COUNTED))),
        (w["refunds"], "השיבוץ בלשונית הסטודנטים: כמה החזרים אושרו והכסף עוד לא יצא, וסכום לזיכוי שלהם, מחולק ב-%s."
                       % vat),
        (term("receipts", "receipts_late_one", "receipts_late", "receipts_oldest"),
         "השיבוץ בלשונית הסטודנטים: כמה תקבולים מחכים לשליחת קבלה; כמה מהם מחכים שבוע ומעלה, באדום כמו ברשימה; וכמה "
         "ימים מחכה הוותיק שבהם מהתאריך שלו: תאריך התקבול, או תאריך יצירת השורה כשאין תאריך תקבול."),
        (term("books", "books_students", "books_companies", "books_documents", "books_unclear"),
         "המספר הגדול: הסימונים של חשבשבת על תקבולים וחיובים מ-%s ואילך שב%s של שתי הלשוניות, ולידו כמה בכל אחת. "
         "%s: כמה מסמכים ברשימות בשם הזה שמתחת ל%s בשתי הלשוניות. %s: כמה מסמכים ברשימה %s שמתחתן. רק כשההשוואה "
         "לחשבשבת עדכנית; אחרת כתוב למה, ולא אפס."
         % (BOOKS_ERA_SAID, _q("לטיפול"), BOOKS_LIST_TITLE, _q("לטיפול"), BOOKS_UNCLEAR_WORD, _q(BOOKS_UNCLEAR_TITLE))),
        (w["total"], "כל סכום ושורת סה\"כ בלשונית מחושבים בשרת ולא בדפדפן, גם כשנבחרו חברה או מועד."),
    ]
    apart = [
        ("סטודנטים שמשלמים בעצמם", "השולחן לא מחשב להם יתרה: %s מכסה רק את מסלול השוברים. מה ששילמו נמצא בהכנסות."
                                   % _q(ch.VIEW_WORD)),
        ("חיובים שעוד לא חויבו ב%s" % exception,
         "סטטוס תשלום %s לפני מצב חיוב %s, או תווית שהמסך לא מכיר: חיוב כזה לא באף סכום כאן, גם לא ב%s, ונאמר "
         "מתחת ל%s ומתחת ל%s. בלשונית הלקוחות העסקיים הוא ב%s."
         % (_q(B2B_PAY[BP_PAID]), billed, _q(TO_BE_WORD), _q(EXPECTED_WORD), _q(BILL_WORD), exception)),
        ("חיובים בלי סכום",
         "חיוב בלי סכום לחיוב (ללא מע\"מ) לא נספר באף סכום כאן: לא בהכנסות, לא בחובות לקוחות ולא ב%s. כמה כאלה שעוד "
         "לא חויבו יש לכל חברה ובכל חודש כתוב ב%s, וכמה בסך הכל מתחת ל%s; חיוב כזה שכבר חויב, מתחת להכנסות."
         % (_q(TO_BE_WORD), _q(BILL_WORD), _q(EXPECTED_WORD))),
        ("עסקאות חתומות בלי חיוב", "עסקה שעוד אין לה חיוב בלוח B2B Charge אינה באף מספר כאן."),
        (w["amount_with_vat"],
         "ליד חובות לקוחות: כמה חיובים הוקלדו כנראה כולל מע\"מ בסכום לחיוב (ללא מע\"מ), כי הסכום שלהם הוא סכום "
         "החשבוניות שלהם בחשבשבת כולל מע\"מ. הסיכום לא מתקן אותם: הם נספרים כפי שהוקלדו. רק כשההשוואה לחשבשבת עדכנית."),
    ]
    monday = [
        ("אסמכתת חשבונית", "עמודה בלוח B2B Charge: המספר של החשבונית שהופקה על החיוב."),
        ("תנאי תשלום", "עמודה בלוח החברות, של החברה בחיוב. ממנה נספר מועד ההעברה הצפוי."),
        ("מועד דרישת תשלום", "עמודה בלוח B2B Charge. לפיה החודש של החיוב, וממנה נספר מועד ההעברה הצפוי."),
        ("B2B2C Month", "עמודה בלוח B2B Charge: החודש שהחיוב שייך לו, בכתיב שנה-חודש. לפיה החודש של חיוב בלי מועד דרישת "
                        "תשלום."),
    ]

    def items(pairs) -> list[dict]:
        return [{"term": t, "text": x} for t, x in pairs]
    return [{"title": LEGEND_TITLES[0], "items": items(words)}, {"title": "מה לא נכנס", "items": items(apart)},
            {"title": LEGEND_TITLES[3], "items": items(monday)}]


def legend_terms(legend: list[dict]) -> set[str]:
    """Every word a legend defines (a term of several words is split on " · "), as view.legend_terms reads a tab's."""
    return {x for part in legend for item in part["items"] for x in item["term"].split(" · ")}
