# CLAUDE.md - analiza-finance

The home of finance at Analiza (renamed from `finance-sync` on 2026-11-19): the Hashavshevet (WizCloud) books, read only;
the reconciliation against monday as tested code; the gaps as items and the gated actions on monday; and Chava's finance
desk, moving here from analiza-metrics. Its docs, decisions and backlog live in the docs repo `nadav-shpitzik/Analiza-Monday`:
the service page `docs/services/analiza-finance/README.md`, ADR-0185 (this home) and ADR-0176 (read-only books), the spec
`docs/design/analiza-finance-spec.md` with its two companions (the reconciliation rules, the desk move plan), and the build
in slices `docs/backlog/0301-analiza-finance-build.md`. Boot from there for anything beyond this repo. Talk to Nadav in Hebrew.

**Nadav's go on the spec: 19.11. The build follows the slices of backlog 0301.** S0 (the home: the name, the build from
GitHub `main`, Postgres, the saved session, the test of every documented path) is in the code; its acceptance is read on
the deployment's `/health` and `/check` (0301 says where it stands).

## Hard rules

1. **Read-only toward the books.** `READ_PATHS` in `app/wizcloud.py` is the only way out, matched
   exactly. Never add a path that creates, issues, deletes or imports anything, and never register,
   change or delete a webhook (`TriggersApi/setURL|updateURL|deleteURL`) from code. Any of those is a
   new ADR in the docs repo plus Nadav's explicit go, and is tried on the Demo company first.
2. **The private key travels in the createSession URL.** Never log, print, return or put in an
   exception a URL or a request object. The `httpx` and `httpcore` loggers stay at WARNING. Errors
   carry a `kind` from the closed `KINDS` list plus a redacted, truncated message. **A session string
   carries all of Chava's rights for 24 hours:** it is saved only sealed (`app/store.py`, AES-GCM under a
   key derived from the private key), never printed or exported, and `wiz_sessions` is never granted to
   another service's role. `DATABASE_URL` carries a password: reported as set or not, errors by class.
3. **Demo first.** `WIZ_COMPANY=demo` (`wizdb2245n4`) is the default. A new call or report runs on
   Demo before `analiza` (`wizdb2245n5`).
4. **No data from the books in git or in chat.** Report output carries names, ID numbers and
   salaries. Write it under `exports/` (ignored) or to the database, show shapes and counts, not
   rows. `.gitignore` blocks csv/xlsx. **An ID number is never stored server side** (ADR-0173 §1,
   ADR-0171 §1): text from the books is cleaned of digit runs before it is written (spec §3.4).
5. **A success shape is unverified until a live answer is seen.** Code that reads a response it has
   never seen says so in `/check` (what shape it found), never `except: pass`.
6. **A reconciliation rule exists only with its test** (the rules file, §0). A name is only ever a
   candidate; a match is made by a cited number or a link.
7. **Every write to monday: dry run, approval, write, read-back** (spec §7). **The server writes nothing to monday**
   (ADR-0188, since D2): the desk's writes - the charge boards' allowlisted columns and a customer's four billing
   details - are the person's own, in the browser through `monday.api` (`mondayWrite`, behind `WRITABLE`, held identical
   to the server's `desk_writes`); a session writes through the monday connector after Nadav's go in chat.
8. **A Postgres schema change goes to the development database first, from the Shell**, then a
   Republish whose SQL is read (the norm in the docs repo's CLAUDE.md). **The deployment never changes its own
   schema** - no migration at startup, no `CREATE ... IF NOT EXISTS` at first use - so production's schema comes
   only from the publish and can never run ahead of development (`app/migrate.py` says why; review 19.11).

## Working here

- Tests: `pip install -r requirements-dev.txt && python -m pytest -q`; the store's SQL runs against a real,
  empty Postgres when `TEST_DATABASE_URL` is set (CI: `tests.yml`, Postgres 16, every push to `main`). Every path
  the vendor documents is in `DOCUMENTED_PATHS` (`tests/test_wizcloud.py`: 60 as the vendor writes them, read 19.11
  from both docs versions with their JS and screenshots, five SwaggerHub specs and 16 npm client versions) and refused
  unless it is in `READ_PATHS`; a path the vendor adds goes there. Read the docs with broad patterns: the vendor
  writes `docsapi/...`, `cancelKabala/cancel` and `inv_issue/restoreDoc` too (an `...Api/` regex missed them).
- `WIZ_PRIVATE_KEY` lives only in Replit Secrets (workspace and deployment) and in this repo's Actions secret
  for live-check. Locally, tests use a
  fake transport; a live local run takes a placeholder key and proves only the error path.
- Live check without Replit: dispatch `live-check.yml` (inputs `company`, `doc_ids`, `session_test`), read the job
  log. It prints shapes and non-personal values only; keep it that way (`SAFE_FIELDS` in `scripts/live_check.py`).
- **The books copy (B1) and its tick (B2):** `app/books/` (clean, parse, store, sync). A tick is `POST /api/books/tick`
  with `Authorization: Bearer <BOOKS_SYNC_KEY>` (Replit Secret; Make's keychain), boxed at 60 s from the request's
  arrival, always 200 with `ok`, `reasons`, `alert`, a Hebrew `message` and the `email` Make sends to Nadav (ADR-0178's
  shape; `?alert_test=1` is a test alert that reads and writes nothing); the phases are in
  `app/books/sync.py`'s docstring. The detail is `GET /api/books/status` behind the same key. The public `/health`
  says only whether the last run worked and why not, how many numbers are missing and whether the key is `ok` - no
  count and no number of documents (Nadav 19.11: the deployment is public). `books-check.yml` (inputs `company`,
  `box_s`) runs a copy, a full re-read and a steady tick into a throwaway Postgres inside the job and prints counts
  only (`scripts/books_check.py`): series, what the cleaning cost, id gaps, what a tick reads in its box.
  **Demo holds no documents** (every id probed, 22.11). The cleaning judges a number whole (`app/books/clean.py`'s
  docstring is the rule); a new text field goes through it, and a new number shape comes with its test. A document's
  `total_excl` is after its own header discount (`DiscountPrc`, a percent; `tftalvat` is before it, `Tftal` after), when
  `Tftal` confirms it to five agorot (`parse.py` `_after_discount`; read live 14.12: one document of October 2026 stood
  millions above its own total, and the revenue report's month with it); it is in the content hash, so a re-read rewrites.
  A document an older rule read is read again within a few ticks, not by the weekly sweep (15.12: the discount reached
  October's documents only with it): `PARSE_SINCE` in `app/books/sync.py` is the time the first tick on the new rule
  began, and phases 8 and 10 read every held document last read before it again, the highest id first - phase 8 those
  among the `REPARSE_HELD` (1,000) highest ids, before the sweep; phase 10 the rest, in what the sweep leaves. `PARSE_RULE`
  is the sha256 of parse.py and clean.py, pinned by a test that fails on a change to either until it is set again, with
  `PARSE_SINCE` moved past the publish when what a read stores changed. One that answered "not found" waits for the
  re-check of the missing. `/health` `books.reparse`: the time and `waiting`, `pending` or `done`, never a count;
  `/api/books/status` `reparse.left` counts them.
- **The ledger report (B3, 26.11; ADR-0187):** `app/books/ledger.py`. The definition is the External file of "כרטסת
  לאנליזה", the whole JSON as the Replit Secret `WIZ_LEDGER_REPORT`, never in git; `load_definition` finds its four parameters
  by name and `opOrigin`, never by position, and refuses in a closed word (`REASONS`). `month_parameters` sends the file's
  entries whole with only `defVal` changed, the shape the vendor documents (wizcloud-api's docx, all 16 versions): a sort code
  bare, by default the whole range; a date as `'YYYY-MM-DD'`, the file's own form, **a hypothesis the first live answer
  settles**. `describe` says an answer's shape only: keys and types, the row count and `hit_limit`, the columns carried and
  missing, distinct sort codes and months, rows outside the month asked, whether debit and credit are numeric. A key that is
  neither the definition's nor a plain field name is counted, never said, and `tests/test_ledger.py` scans every output for
  every fixture value (and proves the scan sees a leak). The probe is `POST /api/books/ledger/probe` behind the sync key
  (checked before the body is read), `{"month": "YYYY-MM", "company": ...}`: always 200 after the key, with an `error` from
  `PROBE_ERRORS`, boxed like a tick, nothing of the answer kept or logged. **The deployment reaches only `WIZ_COMPANY`**
  (`other_company`; one session, the tick's), so Demo is probed from the Repl's Shell on a local server (the README has
  both commands). `/health` `books.ledger_report`: `set`, `missing` or `bad`, never a field.
- **The ledger's totals (B3, 26.11; ADR-0187 §2-§5; the owner's merge, 26.11):** `app/books/ledger_totals.py` sums,
  `app/books/ledger_store.py` keeps, in `migrations/007` (CREATE only, five tables). Never a row. Kept: (a) per month (by
  "תאריך") and sort code a line's debit, credit, rows, accounts and `masked_keys`; (b) each code's name, cleaned; (c) each
  account key's code, **only a key the copy's cleaning keeps whole with at most five digits** (`storable_key`): student cards
  are keyed by ID numbers (ADR-0173 §1), so such a key is never stored, hashed or kept, only counted. **One merged line a
  month** (sort code `MERGED_CODE` -1, "שכר ונלווים וקודים קטנים") takes (1) the salary codes, listed explicitly in
  `LEDGER_SALARY_CODES` in `app/config.py` (a comma list fixed in code since 14.12, never a Secret and never guessed by a
  name; an empty list reads and counts and stores nothing, `salary_codes_not_set`), (2) every line of fewer than three accounts, and (3) every line with a thin
  side, whole: a side one or two accounts fill, or whose total (not zero) one account's sum, or two accounts' sum, holds to
  within a tenth (`REST_SHARE`: the (2, 90%) dominance rule, searched over every one and every two accounts, since two
  that cancel, +X and -X, fill a side and leave it one account's own; the review of 26.11). It stands on the same terms.
  While it does not, the standing lines fold into it, the fewest accounts first and then the lowest code (`merged_by`
  `balance`); none left and it still does not stand, the month keeps no line at all (`merged: "withheld"`, `kept_lines`
  0). A month's lines net to zero, so a month keeps every line or none and the balance derives nothing. The database's
  CHECKs refuse a line of fewer than three accounts and a key with six digits or a "#". Batch 9998 never enters a line:
  its rows and totals per month are in `ledger_months`. A run replaces each month whole in one transaction, and only a month
  read whole: a part of `SPLIT_AT` (900) rows or more, or at the report's `limit`, is split by sort code at the median of
  the codes it carried (at most `MAX_PARTS` calls; one code that large in a month is `cut`, and a split by date would be the
  next step), since `limit` is not sent and a cap of the vendor's own would cut an answer at exactly that cap, between whole
  transactions, where the balance cannot see it (October 2026 came back whole at 902 rows, 26.11: no fixed cap is under
  902); every row readable and inside its cut (`unreadable`, `outside`, `columns`; a month of October's size is read in
  parts now, so the first run tries the narrower sort-code cut, and a vendor that ignores it refuses the month); the month
  balanced (`unbalanced`: a row lost inside a transaction; a month refused so says why in counts and closed words,
  `balance`: how far it is off as a `GAP_WORDS` word, its transactions by "מספר תנועה" that do not balance and how many
  of them are one-sided, rows finer than an agora, counter-accounts ("חשבון נגדי") that are no row's account, and in the
  dry listing `elsewhere`; never an amount, a key or a number: the first live dry listing, 29.11, refused August to
  October so; the second found every row its own transaction number, so the counts say more since: `rows_by_side`,
  `negative`, `gap_columns_signed` for a credit written below zero, `no_batch` and `gap_without_no_batch`,
  `transactions_shared`, and `groups` by date, batch and reference; the third found the rows whole transactions but for a
  few groups a month, so `groups_by` and `unbalanced_groups`, each described in closed words with its sort codes and their
  names); an empty answer for a month held with rows is `emptied`, never
  trusted. Routes behind the sync key: `POST /api/books/ledger/run` (`{"months": [...], "dry": false}`, 1 to 12, default the
  previous and the current month in Israel time; boxed like a tick, always 200, counts and closed `reasons` only;
  `"dry": true` is the dry listing the salary codes are chosen from: per code its name and its distinct accounts in those
  months, never an amount, nothing stored) and `GET /api/books/ledger/totals?from=&to=` (the kept lines and the merged one,
  money as text). `/health` `books.ledger`: `salary_codes` (`set`, `missing` or `bad`, never the list), the last run's
  times, ok and reasons, and the months held, never a total. `tests/test_ledger_totals.py` scans every table for every form
  of the fixture's ID keys, and every answer and log for every fixture value; it recomputes every kept line from the rows by
  brute force (`exposed`: no side within a tenth of one or two accounts) and holds every month's kept nets to zero. Deploy
  it as a schema change (below); Make's nightly call is not wired yet.
- **The ledger's revenue accounts (slice 2, 09.12; ADR-0206 in the docs repo, the summary-tab spec §12.4), read only:**
  `app/books/ledger_revenue.py`, its docstring the rules, kept by `app/books/ledger_store.py` in `migrations/009` (CREATE and
  ADD only: `ledger_revenue_runs`, `ledger_revenue_months`, `ledger_revenue_accounts`, and `ledger_months.excluded_codes`
  with `excluded_run`; **a schema change: it ships in the order below**). The codes are `LEDGER_REVENUE_CODES`
  in `app/config.py` (a comma list fixed in code since 14.12, never a Secret, a name or a range; Nadav: "יותר קל לשנות קוד
  ולפרוס מאשר ידנית סודות"): an empty list reads nothing (`revenue_codes_not_set`),
  a code on the salary list too makes it `revenue_codes_bad`, a salary list that cannot be read stops the run
  (`salary_codes_bad`), one not set stops nothing. **A list is listed before it is stored:** a run stores nothing until a
  dry listing of exactly its codes ended whole and named an account (`revenue_codes_not_listed`;
  the listing is a `dry` row of the run log, its months and codes only; a quiet or a future month names none, 13.12), so a
  salary code put in the list while `LEDGER_SALARY_CODES` is empty shows its accounts' names to a person before any sum is
  kept. Each code alone and each month alone, from the same report as B3; kept per month and account: its
  key, cleaned name, code, debit, credit and rows, never a row. A key the copy's cleaning would not keep whole (masked, six
  digits or more, empty) refuses the month (`personal_key`, counted, never said); a month is whole or nothing (`outside`,
  `cut`, `unreadable`, `columns`, `emptied`: a code held with rows that answers none, judged by itself, its codes in
  `emptied_codes`); rows finer than an agora are counted (`fine_rows`) and kept as the books hold them; batch 9998 is
  counted apart, in no account's sums. B3 leaves the revenue codes out of every line, its merged line included, and records
  them per month with its run (`excluded_codes`, `excluded_run`: a B3 of before 009 overwrites the month and is never
  believed); the revenue run refuses a month B3 holds without them (`ledger_month_stale`, checked before the read and again
  in the replacing transaction) and lets go of such a month when it holds a code no longer listed (`dropped`), and B3 leaves
  out every code the revenue table holds for that month, read again in its own transaction (`revenue_changed`); both runs
  take one advisory lock, and each replacing transaction the month's own (`_month_lock`). Routes behind the sync key: `POST
  /api/books/revenue/run` (B3's body and box; `"dry": true` is that listing: each code's accounts, key and name, never an
  amount, for Nadav's approval) and `GET /api/books/revenue/accounts?from=&to=`. `/health` `books.revenue`: the list's state
  (`set`, `missing`, `bad`, `salary_bad`), the last run and the months held, never a sum. Make calls it with `{}` every day at
  06:10 Israel time (scenario `9198529`, since 15.12; the docs repo's make-scenarios). **In the desk** (`app/desk/revenue_pl.py`): part (א) of the month's revenue report, at its head on the tab and in the
  file's summary sheet, in Chava's order: each code's accounts by key, the code's total ('סה"כ קבוצה X', or one account
  alone as "name (קבוצה X)"), the month's total, the documents' total before VAT and "הפרש מול המסמכים" (the documents less
  the accounts), every number the server's. A month not held is "לא נקרא", never zero; one held with other codes says so
  (`other_codes`); until the list is set the part says so (`missing`, `bad`, `salary_bad`; `absent` before the publish).
  Under a month read, when it was read in Israel's time (`read_said`), and for one read before it ended that its accounts
  are partial (`partial`: red on the page, bold in the file; the gap sets documents read hourly against a ledger read when
  a run read it), and the documents with no total before VAT, which no gap holds (`notes_said`). The file's head says part
  (א) is the ledger's, by the row's date, only when it holds lines (`pl_read`: `SOURCE_PL_LINE`, `FILE_PL_SAID`). Read in
  the desk's one snapshot (`BooksStore.desk_snapshot`, inside a savepoint: a failed read is `{"error"}` and the documents
  stay), and `DeskBooks`' key holds the revenue table's mark (`desk_marks`: the months' count and a digest of each month's
  run and time, read in a savepoint of its own, a failure its SQLSTATE), so a run that replaces a month recomputes; a part
  whose accounts failed is computed again after `PL_RETRY_S` (300 s), never before. Tests: `tests/test_ledger_revenue.py`,
  `tests/test_desk_revenue_pl.py`, and the part's in `test_desk_revenue_page.py` and `test_desk_revenue_export.py`; the
  hostile review of 09.12, each finding a `test_review_*`.
- **The matches of the customers' cards (R-B, 14.12; ADR-0211 in the docs repo, FR-L9 restated), read only:**
  `app/books/matches.py`, its docstring the rule; kept by `app/books/matches_store.py` in `migrations/010` (CREATE only:
  `books_match_runs`, `books_match_readings`, `books_match_rows`; **a schema change: it ships in the order below**). The report
  "התאמות לקוחות לאנליזה" is the Replit Secret `WIZ_MATCHES_REPORT` (its External file whole: this repository is public, so never
  in git); the sort code and the first year are fixed in code (`MATCHES_SORT_CODE` 106, `MATCHES_FIRST_YEAR` 2025). Each year
  alone, split by months like B3, read whole or nothing stored (`YEAR_REASONS`; a month held with rows that answers none is
  `emptied`, judged by the month as B3's: a part the vendor answers "not found" is no rows). Kept per row: the account's key,
  day, movement type as it came (NULL, a receipt's, apart from '', a journal's), reference (five digits at most, judged as they
  came, else `#`: the copy's cleaning masks six), debit, credit, match number; never a name, a detail or a transaction number.
  A card the copy's cleaning would not keep whole may be a person's: dropped, counted (`personal_keys`), never kept, only its
  rows' references kept apart (`books_match_readings.dropped_refs`, for rule 5); the tables' CHECKs refuse such a key and a
  long reference. The rule: rows of one account sharing "מספר התאמה - ניתוח כרטיסים" are one match; a
  row is an invoice, a receipt, a credit, a journal line or other (`kind_of`, nothing guessed); a match counts when it balances
  to half an agora; one of invoices and receipts only **pays** its invoices in full; one with an invoice, no receipt and a
  row that is no journal line (a credit note) **closes** it, and nothing marks it paid; one of invoices and journal lines only
  **moves** it (read live: to another customer's card, where a receipt mostly paid it, or to a bank), and marks nothing and
  blocks nothing (a cancellation and its refund both by journal lines would read so: none read live; one read would be a question for Chava);
  one with a credit note, or a row not its own, **credits** an invoice-receipt in it, which then does not pay itself (its own
  receipt half carries its number); an invoice is judged by a match only when its number is on one row of the reading, a
  dropped card's included. A receipt sits in the reading by its card, amount and day (`receipt_rows`: no number on R-B's
  receipt rows; its value date was its row's day 163 of 163 times, 14.12; else within `RECEIPT_NEAR_DAYS`).
  The route `POST /api/books/matches/run` behind the sync key (`{"dry": true}` reads and counts, stores nothing; counts only,
  `matches.counts`); `/health` `books.matches`: the report (`set`, `missing`, `bad`), the last run, the years and when read, never
  a count. **In the desk** (`app/desk/b2b_paid.py` rule 3b): FR-D3's third source, only on the document's own card, its invoice
  row's debit the document's total with VAT to the agora, a receipt that names it first, its receipts held to FR-A2 (two of
  one day and amount mark nothing), and only while the reading is fresh (`matches.STALE_S`, 36 h; `desk.books.matches` in
  /health: `ok`, `stale`, `error`, `absent`; a stale or failed reading marks and blocks nothing); its evidence holds the match.
  Rule 3c (`doubted`): one receipt never pays two invoices, once by its text and once by a match its row sits in - the
  receipts of one card, amount and day take their rows one each (`_assigned`), and when they cannot without gainsaying their
  text, nothing they name and nothing those matches hold is marked. A mark made by a match says so (`by_match`), and a part
  shown once that reading is stale - held, or taken by the totals and the files (`current`) - leaves it out
  (`DeskBooks._without_stale_matches`; the part's key holds `matches_read_at`). `BooksStore.desk_snapshot` reads the rows in
  the desk's snapshot (a savepoint; an error is `{"error"}`), and `desk_marks` the reading's mark, so a new run or a reading
  grown stale recomputes. Tests: `tests/test_books_matches.py`, `tests/test_desk_b2b_paid_matches.py`, the hostile review of
  14.12 each finding a `test_review_*` (read live that day: none of its fixes changes a mark). Make calls it with `{}` every day
  at 06:00 Israel time (scenario `9198519`, since 15.12), so a reading is never 36 h old while the run works.
- **The reconciliation's reading of monday (R0):** `app/monday/client.py` reads only (a query that does not start with
  `query` is refused, and so is a job that asks for a `NEVER_READ` column: ID numbers, a sole proprietor's business number,
  bank details; moved there from `app/recon/reading.py` in D1); `app/recon/reading.py` holds the profile and `monday_side`, the
  guard every rule that matches the books to monday goes through.
  `MONDAY_TOKEN` is a Replit Secret, reported as set or not.
- **The actions (A1):** `app/recon/receipt_dates.py`, and `POST /api/actions/plan` / `POST /api/actions/verify` behind the sync
  key. They are the dry run and the read-back of a class-A fill (spec §7). The service never writes the charge boards: a session
  writes through the monday connector after Nadav's go, and then calls verify. A plan runs only on a whole reading (R0) and on a
  whole copy (`BooksStore.matching_snapshot`, one repeatable-read snapshot): the last finished run complete and ok, nothing in
  `books_retry`, and no hole in what is matched. A rule's bucket order is `BUCKETS`.
- **FR-C2, the invoice number (D3a, 26.11):** `app/recon/ref_fill.py`, the kind `b2c_ref_fill` on the same two routes. A row
  whose status says money came in (A1's MONEY_IN), with an empty "אסמכתת חשבונית", a readable amount and a day in 2026 (its
  "תאריך תקבול", else the day it was made, Israel's time) is proposed one number: the one uncited invoice-receipt of 2026
  (type 2 only; a tax invoice is counted, `tax_invoice_waits`) on a students' card (D3's side logic) whose card's name
  equals the row's as a set of words (the row's before its first "|", `person_name`: the helper's balance payment
  "<student> | השלמת תשלום" is the student's; a card's name is whole), whose total is within 1 ₪ and whose date is within
  30 days of the row's day (`FILL_WINDOW_DAYS`; farther is `date_far`: course prices repeat, so a same-name, same-price pair
  a season apart is the likeliest false link), held by no other row, its number carried by no other valid document. Any
  active row with an empty cell, the same name and amount and within the 30 days holds the document, whatever its status or
  year (a lagging "לא שולם" may be the real row): only a money-in row of 2026 receives a number, but any holder blocks. The
  cards, names and `place_of` are `app/recon/cards.py`, the desk's moved there, never copied (a test holds the desk's list
  and the plan in agreement). It reads `matching_snapshot(wide=True)` (the cards, one transaction); A1's stays narrow. The
  plan never says a name or an amount; `verify` asks the plan's question again, the window too, and says a number only when
  the books hold it.
- **The desk (D1, 24.11):** `app/desk/` and `frontend/`. The page `/desk/` is the Board View "כספים" (its views on the two charge boards are named "פיננסים" since the
  switch of 29.11, and the desk calls itself so: finance.js `DESK_NAME`, index.html), a second feature of
  analiza-metrics' monday app (the desk move plan §2, option A), so `MONDAY_CLIENT_SECRET` (a Replit Secret, reported as set
  or not) is the value analiza-metrics holds. `/api/desk` verifies the sessionToken (`app/desk/auth.py`; Analiza's account
  is pinned and nothing unpins it), refuses a guest, and gates each tab by membership of its charge board, fail closed
  (`app/desk/gate.py`). It answers counts only. The desk's reading (`app/desk/reading.py`) has the old `read()`'s shape for
  D2; the reader refuses every `NEVER_READ` column for every caller (an ID number, a bank account, an account's business
  number, and every mirror of one: three, read live 24.11), keeps only the cells it asked for, and a linked row answered
  from another board is a stranger, counted and dropped. An ID number typed into a name or a free-text cell is masked as
  the desk reads it (`mask_ids`: 8+ digits, judged whole by the books' cleaning, become `#`; shorter references stay, and a whole date or month is cut out first, QA 24.11; in the two invoice columns a cell A1 reads as a
  list of numbers is kept as typed and only a number of 7+ digits in it is masked, `mask_refs`, D3's review), so
  memory, `desk_readings`, the page and the Excel file agree (Nadav 24.11). The SDK is analiza-metrics' copy (its sha256 is pinned by a test). uvicorn's access line never carries a query string (`NoQueryInAccessLog`: a sessionToken, a search, a signed link). Every answer of
  1,000 bytes or more goes gzipped to a client that asks (`gzip_answers`, inside `security_headers`; QA 26.11: the desk's
  answer is about 1 MB), never the Excel file (an xlsx is a zip); the browser tests' stub serves it the same way.
- **A payment's two dates (15.12; Chava: "החזרים בדצמבר ע"ס 3900 בלבד ... זה צריך להיות תואם ברגע שאני מעדכנת שהכסף
  הוחזר"):** what came in is in the month of its "תאריך תקבול" (`month`, else the day it was made), what went back in the
  month of its "תאריך החזר" (`refund_month`, monday's automations stamp it with the status, MON-81; none, as on every refund
  marked before 01.09.2026: its payment's month). A period holds every payment one of the two falls in, once and in its one
  state, and counts only its own months' money (view.py `in_period`, `counts_in`, `counts_out`, `period_money`): the
  periods' figures and tiles, `filter_b2c`'s `period_in`/`period_out`, `list_totals`, the file (an amount of another period
  is an empty cell, `PERIOD_SAID` in "פרטים"), "לטיפול" (`books._tasks_of`), the summary's months and cut, and the page
  (`scFilter`; an amount of another period grey, its title where it counts, `PERIOD_SHOWN`, `otherPeriod`; a period's list
  holding a refund of the period shows "הוחזרו" beside "סכום ששולם", `period_refunded`). Under a search
  there is no period. Tests: `tests/test_desk_refund_month.py` (Chava's December in small, every tie, the page by node).
- **The desk's page (D2):** `frontend/finance.js` and `finance.css` are analiza-metrics' (da671b2), ported faithfully (what
  changed is listed at the top of `finance.js`); `frontend/desk.js` mounts them (the SDK, the sessionToken, `monday` whenever
  monday supplied a context, `board` only for the two charge boards), and `/desk/?check=1` draws D1's self-check
  (`frontend/check.js`). The page calls `/api/desk` paths only, never one under `/api/finance`, and every monday request goes
  through finance.js's one door (`mondayCall`; its writes in `mondayWrite`, behind `WRITABLE`: a column change, and a billing edit's Update only when the app has `updates:write`). What the server never
  reads (an ID number, a refund's bank account, a company's ח.פ) is read there as the person, only when shown (an ID number
  also for "ייצוא לאקסל עם ת.ז", D4, into that file alone), kept in the page's memory and sent nowhere; a read on its way shows its own spinner in its cell, and nothing of the page covers the
  desk (`READING`; QA 26.11: the grey on the visit's first details is monday's, around the view, on its first monday.api). A failed "רענון" keeps the desk and what was typed, and says so beside the reading's time
  until the next reading (`REFRESH_FAILED`, D4's review); a "not yet" (429) is a flash counted down to the wait's end, and
  gone with it (`flashWait`, QA 26.11). An amount struck through says why on hover ("לא נספר: הסטטוס אינו מציין שהתקבל כסף"). Every amount
  `money` or `money2` draws is one unbreakable piece (`<bdi class="fin-nw">`; backlog 0351, QA 16.12: its ₪ wrapped alone
  to the next line), and every amount written into a sentence has a no-break space before its ₪ - the page's `amountText`
  and the server's one helper, `cards.money_text` (books, b2b_paid and b2b_books write with it; the hostile review of
  16.12) - held on every tab at both widths by a browser test, and the server's formats by a scan of `app/`
  (tests/test_desk_summary_invoices.py). A header cell draws its lines above and below as an inset shadow, never a border
  (QA 16.12: in a table whose borders collapse, Chromium paints a border where the table had it, not at its stuck header,
  so the rows scrolled under the header showed through it, in every table at every zoom; tests/test_desk_sticky_head.py
  reads every stuck header's pixels at four zooms). A pending
  receipt ("שולם, קבלה לטיפול") is a queue: its list is the oldest first, on the page and in the file alike (view.py
  `B2C_SORT`, finance.js `SC_SORT`, held together by tests/test_desk_parity_js.py), and beside its date, in every list, and in its
  details it says how long it has waited from that date (`waitedText`: "ממתין 14 ימים", red from a week on, `WAIT_LATE_DAYS`;
  Nadav 26.11, receipts go out slowly),
  a line of its own under the date (9d4d5b8: on the date's line it widened the column). And what the books hold of each receipt
  (the same day; `receipt_books`, app/desk/books.py `receipt_in_books`, laid by `merge` only from a current part of this reading,
  as a proposal is): "הופקה בחשבשבת" when A1 matched the row (`fr_c2.A1_MATCHED`) and a number it cites is the one valid
  invoice-receipt carrying it, answered by the books (not `missing`) and on a card of the row's name, or when the desk proposes
  the row a number (D4's proposal: from the era on, and "זו לא החשבונית" takes the label with it, dismissals.py `hide`) - the second
  review of 26.11 found "issued" on another payment's, year's or person's receipt and on one the books answered "not found";
  its number in the chip's title and in the details, and in the title what is left: issuing a receipt in Hashavshevet does
  not send it (Nadav 27.11), so the title, the legend and the line over the queue ask to send it and mark "יצאה" (view.py
  `RECEIPT_ISSUED_TODO`; the line's own words, "אותה" or "את הקבלות"), and since the QA of 29.11 the details say it whole
  under the number (`receipt_books.todo`: a hover is not read by all); "ממתין לעדכון" when a number it cites is just past the end of its series
  (`late_numbers`, counted `later`); else "לא זוהתה בחשבשבת", which is not "none issued" (the legend says so). A chip beside the
  books' others under the state, never in "שליחת קבלה" (a word wide: "בחשבשבת" broke in the middle there), two lines at most at
  1280 and 1400 (tests/test_desk_books_page.py); the line over the queue, its split, is GET /api/desk/totals `receipts`
  (`receipts_split`: issued, not, later, unknown), counted once. Tests: `tests/test_desk_receipts.py`, the page's in test_desk_page.py. At
  the desk's foot, "חסר כאן משהו? פנייה לנדב" is back as analiza-metrics' desk had it (`ASK_URL`, usage `ask`; QA 26.11).
  **Since 16.12 it says "חסר כאן משהו? פנייה בפורטל אנליזה" and opens the portal** (`5107467853/views/60544626`): the form
  it opened was turned off on 07.12. No message of the desk names a person to turn to - every "יש לפנות לנדב" became
  "יש לפתוח פנייה בפורטל אנליזה" (Nadav 16.12: a function, not a name; guarded by tests/test_desk_page.py).
  Until 24.12.2026 a closable "מה השתנה" of six lines under the top bar (`WHATS_NEW`: the move's four, and since the UX
  review of 26.11 "לא פער" and the receipts' queue; the file with the ID number left on 29.11, not new to Chava), closed for good in the browser
  (localStorage, best effort; QA 26.11); the browser tests open the desk as one who closed it (`qa_visit(whats_new=False)`). A row's action in its details floats beside its control, as a batch
  does (`actPop`), so no row moves, and the whole box stays in the view below a table header stuck at its top
  (`stuckHeads`, QA 26.11: a box above a row near the top went under the header) - while what it floats beside is in
  the view: scrolled out of it, the box leaves with it, hidden with what it holds kept, and is back beside it when the page
  scrolls back (QA 29.11: kept at the view's edge it floated over other rows as if theirs). One flash shows at a time: a new one takes the place of the one on the screen.
  Every Excel file ends in a flash, whatever monday or the browser did (QA 29.11: "ייצוא לאקסל" once did nothing, no tab
  and no word): the list's file says it is ready ("קובץ האקסל מוכן: ... לא נפתח?") with "הורדת הקובץ", its signed link
  downloading in place on a fresh click (`flash`'s press, `download`: a download from monday's frame works, a new tab may be
  refused with no sign; openLinkInTab is waited for at most `OPEN_TIMEOUT_MS`), and its button says "מכין קובץ..." while
  it is asked (`exportButton`, `EXPORTING`); the file with the ID number says it was made ("נוצר", never "יורד": that is not
  known) with "הורדה", which saves the same bytes again. The root
  keeps its scrollbar's room (desk.css `scrollbar-gutter: stable`), so the desk never moves sideways when the page gets
  shorter (QA 26.11; measured with real scrollbars, `qa_visit(scrollbars=True)`). Tests:
  `tests/test_desk_page.py` (node) and `tests/test_desk_browser.py` (Playwright).
- **The desk's usage (D2):** `POST /api/usage` keeps what the page sends in `desk_events` (`app/desk/usage_store.py`; `migrations/005`
  is analiza-metrics' 004 statement for statement, so D5 imports that history row for row): closed words and counts, checked
  by `app/desk/usage.py` (analiza-metrics' vocabulary, ported faithfully), never a name, an amount, a search's text or an ID
  number. The sessionToken only, under the token's user id, with a limit of its own apart from the desk's budget. The table
  is never made at runtime: a missing one is `store_schema`, 503 `usage_unavailable`, said in `/health` `desk.usage`. A kind
  or a detail changes in the page and the vocabulary together (`tests/test_desk_usage.py`); the queries: `docs/usage-data.md`.
- **The desk's stored reading and its refresh (D2, 24.11; analiza-metrics round 3 slice 2 at da671b2):** `HeldReading`
  (`app/desk/reading.py`) keeps the last reading in `desk_readings` too (migrations/006, one row, `app/desk/store.py`: never
  a `NEVER_READ` column, and the store refuses a text that names one). A plain `GET /api/desk` past the span answers the
  held reading, or on a cold instance the stored one, at once with `refreshing: true`; `?fresh=1` and `POST /api/desk/refresh`
  read a refresh (`read_delta`: each board's items updated since the held reading, read again by id; the deciding leads every
  time; the two charge boards' ids paged, so a charge that left unseen is dropped and one that came unseen is read by id),
  whole instead with nothing held, after `FULL_AFTER` (36 h), on ids that cannot be reconciled or a failed refresh (at most
  once per `FALLBACK_GAP`, never on `NO_FALLBACK` or a rate limit). A request, never a thread. `/health`: `desk.last_reading.kind`,
  `desk.refresh` (codes), with a database `desk.stored` (its age); never a count of rows. Tests: `tests/test_desk_mirror.py`.
- **What the books say in the desk (D3, 25.11), read only:** `app/desk/books.py`. A1's `analyse` (reused, never forked; it now
  also says `refused` and `group`) judges every Student Charge row of the desk's reading, and three buckets are marks on the row
  (`books_ref_invalid`, `books_amount_differs`, `books_receipt_unpaid`): a red chip with its words filled on the server, under
  the row's state and in "מה לבדוק" (no column added: QA 4's widths), a sentence in the details, the chip in the files.
  Since the QA of 26.11 the chip is short ("חשבשבת: לא נמצא", "חשבשבת: סכום שונה", "חשבשבת: שולם": the legend's terms; two
  lines at most at 1280, where its whole words took six), its sentence its title; the whole words (`long`) are the files'. A
  cited number just past the end of its series (`not_yet_read`: at most 20 past the last of the series nearest below, held by no
  document of the copy) is not yet in the copy (read hourly): no mark, a note in the details; one further on is "לא נמצא", and a
  number the copy holds as a draft is "טיוטה".
  `books_receipt_unpaid` is read off the row itself, never off A1's buckets (`receipt_unpaid_facts`): "לא שולם", "יש בעיה" or an
  empty status (never "מלגת אנליזה" or an unknown label), every number cited a valid invoice-receipt of the window, and its amount
  empty (A1's `amount_unreadable`, the usual unpaid row) or its group's sums within the tolerance. A mark moves no row and changes no sum; a marked row from 25.10.2026 is in "לטיפול"
  too (`books_task`: filter_b2c and the page's scFilter alike). Under "לטיפול", the documents of the era no charge row cites:
  the students' (a card with an invoice-receipt and no proforma, no Account's key; candidates by name, the row's before its
  first "|" and shown whole, never a match), the
  companies' (an Account's `מפתח חשבשבת`, the whole board read by `AccountKeys`, never `text_mm3y3gm7`), card 10091 counted
  apart while no Account owns it (`cards.vouchers_apart`: since 03.12 the vouchers are B2B Charge rows of משרד הביטחון, so
  their charges' evidence makes it that Account's card, its documents counted, listed and judged as any company's), the
  unclear ones to a member of both charge boards only (`visible_part`). A card key that is masked ("#": the copy's
  cleaning masks a key of six digits or more) or empty names no card (`card_of`): its side is judged by the card's name
  (`side_card`: NFKC, case folded, spaces collapsed; evidence only, never matched to an Account or a row), so a proforma beside
  a company's masked invoice-receipts makes them unclear (FR-C4, 18.11); with neither a key nor a name, alone, by its type. Computed per reading and per books run
  (`DeskBooks`), only on a whole reading and a whole copy (`BooksStore.desk_snapshot`, one repeatable-read snapshot, judged by
  `not_ready`, A1's rule, now in app/books/store.py); else the last whole result `held`, or `none`, with closed reasons; a whole copy whose last run finished more
  than 3 h ago is `held` too (`copy_stale`, `COPY_STALE_S`: the marks never pose as current on a stopped sync); past Student Charge's window (2026,
  the desk's year) a part notes `student_window_ended` (NOTES: said after the reasons, by a current part too); `off`
  on Demo or without a database; an answer at once never reads monday for the keys (`pending`) and never waits for another request's computation. `/health` `desk.books`: state,
  as_of, reasons, never a count. No schema change. Tests: `tests/test_desk_books.py`, `tests/test_desk_books_page.py`.
- **What the books propose to fill (D4, 26.11, "רישום מחשבשבת"):** `app/desk/books.py` `proposals`, in the same computation.
  Never a rule of its own: FR-C2's `ref_fill.analyse` on the desk's own reading (Student Charge, B2B Charge, the Accounts'
  keys) gives the number, and A1's `analyse` on the rows as they would be with those numbers written gives the date (its
  `fill` bucket: an empty "תאריך תקבול" only; a row that already cites a valid invoice-receipt gets the date alone). Only a
  row the desk dates from ERA_FROM on, with a document from it on (older is C1's cleanup). A proposal and a mark never meet
  on a row; a proposal leaves the server only from an `ok` part computed on the reading shown (`merge`), never a held one.
  The chips `books_ref_fill` / `books_date_fill` are the legend's. The action `books_fill` (DESK_ACTIONS) writes them as the
  person: one step, the number (text) and the date (date), each only the value proposed and only into an empty cell
  (`if_empty`); `date_mm8yh4bn` is on `desk_writes` and WRITABLE as a date. `merge` lays on the row its chip (a flag, never
  `books_task`), `books_fill` {number?, date?} and the action; on the document `proposal`, and on each candidate the
  proposal is not for, why (`candidate_why`, QA 26.11): FR-C2's bucket for the row from the same analysis (`c2`, passed
  into `proposals`), "other_document" or "era", in closed words (`CANDIDATE_WHY`), never a name. The page (finance.js D4): the
  chip, the sentence and "רישום מחשבשבת" in the details, "הצעה: לרשום בשורה של ..." and its button in the list, "לרשום את כל
  ההצעות" above it, saying what it writes as its confirmation does ("22 רישומים ב-20 שורות: 2 מספרים, 20 תאריכים",
  `fillCounts` of the rows' `books_fill`, and beside it what a date alone is; QA 26.11) - all the batch of D2's 1.1 (one read, one confirmation, each row read again before its write; a row
  whose cells are not what the desk read is skipped and said, never written over: `fillMoved`), floating beside what was
  pressed - its report too: beside the document's line (`data-books-at`, kept once written), and where it was on the page
  once a reading took the document off (`POP_AT`); a batch's box is its one report, a flash only while the students' list
  is off the screen (QA 26.11). A proposal is always the reading's on the screen (D4's review): taken off the current rows when the confirmation
  is made, held to a newer reading that lands while it is open (`recheckBatch`: one withdrawn or changed leaves with its closed
  reason, `FILL_GONE` / `FILL_CHANGED`; with none left it closes, said) and checked again right before each row's write. Both
  reads take what the proposal rests on too (the action's `rests_on`: "סטטוס תשלום" by index, "סכום ששולם"), held to the
  reading (`restsMoved`), and right before a number is written one `items_page_by_column_values` read as the person
  (`READ_CITING`, `citedElsewhere`) finds a row of Student Charge that already cites it; a check that cannot be made fails
  the row. The legend says exactly what is checked. A date written here files its row under that date's month at once
  (`applyWritten`). Usage kind `books_fill` (`from`, `rows`). Tests: `tests/test_desk_books_fill.py` (the desk's proposals equal
  `ref_fill.plan`'s and A1's plan's on the same rows; the gate), `tests/test_desk_books_fill_page.py` (node, Playwright).
- **The students by cohort (D4, 26.11; backlog 0313), read only:** `app/desk/cohorts.py`, in the desk's answer as
  `b2c.cohorts` (Student Charge's members only). Only cohorts on the voucher track (Registration Flow `color_mm31k62f` index
  3, `on_track`): one on another track is shown nowhere, priced or not. Per such cohort with one clean "מחיר" (`text_mm5fhydb`,
  `price_of`, an invisible mark at its edge a space as A1's `_clean` reads it; else listed with why and no money, and a
  cohort "בוטל" too): its students from Enrollments, never from the payments (Status נרשם
  by index, the helper's IN set - {1} since 17.12, when פעיל, At Risk and סיים were deleted; one per person), what each paid (their payments' `net`, the desk's own
  money; a payment filed by its lead with no enrollment is the student's whose enrollment links that lead, `EN["lead"]`
  "קישור לליד", or who is its lead's person, `LD["person"]`, when exactly one student is, `_lead_payer`; else it is said on
  the cohort's line, `unlinked`, and in no balance), and each balance in one part by the voucher status' INDEX (`PARTS`: "אושר - ממתין לתשלום" first, then 0, 8/9,
  17, a 4 with a balance left, and "שובר ללא סיווג"); 2/3 waived, 6/7/10 out: listed with why (the enrollment's Status said
  "סטטוס ההרשמה" in a Hebrew line, its label as monday has it, QA 26.11), in no balance, and what they paid is
  in "שולם בפועל", everything that came in (Chava's "כמה כבר התקבל בסך הכול"), and is their expected; the line's "שולם
  בפועל" holds `unlinked` and `shared` too (QA 26.11), in no student's row and no balance. A line is its students' sums and
  that money (`_line_sums`, `checks.ties`), and ties to what the list files under its cohort, summed from the payments apart
  from the students (`filed` = paid in money; in payments the students' + `unlinked` + `shared`; one filed under none because
  its enrollments name two cohorts, under each, so a total of several may hold it twice, as the legend says). The reading reads every cohort on the track, paid for or not: one items_page with monday's status
  filter (`any_of` [3] on Registration Flow, `TRACK`, `app/monday/client.py status_rule`) in a request of its own right
  after the columns check, and a refresh's right after its windows (`filtered_ids`: one request more, a quiet refresh four,
  and one per page of 500 after the first) - never an alias of them: monday refuses a request whole when one field is bad
  (the review of D4) - and they join the payments' cohorts. A track that cannot be read (refused, another shape, no board,
  the request failed) never fails a reading or a refresh: step 5 is skipped and `cohorts_read` says why (`COHORTS_UNREAD`),
  which the view shows in place of its money (`state` "unread", `UNREAD_SAID`) and /health as `desk.last_reading.cohorts`;
  a step 5 that fails is said the same way (`students_failed`), the reading kept as it was before it. An exception in the
  module stays in its part (`state` "error", `CRASHED_SAID`, logged by class: view.py `_cohorts_of`), never `view_error`.
  The enrollments of those with a price through `board_relation_mm1hetrb` (step 5, `roster_ids`); a refresh reads
  those cohorts again every time (`BODY_SCHEMA` 4). Its totals and its Excel
  file are the list `b2c_cohorts` of `/api/desk/totals` and the export link (`app/desk/cohorts_export.py`: since 24.12 it
  opens on "סטודנטים", a row per student and cohort with "צפי תשלום" (Chava's "שווי העסקה"), "שולם בפועל", "יתרה לגבייה", the
  two statuses and a note, summing to their cohort's line, no column per part - the voucher status is the part - and lines
  under it saying whom it does not hold; then a line per cohort, whose totals are the page's and "פרטים"'s, and the cohorts
  without a price; Chava had not found the students as its third sheet). The page:
  "רשימה | לפי מחזור" in the students' list head (frontend/finance.js, its block "D4"): the figures, the table and the file
  in one order (`COLUMNS`, QA 26.11): "צפי תשלום", "שולם בפועל", "יתרה לגבייה", then the parts, "אושר - ממתין לתשלום" the
  first of them and the one tinted; a cohort row opening to its students (a search that finds a student opens its cohort
  and marks her row, for that search only: `cohortOpen`, QA 26.11), the price and the count under the cohort's name
  and agorot only where an amount has them, the figures above the table as the table writes them (the table fits 1280 and
  1400), the cohorts without a price under it ("אין מחזורים ללא חישוב" when none, QA 26.11), "מחזורי שוברים בלבד" above its
  figures and why its paid is less than the list's "התקבלו" (`TRACK_ONLY`, `FIGS_NOTE`), its legend part the server's; the
  choice of the view only in the page's memory, set by her click alone (an answer without the part draws the list and
  makes the choice the list's, QA 26.11);
  its clicks on
  `document`, inside the desk only. Tests: `tests/test_desk_cohorts.py`, `tests/test_desk_cohorts_page.py` (node, Playwright).
- **The invoices by month (30.11; Chava and Pini: "כמה חשבוניות הוצאנו ללקוחות בי טו בי לפי חודש"), read only:**
  `app/desk/invoices.py`, computed in `books.compute` on the same copy and the same card sides as the lists, laid by `merge`
  on `b2b.books.invoices` (B2B Charge's members) and, for the cards whose side is not clear, on `books_unclear.invoices`
  (a member of both boards only). An invoice issued: status 1, type 1 or 2, not below zero, on a company's card (an
  Account's "מפתח חשבשבת"), by the month of its `value_date`, before VAT; credits (type 3, or 1/2 below zero) apart as
  their size; the vouchers' card (while no Account owns it) and the unclear apart; a document with no total counted and never summed, one with no
  date or dated after the month (`undated`, `later`) counted in its own part's totals, each said - nothing lost silently.
  A month's sum always ties to its lines (an invoice by its size; its kind by FR-4 as `place_of` reads it). Twelve months,
  the reading's own first. An exception there is `{"error"}` and never takes the part down. The page (finance.js, its
  block "חשבוניות לפי חודש"): the figure "חשבוניות שהופקו החודש" beside "יתרה פתוחה", as the table writes it (not for a
  part held from the month before; the books' time beside it when not fresh), and a third view of the companies' list,
  its months opening to their documents (their focus kept, `KEEP`); a search opens and marks what it found, never
  changes a number. No schema change. Tests: `tests/test_desk_invoices.py`, `tests/test_desk_invoices_page.py` (node,
  Playwright), and the hostile review's `tests/test_review_invoices_by_month.py` (30.11, five findings, all fixed).
  **The students' too** (30.11, Chava: "תוכל לעשות אותו דבר בי טו סי?"): the same rules on the students' cards (the desk's
  side), every sum on both bases (`total_excl`, `total_incl`, ...) and each tab reads its own (`BASIS`: the companies' before
  VAT, the students' with it, as each tab's figures), laid on `b2c.books.invoices` (Student Charge's members); the page's
  block serves both tabs (`INV_TAB`: its open months, `data-b2month` / `data-scmonth`), the figure beside the period's money
  (the desk's own month whatever period is chosen), the view the third of "רשימה | לפי מחזור".
- **The companies' months in two sides (02.12; Nadav: "'חשבוניות לפי חודש' נבנית רק מחשבשבת - זה לא נשמע משהו נכון"; ADR-0197
  in the docs repo, which replaces ADR-0196 §1 for the companies' tab), read only:** `app/desk/b2b_books.py`, its docstring
  the rules. (1) An Account's cards are its key's and, by evidence (ADR-0086 §1), those its own live charges cite at their
  amount before or with VAT, a tax invoice among the cited documents - never any Account's key on the whole board
  (`all_keys`: the reading holds only the charges' Accounts), never a card a Student Charge row cites, never one another
  Account's charges cite or may cite; a card found so is shown by its Account's name (`named_by_account`), and nothing is
  written to the Account (ADR-0086 §2). `keys_with` lays them over the keys in `books.compute`, so every side the desk judges
  sees them (a company's card of invoice-receipts is no longer a student's); FR-C2 and A1 still read the copy as it is. (2) FR-D2: a billed
  charge with an empty "אסמכתת חשבונית" is proposed the one counting invoice of its cards no row of either board cites,
  within 1 ₪ before VAT, within `WINDOW_DAYS` (45) of its demand day or in its "B2B2C Month", its cohort codes (A and three
  digits, found in SQL by `CODES_SQL` in the desk's snapshot: no text leaves the database) never another charge's, held by
  one charge only - a billed one first, and never a number D4 proposes to a student (`collisions`: dropped from both); a
  charge not billed yet is offered what is left, in its "סימון חויב" box (`bill_offer`: as typed, but only into an empty
  cell, held to the reading on the screen, and checked right before the write against the board's other rows -
  `offerWritten`, `recheckAct`, `offerCited`). Written by the person: the action `b2b_ref_fill` (D4's batch of one row, its box drawn in the companies'
  tab, `batchTab`), "זו לא החשבונית" (`books_b2b_ref_fill`, dismissals' `B2B_FILL_KINDS`). (2b) FR-D4 (03.12; the email to
  Chava that day: "בקרוב "פיננסים" יציע אותו לבד"): a billed charge with an empty "מועד דרישת תשלום" is proposed its
  invoice's day, never after today (`date_fills`) - with FR-D2's number the document's day, in the same proposal (its
  evidence its number alone, so one hidden before stays hidden); else, alone (`books_b2b_date_fill`, "זה לא התאריך"), when
  the charges citing its numbers are one Account's, typed, every number a document that counts on its cards and the
  group billing their total before VAT within 1 ₪ each (`invoices_cited`), the earliest day. `b2b_ref_fill` writes it into
  `date_mm4a6y8y` only when empty (on `desk_writes` already, by "billed"); the batch reads that column too, so a charge
  whose demand day or cited invoice moved since is skipped. Laid only while the row still reads so (`still_proposed`).
  (3) `months`: per month what monday
  billed (a charge in its cited invoice's month, else its demand day's, else its "B2B2C Month", else `no_month`), the books'
  invoices standing, the pairs a credit cancelled whole (apart), the credits, and every gap in a closed word (`GAPS`, the
  legend's `_GAPS_SAID` in view.py; a number just past its series' end is no gap; a document of `OUTLIER` or more is said).
  `invoices_out` lays them as `sides`, only from a part of the reading shown (`laid`; else `sides_pending`); `shown_gaps`
  says a proposal only while it is laid; a charge not billed whose cell cites a standing invoice is `ref_not_billed`; a
  document the desk does not count as a company's is said by its number alone. The hostile review of 02.12 (18 findings,
  each with its test): `tests/test_desk_b2b_books.py` and `_page.py`, the tests named `test_review_*`. "סימון חויב" is offered from every
  state in `BILLABLE` with an amount (`bill_blocked` says why not), its demand day today when empty or after today
  (`or_after_today`). A charge's details: each action with a box is a card, the books' proposal a box of its own (`fillBox`).
  **Less text (Nadav 02.12: "יש המון טקסט"; no explanation open all the time):** a month's "הפרש" is the sum of its gaps'
  shares (`said` in `months`: a gap's money on monday's side less on the books', zero within a shekel), so every shekel
  of it is in a line under it and what no gap says - rounding, a number not yet read, a charge of two months' invoices
  that balances - is in none; the totals' is the months'. Its gaps in two groups under one word each (`gap_split`,
  view.py `GAP_FILL_WORD`/`GAP_CHECK_WORD`, the page's pills "N לרישום" and "M לבדיקה"): "לרישום", a laid FR-D2 proposal
  (no gap words on its line, they are its title; "לרשום את כל ההצעות (N)" for the month, D4's batch `from` "month"
  beside that press), "לבדיקה" every other. A cancellation monday recorded too (a live credit row citing the credit that
  cancels the invoice whole, `undone`) is no `ref_cancelled`. The proposal's line and each invoice of a month name a
  company once (`sameName`). The review of 02.12 (`test_review_less_text_*`).
  Tests: `tests/test_desk_b2b_books.py`, `tests/test_desk_b2b_books_page.py`.
- **The summary tab "סיכום", the server half (02.12; Nadav: "פיני אמר בצדק שיש טאב ל-B2B ול-B2C וזה נחמד - אבל אנחנו
  צריכים גם טאב סיכומי"; backlog 0328, the docs repo's `docs/design/finance-desk-summary-tab-spec.md` v2), read only:**
  `app/desk/summary.py`, its docstring the rules, built once per reading in `build_view` (`_summary_of`, guarded as
  `_cohorts_of`: an exception is `not_built`, state "error" with `CRASHED_SAID`, logged by class, never `view_error`) from
  the rows and parts the two tabs show (the companies' rows, `b2c_periods`, the cohorts part built once for both), on
  `view["summary"]`, to a member of both charge boards only (`visible_part`: `tabs.summary`, the part None otherwise, as
  `books_unclear`), a viewer too. Every amount before VAT: one converted with VAT is divided by `VAT_RATE` once, to the
  agora (`ex_vat`; view.py's truth rule 4, amended: the one place student and company money are added). Revenue: a charge
  billed by index with an amount, any payment status, in its demand month (else its "B2B2C Month"), and each month's
  students' "התקבלו" less "הוחזרו" converted per month, the year's months (January to the current month). The table holds
  the year before too, never before January 2026 (`table_months`, `FIRST_MONTH`), its months and its own total
  (`last_year`; `months_total` is the year's), so on 1 January the closed year stays on the tab (QA 03.12: its revenue
  could be read nowhere, and 2025 was added to it); a row before the table, after the current month or of no month is said
  apart on its own line with its count (`months_outside`), never dropped. Debts: each row's `open_money`, the companies'
  "יתרה פתוחה" itself since 07.12 - a partly paid charge's remainder before VAT (`view.remainder`: its amount less "סכום
  ששולם (כולל מע"מ)" / 1.18, to the agora, half up: B2B Charge's own formula column "יתרה לתשלום (ללא מע"מ)"
  `formula_mm9tvw3n`, Chava 07.12), or its whole amount when its paid amount is not typed (`partial_unknown`); an
  exception by the same rule, a payment label the desk does not know none (`status_unknown`). On the companies' tab the
  remainder is in "יתרה פתוחה", its aging buckets and both Excel files, and "יתרה לגבייה" says it before VAT; the
  separate columns of the partly paid in the aging file are gone (they counted it twice once it was in the buckets).
  "מתוכה בפיגור" is every open amount past its due date (`view.past_due_money`, the aging's past-due columns summed, for
  the tab, each company and each ledger), a remainder too, so it may be more than the state "בפיגור" (the unpaid alone),
  and the count beside "יתרה פתוחה" is of every charge it holds whole, in any state (`view.counted_whole`, b2b_states
  `open_whole`; the hostile review of 07.12, `test_review_0712_*`). The expected date is the row's `due`, "עבר המועד"
  any debt past it, the companies' "מתוכה בפיגור" over all of them; six boxes
  (`BUCKETS`) and every contiguous run of them, for all and for each company (`ranges`), summed here: the page picks, never
  adds. Each box carries `no_terms` ({money, count}): its debts dated by the demand day for want of terms - none, "אחר",
  a word the desk does not know, no company - so late the day after their demand while the agreement may give more (QA
  03.12: 6 of the live 10 past-due invoices). "עוד יידרש": to bill, planned, and pending with an amount, by month ("ללא
  חודש" with neither date); a charge's "קוד קורס" is never read - a charge of a voucher cohort's course is the ministry's
  money to Analiza (its share per graduate), not the students' balance, so it is to be demanded, owed and expected like
  any other (QA 03.12 dropped the exclusion of 02.12, which kept all 15 live ones out and said their money was in
  "שוברים"). "עוד צפוי להיגבות" is the debts, the to be demanded and the vouchers' advanced parts when in. A charge with no amount is in
  no sum (`no_amount`, `no_amount_billed`), and one not billed in "חריג, לבדיקה" with an amount neither
  (`exception_not_billed`, and in the legend's "מה לא נכנס"). The vouchers (rule 9, Chava 07.12: "שיהיה רק מה שזה מאושר ממתין
  לתשלום וגם מה שזה בטיפול מטה"; Nadav 09.12: "רק לסטטוסים מתקדמים"): `money` is the cohorts' parts at an advanced stage
  (`VOUCHERS_COUNTED`: "אושר - ממתין לתשלום", "בטיפול מטה / ממתין לתקציב"; the build of 07.12 counted "הוגש – ממתין להחלטה"
  too), converted, only when the part is `ok`; every other part with money ("הוגש – ממתין להחלטה", "טרם הוגש", a settled
  one with a balance, no status) is `apart`, each with its money, said under the
  expected ("שוברים שלא נכללו") and in no sum; the small card shows the whole `balance` and its approved part. Each listed company (a revenue row in the table's months, a
  debt, or something to be demanded) carries the same figures (its months, `last_year`, boxes, to be demanded, invoices,
  notes); a charge whose account the reading did not return is "ללא חברה" with the charges of
  none (`account_missing`: one company of the name), its line opening the one account it holds (`opens`, "" for several)
  and each invoice its own (`account`). `books.merge` lays `small.books` (the era's marks of each tab, the documents of the
  two lists with no charge and apart the unclear ones, only from a current part, else said in words true of the card -
  `BOOKS_HELD_SAID` through `books.said(held=)` - never 0) and `small.amount_with_vat` (from the months in two sides laid
  on this reading) by `summary.with_books`, never changing the cached view. And the invoices issued by month (rule 13,
  07.12, Chava for Pini: "כל חודש כמה יצאו חשבוניות ללקוחות עסקים וכמה לסטודנטים"): `invoices`, from the books part
  shown, held too with its time (`INV_HELD_SAID` through `books.said(held=, none=)`): per month of the table and side the
  invoices' count and their sum before VAT as the books hold it (`total_excl`, never converted), "לקוחות עסקיים" the
  companies' cards and the vouchers' card, "סטודנטים" the students' cards, from `invoices.by_month`'s `series` (the same
  pass and the same placement, `_placed`, as the tabs' months, over the table's months, which reach past their twelve);
  each year's total, None with a month the part does not hold; what no cell holds said under the table (`apart`,
  `INV_APART`: the credits of each side, the unclear cards, no total, no date, after the month); `none`/`error` say why,
  `off` is None. A document of a million ₪ or more before VAT, either sign (`cards.OUTLIER`, `outlier`; backlog 0351,
  16.12: an invoice typed a thousand times over made its month's cell many times the month's real invoices, and the
  credit undoing it names another invoice, so nothing pairs them) is in no cell and no other line: `series` holds it in
  `outliers`, and each side's invoices and credits of that size in a month of the table are a line of their own, one per
  side, kind and month with its sum (`INV_OUTLIER_FIELDS`, `INV_BIG`; the hostile review of 16.12: a line of two months
  summed both); one with no date or after the current month is counted in those lines, as any document, never summed. The
  cells and `outliers` together are every document, as the month's revenue report counts them, and the books' revenue card
  (rule 17) counts them all and says how many and their net under it (`big`, `BYR_BIG`; the review of 16.12: an invoice and
  its credit in two months moved a cut's card by their size, unsaid). The tabs' months keep them (the companies' months in
  two sides say one as the gap `outlier`). Counts and sums only: no document leaves in it. Its own legend and words (`summary_legend`,
  `summary_words`: every label a term, and the legend's own line `legend_about`). Its notes are counted (`notes`) and said
  under the figure each qualifies (`notes_said`, {revenue, debts, expected}, `NOTE_SAID`: a billed charge with no amount
  under the revenue; a partly paid one counted whole and an unknown payment label under the debts; what is not billed yet
  and in no sum under the expected), for all and for each company (QA 03.12: one grey paragraph at the tab's foot held
  them all); a number missing, a date by the demand day and a row outside the table are said by the tab elsewhere, and
  only counted. The receipts' queue counts those waiting a week or more (`receipts.late`, from `WAIT_LATE_DAYS`, held
  equal to the page's by a test) beside the oldest wait.
  Usage: `TABS` gains `summary`, the kinds `sum_company` (`pick`) and
  `sum_due` (`first`, `last`, `by`) whose values are closed lists (`CHOICES`), and words under kinds of before
  (`SUMMARY_WORDS`), each sent by the page half (below). No schema change, no read of its
  own, no /health field. Tests: `tests/test_desk_summary.py` (every tie to the tabs, the boxes, the ranges, the months and
  the companies, and an oracle of the contract's definitions over random readings; the hostile review of 02.12,
  `test_review_*`: each finding with its test, two voucher parts apart, a payment after the current month; the QA of
  03.12 on the real reading, `test_qa_*`).
  **The page half** (frontend/finance.js, its block "the summary tab"; finance.css `fin-sum-*`): the third tab, drawn only
  when the server sends `tabs.summary` and the part (`tabOffered`; an answer without it draws the two tabs, and a summary
  chosen falls back as any tab does), its words the part's own (`words`) and its legend the part's (`legendHtml` draws
  `VIEW.summary.legend` unchanged, under its own line, `legend_about`). From the top: "חברה" (a select, "כל החברות" then each company by name, "ללא חברה"
  last); since 16.12 two sub-tabs under it, "חשבונאי" and "תזרים" (the bullet below says what each holds), two figures as
  cards on each (the books' revenue the second on "חשבונאי", rule 17); the boxes of "מועד העברה צפוי" (a box pressed chooses it, again every date; "ללא מועד"
  only when it holds a debt); "חובות לפי לקוח" / "כל החשבוניות הפתוחות" with the two lists of the run (the second from the
  first box on); the months - the year before's, never before 2026, and its total line, then the year's with its total at
  the foot - what falls outside the table said under it with its count (its revenue on "חשבונאי", its debts on "תזרים",
  `months_debts`); "חשבוניות שהופקו לפי חודש" (`sumIssued`, 07.12: each side's "חשבוניות" and "סכום" under its name, and
  "סה"כ"; a count is always a number, so "-" in it is a month the part does not hold; the books' time above it, red when
  held; its sentence in its place when none or failed; off the tab with a company chosen; tests/test_desk_summary_invoices.py);
  two small cards on each sub-tab (the receipts' red line: how many waited a week or more, and the oldest). Under "עוד צפוי להיגבות", the
  vouchers' parts not counted, each with its money ("שוברים שלא נכללו"), each part one piece with its money and its dot
  (`fin-sum-pair`; QA 16.12: a part ended a line and its money began the next). Each figure says its notes under it (`sumSaid`), the red past due its no-terms share beside it, "(מזה X בלי תנאי תשלום)"
  (`sumLateFig`, as the companies' tab says its "בפיגור"), and each box its count; nothing at the foot. An invoice under
  its company says its terms as "כל החשבוניות הפתוחות" does (`sumInvTerms`) and its own past due in its column (it sums
  down); the debts' total is bold; a company's name is in the row's ink, the link colour when pointed at (`a.fin-name`'s
  rule); only a chosen thing has the focus-coloured edge, so the revenue card stands out by size alone (QA 03.12). **It
  picks, never adds money**: every total, a filtered one too, is the
  part's (`sumRun`: `ranges[company or "*"]["<first>:<last>"]`, every date "late:no_date"; past due in a run is the box
  "כבר עבר" when the run holds it). `test_review_every_total_on_the_tab_is_picked_from_the_part_never_added_in_the_page`
  (tests/test_desk_summary_page.py) proves it: every total of the part a sentinel no sum of its parts makes, each drawn
  where its total belongs, for every company, run and view (the review of 02.12: the fixture's part ties, so a page that
  added drew the same strings); the books card adds two counts, never money (QA 11). A company chosen (`state.sum.company`)
  reads its own line - its figures and the notes under them, boxes, months without the students, invoices - opens by
  itself, and the students' parts, the vouchers and the small cards leave the screen; a choice a newer reading lacks falls back (`sumFix`,
  as `scPeriod`). A name typed into a closed list ("חברה", the two of "מועד העברה צפוי") is applied when the typing stops
  (`SUM_TYPE_MS`, the browser's own second), on Enter, on leaving the list, or before any drawing (`sumTake`), once with its
  one usage event; a mouse's choice at once (the review of 02.12: a drawing between letters began the type-ahead again). A
  company's line opens to its invoices in the run (`data-sum-row`, the chevron of QA 6); its name or an invoice
  (`data-sum-co`, `data-sum-inv`) opens it in the companies' tab (`openCompany(aid, "summary")`, an invoice's charge details
  open and brought into view, `rowInView`; "ללא חברה" of several accounts opens none, each invoice its own, `sumOpens`),
  the summary's search held aside on the way (`back.query`, `setQuery`: kept, it drew every charge it finds instead of the
  company's ledger) and given back, with its way back "חזרה לסיכום" (`state.b2.back.tab`, `backWord`; `leaveCompany`
  restores the tab and the height) only while the summary is offered (`tabOffered`; else "כל החברות", the companies' list
  at its top), forgotten when the companies' tab is left by the tab bar. Any change of tab - the tab bar, a trip from the
  summary, its way back, a small card - closes an open "לא פער" confirmation as its "ביטול" would (`leaveTab`). A small card opens its list (`sumGo`: "לפי מחזור",
  "החזר לביצוע", "שולם, קבלה לטיפול", each tab's "לטיפול"). A search marks a company by its name and an invoice by its
  number or amount, opens its company (closed under that search only, `SUM_SHUT`) and changes no number; `searchCounts`
  counts the invoices it finds. Usage: `use()` sends `st` the sub-tab on the tab (`accounting`, `cash`: usage.py
  `SUMMARY_SUBS`, 16.12); `sum_company` (`pick`), `sum_due` (`first`,
  `last`, `by`, written as literal chains for the static check: `sumDueUsed`), `view` (`by_customer`, `all_invoices`), `row`
  (`sum_customer`), `customer` (`summary`, `summary_invoice`), sent on the summary's own tab; `PAGE_OWES` is empty again.
  New controls join onClick, onKey, onChange, KEEP and listKey (each table its own scroll key). The page view of the tests is
  the server's (`tests/desk_page_view.py` `summary_view`, a synthetic reading with every box filled). Tests:
  `tests/test_desk_summary_page.py` (node: every run for every company and all, the figures, the months, the small numbers,
  the way back, the search, the labels against `sm.legend_terms`, escaping, usage through `clean_batch`; Playwright at 1280
  and 1400: everything fits, click and Enter, the way back to the height left, a name typed into "חברה"; the review of
  02.12, `test_review_*`; the QA of 03.12, `test_qa_*`, the computed styles in Chromium too).
- **The month's revenue report (08.12; Chava's email "סיווג הכנסות במנדיי 11.26"; the docs repo's summary-tab spec §12.4,
  slice 1), read only, on `main` since 09.12, when Pini set its priority (Nadav 08.12 held it on a branch until
  then):** `app/desk/revenue.py`, its docstring the rules. From the books copy the desk already holds
  (`books.compute`: the documents `invoices._placed` places, so its months are the summary's "חשבוניות שהופקו לפי חודש",
  a test holds them equal), never from monday's money; no schema change. Per month of the summary's table: the split by
  customer type before VAT with each share ("לא ברור" a side of its own, never swallowed), the students' lines with VAT
  (invoice-receipts, tax invoices, credits and the net, a count and a sum each, and the credits' share), the business
  customers before VAT, one line each with its share, and the month's documents, each credit marked by evidence only
  (`credit_marks`: "החזר כספי", "החזר כספי, טרם הועבר", "ביטול חשבונית", or "לא זוהה" with why), never by what is missing
  (the hostile review of 08.12, six findings, each a `test_review_*`): a cancellation by the invoice a credit names needs
  a charge row marking that invoice "לא שולם" and none saying otherwise, and no other credit naming it; a reissue is found
  by the card's key, never a name (a student's masked card is never tried); a row the desk flags as contradicting itself
  decides nothing; a number two documents carry, nothing (FR-3). A year of documents adds about 0.7 MB to the answer
  before gzip (measured 08.12, about 30 KB after). The profit and loss by account is slice 2, from the ledger (ADR-0206,
  "The ledger's revenue accounts" above), laid on the same part as `pl`. `merge` lays it through `lay_summary` and `sm.with_books` (summary.py rule 16) as `summary.month_report` -
  **never `revenue`, the year's figure** (a test holds it) - held and said as the invoices are (`REV_HELD_SAID`,
  `REV_NONE_SAID`), to a member of both charge boards only, and never in a month cut (rule 15's answer: a year of documents
  in each cut's answer otherwise). The page (finance.js `sumRevenue`): under "חשבוניות שהופקו לפי חודש", always the whole
  part's (`sumRevPart`), its month its own whatever months are cut, chosen by default the one before the desk's
  (`default_month`), its tables as the part writes them (it picks, never adds), the documents opening under them
  (`state.sum.revDocs`), none of it with a company chosen; usage kind `sum_revenue` (`period`, `open`). Its
  Excel file in Chava's layout (`app/desk/revenue_export.py`): her summary sheet, "חשבוניות מס קבלה", "חשבוניות מס" and
  "זיכויים" with her six columns first, then "פרטים"; the export link's tab `summary_revenue` (`BOTH_BOARDS`: both boards
  asked again at the file; a month of the report and nothing else, `_bad_filter`; never in the totals or export.json). Its
  acceptance (the spec §12.6: her November reproduced, 113, 22 and 46 documents) is read in the desk. Tests: `tests/test_desk_revenue.py`,
  `tests/test_desk_revenue_page.py` (node, Playwright), `tests/test_desk_revenue_export.py`.
- **The forecast and the month cut (09.12; Nadav: "את כל הטבלה של הפיגורים לפי לקוח אפשר לשים את זה בטאב של הסיכום יחד
  עם שורה של B2C גם ואז יהיה אפשר לראות צפי הכנסות שלם של החברה" and "צריך להוסיף אפשרות לחתוך לפי חודשים (לפי תאריך שיצאה
  החשבונית)"), read only:** `app/desk/summary.py` rules 14 and 15. (1) "צפי גבייה לפי חודש": "עוד צפוי להיגבות" by company
  and column (`FORECAST`): past due in the aging bands (91+ to 1-30, the oldest first), then the rest of this month, the
  next two, later and "ללא מועד"; a charge to be demanded as if billed on time (`projected_due`: never before today, plus
  its terms, so never past due); the students' line is the vouchers counted (rule 9) by `VOUCHERS_DUE` (approved by the
  end of this month, at the head office by the end of the next), none when they are not in. Each company's cells sum to
  its `expected` and all of them to the figure (tests hold each). A company opens to its invoices and `to_be_lines`, each
  in its column, each opening its charge in the companies' tab. (2) The cut: "חודש החשבונית" and "עד" (the table's
  months) build the whole part again over those months on the server, `GET /api/desk/summary?first=&last=&taken=&books=`
  (app/desk/routes.py: both charge boards' gate, 400 `bad_filter`, `other_reading` when the reading or the books' key is
  not the server's, a crash `not_built`): a charge is in by its rule-2 month (one of no month in no cut), the students'
  money in by "תאריך תקבול" and their refunds by "תאריך החזר" (said under the revenue), the vouchers and the small cards out. The page (finance.js
  `sumForecast`, `sumCut`) asks it once per [months, reading, books key] (`SUM_CUT`), says it while on its way and when it
  failed ("לנסות שוב"), reloads the desk once per cut on `other_reading` (`SUM_CUT_AGAIN`), and on a refresh keeps the last
  cut of the same months until its own lands (`SUM_CUT_LAST`); the lists at the top are the whole part's, so a company or
  a run of boxes stays chosen, and a company a cut holds nothing of is said, its search finding none. Usage: `sum_cut`
  (`months`, `ago`), `row` `sum_forecast`. No schema change. The hostile review of 09.12 (five findings, each with its
  `test_review_*`): the forecast drawn to the agora (`money2`), so every line and column adds up on the screen; a company
  listed by its columns, not its total (one netting to zero is in the total line); a cut lays no count of the whole desk
  (`amount_with_vat`); a year's line in a cut says "בחודשים שנבחרו" (`year_total_label`); a cut asked on its tab only,
  the cuts of one reading held (`SUM_CUT_READING`), and never a reload toward a reading older than the one shown. Tests:
  `tests/test_desk_summary_forecast.py`, `tests/test_desk_summary_forecast_page.py` (node, Playwright).
- **The books' revenue at the head of the summary (15.12; Nadav: "תוסיף בראש הלשונית את סך ההכנסות מחשבשבת ואם אפשר
  שאיפשהו יופיעו המונחים"), read only:** `app/desk/summary.py` rule 17 (`books_year`, laid by `with_books` through
  `lay_summary` with its own `year_said`). "הכנסות <year> לפי חשבשבת": the month's revenue report's months summed (each
  month's `total_excl`, every side, "לא ברור" its own line), over the year's months or a cut's, the current month's beside
  it: each month's "סה"כ" in the report summed. It is not the sum of "חשבוניות שהופקו לפי חודש", whose table leaves the
  credits and the unclear cards out, and its legend says so. Beside its time, the part's reasons and `BYR_HELD_SAID` only
  beside a held total; a report lacking one of the months (a part computed before the current month began) gives no
  total (`BYR_MONTHS_SAID`), never a part of the year; none, error and not computed say why ("שאר המסך מעודכן" only
  beside a current part); `off` is None. The marks' window note (books `NOTES`) is said under none of the summary's sums
  from the books (`sums_reasons` in `lay_summary`: they count the students' documents of any year), only beside the
  small card of the marks. Not per company (the
  books know an Account's name, not monday's account): the page drops the card when a company is chosen. Its notes: the
  documents with no total before VAT (counted, not summed) and those the books answered "not found" (kept). The four ways
  of counting are legend terms (`BASES`: "לפי מועד דרישת תשלום", "תקבולים", "חשבונאי", "תזרים", the last saying the tab
  shows none), and each revenue card says its basis in a line (`revenue_basis`, `revenue_basis_company`,
  `revenue_books_basis`). The page (finance.js `sumBooksFig`, `sumBasis`): the second of four cards (`fin-sum-four`, two
  by two under 1100 px), its time red when held; each line rounded to the shekel, as the legend says. No schema change. Tests:
  `tests/test_desk_summary_books_revenue.py`, the hostile review of 15.12 each finding a `test_review_*`.
- **The summary's two sub-tabs and the billing forecast (16.12; Pini, through Nadav: "כרגע העמוד סיכום מבלבל תזרים וסיכום
  חשבונאי"; Nadav: "להפריד מה שיש לשני תת טאבים, אחד זה חשבונאי אחד תזרים ... לא לכתוב מאנדיי או חשבשבת - זה לא רק או
  רק. הדבר היחידי זה להוסיף בחשבונאי צפי לחודש של מה שאין לו עדיין סכומים כמה כאלה יהיו ללקוח"), read only:** the page
  draws the summary in two sub-tabs (finance.js `SUM_SUBS`, `sumSubs`: a tab list, `state.sum.sub`, an unknown one the first;
  the panel a tabpanel named by its sub-tab), "חשבונאי" first: its two figures ("הכנסות <year>", "הכנסות <year> לפי חשבשבת"), "הכנסות
  לפי חודש", "צפי חיובים לפי חודש" (under it since 17.12, Nadav), "חשבוניות שהופקו לפי חודש", the month's revenue report, and the small cards "שולם,
  קבלה לטיפול" and "פערים מול חשבשבת"; "תזרים": "חובות לקוחות" and "עוד צפוי להיגבות", "צפי גבייה לפי חודש", the boxes,
  the two lists of debts, "חובות לפי חודש" (the months' open and past due, `months_debts`), and the cards "שוברים פתוחים"
  and "החזר לביצוע". "חברה" and the month cut stand above both. Nothing is computed for one sub-tab alone: the split is
  the page's, and its words name neither monday nor the books (`SUBS` in summary.py, each sub-tab a legend term: each holds
  both; `revenue_books_basis` is "לפי תאריך המסמך." so "חשבונאי" names one thing). **The billing forecast** (summary.py
  rule 18, `BILL_COLUMNS`, `bill`, its legend term `BILL_WORD`): the charges not billed yet, per company by their month
  (rule 2) against the current one - "מחודשים שעברו" (red), the current month, the next two, "מאוחר יותר", "ללא חודש" - each
  cell the money of what is to be demanded (rule 8) and under it how many charges not billed yet have no amount ("N ללא
  סכום": counted, never summed, the note `no_amount`); each company's cells sum to its "עוד יידרש", the companies' to the
  part's (`to_be_months` is gone: this table replaces it). A company opens (`data-sum-bill`, `state.sum.bopen`, usage
  `row` `sum_billing`) to its charges, each named as the companies' tab names it (`label`), its "מצב חיוב" read by its index
  (`bill_chip`; an empty one "ללא מצב חיוב", `BILL_NO_STATE_WORD`, the companies' tab's "ממתין לנתונים": the desk check
  of 16.12 read a line with no word beside it as a state missed), its month and demand day, its amount in its column alone ("ללא סכום" when none), and opens in the
  companies' tab as an invoice does. What no cell holds (an exception not billed with an amount) is said under the table
  (`bill.said`). A search on "חשבונאי" marks the companies it finds by name, and the table's head says how many, how many
  invoices it finds in "תזרים" and a button to it (`.fin-sum-billfound`; the review of 16.12: the tab opens on "חשבונאי",
  and a search for an invoice there said nothing), which brings the first invoice it marks into view, in whichever list
  "תזרים" shows (`data-sum-go`, `foundInView`; the desk check of 16.12: the screen stayed on the table above it); `searchCounts` counts the companies on "חשבונאי", the invoices on
  "תזרים". The hostile review of 16.12 (one bug, three misleading, nine nits; the fixes each a `test_review_1612_*` in
  tests/test_desk_summary.py and tests/test_desk_summary_page.py, the rest left as drawn). No schema change, no read of its
  own, no /health field. Tests: those two files (`test_rule_18_*`, section 14 of the page's: the tab list, each sub-tab's
  parts, the table, its lines, its search, Playwright at 1280 and 1400).
- **The phone, and whom the desk opens on the summary (16.12; Nadav: "פיני פותח את זה בטלפון ... בוא נעשה שזה יהיה גם שמיש
  לטלפון. וגם ... שהוא יפתח את הפיננסים זה ייפתח בסיכום אוטומטית"):** `STARTS_ON_SUMMARY` in `app/desk/routes.py` (monday
  user ids, fixed in code) answers `user.start` "summary", and the page (`startTab`) opens on "סיכום" from either board
  when it is offered to them, on its first drawing only (a tab chosen stays chosen); anyone else, the board's own tab.
  Under 560px (finance.css, "the phone"): the desk's margins 8px a side, denser tables, the summary's sub-tabs halves of
  one line and each list its own. A table wider than its frame (`fin-tw-x`) scrolls sideways; in the summary's tables
  under its row's name - the name, after its chevron, sticky at the frame's side, opaque at the lowest weight (`:where`,
  so a row's own tint wins), a hairline at its edge, a second header row never - and the frame fades at the side with more
  columns until the last is in view (`edgeFrame`, `fin-tw-more`; the summary's frames only: a mask clips the floating
  boxes, `fin-pop`, inside the tabs' lists). The desk is drawn while hidden, so a ResizeObserver refits the frames when its
  box takes its width. In the two lists of debts the terms leave their column for a line under the name
  (`sumTermsUnder`, `k-sum-terms-under`: drawn always, shown on a phone only; Nadav's screen of 17.12 had "חוב פתוח" cut at
  the frame's edge behind them). Tests: sections 16 and 17 of `tests/test_desk_summary_page.py` (node; Playwright at 360,
  390 and 430 as a phone, `qa_visit(phone=True)`: touch, scrollbars over the page; `cells` reads a wide screen's words).
- **"לא פער" (R5, 26.11; the spec §6.1 item 4), the one thing the desk keeps of an alert:** `alert_dismissals`
  (migrations/008, **a schema change: it ships in the order below**) through `app/desk/dismissals_store.py`. One live
  dismissal per (company, kind, subject), held by a partial unique index (two presses at once are one, the other
  `already_hidden`); nothing deleted or edited: an undo sets `undone_at`/`undone_by`, by any member the routes' gate
  admits - not only its dismisser (Nadav 29.11: "תפתח את זה לכל מי שיש הרשאה שם"), `undone_by` saying who, which may differ
  from `user_id` (migration 008 ties them by no CHECK) - and an alert that came back and is dismissed again closes the old row with
  `replaced_by` naming the new, in one transaction. `kind` is checked by its shape only (the closed list is `KINDS` in
  `app/desk/dismissals.py`), so a kind added later drops no constraint in a publish. A user id and digits only: never a
  name, an amount or a card key. Errors by kind (`STORE_KINDS`), never the text. Tests: `tests/test_desk_dismissals_store.py`
  (the store and the tests' double, `tests/dismissal_fixtures.py`, held to one contract; the table's own checks).
  What may be dismissed (`KINDS`): the three marks (subject: the item id), a document of each list (`books_doc_students`,
  `books_doc_companies`, `books_doc_unclear`; subject: its number as A1 reads one) and D4's two proposals (pressed "לא
  להציע"). Each kind's boards (`BOARDS`: Student Charge, B2B Charge, both for the unclear). **The evidence** is a sha256 over
  a fixed list per kind (`EVIDENCE`; why each field is in, and what is left out, in the module's docstring), computed by
  the server in `compute` and carried on each alert; never a word, a name or a card key. A number two documents of one
  list carry (FR-3) names neither: neither carries evidence, so neither is pressed, hidden or "חזר". `DeskBooks` reads the live
  dismissals with the copy's run (once per computation, at most every RUN_CHECK_S: another instance's press shows within
  that; the totals and both Excel files too, through `current(cfg)`, the review of 26.11) and shows its last whole computation by them (`hide`): out of the marks, the lists, the row and "לטיפול" and its
  counts; under `hidden` of its tab's books part (or `books_unclear`) with who and when, a proposal only where proposals are
  laid; `hidden_counts` and `returned_counts` by kind. An alert whose live dismissal holds other evidence is shown with
  `returned` ("חזר"); one whose alert is gone hides nothing and stays live. When only the dismissals changed nothing is
  computed again (`_reshown`, a new key); a read that fails keeps the ones held, said in `/health` `desk.books.dismissals`.
  **The routes** `POST /api/alerts/not-a-gap` and `POST /api/alerts/not-a-gap/undo` (app/desk/routes.py): the whole gate,
  then a member of each of the kind's boards (403 `not_a_board_member`, by the kind alone, before anything is looked up)
  and never a viewer (403 `view_only`); a press is against the part shown now, in DeskBooks' one lock (`dismiss`: 409
  `other_reading` for another reading or part, `not_shown`, `already_hidden`, `evidence_changed` for a hash that is not
  the server's - the page's is compared, never kept); an undo only of one the part holds hidden, by anyone the same gate
  as a press admits (Nadav 29.11; no `not_yours` any more); 503 `dismissals_unavailable` without a database or the table, `busy` past WAIT_S. Both answer the desk as
  it is after the press (`dismissed` / `undone`). They write the service's own database only: nothing to monday or the
  books. Tests: `tests/test_desk_dismissals.py` (each kind hidden and back by each of its fields and by nothing else; the
  routes, membership per kind, a forged hash, undo by another, on Postgres too).
  **The page** (finance.js, its block "R5"): "לא פער" beside each mark's sentence in a row's details and on each document
  of the three lists (a column with no heading), "זו לא החשבונית" beside each proposal ("זה לא התאריך" for D4's date
  alone; Nadav 02.12: "'לא להציע' זה מאוד מוזר ולא יגיד לחווה כלום", view.py `NAG_FILL_WORD`, `NAG_DATE_WORD`) (its sentence in the details, its line in
  the list); none for a viewer (`user.view_only`); each press's title is its confirmation's own sentence (`NAG_SAID`, the UX
  review of 26.11). One press opens a confirmation floating beside it (`nagBox`, `fin-pop`,
  placed by `placePop` as every box: below a table header stuck at the top, and beside its own remembered spot, `POP_AT`
  owned by `NAG`, once its press left the page; one floating box at a time; another tab closes it as "ביטול" would, unless it is being saved: the UX review of 26.11)
  that says what it does and what brings it
  back, a mark in its whole words (`long`: the chip on the row is short since the QA of 26.11, D), as the list of what is
  hidden says it too; "הסתרה" sends the
  alert, the server's evidence, `taken_at` and `books.key`, and draws the desk the server answers (every count the
  server's); a refusal is said in the box, and one the screen is behind on (`NAG_RELOAD`) asks the desk again. A newer
  reading closes an open confirmation whose alert changed (`recheckNag`). "הוסתרו כלא פער (N)" opens what is hidden where
  it was hidden - the marks right under the "לטיפול" rows (key "marks", QA 29.11), the documents and proposals under their
  tables - what, "על ידך" or the monday user id (the page holds no other person's name), when - and "החזרה" on each, for
  anyone who may press (Nadav 29.11). "חזר" beside an alert that came back. Its words are the legend's (view.py `NAG_WORD` and the rest). Usage:
  `not_a_gap` (`alert`, `phase`, `code`, `from`), `not_a_gap_undo`, `not_a_gap_list` (`open`, `list`). Tests:
  `tests/test_desk_dismissals_page.py` (node, Playwright).
- **The students' Excel file with the ID number (D4, 26.11; the owner's go that day):** the server never reads one, so this
  file is written in the person's browser. `POST /api/desk/export.json` (the sessionToken, then Student Charge's members, then
  the link's own body and `_bad_filter`; the students' list only, `unknown_tab` otherwise) answers `export.py` `b2c_table`:
  `b2c_book` of the very rows `/api/desk/export.xlsx` gives for the same filter (`_export_parts`, `_b2c_about`: one reading,
  view, books' part, `about` and name for both), its columns with an empty "ת.ז" right after "סטודנט/ית" (analiza-metrics'
  place, `b2c_columns`; `id_column`), "פרטים"'s line `ID_NUMBERS_IN_FILE`, and each row's item id and `lead_ids` in monday's
  order (`keys`); money as strings, never floats. Since D4 every file is one description (`book`: its sheets, columns, cells
  and "פרטים" as data) written by `write` (openpyxl), byte for byte the file it was (checked against 33bd24a's module, every
  part but docProps, for the students', companies', aging and cohorts' files; and again when merged with the QA of 26.11 and
  R5, every file the export link builds, the books' sheets with it, against the same files before the merge). **The companies'
  files say what is owed, charge by charge (24.12; Nadav: "עוד את פירוט שחסרה באקסלים?"):** "לפי לקוח" opens on "חשבוניות
  פתוחות" (`customers_book`: a row per charge with open money of the companies shown, view.py `open_charges`, in their
  order, the earliest due first, its aging band beside it; each company's rows sum to its line, in all and band by band),
  then the companies as the page draws them; the cohorts' file is ordered by the same `opening_on_detail`. The companies'
  list has "יתרה פתוחה (ללא מע"מ)" on every charge ("יתרה לגבייה" is a partly paid one's alone), its total the list's
  `open_money`, and the five fields of a charge's details it lacked: "סוג רכיב", "B2B2C Month", and the deal's "סטטוס
  העסקה", "שווי עסקה" (it repeats on each of the deal's charges, so an "amount": never totalled) and "Account משלם". The browser writes the same description
  with `frontend/xlsx.js` (our own, about 260 lines and 16 KB, no library, no network; served as `/desk/xlsx.js` before
  finance.js): a stored zip (method 0) with each part's CRC-32, inline strings as openpyxl 3.1 writes them, so a text is
  always a string (never a formula, an error or a number: "=...", "+972", "00123" stay as typed), the server's styles,
  right to left, the frozen header with its filter and the SUBTOTAL under the rows; a number or a date that is not one
  throws (`code` "file"), never an empty cell. Read back with openpyxl, its file is the server's of the same description,
  cell for cell, format for format (`tests/test_desk_xlsx.py`). The page (finance.js, its block "D4 ... with the ID
  number"): since 29.11 (Nadav: one button, "two Excel buttons is silly") the students' list's one "ייצוא לאקסל" is this
  file inside monday (`b2cExport`); outside monday (`deps.monday`) it is the server's file without the number, its title
  saying so; not "לפי מחזור", not the companies; disabled by the list's own rules; one press asks the table with the list's own filter
  (`exportBody`, shared with `exportList`), reads the leads' numbers as the person through the one door (`readCells` with
  monday's limit, `READ_CELLS_N`: `items(ids:)` answers 25 without one; each lead once, `ID_PAGE` 100 a request, one request
  at a time, the board and column checked each time), fills the column by analiza-metrics' `with_id_numbers` (`idOf`: the
  first of a row's leads, in monday's order, that holds one), and saves the file under the server's name (a Blob and an
  `<a download>`). A row with none is counted by why (no lead, none in its leads, its leads not answered: deleted, moved,
  or out of her sight) in the flash and right under "פרטים"'s ID line (`idLines`). Any refusal, timeout or rate limit, of
  monday's or the server's, makes no file, never one half filled: `idsNote` under the list's head says why and offers the
  file without the number and another try. The numbers live in the function's memory until the file is made, and
  the made file's bytes in its flash while it shows (30 s, for "הורדה", QA 29.11): never sent, stored, logged, drawn or
  put in the details' store. "פרטים" counts the numbers that are not nine digits as typed (`odd`, to be checked in monday;
  a count, never a number, and nothing changed). Usage kind `export_ids` (`results`, or `code`). **Verified live (the QA of
  29.11):** the file downloads from monday's iframe (its sandbox is not documented, ui-surfaces trap 11; the list's own file
  opens a signed link in a new tab instead). Tests: `tests/test_desk_export_ids.py`,
  `tests/test_desk_export_ids_page.py` (node, and Playwright against this service's own app: the file's rows are the
  screen's, every request of the page scanned for every number).
- Deploy: Replit Autoscale. The build ships GitHub `main` (`scripts/build.sh` runs `scripts/deploy_source.py`,
  a byte-identical copy of the generic one: change it in every repo or none); `/health` shows `build.source`
  and `build.sha`. A code-only landing: `main`, then Republish (`/deploy` once the Repl is in its table).
- **A change that touches `migrations/` or `app/migrate.py`** ships in this order, each step said to Nadav as its
  own step, with the Shell command itself (the norm in analiza-metrics' CLAUDE.md, the same trap):
  1. Land on `main`.
  2. In the Repl's **Shell** (hand Nadav the command, never only the workflow's name, Nadav 19.11):
     `bash scripts/sync-from-github.sh && pip install -q -r requirements.txt && python3 -m app.migrate` - the
     same as the workflow Sync from GitHub. Expect `Now at: <main sha7>`, then `database: helium/...`
     (development), and last the `ok:` line.
  3. **Republish in the Replit UI**, reading the SQL it shows: only `CREATE` / `ADD`; any `DROP` is Cancel.
     A publish from the chat refuses any schema difference.
  4. `/health`: `build.sha` is main's, the new table is `"present"` in `store.tables`, and `store.missing_columns`
     is `[]` (read at most every 15 s). Read the tables, not `store.migrations`: what the publish does with the
     ledger's rows is not settled (after the first publish, 19.11, production held 001's row).
- **Replit Agent edits `.replit` and pushes it to `main`** (19.11, `c37bf9b`, on import: Python 3.12, nix 25_05).
  The Repl runs Python 3.12; CI and live-check follow it.
