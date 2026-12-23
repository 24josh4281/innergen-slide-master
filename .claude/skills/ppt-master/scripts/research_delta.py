#!/usr/bin/env python3
"""
PPT Master - Research Delta

Makes the "추가 조사 모드" (work_mode additional_research) leave a visible result.
The mode used to be a stored choice with no check, so a deck made in it could
look the same as one made without it. This tool records what the research
added, refuses a deck where the additions are missing, unsourced or not on the
page, and writes a before/after page the user can open.

    start   snapshot the deck before research and list what each page lacks
            (thin boxes, a governing with no evidence, a page with no figure)
    check   verify analysis/research_delta.json against the deck (exit 1 on ERROR)
    report  write analysis/research_compare.html: before/after pages side by
            side with every addition, its source, link and date

Usage:
    python3 scripts/research_delta.py start <project>
    python3 scripts/research_delta.py check <project>
    python3 scripts/research_delta.py report <project>

Examples:
    python3 scripts/research_delta.py start projects/my_deck
    python3 scripts/research_delta.py check projects/my_deck
    python3 scripts/research_delta.py report projects/my_deck

Dependencies:
    None beyond content_diagrams.py and governing_judge.py of this repository
"""
from __future__ import annotations

import argparse
import base64
import html
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

import content_diagrams as cd  # noqa: E402
import governing_judge  # noqa: E402

BEFORE = "analysis/research_before.json"
NEEDS = "analysis/research_needs.json"
DELTA = "analysis/research_delta.json"
COMPARE = "analysis/research_compare.html"
MIN_ADDITIONS = 3      # a research pass that adds fewer sourced facts than this changed nothing
MIN_SOURCES = 2        # distinct source sites
PAGES_PER_ADDITION = 3  # at least one addition per this many body pages
STALE_YEARS = 2
DATE = re.compile(r"^(20\d\d)(?:-(\d\d))?(?:-(\d\d))?$")
BLOCKING = ("내용 부족", "넘침", "잘림")


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text)


def _svg_text(path: Path) -> list[str]:
    root = ET.parse(str(path)).getroot()
    lines = []
    for el in root.iter():
        if el.tag.endswith("}text") or el.tag == "text":
            line = "".join(el.itertext()).strip()
            if line:
                lines.append(line)
    return lines


def pages_now(project: Path) -> list[dict[str, Any]]:
    """Pages of the deck as text: from deck.json when the deck is built by diagram_deck.py,
    otherwise from svg_output/. Page numbers are the ones printed on the slides (cover = 1)."""
    deck_file = project / "deck.json"
    if deck_file.exists():
        deck = json.loads(deck_file.read_text(encoding="utf-8"))
        return [{"page": n, "title": p.get("title", ""), "governing": p.get("governing", ""),
                 "text": " ".join([p.get("title", ""), p.get("governing", ""), governing_judge.body_text(p)]),
                 "source": p.get("source", ""), "data": p}
                for n, p in enumerate(deck["pages"], 2)]
    out = []
    for n, svg in enumerate(sorted((project / "svg_output").glob("*.svg")), 1):
        lines = _svg_text(svg)
        out.append({"page": n, "title": lines[0] if lines else svg.stem, "governing": lines[1] if len(lines) > 1 else "",
                    "text": " ".join(lines), "source": " ".join(t for t in lines if "출처" in t), "data": None})
    return out


def work_mode(project: Path) -> str:
    """The work mode the user confirmed: deck.json, then the Confirm UI result."""
    for name, key in (("deck.json", "work_mode"), ("confirm_ui/result.json", "work_mode")):
        path = project / name
        if path.exists():
            try:
                value = json.loads(path.read_text(encoding="utf-8")).get(key)
            except ValueError:
                value = None
            if value:
                return str(value)
    return "standard"


def needs(project: Path) -> list[dict[str, Any]]:
    """What each page lacks that research can supply."""
    family = "innergen_basic"
    deck_file = project / "deck.json"
    if deck_file.exists():
        family = json.loads(deck_file.read_text(encoding="utf-8")).get("family", family)
    out = []
    for page in pages_now(project):
        lacks = []
        body = page["text"]
        for finding in governing_judge.judge(page["governing"], page["title"], body):
            if finding["code"] in ("G13", "G09"):
                lacks.append("거버닝에 넣을 근거(수치·기준·시점)")
                break
        if not governing_judge.EVIDENCE.search(body):
            lacks.append("이 쪽에 수치가 하나도 없음 — 규모·비율·기한을 보여 줄 공개 통계나 제도 기준")
        data = page["data"]
        if data and data.get("form") in cd.FORMS:
            try:
                warnings = cd.build_one({k: v for k, v in data.items() if k != "form"} | {"page": page["page"]},
                                              data["form"], family, None, "flat", near=None)[1]
            except Exception:  # a page that cannot be drawn is reported by the build, not here
                warnings = []
            lacks += [w.split(": ", 1)[-1] for w in warnings if "내용 부족" in w]
        if not page["source"] or re.fullmatch(r"\s*(출처\s*[:：]\s*)?(가상 사례|내부 자료|자체 작성)[^,;]*", page["source"]):
            lacks.append("출처 줄에 공개 출처가 없음")
        if lacks:
            out.append({"page": page["page"], "title": page["title"], "lacks": lacks})
    return out


def start(project: Path) -> int:
    (project / "analysis").mkdir(exist_ok=True)
    before = project / BEFORE
    if before.exists():
        print(f"[research_delta] 조사 전 기록이 이미 있습니다: {before} (다시 잡으려면 이 파일을 옮긴 뒤 실행)")
    else:
        snapshot = [{k: v for k, v in p.items()} for p in pages_now(project)]
        before.write_text(json.dumps(snapshot, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"[research_delta] 조사 전 상태 {len(snapshot)}쪽 기록 → {before}")
    todo = needs(project)
    (project / NEEDS).write_text(json.dumps(todo, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[research_delta] 조사로 채울 것 {len(todo)}쪽 → {project / NEEDS}")
    for row in todo:
        print(f"  P{row['page']:02d} {row['title']}")
        for line in row["lacks"]:
            print(f"      - {line}")
    print(f"[research_delta] 조사한 내용은 {DELTA}에 쪽·문장·인용 값·출처·주소·발행일로 적고 check를 실행")
    return 0


def _load_delta(project: Path) -> dict[str, Any]:
    path = project / DELTA
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _before_by_title(project: Path) -> dict[str, str]:
    path = project / BEFORE
    if not path.exists():
        return {}
    return {p["title"]: p["text"] + " " + p.get("source", "") for p in json.loads(path.read_text(encoding="utf-8"))}


def check(project: Path, today: str = "") -> list[dict[str, str]]:
    """Findings on the research record. An ERROR means the deck is not a research-mode deck yet."""
    findings: list[dict[str, str]] = []

    def add(level: str, code: str, message: str) -> None:
        findings.append({"level": level, "code": code, "message": message})

    delta = _load_delta(project)
    additions = delta.get("additions") or []
    if not additions:
        add("ERROR", "R01", f"조사 기록이 없습니다 — {DELTA}에 추가한 사실을 적어야 합니다 (start가 조사할 것을 알려 줍니다)")
        return findings
    pages = {p["page"]: p for p in pages_now(project)}
    before = _before_by_title(project)
    if not before:
        add("WARN", "R08", f"조사 전 기록({BEFORE})이 없어 새로 들어간 내용인지 확인하지 못했습니다 — 조사 전에 start를 먼저 실행")
    year_now = int((today or delta.get("searched_on") or "")[:4] or 0)
    sites, good = set(), 0
    for i, a in enumerate(additions, 1):
        where = f"추가 {i} (P{a.get('page', '?')})"
        url = str(a.get("url", ""))
        host = urlparse(url).netloc
        missing = [name for name, ok in (("출처 이름", a.get("source")), ("주소", host and url.startswith(("http://", "https://"))),
                                         ("발행일", DATE.match(str(a.get("published", ""))))) if not ok]
        if missing:
            add("ERROR", "R02", f"{where}: {' · '.join(missing)}가 없습니다 — 출처를 확인할 수 없는 내용은 조사 결과로 세지 않습니다")
            continue
        page = pages.get(a.get("page"))
        quote = str(a.get("quote") or a.get("text") or "")
        if page is None:
            add("ERROR", "R03", f"{where}: 그 쪽이 덱에 없습니다")
            continue
        if not quote or _squash(quote) not in _squash(page["text"]):
            add("ERROR", "R03", f"{where}: 조사한 값 “{quote}”이 그 쪽 본문·거버닝에 없습니다 — 기록만 하고 장표에는 반영하지 않은 상태")
            continue
        if _squash(quote) in _squash(before.get(page["title"], "")):
            add("ERROR", "R05", f"{where}: “{quote}”은 조사 전에도 그 쪽에 있던 내용입니다 — 새로 추가한 것이 아님")
            continue
        name = str(a["source"])
        if not any(_squash(part) in _squash(page["source"]) for part in re.split(r"[,(（]", name) if len(_squash(part)) >= 3):
            add("ERROR", "R04", f"{where}: 그 쪽 출처 줄에 “{name}”이 없습니다")
            continue
        published = int(str(a["published"])[:4])
        if year_now and year_now - published > STALE_YEARS:
            add("WARN", "R07", f"{where}: 발행 {published}년 자료 — 더 새 자료가 있는지 확인")
        sites.add(host.removeprefix("www."))
        good += 1
    body_pages = max(1, len(pages))
    floor = max(MIN_ADDITIONS, math.ceil(body_pages / PAGES_PER_ADDITION))
    if good < floor:
        add("ERROR", "R06", f"출처가 확인되고 장표에 반영된 추가가 {good}건입니다 — 본문 {body_pages}쪽이면 {floor}건 이상이어야 조사한 덱으로 봅니다")
    if good and len(sites) < MIN_SOURCES:
        add("ERROR", "R06", f"출처가 한 곳({', '.join(sorted(sites))})뿐입니다 — 서로 다른 출처 {MIN_SOURCES}곳 이상")
    if not str(delta.get("scope", "")).strip() or not str(delta.get("limits", "")).strip():
        add("WARN", "R09", "조사 범위(scope)와 한계(limits)를 적어 두면 비교 화면에 함께 나옵니다")
    return findings


def print_findings(findings: list[dict[str, str]]) -> int:
    errors = sum(f["level"] == "ERROR" for f in findings)
    for f in findings:
        print(f"  {f['level']} {f['code']} {f['message']}")
    print(f"[research_delta] ERROR {errors} · WARN {len(findings) - errors}"
          + (" — 조사 결과가 장표에 반영됐습니다" if not errors else " — 고친 뒤 다시 실행"))
    return errors


def _inline_images(svg: str, project: Path) -> str:
    def swap(match: re.Match) -> str:
        path = (project / "svg_output" / match.group(1)).resolve()
        if not path.exists():
            return 'href=""'
        return f'href="data:image/png;base64,{base64.b64encode(path.read_bytes()).decode()}"'
    return re.sub(r'href="(\.\./images/[^"]+)"', swap, svg)


def _draw(data: dict[str, Any] | None, page: int, family: str, project: Path) -> str:
    if not data or data.get("form") not in cd.FORMS:
        return ""
    try:
        svg = cd.build_one({k: v for k, v in data.items() if k != "form"} | {"page": page},
                           data["form"], family, None, "flat", near=project / "svg_output")[0]
    except Exception:  # an undrawable "before" page still gets its text diff
        return ""
    return _inline_images(svg, project)


def _strings(data: dict[str, Any] | None, text: str) -> list[str]:
    if not data:
        return [text]
    out = [data.get("governing", "")]
    for item in data.get("items", []):
        out.append(str(item.get("label", "")))
        desc = item.get("desc", [])
        out += [desc] if isinstance(desc, str) else [str(d) for d in desc]
        out += [str(item[k]) for k in ("a", "b") if item.get(k)]
    return [s for s in out if s]


def report(project: Path) -> Path:
    """Before/after page with every addition and its source."""
    delta = _load_delta(project)
    additions = delta.get("additions") or []
    before_file = project / BEFORE
    before = {p["title"]: p for p in json.loads(before_file.read_text(encoding="utf-8"))} if before_file.exists() else {}
    family = "innergen_basic"
    if (project / "deck.json").exists():
        family = json.loads((project / "deck.json").read_text(encoding="utf-8")).get("family", family)
    esc = html.escape
    blocks, changed, added_lines = [], 0, 0
    for page in pages_now(project):
        old = before.get(page["title"])
        mine = [a for a in additions if a.get("page") == page["page"]]
        new_strings = _strings(page["data"], page["text"])
        old_strings = set(_strings(old["data"], old["text"])) if old else set()
        fresh = [s for s in new_strings if s not in old_strings] if old else []
        if not mine and not fresh:
            continue
        changed += 1
        added_lines += len(fresh)
        left = _draw(old["data"], page["page"], family, project) if old else ""
        right = _draw(page["data"], page["page"], family, project)
        rows = "".join(
            f"<tr><td>{esc(str(a.get('text', '')))}</td><td>{esc(str(a.get('quote', '')))}</td>"
            f"<td><a href=\"{esc(str(a.get('url', '')))}\" target=\"_blank\" rel=\"noopener\">{esc(str(a.get('source', '')))}</a></td>"
            f"<td>{esc(str(a.get('published', '')))}</td></tr>" for a in mine)
        blocks.append(
            f"<section><h2>P{page['page']:02d} · {esc(page['title'])}</h2>"
            + (f"<p class=\"gov\"><b>조사 전 거버닝</b> {esc(old['governing'])}<br><b>조사 후 거버닝</b> {esc(page['governing'])}</p>"
               if old and old["governing"] != page["governing"] else "")
            + "<div class=\"pair\">"
            + f"<figure><figcaption>조사 전</figcaption>{left or '<p class=\"none\">조사 전 그림 없음</p>'}</figure>"
            + f"<figure><figcaption>조사 후</figcaption>{right or '<p class=\"none\">그림은 svg_output에서 확인</p>'}</figure></div>"
            + ("<h3>새로 들어간 문장</h3><ul>" + "".join(f"<li>{esc(s)}</li>" for s in fresh) + "</ul>" if fresh else "")
            + ("<h3>조사로 추가한 사실과 출처</h3><table><tr><th>내용</th><th>장표에 쓴 값</th><th>출처</th><th>발행일</th></tr>"
               + rows + "</table>" if rows else "")
            + "</section>")
    sites = sorted({urlparse(str(a.get("url", ""))).netloc.removeprefix("www.") for a in additions if a.get("url")})
    head = (f"<h1>추가 조사로 달라진 내용</h1><p class=\"sum\">바뀐 쪽 <b>{changed}</b> · 조사로 추가한 사실 <b>{len(additions)}</b>건 · "
            f"출처 <b>{len(sites)}</b>곳 · 새 문장 <b>{added_lines}</b>줄</p>"
            f"<p>조사 범위: {esc(str(delta.get('scope', '적지 않음')))}<br>조사일: {esc(str(delta.get('searched_on', '적지 않음')))}"
            f"<br>한계: {esc(str(delta.get('limits', '적지 않음')))}<br>출처: {esc(' · '.join(sites))}</p>")
    style = ("body{font-family:'Malgun Gothic',sans-serif;margin:24px auto;max-width:1500px;padding:0 20px;color:#1b2433}"
             "h1{font-size:22px}h2{font-size:17px;margin:28px 0 8px;border-top:2px solid #1b2433;padding-top:12px}"
             "h3{font-size:14px;margin:14px 0 6px}.sum{font-size:15px}.pair{display:grid;grid-template-columns:1fr 1fr;gap:14px}"
             "figure{margin:0;border:1px solid #c9d0dc}figcaption{background:#f2f2f2;padding:5px 10px;font-size:13px;font-weight:700}"
             "figure svg{width:100%;height:auto;display:block}.none{padding:30px;color:#667}"
             "table{border-collapse:collapse;width:100%;font-size:13px}th,td{border:1px solid #c9d0dc;padding:6px 8px;text-align:left;vertical-align:top}"
             "th{background:#f2f2f2}li{font-size:13px;line-height:1.6}.gov{font-size:13px;background:#f6f8fb;padding:8px 10px}")
    out = project / COMPARE
    out.write_text(f"<!DOCTYPE html><html lang=\"ko\"><head><meta charset=\"utf-8\"><title>추가 조사 전후 비교</title>"
                   f"<style>{style}</style></head><body>{head}{''.join(blocks)}</body></html>", encoding="utf-8")
    print(f"[research_delta] 바뀐 쪽 {changed} · 추가 {len(additions)}건 · 새 문장 {added_lines}줄 → {out}")
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Record, check and show what the additional research mode added.")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("start", "check", "report"):
        sub.add_parser(name).add_argument("project", type=Path)
    args = parser.parse_args()
    if args.command == "start":
        return start(args.project)
    if args.command == "check":
        return 1 if print_findings(check(args.project)) else 0
    report(args.project)
    return 0


if __name__ == "__main__":
    sys.exit(main())
