"""
test_complaints.py - Tests for making, viewing and answering complaints.

Complaints are kept separate from claims (IAIS ICP 19.11): each has its own
reference, is answered with reasons, and is counted by cause.
"""

import database
from conftest import TEST_CSRF_TOKEN


def complaint_form(**changes):
    form = {
        "csrf_token": TEST_CSRF_TOKEN,
        "full_name": "Jamie Example",
        "email": "jamie@example.com",
        "claim_reference": "CF-DEMO-B2002",
        "category": "delay",
        "details": "I sent the photos a week ago and have heard nothing since.",
    }
    form.update(changes)
    return form


def test_complaint_form_prefills_the_claim(client):
    page = client.get("/complaints/new?claim=cf-demo-d4004").get_data(as_text=True)
    assert 'value="CF-DEMO-D4004"' in page


def test_valid_complaint_is_saved_and_shown(client, app):
    response = client.post("/complaints/new", data=complaint_form(), follow_redirects=True)
    page = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Your demo complaint was received." in page
    assert "Not answered yet" in page
    assert "J*** E***" in page          # the name is masked on the status page
    with app.app_context():
        counts = database.get_complaint_counts()
    assert counts["total"] == 3 and counts["received"] == 2


def test_complaint_without_claim_reference_is_allowed(client):
    response = client.post("/complaints/new", data=complaint_form(claim_reference=""),
                           follow_redirects=True)
    assert "Not linked to a claim" in response.get_data(as_text=True)


def test_invalid_complaint_is_rejected_and_kept(client, app):
    response = client.post("/complaints/new", data=complaint_form(
        details="Too short", category="angry", claim_reference="CF-2026-NOPE99"))
    page = response.get_data(as_text=True)
    assert response.status_code == 422
    assert "3 fields need attention" in page
    assert "Too short" in page               # the answer is kept
    with app.app_context():
        assert database.get_complaint_counts()["total"] == 2


def test_complaint_needs_csrf_token(client):
    form = complaint_form()
    del form["csrf_token"]
    assert client.post("/complaints/new", data=form).status_code == 400


def test_unknown_complaint_is_404(client):
    assert client.get("/complaints/CP-2026-ZZZZZZ").status_code == 404
    assert client.get("/complaints/not-a-reference").status_code == 404


def test_answering_a_complaint_needs_a_response(client, app):
    reference = "CP-DEMO-X9001"
    client.post(f"/admin/complaints/{reference}/resolve",
                data={"csrf_token": TEST_CSRF_TOKEN, "response": ""})
    with app.app_context():
        assert database.get_complaint_by_reference(reference)["status"] == "received"

    answer = "Sorry for the delay. Your photos were received and the inspection is booked."
    response = client.post(f"/admin/complaints/{reference}/resolve",
                           data={"csrf_token": TEST_CSRF_TOKEN, "response": answer})
    assert response.status_code == 303
    page = client.get(f"/complaints/{reference}").get_data(as_text=True)
    assert answer in page
    assert "Answered" in page


def test_admin_lists_complaints_with_counts_by_cause(client):
    page = client.get("/admin").get_data(as_text=True)
    assert "CP-DEMO-X9001" in page and "CP-DEMO-X9002" in page
    assert "The claim is taking too long: 1" in page


def test_user_text_in_complaints_is_escaped(client):
    response = client.post("/complaints/new", data=complaint_form(
        details="<script>alert('hi')</script> nothing has happened for weeks"), follow_redirects=True)
    page = response.get_data(as_text=True)
    assert "<script>alert" not in page
    assert "&lt;script&gt;" in page


def test_reset_restores_demo_complaints(client, app):
    client.post("/complaints/new", data=complaint_form())
    client.post("/admin/reset-demo", data={"csrf_token": TEST_CSRF_TOKEN})
    with app.app_context():
        assert database.get_complaint_counts()["total"] == 2
