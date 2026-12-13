# OutThere · Event Ticket Booking System

OutThere is a React and Tailwind single-page app backed by a FastAPI API and persistent SQLite database. Customers can register, find upcoming events, book tickets and cancel their own bookings. Administrators can create, edit and delete upcoming events and add seats.

## Run locally

Use Python 3.12 and Node.js 24, the versions used for verification. Open two terminals in the repository.

**Terminal 1 (backend, Bash or Git Bash):**

```bash
cd backend
python -m venv .venv
source .venv/bin/activate             # macOS/Linux
# On Windows Git Bash use: source .venv/Scripts/activate
python -m pip install -r requirements.txt
export JWT_SECRET=$(python -c 'import secrets; print(secrets.token_hex(32))')
export ADMIN_EMAIL=admin@example.test
export ADMIN_PASSWORD='local-admin-password'
python -m uvicorn app:production_app --factory --host 127.0.0.1 --port 8000
```

**Terminal 2 (frontend):**

```bash
cd frontend
npm ci
npm run dev
```

Open [http://localhost:5173](http://localhost:5173) and sign in as the configured admin to create an event with a future date. Sign out, register a separate customer, and use **Explore** and **My bookings**. The [API docs](http://127.0.0.1:8000/docs) are available while the backend is running.

The API creates `backend/events.sqlite3` by default. Set `DB_PATH` to use a different persistent disk location. Keep `JWT_SECRET` stable if existing sessions should survive a restart, and use a unique admin password. Bootstrap settings create an admin account once; they do not reset existing credentials. For a local production-build check, run `npm run build` then `npm run preview` in the frontend while the API is running. Vite proxies `/api` to port 8000 in both modes; a separately hosted frontend needs an equivalent reverse proxy.

## API

Event and booking routes require a signed Bearer token. Admin authorization is checked server-side, not just in the UI.

| Route | Action |
| --- | --- |
| `POST /api/auth/register`, `POST /api/auth/login` | Register or sign in and receive a JWT |
| `GET /api/events`, `GET /api/events/search` | List upcoming events; filter by `name`, `venue`, `category`, `startDate`, `endDate`, `minPrice`, `maxPrice` |
| `POST /api/events`, `PUT /api/events/:id`, `DELETE /api/events/:id` | Create, edit or delete an event (admin) |
| `POST /api/events/:id/add-seats` | Increase inventory with `{"seats": 50}` (admin) |
| `POST /api/events/:id/book` | Book tickets with `{"tickets": 2}` |
| `GET /api/bookings/me`, `POST /api/bookings/:id/cancel` | List personal bookings or cancel one before the event starts |

### Design decisions

- Event codes are unique. Event times are stored in UTC and shown in the browser’s local time. Date and price range endpoints are inclusive.
- SQLite `BEGIN IMMEDIATE` serializes writes that consume or restore seats. An unsuccessful operation rolls back. Ordinary event edits in the UI omit inventory so a stale editor cannot undo a concurrent booking.
- Prices are stored as integer minor units. Booking totals are recorded at the time of purchase, so changing the event price does not change past totals. The UI displays INR.
- An event with confirmed bookings cannot be deleted. Other deletions are soft, so cancelled bookings retain their event details. The admin interface shows upcoming events; API operations cover known event IDs.

## Verification

### Backend

Use the backend environment above:

```bash
python -m pytest -q --cov=app --cov-report=term-missing
```

Tests use on-disk temporary databases and cover authentication, role checks, duplicate event codes, filters, invalid requests with unchanged inventory, concurrent reservations, historical prices, cancellation rules, persistence across restarts, and production configuration. See the [actual backend report](test-report.txt), [independent baseline](reports/backend-baseline.txt), and [failing pre-fix run](reports/backend-red.txt).

### Frontend

Stop any app servers already running on ports 8000 and 5173. From `frontend/` (with the backend Python environment active):

```bash
npm ci
npm run typecheck
npm run build
npx playwright install chromium
E2E_PREVIEW=1 npm run test:e2e
```

Playwright starts a fresh API and renders the production build in Chromium. The browser suite covers admin creation, editing, deletion and adding seats; customer registration and login; filters, booking and cancellation; sold-out and past-event behavior; the stale admin edit regression; and the mobile layout. Optional: set `SCREENSHOT_DIR` to an absolute path to capture screenshots, or `CHROMIUM_PATH` to an existing Chromium executable. See the [actual frontend report](reports/frontend.txt) and [stale inventory red run](reports/frontend-red.txt) and [event-start red run](reports/frontend-time-red.txt).

The original commits contain the initial red/green sequence, and subsequent commits contain a failing regression test before its fix. GitHub Actions is configured to run the backend suite, typecheck and build the frontend, and run the browser suite. The checks ran locally; no hosted GitHub Actions run or live deployment is claimed.

## Screenshots

These are Chromium captures from the end-to-end test running against the app and SQLite API with test data.

| Explore | Booking |
| --- | --- |
| ![Desktop event listing](screenshots/explore-desktop.png) | ![Ticket selection dialog](screenshots/book-tickets-desktop.png) |
| **My bookings** | **Admin controls** |
| ![Customer’s booking history](screenshots/my-bookings-desktop.png) | ![Admin event controls](screenshots/admin-desktop.png) |

[Open the mobile Explore screenshot](screenshots/explore-mobile.png).

## My AI Usage

ChatGPT generated the initial FastAPI backend, API tests, React interface, README and commits. The follow-up used ChatGPT Dot to rerun the baseline, write regression tests, reproduce the inventory overwrite and invalid-range behavior, fix those issues, run the browser workflow, capture actual screenshots, and produce this bundle. Ruff and Prettier formatted the source; pytest and Playwright verified behavior.

AI made it faster to write the checks and trace a cross-user bug. The existing API coverage alone did not reveal that the form submitted an old seat count. The browser test demonstrated the problem using two live sessions, and running the same test again showed that saving a new price no longer added seats back. The reports distinguish actual execution from what was not verified. AI-assisted commits identify ChatGPT as a co-author; this record does not claim manual implementation by the candidate. See [prompts/](prompts/) for conversation records and their status.
