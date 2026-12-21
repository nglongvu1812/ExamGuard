"""Đợt 2: cổng học sinh chỉ có phần dành cho học sinh."""

from __future__ import annotations

from pathlib import Path

DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"

# Strings that only teacher pages and teacher API calls contain.
TEACHER_MARKERS = (
    "/api/v1/classes",
    "/api/v1/results/exams",
    "/api/v1/questions",
    "/api/v1/auth",
    "Danh sách lớp",
    "Danh sách các bản sao lưu đã tạo",
)


def _bundle(name: str) -> str:
    return "".join(p.read_text(encoding="utf-8") for p in (DIST / name / "assets").glob("*.js"))


def test_student_bundle_has_no_teacher_code() -> None:
    bundle = _bundle("student")
    assert "/api/v1/attempts" in bundle
    assert [m for m in TEACHER_MARKERS if m in bundle] == []


def test_admin_bundle_exists() -> None:
    assert (DIST / "admin" / "index.html").is_file()
    assert "Danh sách lớp" in _bundle("admin")
