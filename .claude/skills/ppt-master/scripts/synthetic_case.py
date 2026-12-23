#!/usr/bin/env python3
"""
PPT Master - Synthetic Case Guide

Supports the synthetic-case mode (가상 사례 모드): decks written without client
data, where the agent fills in an invented company and figures and marks each of
them in the marker colour. `guide` checks the marks against the deck's
synthetic_register.json and writes the replacement guide workbook, `check`
counts the marked values still left in an edited PPTX, and `finalize` writes a
copy with the marks removed once every value was replaced.

Usage:
    python3 scripts/synthetic_case.py mark <project>
    python3 scripts/synthetic_case.py guide <project>
    python3 scripts/synthetic_case.py apply <pptx> --workbook <guide.xlsx> -o <out.pptx>
    python3 scripts/synthetic_case.py answers <project> [--workbook <edited guide.xlsx>]
    python3 scripts/synthetic_case.py check <pptx> [--project <project>]
    python3 scripts/synthetic_case.py finalize <pptx> -o <out.pptx> [--project <project>]

Examples:
    python3 scripts/synthetic_case.py guide projects/chem_case_20261220
    python3 scripts/synthetic_case.py check projects/chem_case_20261220/exports/deck_ver2.pptx

Dependencies:
    openpyxl (guide, apply, answers), lxml (apply, check, finalize)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

MARKER = "0000FF"  # marker colour of a synthetic value, as in input cells of a financial model
REGISTER = "synthetic_register.json"
GUIDE = "가상값_수정안내표.xlsx"
QUESTION_SHEET = "보완 질문"
REAL_HEADER = "실제 값(여기에 입력)"
OTHER = "기타(직접 입력)"
SVG_NS = "http://www.w3.org/2000/svg"
MAX_QUESTIONS = 3  # asked once, after the first draft; the user asked to keep requests few
KINDS = {"company": "기업명", "figure": "수치", "date": "일정·날짜", "name": "조직·인명", "text": "서술"}
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
SLIDE_RE = re.compile(r"ppt/slides/slide(\d+)\.xml$")


def _squash(text: str) -> str:
    """Return text without whitespace, so line wrapping does not hide a match."""
    return re.sub(r"\s+", "", text or "")


def _is_marker(value: str | None) -> bool:
    return bool(value) and value.strip().lstrip("#").upper() == MARKER


# ---- register ---------------------------------------------------------------

def load_register(project: Path) -> dict:
    """Read and validate <project>/synthetic_register.json."""
    path = project / REGISTER
    if not path.is_file():
        raise SystemExit(f"[synthetic] {path} 이 없습니다. 가상값 목록을 먼저 적어 주세요.")
    data = json.loads(path.read_text(encoding="utf-8"))
    items = data.get("items")
    if not isinstance(items, list) or not items:
        raise SystemExit("[synthetic] register의 items가 비어 있습니다.")
    seen = set()
    for item in items:
        missing = [k for k in ("id", "page", "where", "kind", "value", "replace_with") if not item.get(k)]
        if missing:
            raise SystemExit(f"[synthetic] {item.get('id', '?')}: 빠진 항목 {', '.join(missing)}")
        if item["kind"] not in KINDS:
            raise SystemExit(f"[synthetic] {item['id']}: kind는 {', '.join(KINDS)} 중 하나")
        if item["id"] in seen:
            raise SystemExit(f"[synthetic] id 중복: {item['id']}")
        seen.add(item["id"])
    for item in items:
        for linked in item.get("linked", []):
            if linked not in seen:
                raise SystemExit(f"[synthetic] {item['id']}: linked의 {linked} 가 목록에 없습니다.")
    questions = data.setdefault("questions", [])
    if not isinstance(questions, list) or len(questions) > MAX_QUESTIONS:
        raise SystemExit(f"[synthetic] 보완 질문은 {MAX_QUESTIONS}개까지입니다. 장표를 가장 크게 바꾸는 것만 남기세요.")
    for q in questions:
        missing = [k for k in ("id", "page", "question", "affects", "options") if not q.get(k)]
        if missing:
            raise SystemExit(f"[synthetic] 보완 질문 {q.get('id', '?')}: 빠진 항목 {', '.join(missing)}")
        if not isinstance(q["options"], list) or not 2 <= len(q["options"]) <= 4:
            raise SystemExit(f"[synthetic] 보완 질문 {q['id']}: 선택지(options)는 2~4개로 적습니다('기타'는 자동으로 붙습니다).")
    return data


# ---- SVG side ---------------------------------------------------------------

def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _json_marked(node, out: list[str]) -> None:
    """Collect text of native-table cells or runs whose colour is the marker."""
    if isinstance(node, dict):
        if _is_marker(node.get("color")) and isinstance(node.get("text"), str):
            out.append(node["text"])
        for value in node.values():
            _json_marked(value, out)
    elif isinstance(node, list):
        for value in node:
            _json_marked(value, out)


def svg_texts(path: Path) -> tuple[str, list[str]]:
    """Return (all visible text, marker-coloured text chunks) of one SVG page."""
    root = ET.parse(path).getroot()
    everything, marked = [], []

    def walk(el, inherited: bool) -> None:
        name = _local(el.tag)
        if name == "metadata":
            raw = (el.text or "").strip()
            if raw.startswith(("{", "[")):
                try:
                    payload = json.loads(raw)
                except ValueError:
                    return
                everything.append(raw)
                _json_marked(payload, marked)
            return
        fill = el.get("fill")
        if fill is None and el.get("style"):
            found = re.search(r"(?:^|;)\s*fill\s*:\s*([^;]+)", el.get("style"))
            fill = found.group(1) if found else None
        here = _is_marker(fill) if fill is not None else inherited
        if name in ("text", "tspan"):
            if el.text:
                everything.append(el.text)
                if here:
                    marked.append(el.text)
        for child in el:
            walk(child, here)
            if name in ("text", "tspan") and child.tail:
                everything.append(child.tail)
                if here:
                    marked.append(child.tail)

    walk(root, False)
    return " ".join(everything), marked


def _pages(project: Path) -> list[Path]:
    pages = sorted((project / "svg_output").glob("*.svg"))
    if not pages:
        raise SystemExit(f"[synthetic] {project / 'svg_output'} 에 SVG가 없습니다.")
    return pages


def _slide_no(item: dict, pages: list[Path]) -> int:
    page = item["page"]
    if isinstance(page, int):
        if not 1 <= page <= len(pages):
            raise SystemExit(f"[synthetic] {item['id']}: page {page} 는 범위 밖입니다.")
        return page
    for index, path in enumerate(pages, 1):
        if path.stem == str(page) or path.name == str(page):
            return index
    raise SystemExit(f"[synthetic] {item['id']}: page '{page}' 에 맞는 SVG가 없습니다.")


def _private_patterns() -> list[re.Pattern]:
    """Real client names kept in the untracked local list (see bundle_privacy.py)."""
    try:
        from bundle_privacy import load_private
    except ImportError:
        return []
    out = []
    for row in load_private().get("names", []):
        try:
            out.append(re.compile(row[0]))
        except (re.error, IndexError, TypeError):
            continue
    return out


# A hard figure: an amount, a quantity or a share. In a synthetic deck each one is either invented
# (blue and registered) or real (listed under "real" with its source, or a research_delta quote).
HARD_FIGURE = re.compile(r"\d[\d.,]*(?:%|％|만톤|억원|조원|만원|천원|톤|MW|GWh|MWh|kWh|tCO2eq|tCO2e|tCO2)")


def _real_values(project: Path, register: dict) -> str:
    """Squashed text of every value declared real: register["real"] and the research record's quotes."""
    real = [str(r.get("value", "")) for r in register.get("real", [])]
    delta = project / "analysis" / "research_delta.json"
    if delta.exists():
        try:
            real += [str(a.get("quote", "")) for a in json.loads(delta.read_text(encoding="utf-8")).get("additions", [])]
        except ValueError:
            pass
    return " ".join(_squash(v) for v in real)


def _consistency(register: dict) -> list[str]:
    """One real-world item drawn with two different invented values misleads whoever replaces it."""
    out, seen = [], {}
    ids = {i["id"] for i in register["items"]}
    for item in register["items"]:
        for other in item.get("linked", []):
            if other not in ids:
                out.append(f"{item['id']}: linked '{other}' 가 register에 없습니다.")
        if item["kind"] != "figure":
            continue
        key = _squash(str(item["replace_with"]))
        first = seen.setdefault(key, item)
        if first is not item and _squash(str(first["value"])) != _squash(str(item["value"])):
            out.append(f"{first['id']}('{first['value']}')와 {item['id']}('{item['value']}')는 같은 항목"
                       f"({item['replace_with']})인데 값이 다릅니다 — 하나로 맞추거나 replace_with를 구분하세요.")
    return out


def cmd_guide(args) -> int:
    project = Path(args.project).resolve()
    register = load_register(project)
    pages = _pages(project)
    texts = {i: svg_texts(p) for i, p in enumerate(pages, 1)}
    errors, rows = [], []
    real = _real_values(project, register)
    errors += _consistency(register)
    by_page: dict[int, list[dict]] = {}
    for item in register["items"]:
        number = _slide_no(item, pages)
        item["_slide"] = number
        by_page.setdefault(number, []).append(item)
        marked = _squash(" ".join(texts[number][1]))
        if _squash(str(item["value"])) not in marked:
            errors.append(f"{number}쪽 {item['id']}: '{item['value']}' 가 파란 글씨(#{MARKER})로 표시되지 않았습니다.")
    for number, (everything, marked) in texts.items():
        values = [_squash(str(i["value"])) for i in by_page.get(number, [])]
        for chunk in marked:
            flat = _squash(chunk)
            if flat and not any(v in flat or flat in v for v in values):
                errors.append(f"{number}쪽: 파란 글씨 '{chunk.strip()[:30]}' 가 register에 없습니다.")
        blue = _squash(" ".join(marked))
        for figure in sorted(set(HARD_FIGURE.findall(_squash(everything)))):
            if figure not in blue and figure not in real:
                errors.append(f"{number}쪽: 수치 '{figure}' 가 파란 글씨도 아니고 실제 값으로 적혀 있지도 않습니다 — "
                              "가상값이면 register items에, 실제 값이면 register의 real에 출처와 함께 넣으세요.")
        for pattern in _private_patterns():
            hit = pattern.search(everything)
            if hit:
                errors.append(f"{number}쪽: 실제 고객사 이름으로 등록된 표현이 있습니다('{hit.group(0)}').")
    if not any(i["kind"] == "company" for i in register["items"]):
        errors.append("가상 기업명(kind: company)이 register에 없습니다.")
    id_page = {i["id"]: i["_slide"] for i in register["items"]}
    for item in sorted(register["items"], key=lambda i: (i["_slide"], i["id"])):
        linked = ", ".join(f"{id_page[x]}쪽 {x}" for x in item.get("linked", []))
        rows.append([item["id"], item["_slide"], item["where"], KINDS[item["kind"]], str(item["value"]),
                     item["replace_with"], linked, ""])
    for line in errors:
        print(f"ERROR {line}")
    if errors:
        print(f"[synthetic] 표시와 목록이 맞지 않습니다({len(errors)}건). 고친 뒤 다시 실행하세요.")
        return 1
    questions = [[q["id"], _slide_no(q, pages), q["question"],
                  "\n".join(f"{n}. {text}" for n, text in enumerate([*q["options"], OTHER], 1)), q["affects"], ""]
                 for q in register["questions"]]
    out = project / "exports" / GUIDE
    out.parent.mkdir(parents=True, exist_ok=True)
    _write_guide(out, register, rows, questions)
    print(f"[synthetic] 가상값 {len(rows)}개 · 보완 질문 {len(questions)}개 · 안내표 {out}")
    for q in questions:
        print(f"  질문 {q[0]} ({q[1]}쪽) {q[2]} — " + " / ".join(q[3].split("\n")))
    return 0


def _mark_runs(node, value: str) -> int:
    """Split native-table runs so that `value` sits in its own marker-coloured run."""
    hits = 0
    if isinstance(node, dict):
        runs = node.get("runs")
        if isinstance(runs, list):
            out = []
            for run in runs:
                text = run.get("text") if isinstance(run, dict) else None
                if not isinstance(text, str) or value not in text or _is_marker(run.get("color")):
                    out.append(run)
                    continue
                parts = text.split(value)
                for index, part in enumerate(parts):
                    if part:
                        out.append({**run, "text": part})
                    if index < len(parts) - 1:
                        out.append({**run, "text": value, "color": f"#{MARKER}"})
                        hits += 1
            node["runs"] = out
        for key, child in node.items():
            if key != "runs":
                hits += _mark_runs(child, value)
    elif isinstance(node, list):
        for child in node:
            hits += _mark_runs(child, value)
    return hits


def _mark_text(root, value: str) -> int:
    """Wrap `value` inside SVG text nodes in a marker-coloured tspan."""
    hits = 0
    tspan = f"{{{SVG_NS}}}tspan"
    for el in list(root.iter()):
        if _local(el.tag) not in ("text", "tspan") or _is_marker(el.get("fill")):
            continue
        if el.text and value in el.text:
            before, after = el.text.split(value, 1)
            mark = ET.Element(tspan, {"fill": f"#{MARKER}"})
            mark.text, mark.tail, el.text = value, after, before
            el.insert(0, mark)
            hits += 1
        for child in list(el):
            if child.tail and value in child.tail:
                before, after = child.tail.split(value, 1)
                mark = ET.Element(tspan, {"fill": f"#{MARKER}"})
                mark.text, mark.tail, child.tail = value, after, before
                el.insert(list(el).index(child) + 1, mark)
                hits += 1
    return hits


def cmd_mark(args) -> int:
    """Colour every registered value blue on its page (table cells and plain text)."""
    project = Path(args.project).resolve()
    register = load_register(project)
    pages = _pages(project)
    ET.register_namespace("", SVG_NS)
    ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
    by_page: dict[int, list[dict]] = {}
    for item in register["items"]:
        by_page.setdefault(_slide_no(item, pages), []).append(item)
    missing = 0
    for number, items in sorted(by_page.items()):
        tree = ET.parse(pages[number - 1])
        root = tree.getroot()
        # Longer values first, so a value that contains another is marked whole.
        for item in sorted(items, key=lambda i: -len(str(i["value"]))):
            value, hits = str(item["value"]), 0
            for meta in root.iter(f"{{{SVG_NS}}}metadata"):
                raw = (meta.text or "").strip()
                if raw.startswith(("{", "[")):
                    payload = json.loads(raw)
                    found = _mark_runs(payload, value)
                    if found:
                        meta.text = json.dumps(payload, ensure_ascii=False)
                        hits += found
            hits += _mark_text(root, value)
            if not hits and _squash(value) not in _squash(" ".join(svg_texts(pages[number - 1])[1])):
                missing += 1
                print(f"ERROR {number}쪽 {item['id']}: '{value}' 를 장표 글에서 찾지 못했습니다(줄이 나뉘었거나 표기가 다름).")
        tree.write(pages[number - 1], encoding="utf-8", xml_declaration=False)
    print(f"[synthetic] {len(register['items'])}개 값 표시 · 찾지 못한 값 {missing}개")
    return 1 if missing else 0


def cmd_apply(args) -> int:
    """Put the real values typed into the guide workbook into a copy of the PPTX."""
    from lxml import etree
    from openpyxl import load_workbook

    pptx, out, book = Path(args.pptx), Path(args.output), Path(args.workbook)
    if out.exists():
        raise SystemExit(f"[synthetic] {out} 이 이미 있습니다. 새 이름으로 저장하세요.")
    project = _project_of(pptx, args.project)
    colour = "000000"
    if project is not None:
        colour = str(load_register(project).get("base_color", colour)).lstrip("#").upper() or colour
    ws = load_workbook(book, read_only=True, data_only=True)["수정 안내"]
    wanted: dict[int, list[tuple[str, str, str]]] = {}
    given, waiting = set(), []
    table = [r for r in ws.iter_rows(min_row=8, min_col=4, max_col=11, values_only=True) if r[0]]
    for ident, page, _where, _kind, value, _hint, linked, real in table:
        if real is None or not str(real).strip():
            waiting.append((ident, linked))
            continue
        given.add(ident)
        wanted.setdefault(int(page), []).append((str(ident), str(value), str(real).strip()))
    order = _slide_order(pptx)
    done, failed = [], []
    ns = {"a": A_NS}
    with zipfile.ZipFile(pptx) as src, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            data = src.read(info.filename)
            match = SLIDE_RE.search(info.filename)
            todo = wanted.get(order.get(int(match.group(1)), int(match.group(1))), []) if match else []
            if todo:
                root = etree.fromstring(data)
                for ident, value, real in sorted(todo, key=lambda t: -len(t[1])):
                    hit = False
                    for para in root.iterfind(".//a:p", ns):
                        runs = [r for r in para.iterfind("a:r", ns)
                                if r.find("a:rPr/a:solidFill/a:srgbClr", ns) is not None
                                and _is_marker(r.find("a:rPr/a:solidFill/a:srgbClr", ns).get("val"))]
                        joined = "".join("".join(r.itertext()) for r in runs)
                        if not runs or _squash(value) not in _squash(joined):
                            continue
                        # Take the colour of the neighbouring text, so the value blends into its line.
                        plain = [c.get("val") for c in para.iterfind("a:r/a:rPr/a:solidFill/a:srgbClr", ns)
                                 if not _is_marker(c.get("val"))]
                        tone = plain[0] if plain else colour
                        for run in runs:
                            node = run.find("a:t", ns)
                            text = node.text or ""
                            if value in text:  # the value sits in one run
                                node.text = text.replace(value, real)
                                if not node.text.replace(real, "").strip():
                                    run.find("a:rPr/a:solidFill/a:srgbClr", ns).set("val", tone)
                                hit = True
                        if not hit:  # the value is spread over neighbouring blue runs
                            runs[0].find("a:t", ns).text = joined.replace(value, real) if value in joined else real
                            runs[0].find("a:rPr/a:solidFill/a:srgbClr", ns).set("val", tone)
                            for extra in runs[1:]:
                                extra.find("a:t", ns).text = ""
                            hit = True
                    (done if hit else failed).append(ident)
                data = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
            dst.writestr(info, data)
    for ident in failed:
        print(f"  못 넣음 {ident}: 장표에서 파란 글씨로 된 가상값을 찾지 못했습니다(직접 고쳐 주세요).")
    for ident, linked in waiting:
        partners = [x.strip().split(" ")[-1] for x in str(linked or "").split(",") if x.strip()]
        if any(x in given for x in partners):
            print(f"  확인 {ident}: 같이 바꿀 값({linked})은 입력됐는데 이 값은 비어 있습니다. 합계·비율을 확인하세요.")
    print(f"[synthetic] 실제 값 {len(done)}개 반영 · 못 넣음 {len(failed)}개 · 아직 비어 있는 값 {len(waiting)}개 → {out}")
    return 1 if failed else 0


def cmd_answers(args) -> int:
    """Print the answers the user typed into the question sheet, as JSON."""
    from openpyxl import load_workbook

    project = Path(args.project).resolve()
    path = Path(args.workbook).resolve() if args.workbook else project / "exports" / GUIDE
    wb = load_workbook(path, read_only=True, data_only=True)
    if QUESTION_SHEET not in wb.sheetnames:
        print(f"[synthetic] {path.name} 에 '{QUESTION_SHEET}' 시트가 없습니다.")
        return 1
    answered, total = [], 0
    for row in wb[QUESTION_SHEET].iter_rows(min_row=8, min_col=4, max_col=9, values_only=True):
        if not row[0]:
            continue
        total += 1
        if row[5] and str(row[5]).strip():
            answered.append({"id": row[0], "page": row[1], "question": row[2], "answer": str(row[5]).strip()})
    print(json.dumps({"answered": answered, "unanswered": total - len(answered)}, ensure_ascii=False, indent=2))
    return 0


def _write_guide(out: Path, register: dict, rows: list[list], questions: list[list]) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    base = Font(name="맑은 고딕", size=10)
    bold = Font(name="맑은 고딕", size=10, bold=True)
    hair = Side("hair", color="7F7F7F")
    thick, double = Side("medium", color="000000"), Side("double", color="000000")

    def sheet(ws, title, notes, headers, widths, body, left_cols):
        ws.sheet_view.showGridLines = False
        for col, width in zip("ABC", (2, 2, 2)):
            ws.column_dimensions[col].width = width
        for j, width in enumerate(widths):
            ws.column_dimensions[get_column_letter(4 + j)].width = width
        ws["B2"], ws["B2"].font = title, bold
        for offset, text in enumerate(notes):
            ws.cell(3 + offset, 3, text).font = base
        head, first_col = 7, 4
        last_row, last_col = head + len(body), first_col + len(headers) - 1
        for j, text in enumerate(headers):
            cell = ws.cell(head, first_col + j, text)
            cell.font, cell.fill = bold, PatternFill("solid", fgColor="D9D9D9")
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for i, row in enumerate(body, 1):
            for j, value in enumerate(row):
                cell = ws.cell(head + i, first_col + j, value)
                cell.font = base
                cell.alignment = Alignment(horizontal="left" if j in left_cols else "center",
                                           vertical="center", wrap_text=True)
        for r in range(head, last_row + 1):
            for c in range(first_col, last_col + 1):
                ws.cell(r, c).border = Border(
                    left=thick if c == first_col else None, right=thick if c == last_col else None,
                    top=thick if r == head else None,
                    bottom=thick if r == last_row else (double if r == head else hair))

    ws = wb.active
    ws.title = "수정 안내"
    sheet(ws, "◎ 가상값 수정 안내", [
        f"가상 기업: {register.get('company', '')} · 산업: {register.get('industry', '')}",
        "장표의 파란 글씨가 모두 가상값입니다. 맨 오른쪽 칸에 실제 값을 적으면 apply 명령이 장표에 한 번에 넣습니다.",
        "'같이 바꿀 곳'이 있는 값은 합계·비율이 맞도록 함께 고칩니다. 규제·제도·공개 통계는 실제 값이라 목록에 없습니다.",
    ], ["번호", "쪽", "위치", "종류", "지금 들어 있는 가상값", "넣어야 할 실제 내용", "같이 바꿀 곳", REAL_HEADER],
        (8, 6, 22, 10, 26, 40, 18, 30), rows, (2, 4, 5, 6, 7))
    if questions:
        sheet(wb.create_sheet(QUESTION_SHEET), "◎ 보완 질문", [
            "초안을 더 맞게 고치려고 드리는 질문입니다. '답' 칸에서 선택지를 고르거나 직접 적어 주세요.",
            "흐름과 판단에 관한 내용만 묻습니다. 고객사 이름이나 내부 수치는 적지 않아도 됩니다.",
            "답이 없는 질문은 지금의 가정 그대로 둡니다.",
        ], ["번호", "쪽", "질문", "선택지", "답하면 바뀌는 곳", "답"], (8, 6, 44, 36, 30, 36), questions, (2, 3, 4, 5))
        from openpyxl.worksheet.datavalidation import DataValidation
        qs = wb[QUESTION_SHEET]
        for i, q in enumerate(register["questions"], 1):
            choices = ",".join(str(o).replace(",", "·") for o in [*q["options"], OTHER])
            if len(choices) <= 250:  # Excel's limit for an inline list
                pick = DataValidation(type="list", formula1=f'"{choices}"', allow_blank=True, showErrorMessage=False)
                qs.add_data_validation(pick)
                pick.add(qs.cell(7 + i, 9))
    try:  # the user's hub helper, when this PC has it
        sys.path.insert(0, r"B:\CODEX\_HUB")
        from xlsx_align import save_aligned
        save_aligned(wb, out)
    except ImportError:
        wb.save(out)


# ---- PPTX side --------------------------------------------------------------

def _marked_runs(xml: bytes):
    """Yield (run element, text) for runs in the marker colour."""
    from lxml import etree
    root = etree.fromstring(xml)
    ns = {"a": A_NS}
    runs = []
    for run in root.iterfind(".//a:r", ns):
        clr = run.find("a:rPr/a:solidFill/a:srgbClr", ns)
        if clr is not None and _is_marker(clr.get("val")):
            runs.append((run, "".join(run.itertext()), clr))
    return root, runs


def _scan_pptx(pptx: Path) -> dict[int, list[str]]:
    found: dict[int, list[str]] = {}
    with zipfile.ZipFile(pptx) as zf:
        for name in zf.namelist():
            match = SLIDE_RE.search(name)
            if not match:
                continue
            _, runs = _marked_runs(zf.read(name))
            if runs:
                found[int(match.group(1))] = [text for _, text, _ in runs]
    return found


def _slide_order(pptx: Path) -> dict[int, int]:
    """Map slide part number to its position in the deck."""
    with zipfile.ZipFile(pptx) as zf:
        rels = ET.fromstring(zf.read("ppt/_rels/presentation.xml.rels"))
        pres = ET.fromstring(zf.read("ppt/presentation.xml"))
    target = {r.get("Id"): r.get("Target") for r in rels}
    rid = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
    order = {}
    for position, node in enumerate((n for n in pres.iter() if _local(n.tag) == "sldId"), 1):
        match = re.search(r"slide(\d+)\.xml$", target.get(node.get(rid), ""))
        if match:
            order[int(match.group(1))] = position
    return order


def _project_of(pptx: Path, given: str | None) -> Path | None:
    if given:
        return Path(given).resolve()
    for parent in pptx.resolve().parents:
        if (parent / REGISTER).is_file():
            return parent
    return None


def _report(pptx: Path, project: Path | None) -> tuple[int, int]:
    """Print what is left; return (marked runs left, register values unchanged)."""
    order = _slide_order(pptx)
    found = {order.get(part, part): texts for part, texts in _scan_pptx(pptx).items()}
    left = sum(len(v) for v in found.values())
    unchanged = 0
    if project is not None:
        register = load_register(project)
        pages = _pages(project) if (project / "svg_output").is_dir() else []
        for item in register["items"]:
            number = _slide_no(item, pages) if pages else item["page"]
            if _squash(str(item["value"])) in _squash(" ".join(found.get(number, []))):
                unchanged += 1
                print(f"  그대로 {number}쪽 {item['id']} · {item['where']}: '{item['value']}' → {item['replace_with']}")
    for number in sorted(found):
        print(f"  {number}쪽 파란 글씨 {len(found[number])}개: " + " / ".join(t.strip()[:20] for t in found[number][:6]))
    return left, unchanged


def cmd_check(args) -> int:
    pptx = Path(args.pptx)
    left, unchanged = _report(pptx, _project_of(pptx, args.project))
    if left == 0:
        print("[synthetic] 남은 가상값 표시 0개. finalize 없이 그대로 써도 됩니다.")
        return 0
    print(f"[synthetic] 파란 글씨 {left}개 남음 · 그중 가상값 그대로 {unchanged}개. "
          "모두 바꿨으면 finalize로 표시를 지웁니다.")
    return 1


def cmd_finalize(args) -> int:
    from lxml import etree
    pptx, out = Path(args.pptx), Path(args.output)
    if out.exists():
        raise SystemExit(f"[synthetic] {out} 이 이미 있습니다. 새 이름으로 저장하세요.")
    project = _project_of(pptx, args.project)
    left, unchanged = _report(pptx, project)
    if unchanged and not args.keep_synthetic:
        print(f"[synthetic] 가상값 {unchanged}개가 그대로입니다. 바꾼 뒤 다시 실행하세요"
              "(가상 사례로 그대로 쓸 때만 --keep-synthetic).")
        return 1
    colour = (args.color or "").lstrip("#").upper()
    if not colour and project is not None:
        colour = str(load_register(project).get("base_color", "")).lstrip("#").upper()
    colour = colour or "000000"
    if not re.fullmatch(r"[0-9A-F]{6}", colour):
        raise SystemExit(f"[synthetic] 색 값이 올바르지 않습니다: {colour}")
    with zipfile.ZipFile(pptx) as src, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            data = src.read(info.filename)
            if SLIDE_RE.search(info.filename):
                root, runs = _marked_runs(data)
                if runs:
                    for _, _, clr in runs:
                        clr.set("val", colour)
                    data = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
            dst.writestr(info, data)
    print(f"[synthetic] 표시 {left}개를 #{colour} 로 바꿔 저장: {out}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Synthetic-case mode: guide workbook, remaining-mark check, finalize.")
    sub = parser.add_subparsers(dest="command", required=True)
    guide = sub.add_parser("guide", help="check marks against the register and write the guide workbook")
    guide.add_argument("project")
    guide.set_defaults(func=cmd_guide)
    mark = sub.add_parser("mark", help="colour every registered value blue on its SVG page")
    mark.add_argument("project")
    mark.set_defaults(func=cmd_mark)
    apply = sub.add_parser("apply", help="put real values from the guide workbook into a PPTX copy")
    apply.add_argument("pptx")
    apply.add_argument("--workbook", required=True, help="guide workbook with the real-value column filled")
    apply.add_argument("-o", "--output", required=True)
    apply.add_argument("--project")
    apply.set_defaults(func=cmd_apply)
    answers = sub.add_parser("answers", help="read the answers typed into the question sheet")
    answers.add_argument("project")
    answers.add_argument("--workbook", help="edited guide workbook (default: <project>/exports copy)")
    answers.set_defaults(func=cmd_answers)
    check = sub.add_parser("check", help="count marked values left in an edited PPTX")
    check.add_argument("pptx")
    check.add_argument("--project")
    check.set_defaults(func=cmd_check)
    final = sub.add_parser("finalize", help="write a copy with the marker colour removed")
    final.add_argument("pptx")
    final.add_argument("-o", "--output", required=True)
    final.add_argument("--project")
    final.add_argument("--color", help="text colour to restore (default: register base_color, then 000000)")
    final.add_argument("--keep-synthetic", action="store_true", help="allow unchanged synthetic values")
    final.set_defaults(func=cmd_finalize)
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
