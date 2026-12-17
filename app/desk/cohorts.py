"""The desk's students by cohort, "לפי מחזור" (Analiza-Monday backlog 0313; D4 of backlog 0301): Chava's request of 26.11,
built before the switch on Nadav's go. In each cohort with a price: what its students should pay, what came in, and what
is still to come, each student's balance in one of Chava's parts by the voucher status of their enrollment.

WHICH COHORTS: those on the voucher track only - Registration Flow (`color_mm31k62f`) "שוברים משרד העבודה", by index
(app/desk/reading.py VOUCHER_TRACK). Chava's parts are voucher statuses, which mean something there only; a cohort on another
track is not shown and is counted nowhere, priced or not. The reading reads every cohort on the track, whether or not a
payment links to it (`TRACK`), so a cohort whose students paid nothing yet is here, its students owing the whole price.

WHERE EACH NUMBER COMES FROM (the backlog, from the runbook voucher-completion-payment and the boards, read 26.11):
1. THE PRICE: the cohort's "מחיר" (`text_mm5fhydb`), a TEXT column typed "10,000" or "12000": one clean number (`price_of`),
   or the cohort is listed without money and says why (UNPRICED_WHY): no price, a price that is not one number, a price of
   0, or a cohort whose Status is "בוטל". The student pays the whole price; the voucher is the ministry's refund to the
   student (Annex ו'), so no voucher is money the desk counts.
2. THE STUDENTS: from Enrollments, not from the payments - every enrollment whose own cohort link names the cohort (the
   reading reads them through the cohort's link to its enrollments, app/desk/reading.py `roster_ids`). A student who paid
   nothing owes the whole price.
   - In the count: an enrollment whose Status (`color_mm0sxcvn`) is in ENROLLMENT_IN, by index: נרשם (1) only - the "IN"
     set the helper's enrollee count keeps (knowledge b2c-flow, Cohorts `numeric_mm4dhhjx`): {1} since 17.12, {1,2,3,4}
     before. On 17.12 פעיל (2), At Risk (3), סיים (4) and ביקשה החזר (8) were deleted from the board, no item holding them,
     and monday may give a deleted index to a label added later, so those four indices mean nothing here. Any other -
     Registered (0, unused), עבר לקורס אחר (5), ביטל השתתפות (6), Frozen (7), an empty cell, a label added later, one of
     the four deleted indices - is out, as the helper counts it, and listed with why, never dropped.
   - One student per person: a person's enrollments in the cohort (their Directory link, `board_relation_mm0spa0g`) are one
     student, as the helper counts; an enrollment without the link is a student of its own.
   - An enrollment linked to two cohorts is in neither count: it is listed in both, out, with why.
   - An archived enrollment or cohort is read as any other (the reader keeps it, its `state` saying so): a refresh cannot
     see an item archived - its time does not move - and the desk lays a refresh over a full reading the same either way.
     An archived enrollment is counted until its Status says otherwise, as the helper's count keeps it until the cohort
     is touched (knowledge backlog 0157).
3. WHAT A STUDENT PAID: the Student Charge rows linked to their enrollments in the cohort, each row's `net` - what the desk
   counts as "התקבלו" less "הוחזרו" (app/desk/view.py `_b2c_row`, its money reused, never forked: only a status that brought
   money in, a refund netted, never above what came in). The deposit, and the balance row the helper opens when sales mark
   "אושר - יתרה שולמה", "<student> | השלמת תשלום". A row linked to the enrollments of two students, or of two cohorts, is
   counted for no student and said on each cohort it names (`shared`), in its "שולם בפועל" (THE SUMS TIE): a student's
   balance would count it twice otherwise.
   - A payment the desk files under the cohort by its lead, with no enrollment (born before the lead was converted, and not
     yet linked: backlog 0105 counted 63 of 417 on 03.09): the student's whose enrollment in the cohort links to its lead
     (Enrollments' "קישור לליד", `EN["lead"]`, the conversion's back-link), or who is its lead's person (Leads' "Student
     Directory", `LD["person"]`) or its own enrollment's - when exactly one student of the cohort is (`_lead_payer`),
     whatever their standing, and said on them (`by_lead`). None, or two: it is no student's, so no balance holds it, and
     it is said on the cohort (`unlinked`), its line too, as money that came in for the cohort - in its "שולם בפועל" - and
     left no balance smaller (the review of D4: a guess would hide money still to collect).
4. WHERE THE BALANCE IS: the price less what the student paid, never below 0 (more is `overpaid`, said, and never netted
   against another student's balance). It sits in one part by the voucher status (`color_mm5fr6d6`, by INDEX, never by its
   text; the runbook's live set): PARTS, in Chava's order (her answer of 26.11) - "אושר - ממתין לתשלום" (1) first,
   "הוגש – ממתין להחלטה" (0), "בטיפול מטה" or "ממתין לתקציב" (8, 9), "טרם הוגש" (17) - and two of the desk's own:
   "אושר - יתרה שולמה" (4) with a balance left, where the payments do not show what sales marked, and "שובר ללא סיווג": an
   empty status, the grey empty label (5), a label this module does not know, or a person whose enrollments say two
   statuses. Never hidden. "נדחה" and "נדחה - קיבל מלגה מאנליזה" (2, 3) are waived: no balance, the waiver recorded on the
   enrollment only. "ביטל השתתפות" (6, 7) and "לא רלוונטי" (10) are out of the count.

THE SUMS TIE: a cohort's every figure is the sum of its students' - the expected, each part, the balance and what was paid
over the price - and for each student expected = paid + balance - overpaid, to the agora (Decimal end to end).
`checks["ties"]` says so, and the tests hold it. "שולם בפועל" is everything that came in (Chava's word in backlog 0313:
"כמה כבר התקבל בסך הכול"): what the waived and the out paid too (the review of D4), and (the QA of 26.11, 3) the money
filed under the cohort that no student holds, `unlinked` and `shared`: a line's paid is its students' and those two
(`_line_sums`). That money stays in no student's row and makes no balance smaller, so the line's balance, its students',
may be more than is really missing, as the legend says. The waived and the out's expected is what they paid - the balance
was waived, or they left - and their balance 0, so the line still ties; what they paid is said apart as well
(`waived_paid`, `out_paid`). So a line's expected is its price for each student counted, and what the waived and the out
paid; and it is what its students paid and what is still to come. And the line ties to the payments, summed apart from its
students (the review of D4): everything the list files under the cohort (`filed`: the payments whose `cohort_id` is the
cohort, and one it files under none because its enrollments name more than one, under each of them) is its paid, and in
the number of payments its students' and those said beside them; so a payment lost between the list and the view, or
counted twice, is said above the table (NOT_TIED), and the file is never complete. A payment whose enrollments name two
cohorts is in the paid of each, so a total of several cohorts may hold it twice, as the legend says.

WHEN IT IS NOT SHOWN (the review of D4): the reading could not read the cohorts on the voucher track (app/desk/reading.py
`cohorts_read`, COHORTS_UNREAD: monday refused the filter, answered it in another shape, showed no board, or the request
failed), or the enrollments of those with a price (step 5). The part then holds no cohort and no money, `state` "unread",
and says why in its own words (UNREAD_SAID); the rest of the desk is read and shown as always. And when its own
computation fails (app/desk/view.py `_cohorts_of`): the part alone says so (`state` "error"), never the view of both tabs.
A part that is not "ok" is never exported as complete (`checks["ties"]`).

WHAT IT IS NOT: a writer, or a second money rule. It reads the reading and the desk's own payment rows; nothing here asks
monday, and the page adds no money up (frontend/finance.js draws these sums, and the totals of a filtered list come from
GET /api/desk/totals).
"""
from __future__ import annotations

import re
import unicodedata
from collections import OrderedDict, defaultdict
from decimal import Decimal
from typing import Any, Optional

from ..recon.receipt_dates import _clean
from .reading import CO, COHORT_CANCELLED, EN, LD, SC, _uniq, on_track
from .view import UNNAMED_LABEL, VOUCHER, ZERO, _cohort_meta, _dsum, _q, _quoted, label_of

# The enrollment's Status (color_mm0sxcvn) that is in the count, by index: the helper's "IN" set, {1} since 17.12. 2, 3, 4
# and 8 were deleted from the board that day and are never read as their old labels (a new label may reuse an index)
ENROLLMENT_IN = OrderedDict([("1", "נרשם")])
# The voucher status (color_mm5fr6d6) by index: its part, waived, or out. Any other index - "" (empty), "5" (the grey empty
# label), one added in monday later - is "no_status"
PART_OF = {"1": "approved", "0": "submitted", "8": "hq", "9": "hq", "17": "not_submitted", "4": "settled"}
WAIVED = ("2", "3")       # נדחה, נדחה - קיבל מלגה מאנליזה: the waiver is recorded on the enrollment only
OUT = ("6", "7", "10")    # ביטל השתתפות - דחייה, ביטל השתתפות - אחר, לא רלוונטי: outside the count

# ---------------------------------------------------------------- the words (the page, its legend and the Excel file)
VIEW_WORD = "לפי מחזור"
PRICE_WORD = "מחיר"                    # monday's own title, on the Cohorts board
STUDENTS_WORD = "סטודנטים בצפי"         # not the tab's "סטודנטים" (people by their payments)
EXPECTED_WORD, PAID_WORD, BALANCE_WORD = "צפי תשלום", "שולם בפועל", "יתרה לגבייה"   # the request's words (backlog 0313)
# what "שולם בפועל" is, said when it is pointed at (Gemini's review of 26.11 asked for "תקבולים נטו"; Chava's word stays)
PAID_TITLE = "כל מה שכבר נכנס, אחרי ניכוי החזרים"
OVERPAID_WORD = "שולם מעבר למחיר"
WAIVED_WORD, OUT_WORD = "ויתור", "מחוץ לחשבון"
NO_STATUS_LABEL = "שובר ללא סיווג"
UNPRICED_TITLE = "מחזורים ללא חישוב"
UNLINKED_WORD, SHARED_WORD = "תקבולים בלי הרשמה", "תקבול עם שיוך מרובה"
# under the figures when a line holds one (Gemini's review of 26.11: said only in the legend until then)
SHARED_NOTE = ("%s נספר בכל אחד מהמחזורים שלו, ולכן בסכום של כמה מחזורים הוא עשוי להיספר יותר מפעם אחת."
               % _q(SHARED_WORD))
# the enrollment's "Status" (`color_mm0sxcvn`), said in Hebrew inside a Hebrew sentence (QA of 26.11, 7: "מחוץ לחשבון: Status
# "Frozen""); its labels stay as monday has them, and the legend says which column it is
ENROLLMENT_STATUS_WORD = "סטטוס ההרשמה"
_IN_LABELS = _quoted(list(ENROLLMENT_IN.values()))    # one label alone, or '"א", "ב" או "ג"'

# Chava's parts, in her order, each in her words (backlog 0313, her answer of 26.11); then the desk's two. `about` is the
# legend's sentence, the part's label is its column's header
PARTS = OrderedDict([
    ("approved", {"label": VOUCHER["1"], "about": "השובר אושר, והיתרה עוד לא שולמה: כסף שכבר היה צריך להיכנס, הכי חשוב. "
                                                  "הראשון מבין החלקים, ומודגש. אחרי הגבייה מכירות מסמנים %s."
                                                  % _q(VOUCHER["4"])}),
    ("submitted", {"label": VOUCHER["0"], "about": "הבקשה לשובר הוגשה, וממתינה להחלטה: צפי תוך שבועיים."}),
    ("hq", {"label": "%s / %s" % (VOUCHER["8"], VOUCHER["9"]),
            "about": "%s או %s: צפי תוך חודשיים." % (_q(VOUCHER["8"]), _q(VOUCHER["9"]))}),
    ("not_submitted", {"label": VOUCHER["17"], "about": "הבקשה לשובר עוד לא הוגשה: צפי לא ודאי. מוצג בנפרד ולא נמחק, כדי "
                                                        "לראות כמה כסף תלוי שם."}),
    ("settled", {"label": VOUCHER["4"] + ", וחסר בתקבולים",
                 "about": "סטטוס השובר %s, ובתקבולים של הסטודנט/ית נכנס פחות מהמחיר: שורת %s חסרה, או שהסכום בה אחר. "
                          "לבדוק את התקבולים. העמודה מופיעה רק כשיש בה סכום." % (_q(VOUCHER["4"]), _q("השלמת תשלום"))}),
    ("no_status", {"label": NO_STATUS_LABEL,
                   "about": "סטטוס השובר ריק, תווית שהמסך לא מכיר, או שתי הרשמות של אותו/ה סטודנט/ית עם שני סטטוסים: "
                            "היתרה מוצגת כאן, ולא נעלמת."}),
])
PART_INDEX = {k: i for i, k in enumerate(PARTS)}
# a part's column is on the page and in the file only when a cohort shown has something in it ("settled": normally none)
PART_OPTIONAL = ("settled",)

UNPRICED_WHY = OrderedDict([("empty", "אין מחיר"), ("unreadable", "המחיר אינו מספר אחד"), ("zero", "המחיר 0"),
                            ("cancelled", "המחזור בוטל")])

# what the page says above the table, and the legend's part on the students' tab
TRACK_LABEL = "שוברים משרד העבודה"   # Registration Flow's label at VOUCHER_TRACK, as monday spells it
# QA of 26.11 (E): the view's figures stand where the list's "התקבלו" (every payment) stood, and its "שולם בפועל" is the
# voucher cohorts' only: said above them, and in the legend
TRACK_ONLY = "מחזורי שוברים בלבד"
FIGS_NOTE = ("הסכומים כוללים מע\"מ ומוצגים רק עבור מחזורי שוברים עם מחיר. %s הוא התקבולים בניכוי החזרים במחזורים "
             "אלה; \"התקבלו\" ברשימה כולל את כלל התקבולים לפני ניכוי החזרים." % "\"שולם בפועל\"")
# the one sentence that says which cohorts the view holds (above the table, and in the legend)
TRACK_SAID = ("מוצגים רק מחזורים שנוהל ההרשמה שלהם %s, והחלקים הם סטטוסי השובר. מחזור במסלול אחר לא מוצג ולא נספר, גם "
              "כשיש לו מחיר." % _q(TRACK_LABEL))
ABOUT = ("לכל מחזור עם מחיר: %s (המחיר כפול הסטודנטים, ועוד מה ששילמו סטודנטים עם ויתור או מחוץ לחשבון), %s (כל "
         "מה שנכנס) ו%s, שמחולקת לפי סטטוס השובר של כל סטודנט/ית. החלק %s מוצג ראשון, כי זה כסף שכבר היה צריך "
         "להיכנס. %s לחיצה על מחזור פותחת את הסטודנטים שלו, וכל יתרה של סטודנט/ית מופיעה בעמודה של החלק שלה. "
         "הקוד של מחזור והשם של סטודנט/ית פותחים אותם במאנדיי."
         % (EXPECTED_WORD, PAID_WORD, BALANCE_WORD, _q(VOUCHER["1"]), TRACK_SAID))
LEGEND_TITLE = VIEW_WORD
LEGEND = [
    (VIEW_WORD, ABOUT),
    (TRACK_ONLY, "מעל התצוגה %s: הנתונים שלה הם רק של מחזורי השוברים עם מחיר. %s ברשימת התקבולים הוא כל מה שנכנס, ולכן "
                 "הוא גדול מ%s כאן." % (_q(VIEW_WORD), _q("התקבלו"), _q(PAID_WORD))),
    (STUDENTS_WORD,
     "ההרשמות של המחזור בלוח ההרשמות ש%s שלהן %s, הרשמה אחת לכל אדם (לפי Person); בלי מי שהשובר שלו נדחה, ביטל "
     "השתתפות או לא רלוונטי. גם מי שלא שילם/ה כלום." % (ENROLLMENT_STATUS_WORD, _IN_LABELS)),
    (EXPECTED_WORD, "המחיר כפול מספר ה%s, ועוד מה ששילמו סטודנטים עם %s או %s (אצלם הצפי הוא מה ששילמו, והיתרה 0): "
                    "מה שהיה צריך להיכנס מכולם." % (STUDENTS_WORD, _q(WAIVED_WORD), _q(OUT_WORD))),
    (PAID_WORD, "כל מה שכבר נכנס, אחרי ניכוי החזרים: סכום ששולם בתקבולים של ההרשמות בלוח Student Charge, %s פחות %s, כמו בשאר המסך - "
                "המקדמה, ושורת %s שנפתחת כשמכירות מסמנים %s. גם מה ששילמו סטודנטים עם %s או %s, ובשורת המחזור גם %s "
                "ו%s, שלא נספרים לאף סטודנט/ית."
     % (_q("התקבלו"), _q("הוחזרו"), _q("השלמת תשלום"), _q(VOUCHER["4"]), _q(WAIVED_WORD), _q(OUT_WORD),
        _q(UNLINKED_WORD), _q(SHARED_WORD))),
    (BALANCE_WORD, "לכל סטודנט/ית: המחיר פחות %s, ולא פחות מ-0. היתרה של המחזור היא סכום היתרות, מחולקת לחלקים לפי סטטוס "
                   "השובר:" % PAID_WORD),
] + [(p["label"], p["about"]) for p in PARTS.values()] + [
    (WAIVED_WORD, "שובר %s או %s: הוויתור על היתרה מתועד בהרשמה בלבד, ולכן אין יתרה. מוצג ברשימה, ולא נספר ב%s; מה "
                  "ששילם/ה נספר ב%s, וגם בצפי." % (_q(VOUCHER["2"]), _q(VOUCHER["3"]), STUDENTS_WORD, PAID_WORD)),
    (OUT_WORD, "%s, %s או %s, הרשמה ש%s שלה אינו %s, או הרשמה שמקושרת ליותר ממחזור אחד: מוצגת ברשימה עם הסיבה, "
               "ולא נספרת ב%s וביתרה; מה ששולם בה נספר ב%s, וגם בצפי."
     % (_q("ביטל השתתפות - דחייה"), _q("ביטל השתתפות - אחר"), _q(VOUCHER["10"]), ENROLLMENT_STATUS_WORD, _IN_LABELS,
        STUDENTS_WORD, PAID_WORD)),
    (OVERPAID_WORD, "סטודנט/ית ששילם/ה יותר מהמחיר: היתרה 0, והעודף מוצג ליד השם ובשורת המחזור, ולא מקטין יתרה של אחר/ת."),
    (UNLINKED_WORD, "תקבולים שהמסך משייך למחזור לפי הליד מקור, כי אין להם הרשמה, ואין לדעת של מי מהסטודנטים הם: אף "
                    "הרשמה במחזור לא מקושרת לליד שלהם או לאדם שלו, או יותר מאחת. הם נספרים ב%s של המחזור ולא יורדים "
                    "מאף יתרה, ולכן היתרה של המחזור עשויה להיות גדולה ממה שבאמת חסר. מוצגים בשורת המחזור." % _q(PAID_WORD)),
    (SHARED_WORD, "תקבול שמקושר להרשמות של כמה סטודנטים, או של כמה מחזורים: לא נספר לאף סטודנט/ית, כדי שלא ייספר "
                  "פעמיים, ונספר ב%s של המחזור. תקבול של כמה מחזורים נספר בכל אחד מהם, ולכן בסך הכול של כמה מחזורים "
                  "הוא עשוי להיספר יותר מפעם אחת." % _q(PAID_WORD)),
    (UNPRICED_TITLE, "מחזורים במסלול %s בלי מחיר, שהמחיר בהם אינו מספר אחד או 0, או שבוטלו: מוצגים עם הסיבה, בלי צפי "
                     "ובלי יתרה." % _q(TRACK_LABEL)),
    (PRICE_WORD, "עמודה בלוח המחזורים: המחיר המלא שהסטודנט/ית משלם/ת. השובר הוא ההחזר של משרד העבודה לסטודנט/ית "
                 "(נספח ו'), ולכן אינו יורד מהמחיר."),
    (ENROLLMENT_STATUS_WORD, "העמודה %s בלוח ההרשמות: מצב ההרשמה, למשל %s או %s. התווית מוצגת כפי שהיא במאנדיי."
     % (_q("Status"), _q("נרשם"), _q("ביטל השתתפות"))),
]

# A student's chips: the server's words, the page draws them as sent; each is in the legend (NOTES_SAID)
NOTES = {"voucher_conflict": "בהרשמות של הסטודנט/ית שני סטטוסי שובר",
         "voucher_unknown": "תווית שובר שהמסך לא מכיר",
         "payment_uncounted": "תקבול שהמסך לא סופר בכסף",
         "overpaid": OVERPAID_WORD,
         "enrollments": "כמה הרשמות במחזור",
         "by_lead": "תקבול לפי הליד"}
NOTES_SAID = {"voucher_conflict": "לאותו אדם כמה הרשמות במחזור, ובכל אחת סטטוס שובר אחר: היתרה ב%s, עד שיתוקן בהרשמה."
                                  % _q(NO_STATUS_LABEL),
              "voucher_unknown": "בסטטוס השובר תווית שנוספה במאנדיי אחרי שהמסך נבנה: היתרה ב%s." % _q(NO_STATUS_LABEL),
              "payment_uncounted": "לסטודנט/ית תקבול שסכום ששולם בו לא הוקלד, או שבסטטוס התשלום שלו תווית שהמסך לא מכיר: "
                                   "הוא לא נספר ב%s, ולכן היתרה גדולה ממה שבאמת חסר." % _q(PAID_WORD),
              "enrollments": "לאותו אדם כמה הרשמות במחזור: הן סטודנט/ית אחד/ת, והתקבולים של כולן נספרים יחד.",
              "by_lead": "תקבול שמקושר לליד ולא להרשמה (נוצר לפני ההמרה לסטודנט/ית, והקישור עוד לא נוסף): נספר לסטודנט/ית "
                         "כי ההרשמה שלה/ו במחזור מקושרת לאותו ליד, או שהליד הוא של אותו אדם, ואין עוד סטודנט/ית כזה/ו "
                         "במחזור."}
# said above the table when a line does not tie to its students: a fault of the server's, and the file is not exported
NOT_TIED = "הסכומים של מחזור לא מתאזנים עם הסטודנטים שלו או עם התקבולים שלו. יש לפתוח פנייה בפורטל אנליזה לבדיקת התקלה בשרת."
# said in place of the table when the reading could not read the cohorts (app/desk/reading.py COHORTS_UNREAD): what was not
# read, why in its own words, and that nothing else is touched (the review of D4)
_TRACK_LIST = "רשימת המחזורים במסלול %s" % _q(TRACK_LABEL)
UNREAD_SAID = OrderedDict([
    ("track_refused", "מאנדיי לא קיבלה את הבקשה ל%s." % _TRACK_LIST),
    ("track_shape", "התשובה של מאנדיי ל%s לא הגיעה בצורה שהמסך ביקש." % _TRACK_LIST),
    ("track_not_visible", "מאנדיי לא הראתה את לוח המחזורים בבקשה ל%s." % _TRACK_LIST),
    ("track_failed", "הבקשה למאנדיי ל%s לא הצליחה." % _TRACK_LIST),
    ("students_failed", "הבקשה למאנדיי להרשמות של המחזורים עם מחיר לא הצליחה."),
])
UNREAD_HEAD = "התצוגה %s לא מוצגת בקריאה הזאת: " % _q(VIEW_WORD)
UNREAD_TAIL = " שאר המסך נקרא כרגיל, והתצוגה תחזור בקריאה הבאה שתצליח."
# said in its place when its own computation failed (app/desk/view.py `_cohorts_of`): a fault of the server's
CRASHED_SAID = ("התצוגה %s לא מוצגת: החישוב שלה נכשל. יש לפתוח פנייה בפורטל אנליזה לבדיקת התקלה בשרת. שאר המסך מוצג כרגיל."
                % _q(VIEW_WORD))
OUT_WHY = {"status": ENROLLMENT_STATUS_WORD, "voucher": "סטטוס השובר", "cohorts": "ההרשמה מקושרת ליותר ממחזור אחד"}

# The table's columns, once, for the page and its Excel file: (key, header, kind, shown_when). A column with `shown_when`
# (a part's key) is drawn only when a cohort shown has money in it - on the page and in the file alike. The page says the
# price and the students counted under the cohort's name (FOLDED), so its table fits monday's widths of 1280 and 1400 with
# sums as long as real ones (QA 4 of 24.11); the file keeps them as columns. The money in one order, the figures above the
# table's too (QA of 26.11, 2: "יתרה לגבייה" stood last, after its parts, and the figures in another order): what should
# come in, what came in, what is still to come, then where it is - the parts, "אושר - ממתין לתשלום" first
COLUMNS = [("cohort", "מחזור", "text", ""), ("price", PRICE_WORD, "amount", ""), ("students", STUDENTS_WORD, "int", ""),
           ("expected", EXPECTED_WORD, "money", ""), ("paid", PAID_WORD, "money", ""),
           ("balance", BALANCE_WORD, "money", "")] + \
          [("part_" + k, p["label"], "money", k if k in PART_OPTIONAL else "") for k, p in PARTS.items()]
FOLDED = ("price", "students")
# what a cohort's line and the totals sum (a part as part_<key>)
SUM_FIELDS = ("expected", "paid", "balance", "overpaid", "waived_paid", "out_paid")
COUNT_FIELDS = ("students", "waived", "out")


# ---------------------------------------------------------------- the price
_PRICE = re.compile(r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]{1,2})?")
_SHEKEL = ("₪", "ש\"ח", "ש״ח")


def price_of(text: Any) -> tuple:
    """(the price, "") from a cohort's "מחיר" as typed: one number, its thousands with commas or without, at most agorot,
    a "₪" or "ש"ח" beside it - or (None, why): "empty"; "unreadable", anything else (two numbers, a range, words, a "10 000",
    a number the reading masked as an ID); "zero". Never a guess: a price that is not one clean number is said, not read.
    An invisible mark a right-to-left editor leaves (RLM, LRM, an embedding, a no-break space) is a space, by A1's own text
    cleaning (app/recon/receipt_dates.py `_clean`, reused): at the edge of the number it is trimmed, so "\u200f12,000" is
    12,000 as the page shows it; inside it the price is unreadable, never another number (the review of D4)."""
    t = _clean(unicodedata.normalize("NFKC", str(text or "")))
    for s in _SHEKEL:
        t = t.replace(s, "")
    t = t.strip()
    if not t:
        return None, "empty"
    if not _PRICE.fullmatch(t):
        return None, "unreadable"
    value = Decimal(t.replace(",", ""))
    return (value, "") if value > 0 else (None, "zero")


# ---------------------------------------------------------------- the students
def _id_key(row: dict) -> tuple:
    """An item in id order (numeric, as its digits): what a list is read in, so nothing depends on the order read."""
    s = str(row["id"])
    return len(s), s


def _person(e: dict) -> str:
    """Who an enrollment is: its Directory person, or the enrollment itself without one (the helper's rule)."""
    ids = _uniq(e.get(EN["person"]) or [])
    return "P:" + ids[0] if ids else "E:" + str(e["id"])


def _why_out(e: dict, cohorts_of: dict) -> str:
    """Why an enrollment is not in its cohort's count ("" when it is): linked to more than one cohort, or a Status not IN."""
    if len(cohorts_of[str(e["id"])]) > 1:
        return "cohorts"
    return "" if label_of(e, EN["status"])[0] in ENROLLMENT_IN else "status"


def _label_said(idx: str, label: str) -> str:
    """A status as the page writes it: its label, "תווית בלי שם" for a value with no label, "ריק" for an empty cell."""
    return label or (UNNAMED_LABEL if idx else "ריק")


def _student(enrollments: list, cohorts_of: dict, price: Decimal, payments: list,
             by_lead: frozenset = frozenset()) -> dict:
    """One student of a cohort: their enrollments there (id order), what they paid, and where their balance is. `by_lead`:
    the payments of theirs the desk files by their lead (`_lead_payer`), said on them."""
    ins = [e for e in enrollments if not _why_out(e, cohorts_of)]
    first = (ins or enrollments)[0]
    s_idx, s_label = label_of(first, EN["status"])
    notes: list = []
    standing, part, said = "counted", "", ""
    if not ins:
        standing, why = "out", _why_out(first, cohorts_of)
        v_idx, v_label = label_of(first, EN["voucher"])
        said = "%s: %s" % (OUT_WORD, OUT_WHY["cohorts"] if why == "cohorts"
                           else "%s %s" % (OUT_WHY["status"], _q(s_label) if s_label else _label_said(s_idx, s_label)))
    else:
        vouchers = OrderedDict()
        for e in ins:
            idx, label = label_of(e, EN["voucher"])
            if idx:
                vouchers.setdefault(idx, label)
        if len(vouchers) > 1:
            v_idx, v_label, part = "", " / ".join(_label_said(i, x) for i, x in vouchers.items()), "no_status"
            notes.append("voucher_conflict")
        else:
            v_idx, v_label = next(iter(vouchers.items()), ("", ""))
            if v_idx in WAIVED:
                standing, said = "waived", "%s: %s" % (WAIVED_WORD, _q(v_label or VOUCHER[v_idx]))
            elif v_idx in OUT:
                standing, said = "out", "%s: %s" % (OUT_WORD, _q(v_label or VOUCHER[v_idx]))
            else:
                part = PART_OF.get(v_idx, "no_status")
                if v_idx and v_idx not in VOUCHER:
                    notes.append("voucher_unknown")
    paid = _dsum(p["net"] for p in payments)
    counted = standing == "counted"
    balance = max(price - paid, ZERO) if counted else ZERO
    overpaid = max(paid - price, ZERO) if counted else ZERO
    if any({"amount_missing", "status_unknown"} & set(p.get("flags") or ()) for p in payments):
        notes.append("payment_uncounted")
    if overpaid:
        notes.append("overpaid")
    if len(enrollments) > 1:
        notes.append("enrollments")
    if any(str(p["id"]) in by_lead for p in payments):
        notes.append("by_lead")
    return {"id": str(first["id"]), "name": first.get("name") or "", "enrollments": [str(e["id"]) for e in enrollments],
            "status": _label_said(s_idx, s_label), "status_idx": s_idx,
            "voucher": _label_said(v_idx, v_label), "voucher_idx": v_idx,
            "standing": standing, "part": part, "said": said,
            # the expected: the price for a student counted; for a waived or an out one what they paid (the review of D4)
            "price": price if counted else None, "expected": price if counted else paid, "paid": paid,
            "balance": balance, "overpaid": overpaid,
            "payments": [str(p["id"]) for p in payments],
            "notes": [NOTES[k] for k in notes], "flags": notes}


def _lead_payer(r: dict, groups: dict, lead_of: dict, lead_person: dict, person_of: dict) -> Optional[str]:
    """The one student of a cohort (their person key in `groups`) a payment the desk files there by its lead is, or None:
    those one of whose enrollments in the cohort links to the payment's lead ("קישור לליד"), or who are the person of its
    lead ("Student Directory") or of its own enrollment (one that names no cohort, so its lead decided) - when exactly one
    student is. None, or more than one, is no one's (the review of D4: never a guess)."""
    leads = set(_uniq(r.get(SC["lead"]) or []))
    persons = {p for x in leads for p in lead_person.get(x, ())} | {
        person_of[e] for e in _uniq(r.get(SC["enrollment"]) or []) if e in person_of}
    who = [p for p, es in groups.items() if p in persons or any(lead_of[str(e["id"])] & leads for e in es)]
    return who[0] if len(who) == 1 else None


def _student_order(s: dict) -> tuple:
    """Counted first, by Chava's parts and the largest balance; then waived; then out; by name within."""
    return ({"counted": 0, "waived": 1, "out": 2}[s["standing"]], PART_INDEX.get(s["part"], len(PARTS)), -s["balance"],
            s["name"], s["id"])


# ---------------------------------------------------------------- a cohort
def _sums(students: list) -> dict:
    """A cohort's figures, as the sums of its students': the balance, its parts and what was paid over the price of the
    counted ones; the expected and what was paid of every one (a waived or an out student's expected is what they paid)."""
    counted = [s for s in students if s["standing"] == "counted"]
    out = {"students": len(counted), "waived": sum(1 for s in students if s["standing"] == "waived"),
           "out": sum(1 for s in students if s["standing"] == "out"),
           "expected": _dsum(s["expected"] for s in students), "paid": _dsum(s["paid"] for s in students),
           "overpaid": _dsum(s["overpaid"] for s in counted),
           "waived_paid": _dsum(s["paid"] for s in students if s["standing"] == "waived"),
           "out_paid": _dsum(s["paid"] for s in students if s["standing"] == "out")}
    for k in PARTS:
        out["part_" + k] = _dsum(s["balance"] for s in counted if s["part"] == k)
    out["balance"] = _dsum(out["part_" + k] for k in PARTS)
    # how many counted students still owe in each part: the count beside a part's money
    out["owing"] = {k: sum(1 for s in counted if s["part"] == k and s["balance"] > 0) for k in PARTS}
    return out


def _line_sums(students: list, unlinked: dict, shared: dict) -> dict:
    """A cohort's line: its students' sums (`_sums`), and its "שולם בפועל" everything that came in for the cohort (QA of
    26.11, 3; Chava's "כמה כבר התקבל בסך הכול") - what its students paid, and the money filed under it that no student
    holds, `unlinked` and `shared`. No student's row holds that money, and no balance is smaller for it."""
    out = _sums(students)
    out["paid"] += unlinked["money"] + shared["money"]
    return out


def _ties(line: dict) -> bool:
    """The cohort's line is its students' sums, and its paid theirs and the money beside them (`_line_sums`); its expected
    is what its students paid and what is still to come, and it is the price for each student counted and what the waived
    and the out paid; and (the review of D4) everything the list files under the cohort (`filed`, summed from the payments,
    not from the students) is its paid - in payments, its students' and those said beside them, `unlinked` and `shared`."""
    again = _line_sums(line["students_list"], line["unlinked"], line["shared"])
    same = all(again[f] == line[f] for f in SUM_FIELDS + COUNT_FIELDS + tuple("part_" + k for k in PARTS))
    filed, beside = line["filed"], (line["unlinked"], line["shared"])
    theirs = line["paid"] - _dsum(x["money"] for x in beside)       # what the students paid
    return same and line["expected"] == theirs + line["balance"] - line["overpaid"] \
        and line["expected"] == line["price"] * line["students"] + line["waived_paid"] + line["out_paid"] \
        and filed["money"] == line["paid"] \
        and filed["count"] == sum(len(s["payments"]) for s in line["students_list"]) + sum(x["count"] for x in beside)


def _frame() -> dict:
    """What the page and the file need to draw the view, whatever it holds: its parts, columns, words and legend."""
    return {"parts": [{"key": k, "label": p["label"], "about": p["about"]} for k, p in PARTS.items()],
            "columns": [{"key": k, "header": h, "kind": kind, "shown_when": when, "folded": k in FOLDED}
                        for k, h, kind, when in COLUMNS],
            "about": ABOUT, "legend": {"title": LEGEND_TITLE, "items": [{"term": t, "text": x} for t, x in LEGEND]
                                       + [{"term": NOTES[k], "text": NOTES_SAID[k]} for k in NOTES_SAID]},
            # the view's own words, which the page draws beside the server's numbers
            "words": {"view": VIEW_WORD, "expected": EXPECTED_WORD, "paid": PAID_WORD, "balance": BALANCE_WORD,
                      "students": STUDENTS_WORD, "waived": WAIVED_WORD, "out": OUT_WORD, "overpaid": OVERPAID_WORD,
                      "unlinked": UNLINKED_WORD, "shared": SHARED_WORD, "unpriced": UNPRICED_TITLE, "not_tied": NOT_TIED,
                      "track_only": TRACK_ONLY, "figs_note": FIGS_NOTE, "shared_note": SHARED_NOTE,
                      "paid_title": PAID_TITLE},
            "unpriced_why": [{"key": k, "label": v} for k, v in UNPRICED_WHY.items()]}


def not_shown(state: str, reason: str) -> dict:
    """The part when the view cannot be shown - `state` "unread": the reading could not read what it needs (UNREAD_SAID);
    "error", reason "crashed": its own computation failed (app/desk/view.py `_cohorts_of`, CRASHED_SAID) - with no cohort
    and no money, and why in its own words (`said`), which the page draws where the table would be. `checks["ties"]` is
    false, so nothing of it is ever exported as complete."""
    said = CRASHED_SAID if state == "error" else UNREAD_HEAD + UNREAD_SAID[reason] + UNREAD_TAIL
    return dict(_frame(), state=state, reason=reason, said=said, cohorts=[], unpriced=[], totals=cohort_totals([]),
                checks={"ties": False})


def _unread(snapshot: dict) -> str:
    """Why the reading could not read the students by cohort (its `cohorts_read`), "" when it could. A snapshot without
    one - a reading of before it, a test's - said nothing against them; one of another shape is not trusted: "track_failed"."""
    got = snapshot.get("cohorts_read")
    if got is None or (isinstance(got, dict) and got.get("ok") is True):
        return ""
    reason = got.get("reason") if isinstance(got, dict) else None
    return reason if reason in UNREAD_SAID else "track_failed"


def build_cohorts(snapshot: dict, rows: list) -> dict:
    """The students by cohort of a reading (`snapshot`, app/desk/reading.py's shape) and the desk's payment rows built from
    it (`rows`, app/desk/view.py build_b2c): every cohort the reading holds, those with a price as lines and the rest listed
    with why; and what the page and the file need to draw them. A reading that could not read them: `not_shown`."""
    unread = _unread(snapshot)
    if unread:
        return not_shown("unread", unread)
    cohorts = snapshot.get("cohorts") or []
    enrollments = sorted((e for e in snapshot.get("enrollments") or [] if isinstance(e, dict)), key=_id_key)
    raw = (snapshot.get("student_charge") or {}).get("rows") or []
    meta = _cohort_meta(cohorts)
    built = {str(r["id"]): r for r in rows}
    cohorts_of = {str(e["id"]): _uniq(e.get(EN["cohort"]) or []) for e in enrollments}
    person_of = {str(e["id"]): _person(e) for e in enrollments}
    lead_of = {str(e["id"]): set(_uniq(e.get(EN["lead"]) or [])) for e in enrollments}     # its "קישור לליד"
    lead_person = {str(x["id"]): {"P:" + p for p in _uniq(x.get(LD["person"]) or [])}       # a lead's Directory person
                   for x in snapshot.get("leads") or [] if isinstance(x, dict)}

    # each payment to the one (cohort, person) its enrollments name; one that names more is no one's (`shared`)
    paid_by: dict = defaultdict(list)
    shared: dict = defaultdict(list)
    filed_by_lead: dict = defaultdict(list)   # the payments the desk files under a cohort by their lead: no enrollment
    # everything the list files under each cohort, by its own `cohort_id`, and a payment it files under none because its
    # enrollments name more than one, under each of them: the side of `checks["ties"]` summed apart from the students
    filed: dict = defaultdict(list)
    for r in raw:
        b = built.get(str(r["id"]))
        if b is None:
            continue
        if b.get("cohort_id"):
            filed[b["cohort_id"]].append(b)
        elif b.get("cohort_from") == "ambiguous":
            for c in _uniq(c for e in _uniq(r.get(SC["enrollment"]) or []) for c in cohorts_of.get(e, [])):
                filed[c].append(b)
        if b.get("cohort_from") == "lead" and b.get("cohort_id"):
            filed_by_lead[b["cohort_id"]].append((r, b))
        pairs = list(dict.fromkeys((c, person_of[e]) for e in (str(x) for x in r.get(SC["enrollment"]) or [])
                                   if e in cohorts_of for c in cohorts_of[e]))
        if len(pairs) == 1:
            paid_by[pairs[0]].append(b)
        else:
            for c in dict.fromkeys(c for c, _p in pairs):
                shared[c].append(b)
    held = set(cohorts_of)
    members: dict = defaultdict(list)    # each cohort's enrollments, by their own link, in id order
    for e in enrollments:
        for c in cohorts_of[str(e["id"])]:
            members[c].append(e)

    lines, unpriced = [], []
    for c in sorted(cohorts, key=_id_key):
        if not on_track(c):
            continue    # another track: not shown, counted nowhere
        cid = str(c["id"])
        m = meta[cid]
        price, why = price_of(c.get(CO["price"]))
        if str(c.get(CO["status"] + "#") or "") == COHORT_CANCELLED:
            price, why = None, "cancelled"
        head = {"id": cid, "code": m["code"], "title": m["title"] or m["name"], "name": m["name"],
                "status": m["status"], "flow": m["flow"], "start": m["start"], "end": m["end"],
                "price_text": str(c.get(CO["price"]) or "").strip()}
        if price is None:
            unpriced.append(dict(head, why=why, why_text=UNPRICED_WHY[why]))
            continue
        groups: dict = OrderedDict()
        for e in members[cid]:
            groups.setdefault(person_of[str(e["id"])], []).append(e)
        # each student's payments: by their enrollments, and the ones filed here by their lead (`_lead_payer`)
        theirs = {p: list(paid_by.get((cid, p), [])) for p in groups}
        unlinked, by_lead = [], set()
        for r, b in filed_by_lead[cid]:
            who = _lead_payer(r, groups, lead_of, lead_person, person_of)
            if who is None:
                unlinked.append(b)
            else:
                theirs[who].append(b)
                by_lead.add(str(b["id"]))
        students = sorted((_student(es, cohorts_of, price, theirs[p], frozenset(by_lead)) for p, es in groups.items()),
                          key=_student_order)
        link = _uniq(c.get(CO["roster"]) or [])
        unlinked_said = {"count": len(unlinked), "money": _dsum(b["net"] for b in unlinked)}
        shared_said = {"count": len(shared[cid]), "money": _dsum(b["net"] for b in shared[cid])}
        line = dict(head, price=price, students_list=students, **_line_sums(students, unlinked_said, shared_said),
                    unlinked=unlinked_said, shared=shared_said,
                    filed={"count": len(filed[cid]), "money": _dsum(b["net"] for b in filed[cid])},
                    # the cohort's link names an enrollment the reading did not get, or one whose own link is elsewhere
                    roster_missing=sum(1 for e in link if e not in held),
                    roster_elsewhere=sum(1 for e in link if e in held and cid not in cohorts_of[e]))
        lines.append(line)
    # the money that should already have come in first, then the most still to come, the newest cohort, its code
    lines.sort(key=lambda x: (x["code"], x["id"]))
    lines.sort(key=lambda x: x["start"], reverse=True)
    lines.sort(key=lambda x: (-x["part_approved"], -x["balance"]))
    unpriced.sort(key=lambda x: (x["code"], x["id"]))
    unpriced.sort(key=lambda x: x["start"], reverse=True)
    return dict(_frame(), state="ok", reason="", said="", cohorts=lines, unpriced=unpriced, totals=cohort_totals(lines),
                checks={"ties": all(_ties(x) for x in lines) and cohort_totals(lines) == _totals_by_student(lines)})


# ---------------------------------------------------------------- the lists, as the page shows them
def cohort_totals(lines: list) -> dict:
    """The totals of these cohorts' lines (the page's footer, GET /api/desk/totals, the Excel file's): each figure summed,
    a part as part_<key>, and how many cohorts."""
    out: dict = {f: _dsum(x[f] for x in lines) for f in SUM_FIELDS + tuple("part_" + k for k in PARTS)}
    out.update({f: sum(x[f] for x in lines) for f in COUNT_FIELDS})
    out["count"] = len(lines)
    return out


def _totals_by_student(lines: list) -> dict:
    """The same totals summed from every student of every line and the money said beside them, not from the lines: what
    `checks["ties"]` compares."""
    return cohort_totals([dict(x, **_line_sums(x["students_list"], x["unlinked"], x["shared"])) for x in lines])


def columns_for(lines: list) -> list:
    """The table's columns for these cohorts: an optional part only when one of them has money in it (the page drops it
    exactly so, frontend/finance.js cohortCols, and says the FOLDED two under the cohort's name instead of as columns)."""
    return [{"key": k, "header": h, "kind": kind} for k, h, kind, when in COLUMNS
            if not when or any(x["part_" + when] for x in lines)]


def cohort_matches(line: dict, q: str) -> bool:
    """The search box on the view, the same rule as frontend/finance.js `cohortMatch`: the text inside the cohort's code,
    its title, its name, or one of its students' names."""
    q = (q or "").strip().lower()
    if not q:
        return True
    hay = " ".join([line.get("code") or "", line.get("title") or "", line.get("name") or ""]
                   + [s["name"] for s in line.get("students_list") or []]).lower()
    return q in hay


def filter_cohorts(part: Optional[dict], q: str) -> list:
    """The cohorts with a price as the page shows them for this search, in their order. The Excel file is built from this."""
    return [x for x in ((part or {}).get("cohorts") or []) if cohort_matches(x, q)]


def filter_unpriced(part: Optional[dict], q: str) -> list:
    """The cohorts without a price as the page lists them for this search."""
    return [x for x in ((part or {}).get("unpriced") or []) if cohort_matches(x, q)]
