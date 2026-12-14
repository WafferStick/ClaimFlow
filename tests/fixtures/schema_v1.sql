-- schema.sql - The structure of the ClaimFlow database.
--
-- A "schema" describes which TABLES exist and which COLUMNS each table has.
-- Think of a table like a spreadsheet tab: each COLUMN is a heading
-- (e.g. "email") and each ROW is one record (e.g. one claim).
--
-- "IF NOT EXISTS" means running this file twice is harmless.

-- Turn on foreign key checks (SQLite has them off by default).
PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------------------
-- Table 1: claims - one row per submitted claim.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS claims (
    -- A number SQLite assigns automatically (1, 2, 3...). Used internally.
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,

    -- The public reference shown to users, e.g. CF-2026-7KQ4MX.
    -- UNIQUE means the database itself refuses two claims with the same one.
    reference               TEXT    NOT NULL UNIQUE,

    -- Customer information (fictional in this demo).
    full_name               TEXT    NOT NULL,
    email                   TEXT    NOT NULL,
    phone                   TEXT    NOT NULL,

    -- Incident information.
    incident_date           TEXT    NOT NULL,   -- stored as YYYY-MM-DD
    incident_time           TEXT    NOT NULL,   -- stored as HH:MM (24-hour)
    incident_location       TEXT    NOT NULL,
    incident_type           TEXT    NOT NULL CHECK (incident_type IN (
                                'collision_vehicle', 'collision_object', 'parking',
                                'theft', 'vandalism', 'weather', 'glass', 'other')),
    description             TEXT    NOT NULL CHECK (length(description) <= 1000),

    -- Vehicle information.
    vehicle_make            TEXT    NOT NULL,
    vehicle_model           TEXT    NOT NULL,
    vehicle_registration    TEXT    NOT NULL,

    -- Yes/No answers. SQLite has no true/false type, so we store 1 (yes) or 0 (no).
    other_vehicle_involved  INTEGER NOT NULL CHECK (other_vehicle_involved IN (0, 1)),
    anyone_injured          INTEGER NOT NULL CHECK (anyone_injured IN (0, 1)),
    documents_available     INTEGER NOT NULL CHECK (documents_available IN (0, 1)),

    -- Simulated workflow status. CHECK blocks any value not in this list.
    status                  TEXT    NOT NULL DEFAULT 'submitted' CHECK (status IN (
                                'submitted', 'under_review', 'awaiting_information', 'completed')),

    -- 1 = fictional record created by the demo seeder, 0 = submitted through the form.
    is_demo                 INTEGER NOT NULL DEFAULT 0 CHECK (is_demo IN (0, 1)),

    -- Timestamps stored as ISO-8601 text in UTC, e.g. 2026-12-13T09:30:00+00:00
    submitted_at            TEXT    NOT NULL,
    updated_at              TEXT    NOT NULL
);

-- ---------------------------------------------------------------------------
-- Table 2: status_history - one row each time a claim's status changes.
-- This lets the tracking timeline show WHEN each step happened.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS status_history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,

    -- A FOREIGN KEY links this row to a row in the claims table.
    -- ON DELETE CASCADE: deleting a claim also deletes its history rows.
    claim_id    INTEGER NOT NULL REFERENCES claims (id) ON DELETE CASCADE,

    status      TEXT    NOT NULL CHECK (status IN (
                    'submitted', 'under_review', 'awaiting_information', 'completed')),
    changed_at  TEXT    NOT NULL,
    note        TEXT
);

-- An INDEX makes lookups by these columns fast (like an index in a book).
CREATE INDEX IF NOT EXISTS idx_claims_status ON claims (status);
CREATE INDEX IF NOT EXISTS idx_history_claim ON status_history (claim_id);
