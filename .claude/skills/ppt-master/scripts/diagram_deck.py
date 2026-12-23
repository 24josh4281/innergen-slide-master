#!/usr/bin/env python3
"""
PPT Master - Diagram Deck

Draws a short INNerGEN deck from <project>/deck.json: a family cover and one
content_diagrams.py page per entry, each in the diagram form the entry names
(the form picked per page in the Confirm UI, `slide_diagram_choices`). The
pages are flat family slides; QA, marking and export stay with their own tools.

A page with thin content, cut text or a weak governing message stops the deck
(exit 1); --draft draws it anyway and --export refuses it until it is fixed.

Usage:
    python3 scripts/diagram_deck.py <project> [--draft] [--export <name.pptx>]

Examples:
    python3 scripts/diagram_deck.py projects/synthetic_case_petrochem_20261220
    python3 scripts/diagram_deck.py projects/my_deck --export 브리핑_v1.pptx

Dependencies:
    None beyond content_diagrams.py and svg_to_pptx.py of this repository
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

import content_diagrams as cd  # noqa: E402
import governing_judge
import research_delta  # noqa: E402
from diagram_masterbook import cover_svg, write_spec_lock  # noqa: E402
from report_diagrams import _copy_chrome_images, content_template, find_template  # noqa: E402


STATE = "analysis/diagram_deck_build.json"   # what the last build found; --export reads it


def _deck_hash(project: Path) -> str:
    return hashlib.sha256((project / "deck.json").read_bytes()).hexdigest()


def _record(project: Path, blocked: int) -> None:
    path = project / STATE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"deck_sha256": _deck_hash(project), "blocked": blocked}, indent=1), encoding="utf-8")


NOTICE = "파란 글씨는 가상값입니다."


def _synthetic_notice(pages: list[dict]) -> None:
    """Keep every source line starting with '출처:' (QA C04) and say once, on the first body page,
    that blue text is invented: the notice goes after the sources, not in front of them."""
    for page in pages:
        source = str(page.get("source", ""))
        if NOTICE in source:
            page["source"] = source.replace(NOTICE, "").strip(" ·")
    first = next((p for p in pages if p.get("source")), None)
    if first is not None:
        first["source"] = f"{first['source']} · {NOTICE}"


def build(project: Path, allow_thin: bool = False) -> int:
    """Write svg_output/ from deck.json; return the number of pages that block the deck.

    A page whose boxes or cells stay under-filled ("내용 부족") or whose text is cut blocks the
    deck: thin content is the cause of the empty bands and stretched spacing the user keeps
    reporting, and only more content fixes it (recurring-feedback-v37 §1 rows 4 and 16).
    A governing message that is a label, narrates the page or carries no evidence blocks it too
    (rows 2 and 22): governing_judge.py reads the text before anything is drawn.
    """
    deck = json.loads((project / "deck.json").read_text(encoding="utf-8"))
    weak = governing_judge.report(governing_judge.judge_deck(deck["pages"]))
    if weak:
        print(f"[diagram_deck] 거버닝을 고쳐야 하는 쪽 {weak} — deck.json의 governing을 다시 쓴 뒤 실행"
              + (" (--draft라 그대로 그림)" if allow_thin else ""))
        if not allow_thin:
            _record(project, weak)
            return weak
    if (project / "synthetic_register.json").exists():
        _synthetic_notice(deck["pages"])
    family = deck["family"]
    svg_dir = project / "svg_output"
    svg_dir.mkdir(parents=True, exist_ok=True)
    for old in svg_dir.glob("*.svg"):
        old.unlink()
    write_spec_lock(project, family, tuple(deck.get("extra_colors", ())))
    cover, cover_base = cover_svg(family, svg_dir, {k.upper(): v for k, v in deck["cover"].items()})
    cover_path = svg_dir / f"01_{cover_base.stem}.svg"  # the QA gate reads the layout from this name
    cover_path.write_text(cover, encoding="utf-8")
    _copy_chrome_images(cover, cover_base, cover_path)
    base = find_template(family, content_template(family, svg_dir), svg_dir)
    noted = 0
    for number, page in enumerate(deck["pages"], 2):
        data = {**page, "page": number}
        form = data.pop("form")
        errors = cd.check(data)
        if errors:
            raise SystemExit(f"[diagram_deck] {number}쪽: " + "; ".join(errors))
        svg, warnings = cd.build_one(data, form, family, None, "flat", near=svg_dir)
        path = svg_dir / f"{number:02d}_{form}.svg"
        path.write_text(svg, encoding="utf-8")
        _copy_chrome_images(svg, base, path)
        blocking = [w for w in warnings if "내용 부족" in w or "잘림" in w or "넘침" in w]
        if allow_thin:
            blocking = [w for w in blocking if "내용 부족" not in w]
        noted += bool(blocking)
        for line in warnings:
            print(f"  {'ERROR' if line in blocking else 'WARN'} {path.name}: {line}")
    print(f"[diagram_deck] 표지 + {len(deck['pages'])}쪽 → {svg_dir}"
          + (f" (고쳐야 하는 쪽 {noted}: deck.json의 해당 쪽 항목을 보강한 뒤 다시 실행)" if noted else ""))
    if research_delta.work_mode(project) == "additional_research":
        # The user chose the research mode: a deck with no sourced additions on its pages is not that deck.
        print("[diagram_deck] 추가 조사 모드 — 조사 기록 확인")
        missing = research_delta.print_findings(research_delta.check(project))
        if missing and not allow_thin:
            noted += 1
        elif not missing:
            research_delta.report(project)
    _record(project, noted + (weak if allow_thin else 0))
    return noted


def main() -> int:
    parser = argparse.ArgumentParser(description="Draw a deck of diagram pages from deck.json.")
    parser.add_argument("project", type=Path)
    parser.add_argument("--export", help="also export exports/<name> (run QA and marking first)")
    parser.add_argument("--draft", "--allow-thin", dest="allow_thin", action="store_true",
                        help="draw pages with thin content or weak governing anyway (the deck is not ready to send)")
    args = parser.parse_args()
    project = args.project.resolve()
    if not args.export:
        return 1 if build(project, args.allow_thin) else 0
    # Export never redraws (marking and hand edits live in svg_output); it reads what the last
    # build recorded, so a deck with blocked pages or a deck.json edited since is not exported.
    state_path = project / STATE
    if state_path.exists():
        state = json.loads(state_path.read_text(encoding="utf-8"))
        if state.get("deck_sha256") != _deck_hash(project):
            raise SystemExit("[diagram_deck] deck.json이 마지막으로 그린 뒤 바뀌었습니다. 먼저 다시 그리세요(--export 없이 실행).")
        if state.get("blocked") and not args.allow_thin:
            raise SystemExit(f"[diagram_deck] 고쳐야 하는 쪽 {state['blocked']}개가 남아 내보내지 않았습니다"
                             "(초안으로 보려면 --draft).")
    target = project / "exports" / args.export
    if target.exists():
        raise SystemExit(f"[diagram_deck] {target} 이 이미 있습니다. 새 이름으로 저장하세요.")
    target.parent.mkdir(exist_ok=True)
    return subprocess.run([sys.executable, "-X", "utf8", str(SCRIPTS / "svg_to_pptx.py"), str(project),
                           "--native-objects", "-q", "-o", str(target)]).returncode


if __name__ == "__main__":
    sys.exit(main())
