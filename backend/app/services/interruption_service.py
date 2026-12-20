"""Notice that the server was off or asleep during an exam, so the class does not lose that time."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from app.db.locks import EXAM_WRITE_LOCK
from app.db.models import Attempt, Exam
from app.services.audit_service import record_audit_event
from app.services.exam_service import ensure_aware
from sqlalchemy import func, select
from sqlalchemy.orm import Session

MAX_SILENCE_S = 30


def _last_known_alive(db: Session, exam: Exam, now: datetime) -> datetime:
    last = exam.last_alive_at
    if last is None:  # started by v0.1.1, which did not record this
        last = db.execute(
            select(func.max(Attempt.last_heartbeat_at)).where(Attempt.exam_id == exam.id)
        ).scalar_one_or_none()
    return min(now, ensure_aware(last or exam.start_at or now))


def server_was_silent(db: Session, exam: Exam, now: datetime) -> bool:
    """True from the moment the laptop wakes until the sweeper has paused the exam.

    Nothing may be judged by the clock in between: the class has not had that time.
    """
    if exam.status != "RUNNING" or exam.paused_at is not None:
        return False
    return (now - _last_known_alive(db, exam, now)).total_seconds() > MAX_SILENCE_S


def mark_alive_or_interrupted(db: Session, *, now: datetime, startup: bool) -> list[str]:
    """Record that running exams are being served, or pause the ones that were not; returns the latter."""
    with EXAM_WRITE_LOCK:
        db.expire_all()
        exams = (
            db.execute(select(Exam).where(Exam.status == "RUNNING", Exam.paused_at.is_(None)))
            .scalars()
            .all()
        )
        interrupted: list[str] = []
        for exam in exams:
            last = _last_known_alive(db, exam, now)
            gap_s = (now - last).total_seconds()
            if not startup and gap_s <= MAX_SILENCE_S:
                exam.last_alive_at = now
                continue
            exam.interrupted_from = last
            exam.paused_at = last
            exam.interrupted_at = now
            interrupted.append(exam.id)
            record_audit_event(
                db,
                actor_type="system",
                actor_id="server",
                action="EXAM_INTERRUPTED",
                target_type="exam",
                target_id=exam.id,
                details={"from": last.isoformat(), "detected_at": now.isoformat(), "gap_s": int(gap_s)},
            )
        db.commit()
        return interrupted


def interruption_payload(exam: Exam) -> dict[str, Any] | None:
    """What the teacher must decide about, or None when there is nothing to decide."""
    if exam.status != "RUNNING" or exam.interrupted_from is None or exam.interrupted_at is None:
        return None
    start, detected = ensure_aware(exam.interrupted_from), ensure_aware(exam.interrupted_at)
    return {
        "from": start.isoformat(),
        "detected_at": detected.isoformat(),
        "gap_s": int((detected - start).total_seconds()),
    }
