"""End-to-end pipeline: PDF → GRI Standards KB → map → Excel output."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import yaml

from src.excel_writer import fill_template, write_mapping_report
from src.gri_standards import load_gri_standards_kb
from src.mapper import map_all
from src.pdf_extractor import extract_pages


def load_settings(project_root: Path) -> dict:
    path = project_root / "config" / "settings.yaml"
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_disclosures(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def ensure_gri_standards_kb(project_root: Path, settings: dict) -> dict[str, dict]:
    kb_path = project_root / settings["paths"]["gri_standards_kb"]
    standards_dir = project_root / settings["paths"]["gri_standards_dir"]

    if kb_path.is_file():
        kb = load_gri_standards_kb(kb_path)
        if kb:
            print(f"  GRI Standards KB: {len(kb)} disclosures loaded")
            return kb

    if not standards_dir.is_dir():
        print("  Warning: GRI Standards folder missing — using manual keywords only")
        return {}

    print("  Building GRI Standards KB from official PDFs (first run)…")
    script = project_root / "scripts" / "build_gri_kb.py"
    subprocess.run([sys.executable, str(script)], check=True, cwd=project_root)
    kb = load_gri_standards_kb(kb_path)
    print(f"  GRI Standards KB: {len(kb)} disclosures built")
    return kb


def run(
    project_root: Path,
    *,
    pdf_path: Path | None = None,
    template_path: Path | None = None,
    use_llm: bool = False,
    max_disclosures: int | None = None,
    disclosure_codes: list[str] | None = None,
    rebuild_kb: bool = False,
) -> dict:
    settings = load_settings(project_root)
    paths = settings["paths"]
    pipeline_cfg = settings["pipeline"]
    org = settings["organization"]

    pdf_path = pdf_path or (project_root / paths["pdf"])
    template_path = template_path or (project_root / paths["template"])
    output_dir = project_root / paths["output_dir"]
    disclosures_path = project_root / paths["disclosures"]
    knowledge_path = project_root / paths["knowledge"]
    kb_path = project_root / paths["gri_standards_kb"]

    if rebuild_kb and kb_path.is_file():
        kb_path.unlink()

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_xlsx = output_dir / f"gri-content-index-filled_{timestamp}.xlsx"
    output_csv = output_dir / f"mapping_report_{timestamp}.csv"

    print(f"Reading PDF: {pdf_path.name}")
    pages = extract_pages(pdf_path)
    print(f"  {len(pages)} pages extracted")

    gri_kb = ensure_gri_standards_kb(project_root, settings)

    all_disclosures = load_disclosures(disclosures_path)
    if disclosure_codes:
        code_set = set(disclosure_codes)
        disclosures = [d for d in all_disclosures if d["code"] in code_set]
    else:
        disclosures = all_disclosures

    with knowledge_path.open(encoding="utf-8") as f:
        knowledge = json.load(f)

    limit = max_disclosures or pipeline_cfg.get("max_disclosures")
    if disclosure_codes:
        count_label = len(disclosures)
    else:
        count_label = limit or len(disclosures)

    mode = "LLM+GRI KB" if use_llm else "GRI KB+keyword"
    print(f"Mapping {count_label} GRI disclosures ({mode})…")
    mappings = map_all(
        disclosures,
        pages,
        knowledge,
        gri_kb,
        use_llm=use_llm,
        min_score=pipeline_cfg.get("min_score", 0.12),
        max_pages=pipeline_cfg.get("max_pages_per_disclosure", 3),
        limit=limit if not disclosure_codes else None,
    )

    write_mapping_report(mappings, output_csv)
    stats = fill_template(
        template_path,
        output_xlsx,
        mappings,
        sheet_name=pipeline_cfg["sheet_name"],
        org_name=org["name"],
        reporting_period=org["reporting_period"],
    )
    stats["mapping_report"] = str(output_csv)
    stats["pages_in_pdf"] = len(pages)
    stats["gri_kb_disclosures"] = len(gri_kb)
    stats["found"] = sum(1 for m in mappings if m.found)
    stats["not_found"] = sum(1 for m in mappings if not m.found)
    return stats
