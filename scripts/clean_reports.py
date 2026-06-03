#!/usr/bin/env python3
"""Produce "clean" copies of the ESG report PDFs with the GRI answer-key removed,
so a long-context LLM can't cheat by reading where each GRI code is declared.

Two things are stripped:
  1. Inline GRI annotations next to sections (e.g. "GRI：2-1、2-6、201-1").
     These are TRUE-redacted (underlying text removed, not just covered).
  2. The GRI Content Index / GRI Standards Index appendix pages (the published
     code -> section/page table). Auto-detected and deleted.

Usage:
    python scripts/clean_reports.py                 # clean all PDFs in data/reports/
    python scripts/clean_reports.py --dry-run       # report what would be removed, write nothing
    python scripts/clean_reports.py 2024 2023       # only these years
    python scripts/clean_reports.py --keep-index    # redact tags but keep index pages

Output: data/reports_clean/<same filename>.pdf
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import fitz  # PyMuPDF

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.section_predictor import _GRI_TAG_RE  # the same pattern used in the pipeline

IN_DIR = ROOT / "data" / "reports"
OUT_DIR = ROOT / "data" / "reports_clean"

# --- GRI Content Index page detection -------------------------------------
# GRI-specific heading on the index table (English + Traditional Chinese). We do
# NOT match generic "content index" — that also hits tables of contents.
INDEX_TITLE = re.compile(
    r"gri\s+(?:content\s+)?index|gri\s+standards?(?:\s*/\s*other\s+sources)?"
    r"|gri[\s　]{0,4}(?:準則)?(?:內容)?索引|gri[\s　]{0,4}對照",
    re.I,
)
# Indexes for OTHER frameworks that sit next to the GRI index — must be excluded
# so we don't delete them as "GRI" pages and don't bridge across them.
OTHER_INDEX = re.compile(
    r"iso\s*26000|global\s+compact|\bungc\b|\bsasb\b|\btcfd\b|\bsdgs?\b"
    r"|sustainability\s+accounting|subject\s+matter\s+information",
    re.I,
)
GRI_CODE = re.compile(r"\b\d{1,3}-\d{1,3}\b")


def _span_subrect(bb, s, e, ms, me):
    """Horizontal slice of a span's bbox covering the matched char range [ms,me)
    within the span's char range [s,e) (assumes left-to-right text)."""
    x0, y0, x1, y1 = bb
    length = e - s
    if length <= 0:
        return fitz.Rect(bb)
    a = (max(s, ms) - s) / length
    b = (min(e, me) - s) / length
    return fitz.Rect(x0 + (x1 - x0) * a, y0, x0 + (x1 - x0) * b, y1)


def redact_inline_tags(page) -> int:
    """Redact every inline 'GRI <codes>' annotation on the page. Returns count."""
    d = page.get_text("dict")
    rects = []
    for block in d.get("blocks", []):
        if block.get("type") != 0:  # 0 = text block
            continue
        for line in block.get("lines", []):
            spans = line.get("spans", [])
            if not spans:
                continue
            text, offs = "", []
            for sp in spans:
                t = sp.get("text", "")
                offs.append((len(text), len(text) + len(t), sp["bbox"]))
                text += t
            for m in _GRI_TAG_RE.finditer(text):
                ms, me = m.start(), m.end()
                for s, e, bb in offs:
                    if s < me and e > ms:  # span overlaps the match
                        rects.append(_span_subrect(bb, s, e, ms, me))
    for r in rects:
        page.add_redact_annot(r, fill=(1, 1, 1))
    if rects:
        # images=PRESERVE keeps figures; we only blank the matched text rects.
        page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE)
    return len(rects)


def detect_index_pages(doc, min_codes: int) -> list[int]:
    """Find the GRI Content Index appendix pages (0-based) by anchor + grow:
      anchor = GRI heading present AND >= min_codes GRI codes AND not another
               framework's index;
      grow   = absorb pages adjacent to an anchor that are still part of the GRI
               table (heading repeats, or code-dense) and are not another
               framework's index — this catches sparse trailing pages.
    Cleanly separates the GRI table from neighbouring SASB/UNGC/ISO/SDG indexes
    and from the table of contents."""
    n = doc.page_count
    sig = []  # (has_gri_title, code_count, is_other_index)
    for i in range(n):
        t = doc[i].get_text("text") or ""
        sig.append((bool(INDEX_TITLE.search(t)), len(GRI_CODE.findall(t)),
                    bool(OTHER_INDEX.search(t))))

    flagged = {i for i in range(n)
               if sig[i][0] and sig[i][1] >= min_codes and not sig[i][2]}
    changed = True
    while changed:
        changed = False
        for i in list(flagged):
            for j in (i - 1, i + 1):
                if 0 <= j < n and j not in flagged:
                    has_title, codes, other = sig[j]
                    if not other and (has_title or codes >= min_codes):
                        flagged.add(j)
                        changed = True
    return sorted(flagged)


def clean_pdf(path: Path, out_path: Path, *, drop_index: bool, redact_tags: bool,
              min_codes: int, dry_run: bool) -> dict:
    doc = fitz.open(path)
    n_pages = doc.page_count
    index_pages = detect_index_pages(doc, min_codes) if drop_index else []
    index_set = set(index_pages)
    tag_hits = 0

    if redact_tags:
        for i in range(n_pages):
            if i in index_set:
                continue  # page will be deleted; no need to redact it
            tag_hits += redact_inline_tags(doc[i])

    if not dry_run:
        if drop_index and index_pages:
            for i in sorted(index_pages, reverse=True):
                doc.delete_page(i)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        # garbage=4 + deflate shrinks the file after redaction/removal
        doc.save(out_path, garbage=4, deflate=True)
    doc.close()

    return {
        "pages": n_pages,
        "index_pages_0based": index_pages,
        "index_pages_1based": [i + 1 for i in index_pages],
        "tag_redactions": tag_hits,
        "out_pages": n_pages - len(index_pages),
    }


def _fmt_runs(pages: list[int]) -> str:
    """'173-176' or '5, 8-10' for a sorted page list."""
    runs, start = [], None
    for k, p in enumerate(pages):
        if start is None:
            start = prev = p
        elif p == prev + 1:
            prev = p
        else:
            runs.append((start, prev)); start = prev = p
    if start is not None:
        runs.append((start, prev))
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in runs)


def main() -> None:
    ap = argparse.ArgumentParser(description="Strip GRI answer-key from ESG report PDFs.")
    ap.add_argument("years", nargs="*", help="only process these years (default: all PDFs)")
    ap.add_argument("--dry-run", action="store_true", help="report only, write nothing")
    ap.add_argument("--keep-index", action="store_true", help="do NOT delete GRI-index pages")
    ap.add_argument("--no-tags", action="store_true", help="do NOT redact inline GRI tags")
    ap.add_argument("--min-codes", type=int, default=8,
                    help="min GRI codes on a page to anchor it as a GRI-index page (default 8)")
    ap.add_argument("--in-dir", default=str(IN_DIR))
    ap.add_argument("--out-dir", default=str(OUT_DIR))
    args = ap.parse_args()

    in_dir, out_dir = Path(args.in_dir), Path(args.out_dir)
    pdfs = sorted(in_dir.glob("*.pdf"))
    if args.years:
        pdfs = [p for p in pdfs if any(y in p.name for y in args.years)]
    if not pdfs:
        print(f"No PDFs found in {in_dir}")
        return

    print(f"{'DRY-RUN: ' if args.dry_run else ''}Cleaning {len(pdfs)} report(s) -> {out_dir}")
    print(f"  drop GRI-index pages: {not args.keep_index} | redact inline tags: {not args.no_tags}\n")
    for p in pdfs:
        out = out_dir / p.name
        r = clean_pdf(p, out, drop_index=not args.keep_index, redact_tags=not args.no_tags,
                      min_codes=args.min_codes, dry_run=args.dry_run)
        idx = r["index_pages_1based"]
        idx_str = (f"{_fmt_runs(idx)} ({len(idx)} pages)" if idx else "none found")
        print(f"[{p.name}] {r['pages']} pages")
        print(f"    inline GRI tags redacted : {r['tag_redactions']}")
        print(f"    GRI-index pages removed  : {idx_str}")
        if not args.dry_run:
            print(f"    -> {out}  ({r['out_pages']} pages)")
        print()


if __name__ == "__main__":
    main()
