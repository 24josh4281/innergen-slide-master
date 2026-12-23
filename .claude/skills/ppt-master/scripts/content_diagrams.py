#!/usr/bin/env python3
"""
PPT Master - INNerGEN content diagrams with alternatives (v33)

One body content can be drawn several ways: a five-step method is a chevron,
a numbered vertical list or a timeline; six parallel issues are cards, a table
or a hub. This tool takes the content of one page as JSON (items with labels,
descriptions and optional order, period, group, value, scores or two-sided
comparison), infers the relation, ranks the diagram forms that fit it and
draws two or three of them as editable family slides, so the author or the
reviewer can pick. `plan` picks which pages of a deck deserve alternatives.

Every shape is a <rect>/<polygon>/<line>, every label a <text>, inside the
family content chrome (03a_content; 오리지널 04x_content_<frame>) (title, governing, source, footer filled from the
data), so the exported PPTX stays editable. Rules: docs/styles/innergen/
content-principles-v32.md §6 (relation → diagram) and content-diagrams-v33.md.

Usage:
    python3 scripts/content_diagrams.py forms
    python3 scripts/content_diagrams.py example <relation>
    python3 scripts/content_diagrams.py recommend <content.json>
    python3 scripts/content_diagrams.py build <content.json> --family <family> -o <dir> [--count 3] [--forms a,b,c]
    python3 scripts/content_diagrams.py pick <dir> <n|form> -o <project>/svg_output/NN_name.svg
    python3 scripts/content_diagrams.py plan <project> [--outline plan.md] [--max 6]
    python3 scripts/content_diagrams.py extract <slide.svg>        # draft content JSON from a drawn page

Dependencies:
    None (standard library only)
"""

from __future__ import annotations

import argparse
import html
import json
import math
import re
import shutil
import sys
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Callable, Optional, Sequence

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from console_encoding import configure_utf8_stdio  # noqa: E402
from report_diagrams import (FAMILIES, content_template, find_template, prepare_body, SVG_NS, Canvas, DiagramError, _copy_chrome_images,  # noqa: E402
                             _fill_placeholder, _flatten_structure, apply_governing_emphasis, detect_mode, text_width, wrap)

RELATIONS = ("sequence", "parallel", "hierarchy", "comparison", "matrix", "quantity", "cause")
RELATION_KO = {"sequence": "순서·절차", "parallel": "병렬·구성", "hierarchy": "위계·분해", "comparison": "비교·대비",
               "matrix": "2축 분류", "quantity": "규모·수치", "cause": "원인·영향"}
ORDINAL = re.compile(r"^\s*(?:\d{1,2}[.)]|[①-⑩]|STEP\s*\d|Step\s*\d|Phase\s*\d|\d단계)")
CAUSE_WORDS = re.compile(r"원인|요인|영향|때문|으로 인해|이어져|이어지|초래|야기|→|동인|driver", re.I)


# ---------------------------------------------------------------------------
# Fitting helpers
# ---------------------------------------------------------------------------

class Fit:
    """Collects truncation so a variant that clips text ranks below one that fits."""

    def __init__(self) -> None:
        self.clipped: list[str] = []
        self.notes: list[str] = []
        self.thin: list[str] = []          # boxes or rows whose content cannot fill them (CB05·CB08·CB09)
        self.form = "table"

    def lines(self, text: str, size: float, width: float, max_lines: int, bold: bool = False) -> list[str]:
        """Wrap with balanced line lengths; a newline in the text is an author-chosen break."""
        out: list[str] = []
        for part in str(text or "").split("\n"):
            out += _balanced(part, size, width, bold, max_lines)
        if len(out) > max_lines:
            out = out[:max_lines]
            out[-1] = out[-1].rstrip(" ,") + "…"
        if out and out[-1].endswith("…") and not str(text).endswith("…"):
            self.clipped.append(str(text)[:24])
        return out or [""]


def _balanced(text: str, size: float, width: float, bold: bool, max_lines: int) -> list[str]:
    """Narrowest width that keeps the greedy line count, so no line is left with one short word."""
    out = wrap(text, size, width, bold=bold, max_lines=max_lines)
    if len(out) < 2 or out[-1].endswith("…"):
        return out
    lo, hi = width * 0.5, width
    for _ in range(12):
        mid = (lo + hi) / 2
        trial = wrap(text, size, mid, bold=bold, max_lines=99)
        if len(trial) == len(out) and max(text_width(t, size, bold) for t in trial) <= mid + 0.5:
            hi = mid
        else:
            lo = mid
    return wrap(text, size, hi, bold=bold, max_lines=max_lines)


def _fs(cv: Canvas) -> tuple[float, float, float]:
    small, body, head = cv.fam["ladder"]
    return small, body, head


# Layout constants shared by every form. The fill floors sit a little above the QA
# thresholds (CB08: box 0.60, native-table row 0.50) so grid rounding cannot undercut them.
PT = 4 / 3                         # px per pt
BOX_FILL = 0.64
ROW_FILL = 0.52
FILL_GOAL = 0.75
PITCH_MIN, PITCH_MAX = 1.32, 1.8   # line pitch as a multiple of the font size
CELL_PAD = 3.78                    # 0.1cm inset on every side (CB20)
TABLE_INSET = 7.0                  # horizontal room kept free when wrapping table text


def _snap(px: float) -> float:
    """Round a px length to the 0.5pt grid (CB18)."""
    return round(px / PT * 2) / 2 * PT


def _paras(text: Any) -> list[str]:
    """Paragraphs of a value: list items, or the newline-separated parts of a string."""
    parts = list(text) if isinstance(text, (list, tuple)) else str(text or "").split("\n")
    return [p for p in (" ".join(str(s).split()) for s in parts) if p]


def _wrap_words(text: str, size: float, width: float, bold: bool = False) -> list[str]:
    """Greedy wrap on spaces only: never splits a word and never truncates.

    Native-table fallback text must rebuild the metadata text exactly, so the
    ellipsis and mid-word breaks of ``wrap`` are not acceptable there.
    """
    lines: list[str] = []
    cur = ""
    for word in text.split():
        trial = f"{cur} {word}" if cur else word
        if cur and text_width(trial, size, bold) > width:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines or [""]


def _wrapped(text: Any, size: float, width: float, bold: bool = False) -> list[list[str]]:
    return [_wrap_words(p, size, max(width, size * 2), bold) for p in _paras(text)]


def _count(text: Any, size: float, width: float, bold: bool = False) -> int:
    return sum(len(p) for p in _wrapped(text, size, width, bold))


def _deck_count(text: Any, size: float, width: float) -> int:
    """Line count as the exported-deck check measures it (``pptx_fill_check._para``, CB09).

    That check divides each paragraph's glyph width by the cell width with narrower glyphs than
    ``text_width``, so it sees fewer lines than the word wrap here. Fill is judged on this lower
    count and overflow on the higher one. Kept in step with ``pptx_fill_check._char_em`` by hand:
    this module stays standard-library only.
    """
    def em(ch: str) -> float:
        if unicodedata.east_asian_width(ch) in "WF":
            return 0.93
        if ch == " ":
            return 0.25
        if ch.isdigit():
            return 0.56
        return 0.62 if ch.isupper() else 0.5

    room = max(1, int(width / PT))
    return sum(max(1, -(-int(sum(em(c) for c in p) * size / PT) // room)) for p in _paras(text)) or 1


def _lines(fit: Fit, text: Any, size: float, width: float, max_lines: int, bold: bool = False) -> list[str]:
    """Wrapped lines of all paragraphs, cut to ``max_lines`` (recorded as clipped)."""
    out = [ln for para in _wrapped(text, size, width, bold) for ln in para]
    if len(out) > max_lines:
        out = out[:max_lines]
        out[-1] = out[-1].rstrip(" ,") + "…"
        fit.clipped.append(" ".join(_paras(text))[:24])
    return out or [""]


BULLET = "•"
PARA_PITCH = (1.32, 1.6)           # line pitch inside a paragraph, × font size
PARA_GAP = (0.3, 1.0)              # extra space between paragraphs, × font size
THIN_FILL = 0.60                   # a body that cannot reach this share of its box needs more content
BOX_BLANK = 0.30                   # titled boxes: more blank room than this share of the box is thin content


def _even(text: str, size: float, width: float, bold: bool = False) -> list[str]:
    """Word wrap that fills each line and never leaves one short word alone on the last line.

    User rule (2026-12-10): the upper lines run to the box width; when the last line would hold a
    single word, or under 30% of the width, one word of the line above comes down with it. The
    breaks stay inside one paragraph, so a list item never runs into the next one.
    """
    out = _wrap_words(text, size, width, bold)
    # A one-syllable word (세, 두, 각, 및 …) belongs to the word after it: it does not end a line.
    for i in range(len(out) - 1):
        words = out[i].split()
        if len(words) >= 2 and len(words[-1]) == 1 and text_width(f"{words[-1]} {out[i + 1]}", size, bold) <= width:
            out[i], out[i + 1] = " ".join(words[:-1]), f"{words[-1]} {out[i + 1]}"
    for _ in range(2):
        if len(out) < 2:
            break
        above = out[-2].split()
        dangling = len(out[-1].split()) == 1 or text_width(out[-1], size, bold) < 0.3 * width
        moved = f"{above[-1]} {out[-1]}"
        if not dangling or len(above) < 3 or text_width(moved, size, bold) > width:
            break
        out[-2], out[-1] = " ".join(above[:-1]), moved
    return out


def _body_paras(text: Any, size: float, width: float) -> tuple[list[list[str]], float]:
    """Paragraphs of a box body as wrapped lines, and the hanging indent (0 without bullets).

    Two or more paragraphs are list items: each gets a bullet and its own lines.
    """
    paras = _paras(text)
    indent = _snap(size * 0.95) if len(paras) >= 2 else 0.0
    return [_even(p, size, max(width - indent, size * 2)) for p in paras], indent


def _body_height(paras: list[list[str]], size: float, pitch: float, gap: float) -> float:
    n = sum(len(p) for p in paras)
    return size + pitch * (n - 1) + gap * max(0, len(paras) - 1) if n else 0.0


def _body_spacing(paras: list[list[str]], size: float, area: float) -> tuple[float, float]:
    """Line pitch and paragraph gap that carry a body up to ``area`` (the height it should cover)."""
    grid = PT * 0.5
    low = _body_height(paras, size, size * PARA_PITCH[0], size * PARA_GAP[0])
    high = _body_height(paras, size, size * PARA_PITCH[1], size * PARA_GAP[1])
    t = 0.0 if high <= low else min(1.0, max(0.0, (area - low) / (high - low)))
    pitch = size * (PARA_PITCH[0] + t * (PARA_PITCH[1] - PARA_PITCH[0]))
    gap = size * (PARA_GAP[0] + t * (PARA_GAP[1] - PARA_GAP[0])) if len(paras) > 1 else 0.0
    pitch = max(math.ceil(size * 1.15 / grid) * grid, math.floor(pitch / grid) * grid)
    return pitch, math.floor(gap / grid) * grid


def _thin(fit: Fit, what: str, lines: int, size: float, box_h: float, blank: float) -> None:
    """Record a body that leaves its box mostly blank at the largest size and widest spacing."""
    need = max(1, math.ceil((blank - 0.2 * box_h) / (size * PARA_PITCH[1])))
    msg = (f"{what}: 내용 부족 — 가장 긴 상자가 {lines}줄이라 상자의 {blank / box_h:.0%}가 빔. "
           f"상자마다 {need}줄 이상(항목 추가 또는 근거·수치·조건 보강)이 더 필요함")
    if msg not in fit.thin:
        fit.thin.append(msg)


def _para_block(cv: Canvas, name: str, x: float, top: float, paras: list[list[str]], indent: float, size: float,
                pitch: float, gap: float, fill: str) -> None:
    """One text object of bulleted paragraphs: wrapped lines hang at the text indent.

    The exporter reads a line that opens with the bullet as a new paragraph and a hanging line
    as a soft break inside it, so each item stays one editable PowerPoint paragraph.
    """
    y = top + size * 0.86
    head = (f'<text id="{cv._id(name)}" x="{x:.1f}" y="{y:.1f}" font-family=\'{cv.fam["font"]}\' '
            f'font-size="{size:g}" font-weight="400" fill="{fill}" text-anchor="start" '
            f'data-pptx-line-pitch="{pitch:.2f}">')
    flat = [(pi, li, ln) for pi, para in enumerate(paras) for li, ln in enumerate(para)]
    if len(flat) == 1:
        cv.parts.append(head + html.escape(flat[0][2]) + "</text>")
        return
    spans = []
    for k, (pi, li, ln) in enumerate(flat):
        dy = 0.0 if k == 0 else pitch + (gap if li == 0 else 0.0)
        lead = f"{BULLET} " if indent and li == 0 else ""
        tx = x + (indent if indent and li else 0.0)
        spans.append(f'<tspan x="{tx:.1f}" dy="{dy:.2f}">{html.escape(lead + ln)}</tspan>')
    cv.parts.append(head + "".join(spans) + "</text>")


def _note(fit: Fit, message: str) -> None:
    if message not in fit.notes:
        fit.notes.append(message)


def _room(h: float, size: float, pad: float) -> int:
    """How many lines fit in a height at the tightest pitch."""
    return max(1, 1 + int((h - 2 * pad - size) / (size * PITCH_MIN)))


def _fit_size(cv: Canvas, fit: Fit, rows: list[tuple[float, list[tuple[Any, float, bool]]]], *,
              floor: float = BOX_FILL, pad: float = CELL_PAD, what: str = "", deck_slack: float = -1.0) -> float:
    """Pick the body size (body … body + 2pt, 0.5pt steps) that fills the boxes.

    ``rows`` holds one entry per row of sibling boxes: ``(height, [(text, width, bold), …])``.
    A row is judged by its fullest member, as CB08 does. The size starts at the family body
    size and grows only while the text is too thin for its box and still fits. ``deck_slack``
    (table cells) is the width PowerPoint adds to the wrap width; fill is then judged on the
    lines the exported-deck check counts (CB09), which are fewer than the word wrap here.
    """
    body = cv.fam["ladder"][1]
    best = _snap(body)
    filled = False
    for step in range(5):
        size = _snap(body + PT * 0.5 * step)
        need = [(h, max([_count(t, size, w, b) for t, w, b in cells] + [1])) for h, cells in rows]
        over = any(size * (1 + PITCH_MIN * (n - 1)) > h - 2 * pad for h, n in need)
        if step and over:
            break
        if over and what:
            _note(fit, f"{what}: 글이 넘침 — 내용을 줄이거나 항목 수를 조정해야 함")
        best = size
        if deck_slack >= 0:
            need = [(h, max([_deck_count(t, size, w + deck_slack) for t, w, _ in cells] + [1])) for h, cells in rows]
        judged = [(h, n) for h, n in need if n >= 2 or h > 5 * size]
        filled = all(n * PITCH_MAX * size >= floor * h for h, n in judged)
        if all(n * PITCH_MAX * size >= FILL_GOAL * h for h, n in judged):
            break
    if not filled and what:
        h, n = min(((h, n) for h, n in judged), key=lambda v: v[1] * PITCH_MAX * best / v[0])
        share = n * PITCH_MAX * best / h
        more = max(1, math.ceil((floor - share) * h / (PITCH_MAX * best)))
        msg = (f"{what}: 내용 부족 — 가장 긴 칸이 {n}줄이라 높이의 {share:.0%}만 채움. "
               f"칸마다 {more}줄 이상(항목 추가 또는 근거·수치·조건 보강)이 더 필요함")
        if msg not in fit.thin:
            fit.thin.append(msg)
    return best


def _pitch(n: int, size: float, h: float, pad: float = CELL_PAD) -> float:
    """Line pitch that spreads ``n`` lines over a height: towards 75% fill, at most 1.8 × size."""
    grid = PT * 0.5
    if n < 2:
        return _snap(size * PITCH_MIN)
    room = (h - 2 * pad - size * 1.1) / (n - 1)
    pitch = math.floor(min(FILL_GOAL * h / n, size * PITCH_MAX, room) / grid) * grid
    return max(pitch, math.ceil(size * 1.15 / grid) * grid)


def _block(cv: Canvas, name: str, x: float, y: float, h: float, lines: list[str], size: float,
           pitch: Optional[float] = None, **kw: Any) -> None:
    """One text object, vertically centred in ``y … y + h`` with an explicit line pitch."""
    pitch = pitch or _snap(size * PITCH_MIN)
    top = y + (h - (size + pitch * (len(lines) - 1))) / 2
    cv.text(name, x, top + size * 0.86, lines, size, leading=pitch / size, **kw)


def _label_rect(cv: Canvas, name: str, x: float, y: float, w: float, h: float, fill: str,
                stroke: Optional[str] = None, rx: float = 0.0) -> None:
    """A label or chart-area box: carries a short label, not body text, so CB08 skips it."""
    extra = f' stroke="{stroke}" stroke-width="1"' if stroke else ""
    if rx:
        extra += f' rx="{rx:g}" ry="{rx:g}"'
    cv.parts.append(f'<rect id="{cv._id(name)}" x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" '
                    f'fill="{fill}"{extra} data-balance-exempt="label"/>')


def _circle(cv: Canvas, name: str, cx: float, cy: float, r: float, fill: str) -> None:
    cv.parts.append(f'<circle id="{cv._id(name)}" cx="{cx:.2f}" cy="{cy:.2f}" r="{r:.2f}" fill="{fill}"/>')


def _is_dark(hex_color: str) -> bool:
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return 0.299 * r + 0.587 * g + 0.114 * b < 150


def _desc_lines(it: dict[str, Any]) -> str:
    d = it.get("desc", "")
    d = " ".join(d) if isinstance(d, list) else str(d)
    if not d and (it.get("out") or it.get("done")):
        d = " · ".join(f"{tag}: {' '.join(str(it[key]).split())}" for key, tag in (("out", "산출물"), ("done", "완료 기준"))
                       if it.get(key))
    if not d and it.get("a") and it.get("b"):
        d = f"{it['a']} → {it['b']}"
    return d


ROW_TAGS = (("out", "산출물"), ("done", "완료 기준"))


def _desc_text(it: dict[str, Any]) -> str:
    """Description as newline-separated paragraphs: desc sentences, then 산출물 / 완료 기준."""
    parts = _paras(it.get("desc", ""))
    parts += [f"{tag}: {' '.join(str(it[key]).split())}" for key, tag in ROW_TAGS if it.get(key)]
    if not parts and it.get("a") and it.get("b"):
        parts = [f"{it['a']} → {it['b']}"]
    return "\n".join(parts)


def _titled_boxes(cv: Canvas, fit: Fit, name: str, boxes: list[dict[str, Any]], *,
                  anchor: str = "start", what: str = "") -> None:
    """Boxes with a heading pinned at the top and the body as one text filled by line pitch.

    Box keys: x, y, w, h, title, text, tag, fill, ink (heading), body_ink, tag_ink, stroke, bar.
    Sibling boxes share one body size (CB12); boxes of the same row share one line pitch.
    A body grown to fill its box never ends up larger than the heading: the heading follows it
    (9pt-body families grow to 11pt over a 10pt heading otherwise, which CB12 reads as mixed sizes).
    """
    small, body, head = _fs(cv)
    fam = cv.fam
    pad = body * 0.7
    tag_h = small * 1.5 if any(b.get("tag") for b in boxes) else 0.0
    groups: dict[tuple[int, int], list[int]] = {}
    for i, b in enumerate(boxes):
        groups.setdefault((round(b["y"]), round(b["h"])), []).append(i)
    titles = [fit.lines(b["title"], head, b["w"] - 2 * pad, 2, bold=True) for b in boxes]
    size = _snap(body)
    for step in range(5):
        trial = _snap(body + PT * 0.5 * step)
        t_head = max(head, trial)          # a grown body never ends up larger than its heading
        t_titles = [fit.lines(b["title"], t_head, b["w"] - 2 * pad, 2, bold=True) for b in boxes]
        t_top = pad + tag_h + t_head * (1 + 1.2 * (max(len(t) for t in t_titles) - 1)) + trial * 0.8
        fits = filled = True
        for ids in groups.values():
            area = boxes[ids[0]]["h"] - t_top - pad
            bodies = [_body_paras(boxes[i].get("text", ""), trial, boxes[i]["w"] - 2 * pad)[0] for i in ids]
            low = max(_body_height(p, trial, trial * PARA_PITCH[0], trial * PARA_GAP[0]) for p in bodies)
            high = max(_body_height(p, trial, trial * PARA_PITCH[1], trial * PARA_GAP[1]) for p in bodies)
            fits = fits and low <= area
            filled = filled and high >= min(area, FILL_GOAL * boxes[ids[0]]["h"])
        if step and not fits:
            break
        size, head, titles, top = trial, t_head, t_titles, t_top
        if not fits and what:
            ids = min(groups.values(), key=lambda g: boxes[g[0]]["h"])
            room = boxes[ids[0]]["h"] - t_top - pad
            most = max(sum(len(p) for p in _body_paras(boxes[i].get("text", ""), trial, boxes[i]["w"] - 2 * pad)[0])
                       for i in ids)
            tall = max(_body_height(_body_paras(boxes[i].get("text", ""), trial, boxes[i]["w"] - 2 * pad)[0],
                                    trial, trial * PARA_PITCH[0], trial * PARA_GAP[0]) for i in ids)
            cut = max(1, math.ceil((tall - room) / (trial * PARA_PITCH[0])))
            _note(fit, f"{what}: 글이 넘침 — 가장 긴 상자가 {most}줄인데 {cut}줄을 줄여야 들어감. "
                       f"항목을 줄이거나 문장을 짧게 해야 함")
        if filled:
            break
    for ids in groups.values():
        area = boxes[ids[0]]["h"] - top - pad
        laid = {i: _body_paras(boxes[i].get("text", ""), size, boxes[i]["w"] - 2 * pad) for i in ids}
        # The row is judged and spaced by its fullest box (CB08); every body starts on the same line.
        full = max(ids, key=lambda i: _body_height(laid[i][0], size, size * PARA_PITCH[0], size * PARA_GAP[0]))
        box_h = boxes[full]["h"]
        # Fill is judged on the whole box, as the reader and CB05/CB08 see it, not on the area under
        # the heading: the body should cover three quarters of the box when its content allows.
        pitch, gap = _body_spacing(laid[full][0], size, min(area, FILL_GOAL * box_h))
        used = _body_height(laid[full][0], size, pitch, gap)
        # Thin = blank room under the heading that would take three more lines and is over 30% of the
        # box. A short box whose heading already takes much of it is full with two or three lines.
        blank = area - used
        if what and used > 0 and blank >= max(BOX_BLANK * box_h, 3 * size * PARA_PITCH[0]):
            _thin(fit, what, sum(len(p) for p in laid[full][0]), size, box_h, blank)
        for i in ids:
            b = boxes[i]
            x, y, w, h = b["x"], b["y"], b["w"], b["h"]
            cv.rect(name, x, y, w, h, fill=b.get("fill", fam["zebra"]), stroke=b.get("stroke"))
            if b.get("bar"):
                cv.rect(f"{name}-bar", x, y, w, 4, fill=fam["accent"])
            tx = x + w / 2 if anchor == "middle" else x + pad
            if b.get("tag"):
                cv.text(f"{name}-tag", tx, y + pad + small * 0.86, str(b["tag"]), small,
                        fill=b.get("tag_ink", fam["accent"]), bold=True, anchor=anchor)
            cv.text(f"{name}-title", tx, y + pad + tag_h + head * 0.86, titles[i], head,
                    fill=b.get("ink", fam["navy"]), bold=True, anchor=anchor, leading=1.2)
            paras, indent = laid[i]
            if paras:
                # Each body sits in the middle of the room under its own heading (user rule: content
                # group centred, heading pinned); siblings share size, pitch and gap.
                start = max(0.0, (area - _body_height(paras, size, pitch, gap)) / 2)
                _para_block(cv, f"{name}-text", x + pad, y + top + start, paras, indent, size, pitch, gap,
                            b.get("body_ink", fam["text"]))


def _tc(text: Any = "", *, bold: bool = False, align: str = "", fill: str = "", color: str = "",
        row_span: int = 1, lead: str = "") -> dict[str, Any]:
    """A table cell: paragraphs of ``text``; ``lead`` adds a bold first paragraph."""
    paras = [(p, bold) for p in _paras(text)]
    if lead:
        paras.insert(0, (lead, True))
    return {"paras": paras or [("–", bold)], "align": align, "fill": fill, "color": color, "row_span": row_span}


def _para_text(cv: Canvas, x: float, y: float, lines: list[str], size: float, pitch: float, fill: str,
               bold: bool, anchor: str) -> str:
    """Fallback ``<text>`` of one table paragraph; its joined text must equal the metadata text."""
    head = (f'<text id="{cv._id("cell-text")}" x="{x:.2f}" y="{y:.2f}" font-family=\'{cv.fam["font"]}\' '
            f'font-size="{round(size, 2):g}" font-weight="{700 if bold else 400}" fill="{fill}" text-anchor="{anchor}">')
    if len(lines) == 1:
        return head + html.escape(lines[0]) + "</text>"
    last = len(lines) - 1
    spans = "".join(f'<tspan x="{x:.2f}" dy="{0 if i == 0 else round(pitch, 2):g}">'
                    f'{html.escape(ln)}{"" if i == last else " "}</tspan>' for i, ln in enumerate(lines))
    return head + spans + "</text>"


def _native_table(cv: Canvas, fit: Fit, x: float, y: float, widths: list[float], heights: list[float],
                  rows: Sequence[Sequence[Optional[dict[str, Any]]]], *, header_rows: int = 1, key_cols: int = 1,
                  what: str = "표", size: Optional[float] = None, floor: float = ROW_FILL,
                  spacing: Optional[int] = None, measure: bool = False) -> float:
    """Emit a native PowerPoint table (``data-pptx-native="table"``) with its SVG fallback.

    ``rows`` holds ``_tc`` cells; ``None`` is a cell covered by a row span above. Header rows are
    navy, the first ``key_cols`` columns pale; a body column is centred when every cell is one
    paragraph of at most two lines and left-aligned otherwise (CB21). Returns the body size so
    stacked tables can share it.
    """
    fam = cv.fam
    body = fam["ladder"][1]
    nr, nc = len(rows), len(widths)
    heights = list(heights)
    inner = [w - 2 * TABLE_INSET for w in widths]
    grid: list[list[Optional[dict[str, Any]]]] = []
    for r in range(nr):
        line: list[Optional[dict[str, Any]]] = []
        for c in range(nc):
            cell = rows[r][c] if c < len(rows[r]) else None
            if cell is None:
                line.append(None)
                continue
            cell = dict(cell)
            if r < header_rows:
                fill, color, strong = fam["navy"], fam["white"], True
            elif c < key_cols:
                fill, color, strong = fam["pale"], fam["navy"], True
            else:
                fill, color, strong = fam["white"], fam["text"], False
            if cell["fill"] and not cell["color"]:
                color = fam["white"] if _is_dark(cell["fill"]) else fam["navy" if strong else "text"]
            cell["fill"] = cell["fill"] or fill
            cell["color"] = cell["color"] or color
            cell["paras"] = [(t, bool(b or strong)) for t, b in cell["paras"]]
            cell["fixed"] = strong
            # Two or more plain paragraphs in a body cell are list items: bulleted, hanging indent.
            cell["bullet"] = (not strong and len(cell["paras"]) >= 2 and not any(b for _, b in cell["paras"])
                              and not cell["align"])
            line.append(cell)
        grid.append(line)

    # A header whose text needs two lines takes the height from the body rows.
    probe = size or _snap(body + 2 * PT)
    body_total = sum(heights[header_rows:])
    grown = 0.0
    for r in range(min(header_rows, nr)):
        n = max([sum(len(_wrap_words(t, probe, inner[c], b)) for t, b in cell["paras"])
                 for c, cell in enumerate(grid[r]) if cell] + [1])
        need = probe * (1 + PITCH_MIN * (n - 1)) + probe * 1.2
        if need > heights[r]:
            grown += need - heights[r]
            heights[r] = need
    if grown and body_total > grown:
        scale = (body_total - grown) / body_total
        heights[header_rows:] = [h * scale for h in heights[header_rows:]]

    if size is None:
        judged = []
        for r in range(header_rows, nr):
            cells = [("\n".join(t for t, _ in cell["paras"]), inner[c], any(b for _, b in cell["paras"]))
                     for c, cell in enumerate(grid[r]) if cell and cell["row_span"] == 1]
            if cells:
                judged.append((heights[r], cells))
        size = _fit_size(cv, fit, judged, floor=floor, pad=CELL_PAD, what=what,
                         deck_slack=2 * (TABLE_INSET - CELL_PAD))

    wrapped: dict[tuple[int, int], list[list[str]]] = {}
    for r in range(nr):
        for c in range(nc):
            cell = grid[r][c]
            if cell:
                hang = _snap(size * 0.95) if cell.get("bullet") else 0.0
                wrapped[(r, c)] = [(_even if hang else _wrap_words)(t, size, inner[c] - hang, b)
                                   for t, b in cell["paras"]]

    def n_lines(r: int, c: int) -> int:
        return sum(len(p) for p in wrapped[(r, c)])

    col_align = []
    for c in range(nc):
        short = all(len(grid[r][c]["paras"]) == 1 and n_lines(r, c) <= 2
                    for r in range(header_rows, nr) if grid[r][c])
        col_align.append("ctr" if short else "l")

    # One body line spacing for the whole table, stated in the payload so the exported deck does
    # not depend on the exporter's own estimate: towards 75% of the thinnest multi-line row as the
    # deck check counts it, never past 92% of the fullest row as wrapped here, 150% at most.
    low, high = [], []
    for r in range(header_rows, nr):
        cells = [c for c in range(nc) if grid[r][c] and grid[r][c]["row_span"] == 1]
        room = max(1.0, heights[r] - 2 * CELL_PAD)
        n_low = max([_deck_count("\n".join(t for t, _ in grid[r][c]["paras"]), size, widths[c] - 2 * CELL_PAD)
                     for c in cells] + [1])
        if n_low >= 2:
            low.append(n_low * 1.2 * size / room)
        high.append(max([n_lines(r, c) for c in cells] + [1]) * 1.2 * size / room)
    own = 100
    if low and min(low) < ROW_FILL + 0.08:
        own = int(min(1.5, FILL_GOAL / min(low), 0.92 / max(high)) * 100) // 5 * 5
    own = own if own >= 110 else 100
    if measure:  # sibling tables (chain links, grouped cards) ask first, then all draw with the smallest
        return own
    spacing = own if spacing is None else min(own, spacing)

    xs, ys = [x], [y]
    for w in widths:
        xs.append(xs[-1] + w)
    for h in heights:
        ys.append(ys[-1] + h)
    sides = ("left", "right", "top", "bottom")
    parts: list[str] = []
    payload_rows: list[list[Any]] = []
    for r in range(nr):
        row_n = max([n_lines(r, c) for c in range(nc) if grid[r][c] and grid[r][c]["row_span"] == 1] + [1])
        row_pitch = _pitch(row_n, size, heights[r])
        out: list[Any] = []
        for c in range(nc):
            cell = grid[r][c]
            if cell is None:
                out.append("")
                continue
            span = max(1, min(cell["row_span"], nr - r))
            ch = ys[r + span] - ys[r]
            n = n_lines(r, c)
            pitch = row_pitch if span == 1 else _pitch(n, size, ch)
            align = cell["align"] or ("ctr" if cell["fixed"] else col_align[c])
            anchor = "middle" if align == "ctr" else "start"
            tx = xs[c] + widths[c] / 2 if align == "ctr" else xs[c] + TABLE_INSET
            parts.append(f'<rect id="{cv._id("cell")}" x="{xs[c]:.2f}" y="{ys[r]:.2f}" width="{widths[c]:.2f}" '
                         f'height="{ch:.2f}" fill="{cell["fill"]}" stroke="{fam["rule"]}" stroke-width="0.75"/>')
            base = ys[r] + (ch - (size + pitch * (n - 1))) / 2 + size * 0.86
            done = 0
            hang = _snap(size * 0.95) if cell.get("bullet") else 0.0
            for (_, bold), lines in zip(cell["paras"], wrapped[(r, c)]):
                if hang:
                    # The bullet is a paragraph property in the deck; the fallback draws a dot, so the
                    # visible text still equals the metadata text (O05).
                    parts.append(f'<circle id="{cv._id("cell-bullet")}" cx="{tx + size * 0.28:.2f}" '
                                 f'cy="{base + done * pitch - size * 0.34:.2f}" r="{size * 0.11:.2f}" '
                                 f'fill="{cell["color"]}"/>')
                parts.append(_para_text(cv, tx + hang, base + done * pitch, lines, size, pitch, cell["color"], bold,
                                        anchor))
                done += len(lines)
            entry: dict[str, Any] = {
                "paragraphs": [dict({"runs": [{"text": t, "bold": b, "font_size": round(size, 2),
                                               "color": cell["color"]}], "align": align},
                                    **({"bullet": True} if hang else {})) for t, b in cell["paras"]],
                "align": align, "valign": "ctr", "fill": cell["fill"],
                "padding": {s: round(CELL_PAD, 2) for s in sides},
                "borders": {s: {"style": "solid", "color": fam["rule"], "width": 0.75} for s in sides},
            }
            if span > 1:
                entry["row_span"] = span
            out.append(entry)
        payload_rows.append(out)
    payload = {
        "x": round(x, 2), "y": round(y, 2), "width": round(sum(widths), 2), "height": round(sum(heights), 2),
        "columns": payload_rows[0], "rows": payload_rows[1:], "header_rows": header_rows,
        "column_widths": [round(w, 2) for w in widths], "row_heights": [round(h, 2) for h in heights],
        "style": {"font_family": fam["font"].split(",")[0].strip().strip('"'), "font_size": round(size, 2),
                  "band_row": False, "line_spacing": spacing if spacing > 100 else "off"},
    }
    meta = html.escape(json.dumps(payload, ensure_ascii=False))
    cv.parts.append(f'<g id="{cv._id("ntable")}" data-pptx-native="table" data-diagram-table="{fit.form}">'
                    f'<metadata data-pptx-native="table">{meta}</metadata>{"".join(parts)}</g>')
    return size


# ---------------------------------------------------------------------------
# Forms
# ---------------------------------------------------------------------------
# Every form spans the whole body box: something sits on each of its four edges (C09, C10,
# CB03). Rows, columns and card bands are native tables (O04); text in a shape is a pinned
# heading plus one body text filled by line pitch (CB08, CB15).

def _groups(items: list[dict[str, Any]]) -> list[tuple[str, list[dict[str, Any]]]]:
    order: list[str] = []
    for it in items:
        g = it.get("group", "")
        if g not in order:
            order.append(g)
    return [(g, [it for it in items if it.get("group", "") == g]) for g in order]


def draw_chevron(cv: Canvas, data: dict[str, Any], box, fit: Fit) -> None:
    X, Y, W, H = box
    small, body, head = _fs(cv)
    fam = cv.fam
    items = data["items"]
    n = len(items)
    cw = W / n
    top = small * 2.4 if any(it.get("gate") for it in items) else 0.0
    cy = Y + top
    ch = head * 3.2
    tip = min(ch * 0.3, cw * 0.12)
    for i, it in enumerate(items):
        x = X + i * cw
        pts = [(x - tip if i else x, cy), (x + cw - tip, cy), (x + cw, cy + ch / 2), (x + cw - tip, cy + ch),
               (x - tip if i else x, cy + ch)]
        if i:
            pts.append((x, cy + ch / 2))
        cv.poly("chevron", pts, fam["navy"] if i % 2 == 0 else fam["accent"], stroke=fam["white"])
        label = fit.lines(it["label"], head, cw - tip - body * 1.2, 2, bold=True)
        _block(cv, "chevron-label", x + (cw - tip) / 2 + (tip / 2 if i else 0), cy, ch, label, head,
               _snap(head * 1.2), fill=fam["white"], bold=True, anchor="middle")
        if it.get("gate"):
            r = small * 0.45
            gx = min(x + cw - tip, X + W - r)
            at_edge = i == n - 1
            cv.text("gate-label", X + W if at_edge else gx, Y + small * 0.78, str(it["gate"]), small,
                    fill=fam["accent"], bold=True, anchor="end" if at_edge else "middle")
            gy = Y + small * 1.75
            cv.poly("gate", [(gx, gy - r), (gx + r, gy), (gx, gy + r), (gx - r, gy)], fam["accent"])
    ty = cy + ch + body * 0.5
    rows: list[list[Optional[dict[str, Any]]]] = []
    heights: list[float] = []
    periods = any(it.get("period") for it in items)
    if periods:
        rows.append([_tc(it.get("period", ""), fill=fam["pale"], color=fam["navy"], bold=True, align="ctr")
                     for it in items])
        heights.append(body * 2.2)
    rows.append([_tc(_desc_text(it)) for it in items])
    if any(it.get("client") for it in items):
        lead = data.get("client_label", "고객 결정")
        rows.append([_tc(it["client"], lead=lead) if it.get("client") else _tc("") for it in items])
    rest = Y + H - ty - sum(heights)
    body_rows = len(rows) - len(heights)
    heights += [rest / body_rows] * body_rows
    _native_table(cv, fit, X, ty, [cw] * n, heights, rows, header_rows=1 if periods else 0, key_cols=0,
                  what="단계 내용 표")


def draw_steps(cv: Canvas, data: dict[str, Any], box, fit: Fit) -> None:
    X, Y, W, H = box
    small, body, head = _fs(cv)
    fam = cv.fam
    items = data["items"]
    n = len(items)
    tw = head * 3.4
    hh = body * 2.4
    rh = (H - hh) / n
    tip = min(rh * 0.18, body * 0.8)
    num = _snap(head * 1.25)
    _label_rect(cv, "step-head", X, Y, tw, hh, fam["navy"])
    cv.text("step-head-text", X + tw / 2, Y + hh / 2 + body * 0.35, "순서", body, fill=fam["white"], bold=True,
            anchor="middle")
    for i in range(n):
        y0 = Y + hh + i * rh
        y1 = y0 + rh
        pts = [(X, y0 - tip), (X + tw / 2, y0), (X + tw, y0 - tip)] if i else [(X, y0), (X + tw, y0)]
        pts += [(X + tw, y1 - tip), (X + tw / 2, y1), (X, y1 - tip)]
        cv.poly("step-tile", pts, fam["navy"] if i == n - 1 else fam["accent"], stroke=fam["white"])
        cv.text("step-num", X + tw / 2, y0 + (rh - tip) / 2 + num * 0.35, f"{i + 1:02d}", num, fill=fam["white"],
                bold=True, anchor="middle")
    heads = [data.get("label_header", "단계")]
    weights = [1.0]
    cols: list[Callable[[dict[str, Any]], dict[str, Any]]] = [lambda it: _tc(it["label"])]
    if any(it.get("period") for it in items):
        heads.append(data.get("period_header", "기간"))
        weights.append(0.6)
        cols.append(lambda it: _tc(it.get("period", "")))
    if any(_desc_text(it) for it in items):
        heads.append(data.get("desc_header", "주요 내용"))
        weights.append(2.8)
        cols.append(lambda it: _tc(_desc_text(it)))
    tx = X + tw + body * 0.5
    widths = [(X + W - tx) * w / sum(weights) for w in weights]
    rows = [[_tc(h) for h in heads]] + [[col(it) for col in cols] for it in items]
    _native_table(cv, fit, tx, Y, widths, [hh] + [rh] * n, rows, what="단계 표")


def draw_timeline(cv: Canvas, data: dict[str, Any], box, fit: Fit) -> None:
    X, Y, W, H = box
    small, body, head = _fs(cv)
    fam = cv.fam
    items = data["items"]
    n = len(items)
    periods = any(it.get("period") for it in items)
    r = body * 0.45
    gap = body * 0.6
    cw = (W - gap * (n - 1)) / n
    ay = Y + (head * 1.7 if periods else 0.0) + r
    py = ay + r + body * 0.9
    cv.rect("timeline-axis", X, ay - 1.5, W, 3, fill=fam["mid"])
    boxes = []
    for i, it in enumerate(items):
        x = X + i * (cw + gap)
        cx = x + cw / 2
        if it.get("period"):
            cv.text("timeline-period", cx, Y + head * 0.78, str(it["period"]), head, fill=fam["accent"], bold=True,
                    anchor="middle")
        cv.line("timeline-tick", cx, ay + r, cx, py, fam["mid"], sw=1.2)
        _circle(cv, "timeline-dot", cx, ay, r, fam["accent"] if i == n - 1 else fam["navy"])
        boxes.append({"x": x, "y": py, "w": cw, "h": Y + H - py, "title": it["label"], "text": _desc_text(it),
                      "bar": True})
    _titled_boxes(cv, fit, "timeline-box", boxes, what="일정 상자")


def draw_cards(cv: Canvas, data: dict[str, Any], box, fit: Fit) -> None:
    X, Y, W, H = box
    small, body, head = _fs(cv)
    items = data["items"]
    n = len(items)
    gap = body * 0.6
    hh = body * 2.4
    # Before/after items read as two rows under each card head, not as one "a → b" sentence.
    paired = all(it.get("a") and it.get("b") and not it.get("desc") for it in items)

    def judged(per: int) -> Fit:
        """Dry run of the body size for ``per`` cards a row: what would be thin or overflow."""
        probe, rows_n = Fit(), math.ceil(n / per)
        height = (H - gap * (rows_n - 1)) / rows_n - hh
        rows = [(height, [(_desc_text(it), W / len(row) - 2 * TABLE_INSET, False) for it in row])
                for row in (items[i:i + per] for i in range(0, n, per))]
        _fit_size(cv, probe, rows, floor=THIN_FILL, pad=CELL_PAD, what="카드",
                  deck_slack=2 * (TABLE_INSET - CELL_PAD))
        return probe

    per = n if n <= 5 else math.ceil(n / 2)
    if n == 4 and not paired and judged(4).thin:
        # Four narrow columns that the text cannot fill read as empty cards (CB08): two rows of
        # two wider cards carry the same content, unless that would overflow.
        two = judged(2)
        if not two.thin and not two.notes:
            per = 2
    bands = [items[i:i + per] for i in range(0, n, per)]
    bh = (H - gap * (len(bands) - 1)) / len(bands)
    size: Optional[float] = None
    names = data.get("columns") or ["현행", "목표"]
    k = 0
    for b, members in enumerate(bands):
        heads, bodies = [], []
        for it in members:
            k += 1
            badge = it.get("value_label") or f"{k:02d}"
            heads.append(_tc(f"{badge} {it['label']}"))
            bodies.append(_tc(_desc_text(it)))
        m = len(members)
        y = Y + b * (bh + gap)
        if paired:
            key_w = W * 0.12
            rows = [[_tc("구분")] + heads] + [[_tc(str(name))] + [_tc(it[key]) for it in members]
                                             for name, key in zip(names, ("a", "b"))]
            size = _native_table(cv, fit, X, y, [key_w] + [(W - key_w) / m] * m, [hh] + [(bh - hh) / 2] * 2, rows,
                                 what="카드", size=size)
            continue
        size = _native_table(cv, fit, X, y, [W / m] * m, [hh, bh - hh], [heads, bodies],
                             key_cols=0, what="카드", size=size, floor=THIN_FILL)


def draw_table(cv: Canvas, data: dict[str, Any], box, fit: Fit) -> None:
    items = data["items"]
    if all(it.get("group") for it in items) and not data.get("columns"):
        _draw_group_table(cv, data, box, fit)
        return
    X, Y, W, H = box
    small, body, head = _fs(cv)
    unit = data.get("unit", "")
    axes = data.get("axes") or {}
    pair = data.get("columns") or []
    has_xy = all(it.get("x") is not None and it.get("y") is not None for it in items)
    has_value = all(it.get("value") is not None for it in items)
    heads = [data.get("label_header", "구분")]
    weights = [1.0]
    cols: list[Callable[[dict[str, Any]], dict[str, Any]]] = [lambda it: _tc(it["label"])]
    if len(pair) >= 2 and any(it.get("a") or it.get("b") for it in items):
        heads += [str(pair[0]), str(pair[1])]
        weights += [1.8, 1.8]
        cols += [lambda it: _tc(it.get("a", "")), lambda it: _tc(it.get("b", ""))]
    elif any(_desc_text(it) for it in items) or not (has_xy or has_value):
        heads.append(data.get("desc_header", "내용"))
        weights.append(2.8)
        cols.append(lambda it: _tc(_desc_text(it)))
    if has_xy:
        heads += [axes.get("y", "Y"), axes.get("x", "X")]
        weights += [0.6, 0.6]
        cols += [lambda it: _tc(f"{float(it['y']):g}"), lambda it: _tc(f"{float(it['x']):g}")]
    if has_value:
        heads.append(data.get("value_header") or (f"값({unit})" if unit else "값"))
        weights.append(0.7)
        cols.append(lambda it: _tc(f"{float(it['value']):,g}{'' if unit else it.get('unit', '')}"))
    n = len(items)
    hh = body * 2.4
    widths = [W * w / sum(weights) for w in weights]
    rows = [[_tc(h) for h in heads]] + [[col(it) for col in cols] for it in items]
    _native_table(cv, fit, X, Y, widths, [hh] + [(H - hh) / n] * n, rows, what="표")


def _draw_group_table(cv: Canvas, data: dict[str, Any], box, fit: Fit) -> None:
    X, Y, W, H = box
    small, body, head = _fs(cv)
    items = data["items"]
    with_desc = any(_desc_text(it) for it in items)
    weights = [0.2, 0.3, 0.5] if with_desc else [0.24, 0.76]
    heads = [data.get("group_header", "구분"), data.get("label_header", "항목")]
    if with_desc:
        heads.append(data.get("desc_header", "내용"))
    rows: list[list[Optional[dict[str, Any]]]] = [[_tc(h) for h in heads]]
    for g, members in _groups(items):
        for j, it in enumerate(members):
            row: list[Optional[dict[str, Any]]] = [_tc(g, row_span=len(members)) if j == 0 else None,
                                                   _tc(it["label"])]
            if with_desc:
                row.append(_tc(_desc_text(it)))
            rows.append(row)
    n = len(items)
    hh = body * 2.4
    _native_table(cv, fit, X, Y, [W * w for w in weights], [hh] + [(H - hh) / n] * n, rows, what="묶음 표")


def draw_hub(cv: Canvas, data: dict[str, Any], box, fit: Fit) -> None:
    X, Y, W, H = box
    small, body, head = _fs(cv)
    fam = cv.fam
    items = data["items"]
    hw = W * 0.2
    link = body * 2.6
    nw = (W - hw - 2 * link) / 2
    hx = X + nw + link
    hub_h = head * 4.8
    hy = Y + (H - hub_h) / 2
    gap = body * 0.6
    boxes = []
    for side, members in (("left", items[0::2]), ("right", items[1::2])):
        m = len(members)
        if not m:
            continue
        nh = (H - gap * (m - 1)) / m
        for j, it in enumerate(members):
            x = X if side == "left" else X + W - nw
            y = Y + j * (nh + gap)
            mid = y + nh / 2
            cv.line("hub-link", x + nw if side == "left" else x, mid, hx if side == "left" else hx + hw,
                    min(max(mid, hy + head), hy + hub_h - head), fam["mid"], sw=1.2)
            boxes.append({"x": x, "y": y, "w": nw, "h": nh, "title": it["label"], "text": _desc_text(it), "bar": True})
    name = data.get("hub") or re.split(r"\s[–-]\s", re.sub(r"^[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩIVX]+\.\s*", "",
                                                            str(data.get("title", ""))))[-1]
    _label_rect(cv, "hub-core", hx, hy, hw, hub_h, fam["navy"], rx=8)
    _block(cv, "hub-core-text", hx + hw / 2, hy, hub_h, fit.lines(name, head, hw - body * 1.6, 3, bold=True), head,
           _snap(head * 1.25), fill=fam["white"], bold=True, anchor="middle")
    _titled_boxes(cv, fit, "hub-node", boxes, what="허브 상자")


def draw_tree(cv: Canvas, data: dict[str, Any], box, fit: Fit) -> None:
    X, Y, W, H = box
    small, body, head = _fs(cv)
    fam = cv.fam
    items = data["items"]
    n = len(items)
    rw, gw, link = W * 0.15, W * 0.2, body * 1.6
    x2 = X + rw + link
    x3 = x2 + gw + link
    lw = X + W - x3
    gap = body * 0.5
    lh = (H - gap * (n - 1)) / n
    pad_x, pad_y = body * 0.7, body * 0.35
    texts = {id(it): it["label"] + (f" – {_desc_lines(it)}" if _desc_lines(it) else "") for it in items}
    size = _fit_size(cv, fit, [(lh, [(t, lw - 2 * pad_x, False) for t in texts.values()])], pad=pad_y, what="트리 상자")
    cap = _room(lh, size, pad_y)
    wrapped = {key: _lines(fit, t, size, lw - 2 * pad_x, cap) for key, t in texts.items()}
    pitch = _pitch(max(len(v) for v in wrapped.values()), size, lh, pad_y)
    node_pitch = _snap(head * 1.25)

    def node(name: str, nx: float, mid: float, nw: float, avail: float, fill: str, lines: list[str]) -> None:
        """A tree node sized to its label: a tall box around a short label reads as empty (CB08)."""
        block = node_pitch * len(lines)
        nh = avail if block >= 0.66 * avail else (block / 0.66 if len(lines) > 1 else min(avail, lh))
        _label_rect(cv, name, nx, mid - nh / 2, nw, nh, fill)
        _block(cv, f"{name}-text", nx + nw / 2, mid - nh / 2, nh, lines, head, node_pitch,
               fill=fam["white"], bold=True, anchor="middle")

    root = data.get("root") or data.get("title", "")
    node("tree-root", X, Y + H / 2, rw, H, fam["navy"], fit.lines(root, head, rw - body * 1.2, 4, bold=True))
    trunk1, trunk2 = X + rw + link / 2, x2 + gw + link / 2
    mids: list[float] = []
    idx = 0
    for g, members in _groups(items):
        m = len(members)
        gy = Y + idx * (lh + gap)
        gh = m * lh + (m - 1) * gap
        mids.append(gy + gh / 2)
        cv.line("tree-link", trunk1, gy + gh / 2, x2, gy + gh / 2, fam["mid"], sw=1.2)
        cv.line("tree-link", x2 + gw, gy + gh / 2, trunk2, gy + gh / 2, fam["mid"], sw=1.2)
        node("tree-group", x2, gy + gh / 2, gw, gh, fam["accent"],
             fit.lines(g or "–", head, gw - body * 1.2, 3, bold=True))
        first = Y + idx * (lh + gap) + lh / 2
        for it in members:
            y = Y + idx * (lh + gap)
            cv.line("tree-link", trunk2, y + lh / 2, x3, y + lh / 2, fam["mid"], sw=1.2)
            cv.rect("tree-leaf", x3, y, lw, lh, fill=fam["zebra"])
            _block(cv, "tree-leaf-text", x3 + pad_x, y, lh, wrapped[id(it)], size, pitch, fill=fam["text"])
            idx += 1
        if m > 1:
            cv.line("tree-trunk", trunk2, first, trunk2, Y + (idx - 1) * (lh + gap) + lh / 2, fam["mid"], sw=1.2)
    cv.line("tree-link", X + rw, Y + H / 2, trunk1, Y + H / 2, fam["mid"], sw=1.2)
    cv.line("tree-trunk", trunk1, min(mids + [Y + H / 2]), trunk1, max(mids + [Y + H / 2]), fam["mid"], sw=1.2)


def draw_layers(cv: Canvas, data: dict[str, Any], box, fit: Fit) -> None:
    """Stacked bands: a coloured layer label on the left, member boxes with a pinned heading."""
    X, Y, W, H = box
    small, body, head = _fs(cv)
    fam = cv.fam
    groups = _groups(data["items"])
    k = len(groups)
    gap = body * 0.5
    bh = (H - gap * (k - 1)) / k
    lab_w = W * 0.2
    described = any(_desc_lines(it) for it in data["items"])
    boxes = []
    for i, (g, members) in enumerate(groups):
        y = Y + i * (bh + gap)
        fill = [fam["navy"], fam["accent"], fam["light"], fam["mid"]][min(i, 3)]
        _label_rect(cv, "layer-label", X, y, lab_w, bh, fill)
        gl = fit.lines(g or "—", head, lab_w - body * 1.2, 2, bold=True)
        cv.text_block("layer-label-text", X + lab_w / 2, y, gl, head, bh,
                      fill=fam["white"] if _is_dark(fill) else fam["navy"], bold=True, anchor="middle", leading=1.15)
        cv.rect("layer-band", X + lab_w, y, W - lab_w, bh, fill=fam["zebra"])
        m = len(members)
        cw = (W - lab_w - body * (m + 1)) / m
        for j, it in enumerate(members):
            x = X + lab_w + body + j * (cw + body)
            if described:
                boxes.append({"x": x, "y": y + body * 0.5, "w": cw, "h": bh - body, "title": it["label"],
                              "text": _desc_text(it), "fill": fam["white"], "stroke": fam["panel"]})
                continue
            cv.rect("layer-cell", x, y + body * 0.5, cw, bh - body, fill=fam["white"], stroke=fam["panel"])
            cv.text_block("layer-cell-text", x + cw / 2, y + body * 0.5, fit.lines(it["label"], body, cw - body * 1.2, 2),
                          body, bh - body, anchor="middle")
    if boxes:
        # One call for every layer, so all member boxes share a body size (CB12).
        _titled_boxes(cv, fit, "layer-cell", boxes, what="계층 상자")


def draw_two_column(cv: Canvas, data: dict[str, Any], box, fit: Fit) -> None:
    X, Y, W, H = box
    small, body, head = _fs(cv)
    fam = cv.fam
    items = data["items"]
    n = len(items)
    names = data.get("columns") or ["현행", "목표"]
    hh = body * 2.4
    # The gap keeps a column header and the box under it from reading as a shape-built table (O04).
    gap = max(8.0, body * 0.6)
    rh = (H - hh - gap * n) / n
    # A row too tall for two lines at the largest body size (CB08 box fill) carries the row
    # label as a pinned heading inside both boxes instead of a label column.
    titled = rh > 5.6 * _snap(body + 2 * PT)
    lab_w, sep, arrow = (0.0, 0.0, body * 2.4) if titled else (W * 0.16, 8.0, body * 2.4)
    cw = (W - lab_w - sep - arrow) / 2
    xa = X + lab_w + sep
    xb = xa + cw + arrow
    pad_x, pad_y = body * 0.7, body * 0.35
    for x, name, fill in ((xa, names[0], fam["light"]), (xb, names[1], fam["navy"])):
        _label_rect(cv, "column-head", x, Y, cw, hh, fill)
        cv.text("column-head-text", x + cw / 2, Y + hh / 2 + body * 0.35, str(name), body,
                fill=fam["white"] if _is_dark(fill) else fam["navy"], bold=True, anchor="middle")
    if titled:
        boxes = []
        for i, it in enumerate(items):
            y = Y + hh + gap + i * (rh + gap)
            boxes.append({"x": xa, "y": y, "w": cw, "h": rh, "title": it["label"], "text": it.get("a", ""),
                          "fill": fam["zebra"], "ink": fam["light"], "body_ink": fam["muted"]})
            boxes.append({"x": xb, "y": y, "w": cw, "h": rh, "title": it["label"], "text": it.get("b", ""),
                          "fill": fam["white"], "stroke": fam["accent"]})
            ax, mid = xa + cw + arrow * 0.3, y + rh / 2
            cv.poly("column-arrow", [(ax, mid - body * 0.6), (xb - arrow * 0.25, mid), (ax, mid + body * 0.6)],
                    fam["accent"])
        _titled_boxes(cv, fit, "column-box", boxes, what="비교 상자")
        return
    inner = cw - 2 * pad_x
    size = _fit_size(cv, fit, [(rh, [(it.get("a", ""), inner, False), (it.get("b", ""), inner, False)]) for it in items],
                     pad=pad_y, what="비교 상자")
    cap = _room(rh, size, pad_y)
    for i, it in enumerate(items):
        y = Y + hh + gap + i * (rh + gap)
        _label_rect(cv, "column-label", X, y, lab_w, rh, fam["pale"])
        _block(cv, "column-label-text", X + lab_w / 2, y, rh, fit.lines(it["label"], size, lab_w - body * 1.2, 3, bold=True),
               size, fill=fam["navy"], bold=True, anchor="middle")
        la = _lines(fit, it.get("a", ""), size, inner, cap)
        lb = _lines(fit, it.get("b", ""), size, inner, cap)
        pitch = _pitch(max(len(la), len(lb)), size, rh, pad_y)
        cv.rect("column-a", xa, y, cw, rh, fill=fam["zebra"])
        _block(cv, "column-a-text", xa + pad_x, y, rh, la, size, pitch, fill=fam["muted"])
        cv.rect("column-b", xb, y, cw, rh, fill=fam["white"], stroke=fam["accent"], sw=1.2)
        _block(cv, "column-b-text", xb + pad_x, y, rh, lb, size, pitch, fill=fam["text"])
        ax, mid = xa + cw + arrow * 0.3, y + rh / 2
        cv.poly("column-arrow", [(ax, mid - body * 0.6), (xb - arrow * 0.25, mid), (ax, mid + body * 0.6)], fam["accent"])


def draw_matrix(cv: Canvas, data: dict[str, Any], box, fit: Fit) -> None:
    X, Y, W, H = box
    small, body, head = _fs(cv)
    fam = cv.fam
    items = data["items"]
    axes = data.get("axes") or {}
    hi = float(data.get("scale", 5))
    quads = list(data.get("quadrants") or []) + ["", "", "", ""]
    gx, gy = X, Y + body * 1.6
    gw, gh = W * 0.46, H - body * 3.2
    cv.text("matrix-y", X, Y + body * 0.78, f"↑ {axes.get('y', 'Y')}", body, fill=fam["muted"], bold=True)
    cv.text("matrix-x", gx + gw, Y + H - body * 0.16, f"{axes.get('x', 'X')} →", body, fill=fam["muted"], bold=True,
            anchor="end")
    for q in range(4):
        col, row = q % 2, q // 2
        qx, qy = gx + col * gw / 2, gy + row * gh / 2
        prime = q == 1
        _label_rect(cv, "matrix-quadrant", qx, qy, gw / 2, gh / 2, fam["pale"] if prime else fam["white"],
                    stroke=fam["rule"])
        if quads[q]:
            cv.text("matrix-quadrant-label", qx + (gw / 2 - 8 if col else 8),
                    qy + small * 1.4 if row == 0 else qy + gh / 2 - small * 0.7, str(quads[q]), small,
                    fill=fam["navy"] if prime else fam["muted"], bold=True, anchor="end" if col else "start")
    r = body * 0.85
    for i, it in enumerate(items):
        px = min(max(gx + (float(it["x"]) - 0.5) / hi * gw, gx + r), gx + gw - r)
        py = min(max(gy + gh - (float(it["y"]) - 0.5) / hi * gh, gy + r), gy + gh - r)
        _circle(cv, "matrix-dot", px, py, r, fam["accent"])
        cv.text("matrix-dot-number", px, py + small * 0.35, str(i + 1), small, fill=fam["white"], bold=True,
                anchor="middle")
    with_desc = any(_desc_text(it) for it in items)
    heads = ["번호", data.get("label_header", "항목"), data.get("desc_header", "내용") if with_desc else "점수"]
    rows = [[_tc(h) for h in heads]]
    for i, it in enumerate(items):
        score = f"{axes.get('y', 'Y')} {float(it['y']):g} · {axes.get('x', 'X')} {float(it['x']):g}"
        rows.append([_tc(str(i + 1)), _tc(it["label"]), _tc(_desc_text(it) or score)])
    lx = gx + gw + body * 1.2
    weights = [0.35, 1.2, 2.2]
    n = len(items)
    hh = body * 2.4
    _native_table(cv, fit, lx, Y, [(X + W - lx) * w / sum(weights) for w in weights], [hh] + [(H - hh) / n] * n, rows,
                  what="범례 표")


def _bar_value(it: dict[str, Any]) -> float:
    if it.get("value") is not None:
        return float(it["value"])
    return float(it["x"]) * float(it["y"])


def draw_bars(cv: Canvas, data: dict[str, Any], box, fit: Fit) -> None:
    X, Y, W, H = box
    small, body, head = _fs(cv)
    fam = cv.fam
    items = list(data["items"])
    unit = data.get("unit", "")
    axes = data.get("axes") or {}
    scored = any(it.get("value") is None for it in items)
    top = 0.0
    if scored:
        items.sort(key=_bar_value, reverse=True)
        top = small * 1.8
        cv.text("bar-note", X + W, Y + small * 0.78, f"점수 = {axes.get('y', 'Y')} × {axes.get('x', 'X')}", small,
                fill=fam["muted"], anchor="end")
    n = len(items)
    gap = body * 0.6
    rh = (H - top - gap * (n - 1)) / n
    lab_w, val_w = W * 0.22, W * 0.12
    bx = X + lab_w
    track = W - lab_w - val_w
    peak = max(_bar_value(it) for it in items) or 1.0
    for i, it in enumerate(items):
        y = Y + top + i * (rh + gap)
        v = _bar_value(it)
        desc = _lines(fit, _desc_lines(it), small, track - body * 1.2, 2) if _desc_lines(it) else []
        bar_h = min(rh * 0.42, 56.0)
        block = bar_h + (body * 0.5 + small * (1 + 1.3 * (len(desc) - 1)) if desc else 0.0)
        by = y + (rh - block) / 2
        # The track is the empty part of the bar only: the description sits under it on the page,
        # not inside a filled box (a two-line description in a row-high track read as a thin box, CB08).
        _label_rect(cv, "bar-track", bx, by, track, bar_h, fam["zebra"])
        cv.rect("bar", bx, by, max(track * v / peak, 2.0), bar_h, fill=fam["accent"] if v == peak else fam["navy"])
        _block(cv, "bar-label", X, by, bar_h, fit.lines(it["label"], body, lab_w - body, 2, bold=True), body,
               fill=fam["navy"], bold=True)
        value = f"{v:.1f}" if scored else f"{v:,g}{unit}"
        cv.text("bar-value", X + W, by + bar_h / 2 + head * 0.35, value, head, fill=fam["navy"], bold=True, anchor="end")
        if desc:
            cv.text("bar-desc", bx + body * 0.6, by + bar_h + body * 0.5 + small * 0.86, desc, small, fill=fam["muted"],
                    leading=1.3)
    cv.line("bar-axis", bx, Y + top, bx, Y + H, fam["navy"], sw=1.2)


def draw_kpi(cv: Canvas, data: dict[str, Any], box, fit: Fit) -> None:
    """Tiles: label and big number in the upper part, the description filling the part under the rule."""
    X, Y, W, H = box
    small, body, head = _fs(cv)
    fam = cv.fam
    items = data["items"]
    n = len(items)
    gap = pad = body
    cw = (W - gap * (n - 1)) / n
    inner = cw - 2 * pad
    big = min(head * 3.2, cw / 4.2)
    labels = [fit.lines(it["label"], head, inner, 2, bold=True) for it in items]
    top = Y + pad + 4 + head * (1 + 1.2 * (max(len(ls) for ls in labels) - 1))
    split = Y + H * 0.56
    area = Y + H - split - 2 * pad
    descs = [_desc_text(it) for it in items]
    # Unit and description share one size in every tile, so sibling tiles read as one size (CB12).
    size = _snap(body)
    if any(descs):
        size = _fit_size(cv, fit, [(area, [(d, inner, False) for d in descs])], floor=0.55, pad=0, what="지표 상자")
    wrapped = [_lines(fit, d, size, inner, _room(area, size, 0)) for d in descs]
    pitch = _pitch(max(len(w) for w in wrapped), size, area, 0)
    for i, it in enumerate(items):
        x = X + i * (cw + gap)
        cx = x + cw / 2
        cv.rect("kpi-box", x, Y, cw, H, fill=fam["zebra"])
        cv.rect("kpi-bar", x, Y, cw, 4, fill=fam["accent"])
        cv.text("kpi-label", cx, Y + pad + 4 + head * 0.86, labels[i], head,
                fill=fam["navy"], bold=True, anchor="middle", leading=1.2)
        unit = it.get("unit") or data.get("unit")
        base = top + (split - top - big - (size * 1.6 if unit else 0)) / 2 + big * 0.82
        cv.text("kpi-value", cx, base, f"{float(it['value']):,g}", big, fill=fam["accent"], bold=True, anchor="middle")
        if unit:
            cv.text("kpi-unit", cx, base + size * 1.6, str(unit), size, fill=fam["muted"], anchor="middle")
        if wrapped[i] != [""]:
            cv.line("kpi-rule", x + pad, split, x + cw - pad, split, fam["panel"])
            _block(cv, "kpi-desc", cx, split + pad, area, wrapped[i], size, pitch, anchor="middle")


def draw_chain(cv: Canvas, data: dict[str, Any], box, fit: Fit) -> None:
    X, Y, W, H = box
    small, body, head = _fs(cv)
    fam = cv.fam
    items = data["items"]
    n = len(items)
    arrow = body * 2.6
    cw = (W - arrow * (n - 1)) / n
    hh = body * 2.4
    # Each link is a heading cell over a body cell (CB15): the heading stays on top and the
    # description fills the cell below it, left-aligned, instead of both sharing one centred box.
    # A link is a table of its own, so the deck check judges every link by itself (CB09).
    size = _fit_size(cv, fit, [(H - hh, [(_desc_text(it), cw - 2 * TABLE_INSET, False)]) for it in items],
                     floor=ROW_FILL, pad=CELL_PAD, what="인과 상자", deck_slack=2 * (TABLE_INSET - CELL_PAD))
    links = []
    for i, it in enumerate(items):
        last = i == n - 1
        tag = it.get("tag") or ("결과" if last else ("원인" if i == 0 else "영향"))
        links.append([[_tc(f"{tag} · {it['label']}")], [_tc(_desc_text(it), fill=fam["pale"] if last else "")]])
    # Every link draws with one line spacing, the one the fullest link allows: side-by-side boxes
    # whose lines sit at different pitches read as a layout fault.
    shared = int(min(_native_table(cv, fit, X, Y, [cw], [hh, H - hh], rows, key_cols=0, size=size, measure=True)
                     for rows in links))
    for i, rows in enumerate(links):
        last = i == n - 1
        x = X + i * (cw + arrow)
        size = _native_table(cv, fit, x, Y, [cw], [hh, H - hh], rows, key_cols=0, what="인과 상자", size=size,
                             floor=THIN_FILL, spacing=shared)
        if not last:
            ax, cy = x + cw + body * 0.5, Y + H / 2
            cv.poly("chain-arrow", [(ax, cy - body * 0.7), (ax + arrow - body, cy), (ax, cy + body * 0.7)], fam["accent"])


# ---------------------------------------------------------------------------
# name: (relations served, feasible(data) -> bool, draw, Korean description)
FORMS: dict[str, tuple[tuple[str, ...], Callable[[dict], bool], Callable, str]] = {
    "chevron": (("sequence",), lambda d: 3 <= len(d["items"]) <= 6, draw_chevron, "가로 셰브런 단계 + 단계별 설명"),
    "steps": (("sequence", "cause"), lambda d: 2 <= len(d["items"]) <= 7, draw_steps, "세로 번호 단계(스파인) + 설명"),
    "timeline": (("sequence",), lambda d: 3 <= len(d["items"]) <= 7 and sum(bool(i.get("period")) for i in d["items"]) * 2 >= len(d["items"]),
                 draw_timeline, "시간축 + 시점 마일스톤"),
    "cards": (("parallel", "comparison", "cause", "quantity"), lambda d: 2 <= len(d["items"]) <= 6 and all(_desc_lines(i) for i in d["items"]), draw_cards, "번호 카드 그리드"),
    "table": (RELATIONS, lambda d: 2 <= len(d["items"]) <= 9, draw_table, "표(구분 × 내용, 비교 2열)"),
    "hub": (("parallel",), lambda d: 3 <= len(d["items"]) <= 6, draw_hub, "중심 개념 + 구성 요소(프레임워크)"),
    "tree": (("hierarchy", "cause"), lambda d: len(_groups(d["items"])) >= 2 and len(d["items"]) <= 10, draw_tree, "트리(상위 → 그룹 → 항목)"),
    "layers": (("hierarchy",), lambda d: 2 <= len(_groups(d["items"])) <= 4 and max(len(m) for _, m in _groups(d["items"])) <= 4,
               draw_layers, "층 구조(그룹별 띠)"),
    "two_column": (("comparison",), lambda d: bool(d.get("columns")) and all("a" in i and "b" in i for i in d["items"]) and len(d["items"]) <= 6,
                   draw_two_column, "현행 → 목표 2열 대비"),
    "matrix": (("matrix",), lambda d: all("x" in i and "y" in i for i in d["items"]) and len(d["items"]) <= 10, draw_matrix,
               "2×2 매트릭스 + 범례"),
    "bars": (("quantity", "matrix"), lambda d: all(i.get("value") is not None or ("x" in i and "y" in i) for i in d["items"]) and len(d["items"]) <= 8,
             draw_bars, "가로 막대(크기 비교)"),
    "kpi": (("quantity",), lambda d: all(i.get("value") is not None for i in d["items"]) and len(d["items"]) <= 4, draw_kpi,
            "큰 숫자 카드"),
    "chain": (("cause",), lambda d: 2 <= len(d["items"]) <= 5, draw_chain, "원인 → 영향 → 결과 체인"),
}

PREFERENCE = {
    "sequence": ["chevron", "steps", "timeline", "table"],
    "parallel": ["cards", "hub", "table"],
    "hierarchy": ["tree", "layers", "table"],
    "comparison": ["two_column", "table", "cards"],
    "matrix": ["matrix", "bars", "table"],
    "quantity": ["bars", "kpi", "table", "cards"],
    "cause": ["chain", "tree", "steps", "table"],
}
# When the text is long, prefer forms with wide text cells.
LONG_TEXT_FIRST = {"sequence": ["steps", "chevron", "table"], "parallel": ["table", "cards", "hub"]}


# ---------------------------------------------------------------------------
# Inference and ranking
# ---------------------------------------------------------------------------

def infer_relation(data: dict[str, Any]) -> tuple[str, str]:
    items = data.get("items", [])
    rel = data.get("relation", "auto")
    if rel in RELATIONS:
        return rel, "지정"
    if items and all("x" in i and "y" in i for i in items):
        return "matrix", "모든 항목에 x·y 점수"
    if items and data.get("columns") and all("a" in i and "b" in i for i in items):
        return "comparison", "항목마다 두 열 값(a·b)"
    if items and all(i.get("value") is not None for i in items):
        return "quantity", "모든 항목에 수치"
    if items and len({i.get("group", "") for i in items}) >= 2 and all(i.get("group") for i in items):
        return "hierarchy", "항목에 상위 그룹"
    text = " ".join(f"{i.get('label', '')} {_desc_lines(i)}" for i in items) + " " + data.get("governing", "")
    if sum(bool(i.get("period")) for i in items) * 2 >= max(1, len(items)) or sum(bool(ORDINAL.match(i.get("label", ""))) for i in items) >= 2 \
            or re.search(r"단계|절차|순서|프로세스|로드맵|추진\s?일정", data.get("title", "") + data.get("governing", "")):
        return "sequence", "시점·단계 번호·절차어"
    if CAUSE_WORDS.search(data.get("title", "") + data.get("governing", "")) and len(items) <= 5:
        return "cause", "원인·영향어"
    return "parallel", "순서·수치·위계 표지 없음"


def _text_load(data: dict[str, Any]) -> float:
    items = data.get("items", [])
    return sum(len(_desc_lines(i)) for i in items) / max(1, len(items))


def recommend(data: dict[str, Any], count: int = 3) -> dict[str, Any]:
    rel, why = infer_relation(data)
    order = list(PREFERENCE[rel])
    if _text_load(data) > 45 and rel in LONG_TEXT_FIRST:
        order = LONG_TEXT_FIRST[rel] + [f for f in order if f not in LONG_TEXT_FIRST[rel]]
    order += [f for f in ("table", "cards", "steps") if f not in order]
    ranked, skipped = [], []
    for f in order:
        rels, ok, _, desc = FORMS[f]
        try:
            feasible = ok(data)
        except (KeyError, ValueError, TypeError):
            feasible = False
        (ranked if feasible else skipped).append({"form": f, "desc": desc, "fits_relation": rel in rels})
    return {"relation": rel, "relation_ko": RELATION_KO[rel], "reason": why, "candidates": ranked[:count],
            "skipped": [s["form"] for s in skipped]}


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------

def check(data: dict[str, Any]) -> list[str]:
    errors = []
    items = data.get("items")
    if not isinstance(items, list) or len(items) < 2:
        errors.append("items는 2개 이상의 목록이어야 합니다")
        return errors
    for k, it in enumerate(items, 1):
        if not str(it.get("label", "")).strip():
            errors.append(f"items[{k}]에 label이 없습니다")
        if it.get("value") is not None and not isinstance(it["value"], (int, float)):
            errors.append(f"items[{k}].value는 숫자여야 합니다")
    if data.get("relation", "auto") not in RELATIONS + ("auto",):
        errors.append(f"relation은 auto 또는 {', '.join(RELATIONS)}")
    return errors


GOVERNING_SENTENCE = re.compile(r"(?<=[가-힣)\]%])[.!?]\s+(?=\S)")
GOVERNING_MODES = {"one": (1, 1, 2), "two": (2, 2, 2), "multi": (3, 4, 5)}  # min·max sentences, max lines
GOVERNING_PITCH = 1.4  # line pitch in em


def governing_lines(root: ET.Element, data: dict[str, Any]) -> tuple[list[list[tuple[str, bool]]], float]:
    """Lines of the governing message as (text, bold) runs, and the height the lines
    after the first add. Three modes (content-principles-v32 §4.4): one sentence (up to
    two lines), two sentences (one per line), several sentences (a paragraph whose first
    sentence is the conclusion; the body below is the diagram)."""
    raw = data.get("governing")
    carrier = next((t for t in root.iter(f"{{{SVG_NS}}}text")
                    if (t.get("id") or "").endswith("key-message-carrier")), None)
    if not raw or carrier is None:
        return [], 0.0
    sents = [str(s).strip(" .") for s in raw] if isinstance(raw, list) else \
        [s.strip(" .") for s in GOVERNING_SENTENCE.split(str(raw))]
    sents = [s for s in sents if s]
    mode = "one" if len(sents) == 1 else "two" if len(sents) == 2 else "multi"
    declared = data.get("governing_mode")
    low, high, max_lines = GOVERNING_MODES[mode]
    if declared and declared != mode:
        raise DiagramError(f"governing_mode {declared!r}인데 문장이 {len(sents)}개입니다(one 1 · two 2 · multi 3~4)")
    if len(sents) > high:
        raise DiagramError(f"거버닝은 최대 {high}문장입니다({len(sents)}문장) — 넘는 내용은 items로 옮기세요")
    size = float(carrier.get("font-size", "22"))
    bold = carrier.get("font-weight", "400") in ("700", "bold")
    holder = next((g for g in root.iter(f"{{{SVG_NS}}}g") if carrier in list(g)), None)
    bounds = (holder.get("data-pptx-placeholder-bounds") if holder is not None else None) or "0 0 900 0"
    width = float(bounds.split()[2]) - 8
    if mode == "one":
        # _even keeps a lone last word ("…커지고 / 있습니다") from standing alone on the second line.
        broken = _even(sents[0], size, width, bold)
        lines = [[(ln, bold)] for ln in (broken if len(broken) <= max_lines else wrap(sents[0], size, width, bold, max_lines))]
    elif mode == "two":
        lines = [[(ln, bold)] for s in sents for ln in wrap(s + ".", size, width, bold, 2)]  # over two lines → error below
    else:
        head = sents[0] + "."
        flow = wrap(" ".join(s + "." for s in sents), size, width, bold, max_lines + 1)
        lines, left = [], len(head.replace(" ", ""))
        for ln in flow:  # the conclusion stays bold, the sentences after it are regular
            cut = used = 0
            while cut < len(ln) and used < left:
                used += ln[cut] != " "
                cut += 1
            left -= used
            runs = [(ln[:cut], True), (ln[cut:], False)]
            lines.append([(t, b) for t, b in runs if t.strip()])
    if len(lines) > max_lines:
        raise DiagramError(f"거버닝이 {len(lines)}줄입니다({mode} 최대 {max_lines}줄) — 문장을 줄이세요")
    return lines, round((len(lines) - 1) * size * GOVERNING_PITCH, 2)


def set_governing(root: ET.Element, lines: list[list[tuple[str, bool]]], extra: float, flat: bool) -> None:
    """Write the governing lines into the key-message carrier and grow its slot: the
    placeholder bounds, the lecture governing box and the business rule move with it.
    A flat deck has no layout, so the box and the rule themselves change; a structured
    deck keeps them in the layout (same on every slide) and gets a slide-level cover."""
    carrier = next(t for t in root.iter(f"{{{SVG_NS}}}text")
                   if (t.get("id") or "").endswith("key-message-carrier"))
    size = float(carrier.get("font-size", "22"))
    for ch in list(carrier):
        carrier.remove(ch)
    carrier.text = None
    for k, runs in enumerate(lines):
        for j, (text, bold) in enumerate(runs):
            attrs = {}
            if j == 0:
                attrs["x"] = carrier.get("x", "0")
                if k:
                    attrs["dy"] = f"{size * GOVERNING_PITCH:.2f}"
            if bold != (carrier.get("font-weight", "400") in ("700", "bold")):
                attrs["font-weight"] = "700" if bold else "400"
            ET.SubElement(carrier, f"{{{SVG_NS}}}tspan", attrs).text = text
    if not extra:
        return
    parents = {ch: p for p in root.iter() for ch in p}
    holder = parents[carrier]
    bounds = holder.get("data-pptx-placeholder-bounds")
    if bounds:
        x, y, w, h = (float(v) for v in bounds.split())
        holder.set("data-pptx-placeholder-bounds", f"{x:g} {y:g} {w:g} {h + extra:g}")
    box = next((el for el in root.iter() if el.get("id") == "governing-box"), None)
    rule = next((el for el in root.iter() if el.get("id") == "governing-rule"), None)
    at = list(parents[holder]).index(holder)
    if flat:
        if box is not None:
            box.set("height", f"{float(box.get('height', '0')) + extra:g}")
        if rule is not None:
            for key in ("y1", "y2"):
                rule.set(key, f"{float(rule.get(key, '0')) + extra:g}")
        return
    if box is not None:  # the layout keeps the one-line box: a taller copy on the slide covers it
        tall = ET.Element(box.tag, {k: v for k, v in box.attrib.items() if not k.startswith("data-pptx")})
        tall.set("id", "governing-box-tall")
        tall.set("height", f"{float(box.get('height', '0')) + extra:g}")
        parents[holder].insert(at, tall)
    if rule is not None:  # the layout rule would cross the second line: cover it and redraw it lower
        y = float(rule.get("y1", "0"))
        cover = ET.Element(f"{{{SVG_NS}}}rect", {
            "id": "governing-rule-cover", "x": rule.get("x1", "0"), "y": f"{y - 1:g}",
            "width": f"{float(rule.get('x2', '0')) - float(rule.get('x1', '0')):g}", "height": "2",
            "fill": "#FFFFFF"})
        moved = ET.Element(rule.tag, {k: v for k, v in rule.attrib.items() if not k.startswith("data-pptx")})
        moved.set("id", "governing-rule-moved")
        moved.set("y1", f"{y + extra:g}")
        moved.set("y2", f"{y + extra:g}")
        parents[holder].insert(at, moved)
        parents[holder].insert(at, cover)


def build_one(data: dict[str, Any], form: str, family: str, base: Optional[Path], mode: str,
              near: Optional[Path] = None, draw: Optional[Callable] = None) -> tuple[str, list[str]]:
    """Draw one page. An item's optional ``more`` lines are added only while its boxes are thin.

    The same content fills a 13:9 page and leaves a 16:9 page half empty, so an author can
    rank extra evidence lines under ``more``: they are appended one round at a time, and a
    round that overflows or clips is dropped again. A before/after item (``a``·``b``, no
    ``desc``) takes ``[a line, b line]`` pairs.
    """
    svg, warnings, fit = _build_page(data, form, family, base, mode, near, draw)
    items = data.get("items") if isinstance(data.get("items"), list) else []
    spare = max([len(it.get("more") or []) for it in items if isinstance(it, dict)] + [0])

    def with_more(it: Any, k: int) -> Any:
        if not isinstance(it, dict) or not it.get("more"):
            return it
        extra = it["more"][:k]
        if it.get("a") and it.get("b") and not it.get("desc"):
            pairs = [e for e in extra if isinstance(e, (list, tuple)) and len(e) == 2]
            return dict(it, a="\n".join([str(it["a"])] + [str(e[0]) for e in pairs]),
                        b="\n".join([str(it["b"])] + [str(e[1]) for e in pairs]))
        return dict(it, desc=_paras(it.get("desc", "")) + [str(e) for e in extra if isinstance(e, str)])

    for k in range(1, spare + 1):
        if not fit.thin:
            break
        fuller = dict(data, items=[with_more(it, k) for it in items])
        svg2, warnings2, fit2 = _build_page(fuller, form, family, base, mode, near, draw)
        if fit2.clipped or fit2.notes:
            break
        svg, warnings, fit = svg2, warnings2, fit2
    return svg, warnings


def _build_page(data: dict[str, Any], form: str, family: str, base: Optional[Path], mode: str,
                near: Optional[Path] = None, draw: Optional[Callable] = None) -> tuple[str, list[str], Fit]:
    if family not in FAMILIES:
        raise DiagramError(f"unknown family {family!r}; use one of {sorted(FAMILIES)}")
    base = base or find_template(family, content_template(family, near), near)
    ET.register_namespace("", SVG_NS)
    ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
    root = ET.parse(str(base)).getroot()
    area = parent = None
    for p in root.iter():
        for ch in list(p):
            if ch.get("id") in ("content-area", "report-diagram"):
                area, parent = ch, p
                break
        if area is not None:
            break
    fam = FAMILIES[family]
    if area is None or parent is None:
        # A drawn deck page as base: keep its chrome, redraw only the body between governing and source.
        area, parent, (X, Y, W, H), fam = _page_zone(root, fam, base)
        gov_lines, gov_extra = [], 0.0
    else:
        X, Y, W, H = prepare_body(root, area, family)
        # Governing modes: every line after the first pushes the body down by one line pitch.
        gov_lines, gov_extra = governing_lines(root, data)
        Y, H = Y + gov_extra, H - gov_extra
    cv = Canvas(fam, "content-diagram")
    fit = Fit()
    # Native tables carry the form name (data-diagram-table): QA S05 counts a table that is part
    # of a diagram form as a diagram, and the plain "table" form as a bare table.
    fit.form = form
    box = (X, Y, W, H)
    (draw or FORMS[form][2])(cv, data, box, fit)
    fragment = ET.fromstring(f'<svg xmlns="{SVG_NS}">{cv.svg(form)}</svg>')[0]
    idx = list(parent).index(area)
    parent.remove(area)
    parent.insert(idx, fragment)
    root.set("data-content-diagram", form)
    _fill_placeholder(root, "content-title", data.get("title"))
    if len(gov_lines) > 1:
        set_governing(root, gov_lines, gov_extra, mode == "flat")
    else:
        gov = data.get("governing")
        _fill_placeholder(root, "key-message", " ".join(gov) if isinstance(gov, list) else gov)
        if family in ("innergen_business", "innergen_lecture"):
            apply_governing_emphasis(root, data.get("governing_emphasis", []))
    _fill_placeholder(root, "source-note", data.get("source", ""))
    _fill_placeholder(root, "footer-section", data.get("section", ""))
    _fill_placeholder(root, "page-number", str(data.get("page", "")))
    if mode == "flat":
        _flatten_structure(root)
    warnings = [f"글자가 잘림: '{c}…'" for c in fit.clipped]
    warnings += fit.notes + fit.thin
    small = FAMILIES[family]["min_px"]
    for el in root.iter(f"{{{SVG_NS}}}text"):
        try:
            if 0 < float(el.get("font-size", "99")) < small - 0.01:
                warnings.append(f"글자 {el.get('font-size')}px < {small}px")
                break
        except ValueError:
            pass
    return ET.tostring(root, encoding="unicode"), warnings, fit


CHROME_IDS = re.compile(r"^(header|title|page-title|content-title|governing|key-message|source|source-note|footer|"
                        r"page-number|footer-section|logo|background|bg)", re.I)


def _bottom(el: ET.Element) -> float:
    ys = [0.0]
    for e in el.iter():
        try:
            if e.get("height") and e.get("y") is not None:
                ys.append(float(e.get("y") or 0) + float(e.get("height") or 0))
            elif e.tag.endswith("text") and e.get("y"):
                ys.append(float(e.get("y") or 0) + float(e.get("font-size") or 12) * 0.3)
        except ValueError:
            pass
    return max(ys)


def _top(el: ET.Element) -> float:
    ys = []
    for e in el.iter():
        try:
            if e.tag.endswith("text") and e.get("y"):
                ys.append(float(e.get("y") or 0) - float(e.get("font-size") or 12))
            elif e.get("y") is not None and e.get("height"):
                ys.append(float(e.get("y") or 0))
        except ValueError:
            pass
    return min(ys) if ys else 1e9


def _page_zone(root: ET.Element, fam: dict[str, Any], base: Path):
    """Body zone of a hand-drawn page: below header/governing, above source/footer."""
    vb = (root.get("viewBox") or "0 0 960 540").split()
    cw, ch = float(vb[2]), float(vb[3])
    kept = [c for c in list(root) if CHROME_IDS.match(c.get("id") or "") or
            (c.get("id") is None and c.tag.endswith("rect") and float(c.get("width") or 0) >= cw - 1)]
    if not any(re.match(r"governing|key-message", c.get("id") or "") for c in kept):
        raise DiagramError(f"{base.name}: no content-area placeholder and no governing group to anchor the body")
    heads = [c for c in kept if re.match(r"header|title|page-title|content-title|governing|key-message", c.get("id") or "")]
    tails = [c for c in kept if re.match(r"source|footer|page-number", c.get("id") or "")]
    gov = next(c for c in kept if re.match(r"governing|key-message", c.get("id") or ""))
    xs = [float(e.get("x") or 0) for e in gov.iter() if e.get("x") is not None]
    left = min(xs) if xs else 34.0
    top = max(_bottom(c) for c in heads) + 18
    bottom = min((_top(c) for c in tails), default=ch - 40) - 14
    for c in list(root):
        if c not in kept:
            root.remove(c)
    idx = min((list(root).index(c) for c in tails), default=len(root))
    holder = ET.Element(f"{{{SVG_NS}}}g", {"id": "content-area"})
    root.insert(idx, holder)
    fam = _lock_tokens(dict(fam), base)
    if root.get("font-family") and not fam.get("_locked_font"):
        fam["font"] = root.get("font-family")
    return holder, root, (left, top, cw - 2 * left, bottom - top), fam


def _lock_tokens(fam: dict[str, Any], base: Path) -> dict[str, Any]:
    """A drawn deck keeps its own palette and type sizes: read the project's spec_lock.md."""
    lock = next((d / "spec_lock.md" for d in list(base.resolve().parents)[:5] if (d / "spec_lock.md").is_file()), None)
    if lock is None:
        return fam
    fam = dict(fam)
    vals = dict(re.findall(r"^-\s*([a-z_]+):\s*(.+?)\s*$", lock.read_text(encoding="utf-8"), re.M))
    hexes = {k: v for k, v in vals.items() if re.fullmatch(r"#[0-9A-Fa-f]{6}", v)}
    # Only locked colors (qaqc C07): greys and panel stand in for the tint ramp.
    navy = hexes.get("primary", fam["navy"])
    panel = hexes.get("panel", fam["panel"])
    border = hexes.get("border", fam["rule"])
    grey = hexes.get("text_secondary", fam["muted"])
    fam.update(navy=navy, accent=hexes.get("accent", navy), light=border, mid=border, panel=panel, zebra=panel,
               pale=panel, rule=border, neutral=grey, muted=grey, text=hexes.get("text", fam["text"]),
               ramp=[panel, border, grey, navy, navy])
    try:
        small = float(vals.get("note") or vals.get("annotation") or fam["ladder"][0])
        body = float(vals.get("body") or fam["ladder"][1])
        head = float(vals.get("subheading") or fam["ladder"][2])
        fam["ladder"] = (small, body, head)
        fam["min_px"] = float(vals.get("source") or fam["min_px"])
    except ValueError:
        pass
    if vals.get("font_family"):
        fam["font"], fam["_locked_font"] = vals["font_family"], True
    return fam


ARROW = re.compile(r"\s*→\s*")


def arrows(svg: Path, family: str, group_id: str, accent: str = "", out: Optional[Path] = None) -> Path:
    """Replace a one-line text flow ('A → B → C') in a drawn page with native chevron steps in the same place.
    A band (one rect holding only this line) becomes the strip itself; inside a panel the strip takes the
    line's height. `accent` names the one step to highlight (the decision point)."""
    ET.register_namespace("", SVG_NS)
    ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
    tree = ET.parse(str(svg))
    root = tree.getroot()
    group = next((g for g in root.iter() if g.get("id") == group_id), None)
    if group is None:
        raise DiagramError(f"no element id={group_id!r} in {svg.name}")
    texts = list(group.iter(f"{{{SVG_NS}}}text"))
    line = next((t for t in texts if "".join(t.itertext()).count("→") >= 2), None)
    if line is None:
        raise DiagramError(f"no text with two or more '→' in #{group_id}")
    labels = [x for x in ARROW.split("".join(line.itertext()).strip()) if x]
    size, x0, base = float(line.get("font-size", "16")), float(line.get("x", "0")), float(line.get("y", "0"))
    fam = _lock_tokens(FAMILIES[family], svg)
    rect = next((r for r in group if r.tag == f"{{{SVG_NS}}}rect"), None)
    band = rect is not None and len(texts) == 1
    if band:
        X, Y, W, H = (float(rect.get(k)) for k in ("x", "y", "width", "height"))
        group.remove(rect)
    else:
        vb = [float(v) for v in root.get("viewBox", "0 0 1040 720").split()]
        right = (float(rect.get("x")) + float(rect.get("width")) - (x0 - float(rect.get("x")))
                 if rect is not None else vb[2] - x0)
        H = size * 1.75
        X, Y, W = x0, base - size * 0.35 - H / 2, right - x0
        # The strip is taller than the text line: push later lines down and grow the panel to match.
        push = H - size * 1.2 + size * 0.5
        for t in texts:
            if t is not line and float(t.get("y", "0")) > base:
                t.set("y", f"{float(t.get('y', '0')) + push:g}")
        Y += push * 0.4
        if rect is not None:
            bottom = float(rect.get("y", "0")) + float(rect.get("height", "0"))
            rect.set("height", f"{float(rect.get('height', '0')) + push:g}")
            # Body text after the panel moves with it; the source and footer stay put.
            for top in list(root)[list(root).index(group) + 1:] if group in list(root) else []:
                if CHROME_IDS.match(top.get("id", "")):
                    continue
                for el in top.iter():
                    if el.get("y") and float(el.get("y", "0")) > bottom:
                        el.set("y", f"{float(el.get('y', '0')) + push:g}")
    n = len(labels)
    gap = size * 0.2
    cw = (W - gap * (n - 1)) / n
    tip = min(H * 0.32, cw * 0.12)
    room = cw - tip * 2 - size * 0.4
    fs = size
    while fs > fam["min_px"] and max(text_width(t, fs, True) for t in labels) > room:
        fs -= 0.5
    cv = Canvas(fam, f"{group_id}-flow")
    for i, lab in enumerate(labels):
        x = X + i * (cw + gap)
        pts = [(x, Y), (x + cw - tip, Y), (x + cw, Y + H / 2), (x + cw - tip, Y + H), (x, Y + H)]
        if i:
            pts.append((x + tip, Y + H / 2))
        if accent and accent in lab:
            fill, ink, stroke = fam["accent"], fam["white"], None
        elif band:
            fill, ink, stroke = fam["navy"], fam["white"], None
        else:
            fill, ink, stroke = fam["white"], fam["navy"], fam["navy"]
        cv.poly("step", pts, fill, stroke=stroke)
        cx = x + (cw - (0 if i else tip)) / 2 + (tip / 2 if i else 0)
        cv.text_block("step-label", cx, Y, fit_one(lab, fs, room), fs, H, fill=ink, bold=True, anchor="middle")
    frag = ET.fromstring(f'<svg xmlns="{SVG_NS}">{cv.svg("flow-strip")}</svg>')[0]
    parent = next(p for p in group.iter() if line in list(p))
    idx = list(parent).index(line)
    parent.remove(line)
    parent.insert(idx, frag)
    target = out or svg
    tree.write(str(target), encoding="unicode")
    return target


def fit_one(text: str, size: float, width: float) -> list[str]:
    return wrap(text, size, width, bold=True, max_lines=1)


def build_variants(data: dict[str, Any], family: str, out: Path, count: int, forms: Optional[list[str]],
                   base: Optional[Path], mode: str) -> dict[str, Any]:
    rec = recommend(data, count=len(FORMS))
    chosen = forms or [c["form"] for c in rec["candidates"]]
    out.mkdir(parents=True, exist_ok=True)
    results = []
    for form in chosen:
        if form not in FORMS:
            raise DiagramError(f"unknown form {form!r}; use one of {sorted(FORMS)}")
        svg, warnings = build_one(data, form, family, base, mode, near=out)
        results.append({"form": form, "svg": svg, "warnings": warnings,
                        "fits_relation": rec["relation"] in FORMS[form][0], "desc": FORMS[form][3]})
        if len([r for r in results if not r["warnings"]]) >= count and not forms:
            break
    # A variant that clips text drops behind those that fit; keep the relation order otherwise.
    results.sort(key=lambda r: (bool(r["warnings"]), not r["fits_relation"]))
    results = results[:count]
    for old in out.glob("v*_*.svg"):
        old.unlink()
    index = []
    for i, r in enumerate(results, 1):
        path = out / f"v{i}_{r['form']}.svg"
        path.write_text(r["svg"], encoding="utf-8")
        _copy_chrome_images(r["svg"], base or find_template(family, content_template(family, out), out), path)
        index.append({"rank": i, "form": r["form"], "file": path.name, "desc": r["desc"],
                      "fits_relation": r["fits_relation"], "warnings": r["warnings"]})
    summary = {"title": data.get("title", ""), "page": data.get("page"), "family": family, "relation": rec["relation"],
               "relation_ko": rec["relation_ko"], "reason": rec["reason"], "recommended": index[0]["file"] if index else None,
               "variants": index}
    (out / "variants.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "variants.html").write_text(_compare_html(summary, out), encoding="utf-8")
    return summary


def _compare_html(summary: dict[str, Any], out: Path) -> str:
    cards = []
    for v in summary["variants"]:
        warn = "".join(f"<li>{html.escape(w)}</li>" for w in v["warnings"]) or "<li>잘림 없음</li>"
        tag = "추천" if v["rank"] == 1 else f"후보 {v['rank']}"
        cards.append(f'<figure><figcaption><b>{tag} · {html.escape(v["form"])}</b> — {html.escape(v["desc"])}'
                     f'<ul>{warn}</ul></figcaption><img src="{html.escape(v["file"])}" alt="{html.escape(v["form"])}"></figure>')
    return (f'<!doctype html><meta charset="utf-8"><title>{html.escape(summary["title"])} — 도식 후보</title>'
            '<style>body{font-family:"Malgun Gothic",sans-serif;margin:16px;background:#f5f6f8}'
            'figure{background:#fff;margin:0 0 16px;padding:12px;border:1px solid #ddd}img{width:100%;max-width:960px;display:block;border:1px solid #eee}'
            'figcaption{margin-bottom:8px}ul{margin:4px 0 0 18px;color:#666;font-size:13px}</style>'
            f'<h1 style="font-size:18px">{html.escape(summary["title"])}</h1>'
            f'<p>관계: {summary["relation_ko"]} ({html.escape(summary["reason"])}) · 고르기: '
            f'<code>content_diagrams.py pick {html.escape(str(out))} &lt;번호&gt; -o &lt;svg_output/NN_이름.svg&gt;</code></p>'
            + "".join(cards))


def pick(out: Path, which: str, target: Path) -> Path:
    summary = json.loads((out / "variants.json").read_text(encoding="utf-8"))
    match = next((v for v in summary["variants"] if str(v["rank"]) == which or v["form"] == which), None)
    if match is None:
        raise DiagramError(f"no variant {which!r} in {out}")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(out / match["file"], target)
    no = re.match(r"(\d{1,3})_", target.name)
    if no and not summary.get("page"):  # number the page from its deck position
        ET.register_namespace("", SVG_NS)
        ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
        tree = ET.parse(str(target))
        _fill_placeholder(tree.getroot(), "page-number", str(int(no.group(1))))
        tree.write(str(target), encoding="unicode")
    summary["picked"] = {"rank": match["rank"], "form": match["form"], "target": str(target)}
    (out / "variants.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for href in re.findall(r'(?:xlink:)?href="(?!data:|https?:)([^"]+)"', (out / match["file"]).read_text(encoding="utf-8")):
        src, dst = (out / href).resolve(), (target.parent / href).resolve()
        if src.is_file() and not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
    return target


# ---------------------------------------------------------------------------
# Plan: which pages get alternatives
# ---------------------------------------------------------------------------

KEY_TITLE = re.compile(r"전략|방안|방향|결과|로드맵|프레임워크|체계|진단|과제|요약|절차|프로세스|구조|모델|추진|개선|시사점|대응|범위|방법")
FLOW_CUE = re.compile(r"\d+\s*[–~-]\s*\d+\s*주|\d+\s*주\s*차|\d단계|WP\s?\d|Phase\s?\d|STEP\s?\d", re.I)
DRAWN = re.compile(r"chevron|gantt|timeline|matrix|tree|waterfall|macc|wedge|heatmap|radar|raci|kpi|chart|nine-box|scqa")


def plan(pages: list[Any], max_pages: int) -> list[dict[str, Any]]:
    """Score body pages for diagram alternatives. `pages` are innergen_story_check.StoryPage."""
    content = [p for p in pages if p.role == "content"]
    if not content:
        return []
    closing = {p.index for p in content[-3:]}
    seen_chapter: set[str] = set()
    rows = []
    for p in content:
        score, why = 0, []
        chap = re.match(r"^\s*([ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]+|[IVX]{1,4}|\d{1,2})\.", p.title)
        if chap and chap.group(1) not in seen_chapter:
            seen_chapter.add(chap.group(1))
            score += 2
            why.append("장 첫 장표")
        if re.search(r"\d", p.governing):
            score += 2
            why.append("거버닝 수치")
        n_items = len([b for b in p.body if 4 <= len(b) <= 160])
        if n_items >= 6:
            score += 3
            why.append(f"본문 {n_items}줄(내용 많음)")
        elif n_items >= 4:
            score += 1
        if KEY_TITLE.search(p.title + " " + p.governing):
            score += 2
            why.append("핵심 주제어")
        if p.index in closing:
            score += 2
            why.append("마무리")
        flow = sum(bool(ORDINAL.match(b) or "→" in b or FLOW_CUE.search(b)) for b in p.body)
        if DRAWN.search(p.layout):
            score -= 2
            why.append("이미 전용 도식")
        elif flow >= 2:
            score += min(5, 1 + flow // 2)
            why.append(f"순서·흐름을 글로만 표현({flow}줄)")
        rows.append({"page": p.index, "title": p.title, "score": score, "why": why})
    limit = len(rows) if max_pages >= 999 else max(2, min(max_pages, math.ceil(len(content) * 0.25)))
    top = sorted(rows, key=lambda r: (-r["score"], r["page"]))[:limit]
    return sorted(top, key=lambda r: r["page"])


# ---------------------------------------------------------------------------
# Select: "여러 도식 후보 보기" checkboxes on the TOC
# ---------------------------------------------------------------------------

SELECT_FILE = "diagram_select.md"
CHECK = re.compile(r"^(\s*)-\s*\[([ xX✓])\]\s*(.+)$")


def read_select(path: Path) -> set[int]:
    """Pages checked in the TOC checklist; a checked chapter selects all of its pages."""
    pages: set[int] = set()
    chapter_on = False
    for line in path.read_text(encoding="utf-8").splitlines():
        m = CHECK.match(line)
        if not m:
            continue
        on = m.group(2) != " "
        page = re.match(r"P(\d{1,3})\b", m.group(3))
        if not m.group(1) and not page:  # chapter line
            chapter_on = on
        elif page and (on or chapter_on):
            pages.add(int(page.group(1)))
    return pages


def write_select(project: Path, source: Path, recommended: dict[int, list[str]], checks: set[str]) -> Path:
    import toc_builder
    rows = toc_builder._page_rows(source)
    titles = {r["page"]: r["title"] for r in rows}
    chapters = toc_builder.chapters(rows)
    path = project / "analysis" / SELECT_FILE
    old = read_select(path) if path.exists() else set()
    lines = ["# 목차 — 여러 도식 후보 보기", "",
             "체크한 장·장표만 같은 내용을 도식 2–3개로 그려 비교합니다. 체크하지 않은 장표는 도식 1개(기본)로 둡니다.",
             "장을 체크하면 그 장의 본문 장표 전체가 대상입니다. ★는 중요도 추천(체크는 직접)입니다.",
             "체크 후: `content_diagrams.py plan <project>` → 대상 장표 목록(analysis/diagram_plan.md)", ""]
    for ch in chapters:
        key = {ch["no"], ch["name"], f"{ch['no']}.", f"{ch['no']}장"}
        ch_on = bool(key & checks)
        lines.append(f"- [{'x' if ch_on else ' '}] {ch['no']}. {ch['name']} ({ch['range']})")
        for pg in ch["pages"]:
            on = pg in old or f"P{pg:02d}" in checks or f"P{pg}" in checks
            star = f" ★ {', '.join(recommended[pg])}" if pg in recommended else ""
            lines.append(f"  - [{'x' if on else ' '}] P{pg:02d} {titles.get(pg, '')}{star}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Extract: draft content JSON from a drawn page
# ---------------------------------------------------------------------------

def extract(svg: Path) -> dict[str, Any]:
    import innergen_qaqc as qaqc
    page = qaqc.Page(svg, 0)
    texts = [t for t in page.texts if t["text"]]
    m = re.search(r'viewBox="[\d.\s-]*?([\d.]+)\s+([\d.]+)"', svg.read_text(encoding="utf-8")[:600])
    w, h = (float(m.group(1)), float(m.group(2))) if m else (960.0, 540.0)
    top = sorted((t for t in texts if t["y"] < h * 0.24), key=lambda t: (-t["size"], t["y"]))
    title = top[0]["text"] if top else ""
    governing = next((t["text"] for t in top[1:] if len(t["text"]) >= 12), "")
    source = next((t["text"] for t in texts if re.match(r"\s*(출처|Source)", t["text"])), "")
    body = [t for t in texts if t["text"] not in (title, governing, source) and h * 0.18 < t["y"] < h * 0.93
            and not re.search(r"page-number|footer|source", f"{t['id']} {t['group']}".lower())]
    body.sort(key=lambda t: (round(t["y"] / 4), t["x"]))
    items: list[dict[str, Any]] = []
    for t in body:
        txt = t["text"].strip()
        bold = str(t["weight"]) in ("700", "bold", "600")
        if (bold and len(txt) <= 40) or ORDINAL.match(txt) or not items:
            items.append({"label": ORDINAL.sub("", txt).strip() or txt, "desc": []})
        else:
            items[-1]["desc"].append(txt)
    items = [{"label": i["label"], "desc": " ".join(i["desc"])} for i in items if i["label"]]
    return {"title": title, "governing": governing, "source": source, "relation": "auto", "items": items,
            "_note": "초안: 굵은 짧은 줄·번호 줄을 label, 뒤따르는 줄을 desc로 묶었습니다. label은 명사구로 줄이고 desc는 한두 줄로 정리한 뒤 build 하세요."}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

EXAMPLES: dict[str, dict[str, Any]] = {
    "sequence": {
        "title": "Ⅱ. 추진방안 – 단계별 수행", "section": "Ⅱ. 추진방안", "relation": "auto",
        "governing": "진단부터 이관까지 5단계로 10주 안에 첫해 산정을 마감할 예정입니다",
        "source": "출처: GHG Protocol Corporate Standard(WRI·WBCSD, 2004)의 산정 절차를 바탕으로 작성한 예시",
        "items": [
            {"label": "경계 진단", "period": "1–2주",
             "desc": ["연결 재무제표와 배출 보고 경계를 법인 단위로 대조",
                      "지분율·운영통제 기준 차이를 목록으로 정리해 조직 경계 확정",
                      "차이가 큰 법인은 담당 부서 면담으로 사유 확인"]},
            {"label": "데이터 사전", "period": "2–3주", "gate": "범위·공수 재승인",
             "desc": ["배출원별 활동자료의 단위·주기·담당 부서를 한 장의 사전으로 정의",
                      "증빙 종류와 보관 위치를 함께 적어 검증 대응 기반 마련",
                      "사전 초안을 법인 담당자와 함께 검토해 빠진 배출원 보완"]},
            {"label": "시범 산정", "period": "4–5주",
             "desc": ["배출량 상위 3개 법인을 먼저 산정해 계수·산식의 적용 방식 점검",
                      "산정 결과를 전년 보고값과 비교해 차이 원인 확인",
                      "시범 결과로 사전과 산식을 고친 뒤 확산 범위 확정"]},
            {"label": "전 대상 확산", "period": "6–8주",
             "desc": ["확정한 사전과 산식을 나머지 법인에 동일하게 적용",
                      "법인별 입력 일정과 검토 담당자를 지정해 취합 지연 방지",
                      "주간 점검으로 미입력 법인과 오류 항목을 바로 조치"]},
            {"label": "마감·이관", "period": "9–10주",
             "desc": ["산정 보고서와 계산 파일을 검토·승인 이력과 함께 확정",
                      "담당자가 다음 해에 직접 수행하도록 절차서와 교육 제공",
                      "남은 개선 과제와 다음 해 일정을 함께 인계"]},
        ],
    },
    "parallel": {
        "title": "Ⅰ. 현황 – 공시 대응 과제", "section": "Ⅰ. 현황", "relation": "auto",
        "governing": "연결 공시 준비에는 경계·데이터·Scope 3·통제 4가지 과제가 동시에 필요합니다",
        "source": "출처: IFRS S2(ISSB, 2023)·GHG Protocol Corporate Standard(WRI·WBCSD, 2004)를 바탕으로 작성한 예시",
        "items": [
            {"label": "경계 정합",
             "desc": ["연결 재무제표의 종속기업과 배출량 보고 경계를 법인 단위로 대조",
                      "차이가 나는 법인은 사유와 처리 기준을 문서로 확정",
                      "지분율·운영통제 가운데 적용한 통합 기준을 공시 주석에 명시",
                      "인수·매각 법인은 편입 시점을 기록"],
             "more": ["경계 변경은 이사회 보고 대상에 포함",
                      "연결 범위가 바뀐 해에는 기준연도 수치 재산정"]},
            {"label": "데이터 체계",
             "desc": ["배출원별 활동자료의 단위·주기·담당 부서를 하나의 사전으로 통일",
                      "증빙 보관 위치를 함께 지정해 검증 요청에 바로 대응",
                      "추정값을 쓴 항목은 추정 방법과 대체 자료의 출처를 기록",
                      "분기마다 입력 현황을 점검"],
             "more": ["누락 자료는 마감 2주 전에 보완 요청",
                      "사업장별 입력 완료율을 월 단위로 집계"]},
            {"label": "Scope 3",
             "desc": ["15개 카테고리 가운데 중요 카테고리를 선별해 산정 범위 확정",
                      "협력사 자료와 2차 자료의 사용 기준을 구분해 적용",
                      "제외한 카테고리는 제외 사유를 적어 범위 판단의 근거 유지",
                      "범위 확대 계획을 연도별로 제시"],
             "more": ["산정 방법을 바꾸면 전년 수치도 재산정",
                      "협력사 응답률을 카테고리별로 관리"]},
            {"label": "내부 통제",
             "desc": ["입력·검토·승인 단계를 나누고 단계별 책임자를 지정",
                      "수정 이력을 남겨 공시 수치의 근거를 추적할 수 있게 관리",
                      "마감 전 전년 대비 증감이 큰 항목을 별도로 검토해 오류 차단",
                      "검증 지적 사항을 다음 해에 반영"],
             "more": ["통제 점검 결과를 감사위원회에 보고",
                      "공시 전 수치 변경은 승인 기록을 남김"]},
        ],
    },
    "hierarchy": {
        "title": "Ⅲ. 과업 구조", "section": "Ⅲ. 과업 구조", "relation": "auto",
        "governing": "범위·산정·운영 3대 과업을 7개 세부과업으로 나누어 수행합니다",
        "source": "출처: GHG Protocol Corporate Standard(WRI·WBCSD, 2004)의 산정 절차를 바탕으로 작성한 예시",
        "root": "연결 기준 GHG 산정",
        "items": [
            {"group": "범위", "label": "경계 대조", "desc": "연결 재무제표와 배출 보고 경계를 법인 단위로 비교", "more": ["차이가 나는 법인은 사유와 처리 기준을 문서로 남김"]},
            {"group": "범위", "label": "법인 목록 확정", "desc": "산정 대상 법인과 제외 사유를 목록으로 확정", "more": ["편입·제외 시점을 연도별로 기록"]},
            {"group": "산정", "label": "데이터 사전", "desc": "활동자료의 단위·주기·담당 부서를 정의", "more": ["증빙 보관 위치와 추정 방법을 함께 지정"]},
            {"group": "산정", "label": "Scope 1·2", "desc": "연료·전력 사용량에 배출계수를 적용해 산정", "more": ["계수 출처와 적용 연도를 산정 파일에 기록"]},
            {"group": "산정", "label": "Scope 3", "desc": "중요 카테고리를 선별해 가치사슬 배출량 산정", "more": ["제외한 카테고리는 제외 사유를 남김"]},
            {"group": "운영", "label": "검토·승인", "desc": "입력·검토·승인 단계별 책임자와 이력 관리", "more": ["마감 전 증감이 큰 항목을 별도로 검토"]},
            {"group": "운영", "label": "재수행 교육", "desc": "담당자가 다음 해에 직접 수행하도록 절차 교육", "more": ["산정 파일과 절차서를 함께 인계"]},
        ],
    },
    "comparison": {
        "title": "Ⅱ. 개선 방향 – 현행 대비 목표", "section": "Ⅱ. 개선 방향", "relation": "auto",
        "governing": "취합·계수·승인 3개 영역의 기준을 통일해 법인 간 수치 불일치를 줄일 예정입니다",
        "source": "출처: GHG Protocol Corporate Standard(WRI·WBCSD, 2004)의 품질관리 원칙을 바탕으로 작성한 예시",
        "columns": ["현행", "목표"],
        "items": [
            {"label": "취합", "a": "법인별 담당자가 서로 다른 양식의 엑셀을 메일로 제출하여 단위와 집계 기간이 법인마다 섞이고 취합 때마다 다시 환산함",
             "b": "공통 입력 양식과 데이터 사전으로 단위·집계 기간을 통일하고 분기별 제출 일정과 검토 담당자를 미리 고정",
             "more": [["누락·중복은 마감 직전에야 드러남", "제출 즉시 누락·중복을 점검해 보완 요청"],
                      ["담당자가 바뀌면 양식도 바뀜", "양식 변경은 데이터 사전 개정으로만 허용"]]},
            {"label": "계수", "a": "담당자가 해마다 배출계수를 직접 찾아 입력하여 같은 연료에도 법인마다 출처와 적용 연도가 제각각임",
             "b": "배출계수 목록을 한 곳에서 관리하고 출처·적용 연도·변경 이력을 함께 기록해 모든 법인이 같은 값을 사용",
             "more": [["계수가 바뀌어도 전년 수치는 그대로 둠", "계수가 바뀌면 전년 수치를 같은 기준으로 재산정"],
                      ["적용 근거를 파일마다 별도로 기재", "적용 근거를 목록 한 곳에서 확인"]]},
            {"label": "승인", "a": "최종 수치만 보고되어 누가 언제 무엇을 고쳤는지 확인하기 어렵고 검증 질의에 근거를 다시 찾아야 함",
             "b": "입력·검토·승인 단계를 나누고 단계별 책임자와 수정 이력을 보존해 공시 수치의 근거를 바로 제시",
             "more": [["승인 뒤 수정은 기록 없이 반영됨", "승인 뒤 수정은 사유와 승인자를 남겨야 반영"],
                      ["검증 대응 자료를 그때마다 새로 만듦", "검증 대응 자료를 승인 기록에서 바로 추출"]]},
        ],
    },
    "matrix": {
        "title": "Ⅳ. 개선과제 우선순위", "section": "Ⅳ. 개선과제", "relation": "auto",
        "governing": "효과가 크고 쉬운 3개 과제를 금년에 먼저 추진합니다",
        "source": "출처: 예시 데이터(과제 구분은 GHG Protocol Corporate Standard의 산정 절차 기준)",
        "axes": {"x": "실행 용이성", "y": "기대 효과"},
        "quadrants": ["중기 과제", "우선 추진", "보류", "빠른 개선"],
        "items": [
            {"label": "경계 대사표", "x": 4.5, "y": 4.6, "desc": "법인 목록과 보고 경계를 한 표로 대조", "more": ["차이 법인의 사유와 처리 기준을 함께 기록"]},
            {"label": "계수 관리", "x": 4, "y": 3.5, "desc": "배출계수의 출처·적용 연도를 한 곳에서 관리", "more": ["변경 이력을 남겨 전년 수치와 비교"]},
            {"label": "Scope 3 확대", "x": 2, "y": 4.2, "desc": "중요 카테고리부터 산정 범위를 단계적으로 확대", "more": ["협력사 자료 확보 일정에 맞춰 범위 조정"]},
            {"label": "시스템 연계", "x": 1.5, "y": 2.5, "desc": "설비·구매 데이터와 산정 파일을 자동 연결", "more": ["연계 전까지는 표준 양식으로 입력 유지"]},
            {"label": "승인 이력", "x": 3.8, "y": 4.1, "desc": "검토·승인 단계와 수정 이력을 기록", "more": ["공시 수치의 근거를 검증 질의에 바로 제시"]},
        ],
    },
    "quantity": {
        "title": "Ⅰ. 배출 현황 – Scope별 규모", "section": "Ⅰ. 배출 현황", "relation": "auto",
        "governing": "Scope 2가 전체의 78%를 차지해 전력 계약 관리가 감축의 핵심입니다",
        "source": "출처: 예시 데이터(Scope 구분은 GHG Protocol Corporate Standard 기준)",
        "unit": "천tCO2eq",
        "items": [
            {"label": "Scope 2", "value": 78, "desc": ["구매 전력·스팀 사용에 따른 간접 배출", "전력 계약 방식과 재생에너지 조달 비중에 따라 감축 폭 결정"],
             "more": ["사업장별 전력 사용량과 계약 만료 시점을 함께 관리", "배출계수는 지역 기준과 시장 기준을 나누어 기록",
                      "재생에너지 인증서는 발급 연도와 사용 연도를 맞춤", "자가발전분은 구매 전력과 구분해 집계"]},
            {"label": "Scope 3(산정분)", "value": 15, "desc": ["구매 원료·운송 등 가치사슬 배출 가운데 산정한 부분", "미산정 카테고리를 더하면 비중이 커질 수 있어 범위 확대 필요"],
             "more": ["협력사 자료와 2차 자료의 사용 비중을 카테고리별로 표시", "산정 범위를 넓힌 해에는 전년 수치와 비교 기준을 맞춤",
                      "카테고리별 산정 방법과 자료 출처를 한 표로 정리", "비중이 큰 협력사부터 1차 자료를 요청"]},
            {"label": "Scope 1", "value": 7, "desc": ["보일러·공정 등 사업장 내 연료 연소에 따른 직접 배출", "설비 효율 개선과 연료 전환으로 감축하며 투자 회수 기간 검토"],
             "more": ["연료별 사용량은 계량기와 구매 기록으로 교차 확인", "공정 배출은 원료 투입량 기준으로 별도 산정",
                      "비상 발전기·차량 등 소량 배출원도 목록에 포함", "설비 교체 계획과 감축 효과를 연도별로 연결"]},
        ],
    },
    "cause": {
        "title": "Ⅰ. 배경 – 데이터 품질 문제", "section": "Ⅰ. 배경", "relation": "auto",
        "governing": "취합 기준 부재가 수치 불일치로 이어져 공시 검증 리스크가 커집니다",
        "source": "출처: GHG Protocol Corporate Standard(WRI·WBCSD, 2004)의 품질관리 원칙을 바탕으로 작성한 예시",
        "items": [
            {"label": "취합 기준 부재",
             "desc": ["법인마다 활동자료의 단위와 집계 기간이 서로 달라 같은 항목도 값이 다르게 입력됨",
                      "증빙 보관 방식도 달라 원자료 확인에 시간이 걸림",
                      "담당자가 바뀌면 전년 입력 기준을 다시 확인해야 하여 같은 오류가 반복됨"],
             "more": ["입력 양식이 법인마다 달라 취합 담당자가 수작업으로 다시 맞춤",
                      "기준 문서가 없어 판단이 담당자 경험에 의존"]},
            {"label": "수치 불일치",
             "desc": ["연결 합계와 법인별 합이 맞지 않아 마감 때마다 수작업 조정이 반복됨",
                      "조정 사유가 남지 않아 다음 해에 같은 차이가 다시 발생",
                      "법인 간 내부거래와 중복 집계를 제때 가려내지 못해 연결 합계 전체의 신뢰도가 낮아짐"],
             "more": ["차이 원인을 찾는 데 마감 일정의 상당 부분을 사용",
                      "수정한 값이 법인 원장에 반영되지 않아 다음 분기에 다시 어긋남"]},
            {"label": "검증 리스크",
             "desc": ["제3자 검증에서 근거 자료 보완 요청이 늘어 일정이 지연됨",
                      "차이를 설명하지 못하면 한정 의견을 받을 가능성 확대",
                      "공시 이후에 수치를 정정하면 전년 비교와 감축 목표 이행 평가의 기준도 함께 흔들림"],
             "more": ["검증 기간이 길어지면 공시 일정 전체가 뒤로 밀림",
                      "같은 지적이 반복되면 내부통제 미비로 평가될 수 있음"]},
        ],
    },
}


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="INNerGEN content diagrams with alternatives.",
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("forms", help="list diagram forms")
    ex = sub.add_parser("example", help="print example content JSON")
    ex.add_argument("relation", choices=sorted(EXAMPLES))
    rc = sub.add_parser("recommend", help="infer relation and rank forms")
    rc.add_argument("data", type=Path)
    bd = sub.add_parser("build", help="draw 2-3 alternative slides")
    bd.add_argument("data", type=Path)
    bd.add_argument("--family", required=True, choices=sorted(FAMILIES))
    bd.add_argument("-o", "--out", type=Path, required=True, help="output folder for v1_*.svg … and variants.html")
    bd.add_argument("--count", type=int, default=3)
    bd.add_argument("--forms", default=None, help="comma list to force forms")
    bd.add_argument("--base", type=Path, default=None)
    bd.add_argument("--mode", choices=("auto", "structured", "flat"), default="auto")
    pk = sub.add_parser("pick", help="copy one variant into the deck")
    pk.add_argument("dir", type=Path)
    pk.add_argument("which", help="rank number or form name")
    pk.add_argument("-o", "--output", type=Path, required=True)
    sl = sub.add_parser("select", help="write the TOC checklist for 여러 도식 후보 보기")
    sl.add_argument("project", type=Path)
    sl.add_argument("--outline", type=Path, default=None)
    sl.add_argument("--check", default="", help="comma list to tick: chapter numbers (Ⅲ) or pages (P05)")
    pl = sub.add_parser("plan", help="list the checked pages that get alternatives")
    pl.add_argument("project", type=Path)
    pl.add_argument("--outline", type=Path, default=None)
    pl.add_argument("--max", type=int, default=6)
    pl.add_argument("--auto", action="store_true", help="ignore the checklist and use the importance ranking")
    ar = sub.add_parser("arrows", help="turn a text flow 'A → B → C' on a drawn page into native chevron steps")
    ar.add_argument("svg", type=Path)
    ar.add_argument("--group", required=True, help="id of the group that holds the arrow line")
    ar.add_argument("--family", default="innergen_lecture", choices=sorted(FAMILIES))
    ar.add_argument("--accent", default="", help="label (or part) of the one step to highlight")
    ar.add_argument("-o", "--output", type=Path, default=None)
    xt = sub.add_parser("extract", help="draft content JSON from a drawn page")
    xt.add_argument("svg", type=Path)
    return ap


def main(argv: Optional[list[str]] = None) -> int:
    configure_utf8_stdio()
    args = build_parser().parse_args(argv)
    if args.command == "forms":
        for name, (rels, _, _, desc) in FORMS.items():
            print(f"{name:11s} {', '.join(RELATION_KO[r] for r in rels):40s} {desc}")
        return 0
    if args.command == "example":
        print(json.dumps(EXAMPLES[args.relation], ensure_ascii=False, indent=2))
        return 0
    if args.command == "extract":
        print(json.dumps(extract(args.svg), ensure_ascii=False, indent=2))
        return 0
    if args.command == "arrows":
        try:
            t = arrows(args.svg, args.family, args.group, args.accent, args.output)
        except DiagramError as exc:
            print(f"ERROR  {exc}")
            return 1
        print(f"OK  {t}")
        return 0
    if args.command == "pick":
        try:
            t = pick(args.dir, args.which, args.output)
        except DiagramError as exc:
            print(f"ERROR  {exc}")
            return 1
        print(f"OK  {t}")
        return 0
    if args.command in ("plan", "select"):
        import innergen_story_check as story
        rules = json.loads(story.RULES_PATH.read_text(encoding="utf-8"))
        pages = story.pages_from_outline(args.outline) if args.outline else story.pages_from_project(args.project, rules)
        ranked = plan(pages, args.max if args.command == "plan" else 6)
        out = args.project / "analysis"
        sel_path = out / SELECT_FILE
        if args.command == "select":
            checks = {c.strip() for c in args.check.split(",") if c.strip()}
            path = write_select(args.project, args.outline or args.project, {r["page"]: r["why"] for r in ranked}, checks)
            print(path.read_text(encoding="utf-8"))
            print(f"[content_diagrams] 체크 {len(read_select(path))}장 → {path}")
            return 0
        if args.auto:
            rows, how = ranked, "중요도 순위(--auto)"
        elif sel_path.exists():
            chosen = read_select(sel_path)
            scored = {r["page"]: r for r in plan(pages, 999)} if chosen else {}
            by_index = {p.index: p for p in pages}
            rows = [scored.get(n) or {"page": n, "title": by_index[n].title if n in by_index else "", "score": 0, "why": []}
                    for n in sorted(chosen)]
            for r in rows:
                r["why"] = ["목차에서 체크"] + r["why"]
            how = f"목차 체크({sel_path.name})"
        else:
            rows, how = [], "체크리스트 없음"
            print(f"[content_diagrams] {SELECT_FILE}가 없습니다 — `content_diagrams.py select {args.project}`로 목차 체크리스트를 만드세요"
                  " (추천: " + ", ".join(f"P{r['page']:02d}" for r in ranked) + ")")
        out.mkdir(parents=True, exist_ok=True)
        md = ["# 도식 후보 대상 장표", "", f"선정: {how}. 여기 있는 장표만 도식 후보 3개를 만든다(content-diagrams-v33.md §3).", "",
              "| 장 | 제목 | 점수 | 이유 |", "|---|---|---|---|"]
        md += [f"| P{r['page']:02d} | {r['title']} | {r['score']} | {', '.join(r['why'])} |" for r in rows]
        (out / "diagram_plan.md").write_text("\n".join(md) + "\n", encoding="utf-8")
        (out / "diagram_plan.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        for r in rows:
            print(f"P{r['page']:02d}  {r['score']:>2}  {r['title'][:40]}  ({', '.join(r['why'])})")
        print(f"[content_diagrams] {len(rows)} page(s) → {out / 'diagram_plan.md'}")
        return 0
    data = json.loads(args.data.read_text(encoding="utf-8"))
    errors = check(data)
    for e in errors:
        print(f"ERROR  {e}")
    if errors:
        return 1
    if args.command == "recommend":
        print(json.dumps(recommend(data), ensure_ascii=False, indent=2))
        return 0
    forms = [f.strip() for f in args.forms.split(",")] if args.forms else None
    out = args.out
    mode = detect_mode(out / "x.svg") if args.mode == "auto" else args.mode
    if args.mode == "auto" and mode == "structured":
        mode = detect_mode(out.parent / "svg_output" / "x.svg")
    try:
        summary = build_variants(data, args.family, out, args.count, forms, args.base, mode)
    except DiagramError as exc:
        print(f"ERROR  {exc}")
        return 1
    print(f"관계: {summary['relation_ko']} ({summary['reason']})")
    for v in summary["variants"]:
        flag = "추천" if v["rank"] == 1 else f"후보{v['rank']}"
        warn = f"  ⚠ {'; '.join(v['warnings'])}" if v["warnings"] else ""
        print(f"  {flag}  {v['file']:22s} {v['desc']}{warn}")
    print(f"[content_diagrams] {len(summary['variants'])} variant(s) → {out / 'variants.html'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
