"""Teacher-only: look for a newer ExamGuard and put it in place. Never on the student port."""

from __future__ import annotations

from app.api.deps import get_db
from app.db.models import SystemMetadata
from app.security.auth import TeacherPrincipal, require_teacher
from app.services.audit_service import record_audit_event
from app.services.update_service import AUTO_CHECK_KEY, Updater, UpdateStatus
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

router = APIRouter(prefix="/api/v1/system/update", tags=["system"], dependencies=[Depends(require_teacher)])


class UpdateSettings(BaseModel):
    auto_check: bool


def _updater(request: Request) -> Updater:
    updater: Updater = request.app.state.updater
    return updater


def _refuse_during_an_exam(updater: Updater) -> None:
    if updater.exam_open():
        raise HTTPException(status_code=409, detail="Đang có buổi thi. Hãy cập nhật sau khi đóng phòng.")


@router.get("")
def get_update(request: Request) -> UpdateStatus:
    return _updater(request).status()


@router.put("")
def put_update_settings(body: UpdateSettings, request: Request, db: Session = Depends(get_db)) -> UpdateStatus:
    db.merge(SystemMetadata(key=AUTO_CHECK_KEY, value="on" if body.auto_check else "off"))
    db.commit()
    return _updater(request).status()


@router.post("/check")
def post_check_update(request: Request) -> UpdateStatus:
    updater = _updater(request)
    _refuse_during_an_exam(updater)
    updater.check()
    return updater.status()


@router.post("/install")
def post_install_update(
    request: Request,
    db: Session = Depends(get_db),
    teacher: TeacherPrincipal = Depends(require_teacher),
) -> UpdateStatus:
    updater = _updater(request)
    _refuse_during_an_exam(updater)
    if not updater.release or not updater.program:
        raise HTTPException(status_code=409, detail="Chưa có bản mới để cài.")
    record_audit_event(
        db,
        actor_type="teacher",
        actor_id=str(teacher.teacher_id),
        action="INSTALL_UPDATE",
        target_type="system",
        target_id=updater.release.version,
        details={"from": updater.current, "sha256": updater.release.sha256},
    )
    db.commit()
    updater.state = "downloading"  # the page asks again right away, maybe before the thread begins
    updater.in_background(updater.install)
    return updater.status()
