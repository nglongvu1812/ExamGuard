"""Đợt 2: cổng học sinh chỉ có phần dành cho học sinh."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from app.main import API_ROUTERS
from app.student_app import STUDENT_ROUTES
from fastapi.routing import APIRoute
from starlette.websockets import WebSocketDisconnect

from conftest import Room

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


# --- two ports -------------------------------------------------------------------------------

def _concrete(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "x", path)


def test_student_port_only_has_student_routes(room: Room) -> None:
    hits = []
    checked = 0
    for route in (r for api_router in API_ROUTERS for r in api_router.routes):
        if not isinstance(route, APIRoute):
            continue
        for method in route.methods:
            if (method, route.path) in STUDENT_ROUTES:
                continue
            checked += 1
            res = room.phone.request(method, _concrete(route.path), headers=room.headers)
            if res.status_code not in (404, 405):
                hits.append((method, route.path, res.status_code))
    assert checked > 50 and hits == []
    for path in ("/api/v1/system/network", "/api/v1/exams", "/api/v1/auth/teacher/local-session"):
        assert room.phone.get(path, headers=room.headers).status_code in (404, 405)
        assert room.phone.post(path, headers=room.headers).status_code in (404, 405)


def test_teacher_pages_on_student_port_give_the_student_page(room: Room) -> None:
    student_index = (DIST / "student" / "index.html").read_text(encoding="utf-8")
    for path in ("/", "/results", "/classes", "/settings", "/join"):
        res = room.phone.get(path)
        assert res.status_code == 200 and res.text == student_index, path
    admin_js = next((DIST / "admin" / "assets").glob("admin-*.js")).name
    for path in ("/admin/index.html", f"/admin/assets/{admin_js}"):
        res = room.phone.get(path)
        assert res.status_code == 404 or res.text == student_index, path


def test_docs_are_off(room: Room) -> None:
    for client in (room.client, room.phone):
        for path in ("/docs", "/redoc", "/openapi.json"):
            res = client.get(path)
            assert "swagger" not in res.text.lower() and '"openapi"' not in res.text, path


def test_admin_port_refuses_foreign_host(room: Room) -> None:
    assert room.client.get("/api/v1/health", headers={"Host": "evil.example"}).status_code == 400
    assert room.client.get("/api/v1/health", headers={"Host": "evil.example:8001"}).status_code == 400
    assert room.client.get("/api/v1/health", headers={"Host": "127.0.0.1:1234"}).status_code == 200
    assert room.client.get("/api/v1/health", headers={"Host": "localhost"}).status_code == 200


def test_student_websocket_refuses_teacher(room: Room) -> None:
    token = room.headers["Authorization"].split()[1]
    with pytest.raises(WebSocketDisconnect) as exc, room.phone.websocket_connect(
        f"ws://127.0.0.1/ws/v1/room/{room.exam_id}?token={token}"
    ) as ws:
        ws.receive_json()
    assert exc.value.code == 1008
    # The same token still works on the teacher's own port.
    with room.client.websocket_connect(f"ws://127.0.0.1/ws/v1/room/{room.exam_id}?token={token}") as ws:
        assert ws.receive_json()["type"]


def test_nothing_leaks_on_student_port_before_publishing(room: Room) -> None:
    s = room.students[0]
    assert room.save(s).status_code == 200
    assert room.phone.post(f"/api/v1/attempts/{s.attempt_id}/submit", headers=s.headers).status_code == 200
    bodies = []
    for method, path in STUDENT_ROUTES:
        if method == "WS":
            continue
        url = path.replace("{attempt_id}", s.attempt_id).replace("{room_code}", "x").replace("{asset_id}", "x")
        res = room.phone.request(method, url, headers=s.headers, json={})
        bodies.append(res.content.decode("utf-8", errors="ignore"))
    token = s.headers["Authorization"].split()[1]
    with room.phone.websocket_connect(f"ws://127.0.0.1/ws/v1/room/{room.exam_id}?token={token}") as ws:
        bodies.append(json.dumps(ws.receive_json()))
    leaked = [k for k in ("correct_option_ids", "is_correct", "answer_key", "raw_correct", "score") for b in bodies
              if k in b]
    assert leaked == []


def test_network_status_uses_student_port(room: Room) -> None:
    room.app.state.student_port = 8123
    body = room.teacher("GET", "/system/network").json()
    assert body["port"] == 8123
    assert ":8123/" in body["selected_url"]
