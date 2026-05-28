"""Load official GRI Standard requirements extracted from PDF knowledge base."""

from __future__ import annotations

import json
from pathlib import Path


def load_gri_standards_kb(path: Path) -> dict[str, dict]:
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8") as f:
        data = json.load(f)
    return data if isinstance(data, dict) else {}


def get_disclosure_requirements(kb: dict[str, dict], code: str) -> dict | None:
    return kb.get(code)


def keywords_from_standards(kb: dict[str, dict], code: str) -> list[str]:
    entry = kb.get(code)
    if not entry:
        return []

    keywords: list[str] = []
    keywords.append(entry.get("title", ""))
    keywords.extend(entry.get("keywords", []))

    # Multi-word phrases from requirements (simple extraction)
    text = entry.get("requirements_text", "")
    for phrase in re_find_phrases(text):
        keywords.append(phrase)

    seen: set[str] = set()
    unique: list[str] = []
    for kw in keywords:
        key = kw.lower().strip()
        if key and len(key) > 2 and key not in seen:
            seen.add(key)
            unique.append(kw)
    return unique


def re_find_phrases(text: str, max_phrases: int = 15) -> list[str]:
    import re

    phrases: list[str] = []
    patterns = [
        r"energy consumption",
        r"greenhouse gas",
        r"GHG emissions",
        r"governance structure",
        r"renewable energy",
        r"Scope [123]",
        r"water withdrawal",
        r"occupational health",
        r"human rights",
        r"supply chain",
        r"local community",
        r"diversity",
        r"board of directors",
        r"sustainability reporting",
        r"material topics",
    ]
    lower = text.lower()
    for pat in patterns:
        if re.search(pat.lower(), lower):
            phrases.append(pat)
        if len(phrases) >= max_phrases:
            break
    return phrases
