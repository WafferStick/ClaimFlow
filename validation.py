"""
validation.py - Checks every claim submission on the SERVER.

Why validate here if JavaScript already checks the form?
    JavaScript runs in the user's browser, and the user controls their browser.
    They can switch JavaScript off, or send data straight to our server with a
    tool like curl, skipping the form entirely. So the server must NEVER trust
    incoming data. JavaScript validation is for convenience (instant feedback);
    Python validation is for safety.

How it works:
    validate_claim_form(form) returns two things:
      * clean_data - tidied-up values ready for the database
      * errors     - a dictionary {field_name: "message"}; empty means valid
"""

import re
from datetime import datetime, timedelta

from claim_helpers import (
    COMPLAINT_CATEGORIES, COVER_TYPES, INCIDENT_TYPES, REASON_REQUIRED_STATUSES,
    RESPONSIBILITY_OPTIONS, STATUS_LABELS, local_today, normalise_reference,
)

# ---------------------------------------------------------------------------
# Limits. Defined once so the HTML, JavaScript and Python agree.
# ---------------------------------------------------------------------------
NAME_MAX_LENGTH = 100
EMAIL_MAX_LENGTH = 254          # the longest email address the standards allow
LOCATION_MAX_LENGTH = 150
DESCRIPTION_MIN_LENGTH = 20
DESCRIPTION_MAX_LENGTH = 1000
VEHICLE_TEXT_MAX_LENGTH = 50
REGISTRATION_MAX_LENGTH = 10
MAX_INCIDENT_AGE_DAYS = 365     # demo rule: incidents must be reported within a year
REPORT_REFERENCE_MAX_LENGTH = 30
COMPLAINT_DETAILS_MIN_LENGTH = 20
COMPLAINT_DETAILS_MAX_LENGTH = 1000
STATUS_NOTE_MIN_LENGTH = 10
STATUS_NOTE_MAX_LENGTH = 300

# ---------------------------------------------------------------------------
# Regular expressions ("regex"): patterns that text must match.
# ---------------------------------------------------------------------------
# Email: something@something.something - no spaces, exactly one @.
# (Perfect email validation is famously hard; this catches real mistakes.)
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")

# Phone: optional leading +, then digits, spaces, hyphens or brackets.
PHONE_PATTERN = re.compile(r"^\+?[0-9 ()\-]+$")
PHONE_MIN_DIGITS = 7
PHONE_MAX_DIGITS = 15           # the international maximum

# Time: HH:MM in 24-hour format, 00:00 to 23:59.
TIME_PATTERN = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")

# Registration: letters, digits, spaces and hyphens only.
REGISTRATION_PATTERN = re.compile(r"^[A-Z0-9 \-]+$")

# Claim reference, e.g. CF-2026-7KQ4MX (or a demo one like CF-DEMO-A1001).
REFERENCE_PATTERN = re.compile(r"^CF-[A-Z0-9]{4}-[A-Z0-9]{5,6}$")

# Complaint reference, e.g. CP-2026-7KQ4MX (or a demo one like CP-DEMO-X9001).
COMPLAINT_REFERENCE_PATTERN = re.compile(r"^CP-[A-Z0-9]{4}-[A-Z0-9]{5,6}$")

# Police / Traffic Department report number: letters, digits, spaces, / and -.
# Formats differ, so this only blocks characters no report number would use.
REPORT_REFERENCE_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9 /\-]*$")

YES_NO_FIELDS = {
    "other_vehicle_involved": "Please tell us whether another vehicle was involved.",
    "anyone_injured": "Please tell us whether anyone was injured.",
    "police_reported": "Please tell us whether the accident was reported to the police or Traffic Department.",
}

# Questions with more than two answers: field name -> (allowed answers, message).
CHOICE_FIELDS = {
    "cover_type": (COVER_TYPES, "Please tell us what kind of cover the policy has."),
    "responsibility": (RESPONSIBILITY_OPTIONS, "Please tell us who was found responsible."),
}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def get_text(form, field_name):
    """Read a field and strip surrounding spaces. Missing fields become ''."""
    value = form.get(field_name, "")
    if not isinstance(value, str):
        return ""
    return value.strip()


def collapse_spaces(text):
    """'Toyota    Corolla' -> 'Toyota Corolla'."""
    return " ".join(text.split())


def count_digits(text):
    """How many 0-9 characters are in the text?"""
    return sum(1 for character in text if character.isdigit())


def is_valid_name(name):
    """Allow letters (any language), spaces, hyphens, apostrophes and full stops."""
    has_a_letter = any(character.isalpha() for character in name)
    only_allowed = all(character.isalpha() or character in " -'." for character in name)
    return has_a_letter and only_allowed


# ---------------------------------------------------------------------------
# Individual field validators. Each returns an error message, or None if OK.
# ---------------------------------------------------------------------------
def check_full_name(value):
    if not value:
        return "Please enter your full name."
    if len(value) < 2:
        return "Your name must be at least 2 characters long."
    if len(value) > NAME_MAX_LENGTH:
        return f"Your name must be {NAME_MAX_LENGTH} characters or fewer."
    if not is_valid_name(value):
        return "Your name can only contain letters, spaces, hyphens and apostrophes."
    return None


def check_email(value):
    if not value:
        return "Please enter your email address."
    if len(value) > EMAIL_MAX_LENGTH:
        return "That email address is too long."
    if not EMAIL_PATTERN.match(value):
        return "Please enter a valid email address, for example name@example.com."
    return None


def check_phone(value):
    if not value:
        return "Please enter your phone number."
    digits = count_digits(value)
    if not PHONE_PATTERN.match(value) or digits < PHONE_MIN_DIGITS or digits > PHONE_MAX_DIGITS:
        return (
            f"Please enter a valid phone number ({PHONE_MIN_DIGITS}-{PHONE_MAX_DIGITS} digits; "
            "you may use +, spaces, hyphens and brackets)."
        )
    return None


def check_incident_date(value, today=None):
    """Must be a real calendar date, not in the future, and within the last year.

    `today` is a parameter so tests can pretend it is any day they like.
    By default it is today in Qatar, not on the server: the server runs on UTC,
    so for three hours after midnight in Doha it would call today's date
    "the future" and reject it.
    """
    if today is None:
        today = local_today()
    if not value:
        return "Please enter the date of the incident."
    try:
        # strptime rejects impossible dates such as 2026-02-30.
        incident_day = datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return "Please enter a valid date (YYYY-MM-DD)."
    if incident_day > today:
        return "The incident date cannot be in the future."
    if incident_day < today - timedelta(days=MAX_INCIDENT_AGE_DAYS):
        return "This demo only accepts incidents from the last 12 months."
    return None


def check_incident_time(value):
    if not value:
        return "Please enter the approximate time of the incident."
    if not TIME_PATTERN.match(value):
        return "Please enter a valid time in 24-hour format (HH:MM)."
    return None


def check_location(value):
    if not value:
        return "Please describe where the incident happened."
    if len(value) < 3:
        return "Please give a little more detail about the location."
    if len(value) > LOCATION_MAX_LENGTH:
        return f"The location must be {LOCATION_MAX_LENGTH} characters or fewer."
    return None


def check_incident_type(value):
    if not value:
        return "Please choose the type of incident."
    if value not in INCIDENT_TYPES:
        # Someone sent a value that isn't in our dropdown.
        return "Please choose a valid incident type from the list."
    return None


def check_description(value):
    if not value:
        return "Please describe what happened."
    if len(value) < DESCRIPTION_MIN_LENGTH:
        return f"Please write at least {DESCRIPTION_MIN_LENGTH} characters so the summary is useful."
    if len(value) > DESCRIPTION_MAX_LENGTH:
        return (
            f"The description must be {DESCRIPTION_MAX_LENGTH} characters or fewer "
            f"(currently {len(value)})."
        )
    return None


def check_vehicle_text(value, label):
    if not value:
        return f"Please enter the vehicle {label}."
    if len(value) > VEHICLE_TEXT_MAX_LENGTH:
        return f"The vehicle {label} must be {VEHICLE_TEXT_MAX_LENGTH} characters or fewer."
    return None


def check_registration(value):
    if not value:
        return "Please enter the vehicle registration."
    if len(value) < 2 or len(value) > REGISTRATION_MAX_LENGTH:
        return f"The registration must be between 2 and {REGISTRATION_MAX_LENGTH} characters."
    if not REGISTRATION_PATTERN.match(value):
        return "The registration can only contain letters, numbers, spaces and hyphens."
    return None


def check_yes_no(value, message):
    if value not in ("yes", "no"):
        return message
    return None


def check_choice(value, allowed, message):
    """The value must be one of the keys in `allowed` (a dictionary)."""
    if value not in allowed:
        return message
    return None


def check_report_reference(value):
    """Optional: people may still be waiting for the report or SMS."""
    if not value:
        return None
    if len(value) > REPORT_REFERENCE_MAX_LENGTH:
        return f"The report number must be {REPORT_REFERENCE_MAX_LENGTH} characters or fewer."
    if not REPORT_REFERENCE_PATTERN.match(value):
        return "The report number can only contain letters, numbers, spaces, / and -."
    return None


# ---------------------------------------------------------------------------
# The main function used by app.py
# ---------------------------------------------------------------------------
def validate_claim_form(form, today=None):
    """Validate a submitted claim form.

    `form` is anything that behaves like a dictionary (Flask's request.form,
    or a plain dict in tests).
    Returns (clean_data, errors).
    """
    errors = {}

    # 1. Read and tidy every value.
    full_name = collapse_spaces(get_text(form, "full_name"))
    email = get_text(form, "email").lower()
    phone = collapse_spaces(get_text(form, "phone"))
    incident_date = get_text(form, "incident_date")
    incident_time = get_text(form, "incident_time")
    incident_location = collapse_spaces(get_text(form, "incident_location"))
    incident_type = get_text(form, "incident_type")
    description = get_text(form, "description")
    vehicle_make = collapse_spaces(get_text(form, "vehicle_make"))
    vehicle_model = collapse_spaces(get_text(form, "vehicle_model"))
    vehicle_registration = collapse_spaces(get_text(form, "vehicle_registration")).upper()
    police_report_reference = collapse_spaces(get_text(form, "police_report_reference")).upper()

    # 2. Run each check. Only store an error if there is one.
    checks = {
        "full_name": check_full_name(full_name),
        "email": check_email(email),
        "phone": check_phone(phone),
        "incident_date": check_incident_date(incident_date, today),
        "incident_time": check_incident_time(incident_time),
        "incident_location": check_location(incident_location),
        "incident_type": check_incident_type(incident_type),
        "description": check_description(description),
        "vehicle_make": check_vehicle_text(vehicle_make, "make"),
        "vehicle_model": check_vehicle_text(vehicle_model, "model"),
        "vehicle_registration": check_registration(vehicle_registration),
        "police_report_reference": check_report_reference(police_report_reference),
    }
    for field_name, message in YES_NO_FIELDS.items():
        checks[field_name] = check_yes_no(get_text(form, field_name), message)
    for field_name, (allowed, message) in CHOICE_FIELDS.items():
        checks[field_name] = check_choice(get_text(form, field_name), allowed, message)

    for field_name, error_message in checks.items():
        if error_message:
            errors[field_name] = error_message

    # Answers that contradict each other. A field can be valid on its own and
    # still make no sense next to another one.
    police_reported = get_text(form, "police_reported") == "yes"
    other_vehicle_involved = get_text(form, "other_vehicle_involved")
    if other_vehicle_involved == "no" and get_text(form, "incident_type") == "collision_vehicle":
        errors.setdefault(
            "other_vehicle_involved",
            "You chose \"Collision with another vehicle\", so another vehicle was involved. "
            "Please check both answers.",
        )
    if other_vehicle_involved == "no" and get_text(form, "responsibility") == "other_driver":
        errors.setdefault(
            "responsibility",
            "You said no other vehicle was involved, so it can't be the other driver. "
            "Please check both answers.",
        )
    if not police_reported:
        # A report number only means something if the police were told.
        # The box may still hold text from before the answer changed, so drop it.
        police_report_reference = ""
        errors.pop("police_report_reference", None)

    # 3. Build the clean data (only meaningful when there are no errors).
    clean_data = {
        "full_name": full_name,
        "email": email,
        "phone": phone,
        "incident_date": incident_date,
        "incident_time": incident_time,
        "incident_location": incident_location,
        "incident_type": incident_type,
        "description": description,
        "vehicle_make": vehicle_make,
        "vehicle_model": vehicle_model,
        "vehicle_registration": vehicle_registration,
        # "yes" -> 1, anything else -> 0 (and anything else already caused an error)
        "other_vehicle_involved": 1 if get_text(form, "other_vehicle_involved") == "yes" else 0,
        "anyone_injured": 1 if get_text(form, "anyone_injured") == "yes" else 0,
        "police_reported": 1 if police_reported else 0,
        # An empty report number is stored as NULL ("not given"), not as "".
        "police_report_reference": police_report_reference or None,
        "cover_type": get_text(form, "cover_type"),
        "responsibility": get_text(form, "responsibility"),
    }
    return clean_data, errors


def validate_reference(raw_reference):
    """Check a claim reference typed into the tracking page.

    Returns (normalised_reference, error_message_or_None).
    """
    reference = normalise_reference(raw_reference)
    if not reference:
        return reference, "Please enter a claim reference."
    if not REFERENCE_PATTERN.match(reference):
        return reference, "That doesn't look like a ClaimFlow reference. It should look like CF-2026-ABC123."
    return reference, None


def validate_complaint_reference(raw_reference):
    """Like validate_reference, for complaint references (CP-...)."""
    reference = normalise_reference(raw_reference)
    if not reference or not COMPLAINT_REFERENCE_PATTERN.match(reference):
        return reference, "That doesn't look like a complaint reference. It should look like CP-2026-ABC123."
    return reference, None


# Complaint types that only make sense about a specific claim, and the claim
# statuses each one fits. A claim that is already closed or declined can't be
# "taking too long", and you can't disagree with a decision that hasn't been made.
FINISHED_CLAIM_STATUSES = ("closed", "declined")
DECIDED_CLAIM_STATUSES = ("repair_approved", "closed", "declined")
COMPLAINT_NEEDS_CLAIM = ("delay", "decision")
COMPLAINT_DETAILS_MIN_WORDS = 3


def count_words_with_letters(text):
    """Count the words that contain at least one letter (works for Arabic too)."""
    return sum(1 for word in text.split() if any(ch.isalpha() for ch in word))


def validate_complaint_form(form, get_claim):
    """Validate the complaint form.

    `get_claim` is a function that returns a claim (a dictionary) for a
    reference, or None. It's passed in (instead of importing database.py here)
    so this file stays free of database code and easy to test.
    Returns (clean_data, errors).
    """
    errors = {}
    full_name = collapse_spaces(get_text(form, "full_name"))
    email = get_text(form, "email").lower()
    category = get_text(form, "category")
    details = get_text(form, "details")
    claim_reference = normalise_reference(get_text(form, "claim_reference"))

    checks = {
        "full_name": check_full_name(full_name),
        "email": check_email(email),
        "category": check_choice(category, COMPLAINT_CATEGORIES,
                                 "Please choose what the complaint is about."),
    }
    if not details:
        checks["details"] = "Please tell us what went wrong."
    elif len(details) < COMPLAINT_DETAILS_MIN_LENGTH:
        checks["details"] = f"Please write at least {COMPLAINT_DETAILS_MIN_LENGTH} characters."
    elif len(details) > COMPLAINT_DETAILS_MAX_LENGTH:
        checks["details"] = (f"Please keep it to {COMPLAINT_DETAILS_MAX_LENGTH} characters or fewer "
                             f"(currently {len(details)}).")
    elif count_words_with_letters(details) < COMPLAINT_DETAILS_MIN_WORDS:
        checks["details"] = "Please describe what went wrong in a few words, so the insurer can look into it."

    # The claim reference is optional: a complaint can be about the service in general.
    claim = None
    if claim_reference:
        if not REFERENCE_PATTERN.match(claim_reference):
            checks["claim_reference"] = "A claim reference looks like CF-2026-ABC123. Leave it empty if you don't have one."
        else:
            claim = get_claim(claim_reference)
            if claim is None:
                checks["claim_reference"] = "We couldn't find a claim with that reference. Check it, or leave it empty."
    elif category in COMPLAINT_NEEDS_CLAIM:
        checks["claim_reference"] = "Please enter the claim reference this complaint is about."

    if claim is not None:
        # Only the person who reported the claim can complain about it.
        # (The message doesn't reveal the email on the claim.)
        if not checks["email"] and email != (claim.get("email") or "").lower():
            checks["email"] = ("This email doesn't match the claim. Please use the email "
                               "you gave when you reported it.")
        status = claim.get("status")
        status_label = STATUS_LABELS.get(status, status)
        if category == "delay" and status in FINISHED_CLAIM_STATUSES:
            checks["category"] = (f"This claim is already finished (\u201c{status_label}\u201d), so it isn't delayed. "
                                  "If you disagree with the outcome, choose \u201cI disagree with a decision\u201d.")
        elif category == "decision" and status not in DECIDED_CLAIM_STATUSES:
            checks["category"] = (f"No decision has been made on this claim yet (\u201c{status_label}\u201d). "
                                  "If it feels slow, choose \u201cThe claim is taking too long\u201d.")

    for field_name, message in checks.items():
        if message:
            errors[field_name] = message

    clean_data = {
        "full_name": full_name,
        "email": email,
        "category": category,
        "details": details,
        "claim_reference": claim_reference or None,
    }
    return clean_data, errors


def validate_status_note(new_status, raw_note):
    """Check the message the claims team writes when changing a status.

    Pausing or declining a claim needs a real reason for the customer.
    Returns (clean_note_or_None, error_message_or_None).
    """
    note = collapse_spaces(raw_note or "")
    if len(note) > STATUS_NOTE_MAX_LENGTH:
        return note, f"The message must be {STATUS_NOTE_MAX_LENGTH} characters or fewer."
    if new_status in REASON_REQUIRED_STATUSES and len(note) < STATUS_NOTE_MIN_LENGTH:
        return note, ("Please write a message for the customer explaining why "
                      f"(at least {STATUS_NOTE_MIN_LENGTH} characters).")
    return note or None, None


def validate_complaint_response(raw_response):
    """The answer sent to the customer when a complaint is resolved."""
    response = (raw_response or "").strip()
    if len(response) < STATUS_NOTE_MIN_LENGTH:
        return response, f"Please write the answer for the customer (at least {STATUS_NOTE_MIN_LENGTH} characters)."
    if len(response) > COMPLAINT_DETAILS_MAX_LENGTH:
        return response, f"The answer must be {COMPLAINT_DETAILS_MAX_LENGTH} characters or fewer."
    return response, None
