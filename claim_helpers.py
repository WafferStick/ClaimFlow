"""
claim_helpers.py - Small, reusable pieces of "claim logic".

Nothing in this file talks to the database or to Flask. These are plain Python
functions, which makes them easy to understand and easy to test.
"""

import secrets
from datetime import datetime, timedelta, timezone

# ---------------------------------------------------------------------------
# Statuses
# ---------------------------------------------------------------------------
# The steps a motor claim usually goes through, based on how claims work in
# Qatar (report -> documents -> inspection -> repair approval). The order of
# this list is the order of the tracking timeline and of every status list.
#
# Two statuses are NOT steps on the main path:
#   * awaiting_information - the claim is paused until the customer replies;
#   * declined             - the claim was refused.
# Both always come with a plain-language reason for the customer, because
# international guidance for insurers (IAIS ICP 19.10) says claimants should
# be told why, "in comprehensive language".
#
# "usual_time" is an illustrative timeframe for this demo. Real insurers set
# their own, and they vary with the claim.
STATUS_STEPS = [
    {
        "key": "submitted",
        "label": "Submitted",
        "on_main_path": True,
        "description": "Your claim report has been received.",
        "usual_time": "Acknowledged within 1 working day",
    },
    {
        "key": "documents_check",
        "label": "Checking documents",
        "on_main_path": True,
        "description": "The (simulated) claims team checks the report, the policy and your documents.",
        "usual_time": "Usually 1 to 3 working days",
    },
    {
        "key": "awaiting_information",
        "label": "Waiting for your information",
        "on_main_path": False,
        "description": "The claim is paused until you send what was asked for.",
        "usual_time": None,
    },
    {
        "key": "inspection",
        "label": "Inspection",
        "on_main_path": True,
        "description": "The damage is inspected at an approved garage, or from photos.",
        "usual_time": "Usually within a week, depending on the garage",
    },
    {
        "key": "repair_approved",
        "label": "Repair or payment approved",
        "on_main_path": True,
        "description": "Repairs at an approved garage, or a payment, have been authorised.",
        "usual_time": "Repair time depends on the damage and on parts",
    },
    {
        "key": "closed",
        "label": "Closed",
        "on_main_path": True,
        "description": "The claim is finished.",
        "usual_time": None,
    },
    {
        "key": "declined",
        "label": "Declined",
        "on_main_path": False,
        "description": "The claim was refused. The reason is shown with the claim.",
        "usual_time": None,
    },
]

# A dictionary for quick lookups: {"submitted": "Submitted", ...}
STATUS_LABELS = {step["key"]: step["label"] for step in STATUS_STEPS}

# The steps drawn on the timeline, in order.
TIMELINE_STEPS = [step for step in STATUS_STEPS if step["on_main_path"]]
TIMELINE_KEYS = [step["key"] for step in TIMELINE_STEPS]

# Statuses that "move the claim along" without being the first or last step.
IN_PROGRESS_STATUSES = ("documents_check", "inspection", "repair_approved")

# Moving a claim to these statuses needs a message for the customer.
REASON_REQUIRED_STATUSES = ("awaiting_information", "declined")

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
# Cover and responsibility. Together they decide which insurer usually
# handles the claim (see claim_route below).
# ---------------------------------------------------------------------------
COVER_TYPES = {
    "comprehensive": "Comprehensive",
    "third_party": "Third-party only",
    "not_sure": "I'm not sure",
}

RESPONSIBILITY_OPTIONS = {
    "other_driver": "The other driver",
    "me": "Me (the driver of this vehicle)",
    "undecided": "Not decided yet, or I'm not sure",
    "no_one_else": "No other driver (for example theft, weather, or damage by someone unknown)",
}

# Many motor policies ask you to tell the insurer within a set time. A Qatari
# third-party policy we read says "within a period not exceeding 72 hours".
# ClaimFlow only REMINDS people about this; it never refuses a late claim.
NOTICE_PERIOD_HOURS = 72

# ---------------------------------------------------------------------------
# Complaints. A complaint is about the SERVICE (delay, a decision, how you
# were treated). It is kept separate from the claim itself, as international
# guidance for insurers (IAIS ICP 19.11) recommends.
# ---------------------------------------------------------------------------
COMPLAINT_CATEGORIES = {
    "delay": "The claim is taking too long",
    "decision": "I disagree with a decision",
    "communication": "Poor communication or service",
    "other": "Something else",
}

COMPLAINT_STATUSES = {
    "received": "Received",
    "resolved": "Answered",
}

# ---------------------------------------------------------------------------
# Claim reference generation
# ---------------------------------------------------------------------------
# Characters allowed in the random part. We leave out 0/O and 1/I/L because
# they look alike, which makes references easier to read out over the phone.
REFERENCE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
REFERENCE_RANDOM_LENGTH = 6
REFERENCE_PREFIX = "CF"
COMPLAINT_REFERENCE_PREFIX = "CP"


def generate_claim_reference(current_year=None, prefix=REFERENCE_PREFIX):
    """Create a reference like 'CF-2026-7KQ4MX'.

    Format: <prefix>-<year>-<6 random characters>

    We use the `secrets` module instead of `random` because `secrets` is
    designed to be unpredictable, so nobody can guess other people's references.

    31 possible characters ^ 6 positions = about 887 million combinations per
    year. Collisions are very unlikely, but the database still double-checks
    (see database.create_claim) because "unlikely" is not "impossible".
    """
    if current_year is None:
        current_year = local_today().year

    random_part = ""
    for _ in range(REFERENCE_RANDOM_LENGTH):
        random_part += secrets.choice(REFERENCE_ALPHABET)

    return f"{prefix}-{current_year}-{random_part}"


def generate_complaint_reference(current_year=None):
    """Create a complaint reference like 'CP-2026-7KQ4MX'."""
    return generate_claim_reference(current_year, prefix=COMPLAINT_REFERENCE_PREFIX)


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
# Qatar is UTC+3 all year (no daylight saving), so a fixed offset is exact.
# The server's clock runs on UTC, which is 3 hours behind: between midnight
# and 3 am in Doha the server still thinks it is "yesterday".
LOCAL_TIMEZONE = timezone(timedelta(hours=3), "Qatar")


def local_today():
    """Today's date in Qatar, whatever time zone the server uses."""
    return datetime.now(LOCAL_TIMEZONE).date()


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
    """Turn 1/0 (or True/False) into 'Yes'/'No' for display.

    None means the question wasn't asked when the claim was made (claims
    created before this question existed), so it shows "Not recorded".
    """
    if value is None:
        return "Not recorded"
    return "Yes" if value else "No"


def option_label(options, key):
    """Look up the label for a stored key, e.g. COVER_TYPES['comprehensive']."""
    if key is None:
        return "Not recorded"
    return options.get(key, key)


# ---------------------------------------------------------------------------
# Claim summary
# ---------------------------------------------------------------------------
def build_claim_summary(claim):
    """Write a short, readable paragraph describing a claim.

    `claim` is a dictionary with the claim's columns.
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

    if claim.get("police_reported") == 1:
        report_reference = claim.get("police_report_reference")
        if report_reference:
            sentences.append(f"It was reported to the police or Traffic Department (report {report_reference}).")
        else:
            sentences.append("It was reported to the police or Traffic Department.")
    elif claim.get("police_reported") == 0:
        sentences.append("It has not been reported to the police or Traffic Department yet.")

    if claim.get("cover_type") in ("comprehensive", "third_party"):
        sentences.append(f"The policy is described as {COVER_TYPES[claim['cover_type']].lower()}.")

    return " ".join(sentences)


# ---------------------------------------------------------------------------
# Tracking timeline
# ---------------------------------------------------------------------------
def build_timeline(current_status, status_history):
    """Prepare the data the timeline template needs.

    Returns a list with one dictionary per main step, for example:
        {"label": "Inspection", "state": "current", "reached_at": "..."}

    state is one of:
        "complete" - a step before the current one
        "current"  - the step the claim is on now
        "paused"   - the current step, but waiting for the customer
        "stopped"  - the step where the claim was declined
        "upcoming" - a step not reached yet
        "skipped"  - a step that won't happen because the claim was declined

    awaiting_information and declined aren't steps of their own: the claim
    stays at the last main step it reached, which is shown as paused/stopped.
    """
    # The last MAIN step the claim reached. History is oldest first.
    reached_key = "submitted"
    for event in status_history:
        if event["status"] in TIMELINE_KEYS:
            reached_key = event["status"]
    if current_status in TIMELINE_KEYS:
        reached_key = current_status
    current_index = TIMELINE_KEYS.index(reached_key)

    # Remember the most recent time each status was entered.
    # (A claim can move back and forth, e.g. awaiting info -> inspection.)
    latest_time_for_status = {}
    for event in status_history:
        latest_time_for_status[event["status"]] = event["changed_at"]

    timeline = []
    for index, step in enumerate(TIMELINE_STEPS):
        if index < current_index:
            state = "complete"
        elif index == current_index:
            if current_status == "awaiting_information":
                state = "paused"
            elif current_status == "declined":
                state = "stopped"
            elif step["key"] == "closed":
                state = "complete"   # the last step is finished, not "in progress"
            else:
                state = "current"
        else:
            state = "skipped" if current_status == "declined" else "upcoming"

        reached_at = None
        if state not in ("upcoming", "skipped") and step["key"] in latest_time_for_status:
            reached_at = format_timestamp(latest_time_for_status[step["key"]])

        timeline.append({
            "number": index + 1,
            "key": step["key"],
            "label": step["label"],
            "description": step["description"],
            "usual_time": step["usual_time"] if state in ("current", "upcoming") else None,
            "state": state,
            "reached_at": reached_at,
        })
    return timeline


def status_notice(current_status, status_history):
    """The message the customer needs to read now, or None.

    For a paused or declined claim this is the reason the (simulated) claims
    team wrote when they changed the status.
    """
    if current_status not in REASON_REQUIRED_STATUSES:
        return None

    reason = None
    for event in status_history:
        if event["status"] == current_status:
            reason = event.get("note")

    if current_status == "awaiting_information":
        return {
            "kind": "waiting",
            "title": "We need more information from you",
            "text": reason or "The claims team asked for more information.",
            "next": "Your claim continues as soon as you send it.",
        }
    return {
        "kind": "declined",
        "title": "This claim was declined",
        "text": reason or "No reason was recorded.",
        "next": ("You can ask for the decision and its reasons in writing. "
                 "If you disagree, you can make a complaint."),
    }


# ---------------------------------------------------------------------------
# Which insurer usually handles the claim
# ---------------------------------------------------------------------------
def claim_route(cover_type, responsibility):
    """General guidance on where a motor claim usually goes.

    Based on how motor claims work in Qatar: third-party cover pays for other
    people's losses; comprehensive cover adds damage to your own car; and the
    official report decides who was responsible. This is GUIDANCE ONLY. The
    policy wording and the insurer decide, never this function.

    Returns {"title": ..., "text": ...}, or None when the answers are missing
    (claims made before these questions existed).
    """
    if cover_type is None or responsibility is None:
        return None

    if responsibility == "undecided":
        return {
            "title": "Wait for the official report",
            "text": ("Which insurer handles the claim depends on who the police or Traffic Department "
                     "find responsible. Tell your own insurer now, then follow the report's instructions."),
        }

    if cover_type == "not_sure":
        return {
            "title": "Check your policy first",
            "text": ("Your policy schedule says whether you have comprehensive or third-party cover. "
                     "That decides whether your own insurer pays for damage to your car. "
                     "Tell your insurer about the accident now either way."),
        }

    if responsibility == "other_driver":
        text = ("When the report says the other driver was responsible, the claim for damage to your car "
                "usually goes to the other driver's insurer. Tell your own insurer as well.")
        if cover_type == "comprehensive":
            text += (" With comprehensive cover you may also be able to claim from your own insurer, "
                     "which can then recover the cost from the other insurer.")
        return {"title": "Claim from the other driver's insurer", "text": text}

    if responsibility == "me":
        if cover_type == "comprehensive":
            return {
                "title": "Claim from your own insurer",
                "text": ("Comprehensive cover usually pays for repairs to your own car, minus the excess. "
                         "Your insurer also deals with the other people's claims against you."),
            }
        return {
            "title": "Your policy covers the other people, not your car",
            "text": ("Third-party cover pays for other people's injuries and damage. "
                     "Repairs to your own car usually aren't covered."),
        }

    # responsibility == "no_one_else": theft, weather, an unknown driver...
    if cover_type == "comprehensive":
        return {
            "title": "Claim from your own insurer",
            "text": ("When there's no other driver to claim from, damage to your car is usually covered "
                     "only by comprehensive cover, subject to the policy's exclusions."),
        }
    return {
        "title": "Probably not covered by third-party cover",
        "text": ("Third-party cover usually doesn't pay for damage to your own car when no other driver "
                 "is responsible. Check your policy wording, and still report the incident."),
    }


# ---------------------------------------------------------------------------
# What the customer should prepare
# ---------------------------------------------------------------------------
def documents_checklist(claim):
    """The documents an insurer usually asks for, for THIS kind of claim.

    Based on the lists Qatari insurers publish: the official accident report
    (or Traffic Department SMS), ID, driving licence, vehicle registration,
    and a repair permit before repairs; plus extra papers for injuries.
    Insurers' exact lists differ, so this is a starting point.
    """
    items = []
    if claim.get("police_reported") == 0:
        items.append("Report the accident to the police or Traffic Department first. "
                     "Most claims can't go ahead without the official report.")
    else:
        items.append("The police or Traffic Department report, or the official SMS")
    items.append("Your ID, your driving licence and the vehicle registration card")
    items.append("Your policy number")
    items.append("Photos of the damage, the number plates and the scene")
    if claim.get("incident_type") != "theft":
        items.append("The vehicle repair permit or approval, before any repair starts")
    if claim.get("responsibility") == "other_driver":
        items.append("The other driver's details and their insurer, from the report")
    if claim.get("anyone_injured"):
        items.append("Medical reports for anyone who was injured")
    if claim.get("incident_type") == "theft":
        items.append("Proof that you own the vehicle, and all its keys")
    return items


def reported_late(claim, notice_hours=NOTICE_PERIOD_HOURS):
    """True if the claim was submitted more than `notice_hours` after the incident.

    People type the incident time as Qatar time, and submitted_at is stored
    in UTC, so the incident time is read as Qatar time before comparing.
    """
    try:
        incident = datetime.strptime(
            f"{claim['incident_date']} {claim['incident_time']}", "%Y-%m-%d %H:%M"
        ).replace(tzinfo=LOCAL_TIMEZONE)
        submitted = datetime.fromisoformat(claim["submitted_at"])
    except (KeyError, TypeError, ValueError):
        return False
    return (submitted - incident).total_seconds() > notice_hours * 3600
