"""
demo_data.py - Fictional demonstration claims.

EVERY record here is made up:
  * Names are invented and include the word "Demo".
  * Emails use example.com, a domain reserved for examples (it can never be a
    real person's inbox).
  * Phone numbers use the UK range 07700 900000-900999, which is reserved for
    TV and film, so they can never ring a real phone.
  * Registrations start with "DEMO".

Dates are calculated relative to TODAY, so the demo always looks recent.
"""

from datetime import datetime, timedelta, timezone

from database import insert_claim_row

# Each demo claim: the form fields, plus which statuses it has passed through
# and how many days ago it was submitted.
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
        "documents_available": 1,
        "days_ago_submitted": 21,
        "days_before_submission": 1,
        "incident_time": "08:15",
        "status_path": ["submitted", "under_review", "completed"],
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
        "documents_available": 1,
        "days_ago_submitted": 12,
        "days_before_submission": 2,
        "incident_time": "17:40",
        "status_path": ["submitted", "under_review", "awaiting_information"],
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
        "documents_available": 0,
        "days_ago_submitted": 6,
        "days_before_submission": 0,
        "incident_time": "12:05",
        "status_path": ["submitted", "under_review"],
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
        "documents_available": 1,
        "days_ago_submitted": 3,
        "days_before_submission": 1,
        "incident_time": "19:30",
        "status_path": ["submitted", "under_review"],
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
        "documents_available": 1,
        "days_ago_submitted": 1,
        "days_before_submission": 0,
        "incident_time": "03:00",
        "status_path": ["submitted"],
    },
]

STATUS_NOTES = {
    "submitted": "Claim report received.",
    "under_review": "Demo handler started reviewing the report.",
    "awaiting_information": "Demo handler requested photos of the damage.",
    "completed": "Simulated workflow finished.",
}


def insert_demo_claims(connection):
    """Insert every demo claim (and its status history) using `connection`.

    The caller is responsible for calling connection.commit().
    """
    now = datetime.now(timezone.utc).replace(microsecond=0)

    for demo in DEMO_CLAIMS:
        submitted_at = now - timedelta(days=demo["days_ago_submitted"])
        incident_day = submitted_at - timedelta(days=demo["days_before_submission"])
        status_path = demo["status_path"]

        # Pretend each later status happened one day after the previous one.
        status_times = [submitted_at + timedelta(days=step) for step in range(len(status_path))]

        claim_data = {key: demo[key] for key in (
            "reference", "full_name", "email", "phone", "incident_type",
            "incident_location", "description", "vehicle_make", "vehicle_model",
            "vehicle_registration", "other_vehicle_involved", "anyone_injured",
            "documents_available", "incident_time",
        )}
        claim_data.update({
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
            connection.execute(
                "INSERT INTO status_history (claim_id, status, changed_at, note) "
                "VALUES (?, ?, ?, ?)",
                (claim_id, status, moment.isoformat(), STATUS_NOTES[status]),
            )
        connection.execute(
            "UPDATE claims SET status = ? WHERE id = ?", (status_path[-1], claim_id)
        )
