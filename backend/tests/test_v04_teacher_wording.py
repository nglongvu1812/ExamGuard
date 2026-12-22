"""Sentences the server sends to the teacher's screen carry no internal names, and files keep readable names."""

import ast
import re
from pathlib import Path

import pytest
from app.launcher.network import get_firewall_guide
from app.services.export_service import sanitize_download_filename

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
            if INTERNAL.search(text) or re.search(r"\{\w+\.(status|state)\}", text):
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
