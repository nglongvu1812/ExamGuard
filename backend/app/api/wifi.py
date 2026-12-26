"""Teacher-only switch for the Wi-Fi this laptop gives out. Never on the student port."""

from __future__ import annotations

from app.launcher.classroom_wifi import PROBLEM_TEXT, ClassroomWifi, WifiStatus
from app.launcher.windows_wifi import WifiError
from app.security.auth import require_teacher
from fastapi import APIRouter, Depends, HTTPException, Request

router = APIRouter(prefix="/api/v1/system/wifi", tags=["system"], dependencies=[Depends(require_teacher)])


def _wifi(request: Request) -> ClassroomWifi:
    wifi: ClassroomWifi = request.app.state.classroom_wifi
    return wifi


@router.get("")
def get_wifi(request: Request) -> WifiStatus:
    return _wifi(request).status()


# Plain functions: waiting for Windows happens on a worker thread and never holds up a running exam.
@router.post("/start")
def post_start_wifi(request: Request) -> WifiStatus:
    wifi = _wifi(request)
    if not wifi.can_host:
        raise HTTPException(status_code=409, detail="App chưa tự phát Wi-Fi được trên máy này.")
    try:
        return wifi.start()
    except WifiError as exc:
        detail = f"Máy này chưa phát được Wi-Fi. {PROBLEM_TEXT[exc.problem]}"
        raise HTTPException(status_code=409, detail=detail) from exc


@router.post("/stop")
def post_stop_wifi(request: Request) -> WifiStatus:
    return _wifi(request).stop()
