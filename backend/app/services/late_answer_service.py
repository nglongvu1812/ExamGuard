"""Answers that reach the server after time is up: stored apart, scored only if the teacher accepts."""

from __future__ import annotations

import json
import uuid
from datetime import datetime

from app.db.models import Attempt, Exam, LateAnswer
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
