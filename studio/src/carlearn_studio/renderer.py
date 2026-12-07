"""Render validated declarative visuals locally; never execute model content."""

from __future__ import annotations

import io
import logging
import math
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from carlearn_studio.models import VisualDraft

NIGHT = "#06080E"
BLUE = "#27BBED"
WHITE = "#FFFFFF"
PANEL = "#1A1B24"
_LOG = logging.getLogger(__name__)
_Font = ImageFont.FreeTypeFont | ImageFont.ImageFont


def _font(size: int, *, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    name = "atkinson_hyperlegible_bold.ttf" if bold else "atkinson_hyperlegible_regular.ttf"
    candidates: list[Path] = []
    configured = os.environ.get("CARLEARN_STUDIO_FONT_DIR")
    if configured:
        candidates.append(Path(configured) / name)
    root = Path(__file__).resolve().parents[3]
    candidates.append(root / "core" / "designsystem" / "src" / "main" / "res" / "font" / name)
    for candidate in candidates:
        if candidate.is_file():
            return ImageFont.truetype(str(candidate), size)
    _LOG.warning("Atkinson Hyperlegible not found; using Pillow's default font")
    return ImageFont.load_default(size=size)


def _lines(draw: ImageDraw.ImageDraw, text: str, font: _Font, width: int) -> tuple[list[str], bool]:
    """Greedy word wrap measured with the drawing font; returns lines and whether a word was split."""
    lines: list[str] = []
    line = ""
    split = False
    for word in text.split():
        chunks: list[str] = []
        chunk = ""
        for char in word:
            if chunk and draw.textlength(chunk + char, font=font) > width:
                chunks.append(chunk)
                chunk = ""
                split = True
            chunk += char
        chunks.append(chunk)
        for part in chunks:
            candidate = f"{line} {part}".strip()
            if line and draw.textlength(candidate, font=font) > width:
                lines.append(line)
                line = part
            else:
                line = candidate
    if line:
        lines.append(line)
    return lines, split


def _layout(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    text: str,
    size: int,
    *,
    bold: bool = False,
    min_size: int | None = None,
    padding: int = 20,
) -> tuple[_Font, list[tuple[float, float, str]]]:
    """Fit text inside ``box``: shrink stepwise to ``min_size``, then truncate with an ellipsis."""
    x0, y0, x1, y1 = box
    width = max(1, x1 - x0 - 2 * padding)
    height = max(1, y1 - y0 - 2 * min(padding, 8))
    floor = min(size, min_size if min_size is not None else size)
    chosen: tuple[_Font, list[str], int] | None = None
    fallback: tuple[_Font, list[str], int] | None = None
    for current in range(size, floor - 1, -2):
        font = _font(current, bold=bold)
        lines, split = _lines(draw, text, font, width)
        step = round(current * 1.2)
        if len(lines) * step <= height:
            if not split:
                chosen = (font, lines, step)
                break
            fallback = fallback or (font, lines, step)
    if chosen is None:
        chosen = fallback
    if chosen is None:
        font = _font(floor, bold=bold)
        lines, _ = _lines(draw, text, font, width)
        step = round(floor * 1.2)
        max_lines = max(1, height // step)
        _LOG.warning("Visual text exceeds its panel; truncating display")
        lines = lines[:max_lines]
        last = lines[-1]
        while last and draw.textlength(last + "…", font=font) > width:
            last = last[:-1]
        lines[-1] = last.rstrip() + "…"
        chosen = (font, lines, step)
    font, lines, step = chosen
    y = (y0 + y1 - len(lines) * step) / 2
    placed: list[tuple[float, float, str]] = []
    for line in lines:
        placed.append(((x0 + x1 - draw.textlength(line, font=font)) / 2, y, line))
        y += step
    return font, placed


def _text(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    text: str,
    size: int,
    *,
    color: str = WHITE,
    bold: bool = False,
    min_size: int | None = None,
) -> None:
    font, placed = _layout(draw, box, text, size, bold=bold, min_size=min_size)
    for x, y, line in placed:
        draw.text((x, y), line, font=font, fill=color)


def _png(image: Image.Image) -> bytes:
    output = io.BytesIO()
    image.save(output, format="PNG", optimize=True)
    return output.getvalue()


def driving_text(text: str) -> str:
    words = text.split()
    if len(words) > 6:
        _LOG.warning("Driving visual exceeds six words; truncating to six")
    return " ".join(words[:6])


def render_drive(visual: VisualDraft) -> bytes:
    visual = VisualDraft.model_validate(visual.model_dump())
    image = Image.new("RGB", (512, 512), NIGHT)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 512, 12), fill=BLUE)
    draw.rounded_rectangle((40, 64, 152, 76), radius=6, fill=WHITE if visual.kind == "takeaway" else BLUE)
    _text(draw, (24, 100, 488, 480), driving_text(visual.drivingText), 56, bold=True, min_size=40)
    return _png(image)


def render_cover(title: str, exam_code: str | None = None) -> bytes:
    """Course cover shown in the car before the first cue: brand label, exam code and a short title."""
    image = Image.new("RGB", (512, 512), NIGHT)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 512, 12), fill=BLUE)
    _text(draw, (24, 48, 488, 112), "CarLearn", 40, color=BLUE, bold=True)
    top = 132
    if exam_code:
        _text(draw, (24, 124, 488, 196), exam_code, 52, color=WHITE, bold=True)
        draw.rectangle((24, 204, 120, 210), fill=BLUE)
        top = 228
    _text(draw, (24, top, 488, 480), driving_text(title), 56 if top == 132 else 48, bold=True, min_size=36)
    return _png(image)


def render_phone(visual: VisualDraft) -> bytes:
    visual = VisualDraft.model_validate(visual.model_dump())
    image = Image.new("RGB", (1600, 1000), NIGHT)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 1600, 14), fill=BLUE)
    _text(draw, (64, 48, 1536, 210), visual.title, 58, bold=True, min_size=36)
    _text(draw, (64, 850, 1536, 972), visual.caption, 32, min_size=24)
    if visual.kind == "diagram":
        count = len(visual.nodes)
        columns = min(3, count)
        rows = math.ceil(count / columns)
        positions: dict[str, tuple[int, int, int, int]] = {}
        for index, node in enumerate(visual.nodes):
            x = 80 + (index % columns) * (1440 // columns)
            y = 250 + (index // columns) * (560 // rows)
            positions[node.id] = (x, y, x + 1440 // columns - 48, y + 560 // rows - 60)
        for edge in visual.edges:
            source, target = positions[edge.source], positions[edge.target]
            start = ((source[0] + source[2]) // 2, (source[1] + source[3]) // 2)
            end = ((target[0] + target[2]) // 2, (target[1] + target[3]) // 2)
            dx, dy = end[0] - start[0], end[1] - start[1]
            angle = math.atan2(dy, dx)
            boundary = min(
                (target[2] - target[0]) / (2 * abs(dx)) if dx else math.inf,
                (target[3] - target[1]) / (2 * abs(dy)) if dy else math.inf,
            )
            tip = (
                end[0] - boundary * dx - 8 * math.cos(angle),
                end[1] - boundary * dy - 8 * math.sin(angle),
            )
            draw.line((*start, *tip), fill=WHITE, width=8)
            draw.polygon(
                [
                    tip,
                    (tip[0] - 28 * math.cos(angle - 0.5), tip[1] - 28 * math.sin(angle - 0.5)),
                    (tip[0] - 28 * math.cos(angle + 0.5), tip[1] - 28 * math.sin(angle + 0.5)),
                ],
                fill=WHITE,
            )
        for node in visual.nodes:
            box = positions[node.id]
            draw.rounded_rectangle(box, radius=24, fill=PANEL, outline=BLUE, width=4)
            _text(draw, box, node.label, 42, bold=True, min_size=26)
    elif visual.kind == "termCard":
        height = 580 // len(visual.terms)
        for index, term in enumerate(visual.terms):
            y = 240 + index * height
            draw.rounded_rectangle((80, y, 1520, y + height - 20), radius=24, fill=PANEL)
            _text(draw, (100, y, 1500, y + 76), term.term, 42, color=BLUE, bold=True, min_size=28)
            _text(draw, (100, y + 76, 1500, y + height - 20), term.definition, 34, min_size=24)
    elif visual.kind == "comparison":
        values = [visual.columns, *visual.rows]
        height = 580 // len(values)
        width = 1440 // len(visual.columns)
        for row_index, row in enumerate(values):
            for column_index, cell in enumerate(row):
                x, y = 80 + column_index * width, 240 + row_index * height
                box = (x, y, x + width - 12, y + height - 12)
                draw.rounded_rectangle(box, radius=16, fill=BLUE if row_index == 0 else PANEL)
                _text(draw, box, cell, 32, color=NIGHT if row_index == 0 else WHITE, bold=row_index == 0, min_size=22)
    else:
        draw.rounded_rectangle((80, 260, 1520, 800), radius=32, fill=PANEL, outline=BLUE, width=6)
        _text(draw, (100, 300, 1500, 740), visual.caption, 60, bold=True, min_size=32)
    return _png(image)
