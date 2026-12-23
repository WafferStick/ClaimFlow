-- schema.sql - The structure of the ClaimFlow database.
--
-- A "schema" describes which TABLES exist and which COLUMNS each table has.
-- Think of a table like a spreadsheet tab: each COLUMN is a heading
-- (e.g. "email") and each ROW is one record (e.g. one claim).
--
-- "IF NOT EXISTS" means running this file twice is harmless.
--
-- This is version 3 of the structure. database.py upgrades a database made
-- by an older ClaimFlow the first time it opens it.
--
-- PRIVATE COPIES ("sandboxes"): ClaimFlow is a public demo, so every visitor
-- gets their own copy of the data. Each claim and complaint belongs to one
-- sandbox. The sandbox called 'demo' holds the clean fictional data that
-- every visitor starts from; nobody's actions change it. A visitor's own copy
-- is made the first time they change something, and is deleted after a few
-- days without use.

-- Turn on foreign key checks (SQLite has them off by default).
PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------------------
-- Table 0: sandboxes - one row per private copy of the demo.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sandboxes (
    -- A long random id kept in the visitor's (signed) session cookie.
    id            TEXT PRIMARY KEY,
    created_at    TEXT NOT NULL,
    last_seen_at  TEXT NOT NULL   -- idle copies are deleted (see database.py)
);

-- The clean starting copy that every visitor sees until they change something.
INSERT OR IGNORE INTO sandboxes (id, created_at, last_seen_at)
VALUES ('demo', '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00');

-- ---------------------------------------------------------------------------
-- Table 1: claims - one row per submitted claim.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS claims (
    -- A number SQLite assigns automatically (1, 2, 3...). Used internally.
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,

    -- Which private copy this claim belongs to. Deleting the sandbox
    -- deletes its claims too (ON DELETE CASCADE).
    sandbox                 TEXT    NOT NULL DEFAULT 'demo'
                                    REFERENCES sandboxes (id) ON DELETE CASCADE,

    -- The public reference shown to users, e.g. CF-2026-7KQ4MX.
    -- The UNIQUE rule at the end of this table means the database itself
    -- refuses two claims with the same reference in the same copy.
    reference               TEXT    NOT NULL,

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

    -- The official report. Nearly every motor claim in Qatar needs the police
    -- or Traffic Department report (or its SMS). The number is optional
    -- because people may still be waiting for it.
    -- These three columns, and the two below, may be NULL only for claims
    -- made before ClaimFlow asked these questions; the form always fills them.
    police_reported         INTEGER CHECK (police_reported IN (0, 1)),
    police_report_reference TEXT    CHECK (length(police_report_reference) <= 30),

    -- Together these decide which insurer usually handles the claim.
    cover_type              TEXT    CHECK (cover_type IN ('comprehensive', 'third_party', 'not_sure')),
    responsibility          TEXT    CHECK (responsibility IN (
                                'other_driver', 'me', 'undecided', 'no_one_else')),

    -- Simulated workflow status. CHECK blocks any value not in this list.
    status                  TEXT    NOT NULL DEFAULT 'submitted' CHECK (status IN (
                                'submitted', 'documents_check', 'awaiting_information',
                                'inspection', 'repair_approved', 'closed', 'declined')),

    -- 1 = fictional record created by the demo seeder, 0 = submitted through the form.
    is_demo                 INTEGER NOT NULL DEFAULT 0 CHECK (is_demo IN (0, 1)),

    -- Timestamps stored as ISO-8601 text in UTC, e.g. 2026-12-13T09:30:00+00:00
    submitted_at            TEXT    NOT NULL,
    updated_at              TEXT    NOT NULL,

    UNIQUE (sandbox, reference)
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
                    'submitted', 'documents_check', 'awaiting_information',
                    'inspection', 'repair_approved', 'closed', 'declined')),
    changed_at  TEXT    NOT NULL,
    -- The message shown to the customer for this change. Required (by the
    -- Python code) when a claim is paused or declined, so they know why.
    note        TEXT
);

-- ---------------------------------------------------------------------------
-- Table 3: complaints - one row per complaint about the service.
-- A complaint is kept separate from the claim: it's about HOW the claim was
-- handled (delay, a decision, communication), not the claim itself.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS complaints (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    sandbox         TEXT    NOT NULL DEFAULT 'demo' REFERENCES sandboxes (id) ON DELETE CASCADE,
    reference       TEXT    NOT NULL,                     -- e.g. CP-2026-7KQ4MX
    -- The claim it's about, if any. Not a foreign key on purpose: the
    -- complaint must stay on record even if the demo claims are reset.
    claim_reference TEXT,
    full_name       TEXT    NOT NULL,
    email           TEXT    NOT NULL,
    category        TEXT    NOT NULL CHECK (category IN ('delay', 'decision', 'communication', 'other')),
    details         TEXT    NOT NULL CHECK (length(details) <= 1000),
    status          TEXT    NOT NULL DEFAULT 'received' CHECK (status IN ('received', 'resolved')),
    response        TEXT    CHECK (length(response) <= 1000),
    is_demo         INTEGER NOT NULL DEFAULT 0 CHECK (is_demo IN (0, 1)),
    created_at      TEXT    NOT NULL,
    updated_at      TEXT    NOT NULL,
    UNIQUE (sandbox, reference)
);

-- An INDEX makes lookups by these columns fast (like an index in a book).
CREATE INDEX IF NOT EXISTS idx_claims_status ON claims (sandbox, status);
CREATE INDEX IF NOT EXISTS idx_history_claim ON status_history (claim_id);
CREATE INDEX IF NOT EXISTS idx_complaints_status ON complaints (sandbox, status);
CREATE INDEX IF NOT EXISTS idx_sandboxes_seen ON sandboxes (last_seen_at);
