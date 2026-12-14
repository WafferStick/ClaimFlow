"""
test_migration.py - Upgrading a database made by the first version of ClaimFlow.

The live site already has a database with the old columns and statuses. When
the new code starts, it must upgrade that file in place: keep every claim a
person submitted, map the old statuses to the new ones, and refresh the demo
data. tests/fixtures/schema_v1.sql is a copy of the old schema.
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


def test_old_database_is_upgraded_in_place(tmp_path):
    path = str(tmp_path / "old.db")
    make_old_database(path)

    app = create_app({"TESTING": True, "DATABASE_PATH": path})

    with app.app_context():
        first = database.get_claim_by_reference("CF-2026-USER01")
        second = database.get_claim_by_reference("CF-2026-USER02")
        # People's claims are kept, with the old statuses mapped to the new ones.
        assert first["status"] == "documents_check"
        assert second["status"] == "closed"
        assert first["full_name"] == "Jamie Example"
        # Questions that didn't exist yet are empty, not guessed.
        assert first["police_reported"] is None and first["cover_type"] is None
        # History is kept and mapped too.
        statuses = [event["status"] for event in database.get_status_history(first["id"])]
        assert statuses == ["submitted", "documents_check"]
        # Old demo rows are replaced by the new demo data.
        assert database.get_claim_by_reference("CF-DEMO-OLD001") is None
        assert database.get_claim_by_reference("CF-DEMO-B2002") is not None
        assert database.get_complaint_counts()["total"] == 2

    connection = sqlite3.connect(path)
    assert connection.execute("PRAGMA user_version").fetchone()[0] == database.SCHEMA_VERSION
    assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    connection.close()

    # Old claims still open without errors (no route/checklist crash on empty answers).
    client = app.test_client()
    assert client.get("/claims/CF-2026-USER01").status_code == 200
    assert client.get("/track?reference=CF-2026-USER02").status_code == 200


def test_upgrade_runs_only_once(tmp_path):
    path = str(tmp_path / "old.db")
    make_old_database(path)
    create_app({"TESTING": True, "DATABASE_PATH": path})
    app = create_app({"TESTING": True, "DATABASE_PATH": path})   # a second start, e.g. a reload
    with app.app_context():
        assert database.get_claim_by_reference("CF-2026-USER01")["status"] == "documents_check"
        assert database.get_status_counts()["total"] == 2 + 5
