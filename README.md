# ClaimFlow

A web app for reporting a car accident and tracking the insurance claim afterwards. Built with Python, Flask, SQLite and plain JavaScript.

This is a portfolio project, not a real insurance service. It does not assess, approve or reject claims, the claim statuses are simulated, and all the sample data is made up.

![ClaimFlow dashboard](docs/screenshots/dashboard.png)

## What it does

- A form for reporting an accident in four short sections: your details, the incident, the vehicle, and anything else (injuries, police, witnesses).
- Every answer is checked twice: in the browser as you type, and again on the server before anything is saved. If something is wrong, the form comes back with your answers kept and a message next to the field.
- Each claim gets a unique reference like CF-2026-7KQ4MX, and the confirmation page writes a short summary of what was reported.
- You can track a claim by its reference and see where it is on a four-step timeline: Submitted, Under review, Awaiting additional information, Completed.
- A dashboard shows live numbers and a chart of claims by status.
- A demo admin page lets you move claims between statuses, filter them, and reset the sample data.
- Works on phones as well as desktops.

## Built with

Python and Flask for the server, SQLite for the database, Jinja templates for the pages, and plain HTML, CSS and JavaScript in the browser. Tests are written with pytest. No frameworks on the frontend and no paid services or API keys.

## Running it locally

You need Python 3.10 or newer and Git.

```bash
git clone https://github.com/WafferStick/ClaimFlow.git
```

```bash
cd ClaimFlow
```

Create a virtual environment and install the packages. On Windows (PowerShell):

```bash
py -m venv .venv
```

```bash
.venv\Scripts\Activate.ps1
```

On macOS or Linux:

```bash
python3 -m venv .venv
```

```bash
source .venv/bin/activate
```

Then, on any system:

```bash
pip install -r requirements.txt
```

```bash
python app.py
```

Open http://127.0.0.1:5000 in your browser. The first run creates the database and adds five sample claims. Press Ctrl + C in the terminal to stop the server.

Optional settings, as environment variables:

- `CLAIMFLOW_SECRET_KEY` sets the key used to sign session cookies. If it isn't set, a random one is made each time the app starts.
- `CLAIMFLOW_DATABASE_PATH` uses a different database file.
- `CLAIMFLOW_DEBUG=1` turns on Flask's debug mode. Only for development.

## Tests

```bash
python -m pytest
```

There are 48 tests. They cover submitting valid and invalid claims, duplicate references, tracking, status changes, the dashboard numbers, data surviving a restart, and the security checks below. Each test uses its own temporary database.

## Security

- All input is validated on the server, not just in the browser.
- Every database query uses placeholders, so user input can't be run as SQL.
- Forms that change data carry a CSRF token.
- User text is always escaped when shown on a page.
- The secret key comes from an environment variable, and debug mode is off by default.
- The database lives outside the folder the website serves, so it can't be downloaded.
- Error pages don't show internal details, and contact details are partly hidden on public pages.

## What it would need before real use

- Logins for customers and staff, so people only see their own claims and the admin page is protected.
- A proper web server running over HTTPS, and a production database with backups.
- Compliance with data-protection rules such as GDPR.
- Rate limiting on the public form.
- Email updates when a claim's status changes.

## Screenshots

Claim form with validation messages:

![Form validation](docs/screenshots/form-validation.png)

Confirmation after submitting:

![Confirmation](docs/screenshots/confirmation.png)

Tracking a claim:

![Tracking timeline](docs/screenshots/tracking-timeline.png)

Demo admin page:

![Admin](docs/screenshots/admin.png)

On a phone:

<img src="docs/screenshots/mobile-dashboard.png" alt="ClaimFlow on a phone" width="260">

## Credits

Icon shapes are adapted from Lucide (ISC licence). All names, emails, phone numbers and registrations in the sample data are fictional.
