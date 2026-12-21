"""Đợt 2: không còn PIN; cửa sổ app đổi khóa phiên lấy token giáo viên."""

from __future__ import annotations

from pathlib import Path

import pytest
from app.core.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from conftest import Room, phone_client

KEY_A, KEY_B = "a" * 64, "b" * 64


def _client(data_dir: Path, key: str) -> TestClient:
    return TestClient(create_app(Settings(data_dir=data_dir), app_key=key), base_url="http://127.0.0.1")


def _session(client: TestClient, key: str | None) -> tuple[int, dict[str, str]]:
    headers = {} if key is None else {"X-ExamGuard-App-Key": key}
    res = client.post("/api/v1/auth/app-session", headers=headers)
    token = res.json().get("token", "") if res.status_code == 200 else ""
    return res.status_code, {"Authorization": f"Bearer {token}"}


def test_app_key_gives_teacher_session(tmp_path: Path) -> None:
    with _client(tmp_path, KEY_A) as client:
        code, headers = _session(client, KEY_A)
        assert code == 200
        assert client.get("/api/v1/exams", headers=headers).status_code == 200


def test_wrong_or_missing_key_is_refused(tmp_path: Path) -> None:
    with _client(tmp_path, KEY_A) as client:
        assert _session(client, KEY_B)[0] == 401
        assert _session(client, None)[0] == 401
        assert _session(client, "")[0] == 401
        res = client.post("/api/v1/auth/app-session", headers={"X-ExamGuard-App-Key": KEY_B})
        assert res.json()["detail"] == "Hãy mở bằng app ExamGuard."


def test_token_from_previous_launch_is_refused(tmp_path: Path) -> None:
    with _client(tmp_path, KEY_A) as client:
        old = _session(client, KEY_A)[1]
    with _client(tmp_path, KEY_B) as client:
        assert client.get("/api/v1/exams", headers=old).status_code == 401
        token = old["Authorization"].split()[1]
        with pytest.raises(WebSocketDisconnect), client.websocket_connect(
            f"ws://127.0.0.1/ws/v1/room/x?token={token}"
        ) as ws:
            ws.receive_json()


def test_pin_endpoints_are_gone(tmp_path: Path) -> None:
    with _client(tmp_path, KEY_A) as client:
        for path in ("/api/v1/auth/teacher/login", "/api/v1/auth/teacher/local-session",
                     "/api/v1/auth/teacher/change-pin"):
            assert client.post(path, json={"pin": "123456"}).status_code in (404, 405), path


def test_app_session_not_on_student_port(room: Room) -> None:
    phone = phone_client(room.app)
    res = phone.post("/api/v1/auth/app-session", headers={"X-ExamGuard-App-Key": KEY_A})
    assert res.status_code in (404, 405)
