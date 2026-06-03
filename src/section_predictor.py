"""Non-LLM predictor: map each GRI disclosure to report section(s) via BM25.

Pipeline (no generative LLM):
  1. Chunk the report into sections using the TOC-derived section map
     (GRI-index pages excluded so the model can't read the answer key).
  2. Build a BM25 index over the section texts.
  3. For each GRI disclosure, query BM25 with the disclosure title + the
     keywords already produced by the GRI-standards knowledge base.
  4. Emit predicted section(s) + their start page(s) in the ground-truth schema.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
from rank_bm25 import BM25Okapi

from src.knowledge_base import keywords_for_disclosure
from src.pdf_extractor import PageText

_STOP = {
    "the", "and", "for", "are", "was", "with", "that", "this", "from", "its",
    "our", "their", "have", "has", "not", "all", "any", "may", "per", "via",
    "such", "other", "which", "into", "out", "about", "due", "of", "to", "in",
    "on", "by", "or", "as", "at", "is", "an", "a", "we", "it",
    # GRI-requirement boilerplate (appears in every disclosure's text)
    "report", "reporting", "organization", "organizations", "shall",
    "requirement", "requirements", "disclosure", "disclosures", "information",
    "guidance", "compilation", "following", "describe", "including", "include",
    "relevant", "item", "items", "gri", "standard", "standards", "required",
    "case", "word", "does", "topic",
}


def _tok(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower())
            if len(t) > 2 and t not in _STOP]


def section_key(section: str) -> str:
    """Canonical key for matching predicted vs ground-truth section labels.

    Named sections win over any leading number ('0.1 About Cathay FHC' ->
    'about'); numbered sections collapse to chapter.section ('4.1.3' -> '4.1',
    '7.10' -> '7.10'); 'CHn ...' -> 'chn'.
    """
    s = section.strip().lower()
    if "about cathay" in s:
        return "about"
    if "message from the chairman" in s:
        return "message"
    m = re.match(r"^ch\s*(\d+)", s)
    if m:
        return f"ch{m.group(1)}"
    m = re.match(r"^(\d+\.\d+)", s)
    if m:
        return m.group(1)
    m = re.match(r"^(\d+)\b", s)
    if m:
        return m.group(1)
    return re.sub(r"[^a-z0-9]", "", s)[:18]


def load_section_map(path: Path, year: str) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return data[year]


# Inline per-section GRI annotations in the report body, e.g.
# "GRI：2-12、2-13、2-14、2-16" or "GRI 2-22". Stripped so methods must detect
# disclosures from CONTENT, not from the report's own GRI labels (anti-leakage).
# Note: requires a code (\d-\d) right after GRI, so standard names like
# "GRI 305: Emissions" or data like "Table 10-3" are NOT touched.
_GRI_TAG_RE = re.compile(
    r"GRI\s*[:：]?\s*\d{1,3}-\d{1,3}(?:\s*[、,，/&]?\s*(?:and\s*)?\d{1,3}-\d{1,3})*",
    re.I,
)


def strip_gri_tags(text: str) -> str:
    return _GRI_TAG_RE.sub(" ", text or "")


def build_sections(
    pages: list[PageText],
    section_map: list[dict],
    index_range_0based: tuple[int, int] | None,
    *,
    strip_tags: bool = True,
) -> list[dict]:
    """Turn the section map + page texts into chunked sections with text.

    By default strips the report's inline GRI annotations so detection is
    content-based, not label-based (set strip_tags=False to keep them)."""
    clean = strip_gri_tags if strip_tags else (lambda t: t or "")
    by_page = {p.page_number: clean(p.text or "") for p in pages}
    total = max(by_page) if by_page else 0
    lo = (index_range_0based[0] + 1) if index_range_0based else None  # 1-based
    hi = (index_range_0based[1] + 1) if index_range_0based else None

    entries = sorted(section_map, key=lambda s: s["start"])
    sections = []
    for i, ent in enumerate(entries):
        start = ent["start"]
        end = (entries[i + 1]["start"] - 1) if i + 1 < len(entries) else total
        # skip sections that live inside the excluded GRI-index range
        if lo and lo <= start <= hi:
            continue
        text_parts = []
        for pg in range(start, end + 1):
            if lo and lo <= pg <= hi:
                continue  # drop appendix-index pages bleeding into this chunk
            t = by_page.get(pg, "")
            if t:
                text_parts.append(t)
        sections.append({
            "name": ent["name"],
            "key": section_key(ent["name"]),
            "start": start,
            "text": "\n".join(text_parts),
            "page_texts": text_parts,  # per-page, for embedding
        })
    return sections


_EMBED_INSTR = "Represent this sentence for searching relevant passages: "
_EMBED_MODEL_NAME = "BAAI/bge-base-en-v1.5"
_embed_model = None
_embed_failed = False


def get_embedder():
    """Lazy-load the local embedding model; return None if unavailable
    (the predictor then falls back to BM25-only). No generative LLM involved."""
    global _embed_model, _embed_failed
    if _embed_model is not None or _embed_failed:
        return _embed_model
    try:
        from sentence_transformers import SentenceTransformer
        import torch
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        _embed_model = SentenceTransformer(_EMBED_MODEL_NAME, device=dev)
    except Exception:
        _embed_failed = True
    return _embed_model


def _norm(row):
    m = float(row.max()) if len(row) else 0.0
    return row / m if m > 0 else row


def hybrid_scores(
    disclosures: list[dict],
    sections: list[dict],
    knowledge: dict,
    gri_kb: dict | None,
    *,
    embed_model=None,
    alpha: float = 0.4,
) -> np.ndarray:
    """Per-(disclosure, section) relevance scores: BM25 over section text,
    optionally blended with page-level embedding similarity (max-pooled).
    Returns an (n_disclosures x n_sections) matrix. Shared by the BM25 predictor
    and the LLM (RAG) verifier for candidate retrieval."""
    nsec = len(sections)
    bm25 = BM25Okapi([_tok(s["text"]) for s in sections]) if nsec else None
    qtexts = [d.get("title", "") + " " + " ".join(keywords_for_disclosure(d, knowledge, gri_kb))
              for d in disclosures]
    BM = np.array([bm25.get_scores(_tok(q)) for q in qtexts]) if (bm25 and qtexts) else np.zeros((len(qtexts), nsec))

    ES = None
    if embed_model is not None and nsec and qtexts:
        passages, pidx = [], []
        for si, s in enumerate(sections):
            for t in (s.get("page_texts") or [s["text"]]):
                tt = (t or "").strip()
                if len(tt) > 30:
                    passages.append(tt[:1800]); pidx.append(si)
        if passages:
            pemb = embed_model.encode(passages, normalize_embeddings=True, batch_size=64)
            qemb = embed_model.encode([_EMBED_INSTR + q for q in qtexts],
                                      normalize_embeddings=True, batch_size=64)
            pidx = np.array(pidx)
            cos = qemb @ pemb.T
            ES = np.zeros((len(qtexts), nsec))
            for si in range(nsec):
                mask = pidx == si
                if mask.any():
                    ES[:, si] = cos[:, mask].max(axis=1)

    S = np.zeros((len(qtexts), nsec))
    for i in range(len(qtexts)):
        if not nsec:
            continue
        S[i] = (alpha * _norm(BM[i]) + (1 - alpha) * _norm(ES[i])) if ES is not None else BM[i]
    return S


def predict_disclosures(
    disclosures: list[dict],
    sections: list[dict],
    knowledge: dict,
    gri_kb: dict | None,
    *,
    max_sections: int = 2,
    rel_threshold: float = 0.90,
    embed_model=None,
    alpha: float = 0.4,
) -> list[dict]:
    """Predict section(s) per disclosure via hybrid BM25 + embedding scores."""
    nsec = len(sections)
    S = hybrid_scores(disclosures, sections, knowledge, gri_kb,
                      embed_model=embed_model, alpha=alpha)

    results = []
    for idx, d in enumerate(disclosures):
        row = S[idx] if nsec else np.zeros(0)
        picked = []
        top_score = 0.0
        if nsec:
            ranked = sorted(range(nsec), key=lambda i: row[i], reverse=True)
            top_score = float(row[ranked[0]])
            if top_score > 0:
                for i in ranked[:max_sections]:
                    if row[i] >= rel_threshold * top_score and row[i] > 0:
                        picked.append(i)
        results.append({
            "code": d["code"],
            "title": d.get("title", ""),
            "standard": d.get("standard", ""),
            "sections": [sections[i]["name"] for i in picked],
            "pages": [sections[i]["start"] for i in picked],
            "score": round(top_score, 3),
        })
    return results
