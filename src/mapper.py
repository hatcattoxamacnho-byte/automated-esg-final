"""Map GRI disclosures to PDF page evidence (GRI Standards KB + keyword + optional LLM)."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

from src.knowledge_base import keywords_for_disclosure
from src.pdf_extractor import PageText


@dataclass
class MappingResult:
    code: str
    title: str
    standard: str | None
    found: bool
    pages: list[int]
    score: float
    evidence_snippet: str
    method: str
    gri_source: str | None = None


def _snippet(text: str, keyword: str, window: int = 120) -> str:
    lower = text.lower()
    pos = lower.find(keyword.lower())
    if pos < 0:
        compact = " ".join(text.split())
        return compact[:window] + ("…" if len(compact) > window else "")
    start = max(0, pos - 40)
    end = min(len(text), pos + len(keyword) + 80)
    snippet = text[start:end].replace("\n", " ")
    return ("…" if start > 0 else "") + snippet.strip() + ("…" if end < len(text) else "")


def _score_page(text: str, keywords: list[str]) -> tuple[float, str | None]:
    lower = text.lower()
    if not lower.strip():
        return 0.0, None

    hits = 0
    best_kw: str | None = None
    for kw in keywords:
        if len(kw) < 3:
            continue
        if kw.lower() in lower:
            # Longer / more specific keywords weigh more
            weight = min(len(kw) / 20.0, 1.5)
            hits += weight
            if best_kw is None or len(kw) > len(best_kw):
                best_kw = kw

    if hits == 0:
        return 0.0, None

    score = hits / max(min(len(keywords), 50), 1)
    bonus = min(hits * 0.04, 0.3)
    return min(score + bonus, 1.0), best_kw


def map_disclosure_keyword(
    disclosure: dict,
    pages: list[PageText],
    knowledge: dict,
    gri_standards_kb: dict | None = None,
    *,
    min_score: float = 0.12,
    max_pages: int = 3,
) -> MappingResult:
    keywords = keywords_for_disclosure(disclosure, knowledge, gri_standards_kb)
    gri_entry = (gri_standards_kb or {}).get(disclosure["code"])
    gri_source = gri_entry.get("source_pdf") if gri_entry else None
    method = "gri_kb+keyword" if gri_entry else "keyword"

    scored: list[tuple[int, float, str | None]] = []

    for page in pages:
        score, matched_kw = _score_page(page.text, keywords)
        if score >= min_score and matched_kw:
            scored.append((page.page_number, score, matched_kw))

    scored.sort(key=lambda x: x[1], reverse=True)
    top = scored[:max_pages]

    if not top:
        return MappingResult(
            code=disclosure["code"],
            title=disclosure["title"],
            standard=disclosure.get("standard"),
            found=False,
            pages=[],
            score=0.0,
            evidence_snippet="",
            method=method,
            gri_source=gri_source,
        )

    page_nums = [p for p, _, _ in top]
    best_page = next(pt for pt in pages if pt.page_number == page_nums[0])
    _, _, best_kw = top[0]
    snippet = _snippet(best_page.text, best_kw or disclosure["title"])

    return MappingResult(
        code=disclosure["code"],
        title=disclosure["title"],
        standard=disclosure.get("standard"),
        found=True,
        pages=page_nums,
        score=top[0][1],
        evidence_snippet=snippet,
        method=method,
        gri_source=gri_source,
    )


def map_disclosure_llm(
    disclosure: dict,
    pages: list[PageText],
    knowledge: dict,
    gri_standards_kb: dict | None = None,
    *,
    max_candidate_pages: int = 8,
) -> MappingResult:
    """Optional OpenAI mapping when OPENAI_API_KEY is set."""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return map_disclosure_keyword(
            disclosure, pages, knowledge, gri_standards_kb
        )

    try:
        from openai import OpenAI
    except ImportError:
        return map_disclosure_keyword(
            disclosure, pages, knowledge, gri_standards_kb
        )

    prelim = map_disclosure_keyword(
        disclosure,
        pages,
        knowledge,
        gri_standards_kb,
        min_score=0.08,
        max_pages=max_candidate_pages,
    )
    candidate_nums = prelim.pages or [p.page_number for p in pages[:15]]
    chunks = []
    for num in candidate_nums:
        page = next(p for p in pages if p.page_number == num)
        chunks.append(f"--- Page {num} ---\n{page.text[:2500]}")

    gri_req = ""
    if gri_standards_kb and disclosure["code"] in gri_standards_kb:
        gri_req = gri_standards_kb[disclosure["code"]].get("requirements_summary", "")[:800]

    client = OpenAI(api_key=api_key)
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    prompt = f"""You are an ESG compliance analyst. Map sustainability report content to GRI disclosure {disclosure['code']} ({disclosure['title']}).

Official GRI requirement summary:
{gri_req or 'N/A'}

Return JSON only:
{{"found": true/false, "pages": [int], "reason": "one sentence", "quote": "short excerpt"}}

Report excerpts:
{chr(10).join(chunks)}
"""
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
    )
    raw = response.choices[0].message.content or "{}"
    import json

    m = re.search(r"\{.*\}", raw, re.DOTALL)
    data = json.loads(m.group(0) if m else raw)

    return MappingResult(
        code=disclosure["code"],
        title=disclosure["title"],
        standard=disclosure.get("standard"),
        found=bool(data.get("found")),
        pages=list(data.get("pages") or []),
        score=1.0 if data.get("found") else 0.0,
        evidence_snippet=str(data.get("quote") or data.get("reason") or ""),
        method="llm+gri_kb",
        gri_source=prelim.gri_source,
    )


def map_all(
    disclosures: list[dict],
    pages: list[PageText],
    knowledge: dict,
    gri_standards_kb: dict | None = None,
    *,
    use_llm: bool = False,
    min_score: float = 0.12,
    max_pages: int = 3,
    limit: int | None = None,
) -> list[MappingResult]:
    subset = disclosures[:limit] if limit else disclosures
    results: list[MappingResult] = []

    for i, disc in enumerate(subset, start=1):
        if use_llm:
            result = map_disclosure_llm(
                disc, pages, knowledge, gri_standards_kb
            )
        else:
            result = map_disclosure_keyword(
                disc,
                pages,
                knowledge,
                gri_standards_kb,
                min_score=min_score,
                max_pages=max_pages,
            )
        results.append(result)
        if i % 25 == 0:
            print(f"  Mapped {i}/{len(subset)} disclosures…")
    return results
