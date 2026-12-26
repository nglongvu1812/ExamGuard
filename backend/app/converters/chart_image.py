"""Draw a Word chart as a picture from its stored numbers. Anything unusual is refused, not approximated."""

from __future__ import annotations

import io
import math
from dataclasses import dataclass

from app.services.export_service import load_offline_pil_font
from lxml import etree
from PIL import Image, ImageDraw

_C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_PARSER = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)

# Letters are large because a phone shows the picture at about a third of this width.
WIDTH, HEIGHT = 1000, 780
LEFT, RIGHT, TOP, BOTTOM = 130, 30, 110, 210
MAX_POINTS, MAX_SERIES = 500, 8
INK, GRID = "#0F172A", "#CBD5E1"
# Okabe-Ito: told apart by colour-blind students and in black-and-white print.
COLOURS = ["#0072B2", "#E69F00", "#009E73", "#CC79A7", "#56B4E9", "#D55E00", "#F0E442", "#7F7F7F"]


class _Unsupported(Exception):
    pass


@dataclass
class _Series:
    name: str
    labels: list[str]
    x: list[float]
    y: list[float | None]
    joined: bool
    shows_value: bool
    shows_percent: bool


def _val(node: etree._Element, path: str, default: str) -> str:
    found = node.find(path)
    return default if found is None else str(found.get("val", "1"))


def _cached(node: etree._Element | None) -> dict[int, str]:
    if node is None:
        return {}
    # Two-level category labels cannot be shown on one line.
    if node.find(f".//{_C}lvl") is not None:
        raise _Unsupported
    return {int(pt.get("idx", "0")): (pt.findtext(f"{_C}v") or "") for pt in node.iter(f"{_C}pt")}


def _number(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise _Unsupported
    return value


def _read_series(ser: etree._Element, *, scatter: bool) -> _Series:
    values = _cached(ser.find(f"{_C}yVal" if scatter else f"{_C}val"))
    keys = _cached(ser.find(f"{_C}xVal" if scatter else f"{_C}cat"))
    count = max([*values, *keys], default=-1) + 1
    if not values or count > MAX_POINTS:
        raise _Unsupported
    name = _cached(ser.find(f"{_C}tx"))
    return _Series(
        name=name.get(0, ""),
        labels=[keys.get(i, str(i + 1)) for i in range(count)],
        x=[_number(keys[i]) if scatter and i in keys else i + 1.0 for i in range(count)],
        y=[_number(values[i]) if i in values else None for i in range(count)],
        joined=ser.find(f"{_C}spPr/{_A}ln/{_A}noFill") is None,
        shows_value=_val(ser, f"{_C}dLbls/{_C}showVal", "0") == "1",
        shows_percent=_val(ser, f"{_C}dLbls/{_C}showPercent", "0") == "1",
    )


def _text_of(node: etree._Element | None) -> str:
    return "" if node is None else "".join(t.text or "" for t in node.iter(f"{_A}t")).strip()


def _format(value: float) -> str:
    text = f"{value:.4f}".rstrip("0").rstrip(".").replace(".", ",")
    return "0" if text in {"", "-0"} else text


def _ticks(low: float, high: float) -> list[float]:
    if low == high:
        low, high = min(low, 0.0), max(high, 0.0) or 1.0
    rough = (high - low) / 6
    size = 10.0 ** math.floor(math.log10(rough))
    step = next(size * m for m in (1, 2, 2.5, 5, 10) if size * m >= rough)
    first, last = math.floor(low / step + 1e-9), math.ceil(high / step - 1e-9)
    return [i * step for i in range(first, last + 1)]


class _Canvas:
    def __init__(self) -> None:
        self.image = Image.new("RGB", (WIDTH, HEIGHT), "white")
        self.draw = ImageDraw.Draw(self.image)
        self.font = load_offline_pil_font(30)
        self.bold = load_offline_pil_font(34, bold=True)

    def text(self, x: float, y: float, text: str, anchor: str = "mm", *, bold: bool = False) -> None:
        self.draw.text((x, y), text, fill=INK, font=self.bold if bold else self.font, anchor=anchor)

    def width(self, text: str) -> float:
        return float(self.draw.textlength(text, font=self.font))

    def label_below(self, x: float, y: float, text: str, room: float) -> None:
        """A label on up to three lines, each narrower than ``room``."""
        lines = [""]
        for word in text.split():
            longer = f"{lines[-1]} {word}".strip()
            if self.width(longer) <= room:
                lines[-1] = longer
            else:
                lines.append(word)
        if len(lines) > 3 or max(self.width(line) for line in lines) > room:
            raise _Unsupported
        self.draw.multiline_text((x, y), "\n".join(lines), fill=INK, font=self.font, anchor="ma", align="center")

    def legend(self, names: list[str]) -> None:
        total = sum(self.width(n) + 70 for n in names)
        if total > WIDTH:
            raise _Unsupported
        x = (WIDTH - total) / 2
        for i, name in enumerate(names):
            self.draw.rectangle((x, HEIGHT - 42, x + 28, HEIGHT - 14), fill=COLOURS[i], outline=INK)
            self.text(x + 36, HEIGHT - 28, name, "lm")
            x += self.width(name) + 70


def _pie(c: _Canvas, series: _Series) -> None:
    values = [v or 0.0 for v in series.y]
    total = sum(values)
    if total <= 0 or min(values) < 0 or len(values) > MAX_SERIES:
        raise _Unsupported
    cx, cy, radius = WIDTH / 2, (TOP + HEIGHT - 70) / 2, (HEIGHT - TOP - 150) / 2
    angle = -90.0
    for i, value in enumerate(values):
        sweep = 360 * value / total
        if value:
            box = (cx - radius, cy - radius, cx + radius, cy + radius)
            c.draw.pieslice(box, angle, angle + sweep, fill=COLOURS[i], outline="white", width=3)
        middle = math.radians(angle + sweep / 2)
        label = _format(value) if series.shows_value else f"{_format(round(100 * value / total, 1))}%"
        if value and (series.shows_value or series.shows_percent):
            c.text(cx + radius * 1.18 * math.cos(middle), cy + radius * 1.1 * math.sin(middle), label)
        angle += sweep
    c.legend(series.labels)


def _axes(c: _Canvas, plot: etree._Element, all_series: list[_Series], kind: str, stack: str) -> None:
    count = max(len(s.y) for s in all_series)
    totals = [sum(s.y[i] or 0 for s in all_series if i < len(s.y)) for i in range(count)]
    values = [v for s in all_series for v in s.y if v is not None]
    if stack != "none":
        if min(values) < 0 or (stack == "percent" and min(totals) <= 0):
            raise _Unsupported
        values = [100.0] if stack == "percent" else totals
    # Columns are compared by length, so their axis has to start at zero.
    low, high = (min(values), max(values)) if kind == "scatter" else (min(0.0, *values), max(0.0, *values))
    scale = plot.find(f"{_C}valAx/{_C}scaling")
    if kind == "line" and scale is not None:
        low = _number(_val(scale, f"{_C}min", str(low)))
    y_ticks = _ticks(low, high)
    x_ticks = _ticks(min(x for s in all_series for x in s.x), max(x for s in all_series for x in s.x))
    right, bottom = WIDTH - RIGHT, HEIGHT - BOTTOM
    slot = (right - LEFT) / count

    def at_y(v: float) -> float:
        return bottom - (v - y_ticks[0]) / (y_ticks[-1] - y_ticks[0]) * (bottom - TOP)

    def at_x(s: _Series, i: int) -> float:
        if kind == "scatter":
            return LEFT + (s.x[i] - x_ticks[0]) / (x_ticks[-1] - x_ticks[0]) * (right - LEFT)
        return LEFT + slot * (i + 0.5)

    for tick in y_ticks:
        c.draw.line((LEFT, at_y(tick), right, at_y(tick)), fill=GRID)
        c.text(LEFT - 10, at_y(tick), _format(tick) + ("%" if stack == "percent" else ""), "rm")
    if kind == "scatter":
        for tick in x_ticks:
            x = LEFT + (tick - x_ticks[0]) / (x_ticks[-1] - x_ticks[0]) * (right - LEFT)
            c.draw.line((x, TOP, x, bottom), fill=GRID)
            c.text(x, bottom + 24, _format(tick))
        if x_ticks[0] <= 0 <= x_ticks[-1]:
            x = LEFT - x_ticks[0] / (x_ticks[-1] - x_ticks[0]) * (right - LEFT)
            c.draw.line((x, TOP, x, bottom), fill=INK, width=2)
    else:
        labels = max(all_series, key=lambda s: len(s.labels)).labels
        for i, label in enumerate(labels):
            c.label_below(LEFT + slot * (i + 0.5), bottom + 8, label, slot - 8)
        c.draw.line((LEFT, TOP, LEFT, bottom), fill=INK, width=2)
    base = at_y(min(max(0.0, y_ticks[0]), y_ticks[-1]))
    c.draw.line((LEFT, base, right, base), fill=INK, width=2)

    heights = [0.0] * count
    group = slot * 0.7 / (1 if stack != "none" else len(all_series))
    for n, s in enumerate(all_series):
        path: list[tuple[float, float]] = []
        for i, value in enumerate(s.y):
            if value is None:
                if kind != "bar":
                    raise _Unsupported
                continue
            shown = 100 * value / totals[i] if stack == "percent" else value
            if kind == "bar":
                x0 = LEFT + slot * i + slot * 0.15 + (0 if stack != "none" else n * group)
                ends = sorted((at_y(heights[i]), at_y(heights[i] + shown)))
                c.draw.rectangle((x0, ends[0], x0 + group, ends[1]), fill=COLOURS[n], outline=INK)
                spot = (x0 + group / 2, (ends[0] + ends[1]) / 2 if stack != "none" else ends[0] - 20)
                if stack != "none":
                    heights[i] += shown
            else:
                path.append((at_x(s, i), at_y(shown)))
                spot = (path[-1][0], path[-1][1] - 26)
            if s.shows_value:
                if c.width(_format(value)) > (group if kind == "bar" else slot) + 10:
                    raise _Unsupported  # the numbers would run into each other
                c.text(*spot, _format(value))
        if path and s.joined:
            c.draw.line(path, fill=COLOURS[n], width=4, joint="curve")
        if path and (kind == "line" or not s.joined):
            for x, y in path:
                c.draw.ellipse((x - 6, y - 6, x + 6, y + 6), fill=COLOURS[n], outline=INK)

    if len(all_series) > 1:
        c.legend([s.name or f"Dãy {i + 1}" for i, s in enumerate(all_series)])
    axes = plot.findall(f"{_C}valAx")
    y_title = _text_of(axes[-1].find(f"{_C}title")) if axes else ""
    x_axis = axes[0] if kind == "scatter" and axes else plot.find(f"{_C}catAx")
    x_title = _text_of(x_axis.find(f"{_C}title")) if x_axis is not None else ""
    c.text(12, TOP - 36, y_title, "lm")
    c.text((LEFT + right) / 2, HEIGHT - 72, x_title)


def render_chart_png(chart_xml: bytes) -> bytes | None:
    """PNG of a column, line, pie or scatter chart; None when it cannot be redrawn faithfully."""
    try:
        chart = etree.fromstring(chart_xml, parser=_PARSER).find(f"{_C}chart")
        plot = None if chart is None else chart.find(f"{_C}plotArea")
        if chart is None or plot is None:
            return None
        groups = [el for el in plot if isinstance(el.tag, str) and el.tag.endswith("Chart")]
        if len(groups) != 1:  # two kinds of chart on two axes
            return None
        group = groups[0]
        kinds = {"barChart": "bar", "lineChart": "line", "pieChart": "pie", "scatterChart": "scatter"}
        kind = kinds.get(group.tag.removeprefix(_C))
        if kind is None or _val(group, f"{_C}barDir", "col") != "col":
            return None
        all_series = [_read_series(ser, scatter=kind == "scatter") for ser in group.findall(f"{_C}ser")]
        if not all_series or len(all_series) > MAX_SERIES:
            return None
        grouping = _val(group, f"{_C}grouping", "standard")
        stack = {"stacked": "sum", "percentStacked": "percent"}.get(grouping, "none")
        if kind == "line" and stack != "none":
            return None

        canvas = _Canvas()
        title = _text_of(chart.find(f"{_C}title"))
        if canvas.draw.textlength(title, font=canvas.bold) > WIDTH - 20:
            return None
        canvas.text(WIDTH / 2, 30, title, bold=True)
        if kind == "pie":
            _pie(canvas, all_series[0])
        else:
            _axes(canvas, plot, all_series, kind, stack)
        out = io.BytesIO()
        canvas.image.save(out, "PNG", optimize=True)
        return out.getvalue()
    except (_Unsupported, etree.XMLSyntaxError, ValueError, OverflowError):
        return None
