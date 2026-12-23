"""
test_app.py - End-to-end tests of the Flask routes and the database.

The test client acts like a browser: client.get(url) and client.post(url, data=...)
send requests to the app without starting a real server.

The numbered section titles match the 12 test scenarios in the project brief.
"""

import sqlite3
from datetime import timedelta

from claim_helpers import local_today

import pytest

import database
from app import create_app
from conftest import TEST_CSRF_TOKEN, as_visitor, make_client
from demo_data import DEMO_CLAIMS


def submit(client, form):
    """POST the claim form and return the response."""
    return client.post("/claims/new", data=form)


def count_claims(app, client):
    """How many claims this visitor (client) sees in their copy."""
    with as_visitor(app, client):
        return database.get_status_counts()["total"]


# ----- 1. Successful claim submission -----------------------------------------
def test_successful_submission_saves_and_confirms(client, app, valid_form):
    before = count_claims(app, client)
    response = submit(client, valid_form)

    # 302 = redirect to the confirmation page (Post/Redirect/Get).
    assert response.status_code == 302
    assert "/submitted" in response.headers["Location"]
    reference = response.headers["Location"].split("/")[2]

    assert count_claims(app, client) == before + 1
    with as_visitor(app, client):
        saved = database.get_claim_by_reference(reference)
    assert saved["full_name"] == "Jamie Example"
    assert saved["status"] == "submitted"
    assert saved["vehicle_registration"] == "DEMO 123"
    assert saved["is_demo"] == 0

    page = client.get(response.headers["Location"]).get_data(as_text=True)
    assert reference in page
    assert "Demo claim submitted" in page
    assert "Toyota Yaris" in page            # summary is shown
    assert f"/claims/{reference}" in page    # link to view the claim
    assert "UTC" in page                     # submission date is shown


# ----- 2. Empty form submission ---------------------------------------------
def test_empty_submission_is_rejected(client, app):
    before = count_claims(app, client)
    response = client.post("/claims/new", data={"csrf_token": TEST_CSRF_TOKEN})
    page = response.get_data(as_text=True)

    assert response.status_code == 422
    assert "16 fields need attention" in page
    assert "Please enter your full name." in page
    assert "Please choose the type of incident." in page
    assert count_claims(app, client) == before       # nothing saved


def test_invalid_submission_keeps_the_users_answers(client, valid_form):
    valid_form["email"] = "broken"
    page = submit(client, valid_form).get_data(as_text=True)
    assert 'value="Jamie Example"' in page
    assert "1 field needs attention" in page


# ----- 3. Invalid email -------------------------------------------------------
def test_invalid_email_is_rejected(client, app, valid_form):
    before = count_claims(app, client)
    valid_form["email"] = "jamie-at-example.com"
    response = submit(client, valid_form)
    assert response.status_code == 422
    assert "Please enter a valid email address" in response.get_data(as_text=True)
    assert count_claims(app, client) == before


# ----- 4. Invalid incident date --------------------------------------------
def test_invalid_incident_date_is_rejected(client, valid_form):
    valid_form["incident_date"] = "2026-02-30"
    response = submit(client, valid_form)
    assert response.status_code == 422
    assert "Please enter a valid date" in response.get_data(as_text=True)


# ----- 5. Future incident date ----------------------------------------------
def test_future_incident_date_is_rejected(client, valid_form):
    valid_form["incident_date"] = (local_today() + timedelta(days=1)).isoformat()
    response = submit(client, valid_form)
    assert response.status_code == 422
    assert "cannot be in the future" in response.get_data(as_text=True)


# ----- 5b. The form page limits the date and suggests vehicles -------------
def test_form_date_picker_allows_only_the_last_12_months(client):
    page = client.get("/claims/new").get_data(as_text=True)
    today = local_today()
    oldest = today - timedelta(days=365)
    assert f'min="{oldest.isoformat()}" max="{today.isoformat()}"' in page


def test_very_old_incident_date_is_rejected(client, valid_form):
    valid_form["incident_date"] = "1111-04-22"
    response = submit(client, valid_form)
    assert response.status_code == 422
    assert "last 12 months" in response.get_data(as_text=True)


def test_form_suggests_makes_and_models(client):
    import json
    import re
    page = client.get("/claims/new").get_data(as_text=True)
    assert '<option value="Land Rover">' in page
    found = re.search(r'<script type="application/json" id="vehicle-models-data">(.*?)</script>', page)
    assert found, "model suggestions are missing from the page"
    models = json.loads(found.group(1))
    assert "Land Cruiser" in models["Toyota"]
    assert "Patrol" in models["Nissan"]


def test_any_make_and_model_can_still_be_typed(client, app, valid_form):
    valid_form["vehicle_make"] = "Lada"
    valid_form["vehicle_model"] = "Niva"
    response = submit(client, valid_form)
    assert response.status_code in (302, 303)


# ----- 6. Invalid phone number ----------------------------------------------
def test_invalid_phone_is_rejected(client, valid_form):
    valid_form["phone"] = "call me maybe"
    response = submit(client, valid_form)
    assert response.status_code == 422
    assert "Please enter a valid phone number" in response.get_data(as_text=True)


# ----- 7. Duplicate claim reference handling --------------------------------
def test_duplicate_reference_is_retried(app, valid_form):
    """Force the generator to return an EXISTING reference first."""
    existing_reference = DEMO_CLAIMS[0]["reference"]
    references_to_return = [existing_reference, "CF-2026-NEWREF"]

    def fake_generator():
        return references_to_return.pop(0)

    clean_data = {key: value for key, value in valid_form.items() if key != "csrf_token"}
    clean_data.update({"other_vehicle_involved": 1, "anyone_injured": 0, "police_reported": 1,
                       "police_report_reference": None, "cover_type": "comprehensive",
                       "responsibility": "other_driver"})

    with app.app_context():
        new_reference = database.create_claim(clean_data, reference_generator=fake_generator)
        assert new_reference == "CF-2026-NEWREF"
        # The original demo claim was NOT overwritten.
        assert database.get_claim_by_reference(existing_reference)["is_demo"] == 1


def test_gives_up_after_repeated_duplicates(app, valid_form):
    clean_data = {key: value for key, value in valid_form.items() if key != "csrf_token"}
    clean_data.update({"other_vehicle_involved": 1, "anyone_injured": 0, "police_reported": 1,
                       "police_report_reference": None, "cover_type": "comprehensive",
                       "responsibility": "other_driver"})
    with app.app_context():
        with pytest.raises(database.ReferenceGenerationError):
            database.create_claim(clean_data, reference_generator=lambda: DEMO_CLAIMS[0]["reference"])


def test_database_itself_rejects_duplicate_references(database_path, app):
    """Even if the Python code had a bug, the UNIQUE constraint protects us."""
    connection = sqlite3.connect(database_path)
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            "UPDATE claims SET reference = ? WHERE reference = ?",
            (DEMO_CLAIMS[0]["reference"], DEMO_CLAIMS[1]["reference"]),
        )
    connection.close()


# ----- 8. Tracking an existing reference ------------------------------------
def test_tracking_existing_reference(client):
    response = client.get("/track?reference=cf-demo-b2002")   # lowercase on purpose
    page = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "CF-DEMO-B2002" in page
    # B2002 is waiting for the customer, so its timeline is paused and the
    # reason the claims team gave is shown at the top.
    assert 'timeline__step--paused' in page
    assert "Waiting for your information" in page
    assert "photos" in page
    assert "Simulated demonstration statuses" in page


# ----- 9. Tracking a nonexistent reference ----------------------------------
def test_tracking_nonexistent_reference(client):
    response = client.get("/track?reference=CF-2026-ZZZZZZ")
    page = response.get_data(as_text=True)
    assert response.status_code == 404
    assert "No claim was found with reference CF-2026-ZZZZZZ" in page


def test_tracking_badly_formatted_reference(client):
    response = client.get("/track?reference=' OR 1=1 --")
    assert response.status_code == 400
    assert "doesn&#39;t look like a ClaimFlow reference" in response.get_data(as_text=True)


def test_detail_page_for_unknown_reference_is_404(client):
    assert client.get("/claims/CF-2026-ZZZZZZ").status_code == 404


# ----- 10. Changing a demo claim status -------------------------------------
def test_admin_can_change_status(client, app):
    reference = "CF-DEMO-E5005"
    response = client.post(f"/admin/claims/{reference}/status",
                           data={"csrf_token": TEST_CSRF_TOKEN, "status": "documents_check"})
    assert response.status_code == 303

    with as_visitor(app, client):
        claim = database.get_claim_by_reference(reference)
        history = database.get_status_history(claim["id"])
    assert claim["status"] == "documents_check"
    assert history[-1]["status"] == "documents_check"

    page = client.get("/admin").get_data(as_text=True)
    assert f"Claim {reference} is now" in page   # success message shown

    tracked = client.get(f"/track?reference={reference}").get_data(as_text=True)
    assert 'aria-current="step"' in tracked


def test_admin_rejects_invalid_status(client, app):
    response = client.post("/admin/claims/CF-DEMO-E5005/status",
                           data={"csrf_token": TEST_CSRF_TOKEN, "status": "approved"})
    assert response.status_code == 303
    with app.app_context():
        assert database.get_claim_by_reference("CF-DEMO-E5005")["status"] == "submitted"
    assert "not a valid demo status" in client.get("/admin").get_data(as_text=True)


# ----- 11. Dashboard statistics update correctly ----------------------------
def test_dashboard_statistics_update(client, valid_form):
    before = client.get("/api/stats").get_json()
    before_counts = {item["key"]: item["count"] for item in before["statuses"]}

    submit(client, valid_form)
    client.post("/admin/claims/CF-DEMO-E5005/status",
                data={"csrf_token": TEST_CSRF_TOKEN, "status": "awaiting_information",
                      "note": "Please send a photo of the damage."})

    after = client.get("/api/stats").get_json()
    after_counts = {item["key"]: item["count"] for item in after["statuses"]}

    assert after["total"] == before["total"] + 1
    # +1 new submission, -1 because E5005 moved away from "submitted"
    assert after_counts["submitted"] == before_counts["submitted"]
    assert after_counts["awaiting_information"] == before_counts["awaiting_information"] + 1

    page = client.get("/").get_data(as_text=True)
    assert f'data-stat="total">{after["total"]}<' in page


# ----- 12. Records survive an application restart ---------------------------
def test_records_persist_after_restart(database_path, valid_form):
    first_app = create_app({"TESTING": True, "DATABASE_PATH": database_path})
    first_client = make_client(first_app)
    response = submit(first_client, valid_form)
    reference = response.headers["Location"].split("/")[2]
    total_before_restart = count_claims(first_app, first_client)
    with first_client.session_transaction() as session:
        sandbox_id = session["sandbox_id"]

    # "Restart": build a completely new app pointing at the same database file.
    # The same visitor comes back with the same cookie.
    restarted_app = create_app({"TESTING": True, "DATABASE_PATH": database_path})
    returning_client = make_client(restarted_app)
    with returning_client.session_transaction() as session:
        session["sandbox_id"] = sandbox_id
    assert count_claims(restarted_app, returning_client) == total_before_restart   # nothing lost
    page = returning_client.get(f"/claims/{reference}").get_data(as_text=True)
    assert "Toyota" in page


# ----- Extra: demo data, empty state, search and filter ---------------------
def test_empty_database_shows_empty_state(empty_client):
    page = empty_client.get("/").get_data(as_text=True)
    assert "No claims yet" in page
    assert "No claims in the database" in empty_client.get("/claims").get_data(as_text=True)


def test_clear_and_reset_demo_data(client, app, valid_form):
    submit(client, valid_form)
    client.post("/admin/clear", data={"csrf_token": TEST_CSRF_TOKEN})
    assert count_claims(app, client) == 0

    client.post("/admin/reset-demo", data={"csrf_token": TEST_CSRF_TOKEN})
    assert count_claims(app, client) == len(DEMO_CLAIMS)


def test_search_and_filter(client):
    page = client.get("/claims?q=b20").get_data(as_text=True)
    assert "CF-DEMO-B2002" in page and "CF-DEMO-A1001" not in page

    page = client.get("/claims?status=closed").get_data(as_text=True)
    assert "CF-DEMO-A1001" in page and "CF-DEMO-B2002" not in page

    page = client.get("/claims?q=NOTHING").get_data(as_text=True)
    assert "No matching claims" in page


def test_api_status_does_not_leak_personal_data(client):
    data = client.get("/api/claims/CF-DEMO-A1001/status").get_json()
    assert data["status"] == "closed" and data["simulated"] is True
    assert "email" not in data and "full_name" not in data
    assert client.get("/api/claims/CF-2026-ZZZZZZ/status").status_code == 404


def test_detail_page_masks_customer_details(client):
    page = client.get("/claims/CF-DEMO-A1001").get_data(as_text=True)
    assert "alex.demo@example.com" not in page
    assert "a***@example.com" in page


# ----- Extra: security --------------------------------------------------------
def test_post_without_csrf_token_is_refused(app, valid_form):
    del valid_form["csrf_token"]
    response = app.test_client().post("/claims/new", data=valid_form)
    assert response.status_code == 400


def test_user_text_is_escaped_not_executed(client, app, valid_form):
    valid_form["description"] = "<script>alert('hacked')</script> then the car was dented."
    response = submit(client, valid_form)
    page = client.get(response.headers["Location"].replace("/submitted", "")).get_data(as_text=True)
    assert "<script>alert" not in page
    assert "&lt;script&gt;" in page


def test_sql_injection_in_search_is_harmless(client, app):
    client.get("/claims?q=' OR '1'='1")
    client.get("/claims?q='; DROP TABLE claims; --")
    assert count_claims(app, client) == len(DEMO_CLAIMS)   # table still there, nothing changed


def test_security_headers_present(client):
    response = client.get("/")
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]
    assert response.headers["X-Frame-Options"] == "DENY"


def test_database_file_is_not_served(client):
    assert client.get("/database/claimflow.db").status_code == 404
    assert client.get("/static/../database/claimflow.db").status_code == 404


def test_reset_demo_redirect_only_allows_known_pages(empty_client):
    response = empty_client.post("/admin/reset-demo",
                                 data={"csrf_token": TEST_CSRF_TOKEN, "return_to": "dashboard"})
    assert response.headers["Location"] == "/"
    response = empty_client.post("/admin/reset-demo",
                                 data={"csrf_token": TEST_CSRF_TOKEN, "return_to": "https://evil.example"})
    assert response.headers["Location"] == "/admin"
