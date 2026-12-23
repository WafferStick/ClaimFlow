"""
test_migration.py - Upgrading a database made by an older ClaimFlow.

Older versions kept ONE shared set of claims that every visitor of the public
demo could see. Version 3 gives every visitor a private copy instead, so the
old shared rows (typed by anonymous visitors) are not carried over: the
tables are rebuilt and the clean fictional demo data is added back.
tests/fixtures/schema_v1.sql is a copy of the first schema.
"""

import os
import sqlite3

import database
from app import create_app

OLD_SCHEMA = os.path.join(os.path.dirname(__file__), "fixtures", "schema_v1.sql")


def make_old_database(path):
    connection = sqlite3.connect(path)
    with open(OLD_SCHEMA, encoding="utf-8") as schema_file:
        connection.executescript(schema_file.read())
    claim = ("Jamie Example", "jamie@example.com", "+44 7700 900123", "2026-06-01", "10:00",
             "Station Road", "parking", "Someone scraped my door in the car park.",
             "Toyota", "Yaris", "DEMO 123", 0, 0, 1)
    rows = [("CF-2026-USER01", "under_review", 0), ("CF-2026-USER02", "completed", 0),
            ("CF-DEMO-OLD001", "submitted", 1)]
    for reference, status, is_demo in rows:
        connection.execute(
            """INSERT INTO claims (reference, full_name, email, phone, incident_date, incident_time,
                   incident_location, incident_type, description, vehicle_make, vehicle_model,
                   vehicle_registration, other_vehicle_involved, anyone_injured, documents_available,
                   status, is_demo, submitted_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                       '2026-06-01T12:00:00+00:00', '2026-06-02T12:00:00+00:00')""",
            (reference, *claim, status, is_demo))
        claim_id = connection.execute("SELECT id FROM claims WHERE reference = ?", (reference,)).fetchone()[0]
        connection.execute("INSERT INTO status_history (claim_id, status, changed_at) "
                           "VALUES (?, 'submitted', '2026-06-01T12:00:00+00:00')", (claim_id,))
        if status != "submitted":
            connection.execute("INSERT INTO status_history (claim_id, status, changed_at) "
                               "VALUES (?, ?, '2026-06-02T12:00:00+00:00')", (claim_id, status))
    connection.commit()
    connection.close()


def make_version_2_database(path):
    """A database made by ClaimFlow version 2 (one shared set of claims)."""
    connection = sqlite3.connect(path)
    connection.executescript("""
        CREATE TABLE claims (id INTEGER PRIMARY KEY AUTOINCREMENT, reference TEXT NOT NULL UNIQUE,
            full_name TEXT NOT NULL, status TEXT NOT NULL, is_demo INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE status_history (id INTEGER PRIMARY KEY AUTOINCREMENT,
            claim_id INTEGER NOT NULL REFERENCES claims (id) ON DELETE CASCADE,
            status TEXT NOT NULL, changed_at TEXT NOT NULL, note TEXT);
        CREATE TABLE complaints (id INTEGER PRIMARY KEY AUTOINCREMENT, reference TEXT NOT NULL UNIQUE,
            full_name TEXT NOT NULL, details TEXT NOT NULL);
        INSERT INTO claims (reference, full_name, status) VALUES ('CF-2026-RUDE01', 'Something rude', 'submitted');
        INSERT INTO complaints (reference, full_name, details) VALUES ('CP-2026-RUDE01', 'x', 'something rude');
        PRAGMA user_version = 2;
    """)
    connection.commit()
    connection.close()


def check_upgraded(path):
    app = create_app({"TESTING": True, "DATABASE_PATH": path})
    with app.app_context():
        # Rows typed by visitors into the old shared demo are gone ...
        assert database.get_claim_by_reference("CF-2026-USER01") is None
        assert database.get_claim_by_reference("CF-2026-RUDE01") is None
        assert database.get_claim_by_reference("CF-DEMO-OLD001") is None
        # ... and the clean demo data is back.
        assert database.get_claim_by_reference("CF-DEMO-B2002") is not None
        assert database.get_status_counts()["total"] == 5
        assert database.get_complaint_counts()["total"] == 2

    connection = sqlite3.connect(path)
    assert connection.execute("PRAGMA user_version").fetchone()[0] == database.SCHEMA_VERSION
    assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    connection.close()
    return app


def test_version_1_database_is_upgraded(tmp_path):
    path = str(tmp_path / "old.db")
    make_old_database(path)
    app = check_upgraded(path)
    assert app.test_client().get("/claims/CF-DEMO-B2002").status_code == 200


def test_version_2_database_is_upgraded(tmp_path):
    path = str(tmp_path / "v2.db")
    make_version_2_database(path)
    check_upgraded(path)


def test_upgrade_runs_only_once(tmp_path):
    path = str(tmp_path / "old.db")
    make_old_database(path)
    first = create_app({"TESTING": True, "DATABASE_PATH": path})
    client = first.test_client()
    with client.session_transaction() as session:
        session["csrf_token"] = "t"
    client.post("/admin/clear", data={"csrf_token": "t"})   # a visitor makes their own copy
    with client.session_transaction() as session:
        sandbox_id = session["sandbox_id"]

    create_app({"TESTING": True, "DATABASE_PATH": path})     # a second start, e.g. a reload
    connection = sqlite3.connect(path)
    # The visitor's copy is still there: the upgrade didn't run again and wipe it.
    assert connection.execute("SELECT 1 FROM sandboxes WHERE id = ?", (sandbox_id,)).fetchone()
    connection.close()
