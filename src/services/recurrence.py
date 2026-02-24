from __future__ import annotations

import calendar
from datetime import date, timedelta

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from ..models import Task, TaskRun


def month_bounds(target: date) -> tuple[date, date]:
    start = target.replace(day=1)
    last_day = calendar.monthrange(target.year, target.month)[1]
    end = target.replace(day=last_day)
    return start, end


def quarter_bounds(target: date) -> tuple[date, date]:
    quarter = (target.month - 1) // 3
    start_month = quarter * 3 + 1
    start = date(target.year, start_month, 1)
    end_month = start_month + 2
    end_day = calendar.monthrange(target.year, end_month)[1]
    return start, date(target.year, end_month, end_day)


def compute_period(task: Task, anchor: date) -> tuple[date, date, date]:
    recurrence = task.recurrence_type
    rule = (task.recurrence_rule or "").strip()

    if recurrence == "weekly":
        start = anchor - timedelta(days=anchor.weekday())
        end = start + timedelta(days=6)
        due = end
    elif recurrence == "quarterly":
        start, end = quarter_bounds(anchor)
        due = end
    elif recurrence == "custom" and rule == "every_30_days":
        start = anchor
        end = anchor + timedelta(days=29)
        due = end
    else:  # monthly + default custom behavior + none
        start, end = month_bounds(anchor)
        if rule.startswith("BYMONTHDAY="):
            try:
                day = int(rule.split("=", 1)[1])
                day = min(day, end.day)
                due = start.replace(day=day)
            except ValueError:
                due = end
        elif rule == "last_business_day":
            due = end
            while due.weekday() >= 5:
                due -= timedelta(days=1)
        else:
            due = end

    return start, end, due


def ensure_runs_for_period(db: Session, anchor: date, include_next: bool = True) -> None:
    targets = [anchor]
    if include_next:
        targets.append((anchor.replace(day=28) + timedelta(days=4)).replace(day=1))

    tasks = db.scalars(select(Task).where(Task.recurrence_type != "none")).all()
    for task in tasks:
        for target in targets:
            start, end, due = compute_period(task, target)
            existing = db.scalar(
                select(TaskRun).where(
                    and_(TaskRun.task_id == task.task_id, TaskRun.period_start == start, TaskRun.period_end == end)
                )
            )
            if not existing:
                db.add(
                    TaskRun(
                        task_id=task.task_id,
                        period_start=start,
                        period_end=end,
                        due_date_for_period=due,
                        outcome="na",
                    )
                )
    db.commit()
