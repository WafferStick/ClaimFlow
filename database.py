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
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone

from flask import current_app, g, has_request_context, session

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
#   version 3:   a private copy ("sandbox") of the demo for every visitor
SCHEMA_VERSION = 3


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
    Demo data is only added for a NEW (or upgraded) database.
    """
    folder = os.path.dirname(database_path)
    if folder:
        os.makedirs(folder, exist_ok=True)

    is_new_database = not os.path.exists(database_path)

    connection = connect(database_path)
    try:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if table_exists(connection, "claims") and version < SCHEMA_VERSION:
            upgrade_to_private_copies(connection, seed_demo_data)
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
                    insert_demo_data(connection, DEMO_SANDBOX)
        connection.commit()
    finally:
        connection.close()

    return is_new_database


def upgrade_to_private_copies(connection, seed_demo_data=True):
    """Upgrade a database made by an older ClaimFlow (version 1 or 2).

    Older versions kept ONE shared set of claims that every visitor could see
    and change. Those rows were typed in by anonymous visitors of a public
    demo, so they are not kept: copying them into the clean demo would show
    them to everyone again. The tables are rebuilt with the new structure and
    the fictional demo data is added back.

    It all happens in ONE transaction: if any step fails, nothing changes.
    """
    from demo_data import insert_demo_data

    connection.commit()
    connection.execute("PRAGMA foreign_keys = OFF")   # only takes effect outside a transaction
    try:
        connection.executescript(f"""
            BEGIN;
            DROP TABLE IF EXISTS status_history;
            DROP TABLE IF EXISTS complaints;
            DROP TABLE IF EXISTS claims;
            DROP TABLE IF EXISTS sandboxes;
            DROP INDEX IF EXISTS idx_claims_status;
            DROP INDEX IF EXISTS idx_history_claim;
            DROP INDEX IF EXISTS idx_complaints_status;
            {read_schema()}
            PRAGMA user_version = {SCHEMA_VERSION};
        """)
        if seed_demo_data:
            insert_demo_data(connection, DEMO_SANDBOX)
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
# Private copies ("sandboxes")
# ---------------------------------------------------------------------------
# ClaimFlow is a public demo. If everyone shared one set of claims, anything a
# visitor typed (rude words included) would be shown to the next visitor.
# So every visitor gets a PRIVATE COPY:
#   * Until they change something, they see the clean 'demo' copy (read only).
#   * The first time they change something (a claim, a status, a complaint,
#     reset or clear), a copy of the demo data is made just for them, and its
#     random id is kept in their signed session cookie.
#   * Nobody else can see or change that copy, and the clean demo is never
#     changed by anyone's actions.
#   * Copies unused for SANDBOX_IDLE_DAYS are deleted, and there are limits
#     on how many copies and how many claims can exist, so the demo can't be
#     used to fill the server's disk.
DEMO_SANDBOX = "demo"
SANDBOX_IDLE_DAYS = 7
MAX_SANDBOXES = 1000
MAX_CLAIMS_PER_SANDBOX = 50
MAX_COMPLAINTS_PER_SANDBOX = 50


class SandboxFullError(Exception):
    """Raised when a visitor's private copy already holds the maximum number of rows."""


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def reading_sandbox():
    """Which copy the current visitor sees: their own, or the clean demo."""
    if "sandbox_id" in g:
        return g.sandbox_id
    sandbox_id = DEMO_SANDBOX
    if has_request_context():
        own = session.get("sandbox_id")
        if own:
            connection = get_db()
            if connection.execute("SELECT 1 FROM sandboxes WHERE id = ?", (own,)).fetchone():
                sandbox_id = own
                # Remember that it's still in use (at most once an hour, to save writes).
                now = _now()
                connection.execute(
                    "UPDATE sandboxes SET last_seen_at = ? WHERE id = ? AND last_seen_at < ?",
                    (now.isoformat(), own, (now - timedelta(hours=1)).isoformat()),
                )
                connection.commit()
            else:
                session.pop("sandbox_id", None)   # it expired and was deleted
    g.sandbox_id = sandbox_id
    return sandbox_id


def writing_sandbox():
    """The visitor's own copy, made now (from the demo data) if they don't have one.

    Outside a web request (tests, scripts) there is no visitor, so changes go
    to the demo copy itself.
    """
    sandbox_id = reading_sandbox()
    if sandbox_id != DEMO_SANDBOX or not has_request_context():
        return sandbox_id

    from demo_data import insert_demo_data

    connection = get_db()
    remove_old_sandboxes(connection)
    sandbox_id = secrets.token_urlsafe(18)
    now = _now().isoformat()
    connection.execute(
        "INSERT INTO sandboxes (id, created_at, last_seen_at) VALUES (?, ?, ?)",
        (sandbox_id, now, now),
    )
    if current_app.config.get("SEED_DEMO_DATA", True):
        insert_demo_data(connection, sandbox_id)
    connection.commit()

    session["sandbox_id"] = sandbox_id
    session.permanent = True   # keep the cookie after the browser closes (see config.py)
    g.sandbox_id = sandbox_id
    return sandbox_id


def remove_old_sandboxes(connection):
    """Delete copies unused for SANDBOX_IDLE_DAYS, and the oldest ones if
    there are too many. Their claims, history and complaints go too (CASCADE)."""
    cutoff = (_now() - timedelta(days=SANDBOX_IDLE_DAYS)).isoformat()
    connection.execute(
        "DELETE FROM sandboxes WHERE id != ? AND last_seen_at < ?", (DEMO_SANDBOX, cutoff)
    )
    connection.execute(
        """DELETE FROM sandboxes WHERE id IN (
               SELECT id FROM sandboxes WHERE id != ?
               ORDER BY last_seen_at DESC, id LIMIT -1 OFFSET ?)""",
        (DEMO_SANDBOX, MAX_SANDBOXES - 1),   # leave room for the one being made
    )


def _count_rows(table, sandbox_id):
    # `table` is always one of our own two names, never user text.
    assert table in ("claims", "complaints")
    return get_db().execute(
        f"SELECT COUNT(*) FROM {table} WHERE sandbox = ?", (sandbox_id,)
    ).fetchone()[0]


# ---------------------------------------------------------------------------
# Writing data
# ---------------------------------------------------------------------------
# The column names we insert, in order. Written once so INSERT statements
# and the values list always match.
CLAIM_COLUMNS = [
    "sandbox", "reference", "full_name", "email", "phone",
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
    sandbox_id = writing_sandbox()
    if _count_rows("claims", sandbox_id) >= MAX_CLAIMS_PER_SANDBOX:
        raise SandboxFullError("This demo copy already holds the most claims allowed.")
    connection = get_db()
    now = utc_now_iso()

    for _attempt in range(MAX_REFERENCE_ATTEMPTS):
        reference = reference_generator()
        claim_data = dict(clean_data)  # copy so we don't change the caller's dict
        claim_data.update({
            "sandbox": sandbox_id,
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

    writing_sandbox()   # changes go to the visitor's own copy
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
    """Remove every claim and complaint in the visitor's own copy.

    History rows go too, thanks to ON DELETE CASCADE.
    """
    sandbox_id = writing_sandbox()
    connection = get_db()
    connection.execute("DELETE FROM claims WHERE sandbox = ?", (sandbox_id,))
    connection.execute("DELETE FROM complaints WHERE sandbox = ?", (sandbox_id,))
    connection.commit()


def reset_demo_data():
    """Delete everything in the visitor's own copy and re-insert the fictional
    demo claims and complaints."""
    from demo_data import insert_demo_data

    sandbox_id = writing_sandbox()
    connection = get_db()
    connection.execute("DELETE FROM claims WHERE sandbox = ?", (sandbox_id,))
    connection.execute("DELETE FROM complaints WHERE sandbox = ?", (sandbox_id,))
    insert_demo_data(connection, sandbox_id)
    connection.commit()


# ---------------------------------------------------------------------------
# Reading data
# ---------------------------------------------------------------------------
def get_claim_by_reference(reference):
    """Return one claim as a dictionary, or None if it does not exist."""
    row = get_db().execute(
        "SELECT * FROM claims WHERE sandbox = ? AND reference = ?", (reading_sandbox(), reference)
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
    conditions = ["sandbox = ?"]
    parameters = [reading_sandbox()]

    if status:
        conditions.append("status = ?")
        parameters.append(status)
    if reference_search:
        # LIKE with % lets "7KQ" match "CF-2026-7KQ4MX" (partial search).
        # In LIKE, % and _ are wildcards, so a search for "_" would match
        # everything. Putting a backslash in front makes them plain characters.
        conditions.append("reference LIKE ? ESCAPE '\\'")
        parameters.append(f"%{escape_like(reference_search)}%")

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
        "SELECT status, COUNT(*) AS how_many FROM claims WHERE sandbox = ? GROUP BY status",
        (reading_sandbox(),),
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
    "sandbox", "reference", "claim_reference", "full_name", "email", "category", "details",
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
    sandbox_id = writing_sandbox()
    if _count_rows("complaints", sandbox_id) >= MAX_COMPLAINTS_PER_SANDBOX:
        raise SandboxFullError("This demo copy already holds the most complaints allowed.")
    connection = get_db()
    now = utc_now_iso()
    for _attempt in range(MAX_REFERENCE_ATTEMPTS):
        complaint_data = dict(clean_data)
        complaint_data.update({
            "sandbox": sandbox_id,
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
        "SELECT * FROM complaints WHERE sandbox = ? AND reference = ?", (reading_sandbox(), reference)
    ).fetchone()
    return dict(row) if row else None


def list_complaints():
    """Every complaint, open ones first, then newest first."""
    rows = get_db().execute(
        "SELECT * FROM complaints WHERE sandbox = ? "
        "ORDER BY status = 'resolved', created_at DESC, id DESC",
        (reading_sandbox(),),
    ).fetchall()
    return [dict(row) for row in rows]


def get_complaint_counts():
    """How many complaints per category and per status.

    Counting complaints by cause is how a claims team spots a recurring
    problem (for example, many "delay" complaints in one month).
    """
    counts = {"total": 0, "received": 0, "resolved": 0, "by_category": {}}
    for row in get_db().execute(
        "SELECT category, status, COUNT(*) AS how_many FROM complaints "
        "WHERE sandbox = ? GROUP BY category, status",
        (reading_sandbox(),),
    ).fetchall():
        counts["total"] += row["how_many"]
        counts[row["status"]] += row["how_many"]
        counts["by_category"][row["category"]] = (
            counts["by_category"].get(row["category"], 0) + row["how_many"]
        )
    return counts


def resolve_complaint(reference, response):
    """Record the answer to a complaint. Returns True if it was found."""
    sandbox_id = writing_sandbox()   # changes go to the visitor's own copy
    connection = get_db()
    cursor = connection.execute(
        "UPDATE complaints SET status = 'resolved', response = ?, updated_at = ? "
        "WHERE sandbox = ? AND reference = ?",
        (response, utc_now_iso(), sandbox_id, reference),
    )
    connection.commit()
    return cursor.rowcount == 1
