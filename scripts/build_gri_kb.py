#!/usr/bin/env python3
"""Extract disclosure requirements from official GRI Standard PDFs into JSON KB."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
STANDARDS_DIR = ROOT / "Full set of GRI Standards - English"
OUTPUT_PATH = ROOT / "config" / "gri_standards_kb.json"

DISCLOSURE_PATTERN = re.compile(
    r"Disclosure\s+(\d+-\d+|\d{3}-\d+)\s+([^\n]+)",
    re.IGNORECASE,
)
STOPWORDS = {
    "the", "and", "for", "that", "with", "this", "from", "shall", "organization",
    "reporting", "information", "disclosure", "including", "other", "about", "their",
    "which", "have", "been", "were", "when", "where", "such", "each", "into", "also",
    "using", "used", "under", "over", "between", "within", "following", "whether",
    "gri", "standard", "standards", "requirements", "requirement", "compilation",
}


def extract_pdf_text(pdf_path: Path) -> str:
    reader = PdfReader(str(pdf_path))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def _keywords_from_text(text: str, limit: int = 40) -> list[str]:
    words = re.findall(r"[a-zA-Z][a-zA-Z0-9-]{2,}", text.lower())
    freq: dict[str, int] = {}
    for w in words:
        if w in STOPWORDS or len(w) < 4:
            continue
        freq[w] = freq.get(w, 0) + 1
    ranked = sorted(freq.items(), key=lambda x: (-x[1], -len(x[0])))
    return [w for w, _ in ranked[:limit]]


def parse_disclosures(text: str, source_file: str) -> dict[str, dict]:
    matches = list(DISCLOSURE_PATTERN.finditer(text))
    by_code: dict[str, dict] = {}

    for i, match in enumerate(matches):
        code = match.group(1)
        title = match.group(2).strip()
        start = match.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        block = text[start:end].strip()

        # Skip table-of-contents lines (short blocks ending with page number only)
        if len(block) < 120 and re.search(r"\s\d{1,3}\s*$", title):
            continue

        entry = {
            "code": code,
            "title": re.sub(r"\s+\d{1,3}\s*$", "", title).strip(),
            "requirements_text": block[:4000],
            "requirements_summary": block[:600],
            "keywords": _keywords_from_text(block),
            "source_pdf": source_file,
        }

        existing = by_code.get(code)
        if not existing or len(block) > len(existing["requirements_text"]):
            by_code[code] = entry

    return by_code


def build_kb(standards_dir: Path = STANDARDS_DIR) -> dict[str, dict]:
    if not standards_dir.is_dir():
        raise FileNotFoundError(f"GRI Standards folder not found: {standards_dir}")

    merged: dict[str, dict] = {}
    pdf_files = sorted(standards_dir.glob("*.pdf"))
    print(f"Processing {len(pdf_files)} GRI Standard PDFs…")

    for pdf_path in pdf_files:
        try:
            text = extract_pdf_text(pdf_path)
        except Exception as exc:
            print(f"  SKIP {pdf_path.name}: {exc}")
            continue

        found = parse_disclosures(text, pdf_path.name)
        for code, entry in found.items():
            if code not in merged or len(entry["requirements_text"]) > len(
                merged[code]["requirements_text"]
            ):
                merged[code] = entry
        print(f"  {pdf_path.name}: {len(found)} disclosures")

    return merged


def main() -> None:
    kb = build_kb()
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(
        json.dumps(kb, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"\nWrote {len(kb)} disclosures -> {OUTPUT_PATH}")
    sample = kb.get("302-4") or kb.get("2-9")
    if sample:
        print(f"Sample {sample['code']}: {sample['title']}")
        print(f"  keywords: {', '.join(sample['keywords'][:12])}")


if __name__ == "__main__":
    main()
