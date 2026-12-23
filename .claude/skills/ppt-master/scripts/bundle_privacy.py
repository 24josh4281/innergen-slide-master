"""Replace past client names in the upload bundles (claude.ai, Claude Design, ChatGPT).

Tracked files use neutral labels only. The names themselves live in an untracked
local file (.claude/local/private_names.json), so this module never carries them:

    {"names": [["<regex>", "<label>"], ...], "family_aliases": {"<old id>": "<current id>"}}

The builders call mask_tree() on the finished folder before zipping it as a safety
net. Without the local file nothing is masked. Order matters: longer names first.

Dependencies:
    None (standard library only)
"""
from __future__ import annotations

import json
import re
from pathlib import Path

TEXT_SUFFIXES = {".md", ".json", ".py", ".txt", ".svg", ".html", ".css", ".yaml", ".yml"}


def load_private() -> dict:
    """Return the local private-name settings, or an empty dict when there are none."""
    parents = Path(__file__).resolve().parents
    if len(parents) < 5:
        return {}
    path = parents[4] / ".claude" / "local" / "private_names.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


CLIENT_NAMES = tuple((re.compile(pattern), label) for pattern, label in load_private().get("names", []))


def mask_text(text: str) -> str:
    """Return text with every listed client name replaced by a neutral label."""
    for pattern, label in CLIENT_NAMES:
        text = pattern.sub(label, text)
    return text


def mask_tree(folder: Path) -> int:
    """Mask client names in every text file under folder; return the number of files changed."""
    changed = 0
    for path in sorted(folder.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        raw = path.read_bytes().decode("utf-8")
        masked = mask_text(raw)
        if masked != raw:
            path.write_bytes(masked.encode("utf-8"))
            changed += 1
    return changed
