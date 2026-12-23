"""
app.py - The Flask web application: ROUTES live here.

A ROUTE connects a URL to a Python function. When the browser asks for
"/claims/new", Flask runs the function decorated with
@app.route("/claims/new") and sends whatever it returns back to the browser
(usually an HTML page, sometimes JSON).

To run:  python app.py      then open http://127.0.0.1:5000
"""

import logging
import os
import secrets
from datetime import timedelta

from flask import (
    Flask, abort, flash, jsonify, redirect, render_template, request, session, url_for,
)

import config
import database
from claim_helpers import (
    COMPLAINT_CATEGORIES, COMPLAINT_STATUSES, COVER_TYPES, INCIDENT_TYPES, NOTICE_PERIOD_HOURS,
    REASON_REQUIRED_STATUSES, RESPONSIBILITY_OPTIONS, STATUS_LABELS, STATUS_STEPS, build_claim_summary,
    build_timeline, claim_route, documents_checklist, format_date, format_timestamp, mask_email,
    local_today, mask_name, normalise_reference, option_label, reported_late, status_notice, yes_no,
)
from validation import (
    COMPLAINT_DETAILS_MAX_LENGTH, COMPLAINT_DETAILS_MIN_LENGTH, DESCRIPTION_MAX_LENGTH,
    DESCRIPTION_MIN_LENGTH, MAX_INCIDENT_AGE_DAYS, STATUS_NOTE_MAX_LENGTH,
    validate_claim_form, validate_complaint_form, validate_complaint_reference,
    validate_complaint_response, validate_reference, validate_status_note,
)

from vehicles import VEHICLE_MAKES, VEHICLE_MODELS

logger = logging.getLogger("claimflow")


def create_app(test_config=None):
    """Build and return the Flask application.

    This pattern is called an "application factory". Instead of one global app,
    we have a function that MAKES an app. Tests call create_app() with a
    temporary database, so they never touch your real data.
    """
    app = Flask(__name__)
    app.config.from_object(config.Config)
    if test_config:
        app.config.update(test_config)

    database.init_app(app)
    register_template_helpers(app)
    register_security(app)
    register_routes(app)
    register_error_handlers(app)
    return app


# ---------------------------------------------------------------------------
# Template helpers - functions and values every HTML template can use
# ---------------------------------------------------------------------------
def register_template_helpers(app):
    # Filters are used in templates like:  {{ claim.submitted_at | timestamp }}
    app.add_template_filter(format_timestamp, "timestamp")
    app.add_template_filter(format_date, "nice_date")
    app.add_template_filter(yes_no, "yes_no")
    app.add_template_filter(mask_name, "mask_name")
    app.add_template_filter(mask_email, "mask_email")

    # "Globals" are available in EVERY template (including imported macros)
    # without passing them to render_template each time.
    app.jinja_env.globals.update(
        STATUS_LABELS=STATUS_LABELS,
        STATUS_STEPS=STATUS_STEPS,
        INCIDENT_TYPES=INCIDENT_TYPES,
        COVER_TYPES=COVER_TYPES,
        RESPONSIBILITY_OPTIONS=RESPONSIBILITY_OPTIONS,
        COMPLAINT_CATEGORIES=COMPLAINT_CATEGORIES,
        COMPLAINT_STATUSES=COMPLAINT_STATUSES,
        REASON_REQUIRED_STATUSES=REASON_REQUIRED_STATUSES,
        NOTICE_PERIOD_HOURS=NOTICE_PERIOD_HOURS,
        STATUS_NOTE_MAX_LENGTH=STATUS_NOTE_MAX_LENGTH,
        option_label=option_label,
        csrf_token=get_csrf_token,
    )


# ---------------------------------------------------------------------------
# Security
# ---------------------------------------------------------------------------
def get_csrf_token():
    """Return this visitor's CSRF token, creating one if needed.

    CSRF (Cross-Site Request Forgery) is when a malicious website tricks your
    browser into submitting a form to OUR site. To block it, every form we
    render contains a hidden random token that is also stored in the user's
    session. A forged form on another site cannot know the token.
    """
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


def register_security(app):
    @app.before_request
    def check_csrf_token():
        """Runs before every request. Rejects changes without the right token.

        Only "safe" methods, which never change anything, skip the check. A
        PUT or DELETE route added later is protected without extra work.
        """
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return None
        sent_token = request.form.get("csrf_token", "")
        expected_token = session.get("csrf_token", "")
        # compare_digest compares safely, without leaking timing information.
        if not expected_token or not secrets.compare_digest(sent_token, expected_token):
            abort(400, description="Your form session expired. Please reload the page and try again.")
        return None

    @app.after_request
    def add_security_headers(response):
        """Extra instructions to the browser that reduce common risks."""
        # Only load scripts, styles and images from our own site.
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; object-src 'none'; "
            "base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        return response


# ---------------------------------------------------------------------------
# Routes (pages)
# ---------------------------------------------------------------------------
def register_routes(app):

    # ----- Dashboard ------------------------------------------------------
    @app.route("/")
    def dashboard():
        counts = database.get_status_counts()
        recent_claims = database.list_claims(limit=5)
        return render_template("dashboard.html", counts=counts, recent_claims=recent_claims)

    # ----- All claims: search + filter ----------------------------------
    @app.route("/claims")
    def claims_list():
        # request.args holds values from the URL, e.g. /claims?status=completed&q=7KQ
        selected_status = request.args.get("status", "")
        search_text = normalise_reference(request.args.get("q", ""))[:20]

        if selected_status and selected_status not in STATUS_LABELS:
            flash("Unknown status filter. Showing all claims instead.", "error")
            selected_status = ""

        claims = database.list_claims(status=selected_status or None,
                                      reference_search=search_text or None)
        return render_template(
            "claims_list.html",
            claims=claims,
            selected_status=selected_status,
            search_text=search_text,
            total_claims=database.get_status_counts()["total"],
        )

    # ----- New claim form ------------------------------------------------
    @app.route("/claims/new", methods=["GET", "POST"])
    def new_claim():
        # GET = the user just opened the page: show an empty form.
        if request.method == "GET":
            return render_claim_form(form_values={}, errors={})

        # POST = the user submitted the form: validate it.
        clean_data, errors = validate_claim_form(request.form)

        if errors:
            # Show the form again with the user's values and the error messages.
            # Status 422 means "I understood the request, but the data is invalid".
            flash("Please correct the highlighted fields and submit again.", "error")
            return render_claim_form(form_values=request.form, errors=errors), 422

        try:
            reference = database.create_claim(clean_data)
        except database.SandboxFullError:
            flash(f"Your demo copy already has {database.MAX_CLAIMS_PER_SANDBOX} claims, the most allowed. "
                  "Use “Reset demo data” on the Demo admin page to start again.", "error")
            return render_claim_form(form_values=request.form, errors={}), 409
        except Exception:
            logger.exception("Failed to save a claim")
            flash("Sorry, something went wrong while saving your claim. Please try again.", "error")
            return render_claim_form(form_values=request.form, errors={}), 500

        flash("Your demo claim was submitted successfully.", "success")
        # Redirect after a successful POST (the "Post/Redirect/Get" pattern),
        # so refreshing the confirmation page doesn't submit the claim twice.
        return redirect(url_for("claim_confirmation", reference=reference))

    # ----- Confirmation --------------------------------------------------
    @app.route("/claims/<reference>/submitted")
    def claim_confirmation(reference):
        claim = find_claim_or_404(reference)
        return render_template(
            "confirmation.html", claim=claim, summary=build_claim_summary(claim),
            **claim_guidance(claim),
        )

    # ----- Claim details -------------------------------------------------
    @app.route("/claims/<reference>")
    def claim_detail(reference):
        claim = find_claim_or_404(reference)
        history = database.get_status_history(claim["id"])
        return render_template(
            "claim_detail.html",
            claim=claim,
            summary=build_claim_summary(claim),
            timeline=build_timeline(claim["status"], history),
            notice=status_notice(claim["status"], history),
            history=history,
            **claim_guidance(claim),
        )

    # ----- Tracking ------------------------------------------------------
    @app.route("/track")
    def track_claim():
        raw_reference = request.args.get("reference")
        context = {"reference": "", "error": None, "not_found": False,
                   "claim": None, "timeline": None, "notice": None}
        # HTTP status codes tell the browser (and tests) what happened:
        # 200 = OK, 400 = badly formatted input, 404 = not found.
        # Each branch sets its own code, so rewording a message can't change it.
        status_code = 200

        if raw_reference is not None:  # the user submitted the search form
            reference, error = validate_reference(raw_reference)
            context["reference"] = reference
            if error:
                context["error"] = error
                status_code = 400
            else:
                claim = database.get_claim_by_reference(reference)
                if claim is None:
                    status_code = 404
                    context["not_found"] = True
                    context["error"] = (
                        f"No claim was found with reference {reference}. "
                        "Please check it and try again."
                    )
                else:
                    history = database.get_status_history(claim["id"])
                    context["claim"] = claim
                    context["timeline"] = build_timeline(claim["status"], history)
                    context["notice"] = status_notice(claim["status"], history)

        return render_template("track.html", **context), status_code

    # ----- Demo admin ----------------------------------------------------
    @app.route("/admin")
    def admin_dashboard():
        selected_status = request.args.get("status", "")
        if selected_status not in STATUS_LABELS:
            selected_status = ""
        claims = database.list_claims(status=selected_status or None)
        return render_template(
            "admin.html",
            claims=claims,
            counts=database.get_status_counts(),
            selected_status=selected_status,
            complaints=database.list_complaints(),
            complaint_counts=database.get_complaint_counts(),
        )

    @app.route("/admin/claims/<reference>/status", methods=["POST"])
    def admin_update_status(reference):
        new_status = request.form.get("status", "")
        if new_status not in STATUS_LABELS:
            flash("That is not a valid demo status.", "error")
            return redirect(url_for("admin_dashboard"), code=303)

        # Pausing or declining a claim needs a reason the customer can read.
        note, note_error = validate_status_note(new_status, request.form.get("note"))
        if note_error:
            flash(f"Claim {reference} was not changed. {note_error}", "error")
            return redirect(url_for("admin_dashboard"), code=303)

        if database.update_claim_status(normalise_reference(reference), new_status, note):
            flash(f"Claim {reference} is now “{STATUS_LABELS[new_status]}” (simulated).",
                  "success")
        else:
            flash(f"Claim {reference} was not found.", "error")
        return redirect(url_for("admin_dashboard"), code=303)

    @app.route("/admin/reset-demo", methods=["POST"])
    def admin_reset_demo():
        database.reset_demo_data()
        flash("Your copy of the fictional demo data has been restored. All other claims in it were removed.",
              "success")
        # The form may say which page to go back to. We only accept names from
        # this fixed list, never a full URL, so the form can't be abused to
        # send people to another website (an "open redirect").
        allowed_pages = {"dashboard", "admin_dashboard"}
        return_to = request.form.get("return_to", "admin_dashboard")
        if return_to not in allowed_pages:
            return_to = "admin_dashboard"
        return redirect(url_for(return_to), code=303)

    @app.route("/admin/clear", methods=["POST"])
    def admin_clear_all():
        database.delete_all_claims()
        flash("All claims were deleted. Use “Reset demo data” to bring the demo back.",
              "success")
        return redirect(url_for("admin_dashboard"), code=303)

    @app.route("/admin/complaints/<reference>/resolve", methods=["POST"])
    def admin_resolve_complaint(reference):
        reference, error = validate_complaint_reference(reference)
        response_text, response_error = validate_complaint_response(request.form.get("response"))
        if error:
            flash("That complaint was not found.", "error")
        elif response_error:
            flash(f"Complaint {reference} was not answered. {response_error}", "error")
        elif database.resolve_complaint(reference, response_text):
            flash(f"Complaint {reference} was answered (simulated).", "success")
        else:
            flash("That complaint was not found.", "error")
        return redirect(url_for("admin_dashboard") + "#complaints", code=303)

    # ----- Complaints ----------------------------------------------------
    @app.route("/complaints/new", methods=["GET", "POST"])
    def new_complaint():
        if request.method == "GET":
            # A link from a claim page can fill in the claim reference.
            prefill = {"claim_reference": normalise_reference(request.args.get("claim", ""))[:20]}
            return render_complaint_form(form_values=prefill, errors={})

        clean_data, errors = validate_complaint_form(request.form, database.get_claim_by_reference)
        if errors:
            flash("Please correct the highlighted fields and submit again.", "error")
            return render_complaint_form(form_values=request.form, errors=errors), 422

        try:
            reference = database.create_complaint(clean_data)
        except database.SandboxFullError:
            flash(f"Your demo copy already has {database.MAX_COMPLAINTS_PER_SANDBOX} complaints, the most allowed. "
                  "Use “Reset demo data” on the Demo admin page to start again.", "error")
            return render_complaint_form(form_values=request.form, errors={}), 409
        except Exception:
            logger.exception("Failed to save a complaint")
            flash("Sorry, something went wrong while saving your complaint. Please try again.", "error")
            return render_complaint_form(form_values=request.form, errors={}), 500

        flash("Your demo complaint was received.", "success")
        return redirect(url_for("complaint_status", reference=reference))

    @app.route("/complaints/<reference>")
    def complaint_status(reference):
        reference, error = validate_complaint_reference(reference)
        complaint = None if error else database.get_complaint_by_reference(reference)
        if complaint is None:
            abort(404)
        return render_template("complaint_status.html", complaint=complaint)

    # ----- JSON API ------------------------------------------------------
    # These return JSON (data) instead of HTML (a page). JavaScript in the
    # browser calls them with fetch() and draws the result.
    @app.route("/api/stats")
    def api_stats():
        counts = database.get_status_counts()
        return jsonify({
            "total": counts["total"],
            "statuses": [
                {"key": step["key"], "label": step["label"], "count": counts[step["key"]]}
                for step in STATUS_STEPS
            ],
        })

    @app.route("/api/claims/<reference>/status")
    def api_claim_status(reference):
        reference, error = validate_reference(reference)
        if error:
            return jsonify({"error": error}), 400
        claim = database.get_claim_by_reference(reference)
        if claim is None:
            return jsonify({"error": "Claim not found."}), 404
        # Only non-personal fields are returned.
        return jsonify({
            "reference": claim["reference"],
            "status": claim["status"],
            "status_label": STATUS_LABELS[claim["status"]],
            "submitted_at": claim["submitted_at"],
            "updated_at": claim["updated_at"],
            "simulated": True,
        })


def render_claim_form(form_values, errors):
    """Render the new-claim form (shared by the GET and POST branches)."""
    # The allowed incident dates, in Qatar time, so the date picker greys out
    # everything else. validation.py checks the same range on the server.
    today = local_today()
    oldest = today - timedelta(days=MAX_INCIDENT_AGE_DAYS)
    return render_template(
        "new_claim.html",
        form_values=form_values,
        errors=errors,
        description_min=DESCRIPTION_MIN_LENGTH,
        description_max=DESCRIPTION_MAX_LENGTH,
        max_incident_age_days=MAX_INCIDENT_AGE_DAYS,
        incident_date_min=oldest.isoformat(),
        incident_date_max=today.isoformat(),
        vehicle_makes=VEHICLE_MAKES,
        vehicle_models=VEHICLE_MODELS,
    )


def render_complaint_form(form_values, errors):
    return render_template(
        "complaint_new.html",
        form_values=form_values,
        errors=errors,
        details_min=COMPLAINT_DETAILS_MIN_LENGTH,
        details_max=COMPLAINT_DETAILS_MAX_LENGTH,
    )


def claim_guidance(claim):
    """What the customer should know and do next, for the claim pages."""
    return {
        "route": claim_route(claim.get("cover_type"), claim.get("responsibility")),
        "checklist": documents_checklist(claim),
        "late": reported_late(claim),
    }


def find_claim_or_404(raw_reference):
    """Look up a claim by reference, or show the 'not found' page."""
    reference, error = validate_reference(raw_reference)
    if error:
        abort(404)
    claim = database.get_claim_by_reference(reference)
    if claim is None:
        abort(404)
    return claim


# ---------------------------------------------------------------------------
# Error pages
# ---------------------------------------------------------------------------
def register_error_handlers(app):
    @app.errorhandler(400)
    def bad_request(error):
        return render_template("error.html", code=400, title="Bad request",
                               message=error.description), 400

    @app.errorhandler(404)
    def not_found(error):
        return render_template("error.html", code=404, title="Page not found",
                               message="We couldn't find that page or claim."), 404

    @app.errorhandler(413)
    def too_large(error):
        return render_template("error.html", code=413, title="Submission too large",
                               message="The form you sent was too large."), 413

    @app.errorhandler(500)
    def server_error(error):
        # The real error is written to the terminal log, never shown to users,
        # because error details can reveal how the app works internally.
        logger.error("Internal server error: %s", error)
        return render_template("error.html", code=500, title="Something went wrong",
                               message="An unexpected error occurred. Please try again."), 500


# ---------------------------------------------------------------------------
# Start the development server when run directly: python app.py
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    application = create_app()
    # Debug mode shows detailed error pages AND allows running code from the
    # browser, so it must NEVER be on in production. It is off unless you
    # explicitly set CLAIMFLOW_DEBUG=1.
    debug_mode = os.environ.get("CLAIMFLOW_DEBUG") == "1"
    application.run(host="127.0.0.1", port=5000, debug=debug_mode)
