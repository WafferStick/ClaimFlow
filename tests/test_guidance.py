"""
test_guidance.py - Tests for the "what happens next" guidance.

These are the parts an insurance professional would check first: which
insurer usually handles the claim, which documents to prepare, the 72-hour
notice reminder, and how a paused or declined claim is shown.
"""

from datetime import timedelta

from claim_helpers import local_today

import pytest

from claim_helpers import (
    build_timeline, claim_route, documents_checklist, reported_late, status_notice,
)
from conftest import TEST_CSRF_TOKEN
from validation import validate_claim_form, validate_status_note


# ----- Which insurer usually handles the claim ------------------------------
@pytest.mark.parametrize("cover, responsibility, expected_title", [
    ("comprehensive", "other_driver", "Claim from the other driver's insurer"),
    ("third_party", "other_driver", "Claim from the other driver's insurer"),
    ("comprehensive", "me", "Claim from your own insurer"),
    ("third_party", "me", "Your policy covers the other people, not your car"),
    ("comprehensive", "no_one_else", "Claim from your own insurer"),
    ("third_party", "no_one_else", "Probably not covered by third-party cover"),
    ("comprehensive", "undecided", "Wait for the official report"),
    ("not_sure", "me", "Check your policy first"),
])
def test_claim_route(cover, responsibility, expected_title):
    assert claim_route(cover, responsibility)["title"] == expected_title


def test_claim_route_mentions_recovery_only_for_comprehensive():
    assert "recover" in claim_route("comprehensive", "other_driver")["text"]
    assert "recover" not in claim_route("third_party", "other_driver")["text"]


def test_claim_route_is_none_for_old_claims_without_answers():
    assert claim_route(None, None) is None


# ----- Documents checklist ---------------------------------------------------
def test_checklist_for_a_collision_with_injuries():
    items = documents_checklist({"police_reported": 1, "incident_type": "collision_vehicle",
                                 "responsibility": "other_driver", "anyone_injured": 1})
    text = " ".join(items)
    assert "report" in items[0]
    assert "repair permit" in text
    assert "other driver's details" in text
    assert "Medical reports" in text


def test_checklist_asks_to_report_first_when_not_reported():
    items = documents_checklist({"police_reported": 0, "incident_type": "parking"})
    assert items[0].startswith("Report the accident")


def test_checklist_for_theft_has_no_repair_permit():
    text = " ".join(documents_checklist({"police_reported": 1, "incident_type": "theft"}))
    assert "repair permit" not in text
    assert "keys" in text


# ----- 72-hour reminder ------------------------------------------------------
def test_reported_late():
    # 10:00 in Qatar is 07:00 UTC, so 72 hours later is 07:00 UTC on the 4th.
    claim = {"incident_date": "2026-06-01", "incident_time": "10:00"}
    assert not reported_late({**claim, "submitted_at": "2026-06-04T06:59:00+00:00"})
    assert reported_late({**claim, "submitted_at": "2026-06-04T07:01:00+00:00"})


def test_reported_late_never_crashes_on_missing_data():
    assert reported_late({}) is False


# ----- Paused and declined timelines ----------------------------------------
HISTORY = [
    {"status": "submitted", "changed_at": "2026-06-01T10:00:00+00:00"},
    {"status": "documents_check", "changed_at": "2026-06-02T10:00:00+00:00"},
]


def test_timeline_pauses_at_the_last_step_reached():
    history = HISTORY + [{"status": "awaiting_information", "changed_at": "2026-06-03T10:00:00+00:00",
                          "note": "Please send the report number."}]
    states = [step["state"] for step in build_timeline("awaiting_information", history)]
    assert states == ["complete", "paused", "upcoming", "upcoming", "upcoming"]


def test_declined_timeline_stops_and_skips_the_rest():
    history = HISTORY + [{"status": "declined", "changed_at": "2026-06-03T10:00:00+00:00"}]
    states = [step["state"] for step in build_timeline("declined", history)]
    assert states == ["complete", "stopped", "skipped", "skipped", "skipped"]


def test_closed_claim_is_complete_everywhere():
    states = [step["state"] for step in build_timeline("closed", HISTORY)]
    assert states == ["complete"] * 5


def test_status_notice_shows_the_latest_reason():
    history = HISTORY + [
        {"status": "awaiting_information", "changed_at": "2026-06-03T10:00:00+00:00", "note": "Old reason"},
        {"status": "documents_check", "changed_at": "2026-06-04T10:00:00+00:00"},
        {"status": "awaiting_information", "changed_at": "2026-06-05T10:00:00+00:00", "note": "New reason"},
    ]
    notice = status_notice("awaiting_information", history)
    assert notice["kind"] == "waiting" and notice["text"] == "New reason"
    assert status_notice("inspection", history) is None


# ----- Validation of the new questions --------------------------------------
def test_report_reference_is_optional_but_checked(valid_form):
    valid_form["police_report_reference"] = ""
    clean, errors = validate_claim_form(valid_form)
    assert errors == {} and clean["police_report_reference"] is None

    valid_form["police_report_reference"] = "<script>"
    _, errors = validate_claim_form(valid_form)
    assert "police_report_reference" in errors

    valid_form["police_report_reference"] = "A" * 31
    _, errors = validate_claim_form(valid_form)
    assert "police_report_reference" in errors


def test_unknown_cover_type_is_rejected(valid_form):
    valid_form["cover_type"] = "gold"
    _, errors = validate_claim_form(valid_form)
    assert "cover_type" in errors


def test_status_note_needed_to_pause_or_decline():
    assert validate_status_note("declined", "")[1] is not None
    assert validate_status_note("awaiting_information", "short")[1] is not None
    assert validate_status_note("inspection", "")[1] is None
    assert validate_status_note("declined", "Not covered by a third-party policy.")[1] is None
    assert validate_status_note("inspection", "x" * 301)[1] is not None


# ----- Pages -----------------------------------------------------------------
def test_confirmation_shows_route_checklist_and_safety_messages(client, valid_form):
    valid_form["anyone_injured"] = "yes"
    valid_form["incident_date"] = (local_today() - timedelta(days=5)).isoformat()
    page = client.post("/claims/new", data=valid_form, follow_redirects=True).get_data(as_text=True)
    assert "Claim from the other driver" in page
    assert "Documents your insurer will usually ask for" in page
    assert "call 999" in page
    assert "more than 72 hours" in page
    assert "Don't admit fault" in page


def test_confirmation_has_no_late_warning_for_a_recent_claim(client, valid_form):
    valid_form["incident_date"] = local_today().isoformat()
    valid_form["incident_time"] = "00:00"
    page = client.post("/claims/new", data=valid_form, follow_redirects=True).get_data(as_text=True)
    assert "more than 72 hours" not in page
    assert "call 999" not in page


def test_admin_cannot_decline_without_a_reason(client, app):
    import database
    client.post("/admin/claims/CF-DEMO-E5005/status",
                data={"csrf_token": TEST_CSRF_TOKEN, "status": "declined", "note": ""})
    with app.app_context():
        assert database.get_claim_by_reference("CF-DEMO-E5005")["status"] == "submitted"

    reason = "Weather damage is not covered by third-party cover."
    client.post("/admin/claims/CF-DEMO-E5005/status",
                data={"csrf_token": TEST_CSRF_TOKEN, "status": "declined", "note": reason})
    page = client.get("/track?reference=CF-DEMO-E5005").get_data(as_text=True)
    assert "This claim was declined" in page
    assert reason in page
    assert "timeline__step--stopped" in page
