"""Answers that reach the server after time is up: stored apart, scored only if the teacher accepts."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Any

from app.db.models import (
    AnswerRevision,
    Attempt,
    Exam,
    ExamQuestion,
    LateAnswer,
    Student,
    Submission,
)
from sqlalchemy import ColumnElement, exists, select
from sqlalchemy.orm import Session


def store_late_answer(
    db: Session,
    *,
    attempt: Attempt,
    exam: Exam,
    question_version_id: str,
    selected_option_ids: list[str],
    idempotency_key: str,
    client_timestamp: str | None,
    reason: str,
    now: datetime,
) -> LateAnswer:
    """Commit one late answer. The caller holds EXAM_WRITE_LOCK and has ruled out a repeated key."""
    late = LateAnswer(
        id=str(uuid.uuid4()),
        exam_id=exam.id,
        attempt_id=attempt.id,
        question_version_id=question_version_id,
        selected_option_ids_json=json.dumps(selected_option_ids),
        idempotency_key=idempotency_key,
        client_timestamp=client_timestamp[:64] if client_timestamp else None,
        received_at=now,
        reason=reason,
        decision="PENDING",
    )
    db.add(late)
    db.commit()
    return late


def _late_answers_that_matter(db: Session, *conditions: ColumnElement[bool]) -> list[LateAnswer]:
    """Oldest first, leaving out questions the student answered again in time (after extra time was given)."""
    answered_again = exists().where(
        AnswerRevision.attempt_id == LateAnswer.attempt_id,
        AnswerRevision.question_version_id == LateAnswer.question_version_id,
        AnswerRevision.committed_at > LateAnswer.received_at,
    )
    return list(
        db.execute(
            select(LateAnswer).where(*conditions, ~answered_again).order_by(LateAnswer.received_at.asc())
        )
        .scalars()
        .all()
    )


def accepted_late_answers(db: Session, attempt_id: str) -> dict[str, list[str]]:
    """The newest accepted late answer of each question."""
    rows = _late_answers_that_matter(
        db, LateAnswer.attempt_id == attempt_id, LateAnswer.decision == "ACCEPTED"
    )
    return {row.question_version_id: json.loads(row.selected_option_ids_json) for row in rows}


def scored_answers(db: Session, submission: Submission) -> dict[str, list[str]]:
    """The untouched submission plus the late answers the teacher accepted."""
    snapshot: dict[str, list[str]] = json.loads(submission.answer_snapshot_json)
    return snapshot | accepted_late_answers(db, submission.attempt_id)


def pending_late_attempt_ids(db: Session, exam_id: str) -> set[str]:
    rows = _late_answers_that_matter(
        db, LateAnswer.exam_id == exam_id, LateAnswer.decision == "PENDING"
    )
    return {row.attempt_id for row in rows}


def shown_pending_ids(db: Session, attempt_id: str) -> set[str]:
    """The pending late answers on the teacher's screen: the newest of each question."""
    rows = _late_answers_that_matter(
        db, LateAnswer.attempt_id == attempt_id, LateAnswer.decision == "PENDING"
    )
    return set({row.question_version_id: row.id for row in rows}.values())


def late_answer_groups(
    db: Session, *, exam_id: str, student_id: str | None = None
) -> list[dict[str, Any]]:
    """Late answers for the teacher, one group per student and decision."""
    groups: dict[tuple[str, str], dict[str, LateAnswer]] = {}
    for row in _late_answers_that_matter(db, LateAnswer.exam_id == exam_id):
        groups.setdefault((row.attempt_id, row.decision), {})[row.question_version_id] = row
    if not groups:
        return []

    positions: dict[str, int] = {
        eq.question_version_id: eq.position
        for eq in db.execute(select(ExamQuestion).where(ExamQuestion.exam_id == exam_id)).scalars()
    }
    result: list[dict[str, Any]] = []
    for (attempt_id, decision), newest in groups.items():
        attempt = db.get(Attempt, attempt_id)
        student = db.get(Student, attempt.student_id) if attempt else None
        if student is None or (student_id is not None and student.id != student_id):
            continue
        submission = db.execute(
            select(Submission).where(Submission.attempt_id == attempt_id)
        ).scalar_one_or_none()
        previous: dict[str, list[str]] = json.loads(submission.answer_snapshot_json) if submission else {}
        if decision == "PENDING":
            previous |= accepted_late_answers(db, attempt_id)
        rows = sorted(newest.values(), key=lambda row: positions.get(row.question_version_id, 0))
        result.append(
            {
                "attempt_id": attempt_id,
                "roster_code": student.roster_code,
                "full_name": student.full_name,
                "decision": decision,
                "decision_reason": rows[0].decision_reason,
                "items": [
                    {
                        "late_answer_id": row.id,
                        "question_version_id": row.question_version_id,
                        "position": positions.get(row.question_version_id, 0),
                        "previous_option_ids": previous.get(row.question_version_id, []),
                        "selected_option_ids": json.loads(row.selected_option_ids_json),
                        "client_timestamp": row.client_timestamp,
                        "received_at": row.received_at.replace(tzinfo=UTC).isoformat(),
                    }
                    for row in rows
                ],
            }
        )
    return sorted(result, key=lambda g: (g["decision"] != "PENDING", g["roster_code"]))
