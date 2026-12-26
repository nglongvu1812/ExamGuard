"""v1.0: MathType formulas are read from the object in the Word file, or stay a picture with a warning."""

from __future__ import annotations

import io
import struct
import zipfile
from pathlib import Path

import pytest
from app.converters.mathtype import read_mathtype
from app.core.config import Settings
from app.main import create_app
from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from docx.oxml import parse_xml
from fastapi.testclient import TestClient

from conftest import teacher_headers

END = b"\0"
EMPTY = b"\x01\x01"  # a slot with nothing in it
TEXT, FUNCTION, VARIABLE, SYMBOL, VECTOR, NUMBER = 129, 130, 131, 134, 135, 136


def ch(text: str, face: int = VARIABLE) -> bytes:
    return b"".join(struct.pack("<BBBH", 2, 0, face, ord(c)) for c in text)


def marked(char: str, mark: int) -> bytes:
    return struct.pack("<BBBH", 2, 1, VARIABLE, ord(char)) + bytes([6, 0, mark]) + END


def line(*parts: bytes) -> bytes:
    return b"\x01\x00" + b"".join(parts) + END


def tmpl(kind: int, variation: int, *slots: bytes) -> bytes:
    var = bytes([variation]) if variation < 128 else bytes([variation & 0x7F | 0x80, variation >> 8])
    return bytes([3, 0, kind]) + var + b"\0" + b"".join(slots) + END


def pile(*lines: bytes) -> bytes:
    return bytes([4, 0, 1, 1]) + b"".join(lines) + END


def native(*parts: bytes, version: int = 5) -> bytes:
    # Fonts, sizes and the source typed by the author come before the formula, as MathType writes them.
    before = b"\x66\x05TeX\0x" + b"\x11\x05Times New Roman\0" + b"\x12\x00\x01\x2f\x01\x2f\x01\x01\x00" + b"\x0a"
    body = bytes([version, 1, 0, 7, 4]) + b"DSMT7\0\x00" + before + line(*parts) + END
    return struct.pack("<HIHI16x", 28, 0x20000, 0, len(body)) + body


def ole(stream: bytes, name: str = "Equation Native") -> bytes:
    """The smallest compound file with one stream in it."""
    small = len(stream) < 4096
    unit = 64 if small else 512
    count = -(-len(stream) // unit)
    padded = stream.ljust(count * unit, b"\0").ljust(-(-count * unit // 512) * 512, b"\0")
    sectors = len(padded) // 512
    last = 0xFFFFFFFE

    def chain(start: int, n: int) -> list[int]:
        return [*range(start + 1, start + n), last]

    fat = [0xFFFFFFFD, last, last, *chain(3, sectors)]
    mini = chain(0, count) if small else []

    def entry(title: str, kind: int, child: int, start: int, size: int) -> bytes:
        raw = title.encode("utf-16-le") + b"\0\0"
        head = raw.ljust(64, b"\0") + struct.pack("<HBB3I", len(raw), kind, 1, 0xFFFFFFFF, 0xFFFFFFFF, child)
        return head + bytes(36) + struct.pack("<IQ", start, size)

    directory = entry("Root Entry", 5, 1, 3 if small else last, len(padded) if small else 0)
    directory += entry(name, 2, 0xFFFFFFFF, 0 if small else 3, len(stream))
    header = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(16)
    header += struct.pack("<5H6x", 0x3E, 3, 0xFFFE, 9, 6) + struct.pack("<9I", 0, 1, 1, 0, 4096, 2, 1, last, 0)
    header += struct.pack("<109I", 0, *[0xFFFFFFFF] * 108)

    def table(numbers: list[int]) -> bytes:
        return struct.pack(f"<{len(numbers)}I", *numbers).ljust(512, b"\xff")

    return header + table(fat) + directory.ljust(512, b"\0") + table(mini) + padded


def read(*parts: bytes) -> str | None:
    return read_mathtype(ole(native(*parts)))


@pytest.mark.parametrize(
    ("parts", "latex"),
    [
        ([ch("x"), ch("+", SYMBOL), ch("1", NUMBER)], "x+1"),
        ([ch("H"), tmpl(27, 0, line(ch("2", NUMBER)), EMPTY), ch("O")], "H_{2}O"),
        ([ch("x"), tmpl(28, 0, EMPTY, line(ch("2", NUMBER)))], "x^{2}"),
        ([ch("S"), tmpl(29, 0, line(ch("4")), line(ch("2")))], "S_{4}^{2}"),
        # The numbers in front of an isotope.
        ([tmpl(29, 1, line(ch("6")), line(ch("14"))), ch("C")], "{}_{6}^{14}C"),
        ([tmpl(11, 0, line(ch("a")), line(ch("b")))], r"\frac{a}{b}"),
        ([tmpl(10, 0, line(ch("x")), EMPTY)], r"\sqrt{x}"),
        ([tmpl(10, 1, line(ch("x")), line(ch("3")))], r"\sqrt[3]{x}"),
        # Lower limit first, then upper, as three other open readers of this format have it.
        ([tmpl(15, 0x31, line(ch("fdx")), line(ch("0")), line(ch("1")), ch("∫", 150))], r"\int_{0}^{1} fdx"),
        ([tmpl(16, 0x73, line(ch("k")), line(ch("1")), line(ch("n")), ch("∑", 150))], r"\sum_{1}^{n} k"),
        (
            [tmpl(23, 0x10, line(ch("lim", FUNCTION)), line(ch("x"), ch("→", SYMBOL), ch("0")), EMPTY)],
            r"\lim\limits_{x\to 0}",
        ),
        ([tmpl(1, 3, line(ch("x")), ch("(", 150), ch(")", 150))], r"\left(x\right)"),
        (
            [tmpl(2, 1, line(pile(line(ch("x=1")), line(ch("y=2")))), ch("{", 150))],
            r"\left\{\begin{array}{l}x=1 \\ y=2\end{array}\right.",
        ),
        # The interval ]a;b[ as written in Vietnam.
        ([tmpl(9, 0x23, line(ch("a;b")), ch("]", 150), ch("[", 150))], r"\left]a;b\right["),
        ([tmpl(31, 2, line(ch("AB")))], r"\overrightarrow{AB}"),
        ([marked("u", 11)], r"\vec{u}"),
        ([marked("f", 5)], "f'"),
        ([tmpl(14, 0x24, line(ch("t"), tmpl(28, 0, EMPTY, line(ch("°")))), EMPTY)], r"\xrightarrow{t^{\circ }}"),
        ([tmpl(14, 0x2C, line(ch("a")), line(ch("b")))], r"\xrightarrow[b]{a}"),
        ([tmpl(14, 0x06, line(ch("p")), EMPTY)], r"\xrightleftharpoons{p}"),
        ([ch("sin", FUNCTION), ch("x")], r"\sin x"),
        ([ch("mol", TEXT)], r"\mathrm{mol}"),
        ([ch("nếu x", TEXT)], r"\text{nếu x}"),
        ([ch("10", NUMBER), ch("%", TEXT)], r"10\%"),
        (
            [bytes([5, 0, 1, 2, 1, 2, 2, 0, 0]) + b"".join(line(ch(c)) for c in "abcd") + END],
            r"\begin{array}{cc}a & b \\ c & d\end{array}",
        ),
    ],
)
def test_reads_what_the_author_typed(parts: list[bytes], latex: str) -> None:
    assert read(*parts) == latex


def test_a_moved_letter_is_still_read() -> None:
    near = struct.pack("<BBBBBH", 2, 8, 130, 128, VARIABLE, ord("a"))
    beside = struct.pack("<BBBBBH", 2, 8, 128, 130, VARIABLE, ord("b"))
    far = struct.pack("<BBBBhhBH", 2, 8, 128, 128, 300, 0, VARIABLE, ord("c"))
    assert read(near, beside, far) == "abc"


def test_a_long_formula_is_read_from_the_ordinary_sectors() -> None:
    assert read(ch("x" * 1500)) == "x" * 1500


@pytest.mark.parametrize(
    "file",
    [
        b"",
        b"not an ole file" * 100,
        ole(native(ch("x")), name="Other"),
        ole(native(ch("x"), version=3)),  # the older format numbers its templates in another way
        ole(native(ch("\ue123"))),  # a sign only MathType's own font knows
        ole(native(tmpl(26, 0, line(ch("x")), line(ch("y"))))),  # long division
        ole(native(struct.pack("<BBBB", 2, 0x20, VARIABLE, 65))),  # a letter given only by its place in a font
        ole(native(ch("x"))[:-3]),
        ole(native(ch("x")))[:1400],
    ],
)
def test_anything_not_understood_is_not_guessed(file: bytes) -> None:
    assert read_mathtype(file) is None


def test_a_file_that_points_at_itself_ends() -> None:
    raw = bytearray(ole(native(ch("x" * 1500))))
    struct.pack_into("<I", raw, 512 + 4 * 4, 3)  # the second sector of the stream leads back to the first
    assert read_mathtype(bytes(raw)) is None


def _exam_with(objects: list[bytes]) -> bytes:
    doc = Document()
    for n, data in enumerate(objects, start=1):
        p = doc.add_paragraph(f"Câu {n}. Giá trị của ")
        part = Part(
            PackURI(f"/word/embeddings/oleObject{n}.bin"),
            "application/vnd.openxmlformats-officedocument.oleObject",
            data,
            doc.part.package,
        )
        rid = doc.part.relate_to(part, RELATIONSHIP_TYPE.OLE_OBJECT)
        p._p.append(
            parse_xml(
                '<w:r xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
                'xmlns:o="urn:schemas-microsoft-com:office:office" '
                'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><w:object>'
                f'<o:OLEObject Type="Embed" ProgID="Equation.DSMT4" r:id="{rid}"/></w:object></w:r>'
            )
        )
        p.add_run(" bằng bao nhiêu?")
        for label in "ABCD":
            doc.add_paragraph(f"{label}. số {label}")
    out = io.BytesIO()
    doc.save(out)
    assert zipfile.is_zipfile(out)
    return out.getvalue()


def test_word_import_shows_the_formula_and_warns_only_when_it_could_not(tmp_path: Path) -> None:
    good = ole(native(tmpl(11, 0, line(ch("a")), line(ch("b")))))
    with TestClient(create_app(Settings(data_dir=tmp_path)), base_url="http://127.0.0.1") as client:
        res = client.post(
            "/api/v1/questions/import",
            headers=teacher_headers(client),
            files={"file": ("de.docx", _exam_with([good, b"broken"]))},
        )
        assert res.status_code == 201, res.text
        first, second = res.json()["drafts"]
    assert [b["latex"] for b in first["blocks"] if b["type"] == "math"] == [r"\frac{a}{b}"]
    assert "MATH_FALLBACK_IMAGE" not in first["warnings"]
    assert "MATH_FALLBACK_IMAGE" in second["warnings"]
