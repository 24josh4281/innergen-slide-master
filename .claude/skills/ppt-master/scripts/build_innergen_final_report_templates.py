#!/usr/bin/env python3
"""Build the 이너젠 블루 바 deck templates (`innergen_final_report`, 16:9 960×540).

Geometry is measured from two internal final-report decks that share one chrome,
whose content pages are drawn by an internal builder. Only the chrome is reused; no client
wording, figures or contact details go into the templates.

    python -X utf8 scripts/build_innergen_final_report_templates.py

Writes templates/decks/innergen_final_report/{templates,images}/ and leaves
design_spec.md (hand-written) alone. Re-run after changing a coordinate here.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from xml.sax.saxutils import escape

SKILL = Path(__file__).resolve().parents[1]
DECKS = SKILL / "templates" / "decks"
OUT = DECKS / "innergen_final_report"
BIZ_IMAGES = DECKS / "innergen_business" / "images"

FONT = 'Pretendard, "Malgun Gothic", sans-serif'
BLUE, MBLUE, HEAD, LBLUE = "#2F62F0", "#518FFF", "#D6E2FB", "#EEF3FE"
TEXT, MUTED, GREY, BORDER, PNUM, NAVY = "#000000", "#595959", "#808080", "#BFBFBF", "#A6A6A6", "#0F243F"
OFF = "#A6A6A6"
WHITE = "#FFFFFF"

MASTER = ('xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
          'viewBox="0 0 960 540" data-pptx-master="innergen-final-master-16x9" '
          'data-pptx-master-name="이너젠 블루 바 16:9"')
BG = ('<rect id="master-bg" x="0" y="0" width="960" height="540" fill="#FFFFFF" '
      'data-pptx-layer="master" data-pptx-editable="false"/>')


def head(layout: str, name: str, extra: str = "") -> str:
    return (f'<svg {extra}{MASTER} data-pptx-layout="innergen-final-{layout}" '
            f'data-pptx-layout-name="이너젠 블루 바 {name}">\n{BG}\n')


def fixed(tag: str) -> str:
    """Layout-layer decoration (not editable on the slide)."""
    return tag.replace("/>", ' data-pptx-layer="layout" data-pptx-editable="false"/>', 1)


def ph(gid: str, kind: str, bounds: str, x: float, y: float, token: str, size: float,
       weight: int = 400, fill: str = TEXT, anchor: str | None = None, idx: int | None = None) -> str:
    a = f' text-anchor="{anchor}"' if anchor else ""
    i = f' data-pptx-placeholder-idx="{idx}"' if idx is not None else ""
    return (f'<g id="{gid}" data-pptx-placeholder="{kind}"{i} data-pptx-placeholder-bounds="{bounds}">'
            f'<text id="{gid}-carrier" data-pptx-placeholder-carrier="true" x="{x}" y="{y}"{a} '
            f"font-family='{FONT}' font-size=\"{size}\" font-weight=\"{weight}\" fill=\"{fill}\">{token}</text></g>")


def label(gid: str, x: float, y: float, s: str, size: float, fill: str, weight: int = 400,
          anchor: str | None = None) -> str:
    a = f' text-anchor="{anchor}"' if anchor else ""
    return (f'<text id="{gid}" x="{x}" y="{y}"{a} font-family=\'{FONT}\' font-size="{size}" '
            f'font-weight="{weight}" fill="{fill}" data-pptx-layer="layout" data-pptx-editable="false">'
            f"{escape(s)}</text>")


def ordered(parts: list[str]) -> str:
    """Paint order the exporter requires: layout decoration first, then slide content."""
    fixed_parts = [x for x in parts if 'data-pptx-layer="layout"' in x and "data-pptx-placeholder=" not in x]
    return "\n".join(fixed_parts + [x for x in parts if x not in fixed_parts])


def image(gid: str, x: float, y: float, w: float, h: float, href: str) -> str:
    return fixed(f'<image id="{gid}" x="{x}" y="{y}" width="{w}" height="{h}" '
                 f'xlink:href="../images/{href}" preserveAspectRatio="xMidYMid meet"/>')


# ---------------------------------------------------------------------------
# Native table (cell text inside cells; svg_to_pptx --native-objects)
# ---------------------------------------------------------------------------

def _cell(text: str, *, fill=WHITE, color=TEXT, bold=False, size=11.0, align="l", row_span=None):
    line = {"style": "solid", "color": BORDER, "width": 0.75}
    c = {"paragraphs": [{"runs": [{"text": text or " ", "bold": bold, "font_size": size, "color": color}],
                         "align": align}],
         "align": align, "valign": "ctr", "fill": fill,
         "padding": {"left": 6, "right": 4, "top": 1, "bottom": 1},
         "borders": {"left": line, "right": line, "top": line, "bottom": line}}
    if row_span:
        c["row_span"] = row_span
    return c


def native_table(gid: str, x: float, y: float, widths: list[float], heights: list[float],
                 rows: list[list[dict]], extra_attr: str = "") -> str:
    """rows[0] is the header. A cell with row_span covers the cells below it; those
    rows carry {"merged": True}, written as a blank "" cell so the grid stays square."""
    svg = []
    yy = y
    for ri, row in enumerate(rows):
        xx = x
        for ci, c in enumerate(row):
            w = widths[ci]
            if c.get("merged"):
                xx += w
                continue
            span = c.get("row_span", 1)
            hh = sum(heights[ri:ri + span])
            svg.append(f'<rect x="{xx:.1f}" y="{yy:.1f}" width="{w:.1f}" height="{hh:.1f}" fill="{c["fill"]}" '
                       f'stroke="{BORDER}" stroke-width="0.75"/>')
            run = c["paragraphs"][0]["runs"][0]
            fs = run["font_size"]
            ty = yy + hh / 2 + fs * 0.35
            if c["align"] == "ctr":
                tx, anchor = xx + w / 2, ' text-anchor="middle"'
            else:
                tx, anchor = xx + 6, ""
            svg.append(f'<text x="{tx:.1f}" y="{ty:.1f}"{anchor} font-family=\'{FONT}\' font-size="{fs}" '
                       f'font-weight="{700 if run["bold"] else 400}" fill="{run["color"]}">'
                       f'{escape(run["text"].strip())}</text>')
            xx += w
        yy += heights[ri]
    meta_rows = [["" if c.get("merged") else c for c in r] for r in rows]
    payload = {"x": x, "y": y, "width": round(sum(widths), 2), "height": round(sum(heights), 2),
               "columns": meta_rows[0], "rows": meta_rows[1:], "header_rows": 1,
               "column_widths": widths, "row_heights": heights,
               "style": {"font_family": "Pretendard", "font_size": 11, "band_row": False}}
    return (f'<g id="{gid}" data-pptx-native="table"{extra_attr}><metadata data-pptx-native="table">'
            f"{escape(json.dumps(payload, ensure_ascii=False))}</metadata>" + "".join(svg) + "</g>")


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

def cover() -> str:
    return head("cover", "표지") + ordered([
        fixed(f'<rect id="cover-accent" x="53" y="123" width="4.3" height="32.6" fill="{BLUE}"/>'),
        ph("cover-eyebrow", "subtitle", "67 122 576 31", 67, 144, "{{SUBTITLE}}", 16, 700, MBLUE, idx=1),
        ph("cover-title", "title", "65 163 520 110", 65, 200, "{{TITLE}}", 32, 700, TEXT),
        ph("cover-date", "date", "65 328 384 27", 65, 346, "{{DATE}}", 14.67, 400, "#6B7280"),
        image("cover-illustration", 599, 249.6, 343.7, 275.5, "innergen_isometric.png"),
        image("cover-logo", 65.3, 443.5, 95, 62.4, "innergen-logo-cover-blue.png"),
    ]) + "\n</svg>\n"


TOC_EXAMPLE = [  # (chapter, [(section, pages)]) — neutral example rows, replaced per deck
    ("1. {{CH_1}}", [("(1) {{SEC_1_1}}", "3")]),
    ("2. {{CH_2}}", [("(1) {{SEC_2_1}}", "5–7"), ("(2) {{SEC_2_2}}", "8–11"), ("(3) {{SEC_2_3}}", "12–14")]),
    ("3. {{CH_3}}", [("(1) {{SEC_3_1}}", "16–22"), ("(2) {{SEC_3_2}}", "23")]),
    ("4. {{CH_4}}", [("(1) {{SEC_4_1}}", "25–27"), ("(2) {{SEC_4_2}}", "28–29"),
                     ("(3) {{SEC_4_3}}", "30–31"), ("(4) {{SEC_4_4}}", "32–34")]),
]


def toc_part(current: int = 1) -> str:
    fs = 11  # 8.2pt in the delivered decks
    rows = [[_cell("장", fill=HEAD, bold=True, size=fs, align="ctr"),
             _cell("세부 내용", fill=HEAD, bold=True, size=fs, align="ctr"),
             _cell("쪽", fill=HEAD, bold=True, size=fs, align="ctr")]]
    for k, (ch, secs) in enumerate(TOC_EXAMPLE, 1):
        on = k == current
        for j, (sec, pg) in enumerate(secs):
            first = (_cell(ch, fill=BLUE if on else WHITE, color=WHITE if on else OFF, bold=True, size=fs,
                           row_span=len(secs) if len(secs) > 1 else None)
                     if j == 0 else {"merged": True})
            rows.append([first,
                         _cell(sec, fill=LBLUE if on else WHITE, color=TEXT if on else OFF, bold=on, size=fs),
                         _cell(pg, fill=LBLUE if on else WHITE, color=TEXT if on else OFF, bold=on, size=fs,
                               align="ctr")])
    n = len(rows) - 1
    heights = [22.0] + [round(323.0 / n, 2)] * n
    table = native_table("toc-table", 66, 152, [148.0, 312.0, 50.0], heights, rows,
                         ' data-toc-style="chapter-merged" data-toc-current="1"')
    return head("toc-part", "목차·간지(PART)") + ordered([
        ph("page-number", "slide-number", "900 10 38 18", 938, 24, "{{PAGE_NUM}}", 11, 400, PNUM, "end", idx=12),
        ph("part-label", "body", "65 52 200 26", 65.3, 70, "{{PART_LABEL}}", 17, 700, MBLUE, idx=2),
        ph("part-title", "title", "65 93 500 38", 65, 118, "{{PART_TITLE}}", 25, 700, TEXT),
        ph("part-lead", "body", "65 126 500 19", 65.5, 140, "{{PART_LEAD}}", 12.5, 400, MUTED, idx=3),
        table,
        image("toc-illustration", 599, 272.9, 344, 229.8, "innergen_isometric.png"),
    ]) + "\n</svg>\n"


def chrome(layout: str, name: str, exempt: str = "") -> list[str]:
    extra = f'data-balance-exempt="{exempt}" ' if exempt else ""
    return [head(layout, name, extra).rstrip("\n"),
            fixed(f'<rect id="title-bar" x="21" y="13" width="4" height="30" fill="{BLUE}"/>'),
            ph("content-title", "title", "34 16 880 24", 34, 34, "{{PAGE_TITLE}}", 17, 700, TEXT),
            ph("page-number", "slide-number", "900 10 38 18", 938, 24, "{{PAGE_NUM}}", 11, 400, PNUM, "end", idx=12),
            label("governing-bullet-1", 50, 68, "•", 14, TEXT),
            ph("key-message", "body", "66 54 870 18", 66, 68, "{{KEY_MESSAGE}}", 14, 400, TEXT, idx=90),
            label("governing-bullet-2", 50, 89, "•", 14, TEXT),
            ph("key-message-2", "body", "66 75 870 18", 66, 89, "{{KEY_MESSAGE_2}}", 14, 400, TEXT, idx=92),
            ph("source-note", "body", "38 520 880 14", 38, 530, "{{SOURCE}}", 8.5, 400, GREY, idx=91)]


def content() -> str:
    parts = chrome("content", "본문", "자유 배치 틀 — 덱에서 본문을 채워 출처 줄 위까지 씀")
    parts.append(ph("content-area", "body", "38 108 884 404", 38, 128, "{{CONTENT_AREA}}", 14, 400, TEXT, idx=1))
    return parts[0] + "\n" + ordered(parts[1:]) + "\n</svg>\n"


def content_table() -> str:
    parts = chrome("content-table", "본문 표")
    fs = 12
    hdr = [_cell(t, fill=HEAD, bold=True, size=fs, align="ctr")
           for t in ("{{HEAD_1}}", "{{HEAD_2}}", "{{HEAD_3}}", "{{HEAD_4}}", "{{HEAD_5}}")]
    rows = [hdr]
    for r in range(1, 5):
        rows.append([_cell(f"{{{{ROW_{r}}}}}", fill="#F2F2F2", bold=True, size=fs, align="ctr")]
                    + [_cell(f"{{{{CELL_{r}_{c}}}}}", size=fs, align="ctr" if c in (2, 4) else "l")
                       for c in range(1, 5)])
    widths = [100.0, 252.0, 120.0, 196.0, 216.0]
    heights = [24.0] + [95.0] * 4
    parts.append(native_table("evidence-table", 38, 108, widths, heights, rows))
    return parts[0] + "\n" + ordered(parts[1:]) + "\n</svg>\n"


def ending() -> str:
    title = ('<g id="ending-title" data-pptx-placeholder="title" data-pptx-placeholder-bounds="51 44 818 116">'
             '<text id="ending-title-carrier" data-pptx-placeholder-carrier="true" x="460" y="135" '
             f"text-anchor=\"middle\" font-family='{FONT}' font-size=\"88\" font-weight=\"700\" "
             f'letter-spacing="4" fill="{NAVY}">{{{{THANK_YOU}}}}</text></g>')
    return head("ending", "맺음") + ordered([
        title,
        label("contact-heading", 51.4, 262, "Contact Us", 18.67, MUTED, 700),
        ph("contact-info", "body", "51 276 300 110", 51.4, 296, "{{CONTACT_INFO}}", 12, 400, TEXT, idx=1),
        image("ending-illustration", 599, 249.6, 343.7, 275.5, "innergen_isometric.png"),
        image("ending-logo", 65.3, 443.5, 95, 62.4, "innergen-logo-cover-blue.png"),
    ]) + "\n</svg>\n"


PAGES = {
    "01_cover.svg": cover,
    "02_toc_part.svg": toc_part,
    "03a_content.svg": content,
    "03b_content_table.svg": content_table,
    "04_ending.svg": ending,
}


def main() -> int:
    tdir, idir = OUT / "templates", OUT / "images"
    tdir.mkdir(parents=True, exist_ok=True)
    idir.mkdir(parents=True, exist_ok=True)
    for name in ("innergen_isometric.png", "innergen-logo-cover-blue.png"):
        shutil.copy2(BIZ_IMAGES / name, idir / name)
    for name, fn in PAGES.items():
        (tdir / name).write_text(fn(), encoding="utf-8")
        print("wrote", (tdir / name).relative_to(SKILL))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
