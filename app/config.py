"""Configuration from the environment. WIZ_PRIVATE_KEY and DATABASE_URL are secrets.

The server and the two company databases are not secrets (Nadav, 2026-11-18):
the token reaches a Demo company and the real one, both on LB19. The service
starts on Demo and moves to the real company by changing WIZ_COMPANY, a
deliberate one-line act. DATABASE_URL comes with the Repl's Postgres (the
workspace and the deployment each have their own); it carries a password, so
it is only ever reported as set or not.

The ledger's two lists of sort codes are not secrets and are fixed here, in code (Nadav 14.12: "יותר קל לשנות קוד ולפרוס
מאשר ידנית סודות"; the docs repo's norm of 10.12: only a secret goes to Secrets). A change to either is a commit and a
Republish. The environment is never read for them, so a Secret of the same name left in Replit changes nothing.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Mapping, Optional

from .wizcloud import key_problem  # one rule for the key, here and in the client

COMPANIES = {
    "demo": "wizdb2245n4",  # "Demo"
    "analiza": "wizdb2245n5",  # "אנליזה מודיעין סייבר"
}
DEFAULT_SERVER = "lb19.wizcloud.co.il"
DEFAULT_COMPANY = "demo"
_SERVER_RE = re.compile(r"^lb\d+\.wizcloud\.co\.il$")

# The ledger's sort codes (the docs repo's runbook hashavshevet-ledger-report-for-the-api.md §6, read 14.12 off the account
# index Chava sent; every code is a number, never a name or a range). Comma lists, read by app/books/ledger_totals.py
# `salary_codes` / `revenue_codes`; /health says set, missing or bad of each, never the list.
# The salary codes (B3, ADR-0187 §3): salaries and their liabilities, employees, loans to employees, lecturers. Their lines
# go into the month's merged line, whatever their size.
LEDGER_SALARY_CODES = "201,204,206,207,208,220,250,820"
# The revenue codes (ADR-0206 §1; Chava's answer of 14.12): kept per account and month, and left out of B3's lines. A code
# on both lists makes the revenue list bad (`revenue_codes_bad`), and a run stores nothing until a dry listing of exactly
# these codes ended whole and named an account (`revenue_codes_not_listed`).
LEDGER_REVENUE_CODES = "700,710,720"
# The matches (FR-L9 restated, ADR-0211 in the docs repo): the customers' cards are sort code 106, the code Chava built
# "התאמות לקוחות לאנליזה" for (14.12), and the reading starts in 2025 so that a match of a 2026 invoice is read whole.
MATCHES_SORT_CODE = 106
MATCHES_FIRST_YEAR = 2025


@dataclass(frozen=True)
class Config:
    server: str
    company: str
    db: Optional[str]
    private_key: str = field(repr=False)
    problems: tuple = ()
    database_url: str = field(default="", repr=False)
    # The key Make sends to run a tick of the books copy (spec §2.4), in a Make keychain, never inline.
    books_sync_key: str = field(default="", repr=False)
    # monday's API token (a Replit Secret): the same monday user as analiza-metrics' token (the desk move plan §2). The
    # reader only reads (app/monday/client.py refuses a mutation); reported as set or not, never shown.
    monday_token: str = field(default="", repr=False)
    # The monday app's Client Secret (a Replit Secret; Developer Center, Basic information, "Client Secret", not the
    # "Signing Secret"): monday signs the board view's sessionToken with it (app/desk/auth.py). The desk's view is a second
    # feature of analiza-metrics' app (the desk move plan §2, option A), so the value is the one analiza-metrics holds.
    # Reported as set or not, never shown.
    monday_client_secret: str = field(default="", repr=False)
    # The ledger report's External file (B3, ADR-0187 §6): the whole JSON of "כרטסת לאנליזה" as one Replit Secret, never in
    # git. Its `datafile` is the report itself. /health says set, missing or bad (app/books/ledger.py), never a field of it.
    ledger_report: str = field(default="", repr=False)
    # The ledger's salary codes (B3, the owner's decision of 26.11): LEDGER_SALARY_CODES above, fixed in code since 14.12.
    # Their lines go into the month's merged line (app/books/ledger_totals.py); an empty list stores nothing. The default
    # here is only a Config built by hand (a test); `load` always gives the list.
    ledger_salary_codes: str = field(default="", repr=False)
    # The ledger's revenue codes (ADR-0206 §1, 09.12): LEDGER_REVENUE_CODES above, fixed in code since 14.12. Their accounts
    # are kept per account and month (app/books/ledger_revenue.py), and B3 leaves them out of its lines.
    ledger_revenue_codes: str = field(default="", repr=False)
    # The matches report's External file (ADR-0211, 14.12): the whole JSON of "התאמות לקוחות לאנליזה" (R-B) as one Replit
    # Secret, never in git - this repository is public, and the report's `datafile` is the books' own report, as B3's is
    # (ADR-0187 §6). /health says set, missing or bad (app/books/ledger.py), never a field of it.
    matches_report: str = field(default="", repr=False)

    @property
    def ok(self) -> bool:
        return not self.problems


def load(env: Optional[Mapping[str, str]] = None) -> Config:
    env = os.environ if env is None else env
    problems = []
    key = (env.get("WIZ_PRIVATE_KEY") or "").strip()
    if not key:
        problems.append("WIZ_PRIVATE_KEY is not set (a Replit Secret, or the repository secret for live-check)")
    elif key_problem(key):
        problems.append(f"WIZ_PRIVATE_KEY {key_problem(key)}")
    server = (env.get("WIZ_SERVER") or DEFAULT_SERVER).strip().lower()
    if not _SERVER_RE.match(server):
        problems.append(f"WIZ_SERVER {server!r} is not an lbN.wizcloud.co.il host")
    company = (env.get("WIZ_COMPANY") or DEFAULT_COMPANY).strip().lower()
    db = COMPANIES.get(company)
    if db is None:
        problems.append(f"WIZ_COMPANY {company!r} is not one of {sorted(COMPANIES)}")
    return Config(
        server=server,
        company=company,
        db=db,
        private_key=key,
        problems=tuple(problems),
        database_url=(env.get("DATABASE_URL") or "").strip(),
        books_sync_key=(env.get("BOOKS_SYNC_KEY") or "").strip(),
        monday_token=(env.get("MONDAY_TOKEN") or "").strip(),
        # trimmed: a newline pasted with a secret is a 401 on every open with nothing on screen to say why
        monday_client_secret=(env.get("MONDAY_CLIENT_SECRET") or "").strip(),
        ledger_report=(env.get("WIZ_LEDGER_REPORT") or "").strip(),
        matches_report=(env.get("WIZ_MATCHES_REPORT") or "").strip(),
        # fixed in code, never the environment's (the docstring): read at each load, so a test may set the module's value
        ledger_salary_codes=LEDGER_SALARY_CODES,
        ledger_revenue_codes=LEDGER_REVENUE_CODES,
    )

