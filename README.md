# Room Booking QA Lab

An educational meeting-room booking application and a portfolio example of layered quality assurance. Built with Python, FastAPI, SQLite, pytest, Playwright, and Locust.

## Features

- List rooms and filter by minimum capacity and an available time interval.
- Create and cancel bookings. Overlapping bookings for the same room return HTTP 409; adjacent slots and simultaneous bookings in different rooms are allowed.
- Interactive API documentation at `/docs` and a small accessible web interface at `/`.
- SQLite test isolation: every API test uses its own temporary database.

Times must include a timezone offset. The API stores UTC timestamps. A booking uses a half-open interval `[start_at, end_at)`, so a meeting ending at 11:00 does not conflict with one starting at 11:00. `BEGIN IMMEDIATE` serializes SQLite booking writes before the overlap check.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test]'
uvicorn room_booking.main:app --reload
```

Open `http://127.0.0.1:8000/` for the interface or `/docs` for Swagger UI. Set `ROOM_BOOKING_DB=/path/to/file.db` to choose another database file.
On Windows PowerShell, activate the environment with `.\\.venv\\Scripts\\Activate.ps1` instead of `source`.

## Quality checks

```bash
ruff check .
ruff format --check .
pytest -m 'not ui' -q
python -m playwright install chromium
pytest -m ui -q
```

The non-browser suite covers API behavior, business rules, validation, timezones, and SQLite constraints. The three Playwright checks cover page structure, the search/book/cancel journey, and an invalid time interval. GitHub Actions runs the suites in separate jobs. If Chromium is unavailable locally, run the non-browser suite and use the UI job in Actions; do not report the UI checks as locally passed.

## Example request

```bash
curl -X POST http://127.0.0.1:8000/api/bookings \\
  -H 'Content-Type: application/json' \\
  -d '{"room_id":1,"title":"Team sync","start_at":"2030-03-10T10:00:00Z","end_at":"2030-03-10T11:00:00Z"}'
```

## Load test

Install `pip install -e '.[load]'`, start the app against a disposable database, then run `locust -f locustfile.py --host http://127.0.0.1:8000`. The sample workload is read-only and measures room listing and availability search. It is not a production capacity claim.

## Test strategy

| Layer | What it verifies | Why |
| --- | --- | --- |
| Database | Seed idempotency, foreign key, interval constraint | Invalid records cannot enter SQLite |
| API/business | Availability, conflicts, adjacency, cancellation, validation | Booking rules remain consistent |
| UI/E2E | Semantic controls and real user journey | Browser integration works |
| Load | Repeated read requests | Shows how to inspect latency and error rate |

This is a demo service without accounts or authorization. It is designed for local QA practice, not production scheduling.
