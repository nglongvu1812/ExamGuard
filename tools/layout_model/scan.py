"""Turn a made-up exam PDF into a scanned one, a little crooked, soft and noisy, and see how the app reads it.

python scan.py [--count 12] [--look office poor] [--worst]     macOS only: it draws the pages with sips.
"""

from __future__ import annotations

import argparse
import difflib
import io
import random
import subprocess
import sys
import tempfile
import time
from collections import Counter
from multiprocessing import Pool
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pypdf
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(Path(__file__).parent)]

# Paper leaning in degrees, blur in pixels, noise, darkest and lightest grey, JPEG quality.
LOOKS = {
    "clean": (0.0, 0.0, 0, (10, 250), 85),
    "office": (0.5, 0.6, 5, (30, 240), 75),
    "poor": (1.5, 1.0, 12, (60, 215), 50),
}


def page_pictures(pdf: bytes, dpi: int) -> list[Image.Image]:
    pictures = []
    with tempfile.TemporaryDirectory() as tmp:
        for i, page in enumerate(pypdf.PdfReader(io.BytesIO(pdf)).pages):
            one = pypdf.PdfWriter()
            # sips draws a page at 72 dpi and only then resizes, so the page itself has to be larger.
            one.add_page(page).scale_by(dpi / 72)
            source, target = Path(tmp, f"{i}.pdf"), Path(tmp, f"{i}.png")
            one.write(source)
            command = ["sips", "-s", "format", "png", str(source), "--out", str(target)]
            subprocess.run(command, check=True, capture_output=True)
            seen = Image.open(target).convert("RGBA")
            white = Image.new("RGBA", seen.size, "white")
            pictures.append(Image.alpha_composite(white, seen).convert("L"))
    return pictures


def to_scan(pdf: bytes, seed: int, look: str = "office", dpi: int = 200) -> bytes:
    rng = random.Random(seed)
    lean, blur, noise, (dark, light), quality = LOOKS[look]
    pages = []
    for picture in page_pictures(pdf, dpi):
        picture = picture.rotate(rng.uniform(-lean, lean), Image.Resampling.BICUBIC, fillcolor=255)
        picture = picture.filter(ImageFilter.GaussianBlur(blur))
        grey = dark + np.asarray(picture, dtype=np.float32) / 255 * (light - dark)
        grey += np.random.default_rng(rng.randrange(2**32)).normal(0, noise, grey.shape) if noise else 0
        out = io.BytesIO()
        Image.fromarray(np.clip(grey, 0, 255).astype(np.uint8)).save(out, "JPEG", quality=quality, dpi=(dpi, dpi))
        pages.append(Image.open(io.BytesIO(out.getvalue())))
    result = io.BytesIO()
    pages[0].save(result, "PDF", save_all=True, append_images=pages[1:], resolution=dpi, quality=quality)
    return result.getvalue()


# --- how well the app reads such scans -----------------------------------------
TIMES = "/System/Library/Fonts/Supplemental/Times New Roman.ttf"  # what most exams are set in


def read_one(task: tuple[int, bool, str]) -> tuple[Counter, list[str]]:
    seed, unseen, look = task
    import app.converters.pdf_adapter as pdf_adapter
    from app.converters.layout_reader import read_exam
    from evaluate import NOWHERE, plain, words
    from exams import make_exam
    from files import to_pdf
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    pdf_adapter.store_media_asset = lambda *a, **k: SimpleNamespace(id="x")  # type: ignore[assignment]
    pdfmetrics.registerFont(TTFont("Times", TIMES))
    exam = make_exam(seed, unseen=unseen)
    scan = to_scan(to_pdf(exam, "Times"), seed, look)
    start = time.perf_counter()
    elements, info = pdf_adapter.extract_pdf_elements(scan, db=None, assets_dir=NOWHERE)  # type: ignore[arg-type]
    drafts = read_exam(elements)
    tally: Counter = Counter(seconds=time.perf_counter() - start, pages=info["page_count"])
    tally["unread_pages"] = len(info["low_text_pages"])
    notes = []
    whole = [plain(words(d.blocks) + "".join(words(o.blocks) for o in d.options)) for d in drafts]
    free = set(range(len(drafts)))
    seen = "".join(whole)
    for secret in map(plain, exam.secrets):
        # Read with a few wrong letters it is still given away.
        same = difflib.SequenceMatcher(None, secret, seen, False).find_longest_match()
        tally["secrets"] += 1
        tally["leaks"] += same.size >= 0.6 * len(secret)
    pictured = lambda blocks: any(b["type"] == "image" for b in blocks)  # noqa: E731
    for truth in exam.truths:
        tally["questions"] += 1
        want = plain(truth.stem + "".join(truth.options))
        best = max(free, key=lambda i: difflib.SequenceMatcher(None, want, whole[i], False).ratio(), default=None)
        if best is None:
            continue
        d = drafts[best]
        parts = [(truth.stem, d.blocks), *zip(truth.options, (o.blocks for o in d.options), strict=False)]
        same_count = len(d.options) == (len(truth.options) if truth.kind == "single" else 0)
        alike = [
            pictured(blocks) or difflib.SequenceMatcher(None, plain(a), words(blocks), False).ratio() > 0.8
            for a, blocks in parts
        ]
        if not (same_count and all(alike)):
            notes.append(f"{seed} {truth.stem[:70]!r} -> {words(d.blocks)[:70]!r} {[words(o.blocks)[:20] for o in d.options]}")
            continue
        free.discard(best)
        tally["split"] += 1
        tally["flagged"] += "SCANNED_PAGE" in d.warnings
        for a, blocks in parts:
            tally["parts"] += 1
            tally["pictures"] += pictured(blocks)
            tally["exact"] += not pictured(blocks) and plain(a) == words(blocks)
        if truth.kind == "single":
            chosen = [i for i, o in enumerate(d.options) if o.option_id in d.correct_option_ids]
            tally["keys"] += truth.answer is not None
            tally["key_right"] += truth.answer is not None and chosen == [truth.answer]
            tally["key_wrong"] += bool(chosen) and chosen != [truth.answer]
    return tally, notes


def main() -> None:
    ap = argparse.ArgumentParser(description="Read made-up scanned exams the way the app does.")
    ap.add_argument("--count", type=int, default=12)
    ap.add_argument("--look", nargs="*", default=["office", "poor"], choices=list(LOOKS))
    ap.add_argument("--worst", action="store_true")
    args = ap.parse_args()
    print(f"{'':20}{'tách đúng':>11}{'đúng từng chữ':>15}{'để ảnh':>8}{'đáp án đúng':>13}{'đáp án sai':>12}{'lộ lời giải':>13}{'có cảnh báo':>13}{'giây/trang':>12}")
    with Pool(4) as pool:
        for look in args.look:
            for unseen in (False, True):
                tally: Counter = Counter()
                notes = []
                for own, bad in pool.imap(read_one, [(910_000 + i, unseen, look) for i in range(args.count)]):
                    tally.update(own)
                    notes += bad
                pct = lambda a, b: f"{100 * tally[a] / max(1, tally[b]):.1f}%"  # noqa: B023, E731
                name = f"{look} {'kiểu lạ' if unseen else 'kiểu quen'}"
                print(f"{name:20}{pct('split', 'questions'):>11}{pct('exact', 'parts'):>15}{pct('pictures', 'parts'):>8}"
                      f"{pct('key_right', 'keys'):>13}{tally['key_wrong']:>12}{str(tally['leaks']) + '/' + str(tally['secrets']):>13}{pct('flagged', 'split'):>13}{tally['seconds'] / tally['pages']:>12.2f}"
                      f"   ({tally['questions']} câu, {tally['unread_pages']} trang không đọc được)")  # fmt: skip
                if args.worst:
                    print(*notes[:25], sep="\n")


if __name__ == "__main__":
    main()
