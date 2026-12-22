"""Sentences the server sends to the teacher's screen carry no internal names, and files keep readable names."""

import ast
import io
import re
from datetime import UTC
from pathlib import Path

import openpyxl
import pytest
from app.db.models import Submission
from app.launcher.network import discover_lan_interfaces, get_firewall_guide
from app.services.export_service import sanitize_download_filename
from sqlalchemy import select

from conftest import Room

APP = Path(__file__).resolve().parents[1] / "app"
INTERNAL = re.compile(
    r"\bOMR\b|SQLite|WebSocket|heartbeat|snapshot|localhost|\b(DRAFT|READY|WAITING|RUNNING|CLOSED|REVIEWED|PUBLISHED|CANCELLED"
    r"|ACTIVE|PENDING_APPROVAL|SUBMITTED)\b"
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("bang_diem_PHONG1_Kiểm tra 15 phút, Đại số", "bang_diem_PHONG1_Kiem_tra_15_phut_Dai_so"),
        ("DeGiay_ĐỀ THI THỬ", "DeGiay_DE_THI_THU"),
        ('a"\r\nX: b/../c', "a_X_b_.._c"),
        ("数学", "bang_diem"),
    ],
)
def test_download_names_keep_vietnamese(raw: str, expected: str) -> None:
    assert sanitize_download_filename(raw, "bang_diem") == expected


def test_error_sentences_have_no_internal_names() -> None:
    bad = []
    for path in sorted(APP.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.keyword) or node.arg != "detail":
                continue
            text = ast.unparse(node.value)
            if INTERNAL.search(text) or re.search(r"\{[\w.]*(status|state)\}", text):
                bad.append(f"{path.relative_to(APP)}:{node.value.lineno} {text}")
    assert bad == []


@pytest.mark.parametrize(("own", "other"), [("macOS", "Windows"), ("Windows", "macOS")])
def test_wifi_help_is_for_this_computer(monkeypatch: pytest.MonkeyPatch, own: str, other: str) -> None:
    system = {"macOS": "Darwin", "Windows": "Windows"}[own]
    monkeypatch.setattr("app.launcher.network.platform.system", lambda: system)
    text = " ".join(get_firewall_guide(8000))
    assert own in text and other not in text
    assert "8000" in text


def test_every_logged_action_has_a_sentence() -> None:
    """Settings shows the log to the teacher; an action without a sentence would show nothing useful."""
    logged = set()
    for path in sorted((APP / "services").glob("*.py")) + sorted((APP / "api").glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            named = isinstance(node, ast.keyword) and "action" in (node.arg or "")
            assigned = isinstance(node, ast.Assign) and "action" in ast.unparse(node.targets[0])
            if named or assigned:
                logged |= set(re.findall(r"'([A-Z]+(?:_[A-Z]+)+)'", ast.unparse(node.value)))
    logged |= {"UPDATE_QUESTION_SET", "ARCHIVE_QUESTION_SET", "RESTORE_QUESTION_SET"}  # named inside a loop
    assert len(logged) > 45
    page = (APP.parents[1] / "frontend/src/pages/teacher/settings/auditText.ts").read_text(encoding="utf-8")
    assert sorted(a for a in logged if not re.search(rf"^  {a}: ", page, re.M)) == []


def test_mac_networks_have_their_own_names(monkeypatch: pytest.MonkeyPatch) -> None:
    """A teacher picking between two addresses must see which one is the Wi-Fi."""
    ports = (
        "Hardware Port: Ethernet\nDevice: en0\nEthernet Address: aa\n\n"
        "Hardware Port: Wi-Fi\nDevice: en1\nEthernet Address: bb\n"
    )
    addresses = (
        "lo0: flags=8049<UP>\n\tinet 127.0.0.1 netmask 0xff000000\n"
        "en0: flags=8863<UP>\n\tinet6 fe80::1%en0\n\tinet 10.0.0.7 netmask 0xffffff00\n"
        "en1: flags=8863<UP>\n\tinet 192.168.1.10 netmask 0xffffff00\n"
        "bridge100: flags=8863<UP>\n\tinet 192.168.2.1 netmask 0xffffff00\n"
        "utun3: flags=8051<UP>\n\tinet 10.99.0.2 --> 10.99.0.1 netmask 0xffffffff\n"
    )
    monkeypatch.setattr("app.launcher.network.platform.system", lambda: "Darwin")
    monkeypatch.setattr(
        "app.launcher.network.subprocess.check_output",
        lambda command, **_: ports if "networksetup" in command[0] else addresses,
    )
    found = [(n.name, n.ip, n.kind) for n in discover_lan_interfaces(8000)]
    assert found == [
        ("Wi-Fi", "192.168.1.10", "wifi"),
        ("Ethernet", "10.0.0.7", "ethernet"),
        ("Hotspot", "192.168.2.1", "hotspot"),
    ]


def test_score_file_speaks_vietnamese_and_local_time(room: Room) -> None:
    student = room.students[0]
    submit = room.phone.post(f"/api/v1/attempts/{student.attempt_id}/submit", headers=student.headers)
    assert submit.status_code == 200
    room.teacher("POST", f"/exams/{room.exam_id}/close", json={"reason": "Hết giờ"})
    room.teacher("POST", f"/results/exams/{room.exam_id}/grade", json={"reason": "Chấm lần đầu"})
    file = room.teacher("GET", f"/results/exams/{room.exam_id}/export.xlsx")
    book = openpyxl.load_workbook(io.BytesIO(file.content))
    row = next(r for r in book["Bảng điểm"].iter_rows(min_row=2, values_only=True) if r[3] == "Đã nộp bài")
    with room.db() as db:
        at = db.scalars(select(Submission).where(Submission.attempt_id == student.attempt_id)).one().submitted_at
    assert row[4] == at.replace(tzinfo=UTC).astimezone().strftime("%d/%m/%Y %H:%M:%S")
    assert ("Trạng thái phòng", "Đã thu bài") in list(book["Thống kê"].iter_rows(values_only=True))
