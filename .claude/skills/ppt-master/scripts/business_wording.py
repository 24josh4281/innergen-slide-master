#!/usr/bin/env python3
"""W01 business wording: awkward pure-Korean words and non-business tone on slides.

2026-12-10 user rule: decks read as AI-made when they use literal pure-Korean coinages
('주고받기', '되돌림', '칸') or a chatty tone ('~해요', '여러분', emoji) instead of the
business terms people use at work (공유·커뮤니케이션·피드백·이슈 대응·셀). The word list
lives in docs/styles/innergen/business-wording-v38.json; innergen_qaqc.py checks SVG text
and native-table payloads, pptx_fill_check.py checks a finished PPTX (builder decks too).

Usage:
    python3 business_wording.py "문장 ..."      # print hits for a string
"""
from __future__ import annotations

import json
import re
import sys
from functools import lru_cache
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent
_REPO = _SCRIPTS_DIR.parents[min(3, len(_SCRIPTS_DIR.parents) - 1)]
LEXICON_PATH = _REPO / "docs/styles/innergen/business-wording-v38.json"
# Standalone skill bundles (build_chat_skill.py) ship the word list beside the skill.
if not LEXICON_PATH.is_file():
    LEXICON_PATH = _SCRIPTS_DIR.parent / "references/business-wording-v38.json"


@lru_cache(maxsize=1)
def terms() -> tuple[tuple[re.Pattern, str, str, str], ...]:
    """(pattern, suggestion, level, kind) for every lexicon entry; empty when the file is missing."""
    if not LEXICON_PATH.is_file():
        return ()
    data = json.loads(LEXICON_PATH.read_text(encoding="utf-8"))
    return tuple((re.compile(t["find"]), t["use"], t.get("level", "ERROR"), t.get("kind", ""))
                 for t in data.get("terms", []))


def find(text: str) -> list[dict]:
    """Every lexicon hit in one string: {'word', 'use', 'level', 'kind', 'context'}."""
    out = []
    for pat, use, level, kind in terms():
        for m in pat.finditer(text):
            a, b = max(0, m.start() - 8), min(len(text), m.end() + 8)
            out.append({"word": m.group(0), "use": use, "level": level, "kind": kind,
                        "context": text[a:b].strip()})
    return out


def strings(obj) -> list[str]:
    """All string values inside a native-table JSON payload."""
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, dict):
        return [s for k, v in obj.items() if k not in ("style", "id", "kind", "font", "color") for s in strings(v)]
    if isinstance(obj, list):
        return [s for v in obj for s in strings(v)]
    return []


def message(hit: dict) -> str:
    return f"{hit['kind']} '{hit['word']}'('{hit['context']}') — '{hit['use']}'로"


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        for h in find(arg):
            print(f"[{h['level']}] W01 {message(h)}")
