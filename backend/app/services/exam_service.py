"""Exam lifecycle state machine, deterministic seeded permutation, server timer, and close handling."""

from __future__ import annotations

import hashlib
import json
import math
import random
import secrets
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import wraps
from typing import Any, Concatenate

from app.db.locks import EXAM_WRITE_LOCK
from app.db.models import (
    AnswerKeyVersion,
    AnswerRevision,
    Attempt,
    AuditEvent,
    ClassMembership,
    Classroom,
    Exam,
    ExamPermutation,
    ExamQuestion,
    GradeRun,
    OmrScanSubmission,
    PaperVersion,
    QuestionVersion,
    Student,
    StudentInvite,
    Submission,
    TeacherProfile,
)
from app.security.auth import INVITE_ALPHABET
from app.services.answer_format import KINDS, points_for
from app.services.audit_service import record_audit_event
from app.services.question_set_service import questions_for_exam
from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

DEFAULT_MONITORING_POLICY: dict[str, int] = {
    "heartbeat_s": 3,
    "suspected_s": 5,
    "disconnect_s": 15,
    "lock_after_s": 0,  # never lock a student out just because the connection dropped
    "grace_submit_s": 30,
}

ALLOWED_EXAM_TRANSITIONS: dict[str, set[str]] = {
    "DRAFT": {"READY", "WAITING", "CANCELLED"},
    "READY": {"WAITING", "CANCELLED"},
    "WAITING": {"RUNNING", "CANCELLED"},
    "RUNNING": {"CLOSED", "CANCELLED"},
    "CLOSED": {"REVIEWED"},
    "REVIEWED": {"PUBLISHED"},
    "PUBLISHED": {"ARCHIVED"},
    "ARCHIVED": set(),
    "CANCELLED": set(),
}


def checked_policy(policy: dict[str, int]) -> dict[str, int]:
    """Refuse thresholds that contradict each other."""
    if not 1 <= policy["heartbeat_s"] <= 30:
        raise HTTPException(status_code=400, detail="Nhịp báo tín hiệu phải từ 1 đến 30 giây.")
    if policy["suspected_s"] < policy["heartbeat_s"]:
        raise HTTPException(status_code=400, detail="Ngưỡng tín hiệu yếu phải dài hơn nhịp báo tín hiệu.")
    if policy["disconnect_s"] < policy["suspected_s"]:
        raise HTTPException(status_code=400, detail="Ngưỡng mất mạng phải dài hơn ngưỡng tín hiệu yếu.")
    if policy["lock_after_s"] != 0 and policy["lock_after_s"] < policy["disconnect_s"]:
        raise HTTPException(
            status_code=400,
            detail="Thời gian tự tạm khóa phải bằng 0 (tắt) hoặc dài hơn ngưỡng mất mạng.",
        )
    clean = {key: int(policy[key]) for key in DEFAULT_MONITORING_POLICY}
    clean["grace_submit_s"] = max(0, min(300, clean["grace_submit_s"]))
    return clean


BUSY_STATUSES = ("WAITING", "RUNNING")


def open_exam_ids(db: Session) -> list[str]:
    query = select(Exam.id).where(Exam.status.in_(BUSY_STATUSES), Exam.archived_at.is_(None))
    return list(db.scalars(query.order_by(Exam.id)))


def has_open_exam(db: Session) -> bool:
    """A room is waiting or an exam is running: the app keeps the laptop awake and asks before closing."""
    return bool(open_exam_ids(db))


def _teacher_settings(db: Session, teacher_id: int) -> tuple[TeacherProfile, dict[str, Any]]:
    teacher = db.get(TeacherProfile, teacher_id)
    if teacher is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy hồ sơ giáo viên.")
    return teacher, json.loads(teacher.settings_json or "{}")


def get_monitoring_defaults(db: Session, *, teacher_id: int) -> dict[str, int]:
    """Thresholds a new exam starts with; exams already created keep their own."""
    _, settings = _teacher_settings(db, teacher_id)
    return {**DEFAULT_MONITORING_POLICY, **settings.get("monitoring", {})}


def set_monitoring_defaults(db: Session, *, policy: dict[str, int], teacher_id: int) -> dict[str, int]:
    clean = checked_policy(policy)
    teacher, settings = _teacher_settings(db, teacher_id)
    teacher.settings_json = json.dumps({**settings, "monitoring": clean})
    record_audit_event(
        db,
        actor_type="teacher",
        actor_id=str(teacher_id),
        action="UPDATE_MONITORING_DEFAULTS",
        target_type="teacher",
        target_id=str(teacher_id),
        details=clean,
    )
    db.commit()
    return clean


def _exclusive[**P, R](
    fn: Callable[Concatenate[Session, P], R],
) -> Callable[Concatenate[Session, P], R]:
    """Run a state change on fresh rows while no answer can be saved."""

    @wraps(fn)
    def wrapper(db: Session, *args: P.args, **kwargs: P.kwargs) -> R:
        with EXAM_WRITE_LOCK:
            db.expire_all()
            return fn(db, *args, **kwargs)

    return wrapper


def ensure_aware(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt


def validate_exam_transition(current_status: str, target_status: str) -> None:
    allowed = ALLOWED_EXAM_TRANSITIONS.get(current_status, set())
    if target_status not in allowed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Buổi thi đã sang bước khác nên không làm được việc này. Thầy/cô xem lại màn hình buổi thi.",
        )


def compute_remaining_seconds(exam: Exam, attempt: Attempt | None = None, now: datetime | None = None) -> int:
    """Compute authoritative server-side remaining seconds (never trusts client clock)."""
    if exam.status in {"DRAFT", "READY", "WAITING"}:
        extra = attempt.extra_time_s if attempt else 0
        return max(0, exam.duration_s + extra)
    if exam.status != "RUNNING" or exam.deadline_at is None:
        return 0
    ref = ensure_aware(exam.paused_at) if exam.paused_at is not None else (now or datetime.now(UTC))
    extra = attempt.extra_time_s if attempt else 0
    deadline = ensure_aware(exam.deadline_at) + timedelta(seconds=extra)
    return max(0, math.ceil((deadline - ref).total_seconds()))


def _generate_unique_room_code(db: Session) -> str:
    code = "".join(secrets.choice(INVITE_ALPHABET) for _ in range(6))
    while db.execute(select(Exam).where(Exam.room_code == code)).scalar_one_or_none() is not None:
        code = "".join(secrets.choice(INVITE_ALPHABET) for _ in range(6))
    return code


def create_configured_exam(
    db: Session,
    *,
    classroom_id: str,
    title: str,
    duration_s: int,
    question_version_ids: list[str] | None,
    shuffle_questions: bool,
    shuffle_options: bool,
    seed: int | None,
    policy: dict[str, int] | None,
    teacher_id: int,
    open_waiting: bool = False,
    question_set_id: str | None = None,
) -> Exam:
    classroom = db.get(Classroom, classroom_id)
    if classroom is None or classroom.teacher_id != teacher_id:
        raise HTTPException(status_code=404, detail="Không tìm thấy lớp học.")

    if question_set_id is not None:
        question_version_ids = questions_for_exam(db, set_id=question_set_id, chosen=question_version_ids)
    clean_qids = list(dict.fromkeys(qid.strip() for qid in question_version_ids or [] if qid.strip()))
    if not clean_qids:
        raise HTTPException(
            status_code=400,
            detail="Vui lòng chọn ít nhất 1 câu hỏi đã duyệt từ ngân hàng đề.",
        )

    # Verify every QuestionVersion exists and has an approved AnswerKeyVersion
    versions = (
        db.execute(select(QuestionVersion).where(QuestionVersion.id.in_(clean_qids))).scalars().all()
    )
    version_map = {v.id: v for v in versions}
    missing = [qid for qid in clean_qids if qid not in version_map]
    if missing:
        raise HTTPException(status_code=400, detail="Một số câu hỏi không tồn tại trong ngân hàng đề.")

    keyed_qids = set(
        db.execute(
            select(AnswerKeyVersion.question_version_id).where(
                AnswerKeyVersion.question_version_id.in_(clean_qids)
            )
        )
        .scalars()
        .all()
    )
    unkeyed = [qid for qid in clean_qids if qid not in keyed_qids]
    if unkeyed:
        raise HTTPException(
            status_code=400,
            detail="Có câu hỏi chưa được xác nhận đáp án đúng; không thể đưa vào đề thi.",
        )

    final_seed = seed if (seed is not None and seed > 0) else secrets.randbelow(2_147_483_647) + 1
    default_policy = get_monitoring_defaults(db, teacher_id=teacher_id)
    if policy:
        default_policy.update({k: int(v) for k, v in policy.items()})
    exam = Exam(
        id=str(uuid.uuid4()),
        classroom_id=classroom_id,
        room_code=_generate_unique_room_code(db),
        title=title.strip() or f"Kiểm tra {classroom.name}",
        duration_s=max(60, duration_s),
        status="READY",
        seed=final_seed,
        shuffle_questions=shuffle_questions,
        shuffle_options=shuffle_options,
        policy_json=json.dumps(default_policy),
        question_set_id=question_set_id,
    )
    db.add(exam)
    db.flush()

    points = points_for([version_map[qvid].question_type for qvid in clean_qids])
    for idx, (qvid, weight) in enumerate(zip(clean_qids, points, strict=True), start=1):
        db.add(
            ExamQuestion(
                id=str(uuid.uuid4()),
                exam_id=exam.id,
                question_version_id=qvid,
                position=idx,
                weight=weight,
            )
        )

    record_audit_event(
        db,
        actor_type="teacher",
        actor_id=str(teacher_id),
        action="CONFIGURE_EXAM",
        target_type="exam",
        target_id=exam.id,
        details={
            "classroom_id": classroom_id,
            "question_set_id": question_set_id,
            "question_count": len(clean_qids),
            "duration_s": exam.duration_s,
            "shuffle_questions": shuffle_questions,
            "shuffle_options": shuffle_options,
        },
    )

    if open_waiting:
        # Single Active Room Policy: cancel any stale WAITING room in this classroom
        stale_waiting = (
            db.execute(
                select(Exam).where(
                    Exam.classroom_id == classroom_id,
                    Exam.status == "WAITING",
                    Exam.id != exam.id,
                )
            )
            .scalars()
            .all()
        )
        for stale in stale_waiting:
            stale.status = "CANCELLED"
            record_audit_event(
                db,
                actor_type="system",
                actor_id="server",
                action="AUTO_CANCEL_STALE_WAITING_ROOM",
                target_type="exam",
                target_id=stale.id,
                details={"reason": "Hủy tự động do giáo viên cấu hình phòng chờ mới cho lớp."},
            )

        _transition_to_waiting(db, exam=exam, teacher_id=teacher_id)

    db.commit()
    db.refresh(exam)
    return exam


def attach_questions_to_exam(
    db: Session,
    *,
    exam_id: str,
    question_version_ids: list[str],
    teacher_id: int,
) -> int:
    exam = db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy kỳ thi.")
    if exam.status not in {"DRAFT", "READY", "WAITING"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Không thể thay đổi danh sách câu hỏi khi kỳ thi đã bắt đầu.",
        )
    clean_qids = list(dict.fromkeys(qid.strip() for qid in question_version_ids if qid.strip()))
    if not clean_qids:
        raise HTTPException(status_code=400, detail="Cần chọn ít nhất 1 câu hỏi.")

    existing = (
        db.execute(select(ExamQuestion).where(ExamQuestion.exam_id == exam_id)).scalars().all()
    )
    for row in existing:
        db.delete(row)
    db.flush()

    kinds = []
    for qvid in clean_qids:
        qv = db.get(QuestionVersion, qvid)
        if qv is None:
            raise HTTPException(status_code=400, detail=f"Không tìm thấy câu hỏi {qvid}.")
        kinds.append(qv.question_type)
    for idx, (qvid, weight) in enumerate(zip(clean_qids, points_for(kinds), strict=True), start=1):
        db.add(
            ExamQuestion(
                id=str(uuid.uuid4()),
                exam_id=exam.id,
                question_version_id=qvid,
                position=idx,
                weight=weight,
            )
        )

    record_audit_event(
        db,
        actor_type="teacher",
        actor_id=str(teacher_id),
        action="SET_EXAM_QUESTIONS",
        target_type="exam",
        target_id=exam.id,
        details={"question_count": len(clean_qids)},
    )
    db.commit()
    return len(clean_qids)


def _transition_to_waiting(db: Session, *, exam: Exam, teacher_id: int) -> None:
    """Open the waiting room; students then pick their own name (no codes are issued)."""
    validate_exam_transition(exam.status, "WAITING")
    exam.status = "WAITING"

    students = (
        db.execute(
            select(Student)
            .join(ClassMembership, ClassMembership.student_id == Student.id)
            .where(
                ClassMembership.classroom_id == exam.classroom_id,
                ClassMembership.active_to.is_(None),
                Student.archived_at.is_(None),
            )
            .order_by(Student.roster_code.asc())
        )
        .scalars()
        .all()
    )

    record_audit_event(
        db,
        actor_type="teacher",
        actor_id=str(teacher_id),
        action="OPEN_WAITING_ROOM",
        target_type="exam",
        target_id=exam.id,
        details={"room_code": exam.room_code, "student_count": len(students)},
    )


def open_exam_waiting_room(
    db: Session,
    *,
    exam_id: str,
    teacher_id: int,
) -> Exam:
    exam = db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy kỳ thi.")
    _transition_to_waiting(db, exam=exam, teacher_id=teacher_id)
    db.commit()
    db.refresh(exam)
    return exam


def ensure_student_permutation(db: Session, *, exam: Exam, student_id: str) -> ExamPermutation:
    """Return existing frozen permutation or deterministically generate & freeze it."""
    existing = db.execute(
        select(ExamPermutation).where(
            ExamPermutation.exam_id == exam.id,
            ExamPermutation.student_id == student_id,
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    exam_questions = (
        db.execute(
            select(ExamQuestion)
            .where(ExamQuestion.exam_id == exam.id)
            .order_by(ExamQuestion.position.asc())
        )
        .scalars()
        .all()
    )
    if not exam_questions:
        raise HTTPException(status_code=400, detail="Kỳ thi chưa có câu hỏi nào.")

    qids = [eq.question_version_id for eq in exam_questions]
    versions = {
        qv.id: qv
        for qv in db.execute(select(QuestionVersion).where(QuestionVersion.id.in_(qids)))
        .scalars()
        .all()
    }

    digest = hashlib.sha256(f"{exam.seed}:{exam.id}:{student_id}".encode()).digest()
    student_seed = int.from_bytes(digest[:8], "big")
    rng = random.Random(student_seed)

    q_order = list(qids)
    if exam.shuffle_questions and len(q_order) > 1:
        # Each part is shuffled by itself, as in the national exam.
        parts = [[q for q in qids if versions[q].question_type == kind] for kind in KINDS]
        for part in parts:
            rng.shuffle(part)
        q_order = [q for part in parts for q in part]

    option_order: dict[str, list[str]] = {}
    for qvid in q_order:
        qv = versions[qvid]
        opts = json.loads(qv.options_json)
        opt_ids = [str(opt["option_id"]) for opt in opts]
        # Statements a), b), c), d) often build on each other, so they stay in order.
        if exam.shuffle_options and len(opt_ids) > 1 and qv.question_type == "single_choice":
            rng.shuffle(opt_ids)
        option_order[qvid] = opt_ids

    perm = ExamPermutation(
        id=str(uuid.uuid4()),
        exam_id=exam.id,
        student_id=student_id,
        seed=student_seed & 0x7FFFFFFF,
        question_order_json=json.dumps(q_order),
        option_order_json=json.dumps(option_order),
    )
    db.add(perm)
    try:
        db.flush()
        return perm
    except IntegrityError:
        db.rollback()
        existing_after = db.execute(
            select(ExamPermutation).where(
                ExamPermutation.exam_id == exam.id,
                ExamPermutation.student_id == student_id,
            )
        ).scalar_one()
        return existing_after


@_exclusive
def start_exam_session(db: Session, *, exam_id: str, teacher_id: int) -> Exam:
    exam = db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy kỳ thi.")
    validate_exam_transition(exam.status, "RUNNING")

    eqs = (
        db.execute(select(ExamQuestion).where(ExamQuestion.exam_id == exam.id))
        .scalars()
        .all()
    )
    if not eqs:
        raise HTTPException(
            status_code=400,
            detail="Kỳ thi chưa có câu hỏi nào. Vui lòng gắn câu hỏi từ ngân hàng đề trước khi bắt đầu.",
        )

    now = datetime.now(UTC)
    exam.status = "RUNNING"
    exam.start_at = now
    exam.deadline_at = now + timedelta(seconds=exam.duration_s)
    exam.paused_at = None
    exam.last_alive_at = now

    # Pre-freeze deterministic permutations for active students in classroom
    students = (
        db.execute(
            select(Student.id)
            .join(ClassMembership, ClassMembership.student_id == Student.id)
            .where(
                ClassMembership.classroom_id == exam.classroom_id,
                ClassMembership.active_to.is_(None),
                Student.archived_at.is_(None),
            )
        )
        .scalars()
        .all()
    )
    for st_id in students:
        ensure_student_permutation(db, exam=exam, student_id=st_id)

    # Transition approved READY attempts -> ACTIVE
    ready_attempts = (
        db.execute(select(Attempt).where(Attempt.exam_id == exam.id, Attempt.state == "READY"))
        .scalars()
        .all()
    )
    for att in ready_attempts:
        att.state = "ACTIVE"
        att.presence_state = "ACTIVE"
        att.started_at = now
        att.last_heartbeat_at = now
        att.last_seen = now

    record_audit_event(
        db,
        actor_type="teacher",
        actor_id=str(teacher_id),
        action="START_EXAM",
        target_type="exam",
        target_id=exam.id,
        details={
            "duration_s": exam.duration_s,
            "activated_attempts": len(ready_attempts),
            "deadline_at": exam.deadline_at.isoformat(),
        },
    )
    db.commit()
    db.refresh(exam)
    return exam


@_exclusive
def pause_exam_session(db: Session, *, exam_id: str, reason: str, teacher_id: int) -> Exam:
    clean_reason = reason.strip()
    if len(clean_reason) < 3:
        raise HTTPException(status_code=400, detail="Vui lòng nhập lý do tạm dừng (>= 3 ký tự).")
    exam = db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy kỳ thi.")
    if exam.status != "RUNNING":
        raise HTTPException(status_code=409, detail="Chỉ có thể tạm dừng khi phòng thi đang diễn ra.")
    if exam.paused_at is not None:
        raise HTTPException(status_code=409, detail="Phòng thi đã ở trạng thái tạm dừng.")

    now = datetime.now(UTC)
    exam.paused_at = now
    record_audit_event(
        db,
        actor_type="teacher",
        actor_id=str(teacher_id),
        action="PAUSE_EXAM",
        target_type="exam",
        target_id=exam.id,
        details={"reason": clean_reason, "paused_at": now.isoformat()},
    )
    db.commit()
    db.refresh(exam)
    return exam


@_exclusive
def resume_exam_session(
    db: Session, *, exam_id: str, teacher_id: int, compensate_interruption: bool = True
) -> Exam:
    """Restart the clock. After an interruption, the time spent waiting for the teacher is always given back."""
    exam = db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy kỳ thi.")
    if exam.status != "RUNNING" or exam.paused_at is None or exam.deadline_at is None:
        raise HTTPException(status_code=409, detail="Phòng thi hiện không ở trạng thái tạm dừng.")

    now = datetime.now(UTC)
    clock_stopped_at = ensure_aware(exam.paused_at)
    interruption: dict[str, Any] = {}
    if exam.interrupted_from is not None and exam.interrupted_at is not None:
        detected_at = ensure_aware(exam.interrupted_at)
        interruption = {
            "interruption_s": int((detected_at - ensure_aware(exam.interrupted_from)).total_seconds()),
            "compensated": compensate_interruption,
        }
        if not compensate_interruption:
            clock_stopped_at = detected_at
        exam.interrupted_from = None
        exam.interrupted_at = None
    delta_s = max(0, math.ceil((now - clock_stopped_at).total_seconds()))
    exam.paused_total_s += delta_s
    exam.last_alive_at = now
    exam.deadline_at = ensure_aware(exam.deadline_at) + timedelta(seconds=delta_s)
    exam.paused_at = None

    record_audit_event(
        db,
        actor_type="teacher",
        actor_id=str(teacher_id),
        action="RESUME_EXAM",
        target_type="exam",
        target_id=exam.id,
        details={
            "paused_delta_s": delta_s,
            "new_deadline_at": exam.deadline_at.isoformat(),
            **interruption,
        },
    )
    db.commit()
    db.refresh(exam)
    return exam


@_exclusive
def extend_exam_for_all(
    db: Session, *, exam_id: str, minutes: int, reason: str, request_id: str, teacher_id: int
) -> int:
    """Move the room's deadline for everyone still working; returns how many students that is.

    ``request_id`` names one press of the button: sending it again changes nothing.
    """
    exam = db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy kỳ thi.")
    earlier = db.execute(
        select(AuditEvent.details_json).where(
            AuditEvent.action == "EXTEND_EXAM_FOR_ALL", AuditEvent.target_id == exam_id
        )
    ).scalars()
    for details in map(json.loads, earlier):
        if details["request_id"] == request_id:
            return int(details["extended_count"])
    if exam.status != "RUNNING" or exam.deadline_at is None:
        raise HTTPException(status_code=409, detail="Chỉ cộng giờ được khi phòng đang thi.")

    clock = ensure_aware(exam.paused_at) if exam.paused_at is not None else datetime.now(UTC)
    deadline = ensure_aware(exam.deadline_at) + timedelta(minutes=minutes)
    if deadline <= clock:
        needed = int((clock - ensure_aware(exam.deadline_at)).total_seconds() // 60) + 1
        raise HTTPException(
            status_code=409,
            detail=(
                f"Đã quá giờ. Hãy cộng ít nhất {needed} phút để các em làm tiếp được."
                if needed <= 60
                else "Đã quá giờ hơn một tiếng nên không cộng giờ được nữa. Hãy đóng phòng để thu bài."
            ),
        )
    exam.deadline_at = deadline
    working = (
        db.execute(
            select(Attempt.id).where(
                Attempt.exam_id == exam_id, Attempt.state.not_in(["SUBMITTED", "ENDED_WITH_REVIEW"])
            )
        )
        .scalars()
        .all()
    )
    record_audit_event(
        db,
        actor_type="teacher",
        actor_id=str(teacher_id),
        action="EXTEND_EXAM_FOR_ALL",
        target_type="exam",
        target_id=exam_id,
        details={
            "request_id": request_id,
            "minutes": minutes,
            "reason": reason.strip(),
            "extended_count": len(working),
            "new_deadline_at": deadline.isoformat(),
        },
    )
    db.commit()
    return len(working)


def _build_canonical_answers_for_attempt(db: Session, attempt_id: str) -> dict[str, list[str]]:
    revs = (
        db.execute(
            select(AnswerRevision)
            .where(AnswerRevision.attempt_id == attempt_id)
            .order_by(AnswerRevision.revision.asc(), AnswerRevision.committed_at.asc())
        )
        .scalars()
        .all()
    )
    snapshot: dict[str, list[str]] = {}
    for rev in revs:
        snapshot[rev.question_version_id] = list(json.loads(rev.selected_option_ids_json))
    return snapshot


@_exclusive
def close_exam_session(db: Session, *, exam_id: str, reason: str, teacher_id: int) -> Exam:
    exam = db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy kỳ thi.")
    validate_exam_transition(exam.status, "CLOSED")

    now = datetime.now(UTC)
    if exam.paused_at is not None and exam.deadline_at is not None:
        delta_s = max(0, math.ceil((now - ensure_aware(exam.paused_at)).total_seconds()))
        exam.paused_total_s += delta_s
        exam.paused_at = None

    exam.status = "CLOSED"
    exam.closed_at = now

    # Auto-snapshot all non-submitted attempts so evidence is frozen cleanly
    attempts = db.execute(select(Attempt).where(Attempt.exam_id == exam.id)).scalars().all()
    existing_sub_attempts = set(
        db.execute(select(Submission.attempt_id).where(Submission.exam_id == exam.id))
        .scalars()
        .all()
    )
    auto_finalized = 0
    active_states = {
        "PENDING_APPROVAL",
        "READY",
        "ACTIVE",
        "SUSPECTED",
        "DISCONNECTED",
        "LOCKED_PENDING_REVIEW",
    }
    for att in attempts:
        if att.id in existing_sub_attempts:
            continue
        if att.state in active_states:
            answers = _build_canonical_answers_for_attempt(db, att.id)
            canon_json = json.dumps(answers, sort_keys=True, ensure_ascii=False)
            snap_hash = hashlib.sha256(canon_json.encode("utf-8")).hexdigest()
            db.add(
                Submission(
                    id=str(uuid.uuid4()),
                    attempt_id=att.id,
                    exam_id=exam.id,
                    student_id=att.student_id,
                    answer_snapshot_json=canon_json,
                    snapshot_hash=snap_hash,
                    submission_mode="teacher_close_auto",
                    submitted_at=now,
                )
            )
            att.state = "SUBMITTED"
            att.submitted_at = now
            auto_finalized += 1

    record_audit_event(
        db,
        actor_type="teacher",
        actor_id=str(teacher_id),
        action="CLOSE_EXAM",
        target_type="exam",
        target_id=exam.id,
        details={"reason": reason.strip() or "Đóng phòng thu bài", "auto_finalized": auto_finalized},
    )
    db.commit()
    db.refresh(exam)
    return exam


@_exclusive
def cancel_exam_session(db: Session, *, exam_id: str, reason: str, teacher_id: int) -> Exam:
    """Cancel an exam in DRAFT, READY, or WAITING state (or RUNNING if teacher aborts)."""
    exam = db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy kỳ thi.")
    validate_exam_transition(exam.status, "CANCELLED")

    exam.status = "CANCELLED"
    clean_reason = reason.strip() or "Giáo viên hủy phòng chờ"

    record_audit_event(
        db,
        actor_type="teacher",
        actor_id=str(teacher_id),
        action="CANCEL_EXAM",
        target_type="exam",
        target_id=exam.id,
        details={"reason": clean_reason, "cancelled_at": datetime.now(UTC).isoformat()},
    )
    db.commit()
    db.refresh(exam)
    return exam


@_exclusive
def delete_exam_session(db: Session, *, exam_id: str, teacher_id: int) -> dict[str, Any]:
    """Delete an exam nobody has taken. Student work is never deleted, only hidden."""
    exam = db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy kỳ thi.")
    if exam.status == "RUNNING":
        raise HTTPException(
            status_code=409,
            detail="Không thể xóa kỳ thi đang diễn ra. Vui lòng đóng hoặc hủy phòng thi trước.",
        )
    for work in (Attempt, Submission, OmrScanSubmission):
        if db.execute(select(work.id).where(work.exam_id == exam.id).limit(1)).first() is not None:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Buổi thi đã có học sinh vào nên không thể xóa. "
                    "Thầy/cô có thể ẩn buổi thi khỏi danh sách."
                ),
            )

    for child in (PaperVersion, GradeRun, ExamPermutation, ExamQuestion, StudentInvite):
        db.execute(delete(child).where(child.exam_id == exam.id))

    room_code = exam.room_code
    record_audit_event(
        db,
        actor_type="teacher",
        actor_id=str(teacher_id),
        action="DELETE_EXAM",
        target_type="exam",
        target_id=exam.id,
        details={"room_code": room_code, "title": exam.title, "status": exam.status},
    )

    db.delete(exam)
    db.commit()
    return {"deleted": True, "exam_id": exam_id, "room_code": room_code}


@_exclusive
def set_exam_archived(db: Session, *, exam_id: str, archived: bool, teacher_id: int) -> Exam:
    """Hide an exam from the lists or show it again; its records do not change."""
    exam = db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy kỳ thi.")
    if archived and exam.status in {"WAITING", "RUNNING"}:
        raise HTTPException(
            status_code=409,
            detail="Không thể ẩn buổi thi đang mở. Thầy/cô hãy đóng hoặc hủy phòng trước.",
        )
    if archived != (exam.archived_at is not None):
        exam.archived_at = datetime.now(UTC) if archived else None
        record_audit_event(
            db,
            actor_type="teacher",
            actor_id=str(teacher_id),
            action="ARCHIVE_EXAM" if archived else "RESTORE_EXAM",
            target_type="exam",
            target_id=exam.id,
            details={"room_code": exam.room_code, "title": exam.title},
        )
    db.commit()
    db.refresh(exam)
    return exam
