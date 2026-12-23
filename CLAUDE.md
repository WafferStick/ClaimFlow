# Working in ClaimFlow

A Flask + SQLite portfolio demo of a motor insurance claims tracker. The
person you are working with is learning: explain changes in plain English.

## Ground rules

- Never claim something works unless you ran it (`python -m pytest`, and a
  real browser for page changes). Report failing tests as they are.
- No secrets in code, commits or chat. `CLAIMFLOW_SECRET_KEY` goes in the
  host's settings.
- All data is fictional. Collect only what the form needs.
- Public demo: every visitor has a private copy of the data (see
  "Private copies" in README.md and database.py). Every new query must be
  limited to `reading_sandbox()`, and every change must go through
  `writing_sandbox()`. One visitor's input must never reach another visitor
  or change the clean 'demo' copy. tests/test_private_copies.py checks this
  with two visitors; add to it when you add a page or API that saves data.
- Times are stored in UTC; "today" uses Qatar time (`local_today`).
