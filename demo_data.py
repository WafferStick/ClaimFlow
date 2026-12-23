"""
demo_data.py - Fictional demonstration claims.

EVERY record here is made up:
  * Names are invented and include the word "Demo".
  * Emails use example.com, a domain reserved for examples (it can never be a
    real person's inbox).
  * Phone numbers use the UK range 07700 900000-900999, which is reserved for
    TV and film, so they can never ring a real phone.
  * Registrations start with "DEMO", and report numbers with "DEMO-TR".

Dates are calculated relative to TODAY, so the demo always looks recent.
"""

from datetime import datetime, timedelta, timezone

from database import insert_claim_row, insert_complaint_row

# Each demo claim: the form fields, plus which statuses it has passed through
# and how many days ago it was submitted. Together they show every situation
# the app handles: a finished claim, a paused one, one in progress, a declined
# one (with its reason), and a new one.
DEMO_CLAIMS = [
    {
        "reference": "CF-DEMO-A1001",
        "full_name": "Alex Demo-Morgan",
        "email": "alex.demo@example.com",
        "phone": "+44 7700 900101",
        "incident_type": "collision_vehicle",
        "incident_location": "Junction of Harbour Road and Mill Lane",
        "description": "Fictional demo: while waiting at a red light, the car was hit from behind "
                       "at low speed. Rear bumper is dented and the boot does not close properly.",
        "vehicle_make": "Toyota",
        "vehicle_model": "Corolla",
        "vehicle_registration": "DEMO 101",
        "other_vehicle_involved": 1,
        "anyone_injured": 0,
        "police_reported": 1,
        "police_report_reference": "DEMO-TR-1001",
        "cover_type": "comprehensive",
        "responsibility": "other_driver",
        "days_ago_submitted": 21,
        "days_before_submission": 1,
        "incident_time": "08:15",
        "status_path": ["submitted", "documents_check", "inspection", "repair_approved", "closed"],
        "notes": {},
    },
    {
        "reference": "CF-DEMO-B2002",
        "full_name": "Sam Demo-Patel",
        "email": "sam.demo@example.com",
        "phone": "+44 7700 900202",
        "incident_type": "parking",
        "incident_location": "Level 2, Riverside Shopping Centre car park",
        "description": "Fictional demo: returned to the parked car to find a long scratch along "
                       "the driver-side doors. No note was left and nobody saw it happen.",
        "vehicle_make": "Volkswagen",
        "vehicle_model": "Golf",
        "vehicle_registration": "DEMO 202",
        "other_vehicle_involved": 0,
        "anyone_injured": 0,
        "police_reported": 1,
        "police_report_reference": None,
        "cover_type": "comprehensive",
        "responsibility": "no_one_else",
        "days_ago_submitted": 12,
        "days_before_submission": 2,
        "incident_time": "17:40",
        "status_path": ["submitted", "documents_check", "awaiting_information"],
        "notes": {
            "awaiting_information": "Please send photos of the scratch and of the number plate, "
                                    "and the report number from the Traffic Department.",
        },
    },
    {
        "reference": "CF-DEMO-C3003",
        "full_name": "Jordan Demo-Lee",
        "email": "jordan.demo@example.com",
        "phone": "+44 7700 900303",
        "incident_type": "glass",
        "incident_location": "Northbound carriageway near Exit 4",
        "description": "Fictional demo: a stone thrown up by a lorry chipped the windscreen. "
                       "The chip is roughly 1 cm wide and sits in the driver's line of sight.",
        "vehicle_make": "Ford",
        "vehicle_model": "Focus",
        "vehicle_registration": "DEMO 303",
        "other_vehicle_involved": 0,
        "anyone_injured": 0,
        "police_reported": 1,
        "police_report_reference": "DEMO-TR-3003",
        "cover_type": "comprehensive",
        "responsibility": "no_one_else",
        "days_ago_submitted": 6,
        "days_before_submission": 0,
        "incident_time": "12:05",
        "status_path": ["submitted", "documents_check", "inspection"],
        "notes": {},
    },
    {
        "reference": "CF-DEMO-D4004",
        "full_name": "Taylor Demo-Hughes",
        "email": "taylor.demo@example.com",
        "phone": "+44 7700 900404",
        "incident_type": "collision_object",
        "incident_location": "Residential street outside 14 Oak Avenue (fictional)",
        "description": "Fictional demo: while reversing into a parking space, the car hit a low "
                       "bollard. The rear bumper sensor is cracked and the parking alarm beeps.",
        "vehicle_make": "Hyundai",
        "vehicle_model": "Tucson",
        "vehicle_registration": "DEMO 404",
        "other_vehicle_involved": 0,
        "anyone_injured": 0,
        "police_reported": 1,
        "police_report_reference": "DEMO-TR-4004",
        "cover_type": "third_party",
        "responsibility": "me",
        "days_ago_submitted": 3,
        "days_before_submission": 1,
        "incident_time": "19:30",
        "status_path": ["submitted", "documents_check", "declined"],
        "notes": {
            "declined": "Your policy is third-party only. It pays for damage to other people's "
                        "property, such as the bollard, but not for repairs to your own car.",
        },
    },
    {
        "reference": "CF-DEMO-E5005",
        "full_name": "Casey Demo-Okafor",
        "email": "casey.demo@example.com",
        "phone": "+44 7700 900505",
        "incident_type": "weather",
        "incident_location": "Driveway at home during the overnight storm",
        "description": "Fictional demo: a large branch fell onto the bonnet during strong winds "
                       "overnight, leaving a deep dent and a cracked headlight.",
        "vehicle_make": "Kia",
        "vehicle_model": "Sportage",
        "vehicle_registration": "DEMO 505",
        "other_vehicle_involved": 0,
        "anyone_injured": 0,
        "police_reported": 0,
        "police_report_reference": None,
        "cover_type": "not_sure",
        "responsibility": "no_one_else",
        "days_ago_submitted": 1,
        "days_before_submission": 0,
        "incident_time": "03:00",
        "status_path": ["submitted"],
        "notes": {},
    },
]

# The message recorded for each status change, unless a claim has its own.
STATUS_NOTES = {
    "submitted": "Claim report received.",
    "documents_check": "Demo handler started checking the report and documents.",
    "inspection": "Demo inspection booked at an approved garage.",
    "repair_approved": "Demo repair approved at an approved garage.",
    "closed": "Repair finished. Simulated workflow closed.",
}

DEMO_COMPLAINTS = [
    {
        "reference": "CP-DEMO-X9001",
        "claim_reference": "CF-DEMO-B2002",
        "full_name": "Sam Demo-Patel",
        "email": "sam.demo@example.com",
        "category": "delay",
        "details": "Fictional demo: I sent the photos three days ago, but the claim still says "
                   "it is waiting for my information.",
        "status": "received",
        "response": None,
        "days_ago": 1,
    },
    {
        "reference": "CP-DEMO-X9002",
        "claim_reference": "CF-DEMO-D4004",
        "full_name": "Taylor Demo-Hughes",
        "email": "taylor.demo@example.com",
        "category": "decision",
        "details": "Fictional demo: I don't understand why my claim was declined. I have paid "
                   "for insurance every year.",
        "status": "resolved",
        "response": "Fictional demo: we checked your policy schedule again. It is third-party "
                    "only, so it covers damage you cause to others but not repairs to your own "
                    "car. If you still disagree, you can contact the insurance regulator.",
        "days_ago": 2,
    },
]


def insert_demo_data(connection, sandbox="demo"):
    """Insert the demo claims and complaints into one copy ("sandbox"). The caller commits."""
    insert_demo_claims(connection, sandbox)
    insert_demo_complaints(connection, sandbox)


def insert_demo_claims(connection, sandbox="demo"):
    """Insert every demo claim (and its status history) using `connection`.

    The caller is responsible for calling connection.commit().
    """
    now = datetime.now(timezone.utc).replace(microsecond=0)

    for demo in DEMO_CLAIMS:
        submitted_at = now - timedelta(days=demo["days_ago_submitted"])
        incident_day = submitted_at - timedelta(days=demo["days_before_submission"])
        status_path = demo["status_path"]

        # Pretend each later status happened one day after the previous one,
        # but never in the future.
        status_times = [min(submitted_at + timedelta(days=step), now)
                        for step in range(len(status_path))]

        claim_data = {key: demo[key] for key in (
            "reference", "full_name", "email", "phone", "incident_type",
            "incident_location", "description", "vehicle_make", "vehicle_model",
            "vehicle_registration", "other_vehicle_involved", "anyone_injured",
            "police_reported", "police_report_reference", "cover_type", "responsibility",
            "incident_time",
        )}
        claim_data.update({
            "sandbox": sandbox,
            "incident_date": incident_day.strftime("%Y-%m-%d"),
            "status": status_path[0],
            "is_demo": 1,
            "submitted_at": submitted_at.isoformat(),
            "updated_at": status_times[-1].isoformat(),
        })

        claim_id = insert_claim_row(connection, claim_data)

        # The first status ("submitted") was recorded by insert_claim_row.
        # Add the later ones and set the claim's final status.
        for status, moment in zip(status_path[1:], status_times[1:]):
            note = demo["notes"].get(status, STATUS_NOTES.get(status))
            connection.execute(
                "INSERT INTO status_history (claim_id, status, changed_at, note) "
                "VALUES (?, ?, ?, ?)",
                (claim_id, status, moment.isoformat(), note),
            )
        connection.execute(
            "UPDATE claims SET status = ? WHERE id = ?", (status_path[-1], claim_id)
        )


def insert_demo_complaints(connection, sandbox="demo"):
    """Insert the demo complaints. The caller commits."""
    now = datetime.now(timezone.utc).replace(microsecond=0)
    for demo in DEMO_COMPLAINTS:
        created_at = (now - timedelta(days=demo["days_ago"])).isoformat()
        complaint_data = {key: demo[key] for key in (
            "reference", "claim_reference", "full_name", "email", "category",
            "details", "status", "response",
        )}
        complaint_data.update({"sandbox": sandbox, "is_demo": 1,
                               "created_at": created_at, "updated_at": created_at})
        insert_complaint_row(connection, complaint_data)
