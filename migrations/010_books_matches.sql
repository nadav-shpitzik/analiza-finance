-- 010_books_matches: the matches of the customers' cards (FR-L9 restated; ADR-0211 in the docs repo; backlog 0301 R-B).
-- CREATE only.
--
-- "התאמות לקוחות לאנליזה" (R-B) is a ledger report of the customers' cards (sort code 106) with the column "מספר התאמה -
-- ניתוח כרטיסים": rows of one account that share it are one match the books recorded. A run reads every year from 2025
-- (app/books/matches.py) and replaces the company's whole reading in one transaction (app/books/matches_store.py):
-- books_match_rows: per row, the account's key (a company's card: no mask, at most five digits - a card that may be a
--   person's is never kept, and the CHECK refuses one that slipped past the code), the day, the movement type as it came
--   (NULL - the receipts' - kept apart from '', the journal's), the reference (a document number of up to five digits; '#'
--   for a longer one, which the copy's cleaning masks too and may be an ID number: never stored), the debit, the credit and
--   the match number. Never a name, a detail or a transaction number: R-B has no name, and the rest is not read.
-- books_match_readings: per company, the reading held - the run that read it, its years and sort code, its rows, when,
--   and the references the rows of a card never kept carried (`dropped_refs`, each of up to five digits: a number on one of
--   them is on two rows, so no match judges it); never their key, day or amount.
-- books_match_runs: the run log, closed words only.
--
-- Re-runnable: IF NOT EXISTS, and nothing here drops or rewrites anything. The development database first, from the Shell
-- (python3 -m app.migrate), then a Republish whose SQL is read (CLAUDE.md rule 8). The deployment never runs it.

CREATE TABLE IF NOT EXISTS books_match_runs (
  run_id       bigserial   PRIMARY KEY,
  company      text        NOT NULL,
  trigger      text        NOT NULL,
  started_at   timestamptz NOT NULL DEFAULT now(),
  finished_at  timestamptz,
  years        integer[]   NOT NULL DEFAULT '{}',
  ok           boolean,
  reasons      text[]      NOT NULL DEFAULT '{}',
  note         text
);
CREATE INDEX IF NOT EXISTS books_match_runs_company ON books_match_runs (company, run_id DESC);

CREATE TABLE IF NOT EXISTS books_match_readings (
  company      text        PRIMARY KEY,
  run_id       bigint      NOT NULL,
  years        integer[]   NOT NULL,
  sort_code    integer     NOT NULL,
  row_count    integer     NOT NULL,
  read_at      timestamptz NOT NULL DEFAULT now(),
  dropped_refs text[]      NOT NULL DEFAULT '{}' CHECK (array_to_string(dropped_refs, ',') ~ '^(-?[0-9]{1,5}(,-?[0-9]{1,5})*)?$')
);

CREATE TABLE IF NOT EXISTS books_match_rows (
  company      text     NOT NULL,
  row_no       integer  NOT NULL,
  account_key  text     NOT NULL CHECK (account_key <> '' AND char_length(account_key) <= 64
                                       AND strpos(account_key, '#') = 0 AND account_key !~ '([^0-9]*[0-9]){6}'),
  value_date   date     NOT NULL,
  entry_type   text     CHECK (entry_type IS NULL OR (char_length(entry_type) <= 16
                                                     AND entry_type !~ '([^0-9]*[0-9]){6}')),
  reference    text     CHECK (reference IS NULL OR reference = '#' OR reference ~ '^-?[0-9]{1,5}$'),
  debit        numeric  NOT NULL,
  credit       numeric  NOT NULL,
  match_no     bigint   CHECK (match_no IS NULL OR match_no > 0),
  run_id       bigint   NOT NULL,
  PRIMARY KEY (company, row_no)
);
