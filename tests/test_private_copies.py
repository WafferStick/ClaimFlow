"""
test_private_copies.py - Every visitor gets a private copy of the demo.

ClaimFlow is a public demo. These tests play two visitors: a "troll" who
types something rude, changes statuses and deletes everything, and a
"recruiter" who visits afterwards. The recruiter must see the clean demo,
whatever the troll did.
"""

import sqlite3
from datetime import datetime, timedelta, timezone

import database
from conftest import TEST_CSRF_TOKEN, as_visitor, make_client
from demo_data import DEMO_CLAIMS, DEMO_COMPLAINTS

RUDE = "Something very rude"


def submit_rude_claim(client, valid_form):
    form = dict(valid_form, full_name=RUDE, description=f"{RUDE}. " * 5)
    response = client.post("/claims/new", data=form)
    assert response.status_code == 302
    return response.headers["Location"].split("/")[2]


def sandbox_count(database_path):
    connection = sqlite3.connect(database_path)
    try:
        return connection.execute("SELECT COUNT(*) FROM sandboxes WHERE id != 'demo'").fetchone()[0]
    finally:
        connection.close()


def test_one_visitors_claim_is_invisible_to_everyone_else(app, valid_form):
    troll, recruiter = make_client(app), make_client(app)
    reference = submit_rude_claim(troll, valid_form)

    # The troll sees their own claim ...
    assert RUDE in troll.get(f"/claims/{reference}").get_data(as_text=True)

    # ... nobody else can find it, on any page or API.
    assert recruiter.get(f"/claims/{reference}").status_code == 404
    assert recruiter.get(f"/api/claims/{reference}/status").status_code == 404
    for url in ("/", "/claims", "/admin", f"/claims?q={reference}", f"/track?reference={reference}"):
        assert RUDE not in recruiter.get(url).get_data(as_text=True), url
    assert recruiter.get("/api/stats").get_json()["total"] == len(DEMO_CLAIMS)


def test_one_visitor_deleting_everything_does_not_affect_others(app, database_path, valid_form):
    troll, recruiter = make_client(app), make_client(app)
    troll.post("/admin/clear", data={"csrf_token": TEST_CSRF_TOKEN})
    assert "No claims yet" in troll.get("/").get_data(as_text=True)

    page = recruiter.get("/claims").get_data(as_text=True)
    for demo in DEMO_CLAIMS:
        assert demo["reference"] in page
    # The clean demo copy itself was never touched.
    with app.app_context():
        assert database.get_status_counts()["total"] == len(DEMO_CLAIMS)


def test_status_changes_and_answers_stay_in_the_visitors_copy(app):
    troll, recruiter = make_client(app), make_client(app)
    troll.post("/admin/claims/CF-DEMO-E5005/status",
               data={"csrf_token": TEST_CSRF_TOKEN, "status": "declined", "note": RUDE})
    open_complaint = next(c for c in DEMO_COMPLAINTS if c["status"] == "received")["reference"]
    troll.post(f"/admin/complaints/{open_complaint}/resolve",
               data={"csrf_token": TEST_CSRF_TOKEN, "response": f"{RUDE}, sorted it."})

    with as_visitor(app, troll):
        assert database.get_claim_by_reference("CF-DEMO-E5005")["status"] == "declined"
        assert database.get_complaint_by_reference(open_complaint)["status"] == "resolved"
    with as_visitor(app, recruiter):
        assert database.get_claim_by_reference("CF-DEMO-E5005")["status"] == "submitted"
        assert database.get_complaint_by_reference(open_complaint)["status"] == "received"
    assert RUDE not in recruiter.get("/track?reference=CF-DEMO-E5005").get_data(as_text=True)


def test_just_looking_does_not_make_a_copy(app, database_path):
    visitor = make_client(app)
    for url in ("/", "/claims", "/admin", "/claims/new", "/complaints/new", "/track", "/api/stats"):
        assert visitor.get(url).status_code == 200, url
    assert sandbox_count(database_path) == 0


def test_a_visitor_keeps_their_copy_and_the_cookie_lasts(app, valid_form):
    visitor = make_client(app)
    response = visitor.post("/claims/new", data=valid_form)
    # The cookie has an expiry date, so it survives closing the browser.
    cookie = response.headers.get("Set-Cookie", "")
    assert "Expires=" in cookie and "HttpOnly" in cookie
    reference = response.headers["Location"].split("/")[2]
    assert visitor.get(f"/claims/{reference}").status_code == 200


def test_idle_copies_are_deleted(app, database_path, valid_form):
    old_visitor = make_client(app)
    reference = submit_rude_claim(old_visitor, valid_form)
    with old_visitor.session_transaction() as session:
        old_id = session["sandbox_id"]

    long_ago = (datetime.now(timezone.utc) - timedelta(days=database.SANDBOX_IDLE_DAYS + 1)).isoformat()
    connection = sqlite3.connect(database_path)
    connection.execute("UPDATE sandboxes SET last_seen_at = ? WHERE id = ?", (long_ago, old_id))
    connection.commit()
    connection.close()

    # The next new copy clears out the idle one, claims included.
    make_client(app).post("/admin/clear", data={"csrf_token": TEST_CSRF_TOKEN})
    connection = sqlite3.connect(database_path)
    assert connection.execute("SELECT 1 FROM sandboxes WHERE id = ?", (old_id,)).fetchone() is None
    assert connection.execute("SELECT COUNT(*) FROM claims WHERE full_name = ?", (RUDE,)).fetchone()[0] == 0
    connection.close()

    # The old visitor comes back: no crash, they simply see the clean demo.
    assert old_visitor.get(f"/claims/{reference}").status_code == 404
    assert "CF-DEMO-A1001" in old_visitor.get("/claims").get_data(as_text=True)


def test_the_number_of_copies_is_limited(app, database_path, monkeypatch):
    monkeypatch.setattr(database, "MAX_SANDBOXES", 3)
    for _ in range(6):
        make_client(app).post("/admin/clear", data={"csrf_token": TEST_CSRF_TOKEN})
    assert sandbox_count(database_path) <= 3


def test_claims_per_copy_are_limited(app, valid_form, monkeypatch):
    monkeypatch.setattr(database, "MAX_CLAIMS_PER_SANDBOX", len(DEMO_CLAIMS) + 1)
    visitor = make_client(app)
    assert visitor.post("/claims/new", data=valid_form).status_code == 302
    response = visitor.post("/claims/new", data=valid_form)
    assert response.status_code == 409
    assert "the most allowed" in response.get_data(as_text=True)


def test_a_made_up_copy_id_just_shows_the_demo(app):
    visitor = make_client(app)
    with visitor.session_transaction() as session:
        session["sandbox_id"] = "someone-elses-id"
    assert "CF-DEMO-A1001" in visitor.get("/claims").get_data(as_text=True)


def test_page_tells_visitors_their_copy_is_private(client):
    page = client.get("/").get_data(as_text=True)
    assert "your own private copy" in page
    assert "other visitors can't see it" in page
