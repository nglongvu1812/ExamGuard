"""Question sets ("Đề"): ordered lists of approved questions that exams are created from."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

from app.db.models import (
    AnswerKeyVersion,
    ImportJob,
    Question,
    QuestionDraft,
    QuestionSet,
    QuestionSetItem,
    QuestionVersion,
)
from app.services.answer_format import PART_OF_KIND
from app.services.audit_service import record_audit_event
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session


def _get_set(db: Session, set_id: str) -> QuestionSet:
    found = db.get(QuestionSet, set_id)
    if found is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy đề.")
    return found


def _items(db: Session, set_id: str) -> list[QuestionSetItem]:
    return list(
        db.execute(
            select(QuestionSetItem)
            .where(QuestionSetItem.question_set_id == set_id)
            .order_by(QuestionSetItem.position, QuestionSetItem.id)
        ).scalars()
    )


def _clean_title(title: str) -> str:
    cleaned = title.strip()[:200]
    if not cleaned:
        raise HTTPException(status_code=400, detail="Tên đề không được để trống.")
    return cleaned


def set_id_of_import(db: Session, job_id: str) -> str | None:
    """Files imported before Đề existed, and never approved, have none."""
    return db.execute(select(QuestionSet.id).where(QuestionSet.import_job_id == job_id)).scalar_one_or_none()


def set_for_import(db: Session, job: ImportJob) -> QuestionSet:
    """The one set of an imported file, named after it. The caller commits."""
    found = db.execute(
        select(QuestionSet).where(QuestionSet.import_job_id == job.id)
    ).scalar_one_or_none()
    if found is None:
        summary = json.loads(job.summary_json or "{}")
        title = str(summary.get("set_title") or Path(str(summary.get("filename", ""))).stem)
        found = QuestionSet(
            id=str(uuid.uuid4()),
            title=title.strip()[:200] or "Đề chưa đặt tên",
            import_job_id=job.id,
        )
        db.add(found)
        db.flush()
    return found


def add_approved_draft(db: Session, *, draft: QuestionDraft, version_id: str, title: str | None) -> None:
    """Put a newly approved question into its file's set, in file order. The caller commits."""
    job = db.get(ImportJob, draft.import_job_id)
    if job is None:
        return
    question_set = set_for_import(db, job)
    if title is not None:
        question_set.title = _clean_title(title)
    file_order = {
        vid: position
        for vid, position in db.execute(
            select(QuestionDraft.approved_version_id, QuestionDraft.position).where(
                QuestionDraft.import_job_id == job.id
            )
        )
    }
    items = _items(db, question_set.id)
    # Before the first later question of the same file, so the teacher's own reordering stays.
    index = next(
        (i for i, it in enumerate(items) if file_order.get(it.question_version_id, 0) > draft.position),
        len(items),
    )
    new = QuestionSetItem(
        id=str(uuid.uuid4()),
        question_set_id=question_set.id,
        question_version_id=version_id,
        position=0,
        part=PART_OF_KIND[draft.question_type],
    )
    db.add(new)
    items.insert(index, new)
    for position, item in enumerate(items, start=1):
        item.position = position


def list_question_sets(
    db: Session, *, include_archived: bool
) -> list[tuple[QuestionSet, int, int]]:
    """Each set with its number of questions and of questions still waiting for the teacher."""
    query = select(QuestionSet).order_by(QuestionSet.created_at.desc(), QuestionSet.id)
    if not include_archived:
        query = query.where(QuestionSet.archived_at.is_(None))
    questions = {
        set_id: count
        for set_id, count in db.execute(
            select(QuestionSetItem.question_set_id, func.count()).group_by(QuestionSetItem.question_set_id)
        )
    }
    waiting = {
        job_id: count
        for job_id, count in db.execute(
            select(QuestionDraft.import_job_id, func.count())
            .where(QuestionDraft.status.not_in(("APPROVED", "DISCARDED")))
            .group_by(QuestionDraft.import_job_id)
        )
    }
    return [
        (s, questions.get(s.id, 0), waiting.get(s.import_job_id, 0) if s.import_job_id else 0)
        for s in db.execute(query).scalars()
    ]


def get_question_set(
    db: Session, set_id: str
) -> tuple[QuestionSet, list[tuple[Question, QuestionVersion, AnswerKeyVersion]]]:
    question_set = _get_set(db, set_id)
    rows = db.execute(
        select(Question, QuestionVersion, AnswerKeyVersion)
        .join(QuestionVersion, QuestionVersion.question_id == Question.id)
        .join(QuestionSetItem, QuestionSetItem.question_version_id == QuestionVersion.id)
        .join(AnswerKeyVersion, AnswerKeyVersion.question_version_id == QuestionVersion.id)
        .where(QuestionSetItem.question_set_id == set_id)
        .order_by(QuestionSetItem.position, AnswerKeyVersion.version_number, AnswerKeyVersion.approved_at)
    ).all()
    latest = {version.id: (question, version, key) for question, version, key in rows}
    return question_set, list(latest.values())


def update_question_set(
    db: Session,
    *,
    set_id: str,
    title: str | None,
    version_ids: list[str] | None,
    archived: bool | None,
    teacher_id: int,
) -> None:
    question_set = _get_set(db, set_id)
    changes: dict[str, object] = {}
    if title is not None:
        question_set.title = _clean_title(title)
        changes["title"] = question_set.title
    if version_ids is not None:
        _replace_questions(db, set_id, version_ids)
        changes["question_count"] = len(version_ids)
    if archived is not None:
        question_set.archived_at = datetime.now(UTC) if archived else None

    for action, details in (
        ("UPDATE_QUESTION_SET", changes if changes else None),
        (
            "ARCHIVE_QUESTION_SET" if archived else "RESTORE_QUESTION_SET",
            {"title": question_set.title} if archived is not None else None,
        ),
    ):
        if details is not None:
            record_audit_event(
                db,
                actor_type="teacher",
                actor_id=str(teacher_id),
                action=action,
                target_type="question_set",
                target_id=set_id,
                details=details,
            )
    db.commit()


def _replace_questions(db: Session, set_id: str, version_ids: list[str]) -> None:
    if len(set(version_ids)) != len(version_ids):
        raise HTTPException(status_code=400, detail="Một câu hỏi bị chọn hai lần trong đề.")
    approved = set(
        db.execute(
            select(AnswerKeyVersion.question_version_id).where(
                AnswerKeyVersion.question_version_id.in_(version_ids)
            )
        ).scalars()
    )
    if approved != set(version_ids):
        raise HTTPException(status_code=400, detail="Có câu hỏi không tồn tại hoặc chưa được duyệt.")
    kinds = {
        qvid: kind
        for qvid, kind in db.execute(
            select(QuestionVersion.id, QuestionVersion.question_type).where(QuestionVersion.id.in_(version_ids))
        )
    }
    old = {item.question_version_id: item for item in _items(db, set_id)}
    for version_id, item in old.items():
        if version_id not in approved:
            db.delete(item)
    for position, version_id in enumerate(version_ids, start=1):
        if version_id in old:
            old[version_id].position = position
        else:
            db.add(
                QuestionSetItem(
                    id=str(uuid.uuid4()),
                    question_set_id=set_id,
                    question_version_id=version_id,
                    position=position,
                    part=PART_OF_KIND[kinds[version_id]],
                )
            )


def questions_for_exam(db: Session, *, set_id: str, chosen: list[str] | None) -> list[str]:
    """The questions a new exam takes from a set, in the set's order. ``None`` means all of them."""
    question_set = _get_set(db, set_id)
    if question_set.archived_at is not None:
        raise HTTPException(status_code=409, detail="Đề này đang ẩn. Hãy bỏ ẩn đề trước khi mở phòng.")
    in_order = [item.question_version_id for item in _items(db, set_id)]
    if not in_order:
        raise HTTPException(status_code=400, detail="Đề chưa có câu nào đã duyệt.")
    if chosen is None:
        return in_order
    wanted = set(chosen)
    if not wanted <= set(in_order):
        raise HTTPException(status_code=400, detail="Có câu hỏi không nằm trong đề đã chọn.")
    return [version_id for version_id in in_order if version_id in wanted]
