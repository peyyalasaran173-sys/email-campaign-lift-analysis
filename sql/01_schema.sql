-- 01_schema.sql
-- Business question: none yet. This file defines the containers that every
-- later answer is built from.
--
-- Two tables on purpose:
--   raw_customers  the CSV exactly as delivered (all text). src/build_database.py
--                  fills it. Keeping it means any cleaning step can be audited.
--   customers      typed, constrained and cleaned (filled by 02_clean.sql).
--                  The constraints make bad data fail the build loudly instead
--                  of quietly distorting a campaign result.

CREATE TABLE raw_customers (
    customer_id     INTEGER PRIMARY KEY,  -- the source has no id: this is the CSV row order (1 = first data row)
    recency         TEXT,
    history_segment TEXT,
    history         TEXT,
    mens            TEXT,
    womens          TEXT,
    zip_code        TEXT,
    newbie          TEXT,
    channel         TEXT,
    segment         TEXT,
    visit           TEXT,
    conversion      TEXT,
    spend           TEXT
);

CREATE TABLE customers (
    customer_id     INTEGER PRIMARY KEY,
    -- Facts known BEFORE the email was sent (safe to segment on)
    recency         INTEGER NOT NULL CHECK (recency BETWEEN 1 AND 12),     -- months since last purchase
    recency_band    TEXT    NOT NULL CHECK (recency_band IN ('1-3', '4-6', '7-9', '10-12')),
    history_segment TEXT    NOT NULL,
    history         REAL    NOT NULL CHECK (history >= 0),                 -- dollars spent in the prior year
    mens            INTEGER NOT NULL CHECK (mens IN (0, 1)),
    womens          INTEGER NOT NULL CHECK (womens IN (0, 1)),
    prior_category  TEXT    NOT NULL CHECK (prior_category IN ('Mens only', 'Womens only', 'Both')),
    zip_code        TEXT    NOT NULL CHECK (zip_code IN ('Urban', 'Suburban', 'Rural')),
    newbie          INTEGER NOT NULL CHECK (newbie IN (0, 1)),
    channel         TEXT    NOT NULL CHECK (channel IN ('Phone', 'Web', 'Multichannel')),
    -- The randomised treatment
    arm             TEXT    NOT NULL CHECK (arm IN ('Mens E-Mail', 'Womens E-Mail', 'No E-Mail')),
    -- Outcomes over the two weeks AFTER the send
    visit           INTEGER NOT NULL CHECK (visit IN (0, 1)),
    conversion      INTEGER NOT NULL CHECK (conversion IN (0, 1)),
    spend           REAL    NOT NULL CHECK (spend >= 0),
    -- Logic rules: a purchase needs a visit, and money is spent only when there is a purchase.
    CHECK (conversion <= visit),
    CHECK ((conversion = 1 AND spend > 0) OR (conversion = 0 AND spend = 0))
);
