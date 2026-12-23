"""
config.py - Application settings in one place.

Why a separate file?
    Settings (where the database lives, the secret key, size limits) are not
    "logic". Keeping them here means you can change them without touching the
    code that handles requests.

Where do the values come from?
    Sensitive values (like the secret key) are read from ENVIRONMENT VARIABLES.
    An environment variable is a named value that lives in your terminal
    session, outside the code. That way secrets never get committed to GitHub.
"""

import os
import secrets
from datetime import timedelta

# The folder this file is in (the project root). We build other paths from it
# so the app works no matter which folder you launch it from.
PROJECT_FOLDER = os.path.dirname(os.path.abspath(__file__))

# The database file lives in database/, which is NOT inside static/.
# Flask only serves files from static/ to the browser, so the database file
# can never be downloaded through the website.
DEFAULT_DATABASE_PATH = os.path.join(PROJECT_FOLDER, "database", "claimflow.db")
SCHEMA_PATH = os.path.join(PROJECT_FOLDER, "database", "schema.sql")


def get_secret_key():
    """Return the secret key Flask uses to sign session cookies.

    1. If the CLAIMFLOW_SECRET_KEY environment variable is set, use it.
    2. Otherwise generate a random key for this run only. That is fine for a
       local demo, but every restart produces a new key (so open sessions reset).
    """
    key_from_environment = os.environ.get("CLAIMFLOW_SECRET_KEY")
    if key_from_environment:
        return key_from_environment

    print(
        "[ClaimFlow] Note: CLAIMFLOW_SECRET_KEY is not set, so a temporary "
        "random key is being used. This is fine for local development."
    )
    return secrets.token_hex(32)


class Config:
    """Default settings. Flask reads every UPPERCASE attribute of this class."""

    SECRET_KEY = get_secret_key()
    DATABASE_PATH = os.environ.get("CLAIMFLOW_DATABASE_PATH", DEFAULT_DATABASE_PATH)

    # Reject request bodies larger than 64 KB. Our form is tiny, so anything
    # bigger is a mistake or an attack.
    MAX_CONTENT_LENGTH = 64 * 1024

    # Session cookie hardening: JavaScript cannot read the cookie, and the
    # browser will not send it along with most cross-site requests.
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    # "Secure" cookies are only ever sent over HTTPS, so nobody on the same
    # Wi-Fi can read them. It is switched on by an environment variable because
    # `python app.py` on your own computer uses plain HTTP, and the cookie
    # (and with it the form's security token) would then never come back.
    SESSION_COOKIE_SECURE = os.environ.get("CLAIMFLOW_SECURE_COOKIES") == "1"

    # How long a visitor's cookie (and with it their private copy of the
    # demo) is kept. Matches database.SANDBOX_IDLE_DAYS.
    PERMANENT_SESSION_LIFETIME = timedelta(days=7)

    # Insert the fictional demo claims the first time the database is created.
    SEED_DEMO_DATA = True
