# ClaimFlow

A web app for reporting a car accident and tracking the insurance claim afterwards. Built with Python, Flask, SQLite and plain JavaScript.

This is a portfolio project, not a real insurance service. It does not assess, approve or reject claims, the claim statuses are simulated, and all the sample data is made up.

![ClaimFlow dashboard](docs/screenshots/dashboard.png)

## What it does

- A form for reporting a car accident in four short sections: your details, the incident, the vehicle, and the report, people and cover. It asks the questions an insurer needs first: was it reported to the police or Traffic Department (and the report number), was anyone hurt, is the policy comprehensive or third-party, and who the report says was responsible.
- Every answer is checked twice: in the browser as you type, and again on the server before anything is saved. If something is wrong, the form comes back with your answers kept and a message next to the field.
- Each claim gets a unique reference like CF-2026-7KQ4MX and a short written summary.
- After you submit, a "what happens next" section tells you which insurer usually handles this kind of claim, lists the documents to prepare, and reminds you not to admit fault or start repairs before approval. It warns you to call 999 if someone was hurt, and flags claims reported more than 72 hours after the accident. This is general guidance, and the page says so: the policy and the insurer decide.
- You can track a claim on a timeline: Submitted, Checking documents, Inspection, Repair or payment approved, Closed. Each step shows the usual time it takes. If the claim is waiting for you or was declined, the timeline shows where it stopped and the page shows the reason in plain words.
- You can make a complaint about a claim or the service. It gets its own reference (CP-...), is answered with reasons, and the page explains how to escalate to the regulator if you're still unhappy.
- A dashboard shows live numbers and a chart of claims by status.
- A demo admin page lets you move claims between statuses, answer complaints, see complaints counted by cause, filter claims, and reset the sample data. Pausing or declining a claim needs a written reason for the customer.
- Works on phones as well as desktops.
- Every visitor gets their own private copy of the demo (see below), so nothing one visitor types can be seen by anyone else.

## Private copies for every visitor

ClaimFlow is a public demo, so anyone can open it and type anything. To stop one visitor's claims, status changes or "Delete all" from reaching the next visitor:

- Everyone starts from the same clean demo data (5 claims, 2 complaints). Just looking around changes nothing and stores nothing.
- The first time a visitor changes something, ClaimFlow makes a private copy of the demo for them. Its random id is kept in their signed session cookie. Every page, search and API then reads and writes only that copy.
- Nobody else can see or change a visitor's copy, and the clean demo itself is never changed by anyone's actions.
- A copy unused for 7 days is deleted. There are also limits: at most 1,000 copies, and 50 claims and 50 complaints per copy, so the demo can't be used to fill the server's disk.
- "Reset demo data" and "Delete all claims" only affect the visitor's own copy.

On a server, set `CLAIMFLOW_SECRET_KEY` (see below). Without it, a new key is made each time the app restarts, and visitors lose the link to their copy (it is then deleted after 7 days like any unused copy).

## Based on

The claim steps, documents and wording follow published sources, not guesses:

- A Qatari motor third-party liability policy: written claim with the police report, notify within 72 hours, don't admit liability without the insurer's written consent.
- Public guides to car insurance claims in Qatar: police or Traffic Department report (or the Metrash SMS for minor accidents), repair permit before repairs, which insurer pays depending on who was responsible.
- The IAIS Insurance Core Principles, ICP 19 (Conduct of Business): 19.10 on telling claimants the status of their claim, the usual timeframes and the reasons for a decision; 19.11 on recording and answering complaints separately.
- The UAE unified motor policy, used only as a comparison.

It doesn't claim to follow any regulation in full. That would need a proper assessment.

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

Open http://127.0.0.1:5000 in your browser. The first run creates the database and adds five sample claims and two sample complaints. Press Ctrl + C in the terminal to stop the server.

Optional settings, as environment variables:

- `CLAIMFLOW_SECRET_KEY` sets the key used to sign session cookies. If it isn't set, a random one is made each time the app starts. Set it on a server, so visitors keep their private copy after a restart.
- `CLAIMFLOW_DATABASE_PATH` uses a different database file.
- `CLAIMFLOW_DEBUG=1` turns on Flask's debug mode. Only for development.
- `CLAIMFLOW_SECURE_COOKIES=1` marks the session cookie as HTTPS-only. Set it on a server that uses HTTPS. Leave it off on your own computer, where the address starts with `http://`, or the form's security check will fail.

Dates are worked out in Qatar time (UTC+3), whatever time zone the server's clock uses.

## Tests

```bash
python -m pytest
```

There are 128 tests. They cover submitting valid and invalid claims, answers that contradict each other, dates around midnight in Qatar, duplicate references, searching, tracking, status changes, the "what happens next" guidance, complaints, the dashboard numbers, data surviving a restart, upgrading an old database, visitors' private copies (one visitor's claims, deletions and status changes never reaching another), and the security checks below. Each test uses its own temporary database.

## Updating an existing copy

You don't need to delete anything: when the app starts, it upgrades an older database by itself. Older versions kept one shared set of claims that every visitor could see. Those rows were typed in by anonymous visitors, so the upgrade does not keep them (copying them into the clean demo would show them to everyone again). The tables are rebuilt with private copies and the fictional demo data is added back.

## Security

- All input is validated on the server, not just in the browser.
- Every database query uses placeholders, so user input can't be run as SQL. In searches, `%` and `_` are treated as plain characters.
- Every request that could change data (anything except GET, HEAD and OPTIONS) needs a CSRF token.
- User text is always escaped when shown on a page.
- The secret key comes from an environment variable, and debug mode is off by default.
- The database lives outside the folder the website serves, so it can't be downloaded.
- Error pages don't show internal details, and contact details are partly hidden on public pages.
- Each visitor's data is kept in a private copy that other visitors can't read or change, with limits on how much can be stored.

## What it would need before real use

- Logins for customers and staff, so people only see their own claims and the admin page is protected.
- A proper web server running over HTTPS, and a production database with backups.
- Compliance with data-protection rules such as GDPR.
- Rate limiting on the public form.
- Email updates when a claim's status changes.
- The guidance text checked by a claims professional in the country it's used in, and a proper assessment against the local insurance rules.

## Screenshots

Claim form with validation messages:

![Form validation](docs/screenshots/form-validation.png)

Confirmation after submitting:

![Confirmation](docs/screenshots/confirmation.png)

Tracking a claim that is waiting for the customer:

![Tracking timeline](docs/screenshots/tracking-timeline.png)

Demo admin page:

![Admin](docs/screenshots/admin.png)

A complaint and its answer:

![Complaint](docs/screenshots/complaint.png)

On a phone:

<img src="docs/screenshots/mobile-dashboard.png" alt="ClaimFlow on a phone" width="260">

## Credits

Icon shapes are adapted from Lucide (ISC licence). All names, emails, phone numbers and registrations in the sample data are fictional.
