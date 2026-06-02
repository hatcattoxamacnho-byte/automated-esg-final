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


def _format_location(result: MappingResult) -> str:
    if not result.found or not result.pages:
        return ""
    return ", ".join(str(p) for p in result.pages)


def _fill_sheet(
    ws,
    by_code: dict,
    *,
    code_col_idx: int,
    location_col_idx: int,
    start_row: int = 6,
) -> tuple[int, int]:
    """Fill location cells in one worksheet. Returns (filled, not_found)."""
    filled = not_found = 0
    for row in ws.iter_rows(min_row=start_row):
        code = _disclosure_code(row[code_col_idx].value)
        if not code:
            continue
        result = by_code.get(code)
        if not result:
            continue
        if result.found:
            row[location_col_idx].value = _format_location(result)
            filled += 1
        else:
            not_found += 1
    return filled, not_found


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

    # ── Sheet 1: "1. Content index in accordance" ──────────────────────────
    ws1 = wb[sheet_name]
    ws1["C2"] = (
        f"{org_name} has reported in accordance with the GRI Standards "
        f"for the period {reporting_period}."
    )
    ws1["C4"] = "None apply (financial services sector — no dedicated GRI Sector Standard used)"

    filled1, _ = _fill_sheet(ws1, by_code, code_col_idx=1, location_col_idx=2, start_row=9)

    # ── Sheet 2: "2. Content index with reference" ─────────────────────────
    sheet2_name = "2. Content index with reference"
    if sheet2_name in wb.sheetnames:
        ws2 = wb[sheet2_name]
        ws2["E2"] = (
            f"{org_name} has reported the information cited in this GRI content index "
            f"for the period {reporting_period} with reference to the GRI Standards."
        )
        ws2["E3"] = "GRI 1: Foundation 2021"
        _fill_sheet(ws2, by_code, code_col_idx=5, location_col_idx=6, start_row=6)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)
    wb.close()

    return {
        "output": str(output_path),
        "filled": filled1,
        "not_found": sum(1 for m in mappings if not m.found),
        "total_mapped": len(mappings),
        "found": sum(1 for m in mappings if m.found),
    }


def write_mapping_report(
    mappings: list[MappingResult],
    report_path: Path,
) -> None:
    lines = ["code,title,found,pages,score,method,gri_source,snippet"]
    for m in mappings:
        pages   = "|".join(str(p) for p in m.pages)
        snippet = (m.evidence_snippet or "").replace('"', "'").replace("\n", " ")
        gri_src = (m.gri_source or "").replace('"', "'")
        lines.append(
            f'{m.code},"{m.title}",{m.found},{pages},{m.score:.3f},{m.method},"{gri_src}","{snippet[:120]}"'
        )
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines), encoding="utf-8")
