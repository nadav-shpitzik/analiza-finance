-- 009_ledger_revenue: the ledger report's revenue accounts, per account and month (ADR-0206 in the docs repo; the summary-tab
-- spec §12.4, slice 2: the month's revenue report closes to profit and loss). CREATE and ADD only.
--
-- The rows are never kept (ADR-0187 §3): a run reads each revenue code alone for each month, sums it in memory and drops the
-- rows (app/books/ledger_revenue.py). Only these, per company (the wizdb):
-- ledger_revenue_accounts: per month (by "תאריך", as B3) and account of a revenue code (LEDGER_REVENUE_CODES, an explicit
--   list): its key, its name cleaned like any text from the books (spec §3.4), its sort code, its debit and credit totals
--   and its rows. Only the company's accounts: a key the copy's cleaning would not keep whole refuses the month in the code,
--   and the CHECK below refuses one that slipped past it (the same as ledger_accounts': no mask, at most five digits).
-- ledger_revenue_months: per month, the codes read whole, the rows and accounts, and batch 9998 (the year- or quarter-end
--   transfer) apart, never in an account's sums (ADR-0187 §5).
-- ledger_revenue_runs: the run log, counts and closed words only.
-- ledger_months.excluded_codes: the revenue codes B3 left out of every line of the month, the merged line too (ADR-0206
--   §6), so no month holds a code both by account here and inside B3's merged line; ledger_months.excluded_run: the B3
--   run that wrote them, so a B3 of before 009 - which overwrites the month and keeps the column - is never believed.
-- No column holds a row's details, a reference, a counter-account or a cost code.
--
-- Re-runnable: IF NOT EXISTS, and nothing here drops or rewrites anything. The development database first, from the Shell
-- (python3 -m app.migrate), then a Republish whose SQL is read (CLAUDE.md rule 8). The deployment never runs it.

ALTER TABLE ledger_months ADD COLUMN IF NOT EXISTS excluded_codes integer[] NOT NULL DEFAULT '{}';
ALTER TABLE ledger_months ADD COLUMN IF NOT EXISTS excluded_run bigint;

CREATE TABLE IF NOT EXISTS ledger_revenue_runs (
  run_id       bigserial   PRIMARY KEY,
  company      text        NOT NULL,
  trigger      text        NOT NULL,
  started_at   timestamptz NOT NULL DEFAULT now(),
  finished_at  timestamptz,
  months       text[]      NOT NULL DEFAULT '{}',
  codes        integer[]   NOT NULL DEFAULT '{}',
  ok           boolean,
  reasons      text[]      NOT NULL DEFAULT '{}',
  note         text
);
CREATE INDEX IF NOT EXISTS ledger_revenue_runs_company ON ledger_revenue_runs (company, run_id DESC);

CREATE TABLE IF NOT EXISTS ledger_revenue_months (
  company            text        NOT NULL,
  month              date        NOT NULL CHECK (extract(day FROM month) = 1),
  codes              integer[]   NOT NULL,
  row_count          integer     NOT NULL,
  account_count      integer     NOT NULL,
  batch_9998_rows    integer     NOT NULL,
  batch_9998_debit   numeric     NOT NULL,
  batch_9998_credit  numeric     NOT NULL,
  parts              integer     NOT NULL,
  run_id             bigint      NOT NULL,
  computed_at        timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (company, month)
);

CREATE TABLE IF NOT EXISTS ledger_revenue_accounts (
  company      text     NOT NULL,
  month        date     NOT NULL CHECK (extract(day FROM month) = 1),
  sort_code    integer  NOT NULL,
  account_key  text     NOT NULL CHECK (account_key <> '' AND char_length(account_key) <= 64
                                       AND strpos(account_key, '#') = 0 AND account_key !~ '([^0-9]*[0-9]){6}'),
  name         text,
  debit        numeric  NOT NULL,
  credit       numeric  NOT NULL,
  row_count    integer  NOT NULL,
  run_id       bigint   NOT NULL,
  PRIMARY KEY (company, month, sort_code, account_key)
);
