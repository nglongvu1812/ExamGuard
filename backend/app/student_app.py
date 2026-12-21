"""The student port: what phones on the Wi-Fi can reach, and nothing else.

It is built from the admin app's own route objects and shares its state (database, tokens,
room hub), so both ports see the same exam. Only routes listed here are copied over.
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.routing import APIRoute, APIWebSocketRoute

from app.main import API_ROUTERS, serve_web_pages

# (method, path); "WS" marks a WebSocket route.
STUDENT_ROUTES: frozenset[tuple[str, str]] = frozenset(
    {
        ("GET", "/api/v1/health"),
        ("GET", "/api/v1/room/{room_code}/names"),
        ("POST", "/api/v1/room/{room_code}/join"),
        ("POST", "/api/v1/attempts/{attempt_id}/release"),
        ("GET", "/api/v1/attempts/me"),
        ("GET", "/api/v1/attempts/{attempt_id}"),
        ("GET", "/api/v1/attempts/me/paper"),
        ("POST", "/api/v1/attempts/{attempt_id}/answers"),
        ("GET", "/api/v1/attempts/{attempt_id}/sync"),
        ("POST", "/api/v1/attempts/{attempt_id}/submit"),
        ("POST", "/api/v1/attempts/{attempt_id}/heartbeat"),
        ("POST", "/api/v1/attempts/{attempt_id}/events"),
        ("POST", "/api/v1/attempts/{attempt_id}/refresh-token"),
        ("GET", "/api/v1/attempts/me/result"),
        ("GET", "/api/v1/attempts/{attempt_id}/result"),
        ("GET", "/api/v1/attempts/me/receipt.pdf"),
        ("GET", "/api/v1/attempts/me/share-card.png"),
        ("GET", "/api/v1/assets/{asset_id}"),
        ("WS", "/ws/v1/room/{exam_id}"),
    }
)


def create_student_app(admin: FastAPI) -> FastAPI:
    student = FastAPI(
        title="ExamGuard",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    student.state = admin.state
    student.examguard_surface = "student"  # type: ignore[attr-defined]  # read by the WebSocket route
    for route in (r for api_router in API_ROUTERS for r in api_router.routes):
        if isinstance(route, APIWebSocketRoute) and ("WS", route.path) in STUDENT_ROUTES:
            student.router.routes.append(route)
        elif isinstance(route, APIRoute):
            for method in route.methods or ():
                if (method, route.path) in STUDENT_ROUTES:
                    student.router.routes.append(route)
                    break
    static_dir = getattr(admin.state, "static_dir", None)
    if static_dir is not None:
        serve_web_pages(student, static_dir, bundles=("student",))
    return student
