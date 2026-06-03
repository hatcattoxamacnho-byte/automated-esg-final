#!/usr/bin/env python3
"""Auto-generate a section map (section -> physical start page) for a report by
detecting headings via font size (Cara 1). No TOC parsing, no offset, no LLM.

A section heading is a line that (a) is rendered notably larger than body text
and (b) matches a top-level numbered pattern 'N.N Title' (sub-sections 'N.N.N'
and in-text cross-references in body font are naturally excluded). Named front
sections (Message from the Chairman, About Cathay FHC) are matched by title.

    python scripts/build_section_map.py 2024            # print + compare to manual
    python scripts/build_section_map.py 2024 --write    # write into a *_auto.json
"""
from __future__ import annotations

import json
import re
import statistics
import sys
from pathlib import Path

import pdfplumber

ROOT = Path(__file__).resolve().parents[1]
SECTION_RE = re.compile(r"^(\d+\.\d+)\s+([A-Z][A-Za-z0-9].{1,90})$")
NAMED = ("message from the chairman", "about cathay fhc")


def _lines(page) -> list[tuple[float, str]]:
    """Return [(max_font_size, text)] per visual line on the page."""
    buckets: dict[int, list] = {}
    for c in page.chars:
        buckets.setdefault(round(c["top"]), []).append(c)
    out = []
    for cs in buckets.values():
        txt = "".join(c["text"] for c in sorted(cs, key=lambda c: c["x0"])).strip()
        if txt:
            out.append((max(c["size"] for c in cs), txt))
    return out


def build_map(pdf_path: Path) -> list[dict]:
    with pdfplumber.open(str(pdf_path)) as pdf:
        # body font size = mode over a sample of content pages
        sample = []
        for idx in range(10, len(pdf.pages), max(1, len(pdf.pages) // 20)):
            sample += [round(c["size"], 1) for c in pdf.pages[idx].chars[:400]]
        body = statistics.mode(sample) if sample else 7.0
        head_min = body * 1.3   # keep size-14 headings, drop body refs (size 7)

        found: dict[str, dict] = {}
        for idx, page in enumerate(pdf.pages):
            lines = _lines(page)
            # Skip Table-of-Contents pages: they list many 'N.N Title' entries
            # at once, whereas a real content page carries a single heading.
            if sum(1 for _, t in lines if SECTION_RE.match(t)) >= 4:
                continue
            for size, text in lines:
                if size < head_min:
                    continue
                m = SECTION_RE.match(text)
                if m and m.group(1) not in found and int(m.group(1).split(".")[0]) <= 9:
                    found[m.group(1)] = {"name": f"{m.group(1)} {_clean_title(m.group(2))}",
                                         "start": idx + 1}
                    continue
                low = text.lower()
                for nm in NAMED:
                    if nm in low and size >= body * 1.7 and nm not in found:
                        found[nm] = {"name": nm.title(), "start": idx + 1}
    return sorted(found.values(), key=lambda s: s["start"])


def _clean_title(title: str) -> str:
    """Trim a heading title at a sub-heading number / special separator."""
    return re.split(r"\s*[∥•|]|\s+\d", title.strip())[0].strip()


def _key(name: str) -> str:
    from src.section_predictor import section_key
    return section_key(name)


def main() -> None:
    sys.path.insert(0, str(ROOT))
    year = sys.argv[1]
    write = "--write" in sys.argv
    pdf = ROOT / "data" / "reports" / f"{year}_Cathay_ESG_Report.pdf"
    auto = build_map(pdf)
    print(f"[{year}] auto-detected {len(auto)} sections")

    manual = json.loads((ROOT / "config" / "section_maps.json").read_text(encoding="utf-8")).get(year, [])
    man_by_key = {_key(s["name"]): s["start"] for s in manual}
    print(f"{'section':<48} {'auto':>5} {'manual':>7} {'Δ':>4}")
    for s in auto:
        k = _key(s["name"])
        mp = man_by_key.get(k)
        delta = (s["start"] - mp) if mp is not None else None
        print(f"  {s['name'][:46]:<46} {s['start']:>5} "
              f"{(mp if mp is not None else '-'):>7} {(delta if delta is not None else '-'):>4}")
    missing = [k for k in man_by_key if k not in {_key(s['name']) for s in auto}]
    if missing:
        print("  manual keys NOT auto-detected:", missing)

    if write:
        out = ROOT / "config" / f"section_maps_auto_{year}.json"
        out.write_text(json.dumps({year: auto}, ensure_ascii=False, indent=2), encoding="utf-8")
        print("wrote", out)


if __name__ == "__main__":
    main()
