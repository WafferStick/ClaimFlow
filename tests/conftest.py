"""
conftest.py - Shared test setup ("fixtures") for pytest.

A FIXTURE is a function that prepares something a test needs. A test asks
for it simply by naming it as a parameter, e.g. `def test_x(client):`.
pytest finds this file automatically.
"""

import os
import sys
from contextlib import contextmanager
from datetime import timedelta

import pytest

# Make the project folder importable (so `import app` works from tests/).
PROJECT_FOLDER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_FOLDER)

from app import create_app  # noqa: E402  (import after sys.path change)
from claim_helpers import local_today  # noqa: E402

TEST_CSRF_TOKEN = "test-csrf-token"


@pytest.fixture
def database_path(tmp_path):
    """A brand-new database file path inside a temporary folder.

    pytest's built-in tmp_path fixture gives each test its own empty folder,
    which is deleted afterwards. Your real database/claimflow.db is never used.
    """
    return str(tmp_path / "test_claimflow.db")


@pytest.fixture
def app(database_path):
    """A ClaimFlow app using the temporary database, WITH demo data."""
    return create_app({"TESTING": True, "DATABASE_PATH": database_path})


@pytest.fixture
def empty_app(database_path):
    """A ClaimFlow app with an EMPTY database (no demo data)."""
    return create_app({"TESTING": True, "DATABASE_PATH": database_path, "SEED_DEMO_DATA": False})


def make_client(flask_app):
    """A fake browser that already holds a known CSRF token in its session."""
    test_client = flask_app.test_client()
    with test_client.session_transaction() as session:
        session["csrf_token"] = TEST_CSRF_TOKEN
    return test_client


@contextmanager
def as_visitor(flask_app, test_client):
    """Look at the database the way ONE visitor (test client) sees it.

    Every visitor has a private copy of the demo, whose id is in their
    session cookie. Inside this block, database functions read that copy.
    """
    from flask import g

    with test_client.session_transaction() as session:
        sandbox_id = session.get("sandbox_id")
    with flask_app.app_context():
        if sandbox_id:
            g.sandbox_id = sandbox_id
        yield sandbox_id


@pytest.fixture
def client(app):
    return make_client(app)


@pytest.fixture
def empty_client(empty_app):
    return make_client(empty_app)


@pytest.fixture
def valid_form():
    """A complete, valid claim submission. Tests copy it and break one field."""
    return {
        "csrf_token": TEST_CSRF_TOKEN,
        "full_name": "Jamie Example",
        "email": "jamie@example.com",
        "phone": "+44 7700 900123",
        "incident_date": (local_today() - timedelta(days=2)).isoformat(),
        "incident_time": "14:30",
        "incident_location": "Station Road car park",
        "incident_type": "collision_vehicle",
        "description": "Another car reversed into my front bumper while I was parked.",
        "vehicle_make": "Toyota",
        "vehicle_model": "Yaris",
        "vehicle_registration": "demo 123",
        "other_vehicle_involved": "yes",
        "anyone_injured": "no",
        "police_reported": "yes",
        "police_report_reference": "DEMO-TR-1234",
        "cover_type": "comprehensive",
        "responsibility": "other_driver",
    }
