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
import time

_GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta/openai/"


def _real_key(k: str | None) -> bool:
    """True only for a real key — rejects empty and .env.example placeholders
    like 'your-gemini-key-here' / 'sk-your-...-here'."""
    if not k:
        return False
    low = k.strip().lower()
    return "your-" not in low and not low.endswith("-here")
_SYS = ("You map GRI disclosures to the sustainability-report sections that "
        "report them. Use only the sections provided; pick the section(s) that "
        "actually report each disclosure.")


def get_longcontext_client(provider: str = "deepseek"):
    """Return (client, model) for a specific long-context provider, or
    (None, None) if that provider's API key is not set. No cross-provider
    fallback — the caller decides which provider to use.

    provider="gemini"   -> GEMINI_API_KEY  (1M ctx, free tier)
    provider="deepseek" -> DEEPSEEK_API_KEY / LLM_API_KEY  (now 1M ctx)
    """
    try:
        from openai import OpenAI
    except ImportError:
        return None, None

    if provider == "gemini":
        key = os.getenv("GEMINI_API_KEY")
        if not _real_key(key):
            return None, None
        base = os.getenv("GEMINI_BASE_URL", _GEMINI_BASE)
        model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        return OpenAI(api_key=key, base_url=base), model

    if provider == "openai":
        key = os.getenv("OPENAI_API_KEY") or os.getenv("LLM_API_KEY")
        if not _real_key(key):
            return None, None
        base = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
        model = os.getenv("OPENAI_MODEL", "gpt-5.4-mini")
        return OpenAI(api_key=key, base_url=base), model

    key = os.getenv("DEEPSEEK_API_KEY") or os.getenv("LLM_API_KEY")
    if not _real_key(key):
        return None, None
    base = os.getenv("LLM_BASE_URL", "https://api.deepseek.com")
    model = os.getenv("LLM_MODEL", "deepseek-chat")
    return OpenAI(api_key=key, base_url=base), model


def _build_corpus(sections: list[dict], per_section_chars: int = 25000) -> str:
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


def _complete(client, model: str, messages: list[dict], provider: str = "deepseek") -> str:
    """Robust chat completion across providers:
    - Gemini 2.5: disable 'thinking' (reasoning_effort='none') so thinking tokens
      don't eat the output budget and truncate the JSON; larger max_tokens.
    - OpenAI GPT-5/o (reasoning models): use max_completion_tokens, low
      reasoning_effort, and no custom temperature (they only allow default).
    - DeepSeek/other: temperature=0 + max_tokens.
    Tries param variants for cross-provider compatibility; if the whole set fails
    once (e.g. a free-tier 429) it waits a cool-down and retries once."""
    if provider == "gemini":
        base = dict(model=model, temperature=0, max_tokens=16384, messages=messages)
        attempts = [
            {**base, "reasoning_effort": "none", "response_format": {"type": "json_object"}},
            {**base, "reasoning_effort": "none"},
            {**base, "response_format": {"type": "json_object"}},
            base,
        ]
    elif provider == "openai":
        base = dict(model=model, max_completion_tokens=16384, messages=messages)
        classic = dict(model=model, temperature=0, max_tokens=16384, messages=messages)
        jr = {"type": "json_object"}
        # Configurable reasoning depth via OPENAI_REASONING_EFFORT
        # (low | medium | high | minimal | none). Default 'low'. Note: gpt-5.4-*
        # reject 'minimal', so we fall back to other values if the chosen one 400s.
        effort = (os.getenv("OPENAI_REASONING_EFFORT") or "low").strip().lower()
        attempts = [{**base, "reasoning_effort": effort, "response_format": jr}]
        for e in ("low", "minimal"):  # fallbacks accepted by most gpt-5 variants
            if e != effort:
                attempts.append({**base, "reasoning_effort": e, "response_format": jr})
        attempts += [
            {**base, "response_format": jr},
            base,
            {**classic, "response_format": jr},  # non-reasoning models
            classic,
        ]
    else:  # deepseek / generic
        base = dict(model=model, temperature=0, max_tokens=8192, messages=messages)
        attempts = [{**base, "response_format": {"type": "json_object"}}, base]

    for delay in (0, 60):  # one cool-down retry of the whole set for rate limits
        if delay:
            time.sleep(delay)
        for kw in attempts:
            try:
                r = client.chat.completions.create(**kw)
                content = r.choices[0].message.content or ""
                if content:
                    return content
            except Exception:
                continue
    return ""


def _extract_mappings(text: str) -> list[dict]:
    """Salvage mapping entries by regex even if the JSON is truncated/malformed
    (some models emit very long output that gets cut at max_tokens)."""
    out = []
    for mm in re.finditer(
        r'"code"\s*:\s*"([^"]+)"[^{}]*?"section_indices"\s*:\s*\[([^\]]*)\]',
        text or "", re.S,
    ):
        idxs = [int(x) for x in re.findall(r"\d+", mm.group(2))]
        out.append({"code": mm.group(1), "section_indices": idxs})
    return out


def _disclosure_line(d: dict, gri_kb: dict | None, req_chars: int) -> str:
    line = f"{d['code']}: {d.get('title', '')}"
    if gri_kb and req_chars > 0:
        req = (gri_kb.get(d["code"], {}).get("requirements_summary") or "").strip()
        if req:
            line += f"\n   requirement: {req[:req_chars]}"
    return line


def map_all_longcontext(
    disclosures: list[dict],
    sections: list[dict],
    client,
    model: str,
    *,
    provider: str = "deepseek",
    gri_kb: dict | None = None,
    req_chars: int = 350,
    batch_size: int = 90,
    max_sections: int = 6,
) -> list[dict]:
    """Whole-report long-context mapping. Same output schema as the other
    predictors. Disclosures are batched only to keep the JSON output bounded;
    the full section corpus is sent with every batch. When `gri_kb` is given,
    each disclosure also carries its official GRI requirement summary so the
    model knows what each code means (definition comes from the prompt, not the
    model's memory)."""
    corpus = _build_corpus(sections)
    chosen: dict[str, list[int]] = {}

    for start in range(0, len(disclosures), batch_size):
        batch = disclosures[start:start + batch_size]
        disc_list = "\n".join(_disclosure_line(d, gri_kb, req_chars) for d in batch)
        user = (
            f"REPORT SECTIONS (labelled [index] name (page)):\n{corpus}\n\n"
            f"GRI DISCLOSURES:\n{disc_list}\n\n"
            "For EACH disclosure above, list ALL section indices (the [n] labels) "
            "that report or contribute to it. Many disclosures are covered in "
            "MULTIPLE sections (e.g., a narrative chapter AND a data table, or a "
            "management-approach section). Include every relevant section; use an "
            "empty list only if it is truly not reported anywhere. In \"code\" put "
            "ONLY the GRI code (e.g. \"2-1\"), NOT the title, to keep output short. "
            'Return JSON only: {"mappings": [{"code": "<code>", "section_indices": [int, ...]}]}'
        )
        content = _complete(client, model,
                            [{"role": "system", "content": _SYS},
                             {"role": "user", "content": user}], provider)
        data = _parse_json(content)
        mappings = data.get("mappings") or _extract_mappings(content)
        for m in mappings:
            raw = str(m.get("code", "")).strip()
            # Models vary: some return "2-1", others echo "2-1: <title>".
            cm = re.match(r"\s*(\d{1,3}-\d{1,3})", raw)
            code = cm.group(1) if cm else raw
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
