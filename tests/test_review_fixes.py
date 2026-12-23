"""
test_review_fixes.py - Tests for the fixes from the December 2026 code review.

Each test pins down one problem that was found, so it can't come back.
"""

import sqlite3
from datetime import datetime, timedelta, timezone
from unittest import mock

import claim_helpers
import database
from app import create_app
from claim_helpers import local_today
from conftest import TEST_CSRF_TOKEN
from validation import check_incident_date, validate_claim_form


# ----- Dates use Qatar time, not the server's UTC clock -----------------------
def test_local_today_is_qatar_date_just_after_midnight():
    # 22:30 UTC on 14 Dec is 01:30 on 15 Dec in Doha.
    late_evening_utc = datetime(2026, 12, 14, 22, 30, tzinfo=timezone.utc)
    with mock.patch.object(claim_helpers, "datetime", wraps=datetime) as fake:
        fake.now.side_effect = lambda tz=None: late_evening_utc.astimezone(tz)
        assert local_today().isoformat() == "2026-12-15"


def test_todays_date_in_qatar_is_never_called_the_future():
    assert check_incident_date(local_today().isoformat()) is None
    tomorrow = (local_today() + timedelta(days=1)).isoformat()
    assert "future" in check_incident_date(tomorrow)


# ----- Answers that contradict each other --------------------------------------
def test_report_number_is_dropped_when_police_were_not_told(valid_form):
    valid_form["police_reported"] = "no"
    valid_form["police_report_reference"] = "OLD-1234"
    clean, errors = validate_claim_form(valid_form)
    assert errors == {}
    assert clean["police_report_reference"] is None


def test_bad_report_number_is_ignored_when_police_were_not_told(valid_form):
    valid_form["police_reported"] = "no"
    valid_form["police_report_reference"] = "<script>"
    clean, errors = validate_claim_form(valid_form)
    assert "police_report_reference" not in errors
    assert clean["police_report_reference"] is None


def test_report_number_is_kept_when_police_were_told(valid_form):
    clean, errors = validate_claim_form(valid_form)
    assert errors == {}
    assert clean["police_report_reference"] == "DEMO-TR-1234"


def test_other_driver_cannot_be_responsible_without_another_vehicle(valid_form):
    valid_form["other_vehicle_involved"] = "no"
    valid_form["responsibility"] = "other_driver"
    _, errors = validate_claim_form(valid_form)
    assert "no other vehicle" in errors["responsibility"]


def test_no_other_vehicle_with_a_matching_answer_is_fine(valid_form):
    valid_form["incident_type"] = "weather"
    valid_form["other_vehicle_involved"] = "no"
    valid_form["responsibility"] = "no_one_else"
    _, errors = validate_claim_form(valid_form)
    assert errors == {}


def test_collision_with_another_vehicle_needs_another_vehicle(valid_form):
    valid_form["incident_type"] = "collision_vehicle"
    valid_form["other_vehicle_involved"] = "no"
    valid_form["responsibility"] = "me"
    _, errors = validate_claim_form(valid_form)
    assert "Collision with another vehicle" in errors["other_vehicle_involved"]


def test_other_incident_types_can_have_no_other_vehicle(valid_form):
    valid_form["incident_type"] = "collision_object"
    valid_form["other_vehicle_involved"] = "no"
    valid_form["responsibility"] = "me"
    _, errors = validate_claim_form(valid_form)
    assert errors == {}


# ----- Search treats % and _ as plain characters --------------------------------
def test_escape_like():
    assert database.escape_like("a%b_c\\d") == "a\\%b\\_c\\\\d"


def test_underscore_search_does_not_match_every_claim(client):
    page = client.get("/claims?q=_").get_data(as_text=True)
    assert "CF-DEMO-" not in page


def test_percent_search_does_not_match_every_claim(client):
    page = client.get("/claims?q=%25").get_data(as_text=True)
    assert "CF-DEMO-" not in page


def test_normal_partial_search_still_works(client):
    page = client.get("/claims?q=DEMO-B").get_data(as_text=True)
    assert "CF-DEMO-B2002" in page


# ----- Saving a complaint fails gracefully ---------------------------------------
def test_complaint_database_error_shows_a_friendly_message(client):
    form = {
        "csrf_token": TEST_CSRF_TOKEN, "full_name": "Jamie Example",
        "email": "jamie@example.com", "claim_reference": "", "category": "communication",
        "details": "I sent the photos a week ago and have heard nothing since.",
    }
    with mock.patch.object(database, "create_complaint", side_effect=sqlite3.OperationalError("locked")):
        response = client.post("/complaints/new", data=form)
    assert response.status_code == 500
    page = response.get_data(as_text=True)
    assert "something went wrong while saving your complaint" in page
    assert "Jamie Example" in page          # what they typed is kept


# ----- CSRF covers every method that can change data -----------------------------
def test_put_and_delete_need_the_csrf_token(client):
    assert client.put("/claims/new").status_code == 400
    assert client.delete("/claims/new").status_code == 400


def test_get_and_head_do_not_need_a_token(app):
    plain_client = app.test_client()
    assert plain_client.get("/").status_code == 200
    assert plain_client.head("/").status_code == 200


# ----- Tracking page status codes -------------------------------------------------
def test_tracking_status_codes(client):
    assert client.get("/track?reference=CF-DEMO-B2002").status_code == 200
    assert client.get("/track?reference=CF-2026-ZZZZZZ").status_code == 404
    assert client.get("/track?reference=nonsense!").status_code == 400


# ----- Secure cookies are opt-in ---------------------------------------------------
def test_secure_cookie_is_off_by_default(app):
    assert app.config["SESSION_COOKIE_SECURE"] is False


def test_secure_cookie_sets_the_flag(database_path):
    secure_app = create_app({"TESTING": True, "DATABASE_PATH": database_path,
                             "SESSION_COOKIE_SECURE": True})
    response = secure_app.test_client().get("/claims/new")
    assert "Secure" in response.headers.get("Set-Cookie", "")


# ----- Demo data is added once, even if two copies start together ----------------
def test_demo_data_is_not_added_twice(database_path):
    database.initialise_database(database_path)
    connection = sqlite3.connect(database_path)
    count_after_first = connection.execute("SELECT COUNT(*) FROM claims").fetchone()[0]
    connection.close()

    # Pretend a second copy of the app also thought the file was new.
    with mock.patch.object(database.os.path, "exists", return_value=False):
        database.initialise_database(database_path)

    connection = sqlite3.connect(database_path)
    count_after_second = connection.execute("SELECT COUNT(*) FROM claims").fetchone()[0]
    connection.close()
    assert count_after_first > 0
    assert count_after_second == count_after_first


# ----- Second review: the frontend ---------------------------------------------
def test_tracking_headings_do_not_depend_on_message_wording(client):
    missing = client.get("/track?reference=CF-2026-ZZZZZZ").get_data(as_text=True)
    badly_typed = client.get("/track?reference=nonsense!").get_data(as_text=True)
    assert "Claim not found" in missing and "Check the reference" not in missing
    assert "Check the reference" in badly_typed and "Claim not found" not in badly_typed


def test_complaint_form_keeps_the_browser_checks(client):
    page = client.get("/complaints/new").get_data(as_text=True)
    form_tag = page[page.index('<form class="claim-form"'):]
    form_tag = form_tag[:form_tag.index(">")]
    assert "novalidate" not in form_tag
