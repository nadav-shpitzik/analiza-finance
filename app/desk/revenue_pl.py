"""The profit and loss by account at the head of the month's revenue report (09.12; slice 2 of the docs repo's spec
docs/design/finance-desk-summary-tab-spec.md §12.4, ADR-0206 §7), read only: what the ledger's revenue run
(app/books/ledger_revenue.py) keeps per month and account, laid on each month of the report (app/desk/revenue.py) beside
the month's documents. Chava's part (א) - her sheet's first part, which the documents alone cannot give (the spec's §12.2).

THE RULES:
1. THE CODES are LEDGER_REVENUE_CODES as the run reads them (`ledger_revenue.desk_codes`). Not set, bad, or a salary list
   that cannot be read, and the part says so in its `state` and its sentence, and no month lays a number. Before the
   revenue tables are published (`absent`) or when they cannot be read now (`error`), the same.
2. A MONTH is read when the revenue table holds it with exactly the codes of the list now. A month read with another list
   (`other_codes`) is not read for this one - its total would miss a code or hold one no longer counted - and a month the
   table does not hold is `not_read`. A month not read is said, never zero (ADR-0206 §7).
3. AN ACCOUNT'S REVENUE is its credit less its debit, outside batch 9998: the run keeps that batch apart (a closing entry
   moves the year's revenue out, so a December that held it would be near zero), and its rows are counted under the
   month (`notes_said`), never summed. Its share is of the month's total (revenue.share: one decimal, half up, of a total
   above zero).
4. THE LINES, in her order (part א of her summary sheet, read 09.12): the codes from the lowest, and in each its accounts
   by key; under a code of two accounts or more its total ("סה"כ קבוצה 700"); a code of one account is that account's
   line, its code beside its name, as hers says "(קבוצה 710)"; a code of the list with no account in the month is its
   total, zero. Then the month's total ("סה"כ הכנסות <month>", 100%), the documents' total before VAT (the report's
   `total_excl`: every side, after credits, revenue.py rule 6), and "הפרש מול המסמכים": the documents less the profit
   and loss, above zero when the documents hold more (November's: 1,270.01, the spec's §12.2; hers says 1,271.19, as
   she divides each document's total with VAT by 1.18: revenue.py rule 6). No amount moves to a
   customer's line (ADR-0206 §7): the gap is a line of its own.
5. Every number is computed here, once: the page (finance.js `sumRevPl`) and the file (revenue_export.py part א) draw the
   lines as they are, never adding.
6. WHEN IT WAS READ (the review of 09.12): under every month read, the time the revenue run replaced it (`read_said`, Israel
   time) - the documents are read every hour and the ledger only when a run reads it, so the gap compares two times - and
   a month read before it ended (`partial`: its replacement before the next month's first moment, Israel time) says, in
   red, that it is partial: what was posted after it is not here, and the gap holds it. The documents the report holds
   with no total before VAT are in neither the documents' line nor the gap, and are counted under the month.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Optional

from . import revenue as rv
from .view import LOCAL_TZ

ZERO = Decimal("0")
CLOSING_BATCH = 9998
# the part's states (rule 1) and a month's (rule 2)
STATES = ("set", "missing", "bad", "salary_bad", "absent", "error")
MONTH_STATES = ("read", "not_read", "other_codes")
KINDS = ("account", "code", "total", "documents", "gap")

# ---- the words: the page and the file say them (the summary's legend holds every label, summary.summary_legend) -------------
TITLE = "רווח והפסד - הכנסות"       # her part's header, and its first column's
KEY_WORD = "חשבון"                  # her second column: the account's key
CODE_TOTAL_WORD = 'סה"כ קבוצה %s'
ALONE_WORD = "%s (קבוצה %s)"
MONTH_TOTAL_WORD = 'סה"כ הכנסות %s'
DOCS_LINE_WORD = 'סכום המסמכים ללא מע"מ'
GAP_WORD = "הפרש מול המסמכים"
NOT_READ_WORD = "לא נקרא"
STATE_SAID = {
    "missing": "קודי המיון של ההכנסות ברווח והפסד עוד לא הוגדרו, ולכן אין כאן הכנסות לפי חשבון.",
    "bad": "רשימת קודי המיון של ההכנסות לא תקינה, ולכן לא נקראו הכנסות לפי חשבון.",
    "salary_bad": ("רשימת קודי השכר לא תקינה, ולכן לא נקראו הכנסות לפי חשבון: אי אפשר לוודא שאף קוד של הכנסות אינו "
                   "קוד של שכר."),
    "absent": "עוד לא נקראו הכנסות לפי חשבון מהכרטסת של חשבשבת.",
    "error": "לא הצלחנו לקרוא עכשיו את ההכנסות לפי חשבון, ונקרא אותן שוב בעוד כמה דקות.",
}
MONTH_SAID = {
    "not_read": "%s: החודש עוד לא נקרא מהכרטסת של חשבשבת." % NOT_READ_WORD,
    "other_codes": "החודש נקרא עם קודי מיון אחרים (%s), ויוצג כשייקרא שוב עם הקודים %s.",
}
CLOSING_SAID = ("שורה אחת של פקודת סגירה (מנה 9998) לא נכללה בסכומים",
                "%d שורות של פקודת סגירה (מנה 9998) לא נכללו בסכומים")
READ_SAID = "ההכנסות לפי חשבון נקראו מהכרטסת של חשבשבת ב-%s"   # rule 6: dd/mm/YYYY HH:MM, Israel time
PARTIAL_SAID = ("החודש נקרא לפני שהסתיים, ולכן ההכנסות בו חלקיות: מה שנרשם בכרטסת אחר כך לא כאן, וההפרש מול המסמכים "
                "כולל אותו")
NO_EXCL_SAID = ("מסמך אחד בלי סכום ללא מע\"מ לא נכלל בסכום המסמכים, ולכן גם לא בהפרש",
                "%d מסמכים בלי סכום ללא מע\"מ לא נכללו בסכום המסמכים, ולכן גם לא בהפרש")
ABOUT = ("ההכנסות לפי חשבון, כמו ברווח והפסד בחשבשבת: מהכרטסת, בקודי המיון של ההכנסות, לפי תאריך השורה. ההכנסה של חשבון "
         "היא הזכות פחות החובה שלו בחודש, בלי פקודת הסגירה (מנה 9998). מתחת לכל קבוצה של כמה חשבונות, הסה\"כ שלה. "
         "חודש שלא נקרא כתוב \"%s\", ולא אפס. מתחת לכל חודש כתוב מתי נקרא, וחודש שנקרא לפני שהסתיים מסומן כחלקי."
         % NOT_READ_WORD)
GAP_ABOUT = ("%s: סכום המסמכים של החודש ללא מע\"מ, פחות ההכנסות ברווח והפסד. חיובי: במסמכים יותר מאשר ברווח והפסד. "
             "ההפרש לא מועבר לשורה של אף לקוח, והוא מוסבר מול המסמכים, למשל בפקודת יומן או במסמך שנרשם לחשבון שאינו "
             "הכנסה." % GAP_WORD)


def _key_order(a: dict) -> tuple:
    k = str(a.get("key") or "")
    return (0, int(k), k) if k.isdigit() else (1, 0, k)


def _codes_said(codes: Any) -> str:
    return ", ".join(str(c) for c in sorted(codes or ()))


def read_time(at: Any) -> Optional[datetime]:
    """The time a month was replaced (the revenue table's `computed_at`, ISO with its offset) in Israel's time, or None."""
    try:
        when = datetime.fromisoformat(str(at))
    except (TypeError, ValueError):
        return None
    return when.astimezone(LOCAL_TZ) if when.tzinfo is not None else None


def _partial(month: str, when: datetime) -> bool:
    """Rule 6: replaced before the month after it began, in Israel's time - read before the month ended."""
    year, mon = (int(x) for x in month.split("-"))
    year, mon = (year + 1, 1) if mon == 12 else (year, mon + 1)
    return when < datetime(year, mon, 1, tzinfo=LOCAL_TZ)


def _line(kind: str, label: str, net: Decimal, total: Optional[Decimal], key: str = "", code: Any = None) -> dict:
    return {"kind": kind, "label": label, "key": key, "code": code, "net": net,
            "share": rv.share(net, total) if total is not None else None}


def _month(month: str, rep: dict, held: dict, codes: list) -> dict:
    row = (held.get("months") or {}).get(month)
    if row is None:
        return {"state": "not_read", "said": MONTH_SAID["not_read"]}
    if sorted(row.get("codes") or ()) != sorted(codes):
        return {"state": "other_codes", "said": MONTH_SAID["other_codes"] % (_codes_said(row.get("codes")),
                                                                              _codes_said(codes))}
    accounts = [dict(a, net=Decimal(str(a["credit"])) - Decimal(str(a["debit"])))
                for a in held.get("accounts") or () if a.get("month") == month]
    total = sum((a["net"] for a in accounts), ZERO)
    lines = []
    for code in sorted(codes):
        mine = sorted((a for a in accounts if a.get("sort_code") == code), key=_key_order)
        if len(mine) == 1:
            a = mine[0]
            lines.append(_line("account", ALONE_WORD % (a.get("name") or "", code), a["net"], total, a["key"], code))
            continue
        for a in mine:
            lines.append(_line("account", str(a.get("name") or ""), a["net"], total, a["key"], code))
        lines.append(_line("code", CODE_TOTAL_WORD % code, sum((a["net"] for a in mine), ZERO), total, code=code))
    documents = rep.get("total_excl")
    documents = ZERO if documents is None else Decimal(documents)
    gap = documents - total
    lines += [_line("total", MONTH_TOTAL_WORD % rep.get("label", month), total, total),
              _line("documents", DOCS_LINE_WORD, documents, None),
              _line("gap", GAP_WORD, gap, None)]
    closing = int(row.get("batch_9998_rows") or 0)
    no_excl = sum(int(x.get("no_excl") or 0) for x in rep.get("split") or ())
    when = read_time(row.get("computed_at"))
    partial = when is not None and _partial(month, when)
    notes = ([rv._count(closing, *CLOSING_SAID)] if closing else []) + ([rv._count(no_excl, *NO_EXCL_SAID)] if no_excl else [])
    return {"state": "read", "said": "", "lines": lines, "total": total, "documents": documents, "gap": gap,
            "codes": sorted(codes), "computed_at": row.get("computed_at"),
            "read_said": READ_SAID % when.strftime("%d/%m/%Y %H:%M") if when is not None else "",
            "partial": partial, "partial_said": PARTIAL_SAID if partial else "", "notes_said": notes}


def lay(report: Any, held: Any, state: str, codes: Any) -> Any:
    """`report` (books.revenue_of's: revenue.month_reports over the summary's months) with `pl` = {"state", "said",
    "codes"} and, when the codes are set and the revenue table was read, `pl` on each of its months (rules 2-4). `held`:
    the revenue table as the desk's snapshot read it (ledger_store.revenue_rows), None when it is not in the database, or
    {"error": its class}. A report that is not one (its {"error"}) is returned as it is."""
    if not isinstance(report, dict) or not isinstance(report.get("by_month"), dict):
        return report
    codes = sorted(int(c) for c in codes or ())
    if state == "set" and held is None:
        state = "absent"
    elif state == "set" and (not isinstance(held, dict) or held.get("error")):
        state = "error"
    if state not in STATES:
        state = "error"
    out = dict(report, pl={"state": state, "said": STATE_SAID.get(state, ""), "codes": codes if state == "set" else []})
    if state != "set":
        return out
    out["by_month"] = {m: dict(rep, pl=_month(m, rep, held, codes)) for m, rep in report["by_month"].items()}
    return out
