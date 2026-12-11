# PredictAI — Industrial Operations Workspace

This release extends the uploaded PredictAI MVP while retaining its Python/FastAPI/SQLite architecture.

## Included in this build

- Shared industrial dark UI and navigation.
- Overview dashboard with database-backed asset, readings, analysis, alert and work-order counts.
- Machine registry, detail profiles, edit and safe archive (historical records retained).
- Historical telemetry workspace; manual and CSV/XLSX imports remain supported.
- Existing descriptive analytics and Isolation Forest anomaly screening.
- Persisted alerts with acknowledgement and resolution status.
- Maintenance work orders with priority, assignment, due date and status lifecycle.
- Activity log for work-order, alert and machine administration events.
- CSV export of stored telemetry.
- Interactive Three.js motor Digital Twin with selectable stator, rotor, bearings, shaft and fan; measured RPM drives rotor motion, measured vibration drives a magnified displacement proxy, and measured temperature drives housing thermal shading. Latest stored telemetry is loaded from the authenticated machine API.
- SQLite schema upgrades using CREATE TABLE IF NOT EXISTS and a backward-compatible machine column addition.

## Important data and AI boundaries

The ZIP provided for this update did **not** include `predictai.db`. No personal database was bundled, reset, or replaced. On startup, the application initializes the new tables in the database path configured by `PREDICTAI_DB` (default: `PredictAI_MVP/predictai.db`). Back up your existing database before running any updated version.

Demo seed data is generated only when the companies table is empty and is marked `demo`. It is not physical machine telemetry. Hardware/ESP32 streaming integration is not configured; the Digital Twin displays the latest readings already stored in the database and refreshes them periodically.

Isolation Forest detects unusual patterns; it does not produce calibrated failure probability or verified root cause. The 3D motor view is a physics-informed kinematic/thermal visualization, not finite-element, CFD, electromagnetic or certified predictive simulation. Alerts can be managed as persistent records; threshold crossings are currently shown on machine details and are not automatically converted into alert records. PDF/Excel report generation is not included.

## Requirements

- Python 3.11–3.13 recommended.
- Windows 10/11, PowerShell and VS Code.
- Internet is needed to install Python packages. Three.js assets for the interactive Digital Twin and Chart.js assets in existing machine-detail pages require browser internet access.

## Windows setup

Open PowerShell in the extracted `PredictAI_MVP` folder:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Set a private session secret before running:

```powershell
$env:PREDICTAI_SECRET = "replace-with-a-long-random-secret"
```

If you already have a database, point to its exact path (make a backup first):

```powershell
$env:PREDICTAI_DB = "D:\\path\\to\\your\\predictai.db"
```

Start:

```powershell
python -m uvicorn predictai.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`.

## Demo accounts

Only for a fresh local demo database, the current seed accounts are:

| Role | Email | Password |
|---|---|---|
| Manager | manager@predictai.local | PredictAI123! |
| Engineer | engineer@predictai.local | PredictAI123! |

Do not use these demo credentials in a public deployment. Existing database accounts are preserved and should continue to be used when pointing `PREDICTAI_DB` at an existing database.

## Run tests

```powershell
python -m pytest -q
```

Tests use temporary databases. They do not need or modify your operational database.

## Project structure

- `predictai/main.py` — FastAPI routes and workflows
- `predictai/db.py` — SQLite schema and safe additive initialization
- `predictai/analytics.py` — descriptive statistics and anomaly screening
- `predictai/security.py` — password hashing
- `predictai/templates/` — application pages
- `predictai/static/` — styles
- `tests/` — automated tests

## Production readiness still required

Before production use: CSRF protection, HTTPS, secure secret management, password reset and user provisioning, audit retention policy, automated backups, robust exception logging, database migration versioning, pagination for large datasets, monitored hardware ingestion, verified machine-specific engineering limits, validated ML evaluation, and a security review. This is an enhanced MVP, not a safety-certified industrial control system.

## Device telemetry (ESP32 or any HTTP client)
1. Set limits on the machine page.
2. Issue a key (run again to rotate it): `python -m predictai.telemetry MTR-001`
3. POST to `/api/v1/telemetry` with header `x-device-key: <key>` and body
   `{"recorded_at":"2026-12-11T10:00:00Z","values":{"temperature_c":64.2,"vibration_mm_s":2.1}}`

A breach opens one alert per sensor. More than 20% past the limit is critical and opens a work order.
Use HTTPS outside a trusted lab network. Set `PREDICTAI_SECRET`, or sessions end at each restart.

## AI, reports and Docker
- AI analytics (`/ai`): per-machine Isolation Forest with SHAP, short forecasts, Excel export.
- AI4I benchmark: `python -m predictai.ml path/to/ai4i2020.csv` writes a versioned model and metrics to `models/`.
  The dataset is not included. Its features differ from the motor sensors, so it is not used on live machines.
- Docker: `PREDICTAI_SECRET=... docker compose up --build`
