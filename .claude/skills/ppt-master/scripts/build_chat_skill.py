#!/usr/bin/env python3
"""
PPT Master - claude.ai Chat Skill Builder

Packages the INNerGEN deck pipeline as a standalone `innergen-deck` skill that
claude.ai chat / Cowork can run inside its sandbox (Settings → Capabilities →
Skills → Upload skill). The bundle carries the chat procedure
(chat_skill/SKILL.chat.md), the export engine's import closure
(svg_to_pptx, svg_quality_checker, innergen_qaqc, innergen_story_check, content_balance_check), the five INNerGEN family
templates (네이비 헤더 · 블루 바 · 라임 포인트 · 다크 커버 · 이너캐리), per-family base spec locks, and the INNerGEN rule documents. The
repository pipeline itself is unchanged; this only copies from it.

Usage:
    python3 scripts/build_chat_skill.py [options]

Examples:
    python3 .claude/skills/ppt-master/scripts/build_chat_skill.py
    python3 .claude/skills/ppt-master/scripts/build_chat_skill.py -o OUTPUTS/claude-chat-skill

Dependencies:
    None (only uses standard library)
"""
from __future__ import annotations

import argparse
import json
import modulefinder
import shutil
import sys
import zipfile
from pathlib import Path
from typing import Optional

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from bundle_privacy import mask_tree  # noqa: E402
from console_encoding import configure_utf8_stdio  # noqa: E402

# scripts/build_chat_skill.py: [0]=scripts [1]=ppt-master [2]=skills [3]=.claude [4]=repo
SKILL_ROOT = _SCRIPTS_DIR.parent
REPO_ROOT = _SCRIPTS_DIR.parents[3]
CHAT_SRC = _SCRIPTS_DIR / "chat_skill"
SKILL_NAME = "innergen-deck"
DEFAULT_OUT = REPO_ROOT / "OUTPUTS" / "claude-chat-skill"

ENTRY_SCRIPTS = ("svg_to_pptx.py", "svg_quality_checker.py", "innergen_qaqc.py", "innergen_story_check.py",
                 "content_balance_check.py", "toc_builder.py", "content_diagrams.py", "patch_theme_fonts.py",
                 "governing_judge.py", "synthetic_case.py")
FAMILIES = ("innergen_basic", "innergen_final_report", "innergen_lecture", "innergen_business", "innercarry")
# innergen_basic (이너젠 네이비 헤더, 옛 이름 오리지널) keeps its original template folder name.
DECK_DIRS = {"innergen_basic": "innergen"}
STYLE_DOCS = (
    "design-standard-v17.md", "design-standard-v17.json",
    "newbiz-governing-diagrams-v34.md",
    "content-architecture-v20.md", "content-architecture-v20.json",
    "structured-slides-v18.md", "structured-slides-v18.json",
    "consulting-structures-v19.md",
    "design-governing-v11.md", "design-wrapping-v15.md",
    "innergen-profile-matrix-v16.md", "report-profiles.json",
    "qaqc-v21.md", "qaqc-v21.json", "content-diagrams-v33.md",
    "content-requirements-v25.md", "content-requirements-v25.json",
    "content-principles-v32.md", "content-principles-v32.json", "content-review-v32.md",
    "task-background-v35.md", "task-package-by-type-v36.md",
    "business-wording-v38.json", "governing-modes-v40.md",
)
ENGINE_DOCS = ("shared-standards.md", "executor-cheatcard.md", "semantic-svg.md")
_IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc")
MAX_SKILL_FILES = 200  # claude.ai rejects skill ZIPs with more files


def _local_modules() -> tuple[set[str], set[str]]:
    """Top-level script modules and package directories the entry scripts import."""
    # Search the scripts folder only: walking sys.path crawls every installed package
    # and crashes when one of them imports a namespace package (no loader).
    finder = modulefinder.ModuleFinder(path=[str(_SCRIPTS_DIR)])
    for entry in ENTRY_SCRIPTS:
        finder.run_script(str(_SCRIPTS_DIR / entry))
    modules: set[str] = set(ENTRY_SCRIPTS)
    packages: set[str] = set()
    for mod in finder.modules.values():
        file = getattr(mod, "__file__", None)
        if not file:
            continue
        path = Path(file).resolve()
        try:
            rel = path.relative_to(_SCRIPTS_DIR)
        except ValueError:
            continue
        if len(rel.parts) == 1:
            modules.add(rel.name)
        else:
            packages.add(rel.parts[0])
    return modules, packages


def build(out_dir: Path) -> Path:
    bundle = out_dir / SKILL_NAME
    if bundle.exists():
        shutil.rmtree(bundle)
    scripts = bundle / "scripts"
    scripts.mkdir(parents=True)

    shutil.copy2(CHAT_SRC / "SKILL.chat.md", bundle / "SKILL.md")
    shutil.copytree(CHAT_SRC / "locks", bundle / "locks")
    shutil.copy2(CHAT_SRC / "start_deck.py", scripts / "start_deck.py")
    examples = CHAT_SRC / "examples"
    if examples.is_dir():
        shutil.copytree(examples, bundle / "examples", ignore=_IGNORE)

    modules, packages = _local_modules()
    for name in sorted(modules):
        shutil.copy2(_SCRIPTS_DIR / name, scripts / name)
    for pkg in sorted(packages):
        shutil.copytree(_SCRIPTS_DIR / pkg, scripts / pkg, ignore=_IGNORE)

    # claude.ai caps a skill at 200 files and rejects nested ZIPs, so each family's
    # layout SVGs + design_spec.md travel as one JSON text map; images stay files.
    decks = bundle / "templates" / "decks"
    decks.mkdir(parents=True)
    for family in FAMILIES:
        src = SKILL_ROOT / "templates" / "decks" / DECK_DIRS.get(family, family)
        texts = {f"templates/{p.name}": p.read_text(encoding="utf-8")
                 for p in sorted((src / "templates").iterdir()) if p.is_file()}
        (decks / f"{family}.json").write_text(
            json.dumps(texts, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
        shutil.copytree(src / "images", decks / f"{family}_images", ignore=_IGNORE)

    refs = bundle / "references"
    refs.mkdir()
    for name in STYLE_DOCS:
        shutil.copy2(REPO_ROOT / "docs" / "styles" / "innergen" / name, refs / name)
    for name in ENGINE_DOCS:
        shutil.copy2(SKILL_ROOT / "references" / name, refs / name)

    mask_tree(bundle)

    # claude.ai expects the ZIP to contain the skill folder, not loose files.
    archive = out_dir / f"{SKILL_NAME}.zip"
    files = [p for p in sorted(bundle.rglob("*")) if p.is_file()]
    if len(files) > MAX_SKILL_FILES:
        raise SystemExit(f"[build_chat_skill] {len(files)} files exceed claude.ai's "
                         f"{MAX_SKILL_FILES}-file skill limit")
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in files:
            zf.write(path, path.relative_to(out_dir).as_posix())
    # The same skill as a plugin, for workspaces whose upload page takes plugins
    # (.claude-plugin/plugin.json + skills/<name>/) instead of bare skills.
    manifest = {"name": SKILL_NAME, "version": "1.0.0",
                "description": "이너젠·이너캐리 스타일 편집 가능 PPTX 장표 (이너젠 네이비 헤더·블루 바·라임 포인트·다크 커버·이너캐리)"}
    with zipfile.ZipFile(out_dir / f"{SKILL_NAME}-plugin.zip", "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(".claude-plugin/plugin.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
        for path in files:
            zf.write(path, f"skills/{path.relative_to(out_dir).as_posix()}")
    print(f"[build_chat_skill] {len(modules)} module(s), {len(packages)} package(s), "
          f"{len(FAMILIES)} famil(ies), {len(STYLE_DOCS) + len(ENGINE_DOCS)} reference(s)")
    return archive


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Build the innergen-deck skill ZIP for claude.ai chat upload.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("-o", "--out", type=Path, default=DEFAULT_OUT,
                        help=f"output directory (default: {DEFAULT_OUT.relative_to(REPO_ROOT)})")
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    configure_utf8_stdio()
    args = build_parser().parse_args(argv)
    out_dir = args.out.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    archive = build(out_dir)
    size_mb = archive.stat().st_size / 1_000_000
    print(f"[build_chat_skill] wrote {archive} ({size_mb:.1f} MB)")
    print("[build_chat_skill] upload: claude.ai → Settings → Capabilities → Skills → Upload skill")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
