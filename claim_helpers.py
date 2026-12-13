"""
claim_helpers.py - Small, reusable pieces of "claim logic".

Nothing in this file talks to the database or to Flask. These are plain Python
functions, which makes them easy to understand and easy to test.
"""

import secrets
from datetime import datetime, timezone

# ---------------------------------------------------------------------------
# Statuses
# ---------------------------------------------------------------------------
# The order of this list IS the order of the tracking timeline.
# Each status has an internal "key" (stored in the database) and a "label"
# (shown to people). Keeping keys short and lowercase avoids typos like
# "Under Review" vs "under review".
STATUS_STEPS = [
    {
        "key": "submitted",
        "label": "Submitted",
        "description": "The claim report has been received by the demo system.",
    },
    {
        "key": "under_review",
        "label": "Under review",
        "description": "A (simulated) claims handler is reviewing the report.",
    },
    {
        "key": "awaiting_information",
        "label": "Awaiting additional information",
        "description": "The (simulated) handler has asked for more details or documents.",
    },
    {
        "key": "completed",
        "label": "Completed",
        "description": "The simulated workflow has finished. This is not an insurer decision.",
    },
]

# A dictionary for quick lookups: {"submitted": "Submitted", ...}
STATUS_LABELS = {step["key"]: step["label"] for step in STATUS_STEPS}

# ---------------------------------------------------------------------------
# Incident types (used by the dropdown AND by validation)
# ---------------------------------------------------------------------------
INCIDENT_TYPES = {
    "collision_vehicle": "Collision with another vehicle",
    "collision_object": "Collision with an object",
    "parking": "Damage while parked",
    "theft": "Theft or attempted theft",
    "vandalism": "Vandalism",
    "weather": "Weather or flood damage",
    "glass": "Windscreen or glass damage",
    "other": "Other",
}

# ---------------------------------------------------------------------------
# Claim reference generation
# ---------------------------------------------------------------------------
# Characters allowed in the random part. We leave out 0/O and 1/I/L because
# they look alike, which makes references easier to read out over the phone.
REFERENCE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
REFERENCE_RANDOM_LENGTH = 6
REFERENCE_PREFIX = "CF"


def generate_claim_reference(current_year=None):
    """Create a reference like 'CF-2026-7KQ4MX'.

    Format: <prefix>-<year>-<6 random characters>

    We use the `secrets` module instead of `random` because `secrets` is
    designed to be unpredictable, so nobody can guess other people's references.

    31 possible characters ^ 6 positions = about 887 million combinations per
    year. Collisions are very unlikely, but the database still double-checks
    (see database.create_claim) because "unlikely" is not "impossible".
    """
    if current_year is None:
        current_year = datetime.now(timezone.utc).year

    random_part = ""
    for _ in range(REFERENCE_RANDOM_LENGTH):
        random_part += secrets.choice(REFERENCE_ALPHABET)

    return f"{REFERENCE_PREFIX}-{current_year}-{random_part}"


def normalise_reference(raw_reference):
    """Tidy up a reference typed by a user: remove spaces, make uppercase.

    ' cf-2026-7kq4mx ' -> 'CF-2026-7KQ4MX'
    """
    if raw_reference is None:
        return ""
    return raw_reference.strip().upper().replace(" ", "")


# ---------------------------------------------------------------------------
# Dates and display helpers
# ---------------------------------------------------------------------------
def utc_now_iso():
    """Current time as text, e.g. '2026-12-13T09:30:00+00:00'.

    We store times in UTC (universal time) so they are unambiguous, whatever
    time zone the computer is set to.
    """
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def format_timestamp(iso_text):
    """'2026-12-13T09:30:00+00:00' -> '13 Dec 2026, 09:30 UTC'."""
    try:
        moment = datetime.fromisoformat(iso_text)
    except (TypeError, ValueError):
        return iso_text or ""
    return moment.strftime("%d %b %Y, %H:%M UTC")


def format_date(date_text):
    """'2026-12-13' -> '13 December 2026'."""
    try:
        day = datetime.strptime(date_text, "%Y-%m-%d")
    except (TypeError, ValueError):
        return date_text or ""
    return day.strftime("%d %B %Y").lstrip("0")


def mask_name(full_name):
    """Hide most of a name for public pages: 'Alex Morgan' -> 'A*** M***'."""
    masked_parts = []
    for part in (full_name or "").split():
        masked_parts.append(part[0] + "***")
    return " ".join(masked_parts)


def mask_email(email):
    """'alex.morgan@example.com' -> 'a***@example.com'."""
    if not email or "@" not in email:
        return "***"
    local_part, domain = email.split("@", 1)
    return local_part[0] + "***@" + domain


def yes_no(value):
    """Turn 1/0 (or True/False) into 'Yes'/'No' for display."""
    return "Yes" if value else "No"


# ---------------------------------------------------------------------------
# Claim summary
# ---------------------------------------------------------------------------
def build_claim_summary(claim):
    """Write a short, readable paragraph describing a claim.

    `claim` is a dictionary (or database row) with the claim's columns.
    The summary is built from sentences, one per fact, then joined together.
    It is generated when needed rather than stored, so it can never fall out
    of date with the underlying data.
    """
    incident_label = INCIDENT_TYPES.get(claim["incident_type"], "An incident").lower()

    sentences = []
    sentences.append(
        f"On {format_date(claim['incident_date'])} at approximately "
        f"{claim['incident_time']}, an incident described as \"{incident_label}\" "
        f"was reported at {claim['incident_location']}."
    )
    sentences.append(
        f"The vehicle involved is a {claim['vehicle_make']} {claim['vehicle_model']} "
        f"(registration {claim['vehicle_registration']})."
    )

    if claim["other_vehicle_involved"]:
        sentences.append("Another vehicle was involved.")
    else:
        sentences.append("No other vehicle was involved.")

    if claim["anyone_injured"]:
        sentences.append("The reporter indicated that someone was injured.")
    else:
        sentences.append("No injuries were reported.")

    if claim["documents_available"]:
        sentences.append("Supporting documentation is available on request.")
    else:
        sentences.append("No supporting documentation is currently available.")

    return " ".join(sentences)


# ---------------------------------------------------------------------------
# Tracking timeline
# ---------------------------------------------------------------------------
def build_timeline(current_status, status_history):
    """Prepare the data the timeline template needs.

    Returns a list with one dictionary per step, for example:
        {"label": "Under review", "state": "current", "reached_at": "..."}

    state is one of:
        "complete" - a step before the current one
        "current"  - the step the claim is on now
        "upcoming" - a step not reached yet
    """
    # Find the position of the current status in STATUS_STEPS (0, 1, 2 or 3).
    current_index = 0
    for index, step in enumerate(STATUS_STEPS):
        if step["key"] == current_status:
            current_index = index

    # Remember the most recent time each status was entered.
    # (A claim can move back and forth, e.g. awaiting info -> under review.)
    latest_time_for_status = {}
    for event in status_history:
        latest_time_for_status[event["status"]] = event["changed_at"]

    timeline = []
    for index, step in enumerate(STATUS_STEPS):
        if index < current_index:
            state = "complete"
        elif index == current_index:
            state = "current"
        else:
            state = "upcoming"

        reached_at = None
        if state != "upcoming" and step["key"] in latest_time_for_status:
            reached_at = format_timestamp(latest_time_for_status[step["key"]])

        timeline.append({
            "number": index + 1,
            "key": step["key"],
            "label": step["label"],
            "description": step["description"],
            "state": state,
            "reached_at": reached_at,
        })
    return timeline
