"""Health and system network API routes."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from app.db.models import SystemMetadata
from app.db.session import check_db_integrity
from app.launcher.network import (
    NetworkInterfaceInfo,
    discover_lan_interfaces,
    generate_qr_svg,
    get_firewall_guide,
)
from app.security.auth import require_teacher
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

# By name: the router may give the laptop another number tomorrow.
CHOSEN_NETWORK_KEY = "chosen_network"

router = APIRouter(prefix="/api/v1", tags=["system"])

# None: nothing wrong. "waiting": our Wi-Fi has no address yet. "missing": the address is on another network.
OwnWifi = Literal["waiting", "missing"] | None


class HealthResponse(BaseModel):
    status: str
    app_name: str
    app_version: str
    db_ok: bool
    db_journal_mode: str
    data_dir_writable: bool
    server_time_utc: str


class NetworkInterfaceDTO(BaseModel):
    name: str
    ip: str
    url: str
    kind: str
    recommended: bool


class NetworkStatusResponse(BaseModel):
    port: int
    selected_url: str
    qr_svg: str
    interfaces: list[NetworkInterfaceDTO]
    firewall_guide: list[str]
    offline_ready: bool


@router.get("/health", response_model=HealthResponse)
def get_health(request: Request) -> HealthResponse:
    settings = request.app.state.settings
    engine = request.app.state.engine
    db_ok, journal_mode = check_db_integrity(engine)
    writable = settings.data_dir.exists()
    return HealthResponse(
        status="ok" if db_ok and writable else "degraded",
        app_name=settings.app_name,
        app_version=settings.app_version,
        db_ok=db_ok,
        db_journal_mode=journal_mode,
        data_dir_writable=writable,
        server_time_utc=datetime.now(UTC).isoformat(),
    )


def student_port(state: Any) -> int:
    return int(getattr(state, "student_port", None) or getattr(state, "bound_port", state.settings.port))


def _hosting(state: Any) -> bool:
    return bool(state.classroom_wifi.on)


def _pick(state: Any, interfaces: list[NetworkInterfaceInfo], ip: str | None) -> NetworkInterfaceInfo | None:
    """The network just chosen, else the one chosen before, else the recommended one."""
    matched = next((iface for iface in interfaces if iface.ip == ip), None)
    if matched is None and not _hosting(state):
        with state.session_factory() as db:
            saved = db.get(SystemMetadata, CHOSEN_NETWORK_KEY)
        matched = next((iface for iface in interfaces if saved and iface.name == saved.value), None)
    return matched or next(iter(interfaces), None)


def _join_url(picked: NetworkInterfaceInfo | None, port: int) -> str:
    return picked.url if picked else f"http://127.0.0.1:{port}/join"


def student_address(state: Any, selected_ip: str | None = None) -> tuple[str, OwnWifi]:
    """http://<ip>:<student port> for the phones, and whether it is on the Wi-Fi this laptop gives out."""
    port = student_port(state)
    hosting = _hosting(state)
    picked = _pick(state, discover_lan_interfaces(port, hosting), selected_ip)
    own_wifi: OwnWifi = None
    if hosting and (picked is None or picked.kind != "hotspot"):
        own_wifi = "waiting" if state.classroom_wifi.waiting_for_address else "missing"
    return _join_url(picked, port).removesuffix("/join"), own_wifi


class ChooseNetworkRequest(BaseModel):
    ip: str = Field(max_length=64)


@router.post("/system/network", status_code=204, dependencies=[Depends(require_teacher)])
def post_choose_network(payload: ChooseNetworkRequest, request: Request) -> None:
    """Remember which network the phones should use, also after the app is closed."""
    state = request.app.state
    found = discover_lan_interfaces(student_port(state), _hosting(state))
    chosen = next((iface for iface in found if iface.ip == payload.ip), None)
    if chosen is None:
        raise HTTPException(status_code=404, detail="Máy không còn nối mạng này.")
    with state.session_factory() as db:
        db.merge(SystemMetadata(key=CHOSEN_NETWORK_KEY, value=chosen.name))
        db.commit()


@router.get("/system/network", response_model=NetworkStatusResponse)
def get_network_status(
    request: Request,
    selected_ip: str | None = Query(default=None),
) -> NetworkStatusResponse:
    port = student_port(request.app.state)
    hosting = _hosting(request.app.state)
    interfaces = discover_lan_interfaces(port, hosting)
    selected_url = _join_url(_pick(request.app.state, interfaces, selected_ip), port)

    return NetworkStatusResponse(
        port=port,
        selected_url=selected_url,
        qr_svg=generate_qr_svg(selected_url),
        interfaces=[
            NetworkInterfaceDTO(
                name=iface.name,
                ip=iface.ip,
                url=iface.url,
                kind=iface.kind,
                recommended=iface.recommended,
            )
            for iface in interfaces
        ],
        firewall_guide=get_firewall_guide(port, hosting),
        offline_ready=True,
    )
