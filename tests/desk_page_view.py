"""A small hand-made view of the desk, for the page's tests (tests/test_desk_page.py, tests/test_desk_browser.py).

It has the shape of analiza-metrics' /api/finance `view` (app/finance.py build_view, then visible_part for a reader of both
tabs) - the shape D2's GET /api/desk answers under `view` - written by hand: five payments and three charges, every state's
entry, the companies' aging and the billing form, and one or two actions per row. Names and numbers are invented and
generic. It is not the server's output: whatever this view holds, the server's port answers its own, and the tests that
hold the page to the server (its filters, its allowlist) wait for that port. What the server never sends is not here
either: no ID number, no bank account, no ח.פ (the page reads those from monday as the person).

The summary tab (02.12, "סיכום") is the exception, and kept apart: `summary_view()` is the server's own view
(app/desk/view.py build_view, then visible_part for a reader of both charge boards, as json_safe sends it) of a synthetic
reading with every edge of the summary's rules (`summary_reading`) - so its part ties by construction: its boxes, ranges,
months and companies sum as the server summed them (tests/test_desk_summary.py holds that), and the page's tests
(tests/test_desk_summary_page.py) hold the page to picking them. `view()` above stays without a summary, as a server
before it answered."""
from __future__ import annotations

import copy

SC_BOARD, B2_BOARD = "5093448677", "5097721228"
TODAY = "2026-11-24"
TAKEN = "2026-11-24T08:00:00+00:00"

B2C_STATES = [
    ("exception", "חריג, לבדיקה", True, "תקבולים שהמסך לא יכול לשבץ. ליד כל שורה כתוב מה לבדוק."),
    ("refund_to_execute", "החזר לביצוע", True, "החזרים שאושרו והכסף עוד לא יצא: יש סכום לזיכוי, ואין סכום החזר או תאריך החזר."),
    ("receipt_pending", "שולם, קבלה לטיפול", True, "נכנס כסף, והקבלה עליו עוד לא יצאה."),
    ("refund_asked", "החזר ממתין לאישור", False, "סטטוס תשלום \"ביקש החזר\", בלי סכום לזיכוי."),
    ("done", "הושלם", False, "הכסף נכנס, הקבלה יצאה, ואין החזר פתוח."),
    ("refunded", "החזר בוצע", False, "סטטוס תשלום \"תשלום הוחזר\" או \"הוחזר חלקי\"."),
    ("no_money", "ללא תקבול", False, "שורות שלא נכנס בהן כסף."),
]
B2B_STATES = [
    ("exception", "חריג, לבדיקה", True, "חיובים שהמסך לא יכול לשבץ."),
    ("to_bill", "לחיוב החודש", True, "מצב חיוב \"מאושר לחיוב\", ומועד דרישת התשלום עד סוף החודש."),
    ("overdue", "בפיגור", True, "מצב חיוב \"חויב\", סטטוס תשלום \"לא שולם\", ומועד הפירעון עבר."),
    ("partial", "שולם חלקית", True, "מצב חיוב \"חויב\" וסטטוס תשלום \"שולם חלקית\"."),
    ("open", "חויב, ממתין לפירעון", False, "מצב חיוב \"חויב\", ומועד הפירעון עוד לא הגיע."),
    ("planned", "לחיוב בחודש הבא ואילך", False, "מועד דרישת התשלום אחרי סוף החודש."),
    ("pending", "ממתין לנתונים", False, "החיוב עוד לא הגיע לאישור."),
    ("paid", "שולם", False, "מצב חיוב \"חויב\" וסטטוס תשלום \"שולם\"."),
    ("cancelled", "בוטל", False, "מצב חיוב \"בוטל\". לא נספר באף סכום."),
]

SC_ACTIONS = [
    {"key": "refund_done", "board": "sc", "button": "סימון \"תשלום הוחזר\"",
     "steps": [[{"column": "color_mm1kxpvt", "title": "סטטוס תשלום", "kind": "status", "index": "4", "label": "תשלום הוחזר"}]],
     "after": "אחרי השמירה אפליקציית ההחזרים סוגרת את הבקשה."},
    {"key": "receipt_sent", "board": "sc", "button": "שליחת קבלה: \"יצאה\"",
     "steps": [[{"column": "color_mm4cq1hw", "title": "שליחת קבלה", "kind": "status", "index": "1", "label": "יצאה"}]]},
]
B2_ACTIONS = [
    {"key": "b2b_paid", "board": "b2", "button": "סימון \"שולם\"",
     "steps": [[{"column": "color_mm4bhvta", "title": "סטטוס תשלום", "kind": "status", "index": "1", "label": "שולם"}]]},
]


def _states(entries: dict, keys: list, extra=()) -> dict:
    out = {}
    for k in keys:
        n, money = entries.get(k, (0, "0"))
        out[k] = {"count": n, "money": money}
        for f in extra:
            out[k][f] = money if f == "money_in" else "0"
    return out


def sc_row(id_, name, state, **kw) -> dict:
    row = {"id": id_, "board": "sc", "name": name, "created": "2026-11-02", "paid_date": "2026-11-03", "date": "2026-11-03",
           "date_from": "paid", "month": "2026-11", "status": "שולם", "status_idx": "1", "type": "קורס", "channel": "אשראי",
           "invoice": "", "receipt": "יצאה", "receipt_idx": "1", "money_in": "4000", "refunded": "0", "net": "4000",
           "credit_approved": "0", "planned": "", "asked_date": "", "refund_last_day": "", "enrollment_linked": True,
           "paid_typed": "4000", "counted": True, "refund_typed": None, "unnamed": [], "refund_method": "", "refund_date": "",
           "credit_ref": "", "voucher": "", "voucher_idx": "", "flags": [], "cohort_code": "A651",
           "cohort_title": "הגנת סייבר", "flow": "תשלום עצמי", "cohort_from": "enrollment", "person": "E:" + id_,
           "lead_ids": [], "rep": "נציג/ה", "state": state, "actions": []}
    row.update(kw)
    return row


def b2_row(id_, name, state, account_id, account, terms, **kw) -> dict:
    row = {"id": id_, "board": "b2", "name": name, "created": "2026-09-01", "billing": "חויב", "billing_idx": "6",
           "payment": "לא שולם", "payment_idx": "2", "amount": "15000", "bucket": "unpaid", "component": "פעימות",
           "month": "2026-11", "course": "A651", "demand": "2026-10-01", "due": "2026-10-31", "terms": terms, "days_late": None,
           "invoice": "", "flags": [], "unnamed": [], "paid_so_far": None, "balance": None, "amount_known": True,
           "open_money": "15000", "account_terms": terms, "account_no_terms": not terms, "account_id": account_id,
           "deal_id": "8801", "account": account, "deal": "עסקה 1", "deal_stage": "נחתם", "deal_value": "120000",
           "payer": account, "ctx": {"account": account, "deal": "עסקה 1"}, "age_band": "current", "ledger_key": "",
           "ledger_open": "15000", "state": state, "actions": []}
    row.update(kw)
    return row


def view() -> dict:
    sc_rows = [
        sc_row("3101", "תלמיד/ה 1", "done", invoice="30001", lead_ids=["6101"]),
        sc_row("3102", "תלמיד/ה 2", "receipt_pending", invoice="30002", receipt="טרם", receipt_idx="0", money_in="6500",
               paid_typed="6500", net="6500", lead_ids=["6102"], actions=["receipt_sent"]),
        sc_row("3103", "תלמיד/ה 3", "refund_to_execute", invoice="30003", money_in="3950", paid_typed="3950", net="3950",
               credit_approved="3950", planned="2026-11-27", asked_date="2026-11-12", refund_last_day="2026-11-26",
               refund_method="העברה בנקאית", flags=["refund_to_execute"], lead_ids=["6103"], actions=["refund_done"]),
        sc_row("3104", "תלמיד/ה 4", "exception", status="יש בעיה", status_idx="2", money_in="0", paid_typed="8200",
               counted=False, net="0", credit_approved="4000", flags=["credit_on_status"], lead_ids=[]),
        sc_row("3105", "תלמיד/ה 5", "refunded", status="תשלום הוחזר", status_idx="4", refunded="4000", net="0",
               refund_typed="4000", refund_date="2026-11-10", refund_method="העברה בנקאית", credit_approved="4000",
               lead_ids=["6105"]),
    ]
    sc_counts = {"exception": (1, "0"), "refund_to_execute": (1, "3950"), "receipt_pending": (1, "6500"),
                 "done": (1, "4000"), "refunded": (1, "4000")}
    keys = [s[0] for s in B2C_STATES]
    period_states = _states(sc_counts, keys, extra=("money_in", "refunded"))
    periods = [dict(key="", label="כל התקופה", kind="all", months=[], count=5, students=5, money_in="18450", refunded="4000",
                    states=copy.deepcopy(period_states)),
               dict(key="2026-11", label="נובמבר 2026", kind="month", months=["2026-11"], count=5, students=5,
                    money_in="18450", refunded="4000", states=copy.deepcopy(period_states))]

    accounts = [("7701", "חברה א", "שוטף+30"), ("7702", "חברה ב", "שוטף+60"), ("7703", "חברה ג", "")]
    b2_rows = [
        b2_row("9901", "חיוב 1 · 2026-10", "overdue", "7701", "חברה א", "שוטף+30", due="2026-10-31", days_late=24,
               invoice="501", age_band="d1_30", flags=["overdue"], actions=["b2b_paid"]),
        b2_row("9902", "חיוב 2 · 2026-11", "to_bill", "7703", "חברה ג", "", billing="מאושר לחיוב", billing_idx="1",
               amount="20000", open_money="0", demand="2026-11-20", due="", flags=["terms_missing"], age_band="no_due"),
        b2_row("9903", "חיוב 3 · 2026-11", "partial", "7702", "חברה ב", "שוטף+60", payment="שולם חלקית", payment_idx="0",
               amount="17500", paid_so_far="9000", balance="9872.88", open_money="9872.88", due="2026-12-31",
               age_band="current", invoice="503", actions=["b2b_paid"]),
    ]
    b2_counts = {"overdue": (1, "15000"), "to_bill": (1, "20000"), "partial": (1, "17500")}
    numbers = _states(b2_counts, [s[0] for s in B2B_STATES])
    numbers["partial"].update(balance="9872.88", balance_unknown=0, open_whole=0)
    aging0 = {"current": "0", "d1_30": "0", "d31_60": "0", "d61_90": "0", "d90": "0", "no_due": "0"}

    def customer(aid, name, terms, aging, open_, overdue, to_bill, tasks, partial=("0", 0)):
        return {"id": aid, "name": name, "terms": terms, "terms_missing": not terms, "to_bill": to_bill,
                "aging": dict(aging0, **aging), "open": open_, "overdue": overdue, "oldest_days": 24,
                "partial_balance": partial[0], "partial_unknown": 0, "partial_unknown_amount": "0",
                "partial_count": partial[1], "exceptions": 0, "tasks": tasks}

    customers = [customer("7701", "חברה א", "שוטף+30", {"d1_30": "15000"}, "15000", "15000", "0", 1),
                 customer("7702", "חברה ב", "שוטף+60", {"current": "9872.88"}, "9872.88", "0", "0", 1, ("9872.88", 1)),
                 customer("7703", "חברה ג", "", {}, "0", "0", "20000", 1)]
    by_customer = {}
    for aid, name, terms in accounts:
        c = [x for x in customers if x["id"] == aid][0]
        mine = [r for r in b2_rows if r["account_id"] == aid]
        # the billing details as D2's server can send them: never the ח.פ, which it never reads
        by_customer[aid] = {"name": name, "terms": terms, "terms_missing": not terms,
                            "billing": {"hash_key": "H" + aid, "invoice_name": name + " בע\"מ", "terms": terms},
                            "count": len(mine), "numbers": _states({r["state"]: (1, r["amount"]) for r in mine},
                                                                   [s[0] for s in B2B_STATES]),
                            "open": c["open"], "overdue": c["overdue"], "to_bill": c["to_bill"], "aging": c["aging"]}
        by_customer[aid]["numbers"]["partial"].update(balance=c["partial_balance"], balance_unknown=0, open_whole=0)

    band_heads = [("current", "לא בפיגור", "לא בפיגור"), ("d1_30", "1-30", "1-30 ימים"), ("d31_60", "31-60", "31-60 ימים"),
                  ("d61_90", "61-90", "61-90 ימים"), ("d90", "91+", "91+ ימים"),
                  ("no_due", "ללא מועד פירעון", "ללא מועד פירעון")]
    aging_columns = [
        {"key": "name", "header": "חברה", "group": "", "kind": "text", "shown_when": ""},
        {"key": "terms", "header": "תנאי תשלום", "group": "", "kind": "text", "shown_when": ""},
        {"key": "to_bill", "header": "לחיוב החודש (ללא מע\"מ)", "group": "", "kind": "money", "shown_when": ""},
        {"key": "tasks", "header": "לטיפול", "group": "", "kind": "int", "shown_when": ""}]
    aging_columns += [{"key": "aging_" + k, "header": h, "group": "לפי מועד פירעון", "kind": "money",
                       "shown_when": "aging_no_due" if k == "no_due" else ""} for k, _label, h in band_heads]
    aging_columns.append({"key": "open", "header": "סה\"כ יתרה פתוחה (ללא מע\"מ)", "group": "", "kind": "money", "shown_when": ""})

    def legend(tab_words):
        return [{"title": "מונחים וחישובים", "items": [{"term": t, "text": x} for t, x in tab_words]}]

    return {
        "schema": "finance/3", "read_at": TAKEN, "today": TODAY, "tabs": {"b2c": True, "b2b": True},
        "boards": {"student_charge": SC_BOARD, "b2b_charge": B2_BOARD},
        "checks": {"ok": True, "b2c_ok": True, "b2b_ok": True, "b2c_items_count": 5, "b2b_items_count": 3},
        "data_notes": {}, "label_drift": {},
        "b2c": {"states": [{"key": k, "label": label, "task": task, "about": about} for k, label, task, about in B2C_STATES],
                "tasks_about": "כל מה שמחכה לפעולה, יחד.", "periods": periods, "rows": sc_rows,
                "count": 5, "students": 5, "money_in": "18450", "refunded": "4000", "net": "14450", "since": "2026-10-01",
                "dated_by_payment": 5, "actions": {"board": SC_BOARD, "list": SC_ACTIONS},
                "legend": legend([("תקבול", "שורה בלוח Student Charge."), ("שיבוץ", "הרשימה שהמסך שם בה את התקבול.")])},
        "b2b": {"states": [{"key": k, "label": label, "task": task, "about": about} for k, label, task, about in B2B_STATES],
                "tasks_about": "כל מה שמחכה לפעולה, יחד.", "numbers": numbers, "count": 3, "open": "24872.88",
                "overdue": "15000", "overdue_no_terms": "0", "customers": customers, "by_customer": by_customer,
                "bands": [{"key": k, "label": label, "heading": h} for k, label, h in band_heads],
                "aging_columns": aging_columns, "rows": b2_rows, "deals": 1, "accounts_count": 3, "vat_rate": "1.18",
                "account_form": {
                    "board": "5089697343",
                    "fields": [{"key": "vat_id", "title": "ח.פ", "column": "text_mm3y3gm7", "kind": "text", "hint": ""},
                               {"key": "hash_key", "title": "מפתח חשבשבת", "column": "text_mm3yprqa", "kind": "text", "hint": ""},
                               {"key": "invoice_name", "title": "חשבונית על שם", "column": "text_mm3yfrew", "kind": "text",
                                "hint": ""},
                               {"key": "terms", "title": "תנאי תשלום", "column": "dropdown_mm3yd36d", "kind": "dropdown",
                                "hint": ""}],
                    "terms": [{"id": "1", "label": "שוטף"}, {"id": "2", "label": "שוטף+30"}, {"id": "3", "label": "שוטף+60"}],
                    "mon43": "", "vat_id_digits": 9, "hash_key_max": 15, "invoice_name_max": 120},
                "actions": {"board": B2_BOARD, "list": B2_ACTIONS},
                "legend": legend([("חיוב", "שורה בלוח B2B Charge."), ("מועד פירעון", "מועד דרישת התשלום ועוד תנאי התשלום.")])},
    }


def answer(v: dict | None = "default", **over) -> dict:
    """GET /api/desk's answer around a view (D2's contract): `view` (None: nothing read yet), when it was read, its age,
    whether a newer one is on its way, and D1's parts (`user`, `tabs`, `reading`)."""
    v = view() if v == "default" else v
    out = {"view": v, "taken_at": TAKEN if v is not None else None, "age_seconds": 0, "refreshing": False, "stale": False,
           "last_attempt": {"taken_at": TAKEN, "ok": True, "error": None} if v is not None else None,
           "user": {"id": "1", "view_only": False, "guest": False, "claims": []},
           "tabs": {"b2c": True, "b2b": True}, "reading": None}
    out.update(over)
    return out


# ---- the summary tab (02.12): the server's own view of a synthetic reading ---------------------------------------------
SUMMARY_TODAY = "2026-11-09"     # tests/desk_fixtures.py TODAY: the boxes are "כבר עבר", the rest of November, December,
                                 # January 2027, "מאוחר יותר" (February on) and "ללא מועד"


def summary_reading() -> dict:
    """Every edge of app/desk/summary.py's rules, on five companies and one charge with none: a debt in every box, a partly
    paid charge with its paid amount and one without, billed charges with no demand day (one with its "B2B2C Month"), one
    billed before its demand day, an earlier year's debt, terms "אחר" and none, a payment label the desk does not know, the
    three states not billed yet (one past its month, one with no amount, one of a voucher cohort), a cancelled charge; and
    the students: months of money, a refund, an earlier year's payment, the receipts' queue, a refund to execute, and a
    voucher student's deposit (cohort A700, priced, on the voucher track), beside a second voucher student in another part
    of the balance."""
    from tests.desk_fixtures import acct, b2, deal, sc, snap
    from tests.test_desk_cohorts import coh, enr
    from app.desk import view as fd

    def charge(id_, billing="6", payment="2", amount="1000", account="A1", demand="2026-10-01", invoice="", paid="",
               course="", month="", deal_="D1"):
        r = b2(id_, billing=billing, payment=payment, amount=amount, account=account, deal=deal_, due=demand,
               invoice=invoice, paid=paid)
        r[fd.B2["course"]] = course
        r[fd.B2["month"]] = month
        return r

    charges = [
        charge(1, demand="2026-09-10", invoice="501"),                                        # due 30.10: past
        charge(2, payment="0", amount="10000", paid="5900", account="A2", demand="2026-10-05", invoice="502"),
        charge(3, payment="0", amount="2000", demand="2026-10-15", invoice="503"),            # its paid amount not typed
        charge(4, payment="1", amount="3000", demand="2026-10-20", invoice="504"),            # paid: revenue only
        charge(5, amount="4000", account="A4", demand="2026-11-02", invoice="505"),           # due 29.01.2027
        charge(6, amount="250", demand="", invoice="506"),                                    # no demand day, no month
        charge(7, amount="300", demand="", month="2026-08"),                                  # no number, August
        charge(8, amount="400", demand="2026-12-15", invoice="508"),                          # billed before its day
        charge(9, amount="1800", account="A5", demand="2026-11-02", invoice="509"),           # "שוטף": due 30.11
        charge(10, amount="2200", demand="2026-11-03", invoice="510"),                        # due 30.12
        charge(11, amount="3500", account="A4", demand="2026-12-05", invoice="511"),          # due 01.03.2027: later
        charge(12, amount="1500", account="A2", demand="2025-11-01", invoice="517"),          # an earlier year's debt
        charge(13, amount="600", account="", deal_="", demand="2026-10-10", invoice="518"),   # no company
        charge(14, amount="200", account="A3", demand="2026-11-05", invoice="522"),           # "אחר": due its day
        charge(15, billing="1", amount="700", demand="2026-11-20"),                           # to bill this month
        charge(16, billing="0", amount="800", demand="2026-12-20"),                           # next month on
        charge(17, billing="9", amount="900", account="A3", demand=""),                       # pending, an amount
        charge(18, billing="7", amount="", account="A3", demand=""),                          # pending, none
        charge(19, billing="7", amount="1200", account="A3", demand="", course="A700"),       # a voucher cohort's course:
                                                                                              # to be demanded (QA 03.12)
        charge(20, billing="2", amount="999", account="A5"),                                  # cancelled
        charge(21, payment="31", amount="350", demand="2026-10-01", invoice="519"),           # a label not known
        charge(22, billing="1", amount="650", account="A4", demand="2026-10-10"),             # to bill, its month past
        charge(23, payment="1", amount="5000", account="A5", demand="2025-06-01", invoice="521"),
    ]
    payments = [
        sc(1, paid="1180", paid_date="2026-01-15"), sc(2, paid="2360", paid_date="2026-11-03"),
        sc(3, st="4", paid="1180", refund="1180", refund_date="2026-11-05", paid_date="2026-10-01"),
        sc(4, st="5", paid="2360", refund="1180", paid_date="2026-10-02"),
        sc(5, paid="1180", paid_date="2025-12-20"),
        sc(6, receipt="0", paid="590", paid_date="2026-11-01"),
        sc(7, credit_approved="236", paid="1180", paid_date="2026-09-10"),
        sc(8, st="0", paid="", receipt="0"),
        sc(9, receipt="0", paid="118", created="2026-10-20T10:00:00Z"),
        sc(10, paid="2000", enr=["E1"], paid_date="2026-08-01"),
    ]
    accounts = [acct("A1", "שוטף+30"), acct("A2"), acct("A3", "אחר"), acct("A4", "שוטף+60"), acct("A5", "שוטף")]
    # voucher students in four parts (the review of 02.12): the balance and its approved part are two numbers, and what is
    # expected a third - the approved part and E4's at the head office (Nadav 09.12: only an advanced stage); E2's request
    # waits for a decision and E3's is not submitted yet (Chava 07.12): both in the balance and the small card, apart from
    # the expected
    return snap(payments, charges, cohorts=[coh("C1", "A700", price="10,000", roster=["E1", "E2", "E3", "E4"])],
                enrollments=[enr("E1", "C1", voucher="1"), enr("E2", "C1", voucher="0"), enr("E3", "C1", voucher="17"),
                             enr("E4", "C1", voucher="8")],
                deals=[deal("D1")], accounts=accounts)


SUMMARY_AS_OF = "2026-11-09T08:00:00+00:00"


def issued_docs() -> list:
    """A synthetic copy of the books for the summary's invoices issued (rule 13, 07.12): a company's invoices in three
    months, the vouchers' card, students' invoice-receipts, a credit of each side and an invoice on a card whose side is not
    clear. Invented names, no ID number."""
    from tests.test_desk_books import doc
    from tests.test_desk_invoices import company, student

    return [company(50600, excl="10000"), company(50601, day="2026-10-02", excl="5000.50"),
            company(50604, day="2026-03-15", excl="1234.56"), company(50602, card="10091", excl="7000"),
            company(70601, doc_type=3, excl="1200", total="1416"),
            student(62600, total="4000"), student(62601, total="2500", card="20002", name="יואב שטרן", day="2026-10-20"),
            student(70600, doc_type=3, total="1000"), doc(50603, doc_type=1, day="2026-11-06", card="20009", excl="4000")]


# slice 2 (09.12, ADR-0206): the ledger's revenue accounts as desk_snapshot reads them (ledger_store.revenue_rows: money as
# text), and the codes a run reads (ledger_revenue.desk_codes) - invented accounts. October: three accounts in 700 (a code's
# total under them), one in 710 (its line alone), a credit less a debit, two rows of batch 9998 apart. November: one
# account in 700, none in 710 (a code's total of zero).
PL_CODES = [700, 710]
PL_ACCOUNTS = [
    {"month": "2026-10", "sort_code": 700, "key": "70001", "name": "הדרכות ערב", "debit": "0.00", "credit": "4000.00",
     "rows": 3},
    {"month": "2026-10", "sort_code": 700, "key": "70002", "name": "הדרכות בוקר", "debit": "100.00", "credit": "2500.50",
     "rows": 4},
    {"month": "2026-10", "sort_code": 700, "key": "70010", "name": "סדנאות", "debit": "0.00", "credit": "300.00", "rows": 1},
    {"month": "2026-10", "sort_code": 710, "key": "71001", "name": "הרצאות", "debit": "0.00", "credit": "650.00", "rows": 2},
    {"month": "2026-11", "sort_code": 700, "key": "70001", "name": "הדרכות ערב", "debit": "0.00", "credit": "1000.00",
     "rows": 1},
]


def pl_snapshot(months=("2026-10", "2026-11"), codes=None, state: str = "set", closing: int = 2,
                accounts: list | None = None) -> dict:
    """What DeskBooks lays on the snapshot for the profit and loss: `revenue` (the table's `months` read, with the
    `codes` each was read with) and `revenue_codes` (the list now, `state`)."""
    codes = list(PL_CODES if codes is None else codes)
    rows = PL_ACCOUNTS if accounts is None else accounts
    held = {m: {"codes": codes, "rows": sum(a["rows"] for a in rows if a["month"] == m) + (closing if m == "2026-10" else 0),
                "accounts": sum(1 for a in rows if a["month"] == m),
                "batch_9998_rows": closing if m == "2026-10" else 0, "batch_9998_debit": "0", "batch_9998_credit": "0",
                "parts": len(codes), "run_id": 5, "computed_at": "2026-11-08T23:00:00+00:00"} for m in months}
    return {"revenue": {"months": held, "accounts": [a for a in rows if a["month"] in held]},
            "revenue_codes": (state, codes if state == "set" else [])}


def books_summary(view: dict, reading: dict, state: str = "ok", reasons=(), docs: list | None = None,
                  pl: dict | None = None) -> dict:
    """The summary as app/desk/books.py merge lays the books on it: the books computed over the reading on a synthetic
    copy (issued_docs), from a part of `state`; `pl`: what DeskBooks lays on the snapshot for the profit and loss
    (pl_snapshot), none by default - the list of codes not set, as production is until it is."""
    from app.desk import books as db
    from tests.test_desk_books import copy
    from tests.test_desk_invoices import KEYS

    part = db.compute(reading, view, copy(issued_docs() if docs is None else docs, **(pl or {})), KEYS)
    merged = db.merge(view, dict(part, state=state, reasons=list(reasons), as_of=SUMMARY_AS_OF, key="k"))
    return merged["summary"]


def issued_part(view: dict, reading: dict, state: str = "ok", reasons=(), docs: list | None = None) -> dict:
    """The summary's invoices issued as merge lays them (rule 13)."""
    return books_summary(view, reading, state, reasons, docs)["invoices"]


def revenue_part(view: dict, reading: dict, state: str = "ok", reasons=(), docs: list | None = None,
                 pl: dict | None = None) -> dict:
    """The summary's revenue report as merge lays it (rule 16, 08.12)."""
    return books_summary(view, reading, state, reasons, docs, pl)["month_report"]


def summary_view(reading: dict | None = None, b2c: bool = True, b2b: bool = True, issued: bool = True,
                 revenue: bool = True, pl: dict | None = None) -> dict:
    """GET /api/desk's view of `reading` (summary_reading by default) as the server sends it to a reader of these boards,
    with the invoices issued (rule 13) and the month's revenue report (rule 16) the books lay on the summary, unless
    `issued` or `revenue` is False (the books' revenue at the tab's head, rule 17, with the report it is summed from).
    Only those: the books' card and the other parts merge lays stay as a reading without the books has them."""
    from datetime import date

    from app.desk import view as fd

    reading = reading or summary_reading()
    v = fd.build_view(reading, date.fromisoformat(SUMMARY_TODAY))
    if (issued or revenue) and isinstance(v.get("summary"), dict) and v["summary"].get("state") == "ok":
        laid = books_summary(v, reading, pl=pl)
        v["summary"] = dict(v["summary"], **({"invoices": laid["invoices"]} if issued else {}),
                            **({"month_report": laid["month_report"], "revenue_books": laid["revenue_books"]}
                               if revenue else {}))
    return fd.json_safe(fd.visible_part(v, b2c, b2b))


def summary_cut(first: str, last: str, reading: dict | None = None, issued: bool = True, today: str = SUMMARY_TODAY) -> dict:
    """The part GET /api/desk/summary answers for a month cut (app/desk/summary.py rule 15, 09.12) of `reading`
    (summary_reading by default): built from the same view's rows, with the books laid over it as the route lays them
    (books.lay_summary: the invoices issued over its months, the small numbers) unless `issued` is False - as summary_view
    lays them on the whole part."""
    from datetime import date

    from app.desk import books as db
    from app.desk import summary as sm
    from app.desk import view as fd
    from tests.test_desk_books import copy
    from tests.test_desk_invoices import KEYS

    reading = reading or summary_reading()
    day = date.fromisoformat(today)
    v = fd.build_view(reading, day)
    cut = sm.build_summary(v["b2c"]["rows"], v["b2c"]["periods"], v["b2b"]["rows"], v["b2c"].get("cohorts"), day,
                           cut=(first, last))
    if issued:
        part = dict(db.compute(reading, v, copy(issued_docs()), KEYS), state="ok", reasons=[], as_of=SUMMARY_AS_OF, key="k")
        cut = db.lay_summary(cut, db.merge(v, part), part)   # whole, as the route answers it (the review of 09.12)
    return fd.json_safe(cut)


def summary_view_at(today: str, reading: dict | None = None) -> dict:
    """summary_view on another day (a month cut of the year before only, 09.12)."""
    from datetime import date

    from app.desk import view as fd

    reading = reading or summary_reading()
    v = fd.build_view(reading, date.fromisoformat(today))
    if isinstance(v.get("summary"), dict) and v["summary"].get("state") == "ok":
        v["summary"] = dict(v["summary"], invoices=issued_part(v, reading))
    return fd.json_safe(fd.visible_part(v, True, True))
