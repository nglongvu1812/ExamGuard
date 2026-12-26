"""Real Word and PDF files of made-up exams, read by the app, with the right label for every piece."""

from __future__ import annotations

import sys
import unicodedata
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(Path(__file__).parent)]

import app.converters.docx_adapter as docx_adapter  # noqa: E402
import app.converters.pdf_adapter as pdf_adapter  # noqa: E402
import numpy as np  # noqa: E402
from app.converters.layout_atoms import LABELS, Atom, cut_into_atoms, describe  # noqa: E402
from app.services.export_service import ensure_pdf_fonts  # noqa: E402
from exams import Exam, Para, make_exam  # noqa: E402
from files import to_docx, to_pdf  # noqa: E402

docx_adapter.store_media_asset = pdf_adapter.store_media_asset = (  # type: ignore[assignment]
    lambda *a, **k: SimpleNamespace(id="x", mime_type="image/png")
)
STICKY = "HNKE"  # a second line of these keeps the label, so the model remembers what is open


def squeeze(text: str) -> str:
    return "".join(unicodedata.normalize("NFC", text).split())


def read_file(exam: Exam, kind: str) -> list:
    nowhere = Path("/nonexistent")
    if kind == "docx":
        return docx_adapter.extract_docx_elements(to_docx(exam), db=None, assets_dir=nowhere)  # type: ignore[arg-type]
    return pdf_adapter.extract_pdf_elements(to_pdf(exam, ensure_pdf_fonts()[0]), db=None, assets_dir=nowhere)[0]  # type: ignore[arg-type]


def right_labels(exam: Exam, atoms: list[Atom]) -> list[int]:
    """Follow the exam as written and the pieces as read side by side; -1 where they cannot be matched."""
    written, starts = "", {}
    owner: list[str] = []
    counters: dict[str, int] = {}
    for item in exam.items:
        for para in [item] if isinstance(item, Para) else [c for row in item.rows for c in row]:
            number = ""
            if para.auto:
                counters[para.auto[0]] = i = counters.get(para.auto[0], 0) + 1
                number = para.auto[1].format(n=i, L="ABCDEFGH"[(i - 1) % 8], l="abcdefgh"[(i - 1) % 8])
            open_label = "I"
            for piece in para.pieces:
                text = squeeze(number + piece.text)
                number = ""
                if piece.label != "-" and text:
                    starts[len(written)] = piece.label
                    # A line that goes on with a heading, a solution and so on is still that.
                    open_label = piece.label if piece.label in STICKY else "I"
                    if piece.label == "I" and owner and owner[-1] in STICKY:
                        open_label = starts[len(written)] = owner[-1]
                written += text
                owner += [open_label] * len(text)
    running = {squeeze(t.replace("{p}", str(p))) for t in (exam.header, exam.footer) for p in range(1, 40)} - {""}
    labels, at = [], 0
    for atom in atoms:
        text = squeeze(atom.text)
        if text in running and not written.startswith(text, at):
            labels.append(LABELS.index("N"))
            continue
        found = at if written.startswith(text[:12], at) else written.find(text[:12], at, at + 600)
        if found < 0:
            labels.append(-1)
            continue
        labels.append(LABELS.index(starts.get(found, owner[found] if found < len(owner) else "I")))
        at = found + len(text)
    return labels


def sample(job: tuple[int, str, bool]) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
    seed, kind, unseen = job
    exam = make_exam(seed, unseen=unseen)
    atoms = cut_into_atoms(read_file(exam, kind))
    labels = np.array(right_labels(exam, atoms))
    if not len(atoms) or (labels < 0).mean() > 0.05:
        return None
    rows, hashes = describe(atoms)
    return rows, hashes, labels
