"""
test_validation.py - Unit tests for validation.py and claim_helpers.py.

"Unit tests" test one small piece in isolation: here, plain functions with no
web server or database involved.
"""

from datetime import date

from claim_helpers import (
    REFERENCE_ALPHABET, build_claim_summary, build_timeline, generate_claim_reference,
    mask_email, mask_name, normalise_reference,
)
from validation import check_incident_date, validate_claim_form, validate_reference

FIXED_TODAY = date(2026, 6, 15)


def form_with(valid_form, **changes):
    """Copy the valid form and change some fields."""
    form = dict(valid_form)
    form.update(changes)
    return form


# ----- validate_claim_form --------------------------------------------------
def test_valid_form_has_no_errors(valid_form):
    clean_data, errors = validate_claim_form(valid_form)
    assert errors == {}
    # Values are tidied up for the database:
    assert clean_data["vehicle_registration"] == "DEMO 123"   # uppercased
    assert clean_data["other_vehicle_involved"] == 1           # "yes" -> 1
    assert clean_data["anyone_injured"] == 0                   # "no"  -> 0


def test_empty_form_reports_every_required_field():
    _, errors = validate_claim_form({})
    expected_fields = {
        "full_name", "email", "phone", "incident_date", "incident_time",
        "incident_location", "incident_type", "description", "vehicle_make",
        "vehicle_model", "vehicle_registration", "other_vehicle_involved",
        "anyone_injured", "police_reported", "cover_type", "responsibility",
    }
    assert set(errors) == expected_fields


def test_whitespace_only_counts_as_empty(valid_form):
    _, errors = validate_claim_form(form_with(valid_form, full_name="    "))
    assert errors["full_name"] == "Please enter your full name."


def test_invalid_emails_are_rejected(valid_form):
    for bad_email in ["not-an-email", "a@b", "two@@example.com", "spaces in@example.com", "@example.com"]:
        _, errors = validate_claim_form(form_with(valid_form, email=bad_email))
        assert "email" in errors, bad_email


def test_invalid_phone_numbers_are_rejected(valid_form):
    for bad_phone in ["12345", "phone-number", "+44 7700 900123 ext 5", "1234567890123456"]:
        _, errors = validate_claim_form(form_with(valid_form, phone=bad_phone))
        assert "phone" in errors, bad_phone


def test_valid_phone_formats_are_accepted(valid_form):
    for good_phone in ["+44 7700 900123", "(020) 7946 0000", "974-5555-0101", "5551234"]:
        _, errors = validate_claim_form(form_with(valid_form, phone=good_phone))
        assert "phone" not in errors, good_phone


def test_impossible_and_malformed_dates_are_rejected():
    for bad_date in ["2026-02-30", "2026-13-01", "15/06/2026", "yesterday", "2026-6-1x"]:
        message = check_incident_date(bad_date, today=FIXED_TODAY)
        assert message == "Please enter a valid date (YYYY-MM-DD).", bad_date


def test_future_date_is_rejected():
    assert check_incident_date("2026-06-16", today=FIXED_TODAY) == "The incident date cannot be in the future."


def test_today_is_accepted():
    assert check_incident_date("2026-06-15", today=FIXED_TODAY) is None


def test_dates_older_than_a_year_are_rejected():
    assert "12 months" in check_incident_date("2025-06-01", today=FIXED_TODAY)


def test_description_length_limits(valid_form):
    _, errors = validate_claim_form(form_with(valid_form, description="Too short"))
    assert "at least 20" in errors["description"]

    _, errors = validate_claim_form(form_with(valid_form, description="x" * 1001))
    assert "1000 characters or fewer" in errors["description"]

    _, errors = validate_claim_form(form_with(valid_form, description="x" * 1000))
    assert "description" not in errors


def test_values_not_in_the_dropdowns_are_rejected(valid_form):
    """Someone bypassing the form could send anything; the server must refuse."""
    _, errors = validate_claim_form(form_with(
        valid_form,
        incident_type="hovercraft_crash",
        anyone_injured="maybe",
        incident_time="25:99",
        vehicle_registration="<script>",
    ))
    assert set(errors) == {"incident_type", "anyone_injured", "incident_time", "vehicle_registration"}


def test_names_with_digits_are_rejected_but_accents_are_fine(valid_form):
    _, errors = validate_claim_form(form_with(valid_form, full_name="R2D2"))
    assert "full_name" in errors
    _, errors = validate_claim_form(form_with(valid_form, full_name="Zoë O'Brien-Núñez"))
    assert "full_name" not in errors


# ----- Claim references -------------------------------------------------------
def test_generated_reference_format():
    reference = generate_claim_reference(current_year=2026)
    prefix, year, random_part = reference.split("-")
    assert prefix == "CF" and year == "2026"
    assert len(random_part) == 6
    assert all(character in REFERENCE_ALPHABET for character in random_part)
    assert validate_reference(reference) == (reference, None)


def test_generated_references_are_almost_always_different():
    """References are random, so a repeat is rare but POSSIBLE.

    The first version of this test demanded 1000 unique references and failed
    once during development: a genuine 1-in-~1800 collision. That is exactly
    why database.create_claim retries when a reference is already taken (see
    test_duplicate_reference_is_retried). Here we only require that repeats
    are rare; 3 or more repeats in 1000 would mean the generator is broken.
    """
    references = {generate_claim_reference() for _ in range(1000)}
    assert len(references) >= 998


def test_reference_input_is_normalised():
    assert normalise_reference("  cf-2026-abc123 ") == "CF-2026-ABC123"
    assert validate_reference("cf-demo-a1001") == ("CF-DEMO-A1001", None)
    _, error = validate_reference("DROP TABLE claims")
    assert error is not None


# ----- Display helpers --------------------------------------------------------
def test_masking_helpers():
    assert mask_name("Alex Morgan") == "A*** M***"
    assert mask_email("alex.morgan@example.com") == "a***@example.com"


def test_summary_mentions_key_facts(valid_form):
    clean_data, _ = validate_claim_form(valid_form)
    summary = build_claim_summary(clean_data)
    assert "Toyota Yaris" in summary
    assert "DEMO 123" in summary
    assert "Another vehicle was involved." in summary
    assert "No injuries were reported." in summary


def test_timeline_states():
    history = [
        {"status": "submitted", "changed_at": "2026-06-01T10:00:00+00:00"},
        {"status": "documents_check", "changed_at": "2026-06-02T10:00:00+00:00"},
    ]
    steps = build_timeline("documents_check", history)
    assert [step["state"] for step in steps] == ["complete", "current", "upcoming", "upcoming", "upcoming"]
    assert steps[1]["reached_at"] == "02 Jun 2026, 10:00 UTC"
    assert steps[2]["reached_at"] is None
