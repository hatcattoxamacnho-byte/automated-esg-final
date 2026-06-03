"""Glue for the web app: run the non-LLM section predictor + F1 evaluation
for a report that has a ground-truth file, given already-extracted pages.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from src.gri_standards import load_gri_standards_kb
from src.pdf_extractor import PageText
from src.section_evaluator import evaluate, load_ground_truth
from src.section_predictor import build_sections, get_embedder, load_section_map, predict_disclosures
from src.section_llm_verifier import get_llm_client, verify_disclosures
from src.section_longcontext import get_longcontext_client, map_all_longcontext


import os


def llm_key_status(method: str) -> tuple[bool, str, str]:
    """(key_present, provider_label, env_var_name) for an LLM method.
    Placeholder values (e.g. 'your-...-here') count as missing."""
    from src.section_longcontext import _real_key
    if method == "section_lc_gemini":
        return _real_key(os.getenv("GEMINI_API_KEY")), "Gemini", "GEMINI_API_KEY"
    if method == "section_lc_openai":
        return (_real_key(os.getenv("OPENAI_API_KEY")) or _real_key(os.getenv("LLM_API_KEY")),
                "OpenAI", "OPENAI_API_KEY")
    if method in ("section_llm", "section_lc_deepseek"):
        return (_real_key(os.getenv("DEEPSEEK_API_KEY")) or _real_key(os.getenv("LLM_API_KEY")),
                "DeepSeek", "DEEPSEEK_API_KEY")
    return True, "", ""


def _locate(disclosures, sections, knowledge, gri_kb, method):
    """method: 'section' (hybrid), 'section_llm' (RAG+DeepSeek),
    'section_lc_deepseek' / 'section_lc_gemini' / 'section_lc_openai'
    (long-context). LLM paths fall
    back to the hybrid predictor only as a safety net (the web app blocks them
    earlier with an explicit error when the key is missing)."""
    if method == "section_llm":
        client, model = get_llm_client()
        if client is not None:
            return verify_disclosures(disclosures, sections, knowledge, gri_kb,
                                      client, model, embed_model=get_embedder())
    elif method in ("section_lc_deepseek", "section_lc_gemini", "section_lc_openai"):
        provider = {"section_lc_gemini": "gemini", "section_lc_openai": "openai"}.get(method, "deepseek")
        client, model = get_longcontext_client(provider)
        if client is not None:
            return map_all_longcontext(disclosures, sections, client, model, provider=provider)
    return predict_disclosures(disclosures, sections, knowledge, gri_kb,
                               embed_model=get_embedder())


def detect_year(name: str) -> str | None:
    m = re.search(r"(?<!\d)(20[12]\d)(?!\d)", name or "")
    return m.group(1) if m else None


_INDEX_PHRASE = re.compile(
    r"(chapter\s*/\s*page)|(location\s*\(chapter)|(gri\s+content\s+index)", re.I
)


def _detect_index_range(pages: list[PageText]) -> tuple[int, int] | None:
    hits = [p.page_number - 1 for p in pages if _INDEX_PHRASE.search(p.text or "")]
    return (min(hits), max(hits)) if hits else None


def predict_report(pdf_path: Path, pages: list[PageText], root: Path, method: str = "section") -> dict:
    """Predictions-only (no ground truth): build a section map from the PDF on
    the fly, then locate every GRI disclosure to its best section(s)."""
    from scripts.build_section_map import build_map  # font-size heading detector

    section_map = build_map(Path(pdf_path))
    index_range = _detect_index_range(pages)

    disclosures = json.loads((root / "config" / "gri_disclosures_full.json").read_text(encoding="utf-8"))
    knowledge_path = root / "config" / "esg_knowledge.json"
    kb_path = root / "config" / "gri_standards_kb.json"
    knowledge = json.loads(knowledge_path.read_text(encoding="utf-8")) if knowledge_path.is_file() else {}
    gri_kb = load_gri_standards_kb(kb_path) if kb_path.is_file() else {}

    sections = build_sections(pages, section_map, index_range)
    preds = _locate(disclosures, sections, knowledge, gri_kb, method)
    return {"predictions": preds, "n_sections": len(sections),
            "n_disclosures": len(preds)}


def evaluate_report(pages: list[PageText], year: str, root: Path, method: str = "section") -> dict | None:
    """Return metrics dict, or None if this year has no ground truth / map."""
    section_maps = root / "config" / "section_maps.json"
    appendix = root / "data" / "ground_truth_new" / f"{year}_appendix.json"
    if not (section_maps.is_file() and appendix.is_file()):
        return None
    try:
        section_map = load_section_map(section_maps, year)
    except KeyError:
        return None

    doc = json.loads(appendix.read_text(encoding="utf-8"))
    rng = doc.get("index_pages_0based")
    index_range = (rng[0], rng[-1]) if rng else None

    knowledge_path = root / "config" / "esg_knowledge.json"
    kb_path = root / "config" / "gri_standards_kb.json"
    knowledge = json.loads(knowledge_path.read_text(encoding="utf-8")) if knowledge_path.is_file() else {}
    gri_kb = load_gri_standards_kb(kb_path) if kb_path.is_file() else {}

    seen, disclosures = set(), []
    for e in doc["disclosures"]:
        if e["code"] in seen:
            continue
        seen.add(e["code"])
        disclosures.append({"code": e["code"], "title": e.get("title", ""),
                            "standard": e.get("standard", "")})

    sections = build_sections(pages, section_map, index_range)
    preds = _locate(disclosures, sections, knowledge, gri_kb, method)
    metrics = evaluate(preds, load_ground_truth(appendix))
    metrics["year"] = year
    metrics["n_sections"] = len(sections)
    metrics["predictions"] = preds
    return metrics
