"""
database.py - Every conversation with SQLite happens in this file.

How Flask talks to SQLite:
    1. Python's built-in `sqlite3` module opens the database FILE.
    2. We send it SQL (Structured Query Language) commands as text.
    3. SQLite returns rows, which we turn into Python dictionaries.

SECURITY: every query uses PARAMETERS (the `?` placeholders).
    BAD : f"SELECT * FROM claims WHERE reference = '{user_text}'"
    GOOD: "SELECT * FROM claims WHERE reference = ?", (user_text,)
    With `?`, SQLite treats the user's text strictly as DATA, never as part of
    the command. That prevents an attack called "SQL injection".
"""

import os
import sqlite3

from flask import current_app, g

import config
from claim_helpers import (
    IN_PROGRESS_STATUSES, STATUS_LABELS, generate_claim_reference, generate_complaint_reference,
    utc_now_iso,
)


# ---------------------------------------------------------------------------
# Opening and closing the connection
# ---------------------------------------------------------------------------
def connect(database_path):
    """Open a connection to the SQLite file at `database_path`."""
    connection = sqlite3.connect(database_path)
    # Row factory: lets us read columns by name (row["email"]) instead of by
    # position (row[3]), which is much easier to read.
    connection.row_factory = sqlite3.Row
    # SQLite needs foreign key checking switched on for every new connection.
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def escape_like(text):
    """Make %, _ and \\ match themselves inside a LIKE pattern."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def get_db():
    """Return the database connection for the CURRENT web request.

    `g` is a Flask object that lives for exactly one request. We store the
    connection on it, so every function in the same request shares one
    connection, and we never open more than we need.
    """
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE_PATH"])
    return g.db


def close_db(error=None):
    """Close the connection at the end of each request (Flask calls this)."""
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


# ---------------------------------------------------------------------------
# Creating (and upgrading) the tables
# ---------------------------------------------------------------------------
# The version of the database structure this code expects. SQLite keeps a
# number called "user_version" in the database file, which we use to know
# whether a database was made by an older ClaimFlow.
#   version 0/1: the first ClaimFlow (4 statuses, "documentation available")
#   version 2:   report, cover and responsibility questions, 7 statuses, complaints
SCHEMA_VERSION = 2


def read_schema():
    with open(config.SCHEMA_PATH, encoding="utf-8") as schema_file:
        return schema_file.read()


def table_exists(connection, table_name):
    row = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table_name,)
    ).fetchone()
    return row is not None


def initialise_database(database_path, seed_demo_data=True):
    """Create the database file and tables if they do not exist yet, and
    upgrade a database made by an older version of ClaimFlow.

    Returns True if a brand-new database was created.
    Demo data is only added for a NEW database, so if you delete all claims
    and restart, ClaimFlow respects that and stays empty.
    """
    folder = os.path.dirname(database_path)
    if folder:
        os.makedirs(folder, exist_ok=True)

    is_new_database = not os.path.exists(database_path)

    connection = connect(database_path)
    try:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if table_exists(connection, "claims") and version < SCHEMA_VERSION:
            upgrade_to_version_2(connection)
        else:
            connection.executescript(read_schema())
            connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

            if is_new_database and seed_demo_data:
                # Imported here (not at the top) to avoid a circular import,
                # because demo_data.py itself imports from this file.
                from demo_data import insert_demo_data

                # If two copies of the app start at the same moment on a new
                # file, both think the database is new. BEGIN IMMEDIATE lets
                # only one of them write at a time, and the second one finds
                # the claims already there and adds nothing.
                connection.execute("BEGIN IMMEDIATE")
                if connection.execute("SELECT COUNT(*) FROM claims").fetchone()[0] == 0:
                    insert_demo_data(connection)
        connection.commit()
    finally:
        connection.close()

    return is_new_database


def upgrade_to_version_2(connection):
    """Upgrade a version 1 database (from the first ClaimFlow) to version 2.

    SQLite can't change a column's CHECK rule in place, so the standard way is:
    rename the old tables, create the new ones, copy the rows across, then
    delete the old tables. It all happens in ONE transaction: if any step
    fails, nothing changes and the old database is left exactly as it was.

    What happens to the data:
      * claims people submitted are kept. Old statuses are renamed
        (under_review -> documents_check, completed -> closed). The new
        questions are left empty (NULL), and the pages show "Not recorded".
      * the fictional demo claims are replaced by the new demo set.
      * the "documentation available" answer is dropped: the new form asks
        about the official report instead, which is what insurers need.
    """
    from demo_data import insert_demo_data

    old_claim_columns = (
        "id, reference, full_name, email, phone, incident_date, incident_time, "
        "incident_location, incident_type, description, vehicle_make, vehicle_model, "
        "vehicle_registration, other_vehicle_involved, anyone_injured, is_demo, "
        "submitted_at, updated_at"
    )
    new_status = (
        "CASE status WHEN 'under_review' THEN 'documents_check' "
        "WHEN 'completed' THEN 'closed' ELSE status END"
    )
    script = f"""
        BEGIN;
        ALTER TABLE status_history RENAME TO status_history_v1;
        ALTER TABLE claims RENAME TO claims_v1;
        DROP INDEX IF EXISTS idx_claims_status;
        DROP INDEX IF EXISTS idx_history_claim;
        {read_schema()}
        INSERT INTO claims ({old_claim_columns}, status)
            SELECT {old_claim_columns}, {new_status} FROM claims_v1 WHERE is_demo = 0;
        INSERT INTO status_history (id, claim_id, status, changed_at, note)
            SELECT id, claim_id, {new_status}, changed_at, note FROM status_history_v1
            WHERE claim_id IN (SELECT id FROM claims);
        DROP TABLE status_history_v1;
        DROP TABLE claims_v1;
        PRAGMA user_version = {SCHEMA_VERSION};
    """
    connection.commit()
    connection.execute("PRAGMA foreign_keys = OFF")   # only takes effect outside a transaction
    try:
        connection.executescript(script)
        insert_demo_data(connection)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.execute("PRAGMA foreign_keys = ON")


def init_app(app):
    """Connect this module to the Flask app."""
    app.teardown_appcontext(close_db)  # run close_db after every request
    initialise_database(app.config["DATABASE_PATH"], app.config.get("SEED_DEMO_DATA", True))


# ---------------------------------------------------------------------------
# Writing data
# ---------------------------------------------------------------------------
# The column names we insert, in order. Written once so INSERT statements
# and the values list always match.
CLAIM_COLUMNS = [
    "reference", "full_name", "email", "phone",
    "incident_date", "incident_time", "incident_location", "incident_type", "description",
    "vehicle_make", "vehicle_model", "vehicle_registration",
    "other_vehicle_involved", "anyone_injured",
    "police_reported", "police_report_reference", "cover_type", "responsibility",
    "status", "is_demo", "submitted_at", "updated_at",
]

MAX_REFERENCE_ATTEMPTS = 5


class ReferenceGenerationError(Exception):
    """Raised if we could not find an unused claim reference (extremely rare)."""


def insert_claim_row(connection, claim_data):
    """INSERT one claim row plus its first status_history row. Returns the new id.

    `claim_data` must contain every name in CLAIM_COLUMNS.
    """
    placeholders = ", ".join("?" for _ in CLAIM_COLUMNS)          # "?, ?, ?, ..."
    column_list = ", ".join(CLAIM_COLUMNS)                        # "reference, full_name, ..."
    values = [claim_data[column] for column in CLAIM_COLUMNS]

    # The column names come from OUR list above, never from the user, so it is
    # safe to put them in the text. All user values go through `?`.
    cursor = connection.execute(
        f"INSERT INTO claims ({column_list}) VALUES ({placeholders})", values
    )
    claim_id = cursor.lastrowid

    connection.execute(
        "INSERT INTO status_history (claim_id, status, changed_at, note) VALUES (?, ?, ?, ?)",
        (claim_id, claim_data["status"], claim_data["submitted_at"], "Claim report received."),
    )
    return claim_id


def create_claim(clean_data, reference_generator=generate_claim_reference):
    """Save a VALIDATED claim and return its new reference.

    How duplicates are handled:
        1. Generate a reference.
        2. Try to INSERT. The UNIQUE constraint on `reference` makes SQLite
           raise IntegrityError if that reference is already taken.
        3. If so, undo (rollback) and try again with a fresh reference.

    `reference_generator` is a parameter so tests can pass in a fake generator
    that deliberately returns a duplicate, to prove step 3 works.
    """
    connection = get_db()
    now = utc_now_iso()

    for _attempt in range(MAX_REFERENCE_ATTEMPTS):
        reference = reference_generator()
        claim_data = dict(clean_data)  # copy so we don't change the caller's dict
        claim_data.update({
            "reference": reference,
            "status": "submitted",
            "is_demo": 0,
            "submitted_at": now,
            "updated_at": now,
        })
        try:
            insert_claim_row(connection, claim_data)
            connection.commit()
            return reference
        except sqlite3.IntegrityError as error:
            connection.rollback()
            # Only retry for a duplicate reference; any other problem is a real bug.
            if "claims.reference" not in str(error):
                raise

    raise ReferenceGenerationError("Could not generate a unique claim reference.")


def update_claim_status(reference, new_status, note=None):
    """Change a claim's status and record the change. Returns True if found."""
    if new_status not in STATUS_LABELS:
        raise ValueError(f"Unknown status: {new_status}")

    connection = get_db()
    claim = get_claim_by_reference(reference)
    if claim is None:
        return False

    now = utc_now_iso()
    connection.execute(
        "UPDATE claims SET status = ?, updated_at = ? WHERE id = ?",
        (new_status, now, claim["id"]),
    )
    connection.execute(
        "INSERT INTO status_history (claim_id, status, changed_at, note) VALUES (?, ?, ?, ?)",
        (claim["id"], new_status, now, note or "Status changed from the demo admin dashboard."),
    )
    connection.commit()
    return True


def delete_all_claims():
    """Remove every claim and complaint.

    History rows go too, thanks to ON DELETE CASCADE.
    """
    connection = get_db()
    connection.execute("DELETE FROM claims")
    connection.execute("DELETE FROM complaints")
    connection.commit()


def reset_demo_data():
    """Delete everything and re-insert the fictional demo claims and complaints."""
    from demo_data import insert_demo_data

    connection = get_db()
    connection.execute("DELETE FROM claims")
    connection.execute("DELETE FROM complaints")
    insert_demo_data(connection)
    connection.commit()


# ---------------------------------------------------------------------------
# Reading data
# ---------------------------------------------------------------------------
def get_claim_by_reference(reference):
    """Return one claim as a dictionary, or None if it does not exist."""
    row = get_db().execute(
        "SELECT * FROM claims WHERE reference = ?", (reference,)
    ).fetchone()
    return dict(row) if row else None


def get_status_history(claim_id):
    """Return the list of status changes for a claim, oldest first."""
    rows = get_db().execute(
        "SELECT status, changed_at, note FROM status_history "
        "WHERE claim_id = ? ORDER BY changed_at, id",
        (claim_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def list_claims(status=None, reference_search=None, limit=None):
    """Return claims, newest first, optionally filtered.

    We build the WHERE clause piece by piece, but user values ALWAYS go into
    `parameters`, never into the SQL text itself.
    """
    sql = "SELECT * FROM claims"
    conditions = []
    parameters = []

    if status:
        conditions.append("status = ?")
        parameters.append(status)
    if reference_search:
        # LIKE with % lets "7KQ" match "CF-2026-7KQ4MX" (partial search).
        # In LIKE, % and _ are wildcards, so a search for "_" would match
        # everything. Putting a backslash in front makes them plain characters.
        conditions.append("reference LIKE ? ESCAPE '\\'")
        parameters.append(f"%{escape_like(reference_search)}%")

    if conditions:
        sql += " WHERE " + " AND ".join(conditions)
    sql += " ORDER BY submitted_at DESC, id DESC"
    if limit:
        sql += " LIMIT ?"
        parameters.append(int(limit))

    rows = get_db().execute(sql, parameters).fetchall()
    return [dict(row) for row in rows]


def get_status_counts():
    """Count claims per status, straight from the database.

    Returns e.g. {"total": 6, "submitted": 2, "inspection": 1, ..., "in_progress": 3}
    Every status appears, even ones with zero claims. "in_progress" adds up
    the steps between "submitted" and "closed".
    """
    counts = {status_key: 0 for status_key in STATUS_LABELS}
    rows = get_db().execute(
        "SELECT status, COUNT(*) AS how_many FROM claims GROUP BY status"
    ).fetchall()
    for row in rows:
        counts[row["status"]] = row["how_many"]
    counts["total"] = sum(counts[status_key] for status_key in STATUS_LABELS)
    counts["in_progress"] = sum(counts[status_key] for status_key in IN_PROGRESS_STATUSES)
    return counts


# ---------------------------------------------------------------------------
# Complaints
# ---------------------------------------------------------------------------
COMPLAINT_COLUMNS = [
    "reference", "claim_reference", "full_name", "email", "category", "details",
    "status", "response", "is_demo", "created_at", "updated_at",
]


def insert_complaint_row(connection, complaint_data):
    placeholders = ", ".join("?" for _ in COMPLAINT_COLUMNS)
    column_list = ", ".join(COMPLAINT_COLUMNS)
    values = [complaint_data[column] for column in COMPLAINT_COLUMNS]
    connection.execute(f"INSERT INTO complaints ({column_list}) VALUES ({placeholders})", values)


def create_complaint(clean_data, reference_generator=generate_complaint_reference):
    """Save a VALIDATED complaint and return its reference (CP-...).

    Duplicate references are retried exactly like claims (see create_claim).
    """
    connection = get_db()
    now = utc_now_iso()
    for _attempt in range(MAX_REFERENCE_ATTEMPTS):
        complaint_data = dict(clean_data)
        complaint_data.update({
            "reference": reference_generator(),
            "status": "received",
            "response": None,
            "is_demo": 0,
            "created_at": now,
            "updated_at": now,
        })
        try:
            insert_complaint_row(connection, complaint_data)
            connection.commit()
            return complaint_data["reference"]
        except sqlite3.IntegrityError as error:
            connection.rollback()
            if "complaints.reference" not in str(error):
                raise
    raise ReferenceGenerationError("Could not generate a unique complaint reference.")


def get_complaint_by_reference(reference):
    row = get_db().execute(
        "SELECT * FROM complaints WHERE reference = ?", (reference,)
    ).fetchone()
    return dict(row) if row else None


def list_complaints():
    """Every complaint, open ones first, then newest first."""
    rows = get_db().execute(
        "SELECT * FROM complaints ORDER BY status = 'resolved', created_at DESC, id DESC"
    ).fetchall()
    return [dict(row) for row in rows]


def get_complaint_counts():
    """How many complaints per category and per status.

    Counting complaints by cause is how a claims team spots a recurring
    problem (for example, many "delay" complaints in one month).
    """
    counts = {"total": 0, "received": 0, "resolved": 0, "by_category": {}}
    for row in get_db().execute(
        "SELECT category, status, COUNT(*) AS how_many FROM complaints GROUP BY category, status"
    ).fetchall():
        counts["total"] += row["how_many"]
        counts[row["status"]] += row["how_many"]
        counts["by_category"][row["category"]] = (
            counts["by_category"].get(row["category"], 0) + row["how_many"]
        )
    return counts


def resolve_complaint(reference, response):
    """Record the answer to a complaint. Returns True if it was found."""
    connection = get_db()
    cursor = connection.execute(
        "UPDATE complaints SET status = 'resolved', response = ?, updated_at = ? WHERE reference = ?",
        (response, utc_now_iso(), reference),
    )
    connection.commit()
    return cursor.rowcount == 1
