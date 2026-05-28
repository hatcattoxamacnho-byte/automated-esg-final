#!/usr/bin/env python3
"""Run the automated GRI content index pipeline."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Allow running as: python scripts/run_pipeline.py
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

from src.pipeline import run


def main() -> None:
    load_dotenv(ROOT / ".env")

    parser = argparse.ArgumentParser(
        description="Automated ESG GRI content index from sustainability report PDF"
    )
    parser.add_argument("--pdf", type=Path, help="Path to sustainability report PDF")
    parser.add_argument("--template", type=Path, help="Path to GRI Excel template")
    parser.add_argument("--llm", action="store_true", help="Use OpenAI for mapping (needs OPENAI_API_KEY)")
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Max disclosures to map (default: all 169)",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Quick demo: map key ESG disclosures (energy, emissions, governance)",
    )
    parser.add_argument(
        "--rebuild-kb",
        action="store_true",
        help="Rebuild GRI Standards knowledge base from PDFs",
    )
    args = parser.parse_args()

    demo_codes = None
    limit = args.limit
    if args.demo:
        import json

        demo_path = ROOT / "config" / "demo_disclosures.json"
        demo_codes = json.loads(demo_path.read_text(encoding="utf-8"))
        limit = None

    print("=" * 60)
    print(" Automated ESG GRI Content Index Pipeline")
    print("=" * 60)

    stats = run(
        ROOT,
        pdf_path=args.pdf,
        template_path=args.template,
        use_llm=args.llm,
        max_disclosures=limit,
        disclosure_codes=demo_codes,
        rebuild_kb=args.rebuild_kb,
    )

    print()
    print("Done.")
    for key, value in stats.items():
        print(f"  {key}: {value}")


if __name__ == "__main__":
    main()
