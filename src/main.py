from __future__ import annotations

import shutil
from datetime import date, datetime
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session, joinedload

from .db import Base, DATA_DIR, engine, get_db, init_data_dirs
from .models import Evidence, Task, TaskRun
from .services.exporting import export_monthly_pack
from .services.recurrence import ensure_runs_for_period

app = FastAPI(title="LabOps Hub")
app.mount("/static", StaticFiles(directory="src/static"), name="static")
templates = Jinja2Templates(directory="src/templates")


@app.on_event("startup")
def startup() -> None:
    init_data_dirs()
    Base.metadata.create_all(bind=engine)


def parse_links(raw_links: str | None) -> str | None:
    if not raw_links:
        return None
    cleaned = [line.strip() for line in raw_links.splitlines() if line.strip()]
    return "\n".join(cleaned) if cleaned else None


@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db)):
    ensure_runs_for_period(db, date.today(), include_next=True)

    today = date.today()
    soon = today.fromordinal(today.toordinal() + 14)

    due_soon = db.scalars(
        select(TaskRun).options(joinedload(TaskRun.task)).where(
            and_(TaskRun.completed_at.is_(None), TaskRun.due_date_for_period >= today, TaskRun.due_date_for_period <= soon)
        )
    ).all()
    overdue = db.scalars(
        select(TaskRun).options(joinedload(TaskRun.task)).where(
            and_(TaskRun.completed_at.is_(None), TaskRun.due_date_for_period < today)
        )
    ).all()
    done_count = db.scalar(select(func.count(TaskRun.run_id)).where(TaskRun.completed_at.is_not(None))) or 0

    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "due_soon": due_soon,
            "overdue": overdue,
            "due_soon_count": len(due_soon),
            "overdue_count": len(overdue),
            "done_count": done_count,
            "today": today,
        },
    )


@app.get("/tasks", response_class=HTMLResponse)
def list_tasks(request: Request, category: str | None = None, status: str | None = None, db: Session = Depends(get_db)):
    query = select(Task).order_by(Task.updated_at.desc())
    if category:
        query = query.where(Task.category == category)
    if status:
        query = query.where(Task.status == status)

    tasks = db.scalars(query).all()
    categories = db.scalars(select(Task.category).distinct()).all()

    return templates.TemplateResponse(
        "tasks.html", {"request": request, "tasks": tasks, "categories": categories, "category": category, "status": status}
    )


@app.post("/tasks")
def create_task(
    title: str = Form(...),
    description: str | None = Form(None),
    category: str = Form("Admin"),
    priority: str = Form("Med"),
    recurrence_type: str = Form("none"),
    recurrence_rule: str | None = Form(None),
    status: str = Form("NotStarted"),
    default_links: str | None = Form(None),
    db: Session = Depends(get_db),
):
    if not title.strip():
        raise HTTPException(status_code=400, detail="Title is required")
    task = Task(
        title=title.strip(),
        description=description,
        category=category,
        priority=priority,
        recurrence_type=recurrence_type,
        recurrence_rule=recurrence_rule,
        status=status,
        default_links=parse_links(default_links),
    )
    db.add(task)
    db.commit()
    ensure_runs_for_period(db, date.today(), include_next=True)
    return RedirectResponse(url=f"/tasks/{task.task_id}", status_code=303)


@app.get("/tasks/{task_id}", response_class=HTMLResponse)
def task_detail(task_id: str, request: Request, db: Session = Depends(get_db)):
    task = db.scalar(select(Task).where(Task.task_id == task_id))
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    runs = db.scalars(select(TaskRun).where(TaskRun.task_id == task_id).order_by(TaskRun.due_date_for_period.desc())).all()
    links = task.default_links.splitlines() if task.default_links else []
    return templates.TemplateResponse("task_detail.html", {"request": request, "task": task, "runs": runs, "links": links})


@app.post("/tasks/{task_id}/edit")
def edit_task(
    task_id: str,
    title: str = Form(...),
    description: str | None = Form(None),
    category: str = Form("Admin"),
    priority: str = Form("Med"),
    recurrence_type: str = Form("none"),
    recurrence_rule: str | None = Form(None),
    status: str = Form("NotStarted"),
    default_links: str | None = Form(None),
    db: Session = Depends(get_db),
):
    task = db.scalar(select(Task).where(Task.task_id == task_id))
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    if not title.strip():
        raise HTTPException(status_code=400, detail="Title is required")

    task.title = title.strip()
    task.description = description
    task.category = category
    task.priority = priority
    task.recurrence_type = recurrence_type
    task.recurrence_rule = recurrence_rule
    task.status = status
    task.default_links = parse_links(default_links)
    db.commit()
    ensure_runs_for_period(db, date.today(), include_next=True)
    return RedirectResponse(url=f"/tasks/{task.task_id}", status_code=303)


@app.post("/tasks/{task_id}/delete")
def delete_task(task_id: str, db: Session = Depends(get_db)):
    task = db.scalar(select(Task).where(Task.task_id == task_id))
    if task:
        db.delete(task)
        db.commit()
    return RedirectResponse(url="/tasks", status_code=303)


@app.get("/runs/{run_id}", response_class=HTMLResponse)
def run_detail(run_id: str, request: Request, db: Session = Depends(get_db)):
    run = db.scalar(select(TaskRun).options(joinedload(TaskRun.task), joinedload(TaskRun.evidence_items)).where(TaskRun.run_id == run_id))
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    links = run.task.default_links.splitlines() if run.task.default_links else []
    return templates.TemplateResponse("run_detail.html", {"request": request, "run": run, "default_links": links})


@app.post("/runs/{run_id}/status")
def set_run_status(
    run_id: str,
    status: str = Form(...),
    notes: str | None = Form(None),
    outcome: str = Form("na"),
    db: Session = Depends(get_db),
):
    run = db.scalar(select(TaskRun).options(joinedload(TaskRun.task)).where(TaskRun.run_id == run_id))
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    if status not in {"NotStarted", "InProgress", "Blocked", "Done"}:
        raise HTTPException(status_code=400, detail="Invalid status")

    run.task.status = status
    run.notes = notes
    run.outcome = outcome
    run.completed_at = datetime.utcnow() if status == "Done" else None
    db.commit()
    return RedirectResponse(url=f"/runs/{run_id}", status_code=303)


@app.post("/runs/{run_id}/evidence/link")
def add_evidence_link(
    run_id: str,
    label: str | None = Form(None),
    url: str = Form(...),
    db: Session = Depends(get_db),
):
    run = db.scalar(select(TaskRun).where(TaskRun.run_id == run_id))
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    if not url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="URL must start with http:// or https://")

    db.add(Evidence(run_id=run_id, type="link", label=label, path_or_url=url))
    db.commit()
    return RedirectResponse(url=f"/runs/{run_id}", status_code=303)


@app.post("/runs/{run_id}/evidence/file")
def upload_evidence_file(
    run_id: str,
    label: str | None = Form(None),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    run = db.scalar(select(TaskRun).where(TaskRun.run_id == run_id))
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    target_dir = DATA_DIR / "evidence" / run.period_start.strftime("%Y-%m")
    target_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(file.filename).name
    output_path = target_dir / safe_name
    with output_path.open("wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    db.add(Evidence(run_id=run_id, type="file", label=label or safe_name, path_or_url=str(output_path.relative_to(DATA_DIR.parent))))
    db.commit()
    return RedirectResponse(url=f"/runs/{run_id}", status_code=303)


@app.get("/exports", response_class=HTMLResponse)
def export_page(request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse("export.html", {"request": request, "message": None})


@app.post("/exports/monthly", response_class=HTMLResponse)
def export_monthly(request: Request, month: str = Form(...), db: Session = Depends(get_db)):
    try:
        year, m = [int(p) for p in month.split("-")]
    except Exception as exc:  # simple input validation
        raise HTTPException(status_code=400, detail="Month must be YYYY-MM") from exc

    output = export_monthly_pack(db, year, m)
    return templates.TemplateResponse("export.html", {"request": request, "message": f"Exported: {output}"})
