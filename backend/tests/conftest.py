"""Shared fixture: one running exam with two fake students on a throwaway data directory."""

from __future__ import annotations

import io
import json
import secrets
import sqlite3
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from app.api.auth import app_key_id
from app.core.config import Settings
from app.db.models import Attempt, Exam, Submission
from app.main import create_app
from app.security.auth import StudentPrincipal, load_or_create_server_secret, sign_token
from app.services.roster_service import ensure_default_teacher
from app.student_app import create_student_app
from docx import Document
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@dataclass
class StudentSession:
    attempt_id: str
    headers: dict[str, str]
    principal: StudentPrincipal
    questions: list[dict[str, Any]] = field(default_factory=list)


class Room:
    """A RUNNING exam: 3 questions, 900 seconds, students HS401 and HS402. Correct option text is i + 1."""

    def __init__(self, data_dir: Path) -> None:
        self.settings = Settings(data_dir=data_dir)
        # One key for the room's life: the app restarts its server with the same launch key.
        self.app_key = secrets.token_hex(32)
        self.students: list[StudentSession] = []
        self._open()
        self.headers = teacher_headers(self.client)
        self._create_running_exam()

    def _open(self) -> None:
        self.app: FastAPI = create_app(self.settings, app_key=self.app_key)
        self.client = TestClient(self.app, base_url="http://127.0.0.1")
        self.client.__enter__()
        self.phone = phone_client(self.app)

    def shutdown(self) -> None:
        self.client.__exit__(None, None, None)

    def reopen(self) -> None:
        """Stop the server and start a new one on the same data directory."""
        self.shutdown()
        self._open()

    def _create_running_exam(self) -> None:
        c, h = self.client, self.headers
        class_id = c.post(
            "/api/v1/classes", json={"name": "12A9", "academic_year": "2026-2027"}, headers=h
        ).json()["id"]
        for idx in (1, 2):
            c.post(
                f"/api/v1/classes/{class_id}/students",
                json={"roster_code": f"HS40{idx}", "full_name": f"Thí sinh {idx}"},
                headers=h,
            )
        created = c.post(
            "/api/v1/exams",
            json={
                "classroom_id": class_id,
                "title": "Kiểm tra giả lập",
                "duration_s": 900,
                "question_version_ids": seed_questions(c, h),
                "open_waiting": True,
            },
            headers=h,
        ).json()
        self.class_id = class_id
        self.exam_id: str = created["exam"]["exam_id"]
        room_code = created["exam"]["room_code"]
        for roster_code, student_id in roster_ids(c, h, class_id).items():
            joined = join_by_name(c, room_code, student_id, f"browser-{roster_code}").json()
            attempt_id = joined["attempt"]["attempt_id"]
            with self.db() as db:
                att = db.get(Attempt, attempt_id)
                principal = StudentPrincipal(
                    attempt_id=att.id,
                    exam_id=att.exam_id,
                    student_id=att.student_id,
                    session_id=att.session_id,
                )
            self.students.append(
                StudentSession(attempt_id, {"Authorization": f"Bearer {joined['attempt_token']}"}, principal)
            )
        assert c.post(f"/api/v1/rooms/{self.exam_id}/approve-all", headers=h).status_code == 200
        assert c.post(f"/api/v1/exams/{self.exam_id}/start", headers=h).status_code == 200
        for s in self.students:
            s.questions = c.get("/api/v1/attempts/me/paper", headers=s.headers).json()["questions"]

    def db(self) -> Any:
        return self.app.state.session_factory()

    def teacher(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        return self.client.request(method, f"/api/v1{path}", headers=self.headers, **kwargs)

    def save(self, s: StudentSession, q: int = 0, opt: int = 0, key: str | None = None) -> httpx.Response:
        question = s.questions[q]
        return self.client.post(
            f"/api/v1/attempts/{s.attempt_id}/answers",
            json={
                "question_version_id": question["question_version_id"],
                "selected_option_ids": [question["options"][opt]["option_id"]],
                "idempotency_key": key or str(uuid.uuid4()),
            },
            headers=s.headers,
        )

    def set_deadline(self, seconds_from_now: float) -> None:
        with self.db() as db:
            exam = db.get(Exam, self.exam_id)
            exam.deadline_at = datetime.now(UTC) + timedelta(seconds=seconds_from_now)
            db.commit()

    def submission(self, s: StudentSession) -> Submission | None:
        with self.db() as db:
            return db.execute(
                select(Submission).where(Submission.attempt_id == s.attempt_id)
            ).scalar_one_or_none()

    def snapshot(self, s: StudentSession) -> dict[str, list[str]]:
        sub = self.submission(s)
        assert sub is not None
        answers: dict[str, list[str]] = json.loads(sub.answer_snapshot_json)
        return answers


def roster_ids(client: TestClient, headers: dict[str, str], class_id: str) -> dict[str, str]:
    """roster_code -> student_id for a class, as the teacher sees it."""
    students = client.get(f"/api/v1/classes/{class_id}/students", headers=headers).json()
    return {st["roster_code"]: st["id"] for st in students}


def join_by_name(client: TestClient, room_code: str, student_id: str, browser_key: str) -> httpx.Response:
    """A phone tapping a name in the room's list."""
    return client.post(
        f"/api/v1/room/{room_code}/join", json={"student_id": student_id, "browser_key": browser_key}
    )


def phone_client(app: FastAPI) -> TestClient:
    """A phone on the Wi-Fi talking to the student port of a running ``app`` (shares its state)."""
    return TestClient(
        create_student_app(app), base_url="http://192.168.1.50:8000", client=("192.168.1.50", 50000)
    )


def teacher_token(client: TestClient) -> str:
    """A token as the ExamGuard window would get it for this launch (client must be started)."""
    state = client.app.state  # type: ignore[attr-defined]
    with state.session_factory() as db:
        teacher = ensure_default_teacher(db)
        claims = {"role": "teacher", "teacher_id": teacher.id, "display_name": teacher.display_name}
    return sign_token({**claims, "launch": state.app_key_id}, state.server_secret)


def launch_token(data_dir: Path, app_key: str) -> str:
    """The token a server started with ``app_key`` on ``data_dir`` accepts (for out-of-process servers)."""
    with sqlite3.connect(Settings(data_dir=data_dir).db_path) as conn:
        teacher_id, name = conn.execute("SELECT id, display_name FROM teacher_profiles ORDER BY id").fetchone()
    claims = {"role": "teacher", "teacher_id": teacher_id, "display_name": name, "launch": app_key_id(app_key)}
    return sign_token(claims, load_or_create_server_secret(data_dir))


def teacher_headers(client: TestClient) -> dict[str, str]:
    return {"Authorization": f"Bearer {teacher_token(client)}"}


def seed_questions(client: TestClient, headers: dict[str, str], n: int = 3) -> list[str]:
    doc = Document()
    for i in range(1, n + 1):
        doc.add_paragraph(f"Câu {i}: Số {i} + 1 bằng?")
        doc.add_paragraph(f"A. {i}   B. {i + 1}   C. {i + 2}   D. {i + 3}")
    doc.add_paragraph("ĐÁP ÁN: " + " ".join(f"{i}B" for i in range(1, n + 1)))
    buf = io.BytesIO()
    doc.save(buf)
    job = client.post(
        "/api/v1/questions/import",
        files={"file": ("de_gia_lap.docx", buf.getvalue(), DOCX_MIME)},
        headers=headers,
    ).json()["job_id"]
    client.post(f"/api/v1/questions/import/{job}/approve-ready", headers=headers)
    return [item["version_id"] for item in client.get("/api/v1/questions/bank", headers=headers).json()]


@pytest.fixture
def room(tmp_path: Path) -> Iterator[Room]:
    r = Room(tmp_path / "Data")
    try:
        yield r
    finally:
        r.shutdown()
