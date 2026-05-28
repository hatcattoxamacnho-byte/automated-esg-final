"""ESG knowledge: keywords from manual hints + official GRI Standard PDFs."""

from __future__ import annotations

import json
from pathlib import Path

from src.gri_standards import keywords_from_standards, load_gri_standards_kb


def load_esg_knowledge(path: Path) -> dict:
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def keywords_for_disclosure(
    disclosure: dict,
    knowledge: dict,
    gri_standards_kb: dict[str, dict] | None = None,
) -> list[str]:
    code = disclosure["code"]
    title = disclosure["title"]
    keywords: list[str] = []

    # Official GRI Standard requirements (highest priority)
    if gri_standards_kb:
        keywords.extend(keywords_from_standards(gri_standards_kb, code))

    hints = knowledge.get("disclosure_hints", {}).get(code, {})
    for concept in hints.get("concepts", []):
        keywords.extend(knowledge.get("concept_aliases", {}).get(concept, []))
    keywords.extend(hints.get("extra_keywords", []))

    keywords.append(title)
    keywords.append(disclosure.get("standard", ""))
    keywords.append(code.replace("-", " "))

    # Title words as fallback (skip very short)
    for word in title.split():
        if len(word) > 3:
            keywords.append(word)

    seen: set[str] = set()
    unique: list[str] = []
    for kw in keywords:
        key = kw.lower().strip()
        if key and key not in seen:
            seen.add(key)
            unique.append(kw)
    return unique
