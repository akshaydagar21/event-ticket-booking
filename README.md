# OutThere — Event Ticket Booking System

A React/Tailwind SPA and FastAPI REST API backed by persistent SQLite. Users discover upcoming events, book tickets and cancel bookings. Administrators manage events and availability.

## Local setup
Requires Python 3.11+ and Node 22+. From the repository root:

```bash
cd backend
python -m venv .venv
# Git Bash on Windows:
source .venv/Scripts/activate
# Linux/macOS instead: source .venv/bin/activate
pip install -r requirements.txt
export JWT_SECRET=$(python -c 'import secrets; print(secrets.token_hex(32))')
export ADMIN_EMAIL=admin@example.com
export ADMIN_PASSWORD='local-admin-password'
python -m uvicorn app:production_app --factory --reload
```

In another terminal, from the root:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. Sign in with the configured administrator to create future events. Register a separate user to book them. API documentation: http://localhost:8000/docs. The database is created automatically in `backend/events.sqlite3`. Keep the JWT secret stable across restarts. Use a strong unique admin password outside local development. Admin bootstrap only inserts a new account, not updates existing passwords.

## Architecture and decisions

FastAPI validates input, authenticates signed JWTs and checks roles server-side. SQLite foreign keys and unique event codes enforce integrity. Write transactions use BEGIN IMMEDIATE to serialize competing bookings and cancellations. Prices are stored in integer minor units, preserving the original total even after event price changes. Dates are normalized to UTC. Deletion is soft and rejected when confirmed bookings exist to preserve booking history. The UI displays INR as a chosen currency. The admin dashboard currently lists upcoming events only.

## API

- POST /api/auth/register, /api/auth/login
- GET /api/events, /api/events/search (name, venue, category, startDate, endDate, minPrice, maxPrice)
- POST /api/events; PUT and DELETE /api/events/:id (admin)
- POST /api/events/:id/book; POST /api/events/:id/add-seats (admin for add-seats)
- GET /api/bookings/me; POST /api/bookings/:id/cancel

All event and booking endpoints require a Bearer token. Event fields: code, name, venue, category, date (timezone-aware ISO 8601), price, seats.

## Testing

From backend: `python -m pytest -q --cov=app --cov-report=term-missing`. See `test-report.txt` for actual results. Tests use temporary on-disk databases. The initial red phase was executed before the API existed and failed at import; the first implementation passed ten tests and failed one login validation test, then the fix passed all eleven. This is a coarse-grained TDD cycle, not separate cycles for each endpoint. The latest run passes 12 tests with 99% statement coverage. A GitHub Actions workflow checks backend tests and frontend build on push and pull request. It has not been run on GitHub. Frontend dependencies could not be downloaded in the generation environment; a temporary compatibility preview was transpiled but Chromium blocked local navigation. The normal frontend build and browser testing remain pending.

## Screenshots

Pending actual local frontend execution. No mock screenshots are represented as running software.

## My AI Usage

ChatGPT generated the initial repository, backend tests and implementation, React UI, documentation, and Git commits. It executed the backend tests and fixed the observed login validation failure. AI accelerated implementation and helped identify transaction and validation requirements. The candidate should review and understand the code and independently verify the UI before submission. No claim of manual candidate implementation is made. AI-assisted commits include a co-author trailer. The original conversation must be exported or shared and added to `prompts/` before submission; the generation environment cannot export the original chat itself.
