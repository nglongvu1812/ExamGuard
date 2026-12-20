"""Errors a student's phone has to tell apart by code, not by reading the Vietnamese sentence."""

from __future__ import annotations

from fastapi import HTTPException

ERROR_CODE_HEADER = "X-ExamGuard-Code"


def student_error(status_code: int, code: str, detail: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail=detail, headers={ERROR_CODE_HEADER: code})
