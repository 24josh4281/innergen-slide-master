#!/usr/bin/env python3
"""
PPT Master - INNerGEN QA/QC gate (uniformity + writing rules)

Checks a finished (or in-progress) SVG deck against the INNerGEN design rules
in docs/styles/innergen: family chrome geometry (v17/v22), governing grammar
(v11/v20, one line since v22), title system (v4/v5/v20), TOC ↔ chapter
consistency (v5/v20) and the TOC built as one native table (O03, ERROR), body tables drawn as loose
shapes without a native table payload (O04, WARN), structure and closing set per deck type (v20), minimum
text sizes (v18/v22), citation line (v16), and - since v25 - the table of
contents and must-have content per report type and business type
(content-requirements-v25.json, via innergen_content_check.py). It complements
svg_quality_checker.py (SVG/PPTX contract) with the *content* and *uniformity* layer.

Usage:
    python3 scripts/innergen_qaqc.py <project_path> [--deck-type lecture] [--business-type inventory]
                                     [--register auto|external|internal]
                                     [--family innergen_basic|innergen_lecture|innergen_business|innercarry|…]
                                     [--strict] [--json <out.json>]

Outputs:
    <project>/analysis/innergen_qaqc_report.md and .json
    exit 1 on ERROR (or WARN with --strict)

Dependencies:
    None (standard library only)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))
from console_encoding import configure_utf8_stdio  # noqa: E402
import innergen_content_check as content_check  # noqa: E402
from omml_math import FORMULA_LIKE, WORD_FORMULA, EquationError, parse_latex  # noqa: E402

REPO = _SCRIPTS_DIR.parents[min(3, len(_SCRIPTS_DIR.parents) - 1)]
RULES_PATH = REPO / "docs/styles/innergen/qaqc-v21.json"
# Standalone skill bundles (build_chat_skill.py) ship the rule table beside the skill.
if not RULES_PATH.is_file():
    RULES_PATH = _SCRIPTS_DIR.parent / "references/qaqc-v21.json"


# ---------------------------------------------------------------- helpers
def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _num(v, default=None):
    try:
        return float(str(v).strip().split()[0].rstrip("px"))
    except (TypeError, ValueError, AttributeError):
        return default


def _text_lines(el: ET.Element) -> list[str]:
    """Visible lines of a <text>: a tspan with x/dy starts a new line."""
    lines: list[str] = []
    cur = (el.text or "").strip()
    for ch in el:
        if _local(ch.tag) != "tspan":
            continue
        starts_line = ch.get("x") is not None or (ch.get("dy") is not None and _num(ch.get("dy"), 0) > 0)
        piece = "".join(ch.itertext()).strip()
        if starts_line:
            if cur:
                lines.append(cur)
            cur = piece
        else:
            cur = (cur + " " + piece).strip() if cur else piece
        tail = (ch.tail or "").strip()
        if tail:
            cur = (cur + " " + tail).strip()
    if cur:
        lines.append(cur)
    return [l for l in lines if l]


def _glyph_width(s: str, size: float) -> float:
    w = 0.0
    for ch in s:
        if ch == " ":
            w += 0.25 * size
        elif ord(ch) < 128:
            w += 0.55 * size
        else:
            w += 1.0 * size
    return w


_PATH_TOKEN = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]|-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_PATH_ARGS = {"M": 2, "L": 2, "T": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "A": 7, "Z": 0}


def _shape_box(el: ET.Element, tag: str) -> tuple[float, float, float, float] | None:
    """(x0, y0, x1, y1) of a path / polygon / circle / ellipse; control points count
    as ink, which is close enough for a margin check. None when unreadable."""
    if tag == "circle":
        cx, cy, r = _num(el.get("cx"), 0.0), _num(el.get("cy"), 0.0), _num(el.get("r"), 0.0)
        return cx - r, cy - r, cx + r, cy + r
    if tag == "ellipse":
        cx, cy = _num(el.get("cx"), 0.0), _num(el.get("cy"), 0.0)
        rx, ry = _num(el.get("rx"), 0.0), _num(el.get("ry"), 0.0)
        return cx - rx, cy - ry, cx + rx, cy + ry
    if tag in ("polygon", "polyline"):
        nums = [float(v) for v in re.findall(r"-?(?:\d+\.?\d*|\.\d+)", el.get("points") or "")]
        xs, ys = nums[0::2], nums[1::2]
        return (min(xs), min(ys), max(xs), max(ys)) if xs and ys else None
    toks = _PATH_TOKEN.findall(el.get("d") or "")
    xs: list[float] = []
    ys: list[float] = []
    cx = cy = 0.0
    cmd, i = "", 0
    while i < len(toks):
        if toks[i].isalpha():
            cmd = toks[i]
            i += 1
            if cmd in "Zz":
                continue
        if not cmd:
            return None
        n = _PATH_ARGS[cmd.upper()]
        args = [float(v) for v in toks[i:i + n]]
        if len(args) < n:
            break
        i += n
        rel = cmd.islower()
        up = cmd.upper()
        if up == "H":
            cx = args[0] + (cx if rel else 0)
        elif up == "V":
            cy = args[0] + (cy if rel else 0)
        elif up == "A":
            cx, cy = args[5] + (cx if rel else 0), args[6] + (cy if rel else 0)
        else:
            pts = [(args[k] + (cx if rel else 0), args[k + 1] + (cy if rel else 0)) for k in range(0, n, 2)]
            xs.extend(x for x, _ in pts[:-1])
            ys.extend(y for _, y in pts[:-1])
            cx, cy = pts[-1]
        xs.append(cx)
        ys.append(cy)
        if cmd in "Mm":
            cmd = "l" if rel else "L"
    return (min(xs), min(ys), max(xs), max(ys)) if xs and ys else None


def _ink(t: dict, mb: dict) -> tuple[float, float]:
    """Glyph ink top/bottom of a text: em ratios measured on IBM Plex Sans KR Bold
    Hangul (top 0.78em above the first baseline, bottom 0.16em below the last)."""
    last = t["y"]
    for ch in t["el"]:
        if _local(ch.tag) != "tspan":
            continue
        if ch.get("y") is not None:
            last = max(last, _num(ch.get("y"), last))
        elif _num(ch.get("dy"), 0) > 0:
            last += _num(ch.get("dy"), 0)
    return t["y"] - mb.get("ink_top_em", 0.78) * t["size"], last + mb.get("ink_bottom_em", 0.16) * t["size"]


def _governing_extra(t: dict | None) -> float:
    """Height the governing lines after the first add (governing modes, 2026-12-11).
    The governing box, the rule under it and the body start move down by this much."""
    return _ink(t, {"ink_bottom_em": 0.0})[1] - t["y"] if t else 0.0


SENTENCE_END = re.compile(r"(?<=[가-힣)\]%])[.!?]\s+(?=\S)")


def governing_sentences(text: str) -> list[str]:
    """Sentences of a governing message. A period inside a number (3.0%) is not a break."""
    return [s.strip(" .") for s in SENTENCE_END.split(text) if s.strip(" .")]


def governing_mode(count: int) -> str:
    """one / two / multi by sentence count (content-principles-v32 §4.4)."""
    return "one" if count <= 1 else "two" if count == 2 else "multi"


def _boxes(p: "Page", mb: dict, skip: tuple = ()) -> list[dict]:
    """Vertical extents of every drawn element; x edges only where they are exact
    (shapes, start/end-anchored text). Text in {{TOKEN}} form has no x edge."""
    out = [{"y0": r["y"], "y1": r["y"] + r["h"], "x0": r["x"], "x1": r["x"] + r["w"], "id": r["id"]}
           for r in p.rects if r["h"] > 0 and r["w"] > 0]
    out += [{"y0": i["y"], "y1": i["y"] + i["h"], "x0": i["x"], "x1": i["x"] + i["w"], "id": ""} for i in p.images]
    out += [{"y0": min(l["y1"], l["y2"]), "y1": max(l["y1"], l["y2"]), "x0": min(l["x1"], l["x2"]),
             "x1": max(l["x1"], l["x2"]), "id": l.get("id", "")} for l in p.lines]
    out += [{"y0": b[1], "y1": b[3], "x0": b[0], "x1": b[2], "id": ""} for b in p.shape_boxes]
    for t in p.texts:
        if not t["text"] or t["id"] in skip:
            continue
        top, bottom = _ink(t, mb)
        token = "{{" in t["text"]
        x0 = t["x"] if t["anchor"] == "start" and not token else None
        x1 = t["x"] if t["anchor"] == "end" and not token else None
        out.append({"y0": top, "y1": bottom, "x0": x0, "x1": x1, "id": t["id"], "text": t})
    return out


def _governing_lines(p: "Page", g: dict, mb: dict) -> list[dict]:
    """Further governing lines drawn as their own text objects (blue-bar family: two
    bullet lines at y68 and y89). Empty unless margin_balance sets sibling_pitch."""
    pitch, out, last = mb.get("sibling_pitch"), [], g
    while pitch:
        nxt = next((t for t in p.texts if t["text"] and last["y"] < t["y"] <= last["y"] + pitch
                    and _near(t["x"], g["x"], 3) and _near(t["size"], g["size"], 1) and t["fill"] == g["fill"]), None)
        if nxt is None:
            break
        out.append(nxt)
        last = nxt
    return out


def _governing_gaps(p: "Page", g: dict, mb: dict, floor: float, box: list | None = None) -> list[tuple[str, float, float, float]]:
    """Gap pairs (label, above, below, below-edge y) that must match: governing ink
    between the header and the first body element, or - for a governing box - the box
    between the header and the body plus the ink inside the box."""
    ink_top, ink_bottom = _ink(g, mb)
    own = [g] + _governing_lines(p, g, mb)
    ink_bottom = max(_ink(t, mb)[1] for t in own)
    items = [b for b in _boxes(p, mb) if not any(b.get("text") is t for t in own)]
    if box:
        bx, by, bw, bh = box
        bh += _governing_extra(g)
        below = [b["y0"] for b in items if by + bh - 1 <= b["y0"] < floor]
        out = [("상자 안 ", ink_top - by, by + bh - ink_bottom, by + bh)]
        if below:
            out.append(("상자 ", by - mb["header_bottom"], min(below) - (by + bh), min(below)))
        return out
    below = [b["y0"] for b in items if ink_bottom - 1 <= b["y0"] < floor]
    if not below:
        return []
    return [("", ink_top - mb["header_bottom"], min(below) - ink_bottom, min(below))]


def _body_balance(p: "Page", g: dict, fam: dict, mb: dict) -> tuple[float, float, float, float] | None:
    """(gap above body, gap below body, left margin, right margin). Above = to the
    governing block (ink, box, or the rule right under it); below = to the source-line
    ink (or where the family's source line sits when the page has none)."""
    gv = fam["governing"]
    ink_bottom = max(_ink(t, mb)[1] for t in [g] + _governing_lines(p, g, mb))
    block = ink_bottom
    if gv.get("box"):
        block = max(block, gv["box"][1] + gv["box"][3] + _governing_extra(g))
    src = p.source
    floor = _ink(src, mb)[0] if src else fam["source"]["baseline"] - 0.78 * fam["source"]["size"]
    skip = (src["id"],) if src else ()
    items = [b for b in _boxes(p, mb, skip) if b.get("text") is not g and b["y0"] >= ink_bottom - 1 and b["y1"] <= floor + 1]
    rules = [b for b in items if b["id"].startswith("governing")]
    if rules:
        block = max(block, max(b["y1"] for b in rules))
    body = [b for b in items if not b["id"].startswith("governing") and b["y0"] >= block - 1]
    if not body:
        return None
    left = [b["x0"] for b in body if b["x0"] is not None]
    right = [b["x1"] for b in body if b["x1"] is not None]
    W = fam["canvas"][0]
    return (min(b["y0"] for b in body) - block, floor - max(b["y1"] for b in body),
            min(left) if left else float("nan"), W - max(right) if right else float("nan"))


def _norm(s: str) -> str:
    return re.sub(r"[\s·,.:;!?()\[\]{}「」『』“”‘’\"'/\-–—]", "", s).lower()


def _similar(a: str, b: str) -> float:
    a, b = _norm(a), _norm(b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    sa, sb = set(a[i:i + 2] for i in range(len(a) - 1)), set(b[i:i + 2] for i in range(len(b) - 1))
    return len(sa & sb) / max(1, len(sa | sb))


def _near(a, b, tol):
    return a is not None and b is not None and abs(a - b) <= tol


def _layout_from_filename(stem: str) -> str:
    """Flat (chat) edition: SVGs carry no data-pptx-layout, so read the layout id
    from the page file name `NN_<layout_id>.svg` (e.g. `05_s24_project_overview`)
    and return it hyphenated (`s24-project-overview`) for substring matching.
    A frame content page (이너젠 오리지널 `04a_content_classic`) names the structure
    it draws after a double underscore (`07_04a_content_classic__s08_phase_roadmap`);
    that structure id is the page's layout."""
    m = re.match(r"^\d+_((?:0\d[a-z]?|s\d{2})_[a-z0-9_]+?)(?:__(.*))?$", stem)
    if not m:
        return ""
    s = re.match(r"^(s\d{2}_[a-z0-9_]+)$", m.group(2) or "")
    if s and re.match(r"^0\d[a-z]?_content", m.group(1)):
        return s.group(1).replace("_", "-")
    return re.sub(r"^(?:0\d[a-z]?)_", "", m.group(1)).replace("_", "-")


# ---------------------------------------------------------------- page model
class Page:
    def __init__(self, path: Path, index: int, fam: dict | None = None):
        self.path, self.index = path, index
        self.root = ET.parse(str(path)).getroot()
        self.layout = self.root.get("data-pptx-layout") or _layout_from_filename(path.stem)
        self.role = self.root.get("data-pptx-page-role") or ""
        self.texts: list[dict] = []
        self.rects: list[dict] = []
        self.images: list[dict] = []
        self.lines: list[dict] = []
        self.shape_boxes: list[tuple[float, float, float, float]] = []  # path / polygon / circle / ellipse
        self._parent_map = None
        self._walk(self.root, {})
        self.title = self.governing = self.source = self.footer_label = self.page_number = None
        if fam:
            self.bind(fam)

    def bind(self, fam: dict):
        t, gv, src, ft = fam["title"], fam["governing"], fam["source"], fam["footer"]
        tol = t.get("tolerance", 3)
        # alt_baselines: other user-approved positions of the same slot (e.g. a finished deck that moved it).
        t_baselines = [t["baseline"]] + t.get("alt_baselines", [])
        self.title = self._pick(lambda x: any(_near(x["y"], b, tol) for b in t_baselines) and _near(x["size"], t["size"], 1.5) and x["x"] < fam["canvas"][0] * 0.6)
        g_baselines = [gv["baseline"]] + ([gv["baseline_two_lines"]] if gv.get("baseline_two_lines") else []) + gv.get("alt_baselines", [])
        self.governing = self._pick(lambda x: any(_near(x["y"], b, gv.get("tolerance", 3)) for b in g_baselines) and _near(x["size"], gv["size"], 1.5) and x["x"] >= gv["text_x"] - 4)
        s_baselines = [src["baseline"]] + src.get("alt_baselines", [])
        self.source = self._pick(lambda x: any(_near(x["y"], b, src.get("tolerance", 3)) for b in s_baselines) and x["size"] <= src["size"] + 2)
        self.footer_label = self._pick(lambda x: _near(x["y"], ft["label"]["baseline"], 3) and _near(x["x"], ft["label"]["x"], 6))
        self.page_number = self._pick(lambda x: _near(x["y"], ft["page_number"]["baseline"], 3) and x["anchor"] == ft["page_number"].get("anchor", "end") and _near(x["x"], ft["page_number"]["x"], 6))

    def _walk(self, el, inherited):
        tag = _local(el.tag)
        style = dict(inherited)
        for k in ("font-family", "font-size", "font-weight", "fill", "text-anchor"):
            if el.get(k) is not None:
                style[k] = el.get(k)
        if tag == "text":
            lines = _text_lines(el)
            self.texts.append({
                "el": el, "id": el.get("id") or "", "x": _num(el.get("x"), 0.0), "y": _num(el.get("y"), 0.0),
                "size": _num(style.get("font-size"), 0.0), "weight": str(style.get("font-weight", "400")),
                "fill": (style.get("fill") or "").upper(), "family": style.get("font-family", ""),
                "anchor": style.get("text-anchor", "start"), "lines": lines, "text": " ".join(lines),
                "group": self._group_id(el),
            })
            return
        if tag == "rect":
            self.rects.append({"x": _num(el.get("x"), 0.0), "y": _num(el.get("y"), 0.0), "w": _num(el.get("width"), 0.0), "h": _num(el.get("height"), 0.0), "fill": (el.get("fill") or "").upper(), "id": el.get("id") or ""})
        elif tag == "image":
            self.images.append({"x": _num(el.get("x"), 0.0), "y": _num(el.get("y"), 0.0), "w": _num(el.get("width"), 0.0), "h": _num(el.get("height"), 0.0)})
        elif tag == "line":
            self.lines.append({"y1": _num(el.get("y1"), 0.0), "y2": _num(el.get("y2"), 0.0), "x1": _num(el.get("x1"), 0.0), "x2": _num(el.get("x2"), 0.0), "id": el.get("id") or ""})
        elif tag in ("path", "polygon", "polyline", "circle", "ellipse"):
            if not el.get("transform"):
                box = _shape_box(el, tag)
                if box is not None:
                    self.shape_boxes.append(box)
        for ch in el:
            if _local(ch.tag) in ("metadata", "defs", "style"):
                continue
            self._walk(ch, style)

    def _group_id(self, el):
        if self._parent_map is None:
            self._parent_map = {c: p for p in self.root.iter() for c in p}
        cur = el
        while cur is not None and cur is not self.root:
            cur = self._parent_map.get(cur)
            if cur is not None and _local(cur.tag) == "g" and cur.get("id"):
                return cur.get("id")
        return ""

    def _pick(self, pred):
        cands = [t for t in self.texts if t["text"] and pred(t)]
        return cands[0] if cands else None

    def is_exempt(self, keywords):
        key = (self.layout + " " + self.role).lower()
        return any(k in key for k in keywords)

    def slot_text(self, gid: str):
        for t in self.texts:
            if t["group"] == gid:
                return t
        return None

    def has_atom(self, atom: dict, tol=1.5) -> bool:
        kind = atom["type"]
        if kind == "rect":
            return any(_near(r["x"], atom["x"], tol) and _near(r["y"], atom["y"], tol) and _near(r["w"], atom["w"], tol) and _near(r["h"], atom["h"], tol) for r in self.rects)
        if kind == "line":
            return any(_near(l["y1"], atom["y"], tol) and _near(l["y2"], atom["y"], tol) for l in self.lines)
        if kind == "image":
            return any(_near(i["x"], atom["x"], tol) and _near(i["y"], atom["y"], tol) for i in self.images)
        return True


def _shape_tables(page: Page, cfg: dict) -> list[str]:
    """Innermost groups drawn as a table (named one, or a ruled text grid) without a native table payload."""
    id_rx = re.compile(cfg.get("id_regex", r"(^|[-_])(table|tbl)([-_\d]|$)"), re.I)
    min_rows, min_cols = cfg.get("min_rows", 3), cfg.get("min_cols", 3)

    def cluster(vals, tol):
        keys: list[float] = []
        counts: dict[float, int] = {}
        for v in vals:
            k = next((k for k in keys if abs(k - v) <= tol), None)
            if k is None:
                keys.append(v)
                k = v
            counts[k] = counts.get(k, 0) + 1
        return counts

    def is_table(g) -> bool:
        pts, spans = [], {}
        for el in g.iter():
            tag = _local(el.tag)
            if tag == "text":
                x = el.get("x")
                if x is None:
                    sub = next((c for c in el if c.get("x") is not None), None)
                    x = sub.get("x") if sub is not None else None
                pts.append((_num(x, 0.0), _num(el.get("y"), 0.0)))
            elif tag == "line" and _num(el.get("y1"), 0.0) == _num(el.get("y2"), 1.0) \
                    and abs(_num(el.get("x2"), 0.0) - _num(el.get("x1"), 0.0)) >= 100:
                span = (round(_num(el.get("x1"), 0.0)), round(_num(el.get("x2"), 0.0)))
                spans[span] = spans.get(span, 0) + 1
        if id_rx.search(g.get("id") or "") and len(pts) >= min_rows:
            return True
        cols = [k for k, n in cluster([x for x, _ in pts], 3).items() if n >= min_rows]
        rows = [k for k, n in cluster([y for _, y in pts], 2).items() if n >= 2]
        # Row rules repeat one span; chart gridlines, flows and card grids rarely do
        ruled = max(spans.values(), default=0) >= min_rows - 1
        return ruled and len(cols) >= min_cols and len(rows) >= min_rows

    found: list[str] = []

    def visit(el) -> bool:
        if (el.get("data-pptx-native") or "").strip() or el.get("data-o04-exempt"):
            # native objects (tables, charts) are exported as such; data-o04-exempt="<reason>" marks a
            # chart on a grid (Gantt bars, positioning matrix), as in _rect_grid_tables below
            return True
        hit = False
        for ch in el:
            if _local(ch.tag) == "g":
                hit = visit(ch) or hit
        if not hit and _local(el.tag) == "g" and el is not page.root and is_table(el):
            found.append(el.get("id") or "(id 없음)")
            return True
        return hit

    visit(page.root)
    if cfg.get("rect_grid", True):
        found.extend(_rect_grid_tables(page, cfg))
    return found


def _native_parts(page: Page) -> tuple[set[int], list[dict], set[str]]:
    """Elements inside native-object groups, native table payloads, native kinds on the page."""
    ids: set[int] = set()
    tables: list[dict] = []
    kinds: set[str] = set()
    for el in page.root.iter():
        kind = (el.get("data-pptx-native") or "").strip()
        if not kind:
            continue
        kinds.add(kind)
        ids.update(id(d) for d in el.iter())
        if kind == "table":
            md = next((c for c in el if _local(c.tag) == "metadata"), None)
            try:
                tables.append(json.loads(md.text or "{}") if md is not None else {})
            except ValueError:
                tables.append({})
    return ids, tables, kinds


def _cell_chars(cell) -> int:
    """Visible characters of a native-table cell (text, paragraphs or runs)."""
    if isinstance(cell, str):
        return len(cell.replace(" ", ""))
    if isinstance(cell, list):
        return sum(_cell_chars(c) for c in cell)
    if isinstance(cell, dict):
        for key in ("text", "paragraphs", "runs"):
            if key in cell:
                return _cell_chars(cell[key])
    return 0


def _body_zone(page: Page, fam: dict) -> tuple[float, float]:
    gv, src = fam["governing"], fam["source"]
    top = (page.governing["y"] + 6) if page.governing else gv["baseline"] + 6
    if gv.get("box"):
        top = max(top, gv["box"][1] + gv["box"][3])
    return top, src["baseline"] - src["size"] - 2


def _body_text_size(page: Page, fam: dict, native: tuple) -> float:
    """Main body text size (px): the size carrying the most characters in the body zone,
    native table cells included (2026-11-27 user: body grew while the governing stayed small)."""
    ids, tables, _ = native
    top, bottom = _body_zone(page, fam)
    chrome = {id(x["el"]) for x in (page.title, page.governing, page.source, page.footer_label, page.page_number) if x}
    sizes: Counter = Counter()
    for t in page.texts:
        if id(t["el"]) in chrome or id(t["el"]) in ids or t["size"] <= 0 or not t["text"].strip():
            continue
        if top < t["y"] < bottom:
            sizes[round(t["size"], 1)] += len(t["text"].replace(" ", ""))
    for tb in tables:
        style = tb.get("style") or {}
        fs = _num(style.get("font_size"), 0.0)
        if fs > 0:
            chars = sum(_cell_chars(c) for r in (tb.get("rows") or []) for c in (r if isinstance(r, list) else []))
            sizes[round(fs, 1)] += chars or 200
    return sizes.most_common(1)[0][0] if sizes else 0.0


def _tspan_px(el, default: float) -> float:
    """A line's own font size: its tspan's, or the largest nested run's, else the text's."""
    sizes = [float(m.group()) for e in el.iter() if (m := re.match(r"[\d.]+", e.get("font-size") or ""))]
    return max(sizes) if sizes else default


def _big_body_block(page: Page, fam: dict, native: tuple, cap: float):
    """(size px, text) of the largest multi-line body text (2+ non-empty tspans) above `cap`, else None."""
    ids, _, _ = native
    top, bottom = _body_zone(page, fam)
    chrome = {id(x["el"]) for x in (page.title, page.governing, page.source, page.footer_label, page.page_number) if x}
    best = None
    for t in page.texts:
        if id(t["el"]) in chrome or id(t["el"]) in ids or not top < t["y"] < bottom or t["size"] <= cap:
            continue
        # 줄 = <text> 바로 아래 tspan(안쪽 tspan은 같은 줄의 색·굵기 구간)
        # 큰 줄만 센다: 큰 수치 한 줄 + 작은 설명 한 줄(KPI '1 / 문항', 카드 머리 '회사명 / 업종')은 본문이 아니다.
        lines = sum(1 for c in t["el"] if str(c.tag).endswith("tspan") and "".join(c.itertext()).strip()
                    and _tspan_px(c, t["size"]) > cap)
        if lines >= 2 and (best is None or t["size"] > best[0]):
            best = (t["size"], t["text"].strip())
    return best


def _plain_page(page: Page, fam: dict, native: tuple) -> bool:
    """A body made of text lines or one bare table only — no boxes, shapes, chart or picture.

    2026-10-21~12-04 user (7 times): "도식화가 안 됐고 그냥 나열만", "표 하나 단순하게 넣지 말고"."""
    ids, _, kinds = native
    top, bottom = _body_zone(page, fam)
    # Only a picture inside the body counts: the footer logo sits on every page and used to
    # switch this check off for the whole deck (found 2026-12-11).
    if kinds - {"table"} or any(top - 2 <= i["y"] and i["y"] + i["h"] <= bottom + 2 for i in page.images):
        return False
    boxes = 0
    for el in page.root.iter():
        # A native table that is part of a diagram (cards, flow, matrix: O04 makes them tables)
        # names its form in data-diagram-table; "table", "0" and the old "1" stay bare tables.
        if (el.get("data-diagram-table") or "").strip().lower() not in ("", "0", "1", "table"):
            return False
        if id(el) in ids or el.get("transform") or _local(el.tag) != "rect":
            continue
        x, y, w, h = (_num(el.get(k), 0.0) for k in ("x", "y", "width", "height"))
        fill = (el.get("fill") or "").lower()
        if w >= 40 and h >= 24 and y >= top - 2 and y + h <= bottom + 2 and \
                (fill not in ("", "none", "transparent") or el.get("stroke")):
            boxes += 1
    # A list dot (a few px across) is a bullet, not a diagram shape: a table whose cells carry
    # bulleted items stays a bare table.
    shapes = sum(1 for b in page.shape_boxes if top - 2 <= b[1] and b[3] <= bottom + 2
                 and max(b[2] - b[0], b[3] - b[1]) >= 8)
    return boxes + shapes < 3


def _rect_grid_tables(page: Page, cfg: dict) -> list[str]:
    """Tables drawn as tiled cell rectangles anywhere on the page (any grouping, 2+ columns).

    2026-12-07 user: tables kept coming out as loose shapes because O04 only looked for ruled
    text grids inside one group. Cells of a drawn table touch each other (gap ≤ cell_gap px);
    card grids leave a visible gutter, so they are not reported."""
    gap = float(cfg.get("cell_gap", 3.0))
    min_rows, min_cols = cfg.get("min_rows", 3), max(2, cfg.get("rect_min_cols", 2))
    native: set[int] = set()
    for el in page.root.iter():
        # Native objects export as such; data-o04-exempt="<reason>" marks a matrix diagram
        # (nine-box, 2×2 positioning) whose touching cells are not a data table.
        if (el.get("data-pptx-native") or "").strip() or el.get("data-o04-exempt"):
            native.update(id(d) for d in el.iter())
    vb = (page.root.get("viewBox") or "").replace(",", " ").split()
    W = (_num(vb[2], 0.0) if len(vb) == 4 else 0.0) or _num(page.root.get("width"), 0.0) or 1280.0
    cells, texts = [], []
    for el in page.root.iter():
        if id(el) in native or el.get("transform"):
            continue
        tag = _local(el.tag)
        if tag == "rect":
            x, y, w, h = (_num(el.get(k), 0.0) for k in ("x", "y", "width", "height"))
            fill = (el.get("fill") or "").lower()
            if w >= 20 and 12 <= h and w < 0.98 * W and (fill not in ("", "none", "transparent") or el.get("stroke")):
                cells.append((x, y, x + w, y + h))
        elif tag == "text":
            x = el.get("x")
            if x is None:
                sub = next((c for c in el if c.get("x") is not None), None)
                x = sub.get("x") if sub is not None else None
            y = el.get("y")
            if y is None:
                sub = next((c for c in el if c.get("y") is not None), None)
                y = sub.get("y") if sub is not None else None
            texts.append((_num(x, -1.0), _num(y, -1.0)))
    # Rows: cells sharing top and height whose sides touch left to right.
    rows: dict[tuple[int, int], list[tuple[float, float, float, float]]] = {}
    for c in cells:
        rows.setdefault((round(c[1] / 2), round((c[3] - c[1]) / 2)), []).append(c)
    chains = []
    for row in rows.values():
        row = sorted(set(row))
        run = [row[0]]
        for c in row[1:]:
            if abs(c[0] - run[-1][2]) <= gap:
                run.append(c)
            elif c[0] >= run[-1][2]:
                if len(run) >= min_cols:
                    chains.append(run)
                run = [c]
        if len(run) >= min_cols:
            chains.append(run)
    # Tables: chains with the same column edges stacked top to bottom with touching rows.
    chains.sort(key=lambda ch: ch[0][1])
    used, found = set(), []
    for i, ch in enumerate(chains):
        if i in used:
            continue
        edges = [round(c[0]) for c in ch] + [round(ch[-1][2])]
        stack, bottom = [ch], ch[0][3]
        for j in range(i + 1, len(chains)):
            o = chains[j]
            o_edges = [round(c[0]) for c in o] + [round(o[-1][2])]
            if j in used or len(o_edges) != len(edges) or any(abs(a - b) > gap for a, b in zip(edges, o_edges)):
                continue
            if abs(o[0][1] - bottom) <= gap:
                stack.append(o)
                used.add(j)
                bottom = o[0][3]
        if len(stack) < min_rows:
            continue
        filled = sum(1 for r in stack for c in r
                     if any(c[0] <= tx <= c[2] and c[1] <= ty <= c[3] for tx, ty in texts))
        n_cells = sum(len(r) for r in stack)
        if filled >= 0.6 * n_cells:
            found.append(f"도형 칸 표 {len(stack)}행×{len(ch)}열 @({ch[0][0]:g},{ch[0][1]:g})")
    if cfg.get("card_columns", True):
        found.extend(_card_column_tables(page, cfg, native, texts, gap))
    return found


def _card_column_tables(page: Page, cfg: dict, native: set[int], texts: list, gap: float) -> list[str]:
    """Tables laid out as separate shapes with gutters (2026-12-10 user: "표 형식으로 나타는 사항이 다 개별
    개체로 되어 있어서 문제. 그래서 다 표로 들어가야함"):

    - column cards: 2+ header strips side by side, each with a body panel of its width right below it
      (heading row + text row = a table with one column per card);
    - bands: 3+ text cells touching side by side in one row (label | text | note = a one-row table).
    """
    boxes = []                                   # (x0, y0, x1, y1, group id) of rects that hold text
    for g in page.root.iter():
        if _local(g.tag) != "g" or id(g) in native or g.get("transform"):
            continue
        for r in g:
            if _local(r.tag) != "rect" or r.get("transform"):
                continue
            x, y, w, h = (_num(r.get(k), 0.0) for k in ("x", "y", "width", "height"))
            fill = (r.get("fill") or "").lower()
            if w < 20 or h < 12 or fill in ("", "none", "transparent"):
                continue
            if any(x <= tx <= x + w and y <= ty <= y + h for tx, ty in texts):
                boxes.append((x, y, x + w, y + h, g.get("id") or "(id 없음)"))
    found = []
    pairs = []
    for hd in boxes:
        hh = hd[3] - hd[1]
        if hh > 60:
            continue
        for bd in boxes:
            if bd is hd or abs(bd[0] - hd[0]) > 2 or abs(bd[2] - hd[2]) > 2:
                continue
            if -1 <= bd[1] - hd[3] <= max(6.0, gap) and (bd[3] - bd[1]) >= 1.5 * hh:
                pairs.append((hd, bd))
                break
    rows: dict[tuple[int, int], list] = {}
    for hd, bd in pairs:
        rows.setdefault((round(hd[1] / 3), round((hd[3] - hd[1]) / 3)), []).append((hd, bd))
    for row in rows.values():
        if len(row) >= 2:
            row.sort(key=lambda pb: pb[0][0])
            found.append(f"카드 열 {len(row)}개(제목 띠+본문 상자, '{row[0][0][4]}'…) — 열마다 제목 행·본문 행인 표로")
    band_rows: dict[tuple[int, int], list] = {}
    for b in boxes:
        band_rows.setdefault((round(b[1] / 2), round((b[3] - b[1]) / 2)), []).append(b)
    for row in band_rows.values():
        row = sorted(set(row))
        run = [row[0]]
        for b in row[1:] + [None]:
            if b is not None and abs(b[0] - run[-1][2]) <= gap:
                run.append(b)
                continue
            if len(run) >= 3 and (run[0][3] - run[0][1]) <= 120:
                found.append(f"띠 {len(run)}칸(맞닿은 글 상자, '{run[0][4]}'…) — 한 행짜리 표로")
            if b is not None:
                run = [b]
    return found


# ---------------------------------------------------------------- report
class Report:
    def __init__(self):
        self.items: list[dict] = []

    def add(self, level, code, page, msg):
        self.items.append({"level": level, "code": code, "page": page, "message": msg})

    def count(self, level):
        return sum(1 for i in self.items if i["level"] == level)


def detect_register(ending: str, rules: dict) -> str:
    if any(ending.endswith(p) for p in rules["registers"]["promise_endings"]):
        return "promise"
    if ending.endswith("니다") or ending.endswith("다") or ending.endswith("다."):
        return "external"
    for e in rules["registers"]["internal"]["endings"]:
        if ending.endswith(e) or ending.endswith(e + "."):
            return "internal"
    return "noun"


def local_family_aliases() -> dict[str, str]:
    """Old family ids kept by local projects, from the untracked .claude/local/private_names.json."""
    path = REPO / ".claude/local/private_names.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8")).get("family_aliases", {})


def detect_family(pages: list[Page], declared: str | None, rules: dict) -> str:
    """A family with chrome variants (lecture v22/v20, original frames a·b / c / d)
    is resolved to the variant whose title baseline and size the content pages use;
    with no declared family every variant is tried."""
    fams = rules["families"]
    variants = rules.get("family_variants", {"innergen_lecture": ["innergen_lecture", "innergen_lecture_v20"]})
    group = next((g for g, keys in variants.items() if declared == g or declared in keys), None)
    if declared in fams and group is None:
        return declared
    keys = variants[group] if group else [k for ks in variants.values() for k in ks]
    exempt = {k for key in keys for k in fams[key]["exempt_layout_keywords"]}
    content = [p for p in pages if not p.is_exempt(exempt)]
    sample = content[:3] or pages[:3]
    for key in keys:
        det = fams[key]["detect"]
        hits = sum(1 for p in sample if any(_near(t["y"], det["title_baseline"], 3) and _near(t["size"], det["title_size"], 1.5) for t in p.texts))
        if hits >= max(1, len(sample) // 2):
            return key
    if declared is None:
        # A deck without a declared family may use a family that has no chrome variants (blue bar, lime
        # point…). Falling straight back to the lecture frame reported every page as C02·G01 (2026-12-13,
        # 27 pages). The title slot alone is ambiguous, so the fixed atoms must match as well.
        best, score = None, 0
        for key, f in fams.items():
            if key in keys or not f.get("atoms"):
                continue
            det = f["detect"]
            hits = sum(1 for p in sample if all(p.has_atom(a) for a in f["atoms"])
                       and any(_near(t["y"], det["title_baseline"], 3) and _near(t["size"], det["title_size"], 1.5) for t in p.texts))
            if hits > score:
                best, score = key, hits
        if best and score >= max(1, (len(sample) + 1) // 2):
            return best
    return declared if declared in fams else (keys[0] if group else "innergen_lecture")


def _inherit_balance(fam: dict, rules: dict) -> dict:
    """Wrapper gates (CDP-KSSB qa_final.py) register the blue-bar geometry under their own
    family name and replace the governing block, which drops the margin rules. A family with
    no margin rule of its own takes them from the standard family with the same geometry."""
    ref = rules["families"].get("innergen_final_report")
    if not ref or ref is fam or fam["governing"].get("margin_balance"):
        return fam
    same = (fam["canvas"] == ref["canvas"] and fam["title"]["baseline"] == ref["title"]["baseline"]
            and fam["governing"]["baseline"] == ref["governing"]["baseline"] and fam["atoms"] == ref["atoms"])
    if not same or not ref["governing"].get("margin_balance"):
        return fam
    out = {**fam, "governing": {**fam["governing"], "margin_balance": ref["governing"]["margin_balance"]}}
    if ref.get("body_balance"):
        out.setdefault("body_balance", ref["body_balance"])
    return out


def _layout_in(layout: str, group: str) -> bool:
    return any(x in layout for x in group.split("|"))


def run(project: Path, deck_type: str | None, register: str, family: str | None, rules: dict,
        business_type: str | None = None, deck_mode: str | None = None) -> tuple[Report, dict]:
    rep = Report()
    svg_dir = project / "svg_output"
    pages = [Page(p, i + 1) for i, p in enumerate(sorted(svg_dir.glob("*.svg")))]
    if not pages:
        rep.add("ERROR", "P00", 0, "svg_output/ 에 SVG가 없습니다")
        return rep, {}

    prof_file = project / "design_profile_v17.json"
    if (family is None or deck_mode is None) and prof_file.exists():
        try:
            prof = json.loads(prof_file.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            prof = {}
        family = family or prof.get("family")
        # 확인 화면에서 고른 거버닝 메시지 방식(2026-12-11): one · two · multi.
        deck_mode = deck_mode or (prof.get("adjustments") or {}).get("governing_mode")
    # 확인 화면 '내용 구체성'(2026-12-11): 구체형이면 수치 있는 거버닝 비율을 덱 단위로 본다(G07).
    content_detail = None
    if prof_file.exists():
        try:
            content_detail = (json.loads(prof_file.read_text(encoding="utf-8")).get("adjustments") or {}).get("content_detail")
        except Exception:  # noqa: BLE001
            content_detail = None
    no_number: list[int] = []
    if family not in rules["families"]:
        family = local_family_aliases().get(family, family)
    family = detect_family(pages, family, rules)
    fam = _inherit_balance(rules["families"][family], rules)
    for p in pages:
        p.bind(fam)
    # 사용자 고정 규칙(2026-11-19): 장 간지는 장 하나만 크게 보여 주는 chapter 장표를 쓰지 않는다.
    # 전체 목차를 다시 넣고 현재 장만 강조한다(content-principles-v32 §3.3).
    for p in pages:
        if "chapter" in (p.layout or "") or "_chapter" in p.path.stem:
            rep.add("ERROR", "N30", p.index,
                    "장 간지에 chapter 장표(한 장만 표시)를 썼습니다 — 전체 목차를 다시 넣고 현재 장만 강조하세요")
    # N30 내용 기준(2026-12-11, 재발 R13): 파일 이름이 content라도 큰 'PART 2'·'02'·'Ⅲ' 한 덩어리와 글 몇 줄뿐인
    # 쪽은 한 장만 보여 주는 간지다. 목차 행이 없으면 같은 N30.
    dv = rules.get("divider_content", {})
    for p in pages[1:-1] if dv else []:
        if "chapter" in (p.layout or "") or "_chapter" in p.path.stem or "toc" in (p.layout or "") or "toc" in p.path.stem:
            continue
        texts = [t for t in p.texts if t["text"].strip()]
        if not texts or len(texts) > dv.get("max_texts", 8):
            continue
        top = sorted(texts, key=lambda t: -t["size"])[:2]
        if any(t["size"] >= dv.get("min_size_px", 28) and re.search(dv["regex"], t["text"].strip()) for t in top):
            rep.add(dv.get("level", "ERROR"), "N30", p.index,
                    "큰 장 번호와 글 몇 줄뿐인 간지입니다 — 전체 목차를 다시 넣고 현재 장만 강조하세요")
    spec = project / "design_spec.md"
    spec_text = spec.read_text(encoding="utf-8") if spec.exists() else ""
    if deck_type is None and spec_text:
        m = (re.search(r"deck_type\*{0,2}\s*\|?\s*[:|]\s*\**(\w+)", spec_text)
             or re.search(r"innergen_report_type\*{0,2}\s*\|?\s*[:|]\s*`?\**(\w+)", spec_text))
        deck_type = m.group(1) if m else None
    if business_type is None and spec_text:
        m = re.search(r"innergen_business_type\*{0,2}\s*\|?\s*[:|]\s*`?\**(\w+)", spec_text)
        business_type = m.group(1) if m else None
    content_spec = content_check.load_spec()
    if content_spec is not None:
        deck_type = content_check.resolve(content_spec, deck_type, None)[0]
    exempt = fam["exempt_layout_keywords"]
    content = [p for p in pages if not p.is_exempt(exempt)]

    lock = project / "spec_lock.md"
    palette = set()
    if lock.exists():
        palette = {c.upper() for c in re.findall(r"#[0-9A-Fa-f]{6}", lock.read_text(encoding="utf-8"))}
    palette |= {"#FFFFFF", "NONE", ""}

    # ---- C: chrome / geometry
    gv = fam["governing"]
    for p in content:
        gov_extra = _governing_extra(p.governing) if p.governing is not None else 0.0
        for atom in fam.get("atoms", []):
            found = p.has_atom(atom)
            if not found and gov_extra and str(atom.get("id", "")).startswith("governing") and "y" in atom:
                # 거버닝이 여러 줄이면 거버닝 밑선·상자는 늘어난 줄만큼 내려간다(v40 거버닝 3종).
                found = p.has_atom({**atom, "y": atom["y"] + gov_extra})
            if not found:
                rep.add("ERROR", "C01", p.index, f"고정 요소 '{atom['id']}'({atom['type']})가 기준 위치에 없습니다")
        if p.title is None:
            rep.add("ERROR", "C02", p.index, f"제목(x{fam['title']['x']}, 기준선 {fam['title']['baseline']}, {fam['title']['size']}px)을 찾지 못했습니다")
        else:
            t = p.title
            if abs(t["x"] - fam["title"]["x"]) > fam["title"].get("tolerance", 3) or t["fill"] != fam["title"]["fill"].upper() or t["weight"] not in ("700", "bold"):
                rep.add("WARN", "C02", p.index, f"제목 위치·색·굵기가 기준과 다릅니다 (x={t['x']:g}, fill={t['fill']}, weight={t['weight']})")
        if gv.get("box"):
            gb = list(gv["box"])
            gb[3] = round(gb[3] + _governing_extra(p.governing), 2)  # 줄이 늘면 상자도 그만큼 길어진다
            if not any(abs(r["x"] - gb[0]) <= 1 and abs(r["y"] - gb[1]) <= 1 and abs(r["w"] - gb[2]) <= 1
                       and abs(r["h"] - gb[3]) <= 1 for r in p.rects):
                rep.add("ERROR", "C03", p.index, f"거버닝 박스({','.join(str(v) for v in gb)})가 없습니다")
        if p.governing is not None:
            g = p.governing
            if g["fill"] != gv["fill"].upper():
                rep.add("WARN", "C03", p.index, f"거버닝 색이 기준({gv['fill']})과 다릅니다: {g['fill']}")
            if gv.get("weight_bold") and g["weight"] not in ("700", "bold"):
                rep.add("WARN", "C03", p.index, "거버닝은 볼드여야 합니다")
            mb = gv.get("margin_balance")
            if mb:
                floor = fam["source"]["baseline"] - fam["source"]["size"] - 4
                for label, top, bottom, edge in _governing_gaps(p, g, mb, floor, gv.get("box") if mb.get("box") else None):
                    if abs(top - bottom) > mb.get("tolerance", 4):
                        hint = (f"거버닝 기준선을 y{g['y'] + (bottom - top) / 2:.1f}로" if label != "상자 " else
                                f"상자를 y{gv['box'][1] + (bottom - top) / 2:.1f}로")
                        rep.add(mb.get("level", "ERROR"), "C09", p.index,
                                f"거버닝 {label}위·아래 여백이 다릅니다: 위 {top:.1f}px, 아래(y{edge:g}까지) {bottom:.1f}px — "
                                f"{hint} 옮기거나 본문 시작을 y{edge - (bottom - top):.1f}로 맞추세요")
                bb = fam.get("body_balance")
                bal = _body_balance(p, g, fam, mb) if bb else None
                if bal:
                    above, below, left, right = bal
                    if abs(above - below) > bb.get("tolerance", 6):
                        # 아래가 크게 비는 쪽만 오류다(하단 공백). 사유를 적은 자유 배치 장표는 경고로 둔다.
                        free = bool(p.root.get("data-balance-exempt"))
                        level = bb.get("level", "ERROR") if below - above > bb.get("error_tolerance", 24) and not free else "WARN"
                        rep.add(level, "C10", p.index,
                                f"본문 위·아래 여백이 다릅니다: 거버닝까지 {above:.1f}px, 출처 줄까지 {below:.1f}px — "
                                f"본문을 {'늘려' if below > above else '줄여'} 아래 여백을 {above:.1f}px로 맞추세요")
                    if left == left and right == right and abs(left - right) > bb.get("lr_tolerance", 2):
                        free = bool(p.root.get("data-balance-exempt"))
                        level = bb.get("level", "ERROR") if abs(left - right) > bb.get("lr_error_tolerance", 12) and not free else "WARN"
                        rep.add(level, "C10", p.index, f"본문 좌우 여백이 다릅니다: 왼쪽 {left:.1f}px, 오른쪽 {right:.1f}px")
        if p.source is None:
            key = p.layout.lower()
            if any(k in key for k in rules["source_line"]["required_on_layouts_with"]):
                rep.add("WARN", "C04", p.index, f"근거·표·차트 장표인데 출처 줄(y{fam['source']['baseline']})이 없습니다")
        else:
            if not re.match(rules["source_line"]["format_regex"], p.source["text"]):
                rep.add("WARN", "C04", p.index, f"출처 줄은 '출처:'로 시작해야 합니다: {p.source['text'][:40]}")
            if abs(p.source["size"] - fam["source"]["size"]) > 1.5:
                rep.add("WARN", "C04", p.index, f"출처 줄 크기 {p.source['size']:g}px (기준 {fam['source']['size']}px)")
        if p.page_number is None:
            rep.add("ERROR", "C05", p.index, "페이지 번호가 기준 위치에 없습니다")
        elif p.page_number["text"].strip() != str(p.index):
            rep.add("ERROR", "C05", p.index, f"페이지 번호 '{p.page_number['text']}' ≠ 실제 순번 {p.index}")
    labels = Counter(p.footer_label["text"] for p in content if p.footer_label)
    if len(labels) > 1:
        rep.add("WARN", "C05", 0, f"푸터·섹션 라벨이 여러 종류입니다: {dict(labels)}")

    # ---- fonts & colors
    fams_ok = rules["font"]["required_families"]
    # 사용자 반복 지적(2026-11-06·11-08 맑은 고딕). 허용 목록의 'Malgun Gothic'은 대체(fallback)용일 뿐이라
    # 스택 첫 글꼴이 맑은 고딕이면 모든 계열에서 ERROR, 오리지널(innergen_basic*)은 11-08부터 대체도 금지.
    no_fallback = family.startswith(tuple(rules["font"].get("no_malgun_fallback_families", ["innergen_basic"])))
    for p in pages:
        for t in p.texts:
            stack = t["family"] or ""
            if stack and not any(f in stack for f in fams_ok):
                rep.add("ERROR", "C08", p.index, f"글꼴 '{stack[:30]}' — 허용 가족({', '.join(fams_ok)}) 아님")
                break
            first = stack.split(",")[0].replace("&quot;", "").strip(" '\"")
            if first.lower().startswith("malgun") or first.startswith("맑은") or \
                    (no_fallback and ("Malgun" in stack or "맑은" in stack)):
                rep.add("ERROR", "C08", p.index,
                        f"글꼴 '{stack[:40]}' — 맑은 고딕은 " + ("이 계열에서 대체 글꼴로도 쓰지 않습니다"
                                                         if no_fallback and not first.lower().startswith("malgun")
                                                         else "첫 글꼴로 쓰지 않습니다") + " (계열 글꼴로)")
                break
        ft = fam["footer"]

        def _limit(t):
            in_footer = _near(t["y"], ft["label"]["baseline"], 4) or _near(t["y"], ft["page_number"]["baseline"], 4)
            return fam["min_px"]["footer"] if in_footer else fam["min_px"]["content"]
        small = [t for t in p.texts if t["text"] and 0 < t["size"] < _limit(t) - 0.05]
        for t in small[:3]:
            rep.add("WARN", "C06", p.index, f"글자 {t['size']:g}px < {_limit(t)}px: '{t['text'][:24]}'")
        if palette:
            off = sorted({t["fill"] for t in p.texts if t["fill"] and t["fill"] not in palette} | {r["fill"] for r in p.rects if r["fill"] and r["fill"] not in palette})
            if off:
                rep.add("WARN", "C07", p.index, f"spec_lock 밖의 색: {', '.join(off[:5])}")

    # ---- G: governing
    gr = rules["governing"]
    regs = Counter()
    seen: list[tuple[int, str]] = []
    weak: list[int] = []
    thin_core: list[int] = []
    max_lines = int(gv.get("max_lines", 1))
    # 덱 거버닝 방식(확인 화면 governing_mode, 2026-12-11). 없으면 3종 모두 허용.
    deck_rules = gr.get("modes", {}).get("deck", {})
    deck_cfg = deck_rules.get(deck_mode or "", {}) if gr.get("modes", {}).get("enabled", True) else {}
    deck_label = gr.get("modes", {}).get(deck_mode or "", {}).get("label", deck_mode or "")
    deck_modes: list[str] = []
    one_line_chars = int(gv["inner_width"] / gv["size"] * gr.get("line_fill_ratio", 0.97))
    for p in content:
        g = p.governing
        if g is None:
            rep.add("ERROR", "G01", p.index, "본문 장표에 거버닝 문장이 없습니다")
            continue
        text = g["text"]
        if p.title and _similar(text, p.title["text"]) >= gr["duplicate_similarity"]:
            rep.add("ERROR", "G02", p.index, "거버닝이 제목을 그대로 반복합니다")
        for idx, prev in seen:
            if _similar(text, prev) >= gr["duplicate_similarity"]:
                rep.add("ERROR", "G03", p.index, f"P{idx:02d}의 거버닝과 같은 문장입니다")
                break
        seen.append((p.index, text))
        n = len(g["lines"])
        cnt = len(text.replace(" ", ""))
        # 거버닝 3종(2026-12-11 사용자): 한 문장(두 줄까지) · 두 문장 · 여러 문장(본문 역할, 아래는 도식).
        modes = gr.get("modes", {})
        sents = governing_sentences(text)
        mode = governing_mode(len(sents))
        mcfg = modes.get(mode, {}) if modes.get("enabled", True) else {}
        limit = max(max_lines, int(mcfg.get("max_lines", max_lines)))
        if mcfg.get("strict"):  # 2026-12-11 사용자: 두 문장은 두 줄을 넘으면 안 된다(계열 한도보다 우선)
            limit = int(mcfg["max_lines"])
        if n > limit:
            rep.add("ERROR", "G04", p.index,
                    f"거버닝이 {n}줄입니다({mcfg.get('label', '거버닝')} 최대 {limit}줄)")
        if deck_cfg and len(sents) > int(deck_cfg.get("max_sentences", 4)):
            rep.add("ERROR", "G12", p.index,
                    f"덱 거버닝 방식이 '{deck_label}'인데 이 쪽은 {len(sents)}문장입니다"
                    f"(최대 {deck_cfg['max_sentences']}문장) — 확인 화면에서 고른 방식대로 줄여 쓰세요")
        deck_modes.append(mode)
        if mcfg:
            declared = g["el"].get("data-governing-mode")
            if declared and declared != mode:
                rep.add("ERROR", "G12", p.index,
                        f"거버닝을 '{declared}'로 적었는데 문장이 {len(sents)}개입니다"
                        f"(one 1개 · two 2개 · multi 3개 이상)")
            most = int(modes.get("multi", {}).get("sentences", [3, 4])[1])
            if len(sents) > most:
                rep.add("ERROR", "G12", p.index,
                        f"거버닝이 {len(sents)}문장입니다(최대 {most}문장) — 넘는 내용은 본문 도식으로 옮기세요")
            if mode != "one":
                floor_chars = int(modes.get("min_sentence_chars", 10))
                thin = [s for s in sents if len(s.replace(" ", "")) < floor_chars]
                if thin:
                    rep.add("WARN", "G12", p.index,
                            f"거버닝 문장 '{thin[0][:16]}'이 {floor_chars}자 미만입니다 — 앞 문장에 붙이거나 내용을 채우세요")
                if detect_register(sents[0], gr) == "noun":
                    rep.add("WARN", "G12", p.index, "첫 문장이 결론(판단 문장)이 아닙니다 — 결론을 맨 앞에 두세요")
                repeat = modes.get("repeat_similarity", 0.6)
                if any(_similar(a, b) >= repeat for a, b in zip(sents, sents[1:])):
                    rep.add("WARN", "G12", p.index, "이어지는 거버닝 문장이 앞 문장을 되풀이합니다 — 근거·시사점을 쓰세요")
            if mode == "multi" and mcfg.get("needs_diagram", True) and _plain_page(p, fam, _native_parts(p)):
                rep.add("ERROR", "G12", p.index,
                        "여러 문장 거버닝은 본문 역할입니다 — 아래는 도식이어야 합니다(글 줄·표 하나만 있음)")
        # 깊이 점검(2026-12-11 사용자 승인): 정도어 · 판단 두 개 · 둘째 문장 · 마지막 문장.
        depth = gr.get("depth", {})
        if depth.get("enabled", True) and mcfg and not g["el"].get("data-governing-exempt"):
            num, basis = gr["number_pattern"], gr.get("core", {}).get("basis_pattern", "")
            impl = depth.get("implication_pattern", "")
            for s in sents:
                v = re.search(depth["vague_pattern"], s) if depth.get("vague_pattern") else None
                if v and not re.search(num, s):
                    rep.add("WARN", "G14", p.index,
                            f"정도어 '{v.group(0)}'에 수치가 없습니다 — 얼마나·몇 개인지 숫자나 기준으로 바꾸세요")
                    break
            if mode == "one" and depth.get("double_pattern"):
                d = re.search(depth["double_pattern"], text)
                if d:
                    rep.add("WARN", "G14", p.index,
                            f"한 문장에 판단이 두 개입니다('{d.group(0)}') — 하나만 남기거나 두 문장으로 나누세요")
            if mode == "two" and impl:
                first_nums = set(re.findall(r"[0-9０-９][0-9０-９.,]*", sents[0]))
                new_num = [n for n in re.findall(r"[0-9０-９][0-9０-９.,]*", sents[1]) if n not in first_nums]
                if not new_num and not re.search(impl, sents[1]) and not (basis and re.search(basis, sents[1])):
                    rep.add("WARN", "G14", p.index,
                            "둘째 문장에 새 수치도 근거·함의도 없습니다 — 이유(…에 따라)나 독자가 할 일을 쓰세요")
            if mode == "multi" and impl and not re.search(impl, sents[-1]):
                rep.add("WARN", "G14", p.index,
                        "마지막 문장에 함의·행동이 없습니다 — 그래서 무엇을 해야 하는지로 끝내세요")
        # 핵심 없는 거버닝(2026-12-11 사용자: '너무 단편적이거나 짧고 핵심이 담겨 있지 않다').
        core = gr.get("core", {})
        if core.get("enabled", True) and core.get("basis_pattern") and cnt >= gr["min_chars"] and \
                not g["el"].get("data-governing-exempt"):
            if cnt < core.get("min_chars", 30) and not re.search(gr["number_pattern"], text) \
                    and not re.search(core["basis_pattern"], text):
                thin_core.append(p.index)
                rep.add("WARN", "G13", p.index,
                        f"거버닝에 판단만 있고 근거가 없습니다({cnt}자) — 수치·기준·기한이나 이유(…해서, …에 따라)를 넣으세요")
        for ln in g["lines"]:
            if _glyph_width(ln, g["size"]) > gv["inner_width"]:
                rep.add("WARN", "G04", p.index, f"거버닝이 영역 폭({gv['inner_width']}px)을 넘습니다: '{ln[:30]}…'")
        if cnt < gr["min_chars"]:
            rep.add("WARN", "G08", p.index, f"거버닝이 너무 짧습니다({cnt}자) — 명사구가 아닌 판단 문장으로")
        if any(text.startswith(s) for s in gr["forbidden_starts"]):
            rep.add("WARN", "G06", p.index, "거버닝이 지시어로 시작합니다 — 주어로 시작")
        for ph in gr["forbidden_phrases"]:
            if ph in text:
                rep.add("WARN", "G06", p.index, f"행동 없는 구호 '{ph}' — 확인 대상·기준·행동을 붙이세요")
        if gr["question_mark_warn"] and "?" in text:
            rep.add("WARN", "G06", p.index, "거버닝이 질문형입니다 — 질문은 자가진단 장표(s20)로")
        # 사용자 반복 지적(2026-11-06·11-27·12-03·12-04): 거버닝이 장표를 소개·안내하거나
        # ("다음은 ~입니다", "~에 적었습니다", "~을 보여줍니다/짚습니다/제시합니다")
        # 내용 없는 '~합니다'로 끝난다. 거버닝은 결론이다: "X는 ~입니다", "~해야 합니다",
        # "~이 필요합니다", "~했습니다", "~하고 있습니다".
        meta = gr.get("meta", {})
        if meta.get("enabled", True) and not g["el"].get("data-governing-exempt"):
            m = re.search(meta["pattern"], text) if meta.get("pattern") else None
            v = re.search(meta["verb_pattern"], text) if meta.get("verb_pattern") else None
            if m:
                rep.add(meta.get("level", "ERROR"), "G10", p.index,
                        f"거버닝이 장표를 소개·안내합니다('{m.group(0).strip()}') — 결론 문장으로: "
                        f"'X는 ~입니다' · '~해야 합니다' · '~이 필요합니다' · '~했습니다'")
            elif v:
                rep.add(meta.get("level", "ERROR"), "G10", p.index,
                        f"거버닝이 '{v.group(0)}'로 끝나는 서술입니다 — 현황은 '~하고 있습니다', "
                        f"제언은 '~해야 합니다·~이 필요합니다', 우리가 한 일은 '~했습니다'로")
        # 2026-11-27 사용자: 본문 글자를 키우면 거버닝도 키우거나 적어도 비슷해야 한다.
        bs = gr.get("body_size", {})
        if bs.get("enabled", True):
            body = _body_text_size(p, fam, _native_parts(p))
            if body > g["size"] + bs.get("tolerance_px", 0.3):
                rep.add(bs.get("level", "ERROR"), "G11", p.index,
                        f"본문 글자({body:g}px)가 거버닝({g['size']:g}px)보다 큽니다 — 거버닝을 본문 이상으로 "
                        f"키우거나 본문을 거버닝 이하로(채움은 줄간격·상자 높이로)")
            else:
                # 주입 시험(2026-12-11): 여러 줄 본문 한 곳만 키우면 최빈 크기가 그대로라 G11이 지나가고,
                # PPTX 쪽 CB22는 거버닝이 두 줄 글머리표인 블루 바 판형에서 거버닝을 못 찾아 건너뛴다.
                # 본문 영역의 여러 줄(tspan 2개 이상) 글 상자 하나라도 거버닝보다 크면 G11.
                big = _big_body_block(p, fam, _native_parts(p), g["size"] + bs.get("tolerance_px", 0.3))
                if big:
                    rep.add(bs.get("level", "ERROR"), "G11", p.index,
                            f"여러 줄 본문('{big[1][:16]}')이 {big[0]:g}px로 거버닝({g['size']:g}px)보다 큽니다 — "
                            f"글자를 키우지 말고 줄간격·상자 높이·표로 채우세요")
        if not re.search(gr["number_pattern"], text):
            rep.add("INFO", "G07", p.index, "거버닝에 수치가 없습니다(현황·판단 장표면 핵심 수치 1개 권장)")
            no_number.append(p.index)
        reg = detect_register(text.rstrip(" ."), gr)
        regs[(p.index, reg)] = 1
        # 사용자 반복 지적(2026-11-22): 거버닝이 너무 단순함 — 주제 라벨이나 짧은 한마디는 거버닝이 아니다.
        simple = gr.get("simple", {})
        if simple.get("enabled", True) and cnt >= gr["min_chars"]:
            short = cnt < simple.get("min_chars", 18) and not re.search(gr["number_pattern"], text)
            if short or reg == "noun":
                weak.append(p.index)
                if short:
                    rep.add("WARN", "G09", p.index,
                            f"거버닝이 단순합니다({cnt}자, 수치 없음) — 대상 + 판단 + 근거(수치·기준·기한)를 한 줄에 담으세요")
        elif cnt < gr["min_chars"]:
            weak.append(p.index)
            # 주입 시험(2026-12-11): '실행 방법' 같은 주제 라벨 한 장은 덱 비율(30%)에 묻혀 WARN으로만 지나갔다.
            # 숫자 없이 명사로 끝나는 짧은 거버닝은 장표 하나만으로 ERROR(의도한 문장은 data-governing-exempt).
            # '노출도 개요'는 개조식 어미 '요'로 읽혀 빠져나갔다(주입 시험 2026-12-13) → label_endings.
            label = reg == "noun" or text.rstrip(" .").endswith(tuple(simple.get("label_endings", [])))
            if simple.get("enabled", True) and label and \
                    not re.search(gr["number_pattern"], text) and not g["el"].get("data-governing-exempt"):
                rep.add(simple.get("label_level", "ERROR"), "G09", p.index,
                        f"거버닝이 주제 라벨입니다('{text[:20]}', {cnt}자) — '대상 + 판단 + 근거' 문장으로")
    # 요약 쪽 문장 ↔ 상세 쪽 거버닝(2026-12-11 사용자 승인, G15 WARN).
    depth = gr.get("depth", {})
    if depth.get("enabled", True) and depth.get("summary_pattern"):
        pat = re.compile(depth["summary_pattern"], re.I)

        def _is_summary(p):
            return bool(pat.search(p.layout + " " + p.role + " " + (p.title["text"] if p.title else "")))

        def _pairs(s):
            s = _norm(s)
            return {s[i:i + 2] for i in range(len(s) - 1)}
        details = [_pairs(p.governing["text"]) for p in content if p.governing is not None and not _is_summary(p)]
        for p in content:
            if not details or not _is_summary(p):
                continue
            skip = {id(t["el"]) for t in (p.title, p.governing) if t}
            body = [t["text"] for t in p.texts if id(t["el"]) not in skip and t["size"] >= fam["min_px"]["content"]
                    and len(t["text"].replace(" ", "")) >= depth.get("summary_min_chars", 14)]
            loose = []
            for s in body:
                sp = _pairs(s)
                if sp and max(len(sp & d) / len(sp) for d in details) < depth.get("summary_match", 0.25):
                    loose.append(s)
            if len(body) >= 2 and len(loose) * 2 > len(body):
                rep.add("WARN", "G15", p.index,
                        f"요약 쪽 문장 {len(loose)}/{len(body)}개가 상세 쪽 거버닝과 이어지지 않습니다"
                        f"('{loose[0][:22]}…') — 요약 문장과 상세 쪽 거버닝을 같은 판단으로 맞추세요")
    simple = gr.get("simple", {})
    governed = sum(1 for p in content if p.governing is not None)
    if simple.get("enabled", True) and governed >= simple.get("min_pages", 4) and \
            len(weak) / governed > simple.get("max_share", 0.3):
        rep.add("ERROR", "G09", 0,
                f"단순한 거버닝이 {len(weak)}/{governed}장입니다(허용 {simple.get('max_share', 0.3):.0%}) — "
                f"P{', P'.join(str(i) for i in weak[:12])}: 주제 라벨·짧은 명사구를 '대상 + 판단 + 근거' 문장으로 다시 쓰세요")
    number_floor = gr.get("specific_min_number_share", 0.3)
    if content_detail == "specific" and governed >= simple.get("min_pages", 4) and \
            (governed - len(no_number)) / governed < number_floor:
        rep.add("WARN", "G07", 0,
                f"내용 구체성을 '구체형'으로 골랐는데 수치가 있는 거버닝이 {governed - len(no_number)}/{governed}장입니다"
                f"(기준 {number_floor:.0%} 이상) — 현황·판단 장표의 거버닝에 핵심 수치를 넣거나 '요약형'으로 바꾸세요")
    share_floor = deck_cfg.get("min_share")
    if share_floor and len(deck_modes) >= simple.get("min_pages", 4):
        matched = sum(1 for m in deck_modes if m == deck_mode)
        if matched / len(deck_modes) < share_floor:
            rep.add("WARN", "G12", 0,
                    f"덱 거버닝 방식이 '{deck_label}'인데 그 방식으로 쓴 쪽이 {matched}/{len(deck_modes)}장입니다"
                    f"(기준 {share_floor:.0%} 이상) — 대부분의 쪽을 같은 방식으로 맞추세요")
    core = gr.get("core", {})
    if core.get("enabled", True) and governed >= simple.get("min_pages", 4) and \
            len(thin_core) / governed > core.get("max_share", 0.3):
        rep.add("ERROR", "G13", 0,
                f"근거 없는 거버닝이 {len(thin_core)}/{governed}장입니다(허용 {core.get('max_share', 0.3):.0%}) — "
                f"P{', P'.join(str(i) for i in thin_core[:12])}: 수치·기준·기한이나 이유를 넣어 다시 쓰세요")
    reg_counts = Counter(r for (_, r) in regs)
    main_reg = register
    if register == "auto":
        core = {k: v for k, v in reg_counts.items() if k in ("external", "internal")}
        main_reg = max(core, key=core.get) if core else "external"
    for (idx, r) in regs:
        if r in ("external", "internal") and r != main_reg:
            rep.add("WARN", "G05", idx, f"거버닝 문체가 덱 기준({main_reg})과 다릅니다({r}). 한 덱에 한 문체")
        if r == "noun":
            rep.add("WARN", "G05", idx, "거버닝이 명사로 끝납니다 — 완결 문장(외부) 또는 개조식(내부)으로")

    # ---- T: title
    tr = rules["title"]
    titles = [(p, p.title["text"]) for p in content if p.title]
    numbered = 0
    for p, t in titles:
        body = re.sub(tr["numbering_regex"], "", t).strip(" ./-–")
        if re.match(tr["numbering_regex"], t):
            numbered += 1
        n = len(body.replace(" ", ""))
        if n < tr["min_chars"] or n > tr["max_chars"]:
            rep.add("WARN", "T01", p.index, f"제목 길이 {n}자 (권장 {tr['min_chars']}–{tr['max_chars']}): '{t[:30]}'")
        if any(body.endswith(e) for e in tr["sentence_endings"]) or body.endswith("?"):
            rep.add("WARN", "T02", p.index, f"제목은 주제 명사구로: '{t[:30]}'")
    if titles and 0 < numbered < len(titles):
        rep.add("WARN", "T03", 0, f"제목 번호가 일부 장표에만 있습니다 ({numbered}/{len(titles)})")
    tc = Counter(_norm(re.sub(r"\(\d+/\d+\)|\(계속\)", "", t)) for _, t in titles)
    for key, c in tc.items():
        if c >= tr["repeat_limit"] and not re.match(r"목차|차례|contents", key):  # dividers repeat the TOC page
            pages_ = [p.index for p, t in titles if _norm(re.sub(r"\(\d+/\d+\)|\(계속\)", "", t)) == key]
            marks = [t for p, t in titles if p.index in pages_ and re.search(r"\(\d+/\d+\)", t)]
            if len(marks) < c:
                rep.add(tr.get("repeat_level", "WARN"), "T04", pages_[0], f"같은 제목이 {c}장 반복됩니다(P{pages_}) — 장표마다 제목에 주제를 적으세요('절 : 주제'), 이어지는 장표는 (n/N) 표기")

    # ---- O: TOC ↔ chapters
    def _is_toc(layout):
        return any(layout.startswith(x) for x in rules["toc"]["layouts"]) or layout in ("toc", "toc-pages")

    def _toc_page(p):
        """Layout key, page role or file name (flat hand-drawn pages carry no layout)."""
        name = p.path.stem.lower().split("__")[0]  # `NN_<layout>__<label>`: the label may say 목차도식
        parts = re.split(r"[_\-\s]+", name)
        return (_is_toc(p.layout) or "toc" in p.role.lower()
                or any(k in parts for k in rules["toc"].get("file_keywords", ["toc", "목차"])))

    def _slot(t, rx):
        return any(re.match(rx, s or "") for s in (t["group"], t["id"]))

    toc_pages = [p for p in pages if _toc_page(p)]
    nt = rules["toc"].get("native_table", {"required": True, "level": "ERROR"})
    if nt.get("required", True) and fam.get("toc_native_table", True):
        for p in toc_pages:
            if not any((el.get("data-pptx-native") or "").strip() == "table" for el in p.root.iter()):
                rep.add(nt.get("level", "ERROR"), "O03", p.index,
                        "목차가 표가 아닙니다 — 행 간격으로 놓은 글상자는 아래가 비고 세로 가운데 정렬이 안 됩니다. "
                        "목차 템플릿(표) 또는 data-pptx-native=\"table\"(셀 valign ctr, 행이 바닥선까지)로 바꾸세요")
    # Body tables: a header band and ruled rows drawn as rect+text export as loose shapes, not a PowerPoint table
    st = rules.get("native_objects", {}).get("shape_table", {"enabled": True, "level": "ERROR"})
    if st.get("enabled", True):
        for p in pages:
            if p in toc_pages:
                continue
            for gid in _shape_tables(p, st):
                rep.add(st.get("level", "ERROR"), "O04", p.index,
                        f"표 그룹 '{gid}'에 data-pptx-native=\"table\"이 없어 PPTX에서 표가 아닌 도형·글상자로 나옵니다 — "
                        "표 페이로드(<metadata data-pptx-native=\"table\">)로 감싸고 --native-objects로 내보내세요")
    # O05 (2026-12-11, 재발 R19): 네이티브 표는 <metadata>로 다시 만든다. 보이는 SVG 글자만 고치면 미리보기는
    # 바뀌어도 PPTX에는 옛 글자·크기가 나간다 — 보이는 글자가 메타데이터에 없거나 크기가 다르면 알린다.
    mm = rules.get("native_objects", {}).get("svg_metadata_mismatch", {"enabled": True, "level": "WARN"})
    if mm.get("enabled", True):
        text_keys = {"", "text", "rows", "columns", "label", "title", "header", "headers", "cells",
                     "paragraphs", "runs", "lines"}

        def _flat(v, out: list, sizes: list, key: str = "") -> None:
            if isinstance(v, str):
                if key in text_keys:  # cell text only — never colour/align/border strings
                    out.append(v)
            elif isinstance(v, (int, float)) and "size" in key:
                sizes.append(float(v))
            elif isinstance(v, list):
                for x in v:
                    _flat(x, out, sizes, key)
            elif isinstance(v, dict):
                for k, x in v.items():
                    _flat(x, out, sizes, k)

        for p in pages:
            by_el = {id(t["el"]): t for t in p.texts}
            for el in p.root.iter():
                if (el.get("data-pptx-native") or "").strip() != "table":
                    continue
                md = next((c for c in el if _local(c.tag) == "metadata"), None)
                try:
                    tb = json.loads(md.text or "{}") if md is not None else {}
                except ValueError:
                    continue
                strs, sizes = [], []
                _flat(tb, strs, sizes)
                blob = re.sub(r"\s+", "", "".join(strs))
                if not blob:
                    continue
                vis = [by_el[id(d)] for d in el.iter() if id(d) in by_el and by_el[id(d)]["text"].strip()]
                lost = [t["text"].strip() for t in vis if re.sub(r"\s+", "", t["text"]) not in blob]
                off = [t["size"] for t in vis if sizes and t["size"] > 0 and min(abs(t["size"] - s) for s in sizes) > 0.6]
                if lost or off:
                    what = f"글자 '{lost[0][:20]}'" if lost else f"크기 {off[0]:g}px(메타데이터 {', '.join(f'{s:g}' for s in sorted(set(sizes)))})"
                    rep.add(mm.get("level", "WARN"), "O05", p.index,
                            f"네이티브 표의 보이는 SVG {what}가 <metadata>와 다릅니다 — PPTX는 메타데이터로 만들어지므로 메타데이터를 고치세요")
    if toc_pages:
        toc = toc_pages[0]
        items = [t["text"] for t in toc.texts if _slot(t, fam.get("toc_item_regex", r"toc-(item-)?\d+-title"))]
        chapter_titles = [t for _, t in titles]
        for item in items:
            core = re.sub(tr["numbering_regex"], "", item).strip(" ./-–")
            if len(core) < rules["toc"]["match_min_chars"]:
                continue
            cands = chapter_titles + [t["text"] for p in pages for t in p.texts
                                      if (p.layout in rules["toc"]["divider_layouts"] and t["size"] >= 24)
                                      or (p.is_exempt(exempt) and not _is_toc(p.layout) and t["size"] >= 14)]
            if not any(core[:6] in ct or _similar(core, ct.split("/")[0]) > 0.5 for ct in cands):
                rep.add("WARN", "O01", toc.index, f"목차 항목 '{item}'에 대응하는 장 제목·장 구분을 찾지 못했습니다")
        ranges = [t["text"] for t in toc.texts if _slot(t, r"toc-\d+-pages")]
        last = 0
        for r in ranges:
            m = re.findall(r"\d+", r)
            if not m:
                continue
            a, b = int(m[0]), int(m[-1])
            if a < last or b > len(pages) or a > b:
                rep.add("WARN", "O02", toc.index, f"목차 쪽 범위 '{r}'가 순서·총 장수({len(pages)})와 맞지 않습니다")
            last = b
    elif deck_type in ("lecture", "handout", "kickoff", "final", "seminar", "insight") and not (
            content_spec is not None and deck_type in content_spec["report_types"]):  # R01 reports it
        rep.add("WARN", "O01", 0, "목차 장표가 없습니다(교육·착수·최종·세미나·리포트는 목차 필수)")

    # ---- S: structure
    st = rules["structure"]
    layouts = [p.layout for p in content]
    run_len, prev = 0, None
    for p in content:
        run_len = run_len + 1 if p.layout == prev else 1
        prev = p.layout
        if run_len == st["max_consecutive_same_layout"] + 1:
            rep.add("INFO", "S01", p.index, f"같은 레이아웃이 {run_len}장 연속입니다({p.layout}) — 리듬 점검")
    if layouts:
        top, c = Counter(layouts).most_common(1)[0]
        if c / len(layouts) > st["max_share_single_layout"] and len(layouts) >= 6:
            rep.add("WARN", "S01", 0, f"본문의 {c/len(layouts):.0%}가 한 레이아웃({top})입니다")
    # 사용자 반복 지적(2026-10-21~12-04, 7회): 도식화 없이 표 하나·글 나열만인 장표가 많다.
    # 교육·제안·설명 덱은 ERROR, 벤치마킹·보고(감점 문항 표 등)는 경고.
    pp = st.get("plain_pages", {})
    if pp.get("enabled", True) and len(content) >= pp.get("min_pages", 4):
        plain = [p.index for p in content if p.governing is not None and _plain_page(p, fam, _native_parts(p))]
        share = len(plain) / len(content)
        if share > pp.get("max_share", 0.5):
            level = "ERROR" if (deck_type or "") in pp.get("error_deck_types", []) else "WARN"
            rep.add(level, "S05", 0,
                    f"도식 없는 장표(글 나열·표 하나뿐)가 {len(plain)}/{len(content)}장({share:.0%}, 허용 "
                    f"{pp.get('max_share', 0.5):.0%})입니다 — P{', P'.join(str(i) for i in plain[:12])}: "
                    f"단계·비교·구조를 카드·흐름·매트릭스 도식으로 바꾸세요"
                    + ("" if deck_type else " (덱 유형 미지정이라 경고 — 교육·제안·설명 덱은 --deck-type을 주면 오류)"))
    # R01 (content-requirements) supersedes S03 for the report types it covers.
    covered = content_spec is not None and deck_type in content_spec["report_types"]
    if deck_type:
        all_layouts = set(p.layout for p in pages)
        for group in ([] if covered else st["required_layouts"].get(deck_type, [])):
            if not any(_layout_in(l, group) for l in all_layouts):
                rep.add("WARN", "S03", 0, f"{deck_type} 덱 필수 레이아웃 없음: {group.replace('|', ' 또는 ')}")
        closing = st["closing_layouts"].get(deck_type, [])
        tail = [p.layout for p in content[-3:]]
        if closing and not any(c in l for l in tail for c in closing):
            rep.add("WARN", "S02", content[-1].index if content else 0, f"{deck_type} 마무리 세트({', '.join(closing)}) 중 하나가 마지막 3장에 없습니다")
    for p in content:
        fm = p.slot_text("final-message") or p.slot_text("synthesis") or p.slot_text("conclusion") or p.slot_text("next-action")
        if fm and p.governing and _similar(fm["text"], p.governing["text"]) >= 0.6:
            rep.add("WARN", "S04", p.index, "결론 박스가 거버닝과 거의 같습니다 — '그래서 무엇을 할지'만")

    # ---- L: layout balance (content_balance_check CB01–CB07) in the same gate.
    # 사용자 반복 지적(2026-11-22): 하단 공백·목차 하단 공백이 경고로만 지나가
    # 다시 나왔다. 수준은 qaqc-v21.json `layout_balance.levels`가 정한다.
    lb = rules.get("layout_balance", {})
    if lb.get("enabled", True):
        # CB08–CB11 (2026-12-03): 개체 안 여백 — 사용자가 최종보고 덱에서 직접
        # 글자·줄간격·정렬을 고친 기준. CB08(상자 글 채움 60% 미만)만 ERROR.
        # 2026-12-07 사용자 반복 지적: CB07(폭이 남는 줄바꿈)·CB09(표 행 여백)·CB11(표 정렬 섞임)도
        # 경고로 지나가 다시 나왔다 → ERROR.
        levels = {"CB01": "WARN", "CB02": "ERROR", "CB03": "ERROR", "CB05": "WARN", "CB06": "WARN", "CB07": "ERROR",
                  "CB08": "ERROR", "CB09": "ERROR", "CB10": "WARN", "CB11": "ERROR",
                  "CB12": "ERROR",  # 2026-12-04 사용자: 같은 개체는 같은 글자 크기
                  "CB13": "ERROR",  # 2026-10-21~11-27 사용자 4회: 개체끼리 윗선·아랫선이 안 맞음
                  "CB15": "ERROR",  # 2026-12-07 사용자: 제목·본문을 한 도형에 넣어 가운데로 몰림 → 제목 도형 + 본문 도형
                  "CB16": "ERROR",  # 2026-12-08 사용자: 내용이 많아지면 표·글이 늘어나 아래 개체와 겹침(PPTX)
                  "CB17": "ERROR",  # 2026-12-08 사용자: 수식이 틀 위에 붙고 아래만 빔(PPTX)
                  # 2026-12-10 사용자: AI가 만든 티 — 0.5pt 아닌 글자 크기·줄간격(CB18), 표 셀 세로 가운데 아님(CB19),
                  # 개체 좌우 안쪽 여백 다름·0.05cm 아님(CB20). 모두 최신 내보내기 PPTX에서 잰다.
                  "CB18": "ERROR", "CB19": "ERROR", "CB20": "ERROR",
                  # 2026-12-10 사용자: 표 행·열 간격 동일·짧은 열 가운데·서술 열 왼쪽(CB21),
                  # 글자 키우기는 거버닝·전체 본문보다 크지 않게(CB22).
                  "CB21": "ERROR", "CB22": "ERROR",
                  **lb.get("levels", {})}
        try:
            import content_balance_check as cb
        except Exception as exc:  # noqa: BLE001 - a bundle without the checker still runs the other gates
            cb = None
            rep.add("WARN", "CB00", 0, f"content_balance_check를 불러오지 못해 여백 검사를 건너뜁니다: {exc}")
        for p in (pages if cb else []):
            if p not in toc_pages and p not in content:
                continue
            try:
                found = cb.check_file(p.path, False)
            except Exception as exc:  # noqa: BLE001
                rep.add("WARN", "CB00", p.index, f"여백 검사 실패: {exc}")
                continue
            per_code = Counter()
            for f in found:
                level = levels.get(f.code)
                if level is None or f.code == "CB04":       # CB04 = O03
                    continue
                per_code[f.code] += 1
                if per_code[f.code] > lb.get("max_items_per_page", 3):
                    continue
                msg = f.note or f"상자 {f.box}: 위 여백 {f.gap_top:g}px · 아래 여백 {f.gap_bottom:g}px — 내용 묶음을 상자 세로 가운데로"
                rep.add(level, f.code, p.index, msg)

        # CB16 (2026-12-08 사용자): 내용이 많아지면 PowerPoint가 표 행을 글 높이만큼 늘려 아래 개체와
        # 겹친다 — SVG에서는 안 보이므로 프로젝트의 최신 내보내기 PPTX를 잰다. SVG보다 오래된 PPTX는
        # 건너뛰고(다시 내보낸 뒤 실행), 내보내기와 수식 삽입은 행 높이를 틀 안에서 자동으로 맞춘다.
        decks = [d for d in (project / "exports").glob("*.pptx") if not d.name.startswith(("_", "~$"))] \
            if (project / "exports").is_dir() else []
        if decks and levels.get("CB16", "ERROR") != "OFF":
            deck = max(decks, key=lambda d: d.stat().st_mtime)
            newest_svg = max((p.path.stat().st_mtime for p in pages), default=0.0)
            if deck.stat().st_mtime + 1 < newest_svg:
                rep.add("WARN", "CB16", 0, f"{deck.name}이 SVG보다 오래되어 넘침·겹침·수식 여백·0.5pt·셀 정렬·안쪽 여백·표 행열·글자 과대(CB16–CB22) 검사를 건너뜀 — 내보낸 뒤 다시 실행")
            else:
                try:
                    import pptx_fill_check
                    found = [f for f in pptx_fill_check.check(deck) if f["code"] in ("CB16", "CB17", "CB18", "CB19", "CB20", "CB21", "CB22")]
                except Exception as exc:  # noqa: BLE001
                    rep.add("WARN", "CB16", 0, f"PPTX 넘침·겹침 검사 실패({deck.name}): {exc}")
                else:
                    for f in found:
                        rep.add(levels.get(f["code"], "ERROR"), f["code"], f["page"], f"[{deck.name}] {f['msg']}")

    # ---- W01 (2026-12-10 사용자): 순우리말 직역('주고받기'·'칸')과 비업무 어투('~해요'·'여러분'·이모지)는
    # AI가 만든 티가 난다. 단어 목록은 business-wording-v38.json, 같은 검사를 pptx_fill_check가 PPTX에도 한다.
    try:
        import business_wording as bw
    except Exception:  # noqa: BLE001 - a bundle without the lexicon still runs the other gates
        bw = None
    for p in (pages if bw else []):
        exempt: set[int] = set()
        for el in p.root.iter():
            if el.get("data-wording-exempt"):
                exempt.update(id(d) for d in el.iter())
        chunks = [t["text"] for t in p.texts if id(t["el"]) not in exempt]
        for tbl in _native_parts(p)[1]:
            chunks.extend(bw.strings(tbl))
        seen_words: set[str] = set()
        for hit in (h for c in chunks for h in bw.find(c)):
            if hit["word"] in seen_words:
                continue
            seen_words.add(hit["word"])
            rep.add(hit["level"], "W01", p.index, bw.message(hit))

    # ---- S06 (2026-12-11; 사용자 12-04): 교육 설명자료(explainer)는 읽고 이해하는 해설 — 학습 목표·점검
    # 질문·자가진단·퀴즈 쪽을 넣지 않는다. 규칙 문장만 있던 것을 게이트로(재발 R21).
    ex = rules.get("explainer_forbid", {})
    if deck_type in ex.get("deck_types", []):
        for p in pages:
            if p.root.get("data-s06-exempt"):  # a page that lists section names of other deck types
                continue
            for t in p.texts:
                m = re.search(ex["regex"], t["text"])
                if m:
                    rep.add(ex.get("level", "ERROR"), "S06", p.index,
                            f"설명자료에 '{m.group(0)}' 쪽·문구가 있습니다 — 학습 목표·점검 질문·자가진단 없이 설명만")
                    break

    # ---- M: editable equations (v30). Formulas must be data-pptx-equation
    # carriers so they export as native OMML; reduction decks are strict.
    strict_math = (business_type or "").startswith("reduction")
    for p in pages:
        carriers = 0
        for t in p.texts:
            latex = t["el"].get("data-pptx-equation")
            if latex is not None:
                carriers += 1
                try:
                    parse_latex(latex)
                except EquationError as exc:
                    rep.add("ERROR", "M01", p.index, f"수식 LaTeX를 OMML로 바꿀 수 없습니다({t['id'] or '-'}): {exc}")
                continue
            for line in t["lines"]:
                if FORMULA_LIKE.search(line):
                    rep.add("ERROR" if strict_math else "WARN", "M02", p.index,
                            f"수식이 일반 텍스트입니다 — data-pptx-equation으로 바꾸세요: '{line[:40]}'")
                elif strict_math and len(line) <= 120 and WORD_FORMULA.search(line):
                    rep.add("WARN", "M02", p.index,
                            f"말로 쓴 산정식으로 보입니다 — 편집 가능한 수식(data-pptx-equation)으로 바꾸세요: '{line[:40]}'")
        page_text = " ".join(t["text"] for t in p.texts)
        if strict_math and carriers == 0 and re.search(r"모니터링\s?(인자|변수|항목)|Monitoring\s+Parameter", page_text):
            rep.add("WARN", "M03", p.index, "모니터링 인자 장표에 수식 기호가 없습니다 — 인자 열은 data-pptx-equation 기호로")

    # ---- R/B/Q: TOC and must-have content per report type × business type (v25)
    content_res = {}
    if content_spec is not None:
        content_res = content_check.check(content_check.pages_from_svg(pages), deck_type, business_type,
                                          content_spec, rep.add)
        business_type = content_res.get("business_type") or business_type

    summary = {
        "project": str(project), "family": family, "deck_type": deck_type, "business_type": business_type,
        "register": main_reg, "governing_mode": deck_mode, "sections_missing": content_res.get("sections_missing", []),
        "pages": len(pages), "content_pages": len(content),
        "errors": rep.count("ERROR"), "warnings": rep.count("WARN"), "infos": rep.count("INFO"),
        "layouts": dict(Counter(p.layout for p in pages)),
    }
    return rep, summary


def write_report(project: Path, rep: Report, summary: dict, json_out: Path | None):
    out_dir = project / "analysis"
    out_dir.mkdir(exist_ok=True)
    md = [f"# INNerGEN QA/QC 보고 — {project.name}", "",
          f"- 계열: {summary.get('family')} · 덱 유형: {summary.get('deck_type') or '미지정'} · 사업 성격: {summary.get('business_type') or '미지정'} · 거버닝 문체 기준: {summary.get('register')} · 거버닝 방식: {summary.get('governing_mode') or '미지정'}",
          f"- 장수 {summary.get('pages')} (본문 {summary.get('content_pages')}) · ERROR {summary.get('errors')} · WARN {summary.get('warnings')} · INFO {summary.get('infos')}", "",
          "| 수준 | 코드 | 장 | 내용 |", "|---|---|---|---|"]
    order = {"ERROR": 0, "WARN": 1, "INFO": 2}
    for it in sorted(rep.items, key=lambda i: (order[i["level"]], i["page"], i["code"])):
        md.append(f"| {it['level']} | {it['code']} | {('P%02d' % it['page']) if it['page'] else '덱'} | {it['message']} |")
    md += ["", "코드: C 화면 고정 요소 · G 거버닝 · T 제목 · O 목차 · S 구조 · R 보고 유형 목차·필수 내용 · B 사업 성격 필수 내용 · Q 잔재·금지 표현 · M 편집 가능 수식. "
           "규칙표: qaqc-v21.json(C·G·T·O·S), content-requirements-v25.json(R·B·Q), 설명: qaqc-v21.md, content-requirements-v25.md"]
    (out_dir / "innergen_qaqc_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    data = {"summary": summary, "items": rep.items}
    (out_dir / "innergen_qaqc_report.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if json_out:
        json_out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    configure_utf8_stdio()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("--deck-type", default=None, help="lecture|handout|seminar|proposal|kickoff|weekly|biweekly|monthly|diagnosis|interim|final|briefing|benchmark|insight")
    ap.add_argument("--business-type", default=None, help="cdp_disclosure|regulatory|reduction|inventory|lca_product|climate_risk|esg_rating|climate_education|climate_tech (default: design_spec.md innergen_business_type)")
    ap.add_argument("--register", default="auto", choices=["auto", "external", "internal"])
    ap.add_argument("--family", default=None, help="innergen_basic|innergen_basic_slim|innergen_basic_proposal|innergen_lecture|innergen_lecture_v20|innergen_business|innergen_final_report|final_report_960|innercarry (default: design_profile_v17.json + chrome detection)")
    ap.add_argument("--governing-mode", default=None, choices=["one", "two", "multi"],
                    help="deck governing-message mode (default: design_profile_v17.json adjustments.governing_mode from the Confirm UI)")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--json", type=Path, default=None)
    ap.add_argument("--no-write", action="store_true",
                    help="check only: do not write <project>/analysis/innergen_qaqc_report.* (use for trial runs on someone else's project)")
    args = ap.parse_args(argv)
    rules = json.loads(RULES_PATH.read_text(encoding="utf-8"))
    rep, summary = run(args.project, args.deck_type, args.register, args.family, rules, args.business_type,
                       args.governing_mode)
    if args.no_write:
        if args.json:
            args.json.write_text(json.dumps({"summary": summary, "items": rep.items}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    else:
        write_report(args.project, rep, summary, args.json)
    for it in rep.items:
        if it["level"] == "INFO":
            continue
        print(f"[{it['level']}] {it['code']} P{it['page']:02d} {it['message']}")
    print(f"[innergen_qaqc] family {summary.get('family')} · {summary.get('deck_type') or '-'} × {summary.get('business_type') or '-'} · {summary.get('pages')} pages · ERROR {summary.get('errors')} · WARN {summary.get('warnings')} · INFO {summary.get('infos')} · report: {'(--no-write, 저장 안 함)' if args.no_write else args.project / 'analysis/innergen_qaqc_report.md'}")
    if summary.get("errors") or (args.strict and summary.get("warnings")):
        print("[innergen_qaqc] FAIL")
        return 1
    print("[innergen_qaqc] PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
