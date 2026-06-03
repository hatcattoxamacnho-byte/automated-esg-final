"""RAG verifier: retrieve candidate sections (BM25+embedding) then let an LLM
decide which section(s) actually report each GRI disclosure.

Provider-agnostic via the OpenAI-compatible API. Defaults to DeepSeek; override
with env vars to use Gemini / Groq / OpenAI etc.:
    LLM_API_KEY   (or DEEPSEEK_API_KEY)
    LLM_BASE_URL  (default https://api.deepseek.com)
    LLM_MODEL     (default deepseek-chat)
The LLM only chooses among retrieved candidates and we attach page numbers from
the section map, so it cannot hallucinate pages.
"""

from __future__ import annotations

import json
import os
import re

from src.section_predictor import hybrid_scores

_SYS = (
    "You are an ESG reporting analyst mapping a GRI disclosure to where it is "
    "covered in a sustainability report. Almost every disclosure IS reported "
    "somewhere — pick the SINGLE best candidate section, and add a 2nd only if "
    "it clearly also reports the disclosure. Be precise: do not add sections "
    "that merely touch the topic. Set reported=false ONLY if truly none of the "
    "candidates contain the disclosure's information. Choose ONLY from the given "
    "candidates. Respond with JSON only."
)


def get_llm_client():
    """Return (client, model) or (None, None) if no API key is configured."""
    from src.section_longcontext import _real_key
    key = os.getenv("LLM_API_KEY") or os.getenv("DEEPSEEK_API_KEY")
    if not _real_key(key):
        return None, None
    base = os.getenv("LLM_BASE_URL", "https://api.deepseek.com")
    model = os.getenv("LLM_MODEL", "deepseek-chat")
    try:
        from openai import OpenAI
    except ImportError:
        return None, None
    return OpenAI(api_key=key, base_url=base), model


def _prompt(d: dict, cands: list[dict], gri_kb: dict | None) -> str:
    req = ((gri_kb or {}).get(d["code"], {}).get("requirements_summary", "") or "")[:600]
    parts = [f"GRI disclosure {d['code']}: {d.get('title', '')}"]
    if req:
        parts.append("Official requirement (summary): " + req)
    parts.append("\nCandidate report sections:")
    for i, c in enumerate(cands):
        parts.append(f"[{i}] {c['name']}\n{c['text'][:4000]}")
    parts.append(
        '\nReturn JSON only: {"reported": true|false, '
        '"section_indices": [int], "evidence": "short quote", "confidence": 0.0-1.0}. '
        "section_indices refer to the [n] candidate numbers — usually exactly ONE "
        "(the best section); add a second only when clearly also reported."
    )
    return "\n".join(parts)


def _parse_json(text: str) -> dict:
    try:
        return json.loads(text)
    except Exception:
        m = re.search(r"\{.*\}", text or "", re.DOTALL)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                return {}
    return {}


def verify_disclosures(
    disclosures: list[dict],
    sections: list[dict],
    knowledge: dict,
    gri_kb: dict | None,
    client,
    model: str,
    *,
    embed_model=None,
    top_k: int = 6,
    max_sections: int = 2,
    progress=None,
) -> list[dict]:
    """For each disclosure: retrieve top_k candidate sections, ask the LLM which
    report it, attach page numbers from the section map. Same output schema as
    `predict_disclosures` so the evaluator works unchanged."""
    S = hybrid_scores(disclosures, sections, knowledge, gri_kb, embed_model=embed_model)
    nsec = len(sections)
    results = []
    for idx, d in enumerate(disclosures):
        order = sorted(range(nsec), key=lambda j: S[idx][j], reverse=True)[:top_k] if nsec else []
        cands = [{"name": sections[j]["name"], "start": sections[j]["start"],
                  "text": sections[j]["text"]} for j in order]

        data = {}
        if cands:
            try:
                resp = client.chat.completions.create(
                    model=model, temperature=0,
                    response_format={"type": "json_object"},
                    messages=[{"role": "system", "content": _SYS},
                              {"role": "user", "content": _prompt(d, cands, gri_kb)}],
                )
                data = _parse_json(resp.choices[0].message.content or "")
            except Exception:
                try:  # retry without json mode (some providers reject it)
                    resp = client.chat.completions.create(
                        model=model, temperature=0,
                        messages=[{"role": "system", "content": _SYS},
                                  {"role": "user", "content": _prompt(d, cands, gri_kb)}],
                    )
                    data = _parse_json(resp.choices[0].message.content or "")
                except Exception:
                    data = {}

        picked = []
        if data.get("reported"):
            for k in (data.get("section_indices") or [])[:max_sections]:
                if isinstance(k, int) and 0 <= k < len(cands):
                    picked.append(cands[k])
        results.append({
            "code": d["code"], "title": d.get("title", ""), "standard": d.get("standard", ""),
            "sections": [c["name"] for c in picked],
            "pages": [c["start"] for c in picked],
            "score": float(data.get("confidence") or (1.0 if picked else 0.0)),
            "evidence": str(data.get("evidence", "")),
        })
        if progress:
            progress(idx + 1, len(disclosures))
    return results
