"""How many made-up questions a reader gets exactly right, from real Word and PDF files.

python evaluate.py [--reader rules|model] [--count 60]
"""

from __future__ import annotations

import argparse
import collections
import re
import sys
import time
import unicodedata
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(Path(__file__).parent)]

import app.converters.docx_adapter as docx_adapter  # noqa: E402
import app.converters.pdf_adapter as pdf_adapter  # noqa: E402
from app.converters.segmenter import segment_elements  # noqa: E402
from app.services.export_service import ensure_pdf_fonts  # noqa: E402
from exams import Exam, make_exam  # noqa: E402
from files import to_docx, to_pdf  # noqa: E402

NOWHERE = Path("/nonexistent")


def plain(text: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFC", text))


def words(blocks: list[dict]) -> str:
    out = []
    for b in blocks:
        out += [b.get("text", "")] if b["type"] != "table" else [c for row in b["rows"] for c in row]
    return plain(" ".join(out))


def score(exam: Exam, drafts: list, tally: collections.Counter) -> None:
    """Truths are matched to drafts by stem; a stem read wrongly counts as a miss."""
    by_stem = collections.defaultdict(list)
    for d in drafts:
        statements = [f"{o.label})" + words(o.blocks) for o in d.options] if d.kind == "true_false" else []
        by_stem[words(d.blocks) + "".join(statements)].append(d)
    everything = " ".join(words(d.blocks) + " ".join(words(o.blocks) for o in d.options) for d in drafts)
    tally["leaks"] += sum(plain(s) in everything for s in exam.secrets)
    tally["secrets"] += len(exam.secrets)
    matched = 0
    for truth in exam.truths:
        tally["questions"] += 1
        # "a. ..." and "a) ..." are the same statement.
        stem = re.sub(r"(?<= )([a-d])\. ", r"\1) ", truth.stem) if truth.kind == "tf" else truth.stem
        found = by_stem.get(plain(stem))
        if not found:
            continue
        want = [plain(o) for o in truth.options]
        # Two questions may share a short stem such as "Chọn đáp án đúng nhất."
        d = next((d for d in found if [words(o.blocks) for o in d.options] == want), found[0])
        found.remove(d)
        matched += 1
        if truth.kind != "single":
            # Without a heading over the part, statements left in the stem with a warning are fine.
            tally["right"] += d.kind != "single_choice" or not d.options
            tally["flagged"] += bool(d.warnings)
            continue
        same = [words(o.blocks) for o in d.options] == want
        # An answer is wrong when it points at another text, whatever its letter.
        chosen = [i for i, o in enumerate(d.options) if o.option_id in d.correct_option_ids]
        tally["right"] += same
        tally["key_given"] += truth.answer is not None
        tally["key_right"] += same and truth.answer is not None and chosen == [truth.answer]
        tally["key_wrong"] += bool(chosen) and chosen != [truth.answer]
        if not d.warnings:
            tally["clear"] += 1
            tally["clear_wrong"] += not same or chosen != [truth.answer]
    # Drafts nobody asked for that would still be approved without a look.
    for rest in by_stem.values():
        tally["clear_wrong"] += sum(not d.warnings for d in rest)
        tally["clear"] += sum(not d.warnings for d in rest)
    tally["extra"] += max(0, len(drafts) - matched)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reader", default="model")
    ap.add_argument("--count", type=int, default=60)
    ap.add_argument("--worst", action="store_true")
    args = ap.parse_args()
    read = segment_elements
    if args.reader == "model":
        from app.converters.layout_reader import read_exam as read  # type: ignore[assignment]
    fake = lambda *a, **k: SimpleNamespace(id="x", mime_type="image/png")  # noqa: E731
    docx_adapter.store_media_asset = pdf_adapter.store_media_asset = fake  # type: ignore[assignment]
    font = ensure_pdf_fonts()[0]
    print(f"{'':22}{'đúng trọn':>10}{'đáp án đúng':>13}{'đáp án sai':>12}{'“rõ” mà sai':>13}{'lộ lời giải':>13}{'thừa':>6}{'giây/đề':>9}")
    for unseen in (False, True):
        for kind in ("docx", "pdf"):
            tally: collections.Counter = collections.Counter()
            styles: dict[str, list[int]] = collections.defaultdict(lambda: [0, 0])
            spent = 0.0
            for seed in range(900_000, 900_000 + args.count):
                exam = make_exam(seed, unseen=unseen)
                data = to_docx(exam) if kind == "docx" else to_pdf(exam, font)
                start = time.perf_counter()
                if kind == "docx":
                    elements = docx_adapter.extract_docx_elements(data, db=None, assets_dir=NOWHERE)  # type: ignore[arg-type]
                else:
                    elements, _ = pdf_adapter.extract_pdf_elements(data, db=None, assets_dir=NOWHERE)  # type: ignore[arg-type]
                drafts = read(elements)
                spent += time.perf_counter() - start
                before = tally["right"]
                score(exam, drafts, tally)
                for name, value in [*exam.style.items(), ("columns", str(exam.columns))]:
                    s = styles[f"{name}={value}"]
                    s[0] += tally["right"] - before
                    s[1] += len(exam.truths)
            t = tally
            pct = lambda a, b: f"{100 * t[a] / max(1, t[b]):.1f}%"  # noqa: E731
            name = f"{kind} {'kiểu lạ' if unseen else 'kiểu quen'}"
            print(f"{name:22}{pct('right', 'questions'):>10}{pct('key_right', 'key_given'):>13}{t['key_wrong']:>12}"
                  f"{str(t['clear_wrong']) + '/' + str(t['clear']):>13}{str(t['leaks']) + '/' + str(t['secrets']):>13}{t['extra']:>6}{spent / args.count:>9.2f}")  # fmt: skip
            if args.worst:
                for style, (a, b) in sorted(styles.items(), key=lambda kv: kv[1][0] / kv[1][1])[:8]:
                    print(f"      {style:36}{a}/{b}")


if __name__ == "__main__":
    main()
