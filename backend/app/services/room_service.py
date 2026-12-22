"""Waiting room, joining by name (one name per browser), teacher approval, and device rebind."""

from __future__ import annotations

import json
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from app.db.locks import EXAM_WRITE_LOCK
from app.db.models import (
    Attempt,
    ClassMembership,
    Classroom,
    DeviceBinding,
    Exam,
    PresenceEvent,
    Student,
)
from app.security.auth import (
    INVITE_ALPHABET,
    hash_secret_value,
    sign_token,
)
from app.services.audit_service import record_audit_event
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session


def _generate_room_code() -> str:
    return "".join(secrets.choice(INVITE_ALPHABET) for _ in range(6))


def create_waiting_room_session(
    db: Session,
    *,
    classroom_id: str,
    title: str,
    duration_s: int,
    teacher_id: int,
) -> Exam:
    classroom = db.get(Classroom, classroom_id)
    if classroom is None or classroom.teacher_id != teacher_id:
        raise HTTPException(status_code=404, detail="Không tìm thấy lớp học.")

    # Single Active Room Policy: Automatically cancel any stale WAITING room in this classroom
    # to prevent room code confusion and student invite collision.
    stale_waiting = (
        db.execute(
            select(Exam).where(
                Exam.classroom_id == classroom_id,
                Exam.status == "WAITING",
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
            details={"reason": "Hủy tự động do giáo viên mở phòng chờ mới cho lớp."},
        )

    room_code = _generate_room_code()
    while db.execute(select(Exam).where(Exam.room_code == room_code)).scalar_one_or_none():
        room_code = _generate_room_code()

    exam = Exam(
        id=str(uuid.uuid4()),
        classroom_id=classroom_id,
        room_code=room_code,
        title=title.strip() or f"Kiểm tra {classroom.name}",
        duration_s=max(60, duration_s),
        status="WAITING",
    )
    db.add(exam)
    db.flush()

    students = (
        db.execute(
            select(Student)
            .join(ClassMembership, ClassMembership.student_id == Student.id)
            .where(
                ClassMembership.classroom_id == classroom_id,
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
        details={"room_code": room_code, "student_count": len(students)},
    )
    db.commit()
    db.refresh(exam)
    return exam


ROOM_NOT_FOUND = "Không tìm thấy phòng thi đang mở với mã này."
OPEN_STATUSES = ("WAITING", "RUNNING")


@dataclass(frozen=True)
class RoomNameDTO:
    student_id: str
    full_name: str
    roster_code: str | None
    taken: bool


@dataclass(frozen=True)
class RoomNamesDTO:
    room_code: str
    exam_title: str
    class_name: str
    exam_status: str
    names: list[RoomNameDTO]


def find_open_exam(db: Session, room_code: str) -> Exam | None:
    return db.execute(
        select(Exam).where(Exam.room_code == room_code.strip().upper(), Exam.status.in_(OPEN_STATUSES))
    ).scalar_one_or_none()


def list_room_names(db: Session, *, room_code: str) -> RoomNamesDTO | None:
    """Names a student can pick in an open room; None when no such room is open."""
    exam = find_open_exam(db, room_code)
    if exam is None:
        return None
    classroom = db.get(Classroom, exam.classroom_id)
    students = (
        db.execute(
            select(Student)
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
    taken_students = set(
        db.execute(
            select(Attempt.student_id)
            .join(DeviceBinding, DeviceBinding.attempt_id == Attempt.id)
            .where(Attempt.exam_id == exam.id, DeviceBinding.revoked_at.is_(None))
        )
        .scalars()
        .all()
    )
    name_counts: dict[str, int] = {}
    for st in students:
        key = st.full_name.strip().casefold()
        name_counts[key] = name_counts.get(key, 0) + 1
    names = [
        RoomNameDTO(
            student_id=st.id,
            full_name=st.full_name,
            # Only two students with the same name need their code to tell them apart.
            roster_code=st.roster_code if name_counts[st.full_name.strip().casefold()] > 1 else None,
            taken=st.id in taken_students,
        )
        for st in sorted(students, key=lambda st: (st.full_name.casefold(), st.roster_code))
    ]
    return RoomNamesDTO(
        room_code=exam.room_code,
        exam_title=exam.title,
        class_name=classroom.name if classroom else "",
        exam_status=exam.status,
        names=names,
    )


def _ensure_aware(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt


@dataclass(frozen=True)
class JoinRoomResult:
    attempt: Attempt
    student: Student
    exam: Exam
    attempt_token: str


JOIN_FLAG_NAME_CONTESTED = "NAME_CONTESTED"
JOIN_FLAG_SECOND_NAME = "SECOND_NAME"
JOIN_FLAG_LATE_JOIN = "LATE_JOIN"
JOIN_FLAG_REBOUND = "REBOUND"
NAME_CONTESTED = "Tên này đã có máy khác chọn. Hãy báo thầy/cô để được kiểm tra."
NOT_IN_CLASS = "Học sinh không thuộc danh sách lớp của phòng thi này."


def add_join_flag(db: Session, attempt: Attempt, flag: str) -> None:
    """Mark a join for the teacher to look at; each reason is kept once."""
    if flag in attempt.join_flags:
        return
    attempt.join_flags = [*attempt.join_flags, flag]
    record_audit_event(
        db,
        actor_type="student",
        actor_id=attempt.student_id,
        action="JOIN_FLAGGED",
        target_type="attempt",
        target_id=attempt.id,
        details={"exam_id": attempt.exam_id, "flag": flag},
    )


def _attempt_token(exam: Exam, student: Student, attempt: Attempt, server_secret: bytes) -> str:
    return sign_token(
        {
            "role": "student",
            "attempt_id": attempt.id,
            "exam_id": exam.id,
            "student_id": student.id,
            "session_id": attempt.session_id,
        },
        server_secret,
    )


def join_exam_room(
    db: Session,
    *,
    room_code: str,
    student_id: str,
    browser_key: str,
    user_agent: str,
    server_secret: bytes,
) -> JoinRoomResult:
    """The student picked their name; one name is held by one browser at a time."""
    clean_browser = browser_key.strip()
    if not student_id.strip() or len(clean_browser) < 8:
        raise HTTPException(status_code=400, detail="Hãy chọn tên của em rồi thử lại.")
    # Two phones tapping the same name must not both see it free.
    with EXAM_WRITE_LOCK:
        return _join_locked(
            db,
            room_code=room_code,
            student_id=student_id.strip(),
            browser_hash=hash_secret_value(clean_browser, server_secret),
            user_agent=user_agent,
            server_secret=server_secret,
        )


def _join_locked(
    db: Session,
    *,
    room_code: str,
    student_id: str,
    browser_hash: str,
    user_agent: str,
    server_secret: bytes,
) -> JoinRoomResult:
    exam = find_open_exam(db, room_code)
    if exam is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=ROOM_NOT_FOUND)

    student = db.get(Student, student_id)
    membership = db.execute(
        select(ClassMembership).where(
            ClassMembership.classroom_id == exam.classroom_id,
            ClassMembership.student_id == student_id,
            ClassMembership.active_to.is_(None),
        )
    ).scalar_one_or_none()
    if student is None or student.archived_at is not None or membership is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=NOT_IN_CLASS)

    now = datetime.now(UTC)
    attempt = db.execute(
        select(Attempt).where(Attempt.exam_id == exam.id, Attempt.student_id == student.id)
    ).scalar_one_or_none()

    if attempt is not None:
        holders = (
            db.execute(
                select(DeviceBinding).where(
                    DeviceBinding.attempt_id == attempt.id,
                    DeviceBinding.revoked_at.is_(None),
                )
            )
            .scalars()
            .all()
        )
        if any(b.device_token_hash == browser_hash for b in holders):
            # Same phone scanning the QR again: carry on with the same attempt.
            attempt.last_seen = now
            db.commit()
            return JoinRoomResult(attempt, student, exam, _attempt_token(exam, student, attempt, server_secret))
        if holders:
            add_join_flag(db, attempt, JOIN_FLAG_NAME_CONTESTED)
            record_audit_event(
                db,
                actor_type="student",
                actor_id=student.id,
                action="DUPLICATE_ATTEMPT_BLOCKED",
                target_type="attempt",
                target_id=attempt.id,
                details={"exam_id": exam.id},
            )
            db.commit()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=NAME_CONTESTED)
        # Nobody holds the name any more (handed back, or removed by the teacher): this phone takes it.
        # Past approval it holds the student's answers, so the teacher lets this phone in again.
        if attempt.state != "PENDING_APPROVAL":
            add_join_flag(db, attempt, JOIN_FLAG_REBOUND)
        attempt.session_id = str(uuid.uuid4())
        attempt.last_seen = now
        action = "DEVICE_REBOUND"
    else:
        attempt = Attempt(
            id=str(uuid.uuid4()),
            exam_id=exam.id,
            student_id=student.id,
            session_id=str(uuid.uuid4()),
            state="PENDING_APPROVAL",
            last_seen=now,
            latest_revision=0,
            join_flags=[],
        )
        db.add(attempt)
        db.flush()
        if exam.status == "RUNNING":
            add_join_flag(db, attempt, JOIN_FLAG_LATE_JOIN)
        action = "STUDENT_PICKED_NAME"

    holds_other_name = db.execute(
        select(DeviceBinding.id).where(
            DeviceBinding.exam_id == exam.id,
            DeviceBinding.device_token_hash == browser_hash,
            DeviceBinding.revoked_at.is_(None),
            DeviceBinding.attempt_id != attempt.id,
        )
    ).first()
    if holds_other_name is not None:
        add_join_flag(db, attempt, JOIN_FLAG_SECOND_NAME)
    db.add(
        DeviceBinding(
            id=str(uuid.uuid4()),
            exam_id=exam.id,
            attempt_id=attempt.id,
            device_token_hash=browser_hash,
            user_agent_hint=user_agent[:180],
            bound_at=now,
        )
    )
    record_audit_event(
        db,
        actor_type="student",
        actor_id=student.id,
        action=action,
        target_type="attempt",
        target_id=attempt.id,
        details={"exam_id": exam.id},
    )
    db.commit()
    db.refresh(attempt)
    return JoinRoomResult(attempt, student, exam, _attempt_token(exam, student, attempt, server_secret))


RELEASE_AFTER_APPROVAL = "Thầy/cô đã cho em vào phòng, nên chỉ thầy/cô đổi được tên."


def _revoke_device(attempt: Attempt, db: Session, now: datetime) -> int:
    """Free the name from every browser holding it; returns how many held it."""
    holders = db.execute(
        select(DeviceBinding).where(DeviceBinding.attempt_id == attempt.id, DeviceBinding.revoked_at.is_(None))
    ).scalars().all()
    for binding in holders:
        binding.revoked_at = now
    # A new session id makes the old token useless.
    attempt.session_id = str(uuid.uuid4())
    attempt.presence_state = "OFFLINE"
    return len(holders)


def release_attempt_name(db: Session, *, attempt_id: str, student_id: str, session_id: str) -> Attempt:
    """The student picked the wrong name and hands it back before the teacher let them in."""
    with EXAM_WRITE_LOCK:
        attempt = db.get(Attempt, attempt_id)
        if attempt is None or attempt.student_id != student_id:
            raise HTTPException(status_code=404, detail="Không tìm thấy phiên thi.")
        if attempt.session_id != session_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Thiết bị này đã bị giáo viên đặt lại hoặc thay thế.",
            )
        if not attempt.awaiting_teacher:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=RELEASE_AFTER_APPROVAL)
        _revoke_device(attempt, db, datetime.now(UTC))
        record_audit_event(
            db,
            actor_type="student",
            actor_id=student_id,
            action="STUDENT_RELEASED_NAME",
            target_type="attempt",
            target_id=attempt.id,
            details={"exam_id": attempt.exam_id},
        )
        db.commit()
        db.refresh(attempt)
        return attempt


def dismiss_join_review(db: Session, *, exam_id: str, attempt_id: str, teacher_id: int) -> Attempt:
    """The teacher has looked at a flagged join; it leaves the "Cần xem" list."""
    with EXAM_WRITE_LOCK:
        attempt = db.get(Attempt, attempt_id)
        if attempt is None or attempt.exam_id != exam_id:
            raise HTTPException(status_code=404, detail="Không tìm thấy phiên học sinh.")
        if attempt.join_flags:
            record_audit_event(
                db,
                actor_type="teacher",
                actor_id=str(teacher_id),
                action="JOIN_REVIEW_DISMISSED",
                target_type="attempt",
                target_id=attempt.id,
                details={"exam_id": exam_id, "flags": attempt.join_flags},
            )
            # REBOUND holds a phone back until "Cho vào"; a tap on a stale screen must not lift it.
            attempt.join_flags = [f for f in attempt.join_flags if f == JOIN_FLAG_REBOUND]
            db.commit()
            db.refresh(attempt)
        return attempt


def approve_attempt(db: Session, *, exam_id: str, attempt_id: str, teacher_id: int) -> Attempt:
    with EXAM_WRITE_LOCK:
        attempt = db.get(Attempt, attempt_id)
        if attempt is None or attempt.exam_id != exam_id:
            raise HTTPException(status_code=404, detail="Không tìm thấy phiên học sinh.")
        if attempt.state == "PENDING_APPROVAL":
            attempt.state = "READY"
            record_audit_event(
                db,
                actor_type="teacher",
                actor_id=str(teacher_id),
                action="APPROVE_STUDENT_ATTEMPT",
                target_type="attempt",
                target_id=attempt.id,
                details={"exam_id": exam_id, "student_id": attempt.student_id, "flags": attempt.join_flags},
            )
            # Letting a flagged student in one by one is the teacher's answer to the flag.
            attempt.join_flags = []
            db.commit()
            db.refresh(attempt)
        elif JOIN_FLAG_REBOUND in attempt.join_flags:
            record_audit_event(
                db,
                actor_type="teacher",
                actor_id=str(teacher_id),
                action="APPROVE_REBOUND_DEVICE",
                target_type="attempt",
                target_id=attempt.id,
                details={"exam_id": exam_id, "student_id": attempt.student_id, "flags": attempt.join_flags},
            )
            attempt.join_flags = []
            db.commit()
            db.refresh(attempt)
        return attempt


def approve_all_pending(db: Session, *, exam_id: str, teacher_id: int) -> tuple[int, int]:
    """Let in every waiting student without a flag; returns (approved, skipped because flagged)."""
    with EXAM_WRITE_LOCK:
        pending = (
            db.execute(select(Attempt).where(Attempt.exam_id == exam_id, Attempt.state == "PENDING_APPROVAL"))
            .scalars()
            .all()
        )
        clean = [att for att in pending if not att.join_flags]
        for att in clean:
            att.state = "READY"
        if clean:
            record_audit_event(
                db,
                actor_type="teacher",
                actor_id=str(teacher_id),
                action="APPROVE_ALL_PENDING",
                target_type="exam",
                target_id=exam_id,
                details={"approved_count": len(clean), "skipped_count": len(pending) - len(clean)},
            )
            db.commit()
        return len(clean), len(pending) - len(clean)


def reset_attempt_device(
    db: Session,
    *,
    exam_id: str,
    attempt_id: str,
    reason: str,
    teacher_id: int,
) -> Attempt:
    clean_reason = reason.strip()
    if len(clean_reason) < 3:
        raise HTTPException(
            status_code=400,
            detail="Vui lòng nhập lý do đặt lại thiết bị (tối thiểu 3 ký tự).",
        )
    # Same lock as joining: a phone binding right now must not end up holding a dead token.
    with EXAM_WRITE_LOCK:
        attempt = db.get(Attempt, attempt_id)
        if attempt is None or attempt.exam_id != exam_id:
            raise HTTPException(status_code=404, detail="Không tìm thấy phiên học sinh.")

        now = datetime.now(UTC)
        revoked_count = _revoke_device(attempt, db, now)
        db.add(
            PresenceEvent(
                id=str(uuid.uuid4()),
                exam_id=exam_id,
                attempt_id=attempt.id,
                event_type="TEACHER_REBIND",
                server_time=now,
                details_json=json.dumps({"reason": clean_reason[:160]}, ensure_ascii=False),
            )
        )

        record_audit_event(
            db,
            actor_type="teacher",
            actor_id=str(teacher_id),
            action="TEACHER_RESET_DEVICE",
            target_type="attempt",
            target_id=attempt.id,
            details={
                "exam_id": exam_id,
                "student_id": attempt.student_id,
                "reason": clean_reason,
                "revoked_count": revoked_count,
            },
        )
        db.commit()
        db.refresh(attempt)
        return attempt
