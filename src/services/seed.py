from __future__ import annotations

from sqlalchemy import select

from ..db import SessionLocal
from ..models import Task


def run_seed() -> None:
    db = SessionLocal()
    try:
        existing = db.scalar(select(Task.task_id).limit(1))
        if existing:
            print("Seed skipped: tasks already exist")
            return

        seed_tasks = [
            Task(title="Monthly QC Review", category="QC", priority="High", recurrence_type="monthly", recurrence_rule="BYMONTHDAY=5"),
            Task(title="Monthly Competency Audit", category="Competency", priority="Med", recurrence_type="monthly", recurrence_rule="last_business_day"),
            Task(title="Quarterly Equipment Maintenance", category="Maintenance", priority="High", recurrence_type="quarterly"),
            Task(title="Weekly Admin Checklist", category="Admin", priority="Low", recurrence_type="weekly"),
        ]
        db.add_all(seed_tasks)
        db.commit()
        print("Seed complete")
    finally:
        db.close()


if __name__ == "__main__":
    run_seed()
