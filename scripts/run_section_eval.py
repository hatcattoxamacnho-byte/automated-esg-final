#!/usr/bin/env python3
"""Section prediction + F1 vs ground truth.

    python scripts/run_section_eval.py               # hybrid BM25+embedding (non-LLM)
    python scripts/run_section_eval.py 2024
    python scripts/run_section_eval.py --llm         # RAG: retrieval + LLM verifier (DeepSeek)
    python scripts/run_section_eval.py --longcontext            # whole-report long-context (DeepSeek)
    python scripts/run_section_eval.py --longcontext --gemini   # long-context via Gemini
    python scripts/run_section_eval.py --longcontext --openai   # long-context via OpenAI
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

from src.pdf_extractor import extract_pages
from src.gri_standards import load_gri_standards_kb
from src.section_predictor import build_sections, get_embedder, load_section_map, predict_disclosures
from src.section_evaluator import evaluate, load_ground_truth
from src.section_llm_verifier import get_llm_client, verify_disclosures
from src.section_longcontext import get_longcontext_client, map_all_longcontext

SECTION_MAPS = ROOT / "config" / "section_maps.json"
KNOWLEDGE = ROOT / "config" / "esg_knowledge.json"
GRI_KB = ROOT / "config" / "gri_standards_kb.json"
GT_DIR = ROOT / "data" / "ground_truth_new"
PRED_DIR = ROOT / "data" / "output" / "predictions"
YEARS = ["2024", "2023", "2022"]


def unique_query_disclosures(appendix_path: Path) -> list[dict]:
    doc = json.loads(appendix_path.read_text(encoding="utf-8"))
    seen, out = set(), []
    for e in doc["disclosures"]:
        if e["code"] in seen:
            continue
        seen.add(e["code"])
        out.append({"code": e["code"], "title": e.get("title", ""),
                    "standard": e.get("standard", "")})
    return out


def run_year(year: str, method: str = "section", llm=None, model=None,
             provider: str = "deepseek") -> dict:
    pdf = ROOT / "data" / "reports" / f"{year}_Cathay_ESG_Report.pdf"
    appendix = GT_DIR / f"{year}_appendix.json"
    pages = extract_pages(pdf)
    section_map = load_section_map(SECTION_MAPS, year)
    gt_doc = json.loads(appendix.read_text(encoding="utf-8"))
    rng = gt_doc.get("index_pages_0based")
    index_range = (rng[0], rng[-1]) if rng else None

    knowledge = json.loads(KNOWLEDGE.read_text(encoding="utf-8")) if KNOWLEDGE.is_file() else {}
    gri_kb = load_gri_standards_kb(GRI_KB) if GRI_KB.is_file() else {}

    sections = build_sections(pages, section_map, index_range)
    disclosures = unique_query_disclosures(appendix)
    if method == "section_llm":
        preds = verify_disclosures(disclosures, sections, knowledge, gri_kb, llm, model,
                                   embed_model=get_embedder())
        tag = f"RAG+LLM ({model})"
    elif method == "section_lc":
        preds = map_all_longcontext(disclosures, sections, llm, model, provider=provider)
        tag = f"long-context ({model}, {provider})"
    else:
        preds = predict_disclosures(disclosures, sections, knowledge, gri_kb,
                                    embed_model=get_embedder())
        tag = "hybrid BM25+embed"

    gt = load_ground_truth(appendix)
    metrics = evaluate(preds, gt)

    PRED_DIR.mkdir(parents=True, exist_ok=True)
    suffix = {"section_llm": "_llm", "section_lc": "_lc"}.get(method, "")
    (PRED_DIR / f"{year}_prediction{suffix}.json").write_text(
        json.dumps({"year": year, "method": tag, "predictions": preds,
                    "metrics_section": metrics["section"]},
                   ensure_ascii=False, indent=2), encoding="utf-8")

    s, p = metrics["section"], metrics["page"]
    print(f"[{year}] {tag} | sections={len(sections)} disclosures={metrics['n_disclosures']}")
    print(f"   SECTION  P={s['precision']:.3f} R={s['recall']:.3f} F1={s['f1']:.3f}  (tp={s['tp']} fp={s['fp']} fn={s['fn']})")
    print(f"   PAGE±1   P={p['precision']:.3f} R={p['recall']:.3f} F1={p['f1']:.3f}")
    return metrics


def main() -> None:
    args = sys.argv[1:]
    years = [a for a in args if not a.startswith("--")] or YEARS

    provider = "deepseek"
    if "--longcontext" in args:
        method = "section_lc"
        if "--gemini" in args:
            provider = "gemini"
        elif "--openai" in args:
            provider = "openai"
        llm, model = get_longcontext_client(provider)
        if llm is None:
            env = {"gemini": "GEMINI_API_KEY", "openai": "OPENAI_API_KEY"}.get(provider, "DEEPSEEK_API_KEY")
            print(f"ERROR: no {provider} API key. Set {env} in .env")
            return
        print(f"Using long-context model: {model} ({provider})\n")
    elif "--llm" in args:
        method = "section_llm"
        llm, model = get_llm_client()
        if llm is None:
            print("ERROR: no LLM API key. Set DEEPSEEK_API_KEY (or LLM_API_KEY) in .env")
            return
        print(f"Using RAG LLM verifier: {model}\n")
    else:
        method, llm, model = "section", None, None

    all_f1 = []
    for y in years:
        m = run_year(y, method, llm, model, provider)
        all_f1.append(m["section"]["f1"])
    if len(all_f1) > 1:
        print(f"\nMean section F1: {sum(all_f1)/len(all_f1):.3f}")


if __name__ == "__main__":
    main()
