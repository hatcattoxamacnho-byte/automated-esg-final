# Method & Evaluation Comparison — GRI Disclosure → Section Detection

This compares the methods we built for locating each GRI disclosure in a
sustainability report, and explains why a reported F1 depends heavily on the
**evaluation regime** — including a like-for-like comparison with an external
Gemini-based pipeline that reports ~0.9.

All numbers are **Section F1** on the Cathay ESG reports 2022–2024, vs the
ground truth in `data/ground_truth_new/<year>_appendix.json`.

---

## 1. Shared task & ground truth

- **Task:** for each GRI disclosure (e.g. `2-9`, `305-1`), predict which report
  **section(s)** report it (page is attached from the section map).
- **Ground truth:** the report's own **GRI Content Index appendix** (the
  published `code → corresponding section` table), transcribed and page-corrected.
- **Anti-circular rule:** the GRI-index appendix pages are excluded from the
  searchable corpus so a method can't read the consolidated answer key.
- **Metric:** micro precision / recall / F1 over `(disclosure → section)` pairs;
  sections matched by a canonical key (chapter.section number, or named section).

---

## 2. Our three methods (honest setting: inline GRI tags stripped, full GT)

| Method | 2024 | 2023 | 2022 | Mean F1 |
|--------|-----:|-----:|-----:|--------:|
| Non-LLM hybrid (BM25 + local embedding `bge-base`) | 0.453 | 0.435 | 0.410 | **0.433** |
| RAG + LLM verifier (DeepSeek, top-k candidates) | 0.495 | 0.480 | 0.451 | **0.475** |
| **Long-context** (DeepSeek 1M, whole body in one call) | 0.784 | 0.712 | 0.662 | **0.719** |

Long-context wins because it removes the retrieval-recall ceiling: BM25/embedding
retrieval only contains the correct section ~77 % of the time (recall@6), so RAG
(which can only choose among retrieved candidates) is capped; feeding the whole
body lets the model see every section.

DeepSeek model = `deepseek-chat` (V3-series). It now supports a **1M-token
context**, so the ~200K-token report fits in one call (no Gemini required; the
code is provider-agnostic and also runs on Gemini/OpenAI via env vars).

---

## 3. Why F1 swings with the evaluation regime

Two evaluation choices move the number a lot:

1. **Inline GRI tags.** Report bodies annotate sections with GRI codes
   (e.g. "GRI：2-12、2-13…" — 17 body pages in the 2024 report). Reading them is
   label-copying, not detection. We **strip** them by default (`strip_gri_tags`,
   which only removes `GRI <code>` lists and leaves "GRI 305:" names / "Table 10-3").
2. **Ground-truth coverage.** Our GT keeps every appendix mapping including
   hard cases (data tables, "About Cathay FHC", "Message from the Chairman",
   multi-section). Restricting to **numbered body sections only** drops the hard
   cases and raises the score.

Long-context DeepSeek across regimes (mean F1):

| Regime | Mean F1 | Precision |
|--------|--------:|----------:|
| **Honest** — tags stripped, full GT (most rigorous) | **0.719** | 0.70 |
| Tags kept, full GT | 0.877 | 0.94 |
| Tags kept + numbered-section-only GT | **0.907** | 0.94 |

Tuning that unlocked recall (precision had headroom at ~0.9): inclusive
multi-section prompt, `max_sections=6`, per-section context 25K chars.

### Integrity check: physically-cleaned PDFs

The honest 0.72 relies on `strip_gri_tags` removing the inline annotations at
extraction time and `index_range` excluding the GRI-index pages. To prove this is
faithful (not residual leakage), `scripts/clean_reports.py` produces copies in
`data/reports_clean/` where the cheat-key is **physically removed from the PDF**:
inline `GRI <codes>` tags true-redacted, and the GRI Content Index appendix pages
deleted (auto-detected, anchor+grow; matches the ground-truth index ranges
exactly for 2022–2024). Re-running DeepSeek long-context on those clean PDFs
(`scripts/run_clean_eval.py`, which remaps section start-pages to the deleted
layout):

| Year | F1 (clean PDF) | P | R |
|------|---------------:|--:|--:|
| 2024 | 0.706 | 0.667 | 0.750 |
| 2023 | 0.700 | 0.667 | 0.737 |
| 2022 | 0.702 | 0.708 | 0.697 |
| **Mean** | **0.703** | | |

**0.703 ≈ the 0.72 headline** (within run-to-run ±0.04), confirming the score
comes from content understanding, not leftover answer-key text.

---

## 4. Long-context provider comparison (cost + accuracy)

The long-context method is provider-agnostic (OpenAI-compatible API). We ran the
**identical** prompt, corpus and config (`max_sections=6`, per-section 25K chars,
inline tags stripped, full GT) across three providers, 2022–2024:

| Provider / model | Mean F1 | Precision | Recall | Cost (3 reports) |
|------------------|--------:|----------:|-------:|------------------|
| **DeepSeek** `deepseek-chat` (1M ctx) | **0.724** | ~0.70 | ~0.76 | ~$0.10 |
| OpenAI `gpt-5.4` (full) | 0.547 | 0.46 | 0.67 | free tier* / ~$0.30 |
| OpenAI `gpt-5.4-mini` | 0.514 | 0.40 | 0.73 | free tier* |
| OpenAI `gpt-5-mini` | 0.511 | 0.38 | 0.77 | free tier* / ~$0.28 |
| Gemini `2.5-flash` (free) | ~0.49** | 0.38 | 0.70 | $0 |

\* With OpenAI **data-sharing** enabled the account gets free daily quota
(2.5M tokens/day across the mini tier incl. `gpt-5.4-mini`/`gpt-5-mini`;
250K/day across the full tier incl. `gpt-5.4`/`gpt-5`). Our 3-report run uses
~350K input + ~3K output tokens, so the mini runs are effectively **$0**; paid
rates would be ~$0.28 (`gpt-5-mini` @ $0.75/$4.50 per 1M).
\*\* Gemini free tier is rate-limited: only 2022 completed (F1 0.49); 2024/2023
returned empty (429) → not a fair 3-year number.

**Measured OpenAI usage:** ~119K input tokens/year (the whole report body fits in
one batch), ~800–1600 output tokens/year. With `reasoning_effort` set low/minimal,
reasoning tokens stay ~0, keeping cost down.

### DeepSeek model variants (deepseek-chat vs v4-flash vs v4-pro)

The DeepSeek API now lists two explicit models, `deepseek-v4-flash` and
`deepseek-v4-pro` (both 1M context). The `deepseek-chat` name we use in production
is a separate alias and, on this task, scores **higher** than calling v4-flash
directly. Same honest config, 3-year mean section F1:

| DeepSeek model | Mean F1 | Speed (3yr) | Notes |
|----------------|--------:|-------------|-------|
| **`deepseek-chat`** (production alias) | **0.68–0.72** | ~77 s | fast, non-thinking, no JSON truncation — **our choice** |
| `deepseek-v4-flash` (explicit) | 0.611 | ~211 s | lower than the alias |
| `deepseek-v4-pro` | n/a (unreliable) | ~1065 s+ | **thinking model**: ~5–14× slower and its reasoning tokens overran the output budget, truncating the JSON (recall collapsed on 2/3 years) — not worth it here |

Pricing (per 1M tokens, cache-miss): v4-flash $0.14 in / $0.28 out;
v4-pro $0.435 in / $0.87 out (~3.1× pricier). `deepseek-chat` is both the most
accurate variant **and** the fastest, so we keep it (env `LLM_MODEL` to override).
Run-to-run F1 varies ~±0.04 at temperature 0 (LLM nondeterminism).

### Why OpenAI underperforms here — it's precision, not the model

Every OpenAI model (mini *and* full) shows the same signature: **high recall,
low precision** — it maps each disclosure to *more* sections than the appendix
credits (FP 44–77/year), whereas DeepSeek is far more selective (precision
0.66–0.72 vs 0.40–0.46). Two levers we tested barely moved it:

| OpenAI experiment | Mean F1 |
|-------------------|--------:|
| `gpt-5.4-mini`, `max_sections=6` (baseline) | 0.514 |
| `gpt-5.4-mini`, `max_sections=3` (precision lever) | 0.530 |
| `gpt-5.4` full, `max_sections=6` (model lever) | 0.547 |

Tightening `max_sections` or upgrading to the full model each adds only ~0.02–0.03
and never closes the ~0.17 gap to DeepSeek — so this is a **model behaviour**
(over-inclusive mapping vs the appendix), not a tuning artifact.

**Bottom line:** for this task **DeepSeek is both the most accurate and the
cheapest**. OpenAI's value here is being **free** (daily quota) and having the
**highest recall** (useful if you want a candidate set for human review); OpenAI
chat works via `chat.completions` (the newer `responses` API is optional). Run it
with `python scripts/run_section_eval.py --longcontext --openai`
(set `OPENAI_API_KEY`; default model `gpt-5.4-mini`).

---

## 5. Comparison with an external Gemini pipeline (~0.9 reported)

A comparable classmate project uses Gemini with a multi-stage pipeline
(vector-DB retrieval → query expansion → rule-based validation → Gemini verifier)
and reports ~0.9 F1. We inspected its code:

- **Same ground-truth source** — built from the same GRI appendix tables, so not
  AI-generated / circular.
- **Per-section framing** (section → disclosure IDs) — the transpose of ours;
  the micro-F1 math is equivalent for the same pair set.
- **Differences that raise its number (not the model):**
  1. **Smaller, cleaner GT** — only disclosures matched to *numbered* body
     sections are kept (2024: 34 pairs vs our 70); About/Message/table-only cases
     dropped → an easier test set.
  2. **Inline GRI tags not stripped** — its retrieval and Gemini read page text
     with the tags (same label leakage we remove).
  3. **Standard-scope filtering** — predictions restricted to year-valid GRI
     standards, cutting false positives (its raw retrieval predicts ~659 with
     precision 0.04; filtering is what lifts it).
  4. **Heavy multi-stage tuning** on these reports.

**Like-for-like:** in that same regime (tags kept + numbered-section-only GT), our
**DeepSeek** long-context reaches **F1 ≈ 0.91** — matching the ~0.9. So the gap is
the **evaluation setup**, not Gemini-vs-DeepSeek.

---

## 6. Takeaways

- **Headline (honest) result: F1 ≈ 0.72** for DeepSeek long-context with inline
  tags stripped and the full, harder ground truth.
- A "~0.9" number is achievable but is sensitive to (a) GRI-tag leakage,
  (b) ground-truth coverage, (c) scope/stage filtering — our method reaches ~0.91
  in that regime too.
- **Model choice (DeepSeek vs Gemini) is not the differentiator** for this task;
  the architecture (long-context vs retrieval-capped) and the evaluation protocol are.
- **Among long-context providers, DeepSeek is best *and* cheapest** (0.72 @ ~$0.10);
  OpenAI `gpt-5.4`/`gpt-5.4-mini` plateau at ~0.51–0.55 (over-predicts → low
  precision) but are **free** via daily quota and highest-recall; Gemini free tier
  is rate-limited. See §4.

Reproduce the regime comparison with `scripts/compare_eval_regimes.py`; the per-method
honest numbers with `python scripts/run_section_eval.py [--llm | --longcontext]`.
