"""LaTeX that a teacher typed between $...$, \\(...\\), $$...$$ or \\[...\\] becomes a formula."""

from __future__ import annotations

import re
from typing import Any

_TEX_RE = re.compile(
    r"\$\$(?P<own>[^$]+)\$\$|\\\[(?P<own2>.+?)\\\]|\\\((?P<inline>.+?)\\\)|(?<!\\)\$(?P<dollar>[^$\n]+)(?<!\\)\$",
    re.DOTALL,
)
# "$5 and $10" is money: between dollar signs it takes a sign of LaTeX, or a formula starting with a letter.
_LOOKS_LIKE_TEX_RE = re.compile(r"\\[A-Za-z]|^[^\s].*[\^_].*[^\s]$|^[A-Za-z]$|^[A-Za-z][^\s]*=.*[^\s]$", re.DOTALL)


def split_typed_tex(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for block in blocks:
        if block.get("type") != "text":
            out.append(block)
            continue
        text = str(block.get("text", ""))
        pos = 0
        for m in _TEX_RE.finditer(text):
            if m["dollar"] and not _LOOKS_LIKE_TEX_RE.search(m["dollar"]):
                continue
            if m.start() > pos:
                out.append({**block, "text": text[pos : m.start()]})
            own = m["own"] or m["own2"]
            latex = (own or m["inline"] or m["dollar"]).strip()
            out.append({"type": "math", "latex": latex, "display" if own else "tight": True})
            pos = m.end()
        if pos < len(text) or not pos:
            out.append({**block, "text": text[pos:]})
    return out
