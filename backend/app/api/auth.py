"""Teacher sign-in: the ExamGuard window trades this launch's app key for a teacher token.

There is no PIN. Whoever runs the app on this laptop is the teacher; the key exists only so a
browser tab on the same laptop cannot use the admin port (see ADR-017).
"""

from __future__ import annotations

import hashlib
import hmac

from app.api.deps import get_db
from app.security.auth import SlidingWindowRateLimiter, sign_token
from app.services.audit_service import record_audit_event
from app.services.roster_service import ensure_default_teacher
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

# The token dies with the launch (its "launch" claim), so it may outlive a long school day.
APP_SESSION_TTL_S = 7 * 24 * 3600


class TeacherSessionResponse(BaseModel):
    token: str
    teacher_id: int
    display_name: str
    role: str


def app_key_id(app_key: str) -> str:
    return hashlib.sha256(app_key.encode("utf-8")).hexdigest()[:16]


@router.post("/app-session", response_model=TeacherSessionResponse)
def create_app_session(
    request: Request,
    x_examguard_app_key: str = Header(default=""),
    db: Session = Depends(get_db),
) -> TeacherSessionResponse:
    refused = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Hãy mở bằng app ExamGuard.")
    if not x_examguard_app_key:
        raise refused
    # Only requests that carry the header count: a page on another origin cannot send it.
    limiter: SlidingWindowRateLimiter = request.app.state.join_rate_limiter
    limiter.check_and_record("app_key")
    expected: bytes = request.app.state.app_key_digest
    given = hashlib.sha256(x_examguard_app_key.encode("utf-8")).digest()
    if not hmac.compare_digest(expected, given):
        raise refused
    limiter.reset("app_key")

    teacher = ensure_default_teacher(db)
    token = sign_token(
        {
            "role": "teacher",
            "teacher_id": teacher.id,
            "display_name": teacher.display_name,
            "launch": request.app.state.app_key_id,
        },
        request.app.state.server_secret,
        ttl_seconds=APP_SESSION_TTL_S,
    )
    record_audit_event(
        db,
        actor_type="teacher",
        actor_id=str(teacher.id),
        action="TEACHER_APP_SESSION",
        target_type="teacher_profile",
        target_id=str(teacher.id),
    )
    return TeacherSessionResponse(
        token=token, teacher_id=teacher.id, display_name=teacher.display_name, role="teacher"
    )
