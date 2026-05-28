"""Fill GRI content index Excel template with page locations."""

from __future__ import annotations

import re
from pathlib import Path

import openpyxl

from src.mapper import MappingResult


def _disclosure_code(cell_value) -> str | None:
    if not cell_value:
        return None
    text = str(cell_value).strip()
    m = re.match(r"^(\d+-\d+|\d{3}-\d+)\b", text)
    return m.group(1) if m else None


def _format_location(result: MappingResult, report_title: str = "Sustainability Report 2022") -> str:
    if not result.found or not result.pages:
        return ""
    pages = ", ".join(str(p) for p in result.pages)
    loc = f"{report_title}, p. {pages}"
    if result.evidence_snippet:
        loc += f' — "{result.evidence_snippet[:100]}"'
    return loc


def fill_template(
    template_path: Path,
    output_path: Path,
    mappings: list[MappingResult],
    *,
    sheet_name: str = "1. Content index in accordance",
    org_name: str = "Cathay Financial Holdings",
    reporting_period: str = "1 January 2022 – 31 December 2022",
) -> dict:
    by_code = {m.code: m for m in mappings}

    wb = openpyxl.load_workbook(template_path)
    ws = wb[sheet_name]

    # Header metadata (rows 2–4)
    ws["C2"] = (
        f"{org_name} has reported in accordance with the GRI Standards "
        f"for the period {reporting_period}."
    )
    ws["C4"] = "None apply (financial services sector — no dedicated GRI Sector Standard used)"

    filled = 0
    not_found = 0

    for row in ws.iter_rows(min_row=9):
        code = _disclosure_code(row[1].value)
        if not code:
            continue
        result = by_code.get(code)
        if not result:
            continue
        location_cell = row[2]
        if result.found:
            location_cell.value = _format_location(result)
            filled += 1
        else:
            not_found += 1

    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)
    wb.close()

    return {
        "output": str(output_path),
        "filled": filled,
        "not_found": not_found,
        "total_mapped": len(mappings),
        "found": sum(1 for m in mappings if m.found),
    }


def write_mapping_report(
    mappings: list[MappingResult],
    report_path: Path,
) -> None:
    """CSV-style summary for demo and professor review."""
    lines = ["code,title,found,pages,score,method,gri_source,snippet"]
    for m in mappings:
        pages = "|".join(str(p) for p in m.pages)
        snippet = (m.evidence_snippet or "").replace('"', "'").replace("\n", " ")
        gri_src = (m.gri_source or "").replace('"', "'")
        lines.append(
            f'{m.code},"{m.title}",{m.found},{pages},{m.score:.3f},{m.method},"{gri_src}","{snippet[:120]}"'
        )
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines), encoding="utf-8")
