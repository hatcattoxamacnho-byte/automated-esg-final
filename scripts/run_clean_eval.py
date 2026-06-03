#!/usr/bin/env python3
"""Evaluate the long-context method on the TRULY-CLEAN reports in
data/reports_clean/ (inline GRI tags removed from the PDF + GRI-index pages
deleted), so there is no possible answer-key leakage.

Because clean_reports.py deletes the GRI-index pages, every section that started
after a deleted block shifts up. We rebuild the section map for the clean PDF by
subtracting, from each section's start page, the number of deleted pages that
came before it (and dropping any section that lived inside the deleted block).
No index_range exclusion is needed — the index is physically gone.

    python scripts/run_clean_eval.py                 # DeepSeek long-context, 2022-2024
    python scripts/run_clean_eval.py --openai
    python scripts/run_clean_eval.py --gemini
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv
load_dotenv(ROOT / ".env", override=True)

from src.pdf_extractor import extract_pages
from src.gri_standards import load_gri_standards_kb
from src.section_predictor import build_sections, load_section_map
from src.section_evaluator import evaluate, load_ground_truth
from src.section_longcontext import get_longcontext_client, map_all_longcontext
from scripts.clean_reports import detect_index_pages

CLEAN_DIR = ROOT / "data" / "reports_clean"
SECTION_MAPS = ROOT / "config" / "section_maps.json"
GRI_KB = ROOT / "config" / "gri_standards_kb.json"
GT_DIR = ROOT / "data" / "ground_truth_new"
YEARS = ["2024", "2023", "2022"]


def removed_pages_1based(year: str) -> set[int]:
    """The exact GRI-index pages clean_reports removed, as 1-based numbers."""
    orig = ROOT / "data" / "reports" / f"{year}_Cathay_ESG_Report.pdf"
    doc = fitz.open(orig)
    removed = {p + 1 for p in detect_index_pages(doc, 8)}
    doc.close()
    return removed


def remap_section_map(year: str) -> list[dict]:
    """Shift each section's start to its position in the CLEAN pdf."""
    smap = load_section_map(SECTION_MAPS, year)
    removed = removed_pages_1based(year)
    out = []
    for ent in smap:
        s = ent["start"]
        if s in removed:
            continue  # section header lived inside the deleted index block
        shift = sum(1 for r in removed if r < s)
        out.append({**ent, "start": s - shift})
    return out


def run_year(year: str, client, model, provider: str) -> dict:
    pdf = CLEAN_DIR / f"{year}_Cathay_ESG_Report.pdf"
    appendix = GT_DIR / f"{year}_appendix.json"
    pages = extract_pages(pdf)
    section_map = remap_section_map(year)
    gri_kb = load_gri_standards_kb(GRI_KB) if GRI_KB.is_file() else {}

    # index already physically removed -> no exclusion range
    sections = build_sections(pages, section_map, None)

    doc = json.loads(appendix.read_text(encoding="utf-8"))
    seen, disc = set(), []
    for e in doc["disclosures"]:
        if e["code"] in seen:
            continue
        seen.add(e["code"])
        disc.append({"code": e["code"], "title": e.get("title", ""), "standard": e.get("standard", "")})

    preds = map_all_longcontext(disc, sections, client, model, provider=provider,
                                gri_kb=gri_kb, max_sections=6)
    m = evaluate(preds, load_ground_truth(appendix))["section"]
    print(f"  [{year}] clean pages={len(pages)} sections={len(sections)} | "
          f"F1={m['f1']:.3f} P={m['precision']:.3f} R={m['recall']:.3f} "
          f"(tp={m['tp']} fp={m['fp']} fn={m['fn']})")
    return m


def main() -> None:
    args = sys.argv[1:]
    provider = "gemini" if "--gemini" in args else ("openai" if "--openai" in args else "deepseek")
    client, model = get_longcontext_client(provider)
    if client is None:
        env = {"gemini": "GEMINI_API_KEY", "openai": "OPENAI_API_KEY"}.get(provider, "DEEPSEEK_API_KEY")
        print(f"ERROR: no {provider} API key. Set {env} in .env")
        return
    print(f"Clean-report long-context eval | model={model} ({provider})\n")
    f1s = [run_year(y, client, model, provider)["f1"] for y in YEARS]
    print(f"\nMean section F1 (clean reports): {sum(f1s)/len(f1s):.3f}")


if __name__ == "__main__":
    main()
