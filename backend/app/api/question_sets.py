"""Question set ("Đề") routes (Teacher only)."""

from __future__ import annotations

from app.api.deps import get_db
from app.api.questions import ApprovedQuestionDTO, approved_question_dto
from app.security.auth import TeacherPrincipal, require_teacher
from app.services.question_set_service import get_question_set, list_question_sets, update_question_set
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

router = APIRouter(prefix="/api/v1/question-sets", tags=["question-sets"])


class QuestionSetDTO(BaseModel):
    id: str
    title: str
    question_count: int
    waiting_count: int
    archived_at: str | None
    created_at: str


class SetQuestionDTO(ApprovedQuestionDTO):
    position: int


class QuestionSetDetailDTO(BaseModel):
    id: str
    title: str
    import_job_id: str | None
    archived_at: str | None
    created_at: str
    questions: list[SetQuestionDTO]


class UpdateQuestionSetRequest(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    version_ids: list[str] | None = Field(default=None, max_length=500)
    archived: bool | None = None


def _detail(db: Session, set_id: str) -> QuestionSetDetailDTO:
    found, rows = get_question_set(db, set_id)
    return QuestionSetDetailDTO(
        id=found.id,
        title=found.title,
        import_job_id=found.import_job_id,
        archived_at=found.archived_at.isoformat() if found.archived_at else None,
        created_at=found.created_at.isoformat(),
        questions=[
            SetQuestionDTO(position=position, **approved_question_dto(*row).model_dump())
            for position, row in enumerate(rows, start=1)
        ],
    )


@router.get("", response_model=list[QuestionSetDTO])
def get_question_sets(
    archived: bool = False,
    _teacher: TeacherPrincipal = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> list[QuestionSetDTO]:
    """Sets in use; with ``archived=true`` the hidden ones are listed too."""
    return [
        QuestionSetDTO(
            id=s.id,
            title=s.title,
            question_count=question_count,
            waiting_count=waiting_count,
            archived_at=s.archived_at.isoformat() if s.archived_at else None,
            created_at=s.created_at.isoformat(),
        )
        for s, question_count, waiting_count in list_question_sets(db, include_archived=archived)
    ]


@router.get("/{set_id}", response_model=QuestionSetDetailDTO)
def get_question_set_detail(
    set_id: str,
    _teacher: TeacherPrincipal = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> QuestionSetDetailDTO:
    return _detail(db, set_id)


@router.patch("/{set_id}", response_model=QuestionSetDetailDTO)
def patch_question_set(
    set_id: str,
    payload: UpdateQuestionSetRequest,
    teacher: TeacherPrincipal = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> QuestionSetDetailDTO:
    update_question_set(
        db,
        set_id=set_id,
        title=payload.title,
        version_ids=payload.version_ids,
        archived=payload.archived,
        teacher_id=teacher.teacher_id,
    )
    return _detail(db, set_id)
