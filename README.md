# CrisisBridge AI

CrisisBridge AI is an AI-assisted disaster communication and response verification platform. It connects official warnings with citizen acknowledgement, emergency assistance requests, authority dispatch, and citizen-reported outcomes.

## Features

- **Citizen Portal:** view warnings and instructions, submit incident reports and emergency assistance requests, follow request status, and report whether dispatched assistance arrived.
- **Authority Portal:** create and distribute warnings, monitor affected response zones and communication gaps, triage assistance requests, dispatch response teams, review citizen feedback, and manage incidents and resources.
- **Emergency assistance workflow:** citizens submit requests; authorized staff acknowledge and dispatch; citizens submit arrival feedback; authorities can review the feedback and record resolution.
- **Gemini-assisted request understanding:** Google Gemini can extract and summarize emergency details. Human users remain responsible for review and response decisions.
- **Warning-to-action monitoring:** citizen responses, delivery/understanding indicators, zone-level status, and operational analytics.
- **Incident, resource, and response-zone management**, authentication, role-based access, notifications, and audit records.

AI availability depends on each installation's Gemini API key. Do not treat generated content as a substitute for emergency-service instructions or authority review.

## Technology

- Frontend: React 19, Vite 8, React Router, Leaflet, and CSS.
- Backend: Python, FastAPI, Pydantic, SQLAlchemy, and Uvicorn.
- Database: SQLite for local development; SQLAlchemy database URLs are configurable.
- AI: Google Gemini through the `google-genai` Python package.
- Authentication: JWT and bcrypt-backed password hashing.

## Repository layout

```text
.
├── backend/
│   ├── app/
│   │   ├── knowledge/       # Disaster guidance documents and retrieval data
│   │   ├── models/          # SQLAlchemy entities
│   │   ├── routers/         # FastAPI API routes
│   │   ├── schemas/         # Request and response models
│   │   ├── services/        # AI, auth, notifications, analytics, and domain logic
│   │   ├── config.py        # Environment-backed settings
│   │   ├── database.py      # SQLAlchemy engine and sessions
│   │   ├── main.py          # API app and safe schema initialization
│   │   └── migrations.py    # Non-destructive additive compatibility migrations
│   ├── tests/               # Backend workflow and API tests
│   ├── scripts/             # Operational maintenance scripts
│   ├── .env.example         # Safe backend environment template
│   ├── requirements.txt
│   └── run.py
├── frontend/
│   ├── public/              # Static images and icons
│   ├── src/
│   │   ├── components/      # Shared citizen, authority, map, and incident UI
│   │   ├── context/         # Authentication, notifications, WebSocket, and state
│   │   ├── pages/           # Citizen, authority, and administrator screens
│   │   ├── services/        # API clients
│   │   └── styles/          # Design system and page styles
│   ├── .env.example         # Safe Vite API URL template
│   ├── package.json
│   └── vite.config.js
├── .env.example             # Alternative backend/root environment template
├── .gitignore
├── package.json             # Root convenience scripts
└── requirements.txt         # Backend requirements convenience copy
```

## Prerequisites

- Git
- Python 3.10 or newer (Python 3.12 recommended)
- Node.js supported by Vite 8 (Node.js 20.19+ or 22.12+ recommended) and npm
- A Google Gemini API key for Gemini-powered emergency-request understanding

Each developer must configure their own API key, database, and environment variables. Local `.env` files and database files are intentionally not part of this repository.

## Clone and install

```bash
git clone https://github.com/pragyaanand196/CrisisBridgeAI.git
cd CrisisBridgeAI
```

### Backend setup

Create and activate a virtual environment from the repository root.

Windows PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r backend/requirements.txt
Copy-Item backend/.env.example backend/.env
```

Linux/macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r backend/requirements.txt
cp backend/.env.example backend/.env
```

Edit `backend/.env` and set at least:

```dotenv
DATABASE_URL=sqlite:///./crisisbridge.db
JWT_SECRET_KEY=replace-with-a-long-random-secret
AI_PROVIDER=gemini
GEMINI_API_KEY=your-google-gemini-api-key
```

Set a unique, randomly generated `JWT_SECRET_KEY` for every environment (for example, `python -c "import secrets; print(secrets.token_urlsafe(48))"`). If left unset, development uses a randomly generated, process-local key, so tokens will stop working after a backend restart. Production must always set a stable secret through its private environment configuration. Do not commit the resulting `.env` file.

### Obtain and configure a Gemini API key

1. Sign in to Google AI Studio and create your own key at [Google AI Studio API keys](https://aistudio.google.com/app/apikey).
2. Put the key in your local `backend/.env` as `GEMINI_API_KEY=...`; never put it in frontend variables, source files, screenshots, issue reports, or commits.
3. Keep `AI_PROVIDER=gemini`. The model can be selected with `GEMINI_MODEL` and `GEMINI_EXTRACTION_MODEL`; the template uses `gemini-2.5-flash`.
4. Restart the backend after changing environment variables. The backend logs whether a Gemini key is configured, but does not log the key itself.

### Frontend setup

From the repository root:

```bash
npm ci --prefix frontend
```

Copy the Vite template to a local environment file if the frontend API is not at its default:

Windows PowerShell:

```powershell
Copy-Item frontend/.env.example frontend/.env
```

Linux/macOS:

```bash
cp frontend/.env.example frontend/.env
```

Set `VITE_API_BASE_URL` to the backend API base, including `/api/v1` (local default: `http://127.0.0.1:8000/api/v1`). Vite environment variables are public to the browser: **never put API keys, passwords, or other secrets in `frontend/.env`**.

## Database initialization and migrations

For local development, the default SQLite database is `crisisbridge.db` in the working directory. Starting the API creates missing tables and runs the project's additive, non-destructive compatibility migrations. To run the compatibility migration explicitly from the repository root:

```bash
python -c "from backend.app.migrations import run_safe_migrations; run_safe_migrations()"
```

These steps create/extend schema; they do not import sample users or application records and do not intentionally delete existing records. Back up an existing database before changing the application version. Do not commit or upload SQLite databases, database dumps, or user records.

For a hosted production database, configure `DATABASE_URL` with the connection URL supported by SQLAlchemy and install/use the matching database driver. Protect credentials using the hosting provider's secret manager. SQLite is intended for local development and is generally not appropriate for multiple production workers or ephemeral hosting filesystems.

## Run locally

Run each service in a separate terminal from the repository root, with the Python virtual environment active:

Terminal 1 — backend:

```bash
npm run start:backend
```

The API is available at `http://127.0.0.1:8000`; OpenAPI docs are at `http://127.0.0.1:8000/docs`.

Terminal 2 — frontend:

```bash
npm run start:frontend
```

Vite normally serves the UI at `http://localhost:5173`. Register or sign in and use the role associated with the account to reach the Citizen or Authority Portal. The backend enforces role permissions; client-side navigation is not an authorization boundary.

## Development checks

From the repository root:

```bash
npm run build:frontend
cd frontend
npm run lint
cd ..
```

The assistance API test uses the configured database. To keep it isolated, set a disposable SQLite database first.

Windows PowerShell:

```powershell
$env:PYTHON_DOTENV_DISABLED = "1"
$env:DATABASE_URL = "sqlite:///./crisisbridge-test.db"
$env:JWT_SECRET_KEY = "test-only-key"
python -m pytest backend/tests/test_assistance_api_endpoints.py
Remove-Item Env:PYTHON_DOTENV_DISABLED, Env:DATABASE_URL, Env:JWT_SECRET_KEY
```

Linux/macOS:

```bash
PYTHON_DOTENV_DISABLED=1 DATABASE_URL=sqlite:///./crisisbridge-test.db JWT_SECRET_KEY=test-only-key python -m pytest backend/tests/test_assistance_api_endpoints.py
```

The test database file is ignored by Git. The root `package.json` also provides `npm run test:backend` and `npm run test:suite` for existing Python test scripts; check each script's database setup before running it against a database containing records.

## Production deployment

Deploy the frontend and API as separate services or through an explicitly configured reverse proxy:

1. Build the frontend with `npm ci --prefix frontend` and `npm run build:frontend`. Serve the generated `frontend/dist` as static files, with SPA history fallback to `index.html`.
2. Set `VITE_API_BASE_URL` to the public backend API URL plus `/api/v1` **at frontend build time**. Rebuild when it changes.
3. Install backend requirements and run the ASGI app with a production process manager, for example `uvicorn backend.app.main:app --host 0.0.0.0 --port 8000`. Configure worker count, health checks, HTTPS termination, and restarts in the chosen hosting platform.
4. Set `DATABASE_URL`, a strong unique `JWT_SECRET_KEY`, `CORS_ORIGINS` (a JSON list of the exact trusted frontend origins), and Gemini settings as deployment secrets/environment variables. Do not use wildcard CORS origins with credentials in production.
5. Use a persistent managed database and backups. Ensure the database driver for the selected database is installed. Restrict network access and apply migrations during a controlled deployment.
6. Configure HTTPS and WebSocket proxying for the app's live updates. Do not expose the database or backend administration endpoints publicly without appropriate controls.

The project does not include provider-specific deployment manifests. Confirm the hosting platform's Python/Node versions, persistent storage, outbound access to Google's Gemini API, CORS, WebSocket support, and secret-management configuration before production use.

## Troubleshooting

- **Frontend cannot reach API:** confirm the backend is running, `VITE_API_BASE_URL` includes `/api/v1`, and the frontend was restarted/rebuilt after changing `.env`.
- **CORS errors:** set backend `CORS_ORIGINS` to the exact UI origin (including scheme and port), then restart the backend.
- **Gemini requests fail:** verify `AI_PROVIDER=gemini`, the key is valid and enabled for the Gemini API, outbound access is available, and restart the backend. Do not paste the key into logs or support requests.
- **Database connection or schema errors:** verify `DATABASE_URL`, install the matching database driver, and review backend startup logs. Back up existing data before schema upgrades.
- **Port is already in use:** stop the process using port 8000 or 5173, or configure the server/Vite port and corresponding API/CORS settings consistently.

## Security and privacy

Environment files, database files and dumps, caches, dependency folders, logs, and private upload directories are excluded by `.gitignore`. Keep secrets in local files or the deployment platform's secret store. If a credential is ever committed, revoke/rotate it immediately; deleting it from the latest version does not remove it from Git history.
