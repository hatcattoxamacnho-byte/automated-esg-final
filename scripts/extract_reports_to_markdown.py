#!/usr/bin/env python3
"""Batch-convert PDFs in data/reports/ to markdown using marker-pdf.

Output: data/markdown/<report_name>/<report_name>.md
Page breaks are inserted as:  \n\n{PAGE_NUMBER}\n---\n
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS_DIR = ROOT / "data" / "reports"
OUTPUT_DIR = ROOT / "data" / "markdown"


def check_marker_installed() -> bool:
    try:
        import marker  # noqa: F401
        return True
    except ImportError:
        return False


def convert_with_marker(pdf_path: Path, out_dir: Path) -> Path:
    from marker.converters.pdf import PdfConverter
    from marker.models import create_model_dict
    from marker.output import text_from_rendered

    out_dir.mkdir(parents=True, exist_ok=True)

    converter = PdfConverter(
        artifact_dict=create_model_dict(),
        config={"paginate_output": True},
    )
    rendered = converter(str(pdf_path))
    markdown_text, _, _ = text_from_rendered(rendered)

    out_file = out_dir / f"{pdf_path.stem}.md"
    out_file.write_text(markdown_text, encoding="utf-8")
    return out_file


def main() -> None:
    if not check_marker_installed():
        print("marker-pdf is not installed. Run:")
        print("  pip install marker-pdf")
        sys.exit(1)

    pdf_files = sorted(REPORTS_DIR.glob("*.pdf"))
    if not pdf_files:
        print(f"No PDF files found in {REPORTS_DIR}")
        sys.exit(1)

    print(f"Found {len(pdf_files)} PDF(s) in {REPORTS_DIR}")
    print(f"Output directory: {OUTPUT_DIR}\n")

    for i, pdf_path in enumerate(pdf_files, start=1):
        out_dir = OUTPUT_DIR / pdf_path.stem
        out_file = out_dir / f"{pdf_path.stem}.md"

        if out_file.exists():
            print(f"[{i}/{len(pdf_files)}] SKIP (already exists): {pdf_path.name}")
            continue

        print(f"[{i}/{len(pdf_files)}] Converting: {pdf_path.name} ...")
        try:
            result = convert_with_marker(pdf_path, out_dir)
            size_kb = result.stat().st_size // 1024
            print(f"  -> {result.relative_to(ROOT)}  ({size_kb} KB)")
        except Exception as exc:
            print(f"  ERROR: {exc}")

    print("\nDone.")


if __name__ == "__main__":
    main()