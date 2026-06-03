"""Long-context method: feed the WHOLE report body (all sections, GRI-index
pages already excluded) to a long-context LLM and map every GRI disclosure to
its section(s) in one shot. Removes the retrieval-recall ceiling entirely.

Default provider = Google Gemini (1M-token context, free tier) via its
OpenAI-compatible endpoint. Configure with:
    GEMINI_API_KEY=...
    GEMINI_MODEL=gemini-2.5-flash                     (default)
    GEMINI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/  (default)
Falls back to LLM_API_KEY/LLM_BASE_URL/LLM_MODEL if GEMINI_* is unset.
"""

from __future__ import annotations

import json
import os
import re

_GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta/openai/"
_SYS = ("You map GRI disclosures to the sustainability-report sections that "
        "report them. Use only the sections provided; pick the section(s) that "
        "actually report each disclosure.")


def get_longcontext_client():
    """Return (client, model) for a long-context model, or (None, None).

    Priority: Gemini (1M ctx, free) → explicit LLM_* → DeepSeek (now 1M ctx, so
    it can do long-context too, reusing the existing DEEPSEEK_API_KEY)."""
    try:
        from openai import OpenAI
    except ImportError:
        return None, None

    if os.getenv("GEMINI_API_KEY"):
        base = os.getenv("GEMINI_BASE_URL", _GEMINI_BASE)
        model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        return OpenAI(api_key=os.getenv("GEMINI_API_KEY"), base_url=base), model
    if os.getenv("LLM_API_KEY"):
        base = os.getenv("LLM_BASE_URL", "https://api.deepseek.com")
        model = os.getenv("LLM_MODEL", "deepseek-chat")
        return OpenAI(api_key=os.getenv("LLM_API_KEY"), base_url=base), model
    if os.getenv("DEEPSEEK_API_KEY"):  # DeepSeek now supports 1M context
        return OpenAI(api_key=os.getenv("DEEPSEEK_API_KEY"),
                      base_url="https://api.deepseek.com"), "deepseek-chat"
    return None, None


def _build_corpus(sections: list[dict], per_section_chars: int = 15000) -> str:
    parts = []
    for i, s in enumerate(sections):
        parts.append(f"### SECTION [{i}] {s['name']} (page {s['start']})\n"
                     f"{(s['text'] or '')[:per_section_chars]}")
    return "\n\n".join(parts)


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


def map_all_longcontext(
    disclosures: list[dict],
    sections: list[dict],
    client,
    model: str,
    *,
    batch_size: int = 90,
    max_sections: int = 3,
) -> list[dict]:
    """Whole-report long-context mapping. Same output schema as the other
    predictors. Disclosures are batched only to keep the JSON output bounded;
    the full section corpus is sent with every batch."""
    corpus = _build_corpus(sections)
    chosen: dict[str, list[int]] = {}

    for start in range(0, len(disclosures), batch_size):
        batch = disclosures[start:start + batch_size]
        disc_list = "\n".join(f"{d['code']}: {d.get('title', '')}" for d in batch)
        user = (
            f"REPORT SECTIONS (labelled [index] name (page)):\n{corpus}\n\n"
            f"GRI DISCLOSURES:\n{disc_list}\n\n"
            "For EACH disclosure above, give the SECTION index/indices (the [n] "
            "labels) that report it — usually exactly ONE, sometimes 2-3; empty "
            "if not reported anywhere. Return JSON only: "
            '{"mappings": [{"code": "<code>", "section_indices": [int, ...]}]}'
        )
        data = {}
        for use_json in (True, False):
            try:
                kwargs = dict(model=model, temperature=0, max_tokens=8192,
                              messages=[{"role": "system", "content": _SYS},
                                        {"role": "user", "content": user}])
                if use_json:
                    kwargs["response_format"] = {"type": "json_object"}
                resp = client.chat.completions.create(**kwargs)
                data = _parse_json(resp.choices[0].message.content or "")
                if data:
                    break
            except Exception:
                continue
        for m in (data.get("mappings") or []):
            code = str(m.get("code", "")).strip()
            idxs = [k for k in (m.get("section_indices") or [])
                    if isinstance(k, int) and 0 <= k < len(sections)]
            if code:
                chosen[code] = idxs[:max_sections]

    results = []
    for d in disclosures:
        idxs = chosen.get(d["code"], [])
        results.append({
            "code": d["code"], "title": d.get("title", ""), "standard": d.get("standard", ""),
            "sections": [sections[i]["name"] for i in idxs],
            "pages": [sections[i]["start"] for i in idxs],
            "score": 1.0 if idxs else 0.0,
        })
    return results
