"""Sentences the server sends to the teacher's screen carry no internal names, and files keep readable names."""

import ast
import re
from pathlib import Path

import pytest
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
