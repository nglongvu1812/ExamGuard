"""V6-605: exams that are only pictures of pages. All pages here are drawn by the tests."""

from __future__ import annotations

import io
import random
import shutil
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from app.converters import pdf_adapter, scan_reader
from app.converters.layout_reader import read_exam
from app.core.config import Settings
from app.db.models import SourceDocument
from app.main import create_app
from app.services.export_service import ensure_pdf_fonts
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from sqlalchemy import select

from conftest import teacher_headers

FONT = Path(__file__).resolve().parents[1] / "app" / "assets" / "fonts" / "DejaVuSans.ttf"
QUESTIONS = [
    "Câu 1. Thủ đô của Việt Nam là thành phố nào?",
    ("A. Hà Nội", "B. Đà Nẵng", "C. Cần Thơ", "D. Hải Phòng"),
    "Câu 2. Sông nào dài nhất nước ta?",
    ("A. Sông Hương", "B. Sông Hồng", "C. Sông Lam", "D. Sông Mã"),
    "Câu 3. Đỉnh núi nào cao nhất Việt Nam?",
    ("A. Bà Đen", "B. Langbiang", "C. Fansipan", "D. Ba Vì"),
]


def page(*lines: str | tuple[str, ...]) -> Image.Image:
    """An A4 page at 200 dpi; the parts of a tuple stand side by side."""
    sheet = Image.new("L", (1654, 2339), 255)
    draw, font = ImageDraw.Draw(sheet), ImageFont.truetype(str(FONT), 32)
    for i, line in enumerate(lines):
        for j, part in enumerate([line] if isinstance(line, str) else line):
            draw.text((150 + 350 * j, 150 + 62 * i), part, font=font, fill=0)
    return sheet


def scan_of(*pages: Image.Image) -> bytes:
    out = io.BytesIO()
    pages[0].save(out, "PDF", save_all=True, append_images=pages[1:], resolution=200, quality=85)
    return out.getvalue()


@pytest.fixture
def stored(monkeypatch: pytest.MonkeyPatch) -> list[bytes]:
    """Pictures go here instead of the database."""
    kept: list[bytes] = []

    def keep(*_: Any, content: bytes, **__: Any) -> SimpleNamespace:
        kept.append(content)
        return SimpleNamespace(id=f"asset{len(kept)}", mime_type="image/png")

    monkeypatch.setattr(pdf_adapter, "store_media_asset", keep)
    return kept


def read(content: bytes) -> tuple[list[Any], dict[str, Any]]:
    elements, info = pdf_adapter.extract_pdf_elements(content, db=None, assets_dir=Path("/nonexistent"))  # type: ignore[arg-type]
    return read_exam(elements), info


def text_of(blocks: list[dict[str, Any]]) -> str:
    return " ".join(b.get("text", f"[{b['type']}]") for b in blocks).strip()


def letters(drafts: list[Any]) -> list[str | None]:
    return [next((o.label for o in d.options if o.option_id in d.correct_option_ids), None) for d in drafts]


def assert_three_questions(drafts: list[Any]) -> None:
    assert len(drafts) == 3
    assert "Thủ đô của Việt Nam là thành phố nào?" in text_of(drafts[0].blocks)
    assert [text_of(o.blocks) for o in drafts[0].options] == ["Hà Nội", "Đà Nẵng", "Cần Thơ", "Hải Phòng"]
    assert [[o.label for o in d.options] for d in drafts] == [list("ABCD")] * 3
    assert all("SCANNED_PAGE" in d.warnings for d in drafts)


def test_a_clear_scan_is_read_and_always_flagged(stored: list[bytes]) -> None:
    drafts, info = read(scan_of(page(*QUESTIONS, "", "BẢNG ĐÁP ÁN", "1.A   2.B   3.C")))
    assert_three_questions(drafts)
    assert letters(drafts) == ["A", "B", "C"]
    assert info["scanned_pages"] == [1] and info["low_text_pages"] == []


def test_a_crooked_and_soft_scan_is_read(stored: list[bytes]) -> None:
    sheet = page(*QUESTIONS).rotate(1.5, Image.Resampling.BICUBIC, fillcolor=255)
    sheet = sheet.filter(ImageFilter.GaussianBlur(1)).point([60 + v * 170 // 255 for v in range(256)])
    drafts, _ = read(scan_of(sheet))
    assert_three_questions(drafts)
    assert letters(drafts) == [None] * 3


def test_empty_pages_noise_and_photos_do_not_stop_the_import(stored: list[bytes]) -> None:
    rng = random.Random(1)
    noise = Image.frombytes("L", (400, 560), rng.randbytes(400 * 560)).resize((1654, 2339))
    drafts, info = read(scan_of(page(), noise, page(*QUESTIONS)))
    assert_three_questions(drafts)
    assert 1 in info["low_text_pages"] and 3 in info["scanned_pages"]


def test_typed_and_scanned_pages_in_one_file(stored: list[bytes]) -> None:
    import pypdf
    from reportlab.pdfgen import canvas

    typed = io.BytesIO()
    sheet = canvas.Canvas(typed, pagesize=(595, 842))
    sheet.setFont(ensure_pdf_fonts()[0], 12)
    for i, line in enumerate(["Câu 4. Số nào chẵn?", "A. 1", "B. 3", "C. 4", "D. 5"]):
        sheet.drawString(60, 780 - 20 * i, line)
    sheet.save()
    whole = pypdf.PdfWriter()
    key = page("BẢNG ĐÁP ÁN", "1.A   2.B   3.C   4.C")
    for part in (scan_of(page(*QUESTIONS)), typed.getvalue(), scan_of(key)):
        whole.append(io.BytesIO(part))
    out = io.BytesIO()
    whole.write(out)
    drafts, info = read(out.getvalue())
    assert_three_questions(drafts[:3])
    assert info["scanned_pages"] == [1, 3]
    # The typed question itself is certain, its answer was read from a scan.
    assert text_of(drafts[3].options[2].blocks) == "4" and letters(drafts)[3] == "C"
    assert "SCANNED_PAGE" in drafts[3].warnings


def test_an_answer_that_cannot_be_read_is_left_open(stored: list[bytes]) -> None:
    sheet = page(*QUESTIONS, "", "BẢNG ĐÁP ÁN", ("Câu", "1", "2", "3"), ("Đáp án", "A", "", "C"))
    pen = ImageDraw.Draw(sheet)
    x, y = 150 + 350 * 2, 150 + 62 * 9
    for k in range(5):  # an answer crossed out
        pen.line((x, y + 8 * k, x + 34, y + 34 - 8 * k), fill=0, width=4)
    drafts, _ = read(scan_of(sheet))
    assert_three_questions(drafts)
    assert letters(drafts) == ["A", None, "C"]


def test_a_fraction_stays_a_picture(stored: list[bytes]) -> None:
    sheet = page("Câu 1. Giá trị của biểu thức bằng bao nhiêu?", "", "A.", "", "B. 25", "C. 36", "D. 49")
    pen, font = ImageDraw.Draw(sheet), ImageFont.truetype(str(FONT), 32)
    pen.text((206, 150 + 62 * 2 - 26), "1", font=font, fill=0)
    pen.line((200, 150 + 62 * 2 + 18, 232, 150 + 62 * 2 + 18), fill=0, width=3)
    pen.text((206, 150 + 62 * 2 + 24), "2", font=font, fill=0)
    drafts, _ = read(scan_of(sheet))
    assert [o.label for o in drafts[0].options] == list("ABCD")
    assert [b["type"] for b in drafts[0].options[0].blocks if b.get("text", "x").strip()] == ["image"]
    assert "SCAN_PICTURE" in drafts[0].warnings


def test_solutions_on_a_scan_do_not_reach_the_options(stored: list[bytes]) -> None:
    solved = [*QUESTIONS[:2], "Lời giải: Hà Nội là thủ đô từ năm 1945.", "Chọn A.", *QUESTIONS[2:]]
    drafts, _ = read(scan_of(page(*solved)))
    assert_three_questions(drafts)
    shown = " ".join(text_of(d.blocks) + " ".join(text_of(o.blocks) for o in d.options) for d in drafts)
    assert "1945" not in shown and "Lời giải" not in shown


@pytest.mark.parametrize("missing", ["library", "data"])
def test_without_the_reader_the_page_is_reported_as_before(
    missing: str, stored: list[bytes], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if missing == "library":
        monkeypatch.setitem(__import__("sys").modules, "tesserocr", None)
    else:
        monkeypatch.setattr(scan_reader, "_data_dir", lambda: tmp_path)
    _, info = read(scan_of(page(*QUESTIONS)))
    assert info["low_text_pages"] == [1] and info["scanned_pages"] == []


def test_a_scan_is_read_from_a_folder_with_vietnamese_letters(
    stored: list[bytes], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder, before = tmp_path / "Thầy Nguyễn Đức", Path.cwd()
    shutil.copytree(scan_reader._data_dir(), folder)
    monkeypatch.setattr(scan_reader, "_data_dir", lambda: folder)
    drafts, _ = read(scan_of(page(*QUESTIONS)))
    assert_three_questions(drafts)
    assert Path.cwd() == before


def test_import_shows_the_teacher_where_each_question_stands(tmp_path: Path) -> None:
    with TestClient(create_app(Settings(data_dir=tmp_path / "Data")), base_url="http://127.0.0.1") as client:
        headers = teacher_headers(client)
        file = ("quet.pdf", scan_of(page(*QUESTIONS)), "application/pdf")
        answer = client.post("/api/v1/questions/import", files={"file": file}, headers=headers)
        assert answer.status_code == 201, answer.text
        first, second, _ = answer.json()["drafts"]
        (part,) = first["source"]["scan"]
        x0, y0, x1, y1 = part["box"]
        assert 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1
        assert y1 <= second["source"]["scan"][0]["box"][1] + 0.01
        assert first["source"]["anchors"] == ["pdf:page=1"]
        sheet = client.get(f"/api/v1/assets/{part['asset_id']}")
        cut = Image.open(io.BytesIO(sheet.content))
        assert cut.height > cut.width > 1000
        # Nothing read from a scan goes into the Đề without the teacher having looked at it.
        address = f"/api/v1/questions/import/{first['import_job_id']}/approve-ready"
        ready = client.post(address, json={}, headers=headers)
        assert ready.json().get("approved_count", 0) == 0, ready.text


def test_a_long_scan_does_not_hold_up_the_exam(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """While pages are being read the server answers and others can write to the database."""
    reading, go_on = threading.Event(), threading.Event()

    @contextmanager
    def slow_engine() -> Iterator[None]:
        reading.set()
        assert go_on.wait(20)
        yield None

    monkeypatch.setattr(pdf_adapter, "scan_engine", slow_engine)
    with TestClient(create_app(Settings(data_dir=tmp_path / "Data")), base_url="http://127.0.0.1") as client:
        headers = teacher_headers(client)
        file = ("quet.pdf", scan_of(page(*QUESTIONS)), "application/pdf")
        done: list[int] = []

        def bring_in() -> None:
            answer = client.post("/api/v1/questions/import", files={"file": file}, headers=headers)
            done.append(answer.status_code)

        teacher = threading.Thread(target=bring_in)
        teacher.start()
        assert reading.wait(20)
        try:
            start = time.perf_counter()
            made = client.post("/api/v1/classes", json={"name": "12A1", "school_year": "2026"}, headers=headers)
            assert made.status_code in (200, 201), made.text
            assert time.perf_counter() - start < 3
            assert not done
        finally:
            go_on.set()
            teacher.join(30)
        assert done == [201]
        with client.app.state.session_factory() as db:  # type: ignore[attr-defined]
            assert len(db.scalars(select(SourceDocument)).all()) == 1
