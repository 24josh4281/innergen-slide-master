#!/usr/bin/env python3
"""
PPT Master - PPTX text fill check (CB08–CB11 on a finished .pptx)

The same rules as content_balance_check.py CB08–CB11, measured on the
DrawingML of an exported or hand-edited deck, so a deck the user changed in
PowerPoint can be checked without its SVG source:

  CB08 개체 안 여백 — multi-line text fills < 60% of its box's inner height
       (row of same-size boxes judged by its fullest box)
  CB09 표 행 여백 — multi-line table row whose fullest cell fills < 50%
  CB10 상자 글 작음 — multi-line box/cell text below 8 pt on a 10-inch slide
       (scaled with the slide width)
  CB11 표 정렬 섞임 — one body column of a non-TOC table mixes left and
       centred cells (2026-12-07 user; per column since 2026-12-10); `--fix`
       aligns each column by the CB21 rule
  CB12 같은 묶음 글자 크기 불일치 (ERROR) — boxes of one shape (same fill,
       width and height) carry different body sizes; `--fix` never grows one
       box alone: a size step goes to every sibling or none (2026-12-04 user)
  CB14 글자 가림 (ERROR) — a text line runs under an opaque picture drawn above
       it (2026-12-07 user: a two-line cover title cut by the cover illustration);
       `--fix` brings the text to the front
  CB15 제목·본문 한 개체 (ERROR, 2026-12-07 user) — a filled, left-aligned box whose own
       text holds a heading paragraph and two or more body lines: with little data it
       squeezes into the middle. Split it into a heading shape fixed at the top and a
       body shape whose line spacing fills the rest (report only; rebuild from the SVG).
  CB16 넘침·겹침 (ERROR, 2026-12-08 user) — PowerPoint never clips: a table row grows to
       its text, text runs past its box. Shapes are placed in slide coordinates (groups,
       mc:AlternateContent) and the drawn height is estimated (Office Math included); a
       table that grows into another shape, box text more than 3 pt outside its box, or a
       text line over another text or shape is reported. `--fix` (and fit_pptx(), run by
       svg_to_pptx and office_equations.inject_pptx) fits rows inside the table frame,
       lowering cell top/bottom margins in 0.05 cm steps down to 0.05 cm when needed.
  CB17 수식 상하 여백 (ERROR, 2026-12-08 user) — an Office Math box alone in its filled
       frame sits with unequal space above and below (|above − below| > max(2.5 pt, 8% of
       the frame)); ink heights measured on 26 PowerPoint equations. `--fix` and fit_pptx()
       anchor the box at its centre and centre it in the frame; svg_to_pptx now writes
       equation boxes with anchor="ctr".
  CB18 0.5pt 단위 (ERROR, 2026-12-10 user) — a font size, line pitch or paragraph space that
       is not a whole 0.5 pt (10.3pt, 13.1pt). svg_to_pptx now rounds all of them to 0.5 pt.
  CB19 표 셀 세로 가운데 (ERROR, 2026-12-10 user) — a table cell without anchor="ctr"
       (no anchor = PowerPoint top). svg_to_pptx writes anchor on every cell.
  CB20 안쪽 여백 (ERROR, 2026-12-10 user) — a filled text shape whose left and right insets
       differ, whose insets are off the 0.05 cm grid, or that differs from same-size boxes.
  CB21 표 행·열 간격·정렬 (ERROR, 2026-12-10 user) — rows/columns that could be equal are not,
       or a body column breaks the rule (same 1–2 lines centred, descriptions left). Export fixes it.
  CB22 글자 과대 (ERROR, 2026-12-10 user) — multi-line body text above min(governing, deck body
       median + 2 pt); `--fix` never grows text past that cap.
  W01  비즈니스 어투 (ERROR/WARN per word, 2026-12-10 user) — pure-Korean coinages and chatty
       tone from docs/styles/innergen/business-wording-v38.json (business_wording.py).

Fill = Σ(lines × line pitch + space before) ÷ (height − top/bottom inset).
Lines are estimated from the box width (Hangul ≈ 0.93 em, Latin ≈ 0.5 em);
PowerPoint's single line is taken as 1.2 × size (checked against PowerPoint's
own BoundHeight on final-report tables). Thresholds live in
content_balance_check.py so the SVG gate and this check agree.

Usage:
    python3 scripts/pptx_fill_check.py deck.pptx [--pages 3,5-9] [--json out.json] [--strict]

`--strict` exits 1 when an ERROR (CB08, CB09, CB11, CB12, CB14–CB22, W01 ERROR words) is left (use it as an export gate).
`--codes CB14` limits the check, `--fix` and `--strict` to the listed codes.

Dependencies: lxml
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import posixpath
import re
import sys
import unicodedata
import zipfile
from pathlib import Path

from lxml import etree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import content_balance_check as cb  # noqa: E402

NS = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main",
      "p": "http://schemas.openxmlformats.org/presentationml/2006/main"}
PT = 12700                      # EMU per point
SINGLE = 1.2                    # PowerPoint single line ≈ 1.2 × size
DEF_SIZE = 18.0


def _q(el, path):
    return el.find(path, NS)


def _char_em(ch: str) -> float:
    if unicodedata.east_asian_width(ch) in "WF":
        return 0.93
    if ch == " ":
        return 0.25
    if ch.isdigit():
        return 0.56
    return 0.62 if ch.isupper() else 0.5


M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
MC_NS = "http://schemas.openxmlformats.org/markup-compatibility/2006"
A14_NS = "http://schemas.microsoft.com/office/drawing/2010/main"


def _math_pitch(m, size: float) -> float:
    """Line pitch of an Office Math run. Measured in PowerPoint 2026-12-08 on 8 pt table cells: a
    subscript without descenders (V_bld, h_RP) keeps 1.2 em, one with a comma 1.25 em (e_inv,fl),
    one with a descender 1.31 em (V_ppe); fractions and n-ary operators stack two levels."""
    tags = {etree.QName(e).localname for e in m.iter(f"{{{M_NS}}}*")}
    if tags & {"f", "eqArr", "m"}:
        return 2.4 * size
    if tags & {"nary", "limLow", "limUpp", "func"}:
        return 2.0 * size
    k = SINGLE
    for s in m.iter(f"{{{M_NS}}}sub", f"{{{M_NS}}}sup"):
        low = "".join(t.text or "" for t in s.iter(f"{{{M_NS}}}t"))
        if etree.QName(s).localname == "sup" or re.search(r"[gjpqy]", low):
            k = max(k, 1.31)
        elif re.search(r"[,;()\[\]]", low):
            k = max(k, 1.25)
    if tags & {"sPre", "acc", "bar"}:
        k = max(k, 1.31)
    return k * size


def _math_width(e) -> float:
    """Width of Office Math in em: stacked parts (fraction, limits) count once, scripts at 70%."""
    tag = etree.QName(e).localname
    if tag == "t":
        return sum(_char_em(c) for c in e.text or "")
    kids = [k for k in e if isinstance(k.tag, str) and not etree.QName(k).localname.endswith("Pr")]
    if tag == "f":
        return max((_math_width(k) for k in kids), default=0.0) + 0.3
    if tag in ("sub", "sup", "lim"):
        return 0.7 * sum(_math_width(k) for k in kids)
    if tag in ("sSubSup", "sPre"):
        parts = {etree.QName(k).localname: _math_width(k) for k in kids}
        return parts.get("e", 0.0) + max(parts.get("sub", 0.0), parts.get("sup", 0.0))
    return sum(_math_width(k) for k in kids)


def _para(p, width_pt: float) -> dict:
    """lines, pitch (pt), space before (pt), size (pt), algn, text, widest line (pt)."""
    szs = [int(r.get("sz")) / 100 for r in p.iter("{%s}rPr" % NS["a"]) if r.get("sz")]
    end = _q(p, "a:endParaRPr")
    if not szs and end is not None and end.get("sz"):
        szs = [int(end.get("sz")) / 100]
    size = max(szs) if szs else DEF_SIZE
    ppr = _q(p, "a:pPr")
    pitch = SINGLE * size
    bef = 0.0
    if ppr is not None:
        x = _q(ppr, "a:lnSpc/a:spcPct")
        if x is not None:
            pitch = SINGLE * size * int(x.get("val")) / 100000
        x = _q(ppr, "a:lnSpc/a:spcPts")
        if x is not None:
            pitch = int(x.get("val")) / 100
        x = _q(ppr, "a:spcBef/a:spcPts")
        if x is not None:
            bef = int(x.get("val")) / 100
    segs, cur = [], ""
    widths, w_cur = [], 0.0
    math = 0.0
    for el in p:
        tag = etree.QName(el).localname
        if tag == "br":
            segs.append(cur)
            widths.append(w_cur)
            cur, w_cur = "", 0.0
        elif tag in ("r", "fld"):
            s = "".join(t.text or "" for t in el.iter("{%s}t" % NS["a"]))
            cur += s
            w_cur += sum(_char_em(c) for c in s) * size
        elif tag == "m":                          # a14:m Office Math run (office_equations.py)
            cur += "".join(t.text or "" for t in el.iter("{%s}t" % M_NS))
            w_cur += _math_width(el) * size
            math = max(math, _math_pitch(el, size))
    segs.append(cur)
    widths.append(w_cur)
    text = "".join(segs)
    parts = [(max(1, -(-int(w) // max(1, int(width_pt)))), w) for w in widths] if text.strip() else []
    lines = sum(n for n, _ in parts)
    if math:
        pitch = max(pitch, math)
    return {"lines": lines, "pitch": pitch, "bef": bef if lines else 0.0, "size": size,
            "algn": ppr.get("algn") if ppr is not None else None, "text": text, "math": bool(math), "parts": parts,
            "widest": min(max(widths, default=0.0), width_pt)}


def _block(paras: list[dict]) -> tuple[int, float, float]:
    """(lines, block height pt, min size pt) of non-empty paragraphs."""
    ps = [p for p in paras if p["lines"]]
    if not ps:
        return 0, 0.0, 0.0
    h = sum(p["lines"] * p["pitch"] for p in ps) + sum(p["bef"] for p in ps[1:])
    return sum(p["lines"] for p in ps), h, min(p["size"] for p in ps)


def _ins(bp, key, default):
    return int(bp.get(key)) / PT if bp is not None and bp.get(key) is not None else default


def _visible(sp) -> bool:
    sppr = _q(sp, "p:spPr")
    if sppr is None:
        return False
    if _q(sppr, "a:solidFill") is not None or _q(sppr, "a:gradFill") is not None:
        return True
    ln = _q(sppr, "a:ln")
    return bool(ln is not None and _q(ln, "a:noFill") is None and len(ln))


def _xfrm(el):
    off = el.find(".//a:xfrm/a:off", NS)
    ext = el.find(".//a:xfrm/a:ext", NS)
    if off is None or ext is None:
        off = el.find("p:xfrm/a:off", NS)
        ext = el.find("p:xfrm/a:ext", NS)
    if off is None or ext is None:
        return None
    return (int(off.get("x")) / PT, int(off.get("y")) / PT, int(ext.get("cx")) / PT, int(ext.get("cy")) / PT)


def _suggest(n: int, size: float, inner: float, free_w: float, widest: float, scale: float) -> str:
    new = size
    for target in (cb.BODY_STEP_PT * scale, cb.BODY_MIN_PT * scale):
        if target > new and widest * target / size <= free_w:
            new = target
            break
    p = max(SINGLE * new, min(cb.BOX_PITCH * new, inner * cb.FILL_GOAL / max(1, n)))
    fill = n * p / inner
    steps = [f"글자 {size:g}→{new:g}pt"] if new > size + 0.05 else []
    steps.append(f"줄간격 {p / new / SINGLE * 100:.0f}%")
    tail = "" if fill >= cb.BOX_FILL_MIN else ", 그래도 남으면 상자 높이를 줄여 본문 영역에 돌려주세요"
    return " · ".join(steps) + f"로 약 {min(fill, 1.0):.0%}" + tail


def _fill(sp) -> str | None:
    c = sp.find("p:spPr/a:solidFill/*", NS)
    return None if c is None else (c.get("val") or "").upper()


def _body_pt(rec: dict) -> float:
    """Body size of a box: the size most of its lines use (rounded to 0.1 pt)."""
    count: dict[float, int] = {}
    for part in rec["parts"]:
        for p in part[4]:
            if p["lines"]:
                s = round(p["size"], 1)
                count[s] = count.get(s, 0) + p["lines"]
    return max(count, key=lambda s: (count[s], -s)) if count else 0.0


def _first_text(rec: dict) -> str:
    return next((p["text"] for part in rec["parts"] for p in part[4] if p["text"].strip()), "")


def check_slide(root, sw: float, sh: float, page: int) -> list[dict]:
    scale = sw / 720.0                           # 10-inch slide = 720 pt
    floor = cb.BODY_MIN_PT * scale
    out: list[dict] = []
    shapes = []
    for sp in root.iter("{%s}sp" % NS["p"]):
        g = _xfrm(sp)
        if g is None:
            continue
        shapes.append((sp, g, _visible(sp)))
    containers = [(sp, g) for sp, g, vis in shapes
                  if vis and g[2] >= 30 * scale and g[3] >= 19 * scale and not (g[2] >= sw * 0.9 and g[3] >= sh * 0.5)]
    boxes: dict[int, dict] = {}                  # container id → measured text
    for sp, g, vis in shapes:
        tb = _q(sp, "p:txBody")
        if tb is None:
            continue
        bp = _q(tb, "a:bodyPr")
        l, t, r, _b = (_ins(bp, k, d) for k, d in (("lIns", 7.2), ("tIns", 3.6), ("rIns", 7.2), ("bIns", 3.6)))
        free_w = max(1.0, g[2] - l - r)
        wrap_w = 1e9 if bp is not None and bp.get("wrap") == "none" else free_w
        paras = [_para(p, wrap_w) for p in tb.findall("a:p", NS)]
        n, h, smin = _block(paras)
        if not n:
            continue
        if vis and any(c is sp for c, _ in containers):
            host, hg = sp, g
            top = g[1] + t
        else:                                    # overlay text box: measure against the box under it
            cx, cy = g[0] + g[2] / 2, g[1] + g[3] / 2
            under = [(c, cg) for c, cg in containers
                     if cg[0] - 0.5 <= cx <= cg[0] + cg[2] + 0.5 and cg[1] - 0.5 <= cy <= cg[1] + cg[3] + 0.5]
            if not under:
                continue
            host, hg = min(under, key=lambda u: u[1][2] * u[1][3])
            top = g[1] + t
        rec = boxes.setdefault(id(host), {"g": hg, "parts": [], "free_w": free_w, "host": host})
        widest = max((p["widest"] for p in paras), default=0.0)
        rec["parts"].append((top, top + h, n, smin, paras, widest))
        rec.setdefault("els", []).append({"sp": sp, "g": g, "wrap_w": wrap_w, "overlay": host is not sp})
        rec["free_w"] = min(rec["free_w"], free_w)
    rows: dict[tuple, list[tuple[dict, float, int]]] = {}
    for rec in boxes.values():
        parts = rec["parts"]
        n = sum(p[2] for p in parts)
        g = rec["g"]
        inner = max(1.0, g[3] - 2 * cb.BOX_INSET_Y * 0.75)
        if len(parts) == 1:
            block = parts[0][1] - parts[0][0]
        else:
            block = max(p[1] for p in parts) - min(p[0] for p in parts)
        rec.update(n=n, fill=block / inner, inner=inner, smin=min(p[3] for p in parts))
        rows.setdefault((round(g[1] / 1.5), round(g[3] / 1.5)), []).append((rec, rec["fill"], n))
    small = 0
    for members in rows.values():
        multi = [m for m in members if m[2] >= 2]
        if not multi:
            continue
        small += sum(1 for m in multi if m[0]["smin"] < floor - 0.05)
        rec, best, _ = max(multi, key=lambda m: m[1])
        if best >= cb.BOX_FILL_MIN:
            continue
        paras = [p for part in rec["parts"] for p in part[4] if p["lines"]]
        size = max(p["size"] for p in paras)
        g = rec["g"]
        what = f"상자 {len(members)}개(같은 줄, 높이 {g[3]:.0f}pt)" if len(members) > 1 else f"상자(높이 {g[3]:.0f}pt)"
        widest = max(part[5] for part in rec["parts"])
        out.append({"code": "CB08", "page": page, "fill": round(best, 2),
                    "msg": f"{what} 글이 상자 높이의 {best:.0%}만 채움('{paras[0]['text'][:14]}…') — "
                           + _suggest(rec["n"], size, rec["inner"], rec["free_w"], widest, scale),
                    "_group": [m[0] for m in multi], "_scale": scale})
    # ---- CB12: same-shape boxes (fill + width + height) must share one body size (2026-12-04 user)
    shapes_of: dict[tuple, list[dict]] = {}
    for rec in boxes.values():
        g = rec["g"]
        shapes_of.setdefault((_fill(rec["host"]), round(g[2] / 1.5), round(g[3] / 1.5)), []).append(rec)
    for recs in shapes_of.values():
        if len(recs) < 2 or not any(r["n"] >= 2 for r in recs):
            continue
        sizes = [(_body_pt(r), r) for r in recs]
        lo, hi = min(s for s, _ in sizes), max(s for s, _ in sizes)
        if hi - lo <= 0.25:
            continue
        sizes.sort(key=lambda sr: (sr[1]["g"][1], sr[1]["g"][0]))
        detail = ", ".join(f"'{_first_text(r)[:10]}' {s:g}pt" for s, r in sizes)
        out.append({"code": "CB12", "page": page, "fill": None,
                    "msg": f"같은 묶음 상자 {len(recs)}개의 글자 크기가 다름({detail}) — 한 크기로 맞추고, "
                           "남는 여백은 줄간격(최대 150%)이나 상자 높이로 채우세요(상자마다 글자 키우기 금지)"})
    # ---- tables
    for gf in root.iter("{%s}graphicFrame" % NS["p"]):
        tbl = gf.find(".//a:tbl", NS)
        if tbl is None:
            continue
        name = gf.find(".//p:cNvPr", NS).get("name")
        is_toc = bool(re.search(r"toc|목차", name or "", re.I))
        cols = [int(c.get("w")) / PT for c in tbl.findall("a:tblGrid/a:gridCol", NS)]
        trs = tbl.findall("a:tr", NS)
        col_cells: dict[int, list] = {}
        for ri, tr in enumerate(trs):
            rh = int(tr.get("h")) / PT
            best, n_max, row_sizes = 0.0, 0, []
            ci = 0
            for tc in tr.findall("a:tc", NS):
                span = int(tc.get("gridSpan", "1"))
                w = sum(cols[ci:ci + span])
                j = ci
                ci += 1                              # covered hMerge cells keep their own <a:tc>
                if tc.get("hMerge") or tc.get("vMerge") or int(tc.get("rowSpan", "1")) > 1:
                    continue
                pr = _q(tc, "a:tcPr")
                ml = _ins(pr, "marL", 7.2)
                mr = _ins(pr, "marR", 7.2)
                mt = _ins(pr, "marT", 3.6)
                mb = _ins(pr, "marB", 3.6)
                paras = [_para(p, max(1.0, w - ml - mr)) for p in tc.findall("a:txBody/a:p", NS)]
                n, h, smin = _block(paras)
                if not n:
                    continue
                if ri > 0:
                    col_cells.setdefault(j, []).append(paras)
                n_max = max(n_max, n)
                if n >= 2:
                    row_sizes.append(smin)
                best = max(best, h / max(1.0, rh - mt - mb))
            small += sum(1 for s in row_sizes if s < floor - 0.05)
            if n_max >= 2 and best < cb.TABLE_FILL_MIN:
                out.append({"code": "CB09", "page": page, "fill": round(best, 2),
                            "msg": f"표 '{name}' {ri + 1}행(높이 {rh:.0f}pt) 여러 줄 칸 글이 {best:.0%}만 채움 — "
                                   "글자 한 단계 키우기 · 줄간격 150%, 그래도 남으면 행 높이를 줄여 본문 영역에 돌려주세요"})
        # CB11 (2026-12-07 user rule, per column since 2026-12-10): one column, one alignment — a column
        # whose body cells mix left and centred reads as unfinished. Which one a column takes is CB21.
        mixed = []
        for j, cells in col_cells.items():
            seen = {p["algn"] or "l" for ps in cells for p in ps if p["text"].strip()}
            if len(seen) > 1:
                mixed.append(j + 1)
        if mixed and not is_toc:
            out.append({"code": "CB11", "page": page, "fill": None,
                        "msg": f"표 '{name}' {', '.join(map(str, mixed))}열 안에서 정렬이 섞임 — 열마다 한 정렬"
                               "(짧은 값 열·같은 1~2줄 열은 가운데, 서술 열은 왼쪽; --fix·내보내기가 맞춤)"})
    if small:
        out.append({"code": "CB10", "page": page, "fill": None,
                    "msg": f"여러 줄 상자·칸 글 {small}곳이 {floor:g}pt 미만 — 본문은 {floor:g}pt 이상, 칸이 남으면 {cb.BODY_STEP_PT * scale:g}pt"})
    return out


# ---- --fix: apply the user's recipe to a CB08 row group -----------------------
FIX_MAX_FILL = 0.92                     # never fill a box past this (no overflow)
FIX_TARGET = 0.78


def _retype(tb, f: float, pct: int | None) -> None:
    """Scale run sizes by f (0.5 pt steps) and set every paragraph to pct% line spacing."""
    for tag in ("rPr", "endParaRPr", "defRPr"):
        for r in tb.iter("{%s}%s" % (NS["a"], tag)):
            if r.get("sz"):
                r.set("sz", str(int(round(int(r.get("sz")) * f / 50.0)) * 50))
    if pct is None:
        return
    for p in tb.findall("a:p", NS):
        ppr = _q(p, "a:pPr")
        if ppr is None:
            ppr = etree.SubElement(p, "{%s}pPr" % NS["a"])
            p.remove(ppr)
            p.insert(0, ppr)
        old = _q(ppr, "a:lnSpc")
        if old is not None:
            ppr.remove(old)
        ln = etree.Element("{%s}lnSpc" % NS["a"])
        etree.SubElement(ln, "{%s}spcPct" % NS["a"]).set("val", str(pct * 1000))
        ppr.insert(0, ln)                    # lnSpc comes first in CT_TextParagraphProperties
        bef = _q(ppr, "a:spcBef/a:spcPts")
        if bef is not None:
            bef.set("val", str(int(round(int(bef.get("val")) * f / 50.0)) * 50))   # 0.5 pt steps


def _measure(rec: dict, f: float, pct: int | None) -> tuple[float, int]:
    """(fill, lines) of a box after _retype on copies."""
    tot_h, tot_n = 0.0, 0
    for el in rec["els"]:
        tb = etree.fromstring(etree.tostring(_q(el["sp"], "p:txBody")))
        _retype(tb, f, pct)
        n, h, _ = _block([_para(p, el["wrap_w"]) for p in tb.findall("a:p", NS)])
        tot_h += h
        tot_n += n
    return tot_h / rec["inner"], tot_n


def _size0(group: list[dict]) -> float:
    return max(p["size"] for r in group for part in r["parts"] for p in part[4] if p["lines"])


def _column_twins(root, groups: list[list[dict]], size0: float) -> bool:
    """True when a box outside these rows is a sibling — same fill and either the same column
    (x + width) or the same shape (width + height, CB12) — with the same body size. Then only
    line spacing may change, so siblings never mix text sizes (2026-12-03/04 user rule)."""
    fill = _fill
    mine = {id(el["sp"]) for g in groups for r in g for el in r["els"]}
    mine |= {id(r["host"]) for g in groups for r in g}
    cols = {(r["g"][0], r["g"][2], r["g"][3], fill(r["host"])) for g in groups for r in g}
    hosts = [(c, cg) for c, cg in ((sp, _xfrm(sp)) for sp in root.iter("{%s}sp" % NS["p"])) if cg]
    for sp in root.iter("{%s}sp" % NS["p"]):
        if id(sp) in mine:
            continue
        g, tb = _xfrm(sp), _q(sp, "p:txBody")
        if g is None or tb is None:
            continue
        host = sp
        if fill(sp) is None:                 # overlay text box: the smallest filled shape under it
            cx, cy = g[0] + g[2] / 2, g[1] + g[3] / 2
            under = [(c, cg) for c, cg in hosts if fill(c) is not None and
                     cg[0] <= cx <= cg[0] + cg[2] and cg[1] <= cy <= cg[1] + cg[3]]
            if under:
                host, g = min(under, key=lambda u: u[1][2] * u[1][3])
        if not any(abs(g[2] - w) <= 1.5 and fill(host) == f and (abs(g[0] - x) <= 1.5 or abs(g[3] - h) <= 1.5)
                   for x, w, h, f in cols):
            continue
        sizes = [p["size"] for p in (_para(p, 1e9) for p in tb.findall("a:p", NS)) if p["lines"]]
        if sizes and abs(max(sizes) - size0) <= 0.3:
            return True
    return False


def fix_family(groups: list[list[dict]], scale: float, lock_size: bool = False,
               cap: float | None = None) -> list[str]:
    """Rows on one page that start from the same body size get ONE size and line spacing
    (user's order: text up to +2 pt on a 0.5 pt grid, then up to 1.5 lines), keeping every
    box's line count and staying under FIX_MAX_FILL. `lock_size` keeps the text size (column
    siblings outside the rows). Returns one note per row."""
    if any(len(r["els"]) != 1 for g in groups for r in g):
        return ["건너뜀: 한 상자에 글상자가 여러 개 — 직접 고치세요"] * len(groups)
    size0 = _size0(groups[0])
    recs = [r for g in groups for r in g]
    base = {id(r): _measure(r, 1.0, None) for r in recs}
    grid = {k * 0.5 * scale for k in range(16, 25)}          # 8 … 12 pt on a 10-inch slide
    sizes = [size0] if lock_size else sorted({size0} | {s for s in grid if size0 - 0.01 <= s <= size0 + 2.01
                                                         and (cap is None or s <= cap + 0.01)})  # CB22
    best = None
    for s in sizes:
        f = s / size0
        for pct in (None, 100, 110, 120, 130, 140, 150):
            res = {id(r): _measure(r, f, pct) for r in recs}
            if any(res[id(r)][1] > base[id(r)][1] for r in recs):
                continue                     # a new wrap: keep the user's line breaks
            tops = [max(res[id(r)][0] for r in g) for g in groups]
            if max(tops) > FIX_MAX_FILL:
                continue
            key = (-sum(abs(min(t, 0.85) - FIX_TARGET) for t in tops), s, pct or 0)
            if best is None or key > best[0]:
                best = (key, s, f, pct, tops)
    before = [max(base[id(r)][0] for r in g) for g in groups]
    if best is None or all(t <= b + 0.02 for t, b in zip(best[4], before)):
        return ["건너뜀: 줄바꿈 없이 키울 여유 없음 — 상자 높이를 줄이세요"] * len(groups)
    _, s, f, pct, tops = best
    for r in recs:
        _apply(r, f, pct)
    return [f"글자 {size0:g}→{s:g}pt · 줄간격 {pct or '유지'}{'%' if pct else ''} → 채움 {t:.0%}" for t in tops]


def _apply(r: dict, f: float, pct: int | None) -> None:
    el = r["els"][0]
    _retype(_q(el["sp"], "p:txBody"), f, pct)
    if el["overlay"]:                        # let the text box take the whole host box, centered
        hg = r["g"]
        off = el["sp"].find(".//a:xfrm/a:off", NS)
        ext = el["sp"].find(".//a:xfrm/a:ext", NS)
        off.set("y", str(int(round(hg[1] * PT))))
        ext.set("cy", str(int(round(hg[3] * PT))))
        _q(_q(el["sp"], "p:txBody"), "a:bodyPr").set("anchor", "ctr")


def center_tables(root) -> int:
    """CB11 fix: header rows centred, body columns by column_aligns (same 1–2 lines centred, descriptions
    left), TOC tables left alone. Returns paragraphs changed."""
    return sum(align_table(tbl) for _, tbl in list(_table_frames(root)))


def fix(path: Path, out: Path, pages: str | None = None, codes: set[str] | None = None) -> list[str]:
    """Write a copy of `path` with CB08 groups re-typed, CB11 tables centred and CB14 text brought to the
    front (only `codes`, when given). The source file is never changed."""
    if out.resolve() == path.resolve():
        raise SystemExit("--fix 는 원본을 덮어쓰지 않습니다: 다른 파일 이름을 주세요")
    z = zipfile.ZipFile(path)
    pres = etree.fromstring(z.read("ppt/presentation.xml"))
    sz = _q(pres, "p:sldSz")
    sw, sh = int(sz.get("cx")) / PT, int(sz.get("cy")) / PT
    rels = etree.fromstring(z.read("ppt/_rels/presentation.xml.rels"))
    target = {r.get("Id"): r.get("Target") for r in rels}
    order = [target[s.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")]
             for s in pres.findall("p:sldIdLst/p:sldId", NS)]
    keep = _pages(pages, len(order))
    body = deck_body_pt([etree.fromstring(z.read(t if t.startswith("ppt/") else "ppt/" + t.lstrip("/").replace("ppt/", "", 1)))
                         for t in order], sw, sh)
    changed: dict[str, bytes] = {}
    log = []
    for i, t in enumerate(order, 1):
        if i not in keep:
            continue
        name = t if t.startswith("ppt/") else "ppt/" + t.lstrip("/").replace("ppt/", "", 1)
        root = etree.fromstring(z.read(name))
        found = [f for f in check_slide(root, sw, sh, i) if codes is None or f["code"] in codes]
        if codes is None or "CB14" in codes:
            covered = hidden_text(root, z, name)
            if covered:
                log.append(f"p{i}: 그림에 가려진 글 {bring_front(covered)}개 → 맨 앞으로")
                changed[name] = b""
        if codes is None or "CB16" in codes or "CB17" in codes or "CB21" in codes:
            fixes = ((layout_tables(root) if codes is None or "CB21" in codes else [])
                     + (fit_tables(root) if codes is None or "CB16" in codes else [])
                     + (center_equations(root) if codes is None or "CB17" in codes else []))
            for note in fixes:
                log.append(f"p{i}: {note}")
                changed[name] = b""
        if any(f["code"] == "CB11" for f in found):
            log.append(f"p{i}: 표 열별 정렬 → {center_tables(root)}문단")
            changed[name] = b""
        hits = [f for f in found if f["code"] == "CB08"]
        if not hits:
            if name in changed:
                changed[name] = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
            continue
        families: dict[float, list[dict]] = {}
        for f in hits:
            families.setdefault(round(_size0(f["_group"]), 1), []).append(f)
        for fam in families.values():
            groups = [f["_group"] for f in fam]
            twins = _column_twins(root, groups, _size0(groups[0]))
            notes = fix_family(groups, fam[0]["_scale"], lock_size=twins, cap=size_cap(root, sw, sh, body))
            if twins:
                notes = [n + " (같은 열 상자와 글자 크기 맞춤)" for n in notes]
            for f, note in zip(fam, notes):
                log.append(f"p{i}: {f['msg'].split(' — ')[0]} → {note}")
        changed[name] = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zo:
        for info in z.infolist():
            zo.writestr(info, changed.get(info.filename, z.read(info.filename)))
    return log


# ---- CB14 글자 가림 (2026-12-07 user): text drawn under a picture that covers it ----------
# A cover title grew from one line to two and ran under the opaque (white-backed) cover
# illustration placed above it, so the bottom of the last line was cut. Shapes paint in
# document order, so a picture later in spTree that overlaps a text line and is opaque
# there hides that text.
R_EMBED = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed"


def _slide_parts(z, name: str) -> dict[str, str]:
    """rId → zip member of a slide's relationships."""
    folder, file = name.rsplit("/", 1)
    try:
        rels = etree.fromstring(z.read(f"{folder}/_rels/{file}.rels"))
    except KeyError:
        return {}
    out = {}
    for r in rels:
        t = r.get("Target") or ""
        if r.get("TargetMode") == "External":
            continue
        out[r.get("Id")] = t.lstrip("/") if t.startswith("/") else posixpath.normpath(posixpath.join(folder, t))
    return out


def _line_rects(sp, g) -> list[tuple[float, float, float, float, str]]:
    """Estimated glyph rect (x0, y0, x1, y1 pt) of every text line in a shape, with its text."""
    tb = _q(sp, "p:txBody")
    bp = _q(tb, "a:bodyPr")
    l, t, r, b = (_ins(bp, k, d) for k, d in (("lIns", 7.2), ("tIns", 3.6), ("rIns", 7.2), ("bIns", 3.6)))
    free_w = max(1.0, g[2] - l - r)
    wrap_w = 1e9 if bp is not None and bp.get("wrap") == "none" else free_w
    rows = []                                    # (offset, width, size, pitch, algn, text)
    y = 0.0
    for p in tb.findall("a:p", NS):
        info = _para(p, wrap_w)
        if not info["lines"]:
            y += info["pitch"]
            continue
        y += info["bef"] if rows else 0.0
        segs, cur = [], ""
        for el in p:
            tag = etree.QName(el).localname
            if tag == "br":
                segs.append(cur)
                cur = ""
            elif tag in ("r", "fld"):
                cur += "".join(x.text or "" for x in el.iter("{%s}t" % NS["a"]))
        segs.append(cur)
        for s in segs:
            w = sum(_char_em(c) for c in s) * info["size"]
            n = max(1, -(-int(w) // max(1, int(wrap_w))))
            for k in range(n):
                lw = min(wrap_w, w - k * wrap_w) if k == n - 1 else wrap_w
                rows.append((y, min(lw, free_w), info["size"], info["pitch"], info["algn"], s))
                y += info["pitch"]
    if not rows:
        return []
    anchor = (bp.get("anchor") if bp is not None else None) or "t"
    inner = g[3] - t - b
    top = g[1] + t + {"t": 0.0, "ctr": 0.5, "b": 1.0}.get(anchor, 0.0) * (inner - y)
    out = []
    for off, w, size, pitch, algn, s in rows:
        x0 = g[0] + l + {"ctr": 0.5, "r": 1.0}.get(algn or "l", 0.0) * (free_w - w)
        y0 = top + off + max(0.0, pitch - SINGLE * size) / 2   # extra line spacing sits around the glyphs
        out.append((x0, y0 + 0.1 * size, x0 + w, y0 + 1.1 * size, s))
    return out


def _opaque(blob: bytes, crop: tuple[float, ...], pg, rect) -> float:
    """Share of opaque pixels of a picture inside rect (pt). 1.0 for images without alpha."""
    try:
        from PIL import Image
        import io
        im = Image.open(io.BytesIO(blob))
        im.load()
    except Exception:
        return 1.0                               # unreadable (EMF etc.): assume it covers
    has_alpha = im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info)
    if not has_alpha:
        return 1.0
    a = im.convert("RGBA").getchannel("A")
    W, H = a.size
    cl, ct, cr, cbm = crop
    fx = lambda x: (cl + (x - pg[0]) / pg[2] * (1 - cl - cr)) * W   # noqa: E731
    fy = lambda y: (ct + (y - pg[1]) / pg[3] * (1 - ct - cbm)) * H   # noqa: E731
    box = (max(0, int(fx(rect[0]))), max(0, int(fy(rect[1]))), min(W, int(fx(rect[2])) + 1), min(H, int(fy(rect[3])) + 1))
    if box[2] <= box[0] or box[3] <= box[1]:
        return 0.0
    hist = a.crop(box).histogram()
    total = sum(hist)
    return sum(hist[33:]) / total if total else 0.0


def hidden_text(root, z, name: str) -> list[dict]:
    """CB14 rows: text lines that a later (higher) opaque picture covers by ≥ 1 pt each way."""
    parts = _slide_parts(z, name)
    tree = root.find(".//p:cSld/p:spTree", NS)
    if tree is None:
        return []
    texts, out = [], []
    for el in tree.iter("{%s}sp" % NS["p"], "{%s}pic" % NS["p"]):
        if el.getparent() is not tree:           # group children use group coordinates
            continue
        g = _xfrm(el)
        if g is None:
            continue
        if etree.QName(el).localname == "sp":
            x = el.find("p:spPr/a:xfrm", NS)
            if _q(el, "p:txBody") is not None and not (x is not None and int(x.get("rot", "0")) % 21600000):
                lines = _line_rects(el, g)
                if lines:
                    texts.append((el, lines))
            continue
        blip = el.find("p:blipFill/a:blip", NS)
        if blip is None or blip.get(R_EMBED) not in parts:
            continue
        src = el.find("p:blipFill/a:srcRect", NS)
        crop = tuple(int(src.get(k, "0")) / 100000 if src is not None else 0.0 for k in ("l", "t", "r", "b"))
        pname = el.find("p:nvPicPr/p:cNvPr", NS).get("name")
        for sp, lines in texts:
            for x0, y0, x1, y1, s in lines:
                rect = (max(x0, g[0]), max(y0, g[1]), min(x1, g[0] + g[2]), min(y1, g[1] + g[3]))
                if rect[2] - rect[0] < 1 or rect[3] - rect[1] < 1:
                    continue
                share = _opaque(z.read(parts[blip.get(R_EMBED)]), crop, g, rect)
                if share < 0.01:
                    continue
                out.append({"code": "CB14", "page": None, "fill": None, "_sp": sp, "_pic": el,
                            "msg": f"글 '{s.strip()[:18]}' 일부({rect[2] - rect[0]:.0f}×{rect[3] - rect[1]:.0f}pt)가 "
                                   f"위에 놓인 그림 '{pname}'에 가려짐 — 글을 맨 앞으로 보내고(--fix), "
                                   "그림과 겹치지 않게 그림을 줄이거나 옮기세요"})
                break
    return out


def bring_front(found: list[dict]) -> int:
    """Move each covered text shape just above the highest picture that covers it."""
    moved = 0
    for sp in {id(f["_sp"]): f["_sp"] for f in found}.values():
        pics = [f["_pic"] for f in found if f["_sp"] is sp]
        parent = sp.getparent()
        last = max(pics, key=parent.index)
        last.addnext(sp)
        moved += 1
    return moved


def _pages(spec: str | None, total: int) -> set[int]:
    if not spec:
        return set(range(1, total + 1))
    keep = set()
    for part in spec.split(","):
        a, _, b = part.partition("-")
        keep.update(range(int(a), int(b or a) + 1))
    return keep


# ---- CB15 제목·본문 한 개체 (2026-12-07 user) ------------------------------------
def _run_lines(p) -> dict | None:
    """One paragraph as a styled line for cb._heading_over: text, all-bold, fills, size."""
    runs = []
    for r in p.findall("a:r", NS):
        t = "".join(x.text or "" for x in r.iter("{%s}t" % NS["a"]))
        if not t.strip():
            continue
        rpr = _q(r, "a:rPr")
        bold = rpr is not None and rpr.get("b") == "1"
        clr = rpr.find("a:solidFill/*", NS) if rpr is not None else None
        fill = "#" + (clr.get("val") or "000000").upper() if clr is not None and clr.get("val") else "#000000"
        size = int(rpr.get("sz")) / 100 if rpr is not None and rpr.get("sz") else DEF_SIZE
        runs.append((t, bold, fill, size))
    if not runs:
        return None
    text = "".join(t for t, *_ in runs).strip()
    ppr = _q(p, "a:pPr")
    if ppr is not None and _q(ppr, "a:buChar") is not None:
        text = "▪" + text                        # a native bullet is body, never a heading
    return {"text": text, "bold": all(b for _, b, _, _ in runs),
            "fill": {f for *_, f, _ in runs}, "size": max(s for *_, s in runs)}


def heading_in_body(root, sw: float, sh: float, page: int) -> list[dict]:
    """CB15: a filled box whose own text holds a heading paragraph and its body lines."""
    out = []
    scale = sw / 720.0
    for sp in root.iter("{%s}sp" % NS["p"]):
        g = _xfrm(sp)
        tb = _q(sp, "p:txBody")
        if g is None or tb is None or not _visible(sp) or g[3] < cb.HEAD_BOX_MIN_H * 0.75 * scale:
            continue
        lines = [ln for ln in (_run_lines(p) for p in tb.findall("a:p", NS)) if ln]
        if len(lines) < 3 or not cb._heading_over(lines[0], lines[1:]):
            continue
        bp = _q(tb, "a:bodyPr")
        algn = {(_q(p, "a:pPr").get("algn") if _q(p, "a:pPr") is not None else None) for p in tb.findall("a:p", NS)}
        if algn == {"ctr"}:
            continue                             # a centred summary tile (judged by CB08 instead)
        anchor = bp.get("anchor") if bp is not None else None
        out.append({"code": "CB15", "page": page, "fill": None,
                    "msg": f"상자(높이 {g[3]:.0f}pt) 하나에 제목 '{lines[0]['text'][:14]}'과 본문 {len(lines) - 1}줄"
                           f"{'(세로 가운데 정렬)' if anchor == 'ctr' else ''} — 데이터가 적으면 위아래가 비고 가운데로 몰립니다. "
                           "제목은 위에 고정한 별도 도형, 본문은 별도 도형으로 나누고 줄간격으로 채우세요"})
    return out


# ---- CB16 넘침·겹침 (2026-12-08 user): a table or text box drawn taller than it was laid out --------
# PowerPoint never clips: a table row grows to fit its text (8 pt + 3.6 pt top/bottom margins needs
# 16.8 pt, the layout gave 16.3 pt), and a text box's lines run past its bottom. With more content
# the grown table ran 2 pt under the case box below it (물리적리스크 산식 v2 p8). The check places every
# shape in slide coordinates (groups included), estimates the height PowerPoint will draw and reports
# a table or text that reaches into another shape or out of its own box.
OVERLAP_TOL = 1.0               # pt; estimates are within ~0.6 pt of PowerPoint on the 12-08 deck
INK_W_SLACK = 1.04              # drawn width ≈ estimate ÷ 1.04 (Plex titles run ~4% narrower, Pretendard ~0%)
TEXT_X_TOL = 3.0                # pt; estimated line widths run wide, so side overlaps need more
BOX_OUT_TOL = 3.0               # pt of ink past the box edge before it reads as spilling out
THIN = 4.0                      # pt; accent bars and divider rules beside text are not obstacles
INSET_STEP = 18000 / PT          # pt in one 0.05 cm step; margins stay on this grid (2026-12-10 user)
CELL_MIN_MARGIN = INSET_STEP     # pt; --fix lowers cell top/bottom margins to 0.05 cm before giving up
WRAP_SLACK = 1.08               # PowerPoint glyphs run a little narrower than the estimate: a line up to
                                # 8% over the width still fits, as in the table exporter (_CELL_FITS_ONE_LINE)


def _walk(tree, tf=(0.0, 0.0, 1.0, 1.0)):
    """(element, tag, (x, y, w, h)) in slide points for every drawn shape; mc:Fallback skipped."""
    for el in tree:
        if not isinstance(el.tag, str):
            continue
        tag = etree.QName(el).localname
        if tag == "AlternateContent":
            choice = el.find(f"{{{MC_NS}}}Choice")
            if choice is not None:
                yield from _walk(choice, tf)
            continue
        if tag == "grpSp":
            x = el.find("p:grpSpPr/a:xfrm", NS)
            sub = tf
            if x is not None and x.find("a:off", NS) is not None and x.find("a:chExt", NS) is not None:
                off, ext = x.find("a:off", NS), x.find("a:ext", NS)
                cho, che = x.find("a:chOff", NS), x.find("a:chExt", NS)
                sx = int(ext.get("cx")) / max(1, int(che.get("cx")))
                sy = int(ext.get("cy")) / max(1, int(che.get("cy")))
                ox = (int(off.get("x")) - int(cho.get("x")) * sx) / PT
                oy = (int(off.get("y")) - int(cho.get("y")) * sy) / PT
                sub = (tf[0] + tf[2] * ox, tf[1] + tf[3] * oy, tf[2] * sx, tf[3] * sy)
            yield from _walk(el, sub)
        elif tag in ("sp", "graphicFrame", "pic", "cxnSp"):
            g = _xfrm(el)
            if g is not None:
                yield el, tag, (tf[0] + tf[2] * g[0], tf[1] + tf[3] * g[1], tf[2] * g[2], tf[3] * g[3])


def _drawn_h(paras: list[dict]) -> float:
    """Block height PowerPoint lays out: _block minus a third of the last line's extra spacing
    (150% spacing, 3 lines of 11.2 pt: 58.2 pt drawn vs 60.5 pt; exact 24.2 pt × 2 at 10.1 pt: 44.5 vs 48.4)."""
    ps = [p for p in paras if p["lines"]]
    if not ps:
        return 0.0
    if ps[-1]["math"]:
        return _block(paras)[1]                  # a taller math line is glyph height, not spacing
    return _block(paras)[1] - max(0.0, ps[-1]["pitch"] - SINGLE * ps[-1]["size"]) / 3


def _cell_margins(tc) -> tuple[float, float, float, float]:
    pr = _q(tc, "a:tcPr")
    ml, mr, mt, mb = (_ins(pr, k, d) for k, d in (("marL", 7.2), ("marR", 7.2), ("marT", 3.6), ("marB", 3.6)))
    return ml, mr, mt, mb


def _row_needs(tbl, margin: float | None = None) -> list[tuple[float, float]]:
    """(laid-out height, height PowerPoint draws) per row, in pt. `margin` replaces top/bottom margins."""
    cols = [int(c.get("w")) / PT for c in tbl.findall("a:tblGrid/a:gridCol", NS)]
    out = []
    for tr in tbl.findall("a:tr", NS):
        rh = int(tr.get("h")) / PT
        need, ci = 0.0, 0
        for tc in tr.findall("a:tc", NS):
            span = int(tc.get("gridSpan", "1"))
            w = sum(cols[ci:ci + span])
            ci += 1                              # covered hMerge cells keep their own <a:tc>
            if tc.get("hMerge") or tc.get("vMerge") or int(tc.get("rowSpan", "1")) > 1:
                continue
            ml, mr, mt, mb = _cell_margins(tc)
            if margin is not None:
                mt, mb = min(mt, margin), min(mb, margin)
            paras = [_para(p, max(1.0, w - ml - mr) * WRAP_SLACK) for p in tc.findall("a:txBody/a:p", NS)]
            n, h = _block(paras)[0], _drawn_h(paras)
            if not n:                            # an empty cell still holds one line of its size
                h = max((SINGLE * p["size"] for p in paras), default=SINGLE * DEF_SIZE)
            need = max(need, h + mt + mb)
        out.append((rh, max(rh, need)))
    return out


def _text_extent(sp, r) -> tuple[list[tuple[float, float, float, float]], float] | None:
    """(ink rectangle per paragraph, overflow pt past the inner height) or None.

    Ink, not line boxes: PowerPoint sets each baseline at ~80% of the line pitch; glyphs rise ~0.75 em
    above it and drop ~0.15 em below, so wide line spacing is room, not overflow (12-08 BoundTop check).
    One rectangle per paragraph keeps a short heading line clear of a badge beside it."""
    tb = _q(sp, "p:txBody")
    if tb is None:
        return None
    bp = _q(tb, "a:bodyPr")
    if bp is not None and _q(bp, "a:normAutofit") is not None:
        return None                              # PowerPoint shrinks the text to fit
    l, t, rr, b = (_ins(bp, k, d) for k, d in (("lIns", 7.2), ("tIns", 3.6), ("rIns", 7.2), ("bIns", 3.6)))
    free_w = max(1.0, r[2] - l - rr)
    nowrap = bp is not None and bp.get("wrap") == "none"
    paras = [_para(p, 1e9 if nowrap else free_w * WRAP_SLACK) for p in tb.findall("a:p", NS)]
    n, h, _ = _block(paras)
    if not n:
        return None
    inner = r[3] - t - b
    anchor = (bp.get("anchor") if bp is not None else None) or "t"
    y = {"ctr": r[1] + t + (inner - h) / 2, "b": r[1] + r[3] - b - h}.get(anchor, r[1] + t)
    rects, first = [], True
    h_drawn = _drawn_h(paras)
    for p in paras:
        if not p["lines"]:
            continue
        if not first:
            y += p["bef"]
        first = False
        for k, sw in p["parts"]:                 # one rectangle per hard line break
            if nowrap:                           # an equation box is sized to its equation
                w = free_w if p["math"] else sw / INK_W_SLACK
            else:
                w = min(sw / INK_W_SLACK, free_w) if k == 1 else free_w
            left = {"ctr": r[0] + l + (free_w - w) / 2, "r": r[0] + r[2] - rr - w}.get(p["algn"] or "l", r[0] + l)
            rects.append((left, y + 0.8 * p["pitch"] - 0.75 * p["size"],
                          left + w, y + k * p["pitch"] - 0.2 * p["pitch"] + 0.15 * p["size"]))
            y += k * p["pitch"]
    return rects, h_drawn - inner


def _union(rects):
    return (min(q[0] for q in rects), min(q[1] for q in rects), max(q[2] for q in rects), max(q[3] for q in rects))


def _cut_any(a_rects, b_rects, x_tol: float = OVERLAP_TOL) -> tuple[float, float] | None:
    """Largest overlap (width, height) between any two rectangles beyond the tolerances, else None."""
    best = None
    for a in a_rects:
        for b in b_rects:
            cw, ch = _cut(a, b)
            if cw > x_tol and ch > OVERLAP_TOL and (best is None or cw * ch > best[0] * best[1]):
                best = (cw, ch)
    return best


def _cut(a, b) -> tuple[float, float]:
    """Overlap (width, height) of two (x0, y0, x1, y1) rectangles."""
    return min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])


def _inside(inner, outer, tol: float = OVERLAP_TOL) -> bool:
    return (inner[0] >= outer[0] - tol and inner[1] >= outer[1] - tol
            and inner[2] <= outer[2] + tol and inner[3] <= outer[3] + tol)


def _label(el) -> str:
    txt = "".join(t.text or "" for t in el.iter("{%s}t" % NS["a"])).strip()
    if txt:
        return f"'{txt[:14]}'"
    nv = el.find(".//p:cNvPr", NS)
    return f"'{nv.get('name')}'" if nv is not None else "도형"


def overlap_check(root, sw: float, sh: float, page: int) -> list[dict]:
    """CB16: tables grown past their layout and text past its box, reaching into another shape."""
    items = []                       # (el, tag, box rect, drawn rect, ink rects, grow or overflow pt)
    for el, tag, r in _walk(_q(root, "p:cSld/p:spTree")):
        box = (r[0], r[1], r[0] + r[2], r[1] + r[3])
        if tag == "cxnSp" or r[2] <= 0.5 or r[3] <= 0.5:
            continue                             # lines and hairlines: dividers may touch text
        if tag == "graphicFrame":
            tbl = el.find(".//a:tbl", NS)
            if tbl is None:
                items.append((el, tag, box, box, None, 0.0))
                continue
            rows = _row_needs(tbl)
            grow = sum(n for _, n in rows) - sum(h for h, _ in rows)
            items.append((el, "tbl", box, (box[0], box[1], box[2], box[3] + max(0.0, grow)), None, grow))
            continue
        ext = _text_extent(el, r) if tag == "sp" else None
        vis = tag == "pic" or (tag == "sp" and _visible(el))
        if ext is None and not vis:
            continue
        items.append((el, tag if vis else "txt", box, box if vis else None, ext[0] if ext else None,
                      ext[1] if ext else 0.0))
    out, seen = [], set()
    for i, (el, tag, box, drawn, ink, grow) in enumerate(items):
        if tag == "tbl" and grow > OVERLAP_TOL / 2:
            hits = []                            # (overlap pt, label) of shapes the grown rows reach
            for j, (el2, _t2, _b2, drawn2, ink2, _) in enumerate(items):
                if j == i or (drawn2 and _inside(box, drawn2)):
                    continue                     # the table's own panel or the slide background
                for other in ([drawn2] if drawn2 else []) + [ink2 or []]:
                    other = other if isinstance(other, list) else [other]
                    now, was = _cut_any([drawn], other), _cut_any([box], other)
                    if now and not was:
                        seen.add((i, j))
                        hits.append((now[1], _label(el2)))
                        break
            if hits:
                depth = max(h for h, _ in hits)
                names = ", ".join(lb for _, lb in hits[:3]) + (f" 외 {len(hits) - 3}개" if len(hits) > 3 else "")
                out.append({"code": "CB16", "page": page, "fill": None,
                            "msg": f"표 {_label(el)[:16]}… 칸 글 높이 때문에 PowerPoint에서 {grow:.1f}pt 늘어나 "
                                   f"아래 개체({names})와 {depth:.1f}pt 겹침 — --fix가 행 높이를 글에 맞춰 틀 안에서 나누고, "
                                   "그래도 모자라면 칸 글을 줄이거나 표 아래 개체를 내리세요"})
            elif drawn[3] > sh + OVERLAP_TOL:
                out.append({"code": "CB16", "page": page, "fill": None,
                            "msg": f"표 {_label(el)[:16]}… PowerPoint에서 {grow:.1f}pt 늘어나 장표 아래로 넘침"})
        if not ink:
            continue
        text = _union(ink)
        # text past its own box (visible card) or out of the card it sits on
        host = min((it for k, it in enumerate(items) if k != i and it[3] is not None and _inside(box, it[3])
                    and it[1] != "tbl"), key=lambda it: (it[3][2] - it[3][0]) * (it[3][3] - it[3][1]), default=None)
        frame = drawn if drawn is not None else (host[3] if host else None)
        if frame is not None and grow > OVERLAP_TOL and not _inside(text, frame):
            past = max(frame[1] - text[1], text[3] - frame[3], 0.0)
            if past > BOX_OUT_TOL:
                out.append({"code": "CB16", "page": page, "fill": None,
                            "msg": f"{_label(el)} 글이 상자보다 {grow:.1f}pt 길어 상자 밖으로 {past:.1f}pt 넘침 — "
                                   "글을 줄이거나 상자를 키우세요(글자 크기는 같은 묶음과 맞춤)"})
                continue
        hits = []
        for j, (el2, tag2, box2, drawn2, ink2, _) in enumerate(items):
            if j == i or (j, i) in seen or (i, j) in seen:
                continue
            for other, kind in ((ink2, "글"), ([drawn2] if drawn2 else None, "개체")):
                if not other:
                    continue
                if kind == "개체" and (tag2 == "pic" or min(box2[2] - box2[0], box2[3] - box2[1]) < THIN
                                      or _inside(box, drawn2) or _inside(drawn2, box) or _inside(text, drawn2)
                                      or (drawn is not None and j < i)):
                    continue                     # pictures (CB14), accent bars, its own card, shapes inside
                                                 # it, or a filled badge drawn on top of the shape on purpose
                cut = _cut_any(ink, other, TEXT_X_TOL)
                if cut:
                    seen.add((i, j))
                    hits.append((cut[0], cut[1], f"{kind} {_label(el2)}"))
                    break
        if hits:
            cw, ch, _ = max(hits, key=lambda x: x[0] * x[1])
            names = ", ".join(dict.fromkeys(n for *_, n in hits))
            out.append({"code": "CB16", "page": page, "fill": None,
                        "msg": f"{_label(el)} 글이 {names}와(과) 겹침(최대 {cw:.0f}×{ch:.0f}pt) — "
                               "위치·상자 크기를 띄우거나 글을 줄이세요"})
    return out


def fit_tables(root) -> list[str]:
    """CB16 fix: give each grown row the height its text needs, taken from rows with room, so the
    table keeps its laid-out frame. When the frame is too small for every row, cell top/bottom
    margins come down in 0.05 cm steps (not below CELL_MIN_MARGIN) until it fits. Returns a note per
    table changed."""
    notes = []
    for gf in root.iter("{%s}graphicFrame" % NS["p"]):
        if any(isinstance(a.tag, str) and etree.QName(a).localname == "Fallback" for a in gf.iterancestors()):
            continue                             # the Choice copy is the one PowerPoint draws
        tbl = gf.find(".//a:tbl", NS)
        if tbl is None:
            continue
        have = [int(tr.get("h")) / PT for tr in tbl.findall("a:tr", NS)]
        frame = sum(have)
        need = _need_only(tbl)
        if all(n <= h + 0.05 for h, n in zip(have, need)):
            continue
        note = ""
        if sum(max(h, n) for h, n in zip(have, need)) > frame + 0.05 and sum(need) > frame:
            cur = max((v for tc in tbl.iter("{%s}tc" % NS["a"]) for v in _cell_margins(tc)[2:]), default=3.6)
            m = cur
            while m > CELL_MIN_MARGIN + 1e-6 and sum(need) > frame:
                m = max(CELL_MIN_MARGIN, (math.ceil(m / INSET_STEP - 1e-6) - 1) * INSET_STEP)
                need = _need_only(tbl, m)
            for tc in tbl.iter("{%s}tc" % NS["a"]):
                pr = _q(tc, "a:tcPr")
                if pr is None:
                    pr = etree.SubElement(tc, "{%s}tcPr" % NS["a"])
                for k in ("marT", "marB"):
                    if _ins(pr, k, 3.6) > m + 1e-6:
                        pr.set(k, str(int(round(m / INSET_STEP)) * 18000))
            note = f", 칸 위아래 여백 {cur:.2f}→{m:.2f}pt"
        short = sum(max(0.0, n - h) for h, n in zip(have, need))
        room = [max(0.0, h - n) for h, n in zip(have, need)]
        take = min(1.0, short / sum(room)) if sum(room) else 0.0
        new = [n if n > h else h - r * take for h, n, r in zip(have, need, room)]
        for tr, h in zip(tbl.findall("a:tr", NS), new):
            tr.set("h", str(int(round(h * PT))))
        ext = gf.find("p:xfrm/a:ext", NS)
        if ext is not None:
            ext.set("cy", str(sum(int(tr.get("h")) for tr in tbl.findall("a:tr", NS))))
        left = sum(new) - frame
        notes.append(f"표 {_label(gf)[:16]}… 행 높이를 글에 맞춤{note}"
                     + (f" — 틀이 {left:.1f}pt 모자라 표가 그만큼 길어짐(아래 개체 확인)" if left > 0.05 else ""))
    return notes


# ---- CB17 수식 상하 여백 (2026-12-08 user): an equation pinned to the top of its box -----------------
# svg_to_pptx sized each equation box from an estimate (taller than PowerPoint draws: 47.4 pt box,
# 34.1 pt equation) and left it anchored at the top, so the equation touched the top of the white
# frame and the spare height piled up underneath (2.1 pt vs 15.3 pt, 물리적리스크 산식 v4 p10).
EQ_GAP_TOL = 2.5                # pt; or 8% of the frame height, whichever is larger


def _math_ink_h(tb) -> float:
    """Drawn height of a text body holding Office Math. Measured in PowerPoint 2026-12-08 (26 equations,
    9.5–13.1 pt): plain 1.2 em, subscript 1.25 em, superscript 1.45 em, fraction ≈ 2.45 em (2.1–2.7),
    sum/product with limits ≈ 2.9 em."""
    h = 0.0
    for p in tb.findall("a:p", NS):
        size = max((int(r.get("sz")) / 100 for r in p.iter("{%s}rPr" % NS["a"]) if r.get("sz")), default=DEF_SIZE)
        m = p.find("{%s}m" % A14_NS)
        if m is None:
            h += SINGLE * size if "".join(t.text or "" for t in p.iter("{%s}t" % NS["a"])).strip() else 0.0
            continue
        tags = {etree.QName(e).localname for e in m.iter(f"{{{M_NS}}}*")}
        k = (2.9 if tags & {"nary", "limLow", "limUpp"} else 2.45 if tags & {"f", "eqArr", "m"}
             else 1.45 if tags & {"sSup", "sSubSup", "sPre"} else 1.25 if "sSub" in tags else SINGLE)
        h += k * size
    return h


def _equation_boxes(root):
    """(sp, slide rect, frame rect, ink top, ink height) for each Office Math text box that is the only
    text inside the smallest filled shape around it."""
    items = list(_walk(_q(root, "p:cSld/p:spTree")))
    for el, tag, r in items:
        if tag != "sp" or el.find(".//{%s}m" % A14_NS) is None:
            continue
        tb = _q(el, "p:txBody")
        hosts = [(el2, r2) for el2, tag2, r2 in items if el2 is not el and tag2 == "sp" and _visible(el2)
                 and r2[0] - 0.5 <= r[0] and r2[1] - 0.5 <= r[1] and r2[0] + r2[2] + 0.5 >= r[0] + r[2]
                 and r2[1] + r2[3] + 0.5 >= r[1] + r[3] and r2[3] < r[3] * 4]
        if not hosts:
            continue
        host, hr = min(hosts, key=lambda h: h[1][2] * h[1][3])
        others = [el2 for el2, tag2, r2 in items if el2 is not el and el2 is not host and tag2 == "sp"
                  and "".join(t.text or "" for t in el2.iter("{%s}t" % NS["a"])).strip()
                  and hr[0] - 0.5 <= r2[0] + r2[2] / 2 <= hr[0] + hr[2] + 0.5
                  and hr[1] - 0.5 <= r2[1] + r2[3] / 2 <= hr[1] + hr[3] + 0.5]
        if others or "".join(t.text or "" for t in host.iter("{%s}t" % NS["a"])).strip():
            continue                             # the frame holds other text: equal gaps are not the rule
        bp = _q(tb, "a:bodyPr")
        t, b = _ins(bp, "tIns", 3.6), _ins(bp, "bIns", 3.6)
        ink = _math_ink_h(tb)
        anchor = (bp.get("anchor") if bp is not None else None) or "t"
        inner = r[3] - t - b
        top = {"ctr": r[1] + t + (inner - ink) / 2, "b": r[1] + r[3] - b - ink}.get(anchor, r[1] + t)
        yield el, r, hr, top, ink


def equation_gaps(root, page: int) -> list[dict]:
    """CB17: an equation alone in its frame must sit with equal space above and below."""
    out = []
    for el, r, hr, top, ink in _equation_boxes(root):
        gt, gb = top - hr[1], hr[1] + hr[3] - (top + ink)
        if abs(gt - gb) > max(EQ_GAP_TOL, 0.08 * hr[3]):
            out.append({"code": "CB17", "page": page, "fill": None,
                        "msg": f"수식 {_label(el)[:18]} 위 여백 {gt:.1f}pt · 아래 {gb:.1f}pt(틀 높이 {hr[3]:.0f}pt) — "
                               "수식 상자를 세로 가운데 정렬하고 틀 가운데에 두세요(--fix)"})
    return out


def center_equations(root) -> list[str]:
    """CB17 fix: anchor each lone equation box at its vertical centre and centre the box in its frame
    (the mc:Fallback copy moves with it)."""
    notes = []
    for el, r, hr, top, ink in list(_equation_boxes(root)):
        gt, gb = top - hr[1], hr[1] + hr[3] - (top + ink)
        if abs(gt - gb) <= 0.5:
            continue
        ac = next((a for a in el.iterancestors() if isinstance(a.tag, str)
                   and etree.QName(a).localname == "AlternateContent"), None)
        copies = list(ac.iter("{%s}sp" % NS["p"])) if ac is not None else [el]
        ext = el.find("p:spPr/a:xfrm/a:ext", NS)
        sy = r[3] / max(1e-6, int(ext.get("cy")) / PT)      # group scale, slide pt per local pt
        h_new = min(max(r[3], ink + 1.0), hr[3])           # never taller than the frame
        dy = (hr[1] + (hr[3] - h_new) / 2) - r[1]
        for s in copies:
            bp = s.find("p:txBody/a:bodyPr", NS)
            if bp is not None:
                bp.set("anchor", "ctr")
            off, ex = s.find("p:spPr/a:xfrm/a:off", NS), s.find("p:spPr/a:xfrm/a:ext", NS)
            off.set("y", str(int(round(int(off.get("y")) + dy / sy * PT))))
            ex.set("cy", str(int(round(h_new / sy * PT))))
        notes.append(f"수식 {_label(el)[:18]} 세로 가운데(위 {gt:.1f}·아래 {gb:.1f}pt → 같게)")
    return notes


# ---- CB21 (2026-12-10 user): "표에서도 세로 가운데 정렬, 왠만하면 행과 열의 간격 동일" and
# "표 본문도 2줄이 넘지 않고 동일 줄이면 가운데 정렬, 두줄 이상 기술이면 왼쪽 정렬".
# Rows and columns grown in proportion to their text read as machine-made; one alignment for a whole
# table centres long descriptions. layout_tables sets both at export, table_layout_check reports them.
EQ_COL_NARROW = 0.6      # a column narrower than 0.6 × the widest (번호·구분·항목명) keeps its width
EQ_TOL_PT = 1.0          # rows/columns within 1 pt count as equal
CTR_MAX_LINES = 2        # a column whose body cells all hold the same 1–2 lines is centred
SHORT_CELL_CHARS = 12    # a column of one-paragraph values this short is centred even when some wrap (2026-12-13 user)


def _frame_name(gf) -> str:
    nv = gf.find("p:nvGraphicFramePr/p:cNvPr", NS)
    return (nv.get("name") if nv is not None else None) or "표"


def _table_frames(root):
    """(graphicFrame, tbl) of the tables PowerPoint draws, TOC tables left out (chapter titles stay left)."""
    for gf in root.iter("{%s}graphicFrame" % NS["p"]):
        if any(isinstance(a.tag, str) and etree.QName(a).localname == "Fallback" for a in gf.iterancestors()):
            continue
        tbl = gf.find(".//a:tbl", NS)
        if tbl is None or re.search(r"toc|목차", _frame_name(gf), re.I):
            continue
        yield gf, tbl


def _merged(tbl) -> bool:
    return any(tc.get("hMerge") or tc.get("vMerge") or int(tc.get("gridSpan", "1")) > 1
               or int(tc.get("rowSpan", "1")) > 1 for tc in tbl.iter("{%s}tc" % NS["a"]))


def _head_rows(tbl) -> int:
    pr = _q(tbl, "a:tblPr")
    return 0 if pr is not None and pr.get("firstRow") == "0" else 1


def _cell_lines(tc, w: float) -> int:
    ml, mr, _, _ = _cell_margins(tc)
    return _block([_para(p, max(1.0, w - ml - mr) * WRAP_SLACK) for p in tc.findall("a:txBody/a:p", NS)])[0]


def column_aligns(tbl) -> dict[int, str]:
    """Body alignment per grid column: centred when every non-empty body cell of the column holds the
    same number of lines, at most CTR_MAX_LINES, or holds one short value (SHORT_CELL_CHARS), however
    many lines it wraps to; left when it holds descriptions (more lines, or a mix)."""
    cols = [int(c.get("w")) / PT for c in tbl.findall("a:tblGrid/a:gridCol", NS)]
    counts: dict[int, list[int]] = {}
    wordy: set[int] = set()
    for tr in tbl.findall("a:tr", NS)[_head_rows(tbl):]:
        ci = 0
        for tc in tr.findall("a:tc", NS):
            span = int(tc.get("gridSpan", "1"))
            j, ci = ci, ci + 1
            if span > 1 or tc.get("hMerge") or tc.get("vMerge") or int(tc.get("rowSpan", "1")) > 1:
                continue
            n = _cell_lines(tc, cols[j])
            if n:
                counts.setdefault(j, []).append(n)
                paras = _cell_paras(tc)
                text = "".join(t.text or "" for p in paras for t in p.iter("{%s}t" % NS["a"])).strip()
                if len(paras) > 1 or len(text) > SHORT_CELL_CHARS:
                    wordy.add(j)
    return {j: ("ctr" if j not in wordy or (max(ns) <= CTR_MAX_LINES and len(set(ns)) == 1) else "l")
            for j, ns in counts.items()}


def _cell_paras(tc):
    return [p for p in tc.findall("a:txBody/a:p", NS)
            if "".join(t.text or "" for t in p.iter("{%s}t" % NS["a"])).strip()]


def _set_algn(p, algn: str) -> bool:
    ppr = p.find("a:pPr", NS)
    cur = (ppr.get("algn") if ppr is not None else None) or "l"
    if cur == algn:
        return False
    if ppr is None:
        ppr = etree.Element("{%s}pPr" % NS["a"])
        p.insert(0, ppr)
    if algn == "l":
        ppr.attrib.pop("algn", None)
    else:
        ppr.set("algn", algn)
    return True


def align_table(tbl) -> int:
    """Header rows centred; body columns by column_aligns. Returns paragraphs changed."""
    plan, head, n = column_aligns(tbl), _head_rows(tbl), 0
    for ri, tr in enumerate(tbl.findall("a:tr", NS)):
        for j, tc in enumerate(tr.findall("a:tc", NS)):
            want = "ctr" if ri < head else plan.get(j)
            if want is None or int(tc.get("gridSpan", "1")) > 1:
                continue
            n += sum(_set_algn(p, want) for p in _cell_paras(tc))
    return n


def _unbreak(tbl, cols: set[int]) -> None:
    """Drop the balanced <a:br/> the exporter put in cells of resized columns (PowerPoint rewraps)."""
    for tr in tbl.findall("a:tr", NS):
        for j, tc in enumerate(tr.findall("a:tc", NS)):
            if j not in cols:
                continue
            for p in tc.findall("a:txBody/a:p", NS):
                for br in p.findall("a:br", NS):
                    prev = br.getprevious()
                    run = etree.Element("{%s}r" % NS["a"])
                    rpr = prev.find("a:rPr", NS) if prev is not None and etree.QName(prev).localname == "r" else None
                    if rpr is not None:
                        run.append(copy.deepcopy(rpr))
                    etree.SubElement(run, "{%s}t" % NS["a"]).text = " "
                    br.addprevious(run)
                    p.remove(br)


def _row_fills(tbl) -> list[tuple[int, float]]:
    """(most lines, fullest cell fill) per row, the CB09 measure."""
    cols = [int(c.get("w")) / PT for c in tbl.findall("a:tblGrid/a:gridCol", NS)]
    out = []
    for tr in tbl.findall("a:tr", NS):
        rh, n_max, best, ci = int(tr.get("h")) / PT, 0, 0.0, 0
        for tc in tr.findall("a:tc", NS):
            w = sum(cols[ci:ci + int(tc.get("gridSpan", "1"))])
            ci += 1
            ml, mr, mt, mb = _cell_margins(tc)
            n, h, _ = _block([_para(p, max(1.0, w - ml - mr)) for p in tc.findall("a:txBody/a:p", NS)])
            if n:
                n_max = max(n_max, n)
                best = max(best, h / max(1.0, rh - mt - mb))
        out.append((n_max, best))
    return out


def _even_columns(tbl) -> str | None:
    """Columns other than the narrow 번호·구분 ones share one width, when every row still fits the frame."""
    grid = tbl.findall("a:tblGrid/a:gridCol", NS)
    cols = [int(c.get("w")) for c in grid]
    if len(cols) < 2:
        return None
    top = max(cols)
    while True:                          # equal widths lower the widest; a column that then qualifies joins
        free = [j for j, w in enumerate(cols) if w >= EQ_COL_NARROW * top - 1]
        share_now = sum(cols[j] for j in free) / len(free)
        if abs(share_now - top) < 1:
            break
        top = share_now
    if len(free) < 2 or max(cols[j] for j in free) - min(cols[j] for j in free) <= EQ_TOL_PT * PT:
        return None
    total = sum(cols[j] for j in free)
    share, rest = divmod(total, len(free))
    new = list(cols)
    for k, j in enumerate(free):
        new[j] = share + (1 if k < rest else 0)
    frame = sum(int(tr.get("h")) for tr in tbl.findall("a:tr", NS)) / PT
    keep = copy.deepcopy(tbl)
    _unbreak(tbl, set(free))
    for c, w in zip(grid, new):
        c.set("w", str(w))
    if sum(_need_only(tbl)) > frame + 0.5:
        tbl.getparent().replace(tbl, keep)
        return None
    return f"열 {len(free)}개 같은 폭 {share / PT:.1f}pt"


def _even_rows(tbl) -> str | None:
    """Body rows share the frame equally; a row whose text needs more keeps its need and the others
    share the rest. Skipped when a multi-line row would drop under the CB09 fill."""
    trs = tbl.findall("a:tr", NS)
    head = _head_rows(tbl)
    body = trs[head:]
    if len(body) < 2:
        return None
    hs = [int(tr.get("h")) / PT for tr in body]
    if max(hs) - min(hs) <= EQ_TOL_PT:
        return None
    need = _need_only(tbl)[head:]
    total, fixed = sum(hs), {}
    while True:
        rest = [i for i in range(len(body)) if i not in fixed]
        if not rest:
            return None
        share = (total - sum(fixed.values())) / len(rest)
        grow = {i: need[i] for i in rest if need[i] > share + 0.01}
        if not grow:
            break
        fixed.update(grow)
    new = [fixed.get(i, share) for i in range(len(body))]
    if all(abs(a - b) <= EQ_TOL_PT for a, b in zip(new, hs)):
        return None
    before = _row_fills(tbl)[head:]
    saved = [tr.get("h") for tr in body]
    emu = [int(round(h * PT)) for h in new]
    emu[-1] += int(round(total * PT)) - sum(emu)
    for tr, h in zip(body, emu):
        tr.set("h", str(h))
    try:
        import content_balance_check as cb
        floor = cb.TABLE_FILL_MIN
    except Exception:  # noqa: BLE001
        floor = 0.5
    after = _row_fills(tbl)[head:]
    if any(n >= 2 and f < floor <= b for (n, f), (_, b) in zip(after, before)):
        for tr, h in zip(body, saved):
            tr.set("h", h)
        return None
    return f"본문 행 {len(body)}개 같은 높이 {share:.1f}pt" + (f"(글이 많은 {len(fixed)}행 제외)" if fixed else "")


# ---- stranded word (2026-12-10 user: 여백이 넉넉한데 한 단어씩 줄바꿈) --------------------------
# A cell whose last line is one short word while a neighbour column has room: the narrow column is
# widened just enough to pull the word back, taking width from columns whose cells keep their line
# count. Widths are measured with the cell's font when the file is found (svg_to_pptx table.py).
ORPHAN_RATIO = 0.35          # a single word alone on a last line under 35% of the width = stranded
ORPHAN_GROW_MAX = 0.40       # widen a column by at most 40% of its width
WRAP_FIT = 0.98              # measured glyphs: PowerPoint fills a line to about 98% of the text width
_SEP = frozenset(("·", "ㆍ", "→", "←", "+", "/", "|", "-", "–", "—", "=", "×"))


def _font_for(tc):
    try:
        from svg_to_pptx.native_objects.table import _measure_font
    except Exception:  # noqa: BLE001 - estimate without the exporter
        return None
    for tag in ("a:ea", "a:latin"):
        el = tc.find(f".//a:rPr/{tag}", NS)
        if el is not None and el.get("typeface"):
            return _measure_font(el.get("typeface"))
    return None


def _cell_words(tc) -> list[tuple[float, bool, list[str]]]:
    """(size pt, bold, words) per paragraph; explicit breaks read as spaces, a lone '·' sticks to the
    word before it (PowerPoint never starts a line with it in these decks)."""
    out = []
    for p in tc.findall("a:txBody/a:p", NS):
        text, size, bold = "", None, False
        for el in p:
            tag = etree.QName(el).localname
            if tag == "br":
                text += " "
            elif tag in ("r", "fld"):
                text += "".join(t.text or "" for t in el.iter("{%s}t" % NS["a"]))
                rpr = el.find("a:rPr", NS)
                if rpr is not None and rpr.get("sz") and size is None:
                    size = int(rpr.get("sz")) / 100
                bold = bold or (rpr is not None and rpr.get("b") == "1")
            elif tag == "m":
                return []                        # Office Math: leave the cell alone
        words: list[str] = []
        for w in text.split(" "):
            if not w:
                continue
            if words and w in _SEP:
                words[-1] += " " + w
            else:
                words.append(w)
        if words:
            out.append((size or DEF_SIZE, bold, words))
    return out


def _wrap_widths(words, size, bold, font, avail) -> list[float]:
    """Greedy word wrap at `avail` pt; widths of the lines."""
    k = size * (1.04 if bold else 1.0)
    em = (lambda s: font.getlength(s) / 1000) if font is not None else (lambda s: sum(_char_em(c) for c in s))
    sp = em(" ") * k
    lines, cur = [], -1.0
    for w in words:
        ww = em(w) * k
        if cur >= 0 and cur + sp + ww > avail:
            lines.append(cur)
            cur = ww
        else:
            cur = ww if cur < 0 else cur + sp + ww
    lines.append(cur)
    return lines


def _min_avail(paras, font, avail, lines_of) -> float:
    """Smallest text width at which every paragraph keeps lines_of(paragraph index) lines or fewer."""
    lo, hi = 1.0, avail
    for _ in range(20):
        mid = (lo + hi) / 2
        if all(len(_wrap_widths(w, s, b, font, mid)) <= lines_of(i) for i, (s, b, w) in enumerate(paras)):
            hi = mid
        else:
            lo = mid
    return hi


def _br_segments(tc):
    """(size, bold, line text) for every explicit line of the cell."""
    out = []
    for p in tc.findall("a:txBody/a:p", NS):
        cur, size, bold = "", DEF_SIZE, False
        for el in p:
            tag = etree.QName(el).localname
            if tag == "br":
                out.append((size, bold, cur))
                cur = ""
            elif tag in ("r", "fld"):
                cur += "".join(t.text or "" for t in el.iter("{%s}t" % NS["a"]))
                rpr = el.find("a:rPr", NS)
                if rpr is not None and rpr.get("sz"):
                    size = int(rpr.get("sz")) / 100
                bold = bold or (rpr is not None and rpr.get("b") == "1")
        out.append((size, bold, cur))
    return [o for o in out if o[2].strip()]


def _unbreak_cell(tc) -> None:
    for p in tc.findall("a:txBody/a:p", NS):
        for br in p.findall("a:br", NS):
            prev = br.getprevious()
            run = etree.Element("{%s}r" % NS["a"])
            rpr = prev.find("a:rPr", NS) if prev is not None and etree.QName(prev).localname == "r" else None
            if rpr is not None:
                run.append(copy.deepcopy(rpr))
            etree.SubElement(run, "{%s}t" % NS["a"]).text = " "
            br.addprevious(run)
            p.remove(br)


def _cells_by_col(tbl):
    cols = len(tbl.findall("a:tblGrid/a:gridCol", NS))
    by = {j: [] for j in range(cols)}
    for tr in tbl.findall("a:tr", NS):
        for j, tc in enumerate(tr.findall("a:tc", NS)):
            if j < cols:
                by[j].append(tc)
    return by


def _stranded_need(tc, w: float) -> float | None:
    """Extra column width (pt) that pulls a stranded last word back, or None when none is stranded."""
    paras = _cell_words(tc)
    if not paras:
        return None
    font = _font_for(tc)
    ml, mr, _, _ = _cell_margins(tc)
    avail = (w - ml - mr) * WRAP_FIT
    need = None
    for s, b, words in paras:
        if tc.find(".//a:br", NS) is None:    # PowerPoint wraps it; measured glyphs match its own widths
            ls = _wrap_widths(words, s, b, font, avail / WRAP_FIT)
        else:
            ls = _wrap_widths(words, s, b, font, avail)
        lone = _wrap_widths(words[-1:], s, b, font, 1e9)[0] if words else 0.0
        if len(ls) >= 2 and ls[-1] <= lone + 0.01 and ls[-1] < ORPHAN_RATIO * avail:   # one word alone
            fit = _min_avail([(s, b, words)], font, sum(ls) * 2, lambda _i, n=len(ls) - 1: n)
            need = max(need or 0.0, fit / WRAP_FIT - avail / WRAP_FIT)
    return need


def _keep_lines_width(tcs, w: float) -> float:
    """Narrowest column width at which no cell of the column gains a line."""
    best = 0.0
    for tc in tcs:
        paras = _cell_words(tc)
        if not paras:
            continue
        font = _font_for(tc)
        ml, mr, _, _ = _cell_margins(tc)
        avail = (w - ml - mr) * WRAP_FIT
        counts = [len(_wrap_widths(wd, s, b, font, avail)) for s, b, wd in paras]
        best = max(best, _min_avail(paras, font, avail, lambda i: counts[i]) / WRAP_FIT + ml + mr)
    return best


def _widen_for_orphans(tbl) -> str | None:
    """Widen a column whose cell strands one word, from columns that keep their line counts. A group of
    equal wide columns gives up width equally, so CB21's even columns stay even."""
    if _merged(tbl):
        return None
    grid = tbl.findall("a:tblGrid/a:gridCol", NS)
    cols = [int(c.get("w")) / PT for c in grid]
    if len(cols) < 2:
        return None
    by = _cells_by_col(tbl)
    top = max(cols)
    equal = [j for j, w in enumerate(cols) if abs(w - top) <= EQ_TOL_PT]
    changed = []
    for j in range(len(cols)):
        if j in equal and len(equal) >= 2:
            continue                             # equal columns stay equal; the exporter balances lines
        need = max((n for n in (_stranded_need(tc, cols[j]) for tc in by[j]) if n), default=None)
        if not need or need > ORPHAN_GROW_MAX * cols[j]:
            continue
        need += 1.0
        slack = {k: cols[k] - _keep_lines_width(by[k], cols[k]) for k in range(len(cols)) if k != j}
        donors = [k for k in equal if k != j] if len(equal) >= 2 else []
        if donors and all(slack[k] >= need / len(donors) for k in donors):
            take = {k: need / len(donors) for k in donors}
        else:
            k = max(slack, key=slack.get)
            if slack[k] < need:
                continue
            take = {k: need}
        cols[j] += need
        for k, d in take.items():
            cols[k] -= d
        changed.append(j)
    if not changed:
        return None
    emu = [int(round(w * PT)) for w in cols]
    emu[-1] += sum(int(c.get("w")) for c in grid) - sum(emu)
    for c, w in zip(grid, emu):
        c.set("w", str(w))
    # explicit balanced breaks were set for the old widths: drop them where a column changed and a
    # line no longer fits, or where the column grew (PowerPoint now fits more on a line)
    by = _cells_by_col(tbl)
    for k in range(len(cols)):
        if k in changed:
            _unbreak(tbl, {k})
            continue
        for tc in by[k]:
            if tc.find(".//a:br", NS) is None:
                continue
            font = _font_for(tc)
            ml, mr, _, _ = _cell_margins(tc)
            avail = (cols[k] - ml - mr) * WRAP_FIT
            if any(len(_wrap_widths([seg], s_, b_, font, avail)) > 1 for s_, b_, seg in _br_segments(tc)):
                _unbreak_cell(tc)
    return f"낱말 하나가 줄로 떨어지던 {len(changed)}열 넓힘"


def layout_tables(root) -> list[str]:
    """CB21 fix at export: even columns, even body rows, body alignment by column. Tables with merged
    cells keep their grid (alignment still applies). Returns a note per table changed."""
    notes = []
    for gf, tbl in list(_table_frames(root)):
        done = []
        if not _merged(tbl):
            for step in (_even_columns, _widen_for_orphans, _even_rows):
                note = step(tbl)
                tbl = gf.find(".//a:tbl", NS)
                if note:
                    done.append(note)
        k = align_table(tbl)
        if k:
            done.append(f"본문 정렬 {k}문단(짧은 열 가운데·서술 열 왼쪽)")
        if done:
            notes.append(f"표 {_frame_name(gf)}: " + " · ".join(done))
    return notes


def table_layout_check(root, page: int) -> list[dict]:
    """CB21: what layout_tables would still change — uneven rows/columns that could be even, or body
    alignment off the column rule."""
    out = []
    for gf, tbl in list(_table_frames(root)):
        probe = copy.deepcopy(gf)
        t2 = probe.find(".//a:tbl", NS)
        issues = []
        if not _merged(t2):
            for step, what in ((_even_columns, "열 폭이 다름(같게 맞출 수 있음)"),
                               (_widen_for_orphans, "낱말 하나가 줄로 떨어짐(옆 열 여유로 넓힐 수 있음)"),
                               (_even_rows, "본문 행 높이가 다름(같게 맞출 수 있음)")):
                if step(t2):
                    issues.append(what)
                t2 = probe.find(".//a:tbl", NS)
        k = align_table(copy.deepcopy(tbl))
        if k:
            issues.append(f"본문 {k}문단 정렬이 규칙과 다름(짧은 값 열·같은 1~2줄 열은 가운데, 서술 열은 왼쪽)")
        if issues:
            out.append({"code": "CB21", "page": page, "fill": None,
                        "msg": f"{_frame_name(gf)}: " + " · ".join(issues) + " — 내보내기가 맞춥니다(pptx_fill_check.fit_pptx)"})
    return out


def fit_tables_xml(xml: bytes) -> tuple[bytes, list[str]]:
    """layout_tables, fit_tables and center_equations on one slide part; the bytes come back unchanged
    when nothing needed fitting. The table layout repeats until it settles (three passes at most): a
    row fit can strand a word that only the next layout pass widens, and CB21 would then report a
    table the export claims to have fixed."""
    root = etree.fromstring(xml)
    notes = layout_tables(root) + fit_tables(root) + center_equations(root)
    for _ in range(2):
        again = layout_tables(root)
        if not again:
            break
        notes += again + fit_tables(root)
    return (etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True) if notes else xml), notes


def fit_pptx(path: Path, report: bool = True) -> tuple[list[str], list[dict]]:
    """Export step: fit_tables on every slide of a freshly written deck, in place, then the CB16
    findings still left (layout problems the row fit cannot solve). Used by svg_to_pptx and
    office_equations so a grown table never reaches the deck."""
    import os
    import tempfile
    log: list[str] = []
    with zipfile.ZipFile(path) as z:
        parts = {i.filename: z.read(i.filename) for i in z.infolist()}
        infos = z.infolist()
    for name in sorted(parts):
        if re.match(r"ppt/slides/slide\d+\.xml$", name) and (b"<a:tbl" in parts[name] or b"a14:m" in parts[name]):
            parts[name], notes = fit_tables_xml(parts[name])
            log += [f"{posixpath.basename(name)}: {n}" for n in notes]
    if log:
        fd, tmp = tempfile.mkstemp(suffix=".pptx", dir=str(path.parent))
        os.close(fd)
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zo:
            for info in infos:
                zo.writestr(info, parts[info.filename])
        os.replace(tmp, path)
    left = [f for f in check(path) if f["code"] in ("CB16", "CB17")] if report else []
    return log, left


def _need_only(tbl, margin: float | None = None) -> list[float]:
    """Height each row's text needs (no laid-out floor), with top/bottom margins capped at `margin`."""
    rows = tbl.findall("a:tr", NS)
    saved = [tr.get("h") for tr in rows]
    for tr in rows:
        tr.set("h", "0")
    try:
        return [n for _, n in _row_needs(tbl, margin)]
    finally:
        for tr, h in zip(rows, saved):
            tr.set("h", h)


# ---- CB18–CB20, W01 (2026-12-10 user): tells that a deck was machine-made --------------------------
# CB18 font size / line pitch / paragraph spacing not in 0.5 pt steps (10.3pt, 13.1pt).
# CB19 table cells not centred vertically (no anchor = PowerPoint top).
# CB20 a filled shape whose left and right text insets differ, sit off the 0.05 cm grid,
#      or differ from same-size sibling boxes on the slide.
# W01  awkward pure-Korean words and non-business tone (business_wording.py).
_DEFAULT_INSETS = {0, 45720, 91440}      # PowerPoint's own 0 / 0.127 / 0.254 cm


def _off_half_point(val: str | None) -> bool:
    return val is not None and val.lstrip("-").isdigit() and int(val) % 50 != 0


def point_steps(root, page: int) -> list[dict]:
    """CB18: every sz and spcPts value is a whole 0.5 pt."""
    bad = []
    for tag in ("rPr", "defRPr", "endParaRPr"):
        bad += [f"{int(e.get('sz')) / 100:g}pt" for e in root.iter("{%s}%s" % (NS["a"], tag)) if _off_half_point(e.get("sz"))]
    for e in root.iter("{%s}spcPts" % NS["a"]):
        if _off_half_point(e.get("val")):
            bad.append(f"간격 {int(e.get('val')) / 100:g}pt")
    if not bad:
        return []
    uniq = sorted(set(bad), key=bad.index)
    return [{"code": "CB18", "page": page,
             "msg": f"글자 크기·줄간격이 0.5pt 단위가 아닙니다({len(bad)}곳: {', '.join(uniq[:5])}) — 10·10.5·11pt처럼 0.5pt 단위로"}]


def table_centring(root, page: int) -> list[dict]:
    """CB19: every visible table cell is anchored in the vertical centre."""
    out = []
    for gf in root.iter("{%s}graphicFrame" % NS["p"]):
        tbl = gf.find(".//a:tbl", NS)
        if tbl is None:
            continue
        cells = [tc for tc in tbl.iter("{%s}tc" % NS["a"]) if not (tc.get("hMerge") or tc.get("vMerge"))]
        off, uneven = [], 0
        for tc in cells:
            pr = _q(tc, "a:tcPr")
            anchor = pr.get("anchor") if pr is not None else None
            if anchor != "ctr":
                off.append(anchor or "없음(위)")
            mar = (lambda k: int(pr.get(k)) if pr is not None and pr.get(k) is not None else 91440)
            if abs(mar("marL") - mar("marR")) > 18000:
                uneven += 1
        if uneven:
            nv = gf.find("p:nvGraphicFramePr/p:cNvPr", NS)
            out.append({"code": "CB19", "page": page,
                        "msg": f"{(nv.get('name') if nv is not None else None) or '표'}: 셀 {uneven}개의 좌우 여백이 다릅니다 — 같은 값으로"})
        if off:
            nv = gf.find("p:nvGraphicFramePr/p:cNvPr", NS)
            name = (nv.get("name") if nv is not None else None) or "표"
            out.append({"code": "CB19", "page": page,
                        "msg": f"{name}: 셀 {len(off)}/{len(cells)}개가 세로 가운데 정렬이 아닙니다(anchor {sorted(set(off))[0]}) — 셀 세로 가운데(anchor=ctr)로"})
    return out


def inset_balance(root, page: int) -> list[dict]:
    """CB20: text inside a filled shape keeps equal left/right insets on the 0.05 cm grid."""
    out, boxes = [], []
    for sp in root.iter("{%s}sp" % NS["p"]):
        tb, g = _q(sp, "p:txBody"), _xfrm(sp)
        if tb is None or g is None or not _visible(sp) or not "".join(t.text or "" for t in tb.iter("{%s}t" % NS["a"])).strip():
            continue
        bp = _q(tb, "a:bodyPr")
        get = (lambda k: int(bp.get(k)) if bp is not None and bp.get(k) is not None else 91440)
        l_ins, r_ins = get("lIns"), get("rIns")
        label = "".join(t.text or "" for t in tb.iter("{%s}t" % NS["a"])).strip()[:12]
        if abs(l_ins - r_ins) > 18000:
            out.append({"code": "CB20", "page": page,
                        "msg": f"상자 '{label}': 좌우 안쪽 여백이 다릅니다(왼쪽 {l_ins / 360000:.2f}cm · 오른쪽 {r_ins / 360000:.2f}cm) — 같은 값으로"})
            continue
        odd = [k for k in ("lIns", "rIns", "tIns", "bIns")
               if bp is not None and bp.get(k) is not None and int(bp.get(k)) not in _DEFAULT_INSETS and int(bp.get(k)) % 18000]
        if odd:
            out.append({"code": "CB20", "page": page,
                        "msg": f"상자 '{label}': 안쪽 여백이 0.05cm 단위가 아닙니다("
                               + ", ".join(f"{k} {int(bp.get(k)) / 360000:.3f}cm" for k in odd) + ") — 0.1·0.15·0.2cm처럼"})
            continue
        boxes.append((round(g[2]), round(g[3]), l_ins, label))
    groups: dict[tuple[int, int], set[int]] = {}
    for w, h, l_ins, _ in boxes:
        groups.setdefault((w, h), set()).add(l_ins)
    for (w, h), ins in groups.items():
        if len(ins) > 1 and max(ins) - min(ins) > 18000:
            out.append({"code": "CB20", "page": page,
                        "msg": f"같은 크기 상자({w}×{h}pt)끼리 안쪽 여백이 다릅니다("
                               + " · ".join(f"{v / 360000:.2f}cm" for v in sorted(ins)) + ") — 한 값으로 맞추세요"})
    return out


def wording(root, page: int) -> list[dict]:
    """W01: pure-Korean coinages and chatty tone in slide text."""
    try:
        import business_wording as bw
    except Exception:  # noqa: BLE001
        return []
    seen, out = set(), []
    for p in root.iter("{%s}p" % NS["a"]):
        text = "".join(t.text or "" for t in p.iter("{%s}t" % NS["a"]))
        for hit in bw.find(text):
            if hit["word"] in seen:
                continue
            seen.add(hit["word"])
            out.append({"code": "W01", "page": page, "level": hit["level"], "msg": bw.message(hit)})
    return out


# ---- CB22 (2026-12-10 user): "글자 폰트 크기 키우는건 거버닝 메시지와 전체 본문보다 너무 커지면 안됨".
# Body text grown to fill a box (15 pt cards on an 11 pt deck, next to a 16.5 pt governing line) reads as
# padding. Multi-line body text stays at or under min(governing, deck body size + BODY_GROW_PT); fill
# comes from line spacing, box height or a table instead. fix_family never steps past the same cap.
BODY_GROW_PT = 2.0


def _runs_pt(el) -> list[tuple[float, int]]:
    """(size pt, characters) per run under `el`."""
    out = []
    for r in el.iter("{%s}r" % NS["a"]):
        t = "".join(x.text or "" for x in r.iter("{%s}t" % NS["a"])).strip()
        rpr = r.find("a:rPr", NS)
        if t and rpr is not None and rpr.get("sz"):
            out.append((int(rpr.get("sz")) / 100, len(t)))
    return out


GOV_MARKS = {"•", "·", "▪", "■", "●", "-", "–"}


def _sp_text(sp) -> str:
    return "".join(t.text or "" for t in sp.iter("{%s}t" % NS["a"])).strip()


def governing_lines(root, sw: float, sh: float) -> list:
    """The governing shapes, top first. Either the topmost wide one-paragraph text under the page title
    (8–30 % down, ≥ 60 % of the slide width, ≤ 24 pt), or — 블루 바 판형 (2026-12-11) — the run of
    bullet lines at the top of that band, each a lone marker shape ('•') with its text shape beside it
    (each 49–63 % wide, so the width rule alone found none and CB22 skipped the page). [] on a cover or
    divider."""
    wide, marks, texts = None, [], []
    for sp in root.iter("{%s}sp" % NS["p"]):
        g = _xfrm(sp)
        paras = [p for p in sp.findall("p:txBody/a:p", NS) if "".join(t.text or "" for t in p.iter("{%s}t" % NS["a"])).strip()]
        if g is None or len(paras) != 1 or not _runs_pt(sp) or not 0.08 * sh <= g[1] <= 0.3 * sh:
            continue
        if max(s for s, _ in _runs_pt(sp)) > 24:          # a cover title (36 pt) is not a governing line
            continue
        if _sp_text(sp) in GOV_MARKS:
            marks.append(g)
            continue
        texts.append((g, sp))
        if g[2] >= 0.6 * sw and (wide is None or g[1] < wide[0][1]):
            wide = (g, sp)
    group, last = [], None
    for m in sorted(marks, key=lambda g: g[1]):
        if last is not None and m[1] - last > 0.06 * sh:   # bullets further down belong to the body
            break
        hit = [(g, sp) for g, sp in texts if abs(g[1] - m[1]) <= 0.01 * sh and m[0] < g[0] <= m[0] + m[2] + 0.05 * sw]
        if not hit:
            break
        group.append(min(hit, key=lambda t: t[0][0])[1])
        last = m[1]
    if wide is not None and (not group or wide[0][1] < _xfrm(group[0])[1] - 0.01 * sh):
        return [wide[1]]
    return group


def governing_shape(root, sw: float, sh: float):
    """The first governing shape (see governing_lines), or None."""
    lines = governing_lines(root, sw, sh)
    return lines[0] if lines else None


def _gov_pt(root, sw, sh) -> float | None:
    lines = governing_lines(root, sw, sh)
    return max(s for sp in lines for s, _ in _runs_pt(sp)) if lines else None


def _body_els(root, sw, sh):
    """(element, lines, largest size pt) for body text under the governing line: shapes and table cells."""
    lines = governing_lines(root, sw, sh)
    if not lines:
        return
    gy = max(_xfrm(sp)[1] for sp in lines)
    for sp in root.iter("{%s}sp" % NS["p"]):
        g = _xfrm(sp)
        if any(sp is x for x in lines) or g is None or g[1] <= gy or not _runs_pt(sp):
            continue
        bp = _q(sp, "p:txBody/a:bodyPr")
        ins = sum(int(bp.get(k, 91440)) / PT for k in ("lIns", "rIns")) if bp is not None else 14.4
        n = _block([_para(p, max(1.0, g[2] - ins) * WRAP_SLACK) for p in sp.findall("p:txBody/a:p", NS)])[0]
        yield sp, n, max(s for s, _ in _runs_pt(sp))
    for gf in root.iter("{%s}graphicFrame" % NS["p"]):
        tbl = gf.find(".//a:tbl", NS)
        if tbl is None:
            continue
        cols = [int(c.get("w")) / PT for c in tbl.findall("a:tblGrid/a:gridCol", NS)]
        for tr in tbl.findall("a:tr", NS):
            ci = 0
            for tc in tr.findall("a:tc", NS):
                w = sum(cols[ci:ci + int(tc.get("gridSpan", "1"))])
                ci += 1
                if _runs_pt(tc):
                    yield tc, _cell_lines(tc, w), max(s for s, _ in _runs_pt(tc))


def deck_body_pt(slides, sw: float, sh: float) -> float | None:
    """The deck's body size: the median size of body text by characters, over every slide (a median,
    so a run of grown cards does not move the reference it is measured against)."""
    count: dict[float, int] = {}
    for root in slides:
        for el, _, _ in _body_els(root, sw, sh):
            for s, n in _runs_pt(el):
                if s >= 10:                  # sources and footnotes do not set the body size
                    count[s] = count.get(s, 0) + n
    half, run = sum(count.values()) / 2, 0
    for s in sorted(count, reverse=True):
        run += count[s]
        if run >= half:
            return s
    return None


def size_cap(root, sw: float, sh: float, body: float | None) -> float | None:
    gov = _gov_pt(root, sw, sh)
    caps = [c for c in (gov, body + BODY_GROW_PT if body else None) if c]
    return min(caps) if caps else None


def oversize_check(root, sw: float, sh: float, page: int, body: float | None) -> list[dict]:
    """CB22: multi-line body text larger than the governing line or the deck body size + 2 pt."""
    cap = size_cap(root, sw, sh, body)
    if cap is None:
        return []
    # A governing line sits under the page title. With no text above it the slide is a cover (its small
    # English line was taken for the governing line and the 24 pt cover title reported, 2026-12-13).
    top_y = _xfrm(governing_lines(root, sw, sh)[0])[1] if governing_lines(root, sw, sh) else None
    if top_y is not None and not any(_runs_pt(sp) and (g := _xfrm(sp)) and g[1] < top_y - 2
                                     for sp in root.iter("{%s}sp" % NS["p"])):
        return []
    big = [(n, s) for _, n, s in _body_els(root, sw, sh) if n >= 2 and s > cap + 0.01]
    if not big:
        return []
    top = max(s for _, s in big)
    gov = _gov_pt(root, sw, sh)
    return [{"code": "CB22", "page": page, "fill": None,
             "msg": f"여러 줄 본문 {len(big)}곳이 {top:g}pt — 거버닝 {gov:g}pt·전체 본문 {body:g}pt보다 커짐"
                    f"(상한 {cap:g}pt). 글자를 키우지 말고 줄간격·상자 높이·표로 채우세요"}]


def check(path: Path, pages: str | None = None) -> list[dict]:
    z = zipfile.ZipFile(path)
    pres = etree.fromstring(z.read("ppt/presentation.xml"))
    sz = _q(pres, "p:sldSz")
    sw, sh = int(sz.get("cx")) / PT, int(sz.get("cy")) / PT
    rels = etree.fromstring(z.read("ppt/_rels/presentation.xml.rels"))
    target = {r.get("Id"): r.get("Target") for r in rels}
    order = [target[s.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")]
             for s in pres.findall("p:sldIdLst/p:sldId", NS)]
    keep = _pages(pages, len(order))
    out = []
    names = ["ppt/" + t.lstrip("/").replace("ppt/", "", 1) if not t.startswith("ppt/") else t for t in order]
    roots = [etree.fromstring(z.read(n)) for n in names]
    body = deck_body_pt(roots, sw, sh)
    for i, (name, root) in enumerate(zip(names, roots), 1):
        if i not in keep:
            continue
        out.extend(check_slide(root, sw, sh, i))
        out.extend(heading_in_body(root, sw, sh, i))
        out.extend(overlap_check(root, sw, sh, i))
        out.extend(equation_gaps(root, i))
        out.extend(point_steps(root, i))
        out.extend(table_centring(root, i))
        out.extend(table_layout_check(root, i))
        out.extend(oversize_check(root, sw, sh, i, body))
        out.extend(inset_balance(root, i))
        out.extend(wording(root, i))
        for f in hidden_text(root, z, name):
            f["page"] = i
            out.append(f)
    return out


# 2026-12-07 user: table-row whitespace (CB09) and mixed table alignment (CB11) kept coming back as
# warnings, so they block like CB08/CB12.
LEVEL = {"CB08": "ERROR", "CB09": "ERROR", "CB10": "WARN", "CB11": "ERROR", "CB12": "ERROR", "CB14": "ERROR",
         "CB15": "ERROR",  # 2026-12-07 user: 제목과 본문을 한 도형에 넣어 가운데로 몰림
         "CB16": "ERROR",  # 2026-12-08 user: 내용이 많아지면 표·글이 늘어나 아래 개체와 겹침
         "CB17": "ERROR",  # 2026-12-08 user: 수식이 틀 위에 붙고 아래만 빔
         # 2026-12-10 user: AI가 만든 티 — 0.1pt 단위 글자 크기, 셀 세로 정렬 안 됨, 좌우 여백 다름, 순우리말·비업무 어투
         "CB18": "ERROR", "CB19": "ERROR", "CB20": "ERROR", "W01": "ERROR",
         # 2026-12-10 user: 표 행·열 간격 동일, 짧은 열 가운데·서술 열 왼쪽; 글자 키우기는 거버닝·본문 이하
         "CB21": "ERROR", "CB22": "ERROR"}


def level_of(f: dict) -> str:
    """A finding's level: its own (W01 WARN words) or the code's."""
    return f.get("level") or LEVEL[f["code"]]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="CB08–CB20/W01 text fill, hidden-text, overflow/overlap, equation-gap, 0.5pt/centring/inset and wording check on a finished PPTX")
    ap.add_argument("pptx", type=Path)
    ap.add_argument("--pages", help="e.g. 3,5-9")
    ap.add_argument("--json", type=Path)
    ap.add_argument("--strict", action="store_true", help="exit 1 when an ERROR code is left")
    ap.add_argument("--codes", help="only these codes, e.g. CB14 or CB08,CB14 (check, --fix and --strict)")
    ap.add_argument("--fix", type=Path, metavar="OUT.pptx",
                    help="write a copy with CB08 rows re-typed (size step, line spacing ≤150%%, no new wraps), then re-check it")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except (AttributeError, OSError, ValueError):
            pass
    codes = {c.strip().upper() for c in args.codes.split(",")} if args.codes else None
    if args.fix:
        for line in fix(args.pptx, args.fix, args.pages, codes):
            print(f"[FIX] {line}")
        args.pptx = args.fix
    found = [f for f in check(args.pptx, args.pages) if codes is None or f["code"] in codes]
    for f in found:
        print(f"[{level_of(f)}] {f['code']} p{f['page']}: {f['msg']}")
    counts = {c: sum(f["code"] == c for f in found) for c in LEVEL if codes is None or c in codes}
    print(f"[pptx_fill] {args.pptx.name}: " + " · ".join(f"{c} {n}" for c, n in counts.items()))
    if args.json:
        public = [{k: v for k, v in f.items() if not k.startswith("_")} for f in found]
        args.json.write_text(json.dumps(public, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 1 if args.strict and any(level_of(f) == "ERROR" for f in found) else 0


if __name__ == "__main__":
    sys.exit(main())
