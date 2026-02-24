# LabOps Hub

LabOps Hub is a local FastAPI + Jinja2 dashboard for tracking recurring lab assignments and run-level evidence.

## Features
- Task CRUD with recurrence metadata
- Auto-generated recurring runs for current month (+ next month)
- Run detail with status updates (NotStarted/InProgress/Blocked/Done)
- Run evidence (link or file upload)
- Dashboard counters and due/overdue lists
- Monthly Pack HTML export to `data/exports/YYYY-MM/monthly_pack.html`
- Local-only SQLite storage (`data/labops_hub.db`)

## Setup
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run
```bash
uvicorn src.main:app --reload
```
Open: `http://127.0.0.1:8000`

## Work computer quick start (PowerShell)
1. Open **File Explorer** and browse to the repo folder (`LabOps-Hub`).
2. Click the address bar, type `powershell`, and press **Enter**.
   - This opens PowerShell directly in the repo folder.
3. Run:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m uvicorn src.main:app --host 127.0.0.1 --port 8000
```

4. Open `http://127.0.0.1:8000` in your browser.

If script execution is blocked for activation, run this once in that PowerShell window and retry activation:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

## How to add tasks
1. Go to **Tasks**.
2. Fill out **Create Task** form.
3. Use recurrence options:
   - `monthly` + `BYMONTHDAY=5`
   - `monthly` + `last_business_day`
   - `weekly`, `quarterly`, or `custom` + `every_30_days`

## How recurrence/runs work
- On dashboard/task operations, the app calls `ensure_runs_for_period(...)`.
- For recurring tasks (`recurrence_type != none`), it creates period runs if missing for:
  - current month period anchor
  - next month period anchor (optional, enabled in app)
- Runs capture period dates, due date, completion timestamp, outcome, notes, and evidence.

## Evidence storage
- Uploaded files are saved under: `data/evidence/YYYY-MM/`
- Link evidence stores URL in DB only.

## Export
- Go to **Exports**, choose month, generate report.
- Output path: `data/exports/YYYY-MM/monthly_pack.html`

## Optional seed data
```bash
python -m src.services.seed
```
