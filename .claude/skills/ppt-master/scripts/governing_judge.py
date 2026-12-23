#!/usr/bin/env python3
"""
PPT Master - Governing Judge

Judges governing messages as plain text, before a page is drawn. The QA gate
(innergen_qaqc.py) reads the same rules from docs/styles/innergen/qaqc-v21.json,
but only after the deck exists, and a single weak governing passes there as a
WARN. This tool is used at the source (deck.json, the Confirm UI outline, or the
chat edition's outline.md table): a
label, a line that narrates the page, or a judgement with no evidence stops the
build, and the message lists the figures already on that page that can serve as
evidence.

Usage:
    python3 scripts/governing_judge.py check <project | deck.json | outline.md> [--json <out.json>]

Examples:
    python3 scripts/governing_judge.py check projects/my_deck
    python3 scripts/governing_judge.py check projects/my_deck/deck.json --json analysis/governing.json
    python3 scripts/governing_judge.py check /tmp/my_deck/outline.md

Dependencies:
    None beyond innergen_qaqc.py of this repository
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

from innergen_qaqc import RULES_PATH, _similar, detect_register, governing_sentences  # noqa: E402

# A figure with its unit, or a year: what a governing message can quote as evidence.
EVIDENCE = re.compile(
    r"(?:20\d\d년(?:\s?\d{1,2}월)?|\d[\d.,]*\s?(?:%|％|만\s?톤|억\s?원|조\s?원|만\s?원|톤|원|개월|년|분기|배|건|개|곳|명|일|주|시간|"
    r"MW|GWh|kWh|tCO2e?|단계))")


def load_rules() -> dict[str, Any]:
    return json.loads(RULES_PATH.read_text(encoding="utf-8"))["governing"]


def body_text(page: dict[str, Any]) -> str:
    """Every string of a deck.json page's items, joined: where evidence can come from."""
    out: list[str] = []

    def walk(value: Any) -> None:
        if isinstance(value, str):
            out.append(value)
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            out.append(f"{value:g}")
        elif isinstance(value, list):
            for v in value:
                walk(v)
        elif isinstance(value, dict):
            for k, v in value.items():
                if k not in ("x", "y"):
                    walk(v)

    walk(page.get("items", []))
    return " ".join(out)


def candidates(text: str, body: str, limit: int = 4) -> list[str]:
    """Figures on the page that the governing does not quote yet, in reading order."""
    found: list[str] = []
    for m in EVIDENCE.finditer(body):
        token = re.sub(r"\s+", " ", m.group(0)).strip()
        if token not in found and token.replace(" ", "") not in text.replace(" ", ""):
            found.append(token)
    return found[:limit]


def judge(text: str, title: str = "", body: str = "", rules: dict[str, Any] | None = None) -> list[dict[str, str]]:
    """Findings for one governing message: [{"code", "level", "message"}], ERROR first.

    Stricter than the page-level gate on three codes (G09 simple, G13 no evidence, both WARN
    there): a deck is cheaper to fix before it is drawn, and the user has reported weak
    governing messages repeatedly after decks that passed the gate.
    """
    gr = rules or load_rules()
    text = " ".join((text or "").split())
    out: list[dict[str, str]] = []

    def add(level: str, code: str, message: str) -> None:
        out.append({"code": code, "level": level, "message": message})

    if not text:
        add("ERROR", "G01", "거버닝 문장이 없습니다")
        return out
    cnt = len(text.replace(" ", ""))
    has_number = bool(re.search(gr["number_pattern"], text))
    core, simple, meta, depth = gr.get("core", {}), gr.get("simple", {}), gr.get("meta", {}), gr.get("depth", {})
    cand = candidates(text, body)
    hint = f" 이 쪽에 있는 수치: {' · '.join(cand)}" if cand else " 이 쪽 본문에 수치가 없으니 기준·기한이나 이유(…에 따라)를 쓰세요"

    if title and _similar(text, title) >= gr["duplicate_similarity"]:
        add("ERROR", "G02", "거버닝이 제목을 그대로 반복합니다 — 제목은 주제, 거버닝은 결론")
    m = re.search(meta["pattern"], text) if meta.get("pattern") else None
    v = re.search(meta["verb_pattern"], text) if meta.get("verb_pattern") else None
    hit = m or v
    if hit:
        add("ERROR", "G10", f"거버닝이 장표를 소개·안내합니다('{hit.group(0).strip()}') — 결론 문장으로: "
                            "'X는 ~입니다' · '~해야 합니다' · '~이 필요합니다' · '~했습니다'")
    register = detect_register(text.rstrip(" ."), gr)
    label = register == "noun" or text.rstrip(" .").endswith(tuple(simple.get("label_endings", [])))
    if cnt < gr["min_chars"] and label and not has_number:
        add("ERROR", "G09", f"거버닝이 주제 라벨입니다({cnt}자) — '대상 + 판단 + 근거' 문장으로.{hint}")
    elif cnt < simple.get("min_chars", 18) and not has_number:
        add("ERROR", "G09", f"거버닝이 너무 짧습니다({cnt}자, 수치 없음) — 대상 + 판단 + 근거를 한 줄에.{hint}")
    elif cnt < core.get("min_chars", 30) and not has_number and \
            not (core.get("basis_pattern") and re.search(core["basis_pattern"], text)):
        add("ERROR", "G13", f"거버닝에 판단만 있고 근거가 없습니다({cnt}자) — 수치·기준·기한이나 이유를 넣으세요.{hint}")

    sents = governing_sentences(text)
    for s in sents:
        vague = re.search(depth["vague_pattern"], s) if depth.get("vague_pattern") else None
        if vague and not re.search(gr["number_pattern"], s):
            add("WARN", "G14", f"정도어 '{vague.group(0)}'에 수치가 없습니다 — 얼마나·몇 개인지로 바꾸세요.{hint}")
            break
    if len(sents) == 1 and depth.get("double_pattern"):
        d = re.search(depth["double_pattern"], text)
        if d:
            add("WARN", "G14", f"한 문장에 판단이 두 개입니다('{d.group(0)}') — 하나만 남기거나 두 문장으로")
    if any(text.startswith(s) for s in gr.get("forbidden_starts", [])):
        add("WARN", "G06", "거버닝이 지시어로 시작합니다 — 주어로 시작")
    for phrase in gr.get("forbidden_phrases", []):
        if phrase in text:
            add("WARN", "G06", f"행동 없는 구호 '{phrase}' — 확인 대상·기준·행동을 붙이세요")
    if gr.get("question_mark_warn") and "?" in text:
        add("WARN", "G06", "거버닝이 질문형입니다 — 결론 문장으로")
    return sorted(out, key=lambda f: f["level"] != "ERROR")


def judge_deck(pages: list[dict[str, Any]], rules: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """One record per page: {"page", "title", "governing", "level", "findings"}; page numbers start at 2."""
    gr = rules or load_rules()
    seen: list[tuple[int, str]] = []
    out = []
    for no, page in enumerate(pages, 2):
        no = int(page.get("no", no))
        text = " ".join(str(page.get("governing") or "").split())
        findings = judge(text, str(page.get("title", "")), body_text(page), gr)
        for other, prev in seen:
            if text and _similar(text, prev) >= gr["duplicate_similarity"]:
                findings.insert(0, {"code": "G03", "level": "ERROR", "message": f"P{other:02d}의 거버닝과 같은 문장입니다"})
                break
        seen.append((no, text))
        level = "error" if any(f["level"] == "ERROR" for f in findings) else "warn" if findings else "ok"
        out.append({"page": no, "title": page.get("title", ""), "governing": text, "level": level, "findings": findings})
    return out


def outline_pages(path: Path) -> list[dict[str, Any]]:
    """Pages of an outline table `| 쪽 | 레이아웃 | 제목 | 거버닝 | 넣을 내용 |` that carry a governing line.

    Cover, TOC and divider rows have no governing cell and are skipped; the last column
    stands in for the body, so figures planned for the page count as evidence.
    """
    pages: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 4 or not re.fullmatch(r"\d+", cells[0]):
            continue
        governing = re.sub(r"<br\s*/?>", " ", cells[3]).strip(" -–—")
        if governing:
            pages.append({"no": int(cells[0]), "title": cells[2], "governing": governing,
                          "items": [{"desc": " ".join(cells[4:])}]})
    return pages


def report(records: list[dict[str, Any]]) -> int:
    """Print the findings; return the number of pages with an ERROR."""
    blocked = 0
    for rec in records:
        blocked += rec["level"] == "error"
        for f in rec["findings"]:
            print(f"  {f['level']:5} {f['code']} P{rec['page']:02d} {f['message']}")
            print(f"        현재: {rec['governing']}")
    return blocked


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="judge every governing message of a deck.json")
    check.add_argument("target", type=Path, help="project directory, deck.json, or an outline.md table")
    check.add_argument("--json", type=Path, default=None, help="also write the records as JSON")
    args = parser.parse_args()
    path = args.target / "deck.json" if args.target.is_dir() else args.target
    if path.suffix.lower() == ".md":
        pages = outline_pages(path)
    else:
        pages = json.loads(path.read_text(encoding="utf-8")).get("pages", [])
    records = judge_deck(pages)
    blocked = report(records)
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(records, ensure_ascii=False, indent=1), encoding="utf-8")
    weak = sum(r["level"] != "ok" for r in records)
    print(f"[governing_judge] {len(records)}쪽 · 고쳐야 하는 쪽 {blocked} · 다듬을 쪽 {weak - blocked}")
    return 1 if blocked else 0


if __name__ == "__main__":
    sys.exit(main())
