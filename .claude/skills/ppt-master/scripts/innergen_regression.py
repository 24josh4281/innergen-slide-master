#!/usr/bin/env python3
"""
PPT Master - INNerGEN QA regression check

A QA rule or a diagram form fixed for one complaint has broken another one
several times (docs/styles/innergen/recurring-feedback-v37.md). This tool runs
the same fixed material through the gate after every change, so a regression
shows up before a deck is made with it:

1. Generator set — every relation example of content_diagrams.py drawn in
   every form that fits it, per family, in a throwaway project: SVG gate
   (innergen_qaqc.py --no-write), trial PPTX export, PPTX measure
   (pptx_fill_check.py). Contract: a page the builder returns without a note
   has no page-level ERROR; a page with a note (thin content) may only carry
   the fill codes CB08/CB09; only the plain "table" form counts as a
   diagram-less page for S05.
2. Reference decks — finished projects run through the gate with --no-write
   and compared per code with the recorded baseline. More ERRORs than the
   baseline is a regression; fewer is reported so the baseline can be updated.
   On unchanged pages, a different detected family or a code that disappears
   altogether is a regression too: the check may have stopped running.

Nothing is written into a reference project. The baseline lives in
docs/styles/innergen/regression-baseline-v39.json.

Usage:
    python3 scripts/innergen_regression.py run [--families innergen_basic,innergen_business]
    python3 scripts/innergen_regression.py run --decks projects/<deck> [--decks projects/<deck> ...]
    python3 scripts/innergen_regression.py run --skip-decks --keep
    python3 scripts/innergen_regression.py baseline [--decks projects/<deck> ...]

Examples:
    python3 scripts/innergen_regression.py run
    python3 scripts/innergen_regression.py baseline --decks projects/<deck>

Dependencies:
    lxml, python-pptx (through svg_to_pptx.py and pptx_fill_check.py)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from typing import Any, Optional

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from console_encoding import configure_utf8_stdio  # noqa: E402

import content_diagrams as cd  # noqa: E402
import innergen_qaqc as qa  # noqa: E402
import pptx_fill_check  # noqa: E402
from report_diagrams import _copy_chrome_images, content_template, find_template  # noqa: E402

REPO_ROOT = _SCRIPTS_DIR.parents[3]
BASELINE_PATH = REPO_ROOT / "docs" / "styles" / "innergen" / "regression-baseline-v39.json"
DEFAULT_FAMILIES = ("innergen_basic", "innergen_business", "innergen_lecture", "innercarry")
# Deck-story codes: a set of unrelated example pages has no cover, repeats titles and has no closing
# set. They say nothing about how a page is drawn, so the generator contract leaves them out.
STORY_CODES = frozenset({"B00", "C07", "G03", "N30", "R00", "R01", "R02", "R03", "S01", "S02", "S05", "T04"})
# A page whose builder note says the content is thin may keep these (fill) codes.
THIN_CODES = frozenset({"CB08", "CB09"})
GATE_TIMEOUT = 900


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def generator_pairs() -> list[tuple[str, str]]:
    """(relation, form) pairs: each relation example in every form that fits it, in preference order."""
    pairs = []
    for relation, data in cd.EXAMPLES.items():
        for form in cd.PREFERENCE.get(relation, []):
            relations, fits, _, _ = cd.FORMS[form]
            if relation in relations and fits(data):
                pairs.append((relation, form))
    return pairs


def build_generator_project(family: str, project: Path) -> list[dict[str, Any]]:
    """Draw the generator set into project/svg_output; one record per page."""
    out = project / "svg_output"
    out.mkdir(parents=True, exist_ok=True)
    (project / "exports").mkdir(exist_ok=True)
    (project / "spec_lock.md").write_text(
        "# spec_lock (regression trial)\n\n## pptx_structure\n- mode: flat\n\n"
        f"## style_standard\n- version: 17\n- family: {family}\n", encoding="utf-8")
    pages = []
    for index, (relation, form) in enumerate(generator_pairs(), 1):
        data = json.loads(json.dumps(cd.EXAMPLES[relation]))
        data["page"] = index
        record: dict[str, Any] = {"page": index, "key": f"{relation}/{form}", "form": form, "notes": []}
        try:
            svg, notes = cd.build_one(data, form, family, None, "flat", near=out)
        except cd.DiagramError as exc:
            record["build_error"] = str(exc)
            pages.append(record)
            continue
        path = out / f"{index:02d}_{relation}_{form}.svg"
        path.write_text(svg, encoding="utf-8")
        _copy_chrome_images(svg, find_template(family, content_template(family, out), out), path)
        record["notes"] = notes
        record["file"] = path.name
        pages.append(record)
    return pages


def run_gate(project: Path, family: Optional[str], deck_type: Optional[str]) -> dict[str, Any]:
    """innergen_qaqc.py --no-write on a project; returns the JSON report ({"summary", "items"})."""
    with tempfile.TemporaryDirectory(prefix="innergen_regression_") as tmp:
        report = Path(tmp) / "gate.json"
        cmd = [sys.executable, "-X", "utf8", str(_SCRIPTS_DIR / "innergen_qaqc.py"), str(project),
               "--no-write", "--json", str(report)]
        if family:
            cmd += ["--family", family]
        if deck_type:
            cmd += ["--deck-type", deck_type]
        done = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=GATE_TIMEOUT)
        if not report.is_file():
            raise RuntimeError(f"gate wrote no report for {project.name}: {done.stderr.strip()[-600:]}")
        return json.loads(report.read_text(encoding="utf-8"))


def export_pptx(project: Path) -> Path:
    """Trial export of the throwaway project (pure OOXML; PowerPoint is not started)."""
    deck = project / "exports" / "regression_trial.pptx"
    cmd = [sys.executable, "-X", "utf8", str(_SCRIPTS_DIR / "svg_to_pptx.py"), str(project),
           "--native-objects", "-q", "-o", str(deck)]
    done = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=GATE_TIMEOUT)
    if done.returncode or not deck.is_file():
        raise RuntimeError(f"export failed ({done.returncode}): {(done.stderr or done.stdout).strip()[-600:]}")
    return deck


def plain_pages(project: Path, family: str) -> list[int]:
    """Page numbers the gate's own S05 test calls diagram-less."""
    rules = json.loads(qa.RULES_PATH.read_text(encoding="utf-8"))
    pages = [qa.Page(path, index) for index, path in enumerate(sorted((project / "svg_output").glob("*.svg")), 1)]
    fam = rules["families"][qa.detect_family(pages, family, rules)]
    plain = []
    for page in pages:
        page.bind(fam)
        if page.governing is not None and qa._plain_page(page, fam, qa._native_parts(page)):
            plain.append(page.index)
    return plain


def marker_forms(svg: Path) -> set[str]:
    """Form names declared on native tables (data-diagram-table)."""
    root = ET.parse(str(svg)).getroot()
    return {el.get("data-diagram-table", "") for el in root.iter() if el.get("data-diagram-table")}


def check_generator(family: str, project: Path) -> dict[str, Any]:
    """Run one family's generator set; returns {"pages", "failures", "noted"}."""
    pages = build_generator_project(family, project)
    by_page = {p["page"]: p for p in pages}
    failures: list[str] = []
    for p in pages:
        if "build_error" in p:
            failures.append(f"{p['key']}: 그리지 못함 — {p['build_error']}")
    deck = export_pptx(project)
    gate = run_gate(project, family, "proposal")
    found: dict[int, Counter] = {p["page"]: Counter() for p in pages}
    for item in gate["items"]:
        if item["level"] == "ERROR" and item["page"] in found and item["code"] not in STORY_CODES:
            found[item["page"]][item["code"]] += 1
    for finding in pptx_fill_check.check(deck):
        if pptx_fill_check.level_of(finding) == "ERROR" and finding["page"] in found:
            found[finding["page"]][f"{finding['code']}(pptx)"] += 1
    for number, codes in sorted(found.items()):
        page = by_page[number]
        page["errors"] = dict(codes)
        allowed = THIN_CODES if page["notes"] else frozenset()
        bad = {c: n for c, n in codes.items() if c.split("(")[0] not in allowed}
        if bad:
            detail = ", ".join(f"{c} {n}" for c, n in sorted(bad.items()))
            failures.append(f"{page['key']} (P{number}): {detail}")
    plain = set(plain_pages(project, family))
    for page in pages:
        if "file" not in page:
            continue
        is_table = page["form"] == "table"
        if is_table != (page["page"] in plain):
            state = "도식 없는 장표로 집계됨" if page["page"] in plain else "도식으로 집계됨"
            failures.append(f"{page['key']} (P{page['page']}): S05 집계 어긋남 — {state}")
        declared = marker_forms(project / "svg_output" / page["file"])
        if declared - {page["form"]}:
            failures.append(f"{page['key']} (P{page['page']}): 표의 형태 표시가 다름 — {sorted(declared)}")
    return {"pages": pages, "failures": failures, "noted": sorted(p["key"] for p in pages if p["notes"])}


def svg_digest(project: Path) -> str:
    """Digest of the deck's SVG pages: tells a changed check from a changed deck."""
    digest = hashlib.sha256()
    for svg in sorted((project / "svg_output").glob("*.svg")):
        digest.update(svg.name.encode("utf-8"))
        digest.update(svg.read_bytes())
    return digest.hexdigest()[:16]


def deck_counts(project: Path) -> dict[str, Any]:
    """Gate result of a reference deck as per-code counts, with the deck's own family and type."""
    gate = run_gate(project, None, None)
    errors = Counter(i["code"] for i in gate["items"] if i["level"] == "ERROR")
    warns = Counter(i["code"] for i in gate["items"] if i["level"] == "WARN")
    return {"family": gate["summary"].get("family"), "pages": gate["summary"].get("pages"),
            "svg": svg_digest(project), "errors": dict(sorted(errors.items())), "warnings": dict(sorted(warns.items()))}


def compare_deck(name: str, now: dict[str, Any], base: Optional[dict[str, Any]]) -> tuple[list[str], list[str]]:
    """(failures, notes) of one reference deck against its baseline entry."""
    if base is None:
        total = sum(now["errors"].values())
        return [], [f"{name}: 기준값 없음 — baseline으로 기록하세요 (현재 ERROR {total})"]
    failures, notes = [], []
    if base.get("family") != now["family"]:
        failures.append(f"{name}: 계열 인식이 바뀜({base.get('family')} → {now['family']})")
    # The same pages cannot stop having a finding by themselves: a code that disappears means the
    # check no longer runs (C09/C10 on the blue-bar family, 2026-12-13) or was narrowed on purpose.
    same_pages = base.get("svg") is not None and base["svg"] == now["svg"]
    if same_pages:
        had = Counter(base["errors"]) + Counter(base["warnings"])
        has = Counter(now["errors"]) + Counter(now["warnings"])
        for code in sorted(set(had) - set(has)):
            failures.append(f"{name}: {code} {had[code]}건이 모두 사라짐 — 검사가 도는지 확인하고, 의도한 변경이면 baseline --force로 다시 기록")
    if base.get("pages") != now["pages"]:
        was, cur = base.get("pages"), now["pages"]
        notes.append(f"{name}: 장수가 바뀜({was} → {cur}) — 덱을 고쳤으면 baseline을 다시 기록")
    for code in sorted(set(base["errors"]) | set(now["errors"])):
        was, cur = base["errors"].get(code, 0), now["errors"].get(code, 0)
        if cur > was:
            failures.append(f"{name}: {code} ERROR {was} → {cur}")
        elif cur < was:
            notes.append(f"{name}: {code} ERROR {was} → {cur} (줄어듦)")
    for code in sorted(set(base["warnings"]) | set(now["warnings"])):
        was, cur = base["warnings"].get(code, 0), now["warnings"].get(code, 0)
        if cur != was:
            notes.append(f"{name}: {code} WARN {was} → {cur}")
    return failures, notes


def load_baseline(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"generator": {}, "decks": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def resolve_decks(args: argparse.Namespace, baseline: dict[str, Any]) -> list[Path]:
    """Reference decks: --decks, else those in the baseline (paths relative to the repository)."""
    if args.skip_decks:
        return []
    names = args.decks or [Path(d) for d in baseline.get("decks", {})]
    return [d if d.is_absolute() else REPO_ROOT / d for d in names]


def deck_key(deck: Path) -> str:
    try:
        return deck.resolve().relative_to(REPO_ROOT.resolve()).as_posix()
    except ValueError:
        return deck.resolve().as_posix()


def run(args: argparse.Namespace, record: bool) -> int:
    baseline = load_baseline(args.baseline)
    families = [f.strip() for f in args.families.split(",") if f.strip()]
    for family in families:
        if family not in cd.FAMILIES:
            log(f"[innergen_regression] unknown family {family!r}; use one of {sorted(cd.FAMILIES)}")
            return 2
    work = Path(args.work) if args.work else Path(tempfile.mkdtemp(prefix="innergen_regression_"))
    failures: list[str] = []
    notes: list[str] = []
    result: dict[str, Any] = {"generator": {}, "decks": {}}
    for family in families:
        project = work / f"generator_{family}"
        if project.exists():
            shutil.rmtree(project)
        log(f"[innergen_regression] generator set · {family}")
        try:
            checked = check_generator(family, project)
        except (RuntimeError, subprocess.TimeoutExpired) as exc:
            failures.append(f"generator {family}: {exc}")
            continue
        result["generator"][family] = {"pages": len(checked["pages"]), "noted": checked["noted"]}
        failures += [f"generator {family} · {f}" for f in checked["failures"]]
        known = baseline.get("generator", {}).get(family)
        if known is None:
            notes.append(f"generator {family}: 기준값 없음 — baseline으로 기록하세요")
        else:
            for key in sorted(set(checked["noted"]) - set(known.get("noted", []))):
                failures.append(
                    f"generator {family} · {key}: 전에는 없던 '내용 보강 필요' 표시가 붙음"
                )
            for key in sorted(set(known.get("noted", [])) - set(checked["noted"])):
                notes.append(f"generator {family} · {key}: '내용 보강 필요' 표시가 없어짐 (좋아짐)")
    for deck in resolve_decks(args, baseline):
        key = deck_key(deck)
        if not (deck / "svg_output").is_dir():
            notes.append(f"{key}: 이 PC에 없어 건너뜀")
            continue
        log(f"[innergen_regression] reference deck · {key}")
        try:
            now = deck_counts(deck)
        except (RuntimeError, subprocess.TimeoutExpired) as exc:
            failures.append(f"{key}: {exc}")
            continue
        result["decks"][key] = now
        deck_failures, deck_notes = compare_deck(key, now, baseline.get("decks", {}).get(key))
        failures += deck_failures
        notes += deck_notes
    if not args.keep and not args.work:
        shutil.rmtree(work, ignore_errors=True)
    else:
        log(f"[innergen_regression] work dir kept: {work}")
    if args.json:
        args.json.write_text(json.dumps({"result": result, "failures": failures, "notes": notes},
                                        ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for line in notes:
        print(f"NOTE  {line}")
    for line in failures:
        print(f"FAIL  {line}")
    pages = sum(g["pages"] for g in result["generator"].values())
    print(f"[innergen_regression] generator {len(result['generator'])} family · {pages} pages · "
          f"reference decks {len(result['decks'])} · FAIL {len(failures)} · NOTE {len(notes)}")
    if record:
        if failures and not args.force:
            print("[innergen_regression] baseline not written: fix the failures or pass --force")
            return 1
        merged = load_baseline(args.baseline)
        merged.setdefault("generator", {}).update(result["generator"])
        merged.setdefault("decks", {}).update(result["decks"])
        args.baseline.write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"[innergen_regression] baseline written: {args.baseline}")
        return 0
    print("[innergen_regression] PASS" if not failures else "[innergen_regression] FAIL")
    return 1 if failures else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="INNerGEN QA regression check (generator set + reference decks).")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, text in (("run", "compare with the baseline; exit 1 on a regression"),
                       ("baseline", "record the current result as the baseline")):
        sp = sub.add_parser(name, help=text)
        sp.add_argument("--families", default=",".join(DEFAULT_FAMILIES),
                        help="comma-separated families for the generator set (default: innergen_basic)")
        sp.add_argument("--decks", type=Path, action="append", default=None,
                        help="reference deck project (repeatable; default: those in the baseline)")
        sp.add_argument("--skip-decks", action="store_true", help="generator set only")
        sp.add_argument("--baseline", type=Path, default=BASELINE_PATH)
        sp.add_argument("--work", default=None, help="work directory for the throwaway projects (kept)")
        sp.add_argument("--keep", action="store_true", help="keep the temporary work directory")
        sp.add_argument("--json", type=Path, default=None, help="write the full result as JSON")
        if name == "baseline":
            sp.add_argument("--force", action="store_true", help="record even with failures")
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    configure_utf8_stdio()
    args = build_parser().parse_args(argv)
    return run(args, record=args.command == "baseline")


if __name__ == "__main__":
    raise SystemExit(main())
