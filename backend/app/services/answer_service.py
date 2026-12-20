"""Student exam paper delivery (zero key leak), commit-before-ACK idempotent answer writes, sync & submit."""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from app.core.errors import student_error
from app.db.locks import EXAM_WRITE_LOCK
from app.db.models import (
    AnswerRevision,
    Attempt,
    Exam,
    ExamQuestion,
    Incident,
    LateAnswer,
    QuestionVersion,
    Submission,
)
from app.security.auth import StudentPrincipal
from app.services.audit_service import record_audit_event
from app.services.exam_service import (
    compute_remaining_seconds,
    ensure_aware,
    ensure_student_permutation,
)
from app.services.interruption_service import server_was_silent
from app.services.late_answer_service import store_late_answer
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

OPTION_LETTERS = "ABCDEFGHIJ"
IN_FLIGHT_TOLERANCE = timedelta(seconds=5)
# The student did not choose to hand these in, so answers still on the phone may follow as late answers.
AUTO_SUBMISSION_MODES = {"teacher_close_auto", "deadline_auto"}


@dataclass(frozen=True)
class AnswerAckResult:
    attempt_id: str
    question_version_id: str
    selected_option_ids: list[str]
    server_revision: int
    idempotency_key: str
    committed_at: datetime
    duplicate: bool
    late: bool = False


@dataclass(frozen=True)
class SubmitAttemptResult:
    submission: Submission
    already_submitted: bool


def _validate_student_attempt_ownership(
    db: Session,
    *,
    attempt_id: str,
    student: StudentPrincipal,
) -> tuple[Attempt, Exam]:
    if attempt_id != student.attempt_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Không có quyền truy cập bài làm của học sinh khác.",
        )
    attempt = db.get(Attempt, attempt_id)
    if attempt is None or attempt.student_id != student.student_id:
        raise HTTPException(status_code=404, detail="Không tìm thấy phiên thi.")
    if attempt.session_id != student.session_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Phiên thiết bị đã bị giáo viên đặt lại hoặc thay thế.",
        )
    exam = db.get(Exam, attempt.exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Kỳ thi không tồn tại.")
    return attempt, exam


def _latest_answers_map(db: Session, attempt_id: str) -> dict[str, dict[str, Any]]:
    revs = (
        db.execute(
            select(AnswerRevision)
            .where(AnswerRevision.attempt_id == attempt_id)
            .order_by(AnswerRevision.revision.asc(), AnswerRevision.committed_at.asc())
        )
        .scalars()
        .all()
    )
    out: dict[str, dict[str, Any]] = {}
    for r in revs:
        out[r.question_version_id] = {
            "selected_option_ids": list(json.loads(r.selected_option_ids_json)),
            "server_revision": r.revision,
            "committed_at": r.committed_at.isoformat(),
        }
    return out


def get_student_paper_payload(db: Session, *, student: StudentPrincipal) -> dict[str, Any]:
    """Return personalized shuffled exam paper NEVER containing answer_key_versions."""
    attempt, exam = _validate_student_attempt_ownership(
        db,
        attempt_id=student.attempt_id,
        student=student,
    )
    if attempt.state == "PENDING_APPROVAL":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Giáo viên chưa duyệt học sinh vào phòng thi.",
        )
    if exam.status != "RUNNING":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Phòng thi chưa mở đề hoặc đã đóng.",
        )
    if attempt.state in {"LOCKED_PENDING_REVIEW", "ENDED_WITH_REVIEW"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bài thi đang tạm khóa chờ giáo viên xác minh.",
        )
    if attempt.state == "SUBMITTED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Bạn đã nộp bài thi này.",
        )

    now = datetime.now(UTC)
    if attempt.state == "READY":
        attempt.state = "ACTIVE"
        attempt.presence_state = "ACTIVE"
        attempt.last_heartbeat_at = now
        attempt.last_seen = now
        if attempt.started_at is None:
            attempt.started_at = now
        db.commit()
        db.refresh(attempt)
    elif attempt.state == "ACTIVE" and attempt.last_heartbeat_at is None:
        attempt.presence_state = "ACTIVE"
        attempt.last_heartbeat_at = now
        attempt.last_seen = now
        db.commit()

    perm = ensure_student_permutation(db, exam=exam, student_id=student.student_id)
    db.commit()

    q_order: list[str] = json.loads(perm.question_order_json)
    opt_order_map: dict[str, list[str]] = json.loads(perm.option_order_json)

    versions = {
        qv.id: qv
        for qv in db.execute(select(QuestionVersion).where(QuestionVersion.id.in_(q_order)))
        .scalars()
        .all()
    }

    questions_payload: list[dict[str, Any]] = []
    for display_idx, qvid in enumerate(q_order, start=1):
        qv = versions[qvid]
        blocks = json.loads(qv.content_blocks_json)
        raw_options = json.loads(qv.options_json)
        opt_by_id = {str(o["option_id"]): o for o in raw_options}
        ordered_opt_ids = opt_order_map.get(qvid, list(opt_by_id.keys()))

        display_options = []
        for o_idx, oid in enumerate(ordered_opt_ids):
            if oid not in opt_by_id:
                continue
            label = OPTION_LETTERS[o_idx] if o_idx < len(OPTION_LETTERS) else str(o_idx + 1)
            display_options.append(
                {
                    "option_id": oid,
                    "display_label": label,
                    "blocks": opt_by_id[oid]["blocks"],
                }
            )

        questions_payload.append(
            {
                "position": display_idx,
                "question_version_id": qvid,
                "blocks": blocks,
                "options": display_options,
            }
        )

    heartbeat_s = 3
    try:
        raw_pol = json.loads(exam.policy_json or "{}")
        if isinstance(raw_pol, dict) and isinstance(raw_pol.get("heartbeat_s"), int | float):
            heartbeat_s = max(1, int(raw_pol["heartbeat_s"]))
    except Exception:
        heartbeat_s = 3

    return {
        "attempt_id": attempt.id,
        "exam_id": exam.id,
        "exam_title": exam.title,
        "room_code": exam.room_code,
        "exam_status": exam.status,
        "attempt_state": attempt.state,
        "presence_state": attempt.presence_state,
        "extra_time_s": attempt.extra_time_s,
        "heartbeat_s": heartbeat_s,
        "is_paused": exam.paused_at is not None,
        "remaining_s": compute_remaining_seconds(exam, attempt, now),
        "server_time_utc": now.isoformat(),
        "deadline_at": exam.deadline_at.isoformat() if exam.deadline_at else None,
        "latest_revision": attempt.latest_revision,
        "questions": questions_payload,
        "saved_answers": _latest_answers_map(db, attempt.id),
    }


def _ack(rev: AnswerRevision, *, duplicate: bool) -> AnswerAckResult:
    return AnswerAckResult(
        attempt_id=rev.attempt_id,
        question_version_id=rev.question_version_id,
        selected_option_ids=list(json.loads(rev.selected_option_ids_json)),
        server_revision=rev.revision,
        idempotency_key=rev.idempotency_key,
        committed_at=rev.committed_at,
        duplicate=duplicate,
    )


def _late_ack(late: LateAnswer, attempt: Attempt, *, duplicate: bool) -> AnswerAckResult:
    return AnswerAckResult(
        attempt_id=late.attempt_id,
        question_version_id=late.question_version_id,
        selected_option_ids=list(json.loads(late.selected_option_ids_json)),
        server_revision=attempt.latest_revision,
        idempotency_key=late.idempotency_key,
        committed_at=late.received_at,
        duplicate=duplicate,
        late=True,
    )


def _refuse_if_locked(attempt: Attempt) -> None:
    if attempt.state == "PENDING_APPROVAL":
        raise student_error(403, "NOT_APPROVED", "Giáo viên chưa duyệt em vào phòng thi.")
    if attempt.state == "LOCKED_PENDING_REVIEW":
        raise student_error(403, "ATTEMPT_LOCKED", "Bài thi đang tạm khóa chờ giáo viên xác minh.")
    if attempt.state == "ENDED_WITH_REVIEW":
        raise student_error(403, "ATTEMPT_ENDED", "Giáo viên đã kết thúc bài làm này.")


def _writable_or_late_reason(db: Session, *, attempt: Attempt, exam: Exam, now: datetime) -> str | None:
    """None when the answer may be saved normally, otherwise why it is late. Raises when it is refused."""
    _refuse_if_locked(attempt)
    if exam.status in {"REVIEWED", "PUBLISHED"}:
        raise student_error(
            409,
            "EXAM_REVIEWED",
            "Kết quả đã được duyệt nên máy chủ không nhận thêm đáp án. Em hãy báo giáo viên.",
        )
    if attempt.state == "SUBMITTED":
        mode = db.execute(
            select(Submission.submission_mode).where(Submission.attempt_id == attempt.id)
        ).scalar_one_or_none()
        if mode not in AUTO_SUBMISSION_MODES:
            raise student_error(409, "ATTEMPT_SUBMITTED", "Bài làm đã được nộp, không thể thay đổi đáp án.")
        return "EXAM_CLOSED" if exam.status == "CLOSED" else "AFTER_DEADLINE"
    if exam.status != "RUNNING":
        raise student_error(409, "EXAM_NOT_RUNNING", "Phòng thi đã đóng hoặc chưa bắt đầu.")
    if exam.paused_at is not None:
        raise student_error(409, "EXAM_PAUSED", "Phòng thi đang tạm dừng bởi giáo viên.")
    if server_was_silent(db, exam, now):
        raise student_error(409, "EXAM_PAUSED", "Máy chủ vừa hoạt động trở lại, em chờ một chút.")
    if exam.deadline_at is not None:
        # Authoritative server deadline (the phone's clock is never trusted)
        deadline = ensure_aware(exam.deadline_at) + timedelta(seconds=attempt.extra_time_s)
        if now > deadline + IN_FLIGHT_TOLERANCE:
            return "AFTER_DEADLINE"
    return None


def _validate_selection(
    db: Session, *, exam_id: str, question_version_id: str, selected_option_ids: list[str]
) -> list[str]:
    belongs = db.execute(
        select(ExamQuestion.id).where(
            ExamQuestion.exam_id == exam_id,
            ExamQuestion.question_version_id == question_version_id,
        )
    ).scalar_one_or_none()
    if belongs is None:
        raise HTTPException(status_code=400, detail="Câu hỏi không thuộc đề thi này.")
    qv = db.get(QuestionVersion, question_version_id)
    if qv is None:
        raise HTTPException(status_code=400, detail="Không tìm thấy phiên bản câu hỏi.")
    valid_option_ids = {str(o["option_id"]) for o in json.loads(qv.options_json)}
    clean_selected = list(dict.fromkeys(str(oid) for oid in selected_option_ids))
    if any(oid not in valid_option_ids for oid in clean_selected):
        raise HTTPException(status_code=400, detail="Phương án lựa chọn không hợp lệ cho câu hỏi này.")
    return clean_selected


def save_answer_revision(
    db: Session,
    *,
    attempt_id: str,
    student: StudentPrincipal,
    question_version_id: str,
    selected_option_ids: list[str],
    idempotency_key: str,
    client_timestamp: str | None,
) -> AnswerAckResult:
    """Commit the answer before returning ACK; every state check happens under the exam lock."""
    _, exam = _validate_student_attempt_ownership(db, attempt_id=attempt_id, student=student)
    clean_selected = _validate_selection(
        db,
        exam_id=exam.id,
        question_version_id=question_version_id,
        selected_option_ids=selected_option_ids,
    )

    with EXAM_WRITE_LOCK:
        db.expire_all()
        attempt, exam = _validate_student_attempt_ownership(db, attempt_id=attempt_id, student=student)

        existing = db.execute(
            select(AnswerRevision).where(
                AnswerRevision.attempt_id == attempt.id,
                AnswerRevision.idempotency_key == idempotency_key,
            )
        ).scalar_one_or_none()
        if existing is not None:
            return _ack(existing, duplicate=True)

        existing_late = db.execute(
            select(LateAnswer).where(
                LateAnswer.attempt_id == attempt.id,
                LateAnswer.idempotency_key == idempotency_key,
            )
        ).scalar_one_or_none()
        if existing_late is not None:
            return _late_ack(existing_late, attempt, duplicate=True)

        now = datetime.now(UTC)
        late_reason = _writable_or_late_reason(db, attempt=attempt, exam=exam, now=now)
        if late_reason is not None:
            late = store_late_answer(
                db,
                attempt=attempt,
                exam=exam,
                question_version_id=question_version_id,
                selected_option_ids=clean_selected,
                idempotency_key=idempotency_key,
                client_timestamp=client_timestamp,
                reason=late_reason,
                now=now,
            )
            return _late_ack(late, attempt, duplicate=False)

        attempt.state = "ACTIVE"
        attempt.presence_state = "ACTIVE"
        attempt.started_at = attempt.started_at or now
        attempt.last_heartbeat_at = now
        attempt.last_seen = now
        attempt.latest_revision += 1

        rev = AnswerRevision(
            id=str(uuid.uuid4()),
            attempt_id=attempt.id,
            question_version_id=question_version_id,
            selected_option_ids_json=json.dumps(clean_selected),
            revision=attempt.latest_revision,
            idempotency_key=idempotency_key,
            client_timestamp=client_timestamp[:64] if client_timestamp else None,
            committed_at=now,
        )
        db.add(rev)
        db.commit()
        return _ack(rev, duplicate=False)


def get_canonical_sync_state(
    db: Session,
    *,
    attempt_id: str,
    student: StudentPrincipal,
) -> dict[str, Any]:
    attempt, exam = _validate_student_attempt_ownership(db, attempt_id=attempt_id, student=student)
    now = datetime.now(UTC)
    submission = db.execute(
        select(Submission).where(Submission.attempt_id == attempt.id)
    ).scalar_one_or_none()
    open_incident = db.execute(
        select(Incident)
        .where(Incident.attempt_id == attempt.id, Incident.state == "OPEN")
        .order_by(Incident.opened_at.desc())
        .limit(1)
    ).scalar_one_or_none()

    return {
        "attempt_id": attempt.id,
        "exam_id": exam.id,
        "exam_status": exam.status,
        "attempt_state": attempt.state,
        "presence_state": attempt.presence_state,
        "extra_time_s": attempt.extra_time_s,
        "is_paused": exam.paused_at is not None,
        "remaining_s": compute_remaining_seconds(exam, attempt, now),
        "server_time_utc": now.isoformat(),
        "latest_revision": attempt.latest_revision,
        "saved_answers": _latest_answers_map(db, attempt.id),
        "submitted_at": submission.submitted_at.isoformat() if submission else None,
        "snapshot_hash": submission.snapshot_hash if submission else None,
        "incident_reason": open_incident.summary if open_incident else None,
    }


def submit_student_attempt(
    db: Session,
    *,
    attempt_id: str,
    student: StudentPrincipal,
    at_deadline: bool = False,
) -> SubmitAttemptResult:
    """Freeze the saved answers. `at_deadline` is the phone handing in on its own when time is up."""
    with EXAM_WRITE_LOCK:
        db.expire_all()
        attempt, exam = _validate_student_attempt_ownership(db, attempt_id=attempt_id, student=student)

        existing = db.execute(
            select(Submission).where(Submission.attempt_id == attempt.id)
        ).scalar_one_or_none()
        if existing is not None:
            return SubmitAttemptResult(submission=existing, already_submitted=True)

        _refuse_if_locked(attempt)
        if exam.status not in {"RUNNING", "CLOSED"}:
            raise student_error(409, "EXAM_NOT_RUNNING", "Không thể nộp bài khi phòng thi chưa bắt đầu.")
        if at_deadline and (
            exam.paused_at is not None
            or compute_remaining_seconds(exam, attempt) > 0
            or server_was_silent(db, exam, datetime.now(UTC))
        ):
            raise student_error(409, "TIME_REMAINING", "Em vẫn còn thời gian làm bài.")

        revs = (
            db.execute(
                select(AnswerRevision)
                .where(AnswerRevision.attempt_id == attempt.id)
                .order_by(AnswerRevision.revision.asc(), AnswerRevision.committed_at.asc())
            )
            .scalars()
            .all()
        )
        answers_snapshot: dict[str, list[str]] = {}
        for r in revs:
            answers_snapshot[r.question_version_id] = list(json.loads(r.selected_option_ids_json))

        canon_json = json.dumps(answers_snapshot, sort_keys=True, ensure_ascii=False)
        snap_hash = hashlib.sha256(canon_json.encode("utf-8")).hexdigest()
        now = datetime.now(UTC)

        submission = Submission(
            id=str(uuid.uuid4()),
            attempt_id=attempt.id,
            exam_id=exam.id,
            student_id=attempt.student_id,
            answer_snapshot_json=canon_json,
            snapshot_hash=snap_hash,
            submission_mode="deadline_auto" if at_deadline else "student_submit",
            submitted_at=now,
        )
        try:
            db.add(submission)
            db.flush()
            attempt.state = "SUBMITTED"
            attempt.submitted_at = now
            attempt.last_seen = now

            record_audit_event(
                db,
                actor_type="student",
                actor_id=student.student_id,
                action="SUBMIT_ATTEMPT",
                target_type="attempt",
                target_id=attempt.id,
                details={
                    "exam_id": exam.id,
                    "answered_questions": len(answers_snapshot),
                    "snapshot_hash": snap_hash,
                },
            )
            db.commit()
        except IntegrityError:
            db.rollback()
            replay = db.execute(
                select(Submission).where(Submission.attempt_id == attempt.id)
            ).scalar_one()
            return SubmitAttemptResult(submission=replay, already_submitted=True)

    db.refresh(submission)
    return SubmitAttemptResult(submission=submission, already_submitted=False)
