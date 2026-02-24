from __future__ import annotations

from datetime import date
from pathlib import Path

from sqlalchemy import and_, select
from sqlalchemy.orm import Session, joinedload

from ..db import DATA_DIR
from ..models import TaskRun


def export_monthly_pack(db: Session, year: int, month: int) -> Path:
    month_start = date(year, month, 1)
    if month == 12:
        month_end = date(year, 12, 31)
    else:
        month_end = date(year, month + 1, 1).fromordinal(date(year, month + 1, 1).toordinal() - 1)

    runs = db.scalars(
        select(TaskRun)
        .options(joinedload(TaskRun.task), joinedload(TaskRun.evidence_items))
        .where(and_(TaskRun.period_start >= month_start, TaskRun.period_end <= month_end))
        .order_by(TaskRun.due_date_for_period)
    ).all()

    total = len(runs)
    completed = sum(1 for r in runs if r.completed_at)
    overdue = sum(1 for r in runs if not r.completed_at and r.due_date_for_period < date.today())

    body = [
        "<html><head><meta charset='utf-8'><title>LabOps Hub Monthly Pack</title></head><body>",
        f"<h1>LabOps Hub Monthly Pack: {year:04d}-{month:02d}</h1>",
        f"<p>Total runs: <strong>{total}</strong> | Completed: <strong>{completed}</strong> | Overdue: <strong>{overdue}</strong></p>",
        "<hr/>",
    ]

    for run in runs:
        body.append(
            f"<h3>{run.task.title} ({run.task.category})</h3><p>Due: {run.due_date_for_period} | Outcome: {run.outcome} | Completed: {run.completed_at or 'No'}</p>"
        )
        if run.notes:
            body.append(f"<p>Notes: {run.notes}</p>")
        body.append("<ul>")
        for ev in run.evidence_items:
            body.append(f"<li>{ev.type}: <a href='{ev.path_or_url}'>{ev.label or ev.path_or_url}</a></li>")
        body.append("</ul>")

    body.append("</body></html>")

    export_dir = DATA_DIR / "exports" / f"{year:04d}-{month:02d}"
    export_dir.mkdir(parents=True, exist_ok=True)
    output = export_dir / "monthly_pack.html"
    output.write_text("\n".join(body), encoding="utf-8")
    return output
