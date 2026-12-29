"""Every translation has the same keys as the English one."""

from __future__ import annotations

import json
from pathlib import Path

TRANSLATIONS = Path(__file__).parents[1] / "custom_components/igrill2_bt/translations"


def _keys(node: dict, prefix: str = "") -> set[str]:
    keys = set()
    for key, value in node.items():
        path = f"{prefix}.{key}"
        keys |= _keys(value, path) if isinstance(value, dict) else {path}
    return keys


def test_german_matches_english() -> None:
    english = json.loads((TRANSLATIONS / "en.json").read_text(encoding="utf-8"))
    german = json.loads((TRANSLATIONS / "de.json").read_text(encoding="utf-8"))
    assert _keys(german) == _keys(english)
