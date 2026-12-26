"""Question bank & converter orchestration: ingest, draft review, manual edit, and immutable approval."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.converters.docx_adapter import extract_docx_elements
from app.converters.ingest import store_source_file, validate_pdf_bytes
from app.converters.layout_reader import ReadExam, read_exams
from app.converters.pdf_adapter import extract_pdf_elements
from app.converters.typed_tex import split_typed_tex
from app.converters.xlsx_converter import parse_xlsx_questions
from app.db.models import (
    AnswerKeyVersion,
    ImportJob,
    Question,
    QuestionDraft,
    QuestionVersion,
    SourceDocument,
)
from app.services.answer_format import checked_key
from app.services.audit_service import record_audit_event
from app.services.question_set_service import add_approved_draft, set_for_import
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session


def _where_in_file(anchors: list[str]) -> dict[str, Any]:
    """Pages of a question and, for scans, the parts of the page pictures it was read from."""
    places: list[str] = []
    parts: list[dict[str, Any]] = []
    for anchor in anchors:
        place, _, sheet = anchor.partition(":sheet=")
        if place not in places:
            places.append(place)
        if not sheet:
            continue
        asset_id, _, numbers = sheet.partition(":box=")
        x0, y0, x1, y1 = (float(n) for n in numbers.split(","))
        last = parts[-1] if parts else None
        # Lines below each other make one part; the next column or page starts another.
        if last and last["asset_id"] == asset_id and x0 < last["box"][2] and x1 > last["box"][0]:
            a = last["box"]
            last["box"] = [min(a[0], x0), min(a[1], y0), max(a[2], x1), max(a[3], y1)]
        else:
            parts.append({"asset_id": asset_id, "box": [x0, y0, x1, y1]})
    return {"anchors": places, **({"scan": parts} if parts else {})}


def _persist_import_job_drafts(
    db: Session,
    *,
    filename: str,
    content: bytes,
    kind: str,
    parser_version: str,
    exams: list[ReadExam],
    diagnostics: dict[str, Any] | None,
    sources_dir: Path,
    teacher_id: int,
    audit_action: str,
) -> tuple[ImportJob, list[QuestionDraft]]:
    """One import for every exam of the file, kept or lost together. Returns the first."""
    doc = store_source_file(
        db,
        sources_dir=sources_dir,
        filename=filename,
        content=content,
        kind=kind,
    )
    saved = [
        _add_import_job(
            db,
            doc=doc,
            kind=kind,
            parser_version=parser_version,
            exam=exam,
            exams_in_file=len(exams),
            diagnostics=diagnostics,
            teacher_id=teacher_id,
            audit_action=audit_action,
        )
        for exam in exams or [ReadExam(None, [])]
    ]
    db.commit()
    return saved[0]


def _add_import_job(
    db: Session,
    *,
    doc: SourceDocument,
    kind: str,
    parser_version: str,
    exam: ReadExam,
    exams_in_file: int,
    diagnostics: dict[str, Any] | None,
    teacher_id: int,
    audit_action: str,
) -> tuple[ImportJob, list[QuestionDraft]]:
    job = ImportJob(
        id=str(uuid.uuid4()),
        document_id=doc.id,
        status="COMPLETED",
        parser_version=parser_version,
        summary_json="{}",
        error_json="[]",
    )
    db.add(job)
    db.flush()

    drafts: list[QuestionDraft] = []
    warnings_count = 0
    unknown_key_count = 0

    for item in exam.drafts:
        if item.warnings:
            warnings_count += 1
        if not item.correct_option_ids:
            unknown_key_count += 1

        options_payload = [
            {"option_id": opt.option_id, "label": opt.label, "blocks": split_typed_tex(opt.blocks)}
            for opt in item.options
        ]
        answer_payload = {
            "correct_option_ids": item.correct_option_ids,
            "status": item.answer_status,
            "provenance": item.answer_provenance,
        }
        source_payload = {
            "file_sha256": doc.sha256,
            "filename": doc.original_filename,
            **_where_in_file(item.source_anchors),
            "raw_preview": item.raw_preview,
            "parser_version": parser_version,
        }
        draft = QuestionDraft(
            id=str(uuid.uuid4()),
            import_job_id=job.id,
            position=item.position,
            question_type=item.kind,
            blocks_json=json.dumps(split_typed_tex(item.blocks), ensure_ascii=False),
            options_json=json.dumps(options_payload, ensure_ascii=False),
            answer_json=json.dumps(answer_payload, ensure_ascii=False),
            source_json=json.dumps(source_payload, ensure_ascii=False),
            warnings_json=json.dumps(item.warnings, ensure_ascii=False),
            confidence_json=json.dumps(item.confidence, ensure_ascii=False),
            status="DRAFT",
        )
        db.add(draft)
        drafts.append(draft)

    summary: dict[str, Any] = {
        "total_questions": len(drafts),
        "warnings_count": warnings_count,
        "unknown_key_count": unknown_key_count,
        "filename": doc.original_filename,
        "sha256": doc.sha256,
        "format": kind,
        "exams_in_file": exams_in_file,
    }
    if exam.name:
        summary["set_title"] = f"{Path(doc.original_filename).stem.strip()[:180]} – {exam.name}"
    if diagnostics:
        summary["diagnostics"] = diagnostics
    job.summary_json = json.dumps(summary, ensure_ascii=False)
    if drafts:
        set_for_import(db, job)
    record_audit_event(
        db,
        actor_type="teacher",
        actor_id=str(teacher_id),
        action=audit_action,
        target_type="import_job",
        target_id=job.id,
        details=summary,
    )
    return job, drafts


def import_exam_file(
    db: Session,
    *,
    filename: str,
    content: bytes,
    sources_dir: Path,
    assets_dir: Path,
    teacher_id: int,
    profile: str = "auto",
) -> tuple[ImportJob, list[QuestionDraft]]:
    ext = Path(filename or "de_thi.docx").suffix.lower().lstrip(".")
    if not ext:
        # Infer from magic bytes if filename lacks extension
        ext = "pdf" if content.lstrip(b"\xef\xbb\xbf\r\n ").startswith(b"%PDF-") else "docx"

    if ext == "docx":
        store_source_file(
            db, sources_dir=sources_dir, filename=filename, content=content, kind="docx"
        )
        elements = extract_docx_elements(content, db=db, assets_dir=assets_dir)
        exams = read_exams(elements)
        return _persist_import_job_drafts(
            db,
            filename=filename,
            content=content,
            kind="docx",
            parser_version="docx-v2.0",
            exams=exams,
            diagnostics=None,
            sources_dir=sources_dir,
            teacher_id=teacher_id,
            audit_action="IMPORT_DOCX_JOB",
        )
    if ext == "pdf":
        # The file itself is stored afterwards: reading scans takes long and must not hold the database.
        validate_pdf_bytes(content)
        elements, diag = extract_pdf_elements(content, db=db, assets_dir=assets_dir)
        exams = read_exams(elements)
        return _persist_import_job_drafts(
            db,
            filename=filename,
            content=content,
            kind="pdf",
            parser_version="pdf-v2.0",
            exams=exams,
            diagnostics=diag,
            sources_dir=sources_dir,
            teacher_id=teacher_id,
            audit_action="IMPORT_PDF_JOB",
        )
    if ext == "xlsx":
        segmented, diag = parse_xlsx_questions(content, profile=profile)
        exams = [ReadExam(None, segmented)]
        return _persist_import_job_drafts(
            db,
            filename=filename,
            content=content,
            kind="xlsx",
            parser_version="xlsx-v1.0",
            exams=exams,
            diagnostics=diag,
            sources_dir=sources_dir,
            teacher_id=teacher_id,
            audit_action="IMPORT_XLSX_JOB",
        )
    raise HTTPException(
        status_code=400,
        detail="Chỉ hỗ trợ file đề .docx, .pdf hoặc .xlsx.",
    )


def import_docx_exam(
    db: Session,
    *,
    filename: str,
    content: bytes,
    sources_dir: Path,
    assets_dir: Path,
    teacher_id: int,
) -> tuple[ImportJob, list[QuestionDraft]]:
    return import_exam_file(
        db,
        filename=filename if Path(filename).suffix else f"{filename}.docx",
        content=content,
        sources_dir=sources_dir,
        assets_dir=assets_dir,
        teacher_id=teacher_id,
    )


def _validate_draft_for_approval(draft: QuestionDraft) -> tuple[list[Any], list[dict[str, Any]], list[str]]:
    blocks = json.loads(draft.blocks_json)
    options = json.loads(draft.options_json)
    answer = json.loads(draft.answer_json)

    if not blocks:
        raise HTTPException(
            status_code=400,
            detail=f"Câu {draft.position} chưa có nội dung câu hỏi.",
        )
    if draft.question_type != "short_answer" and len(options) < 2:
        raise HTTPException(
            status_code=400,
            detail=f"Câu {draft.position} cần ít nhất 2 phương án trả lời.",
        )
    try:
        correct_ids = checked_key(draft.question_type, options, list(answer.get("correct_option_ids", [])))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Câu {draft.position}: {exc}") from exc
    return blocks, options, correct_ids


def update_question_draft(
    db: Session,
    *,
    draft_id: str,
    blocks: list[dict[str, Any]] | None,
    options: list[dict[str, Any]] | None,
    correct_option_ids: list[str] | None,
    teacher_id: int,
    question_type: str | None = None,
) -> QuestionDraft:
    draft = db.get(QuestionDraft, draft_id)
    if draft is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy câu hỏi nháp.")
    if draft.status == "APPROVED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Câu hỏi đã duyệt vào ngân hàng đề (phiên bản bất biến).",
        )

    if question_type is not None and question_type != draft.question_type:
        draft.question_type = question_type
        # An answer of one kind says nothing for another.
        correct_option_ids = correct_option_ids or []
    if blocks is not None:
        draft.blocks_json = json.dumps(split_typed_tex(blocks), ensure_ascii=False)
    if options is not None:
        options = [{**opt, "blocks": split_typed_tex(opt.get("blocks", []))} for opt in options]
        draft.options_json = json.dumps(options, ensure_ascii=False)
    if correct_option_ids is not None:
        current_ans = json.loads(draft.answer_json)
        current_ans["correct_option_ids"] = correct_option_ids
        current_ans["status"] = "confirmed" if correct_option_ids else "unknown"
        current_ans["provenance"] = "teacher_manual_edit"
        draft.answer_json = json.dumps(current_ans, ensure_ascii=False)

    # Recompute warnings cleanly
    cur_blocks = json.loads(draft.blocks_json)
    cur_opts = json.loads(draft.options_json)
    cur_ans = json.loads(draft.answer_json)
    warnings = [
        w
        for w in json.loads(draft.warnings_json)
        if w not in {"ANSWER_NOT_FOUND", "MULTIPLE_KEYS_DETECTED", "INSUFFICIENT_OPTIONS", "EMPTY_QUESTION_BODY"}
    ]
    if not cur_blocks:
        warnings.append("EMPTY_QUESTION_BODY")
    if len(cur_opts) < 2 and draft.question_type != "short_answer":
        warnings.append("INSUFFICIENT_OPTIONS")
    if not cur_ans.get("correct_option_ids"):
        warnings.append("ANSWER_NOT_FOUND")
    else:
        # The teacher has said which answer is right.
        settled = {"ANSWERS_CLASH", "KEY_SEVERAL_CODES", "QUESTION_NUMBER_REPEATED"}
        warnings = [w for w in warnings if w not in settled]
    draft.warnings_json = json.dumps(warnings, ensure_ascii=False)

    record_audit_event(
        db,
        actor_type="teacher",
        actor_id=str(teacher_id),
        action="EDIT_QUESTION_DRAFT",
        target_type="question_draft",
        target_id=draft.id,
        details={"position": draft.position, "question_type": draft.question_type},
    )
    db.commit()
    db.refresh(draft)
    return draft


def discard_question_draft(db: Session, *, draft_id: str, teacher_id: int) -> QuestionDraft:
    """The teacher does not want this question. The draft stays on record and can still be approved."""
    draft = db.get(QuestionDraft, draft_id)
    if draft is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy câu hỏi nháp.")
    if draft.status == "APPROVED":
        raise HTTPException(status_code=409, detail="Câu này đã duyệt. Hãy bỏ câu khỏi đề ở danh sách bên dưới.")
    draft.status = "DISCARDED"
    record_audit_event(
        db,
        actor_type="teacher",
        actor_id=str(teacher_id),
        action="DISCARD_QUESTION_DRAFT",
        target_type="question_draft",
        target_id=draft.id,
        details={"position": draft.position},
    )
    db.commit()
    db.refresh(draft)
    return draft


def approve_question_draft(
    db: Session,
    *,
    draft_id: str,
    bank_name: str,
    teacher_id: int,
    set_title: str | None = None,
) -> QuestionVersion:
    draft = db.get(QuestionDraft, draft_id)
    if draft is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy câu hỏi nháp.")
    if draft.status == "APPROVED" and draft.approved_version_id:
        existing_ver = db.get(QuestionVersion, draft.approved_version_id)
        if existing_ver is not None:
            return existing_ver

    blocks, options, correct_ids = _validate_draft_for_approval(draft)
    now = datetime.now(UTC)

    question = Question(
        id=str(uuid.uuid4()),
        bank_name=bank_name.strip() or "Mặc định",
        created_at=now,
    )
    db.add(question)
    db.flush()

    version = QuestionVersion(
        id=str(uuid.uuid4()),
        question_id=question.id,
        version_number=1,
        question_type=draft.question_type,
        content_blocks_json=json.dumps(blocks, ensure_ascii=False),
        options_json=json.dumps(
            [] if draft.question_type == "short_answer" else options, ensure_ascii=False
        ),
        provenance_json=draft.source_json,
        approved_by=teacher_id,
        approved_at=now,
    )
    db.add(version)
    db.flush()

    question.active_version_id = version.id

    key_ver = AnswerKeyVersion(
        id=str(uuid.uuid4()),
        question_version_id=version.id,
        correct_option_ids_json=json.dumps(correct_ids, ensure_ascii=False),
        approved_by=teacher_id,
        approved_at=now,
    )
    db.add(key_ver)

    draft.status = "APPROVED"
    draft.approved_version_id = version.id
    add_approved_draft(db, draft=draft, version_id=version.id, title=set_title)

    record_audit_event(
        db,
        actor_type="teacher",
        actor_id=str(teacher_id),
        action="APPROVE_QUESTION_VERSION",
        target_type="question_version",
        target_id=version.id,
        details={"question_id": question.id, "draft_id": draft.id},
    )
    db.commit()
    db.refresh(version)
    return version


def list_approved_questions(db: Session) -> list[tuple[Question, QuestionVersion, AnswerKeyVersion]]:
    questions = db.execute(select(Question).order_by(Question.created_at.desc())).scalars().all()
    results: list[tuple[Question, QuestionVersion, AnswerKeyVersion]] = []
    for q in questions:
        if not q.active_version_id:
            continue
        qv = db.get(QuestionVersion, q.active_version_id)
        if qv is None:
            continue
        kv = db.execute(
            select(AnswerKeyVersion)
            .where(AnswerKeyVersion.question_version_id == qv.id)
            .order_by(AnswerKeyVersion.version_number.desc(), AnswerKeyVersion.approved_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        if kv is None:
            continue
        results.append((q, qv, kv))
    return results
