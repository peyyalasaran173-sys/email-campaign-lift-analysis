-- 09_simulated_schema.sql
-- Business question: none yet. A separate container for SIMULATED customers.
--
-- They are kept out of `customers` on purpose: every headline view (01-08) reads
-- `customers`, so real results cannot move. Same columns and same constraints as
-- `customers`, plus two that keep the sources from being mixed up.
-- src/build_database.py fills this table from data/simulated/.

CREATE TABLE customers_simulated (
    customer_id     INTEGER PRIMARY KEY CHECK (customer_id > 64000),       -- real ids are 1 to 64000
    recency         INTEGER NOT NULL CHECK (recency BETWEEN 1 AND 12),
    recency_band    TEXT    NOT NULL CHECK (recency_band IN ('1-3', '4-6', '7-9', '10-12')),
    history_segment TEXT    NOT NULL,
    history         REAL    NOT NULL CHECK (history >= 0),
    mens            INTEGER NOT NULL CHECK (mens IN (0, 1)),
    womens          INTEGER NOT NULL CHECK (womens IN (0, 1)),
    prior_category  TEXT    NOT NULL CHECK (prior_category IN ('Mens only', 'Womens only', 'Both')),
    zip_code        TEXT    NOT NULL CHECK (zip_code IN ('Urban', 'Suburban', 'Rural')),
    newbie          INTEGER NOT NULL CHECK (newbie IN (0, 1)),
    channel         TEXT    NOT NULL CHECK (channel IN ('Phone', 'Web', 'Multichannel')),
    arm             TEXT    NOT NULL CHECK (arm IN ('Mens E-Mail', 'Womens E-Mail', 'No E-Mail')),
    visit           INTEGER NOT NULL CHECK (visit IN (0, 1)),
    conversion      INTEGER NOT NULL CHECK (conversion IN (0, 1)),
    spend           REAL    NOT NULL CHECK (spend >= 0),
    data_source     TEXT    NOT NULL CHECK (data_source = 'Simulated'),
    CHECK (conversion <= visit),
    CHECK ((conversion = 1 AND spend > 0) OR (conversion = 0 AND spend = 0))
);
