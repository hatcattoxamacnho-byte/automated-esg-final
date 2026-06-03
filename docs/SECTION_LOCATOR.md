# Section Locator (non-LLM) + F1 Evaluation

A second, **non-LLM** method that, for each GRI disclosure, predicts **which section
(and page)** of a sustainability report it is reported in — and, when ground truth
exists, scores the prediction with **F1**. It runs alongside the original
keyword/Excel pipeline (that method is unchanged).

"Non-LLM" here = **no generative LLM / paid API**. It uses classic IR (BM25) plus a
**local** sentence-embedding model (runs on your GPU, no API).

---

## What it produces

For a report it outputs, per GRI disclosure: `code → predicted section(s) + page(s)`,
matching the ground-truth schema in `data/ground_truth_new/<year>_appendix.json`.
When that year's ground truth is available, it also reports **Section F1 / Precision /
Recall** (primary) and **Page F1 (±1 page)** (secondary).

**Current accuracy (vs hand-built ground truth):**

Section F1, **honest setting** (report's inline GRI tags stripped, full ground truth):

| Report | Non-LLM (BM25+embed) | RAG+LLM (DeepSeek) | Long-context (DeepSeek 1M) |
|--------|---------------------:|-------------------:|---------------------------:|
| 2024 | 0.453 | 0.495 | 0.784 |
| 2023 | 0.435 | 0.480 | 0.712 |
| 2022 | 0.410 | 0.451 | 0.662 |
| **Mean F1** | **0.433** | **0.475** | **0.719** |

See **[docs/METHOD_COMPARISON.md](METHOD_COMPARISON.md)** for the full method &
evaluation-regime comparison (incl. vs an external Gemini pipeline).

### Evaluation regimes (why the headline number depends on the setup)

Sustainability-report bodies carry **inline GRI tags** (e.g. "GRI：2-12、2-13" under a
section). Reading them is label-copying, not detection, so by default we **strip** them
(`build_sections(strip_tags=True)`). The number swings a lot with the regime:

| Regime (long-context DeepSeek) | Mean F1 | Precision |
|--------------------------------|--------:|----------:|
| **Honest** — tags stripped, full GT (most rigorous) | **0.719** | 0.70 |
| Tags kept, full GT | 0.877 | 0.94 |
| Tags kept + numbered-section-only GT | **0.907** | 0.94 |

The last row matches a classmate's pipeline regime (keeps tags; ground truth only counts
disclosures mapped to numbered body sections, dropping About/Message/data-table cases) —
where ours reaches **~0.91 with DeepSeek**, i.e. the ~0.9 gap is the evaluation setup
(tag leakage + smaller/cleaner GT + scope/stage filtering), not Gemini-vs-DeepSeek.

Three methods are available:
1. **Non-LLM hybrid** — BM25 + local embedding. Free, offline.
2. **RAG + LLM** — retrieval feeds top-k candidate sections to an LLM verifier.
3. **Long-context** (best) — sends the WHOLE report body to a 1M-context LLM and
   maps all disclosures at once; removes the retrieval-recall ceiling. Precision ≈ 0.90.

The LLM methods default to **DeepSeek `deepseek-chat`** (now 1M context, so it serves
both RAG and long-context). Without an API key they fall back to the non-LLM hybrid.

Method = micro-averaged P/R/F1 over `(code → section)` pairs; section labels matched by
a canonical key (chapter.section number, or named section). Ground-truth entries that
repeat a code (e.g. `3-3` across topics) are merged.

---

## Pipeline

```
PDF ─▶ extract page text (pypdf, no OCR)
    ─▶ chunk into sections via config/section_maps.json   (GRI-index pages excluded)
    ─▶ score each section per disclosure:
          hybrid = 0.4·BM25(section text) + 0.6·embedding(page-level, max-pooled)
       query = disclosure title + GRI-standard keywords
    ─▶ pick top section(s)  → code → section(s) + page(s)
    ─▶ (if ground truth) evaluate → Section F1 / Page F1
```

- **BM25** over section text (`rank_bm25`).
- **Embedding**: `BAAI/bge-base-en-v1.5` (local, GPU). Each page embedded; a section's
  score = max page-similarity. Blended with BM25 (`alpha=0.4`). If
  `sentence-transformers`/`torch` is unavailable, it **falls back to BM25-only**.
- **GRI-index pages (7.3/7.4) are excluded** from the corpus so the model can't read
  the report's own answer key (anti-circular).

---

## Files

| Path | Role |
|------|------|
| `config/section_maps.json` | Section → physical start page, per year. **Auto-generated** (see below). |
| `src/section_predictor.py` | Chunking, BM25 + embedding hybrid, `predict_disclosures`, `get_embedder`, `section_key`. |
| `src/section_evaluator.py` | Micro P/R/F1 (section) + page metric vs ground truth. |
| `src/section_eval_service.py` | Web glue: `detect_year`, `evaluate_report`, `predict_report`. |
| `scripts/run_section_eval.py` | CLI: predict + F1 for 2022–2024; writes `data/output/predictions/`. |
| `scripts/build_section_map.py` | Generate `section_maps.json` from a PDF (font-size heading detection). |
| `data/ground_truth_new/<year>_appendix.json` | Hand-built ground truth (GRI → section + page). |

---

## How to run

**CLI — score F1 for the bundled reports**
```powershell
conda activate bigdata
python scripts/run_section_eval.py            # all years (2024/2023/2022)
python scripts/run_section_eval.py 2024       # one year
```

**Web app**
```powershell
streamlit run app.py
```
- Choose mapping mode **“Section locator”**, or
- Click a **sample report (2022 / 2023 / 2024)** → F1 is shown instantly (ground truth
  exists for these).
- Upload your own PDF in Section-locator mode → **predictions only** (no F1, since there
  is no ground truth); the section map is generated from the PDF on the fly.

**Regenerate a section map** (e.g. a new report)
```powershell
python scripts/build_section_map.py 2024            # prints + compares to current map
python scripts/build_section_map.py 2024 --write    # writes a *_auto.json
```

---

## How `section_maps.json` is generated (Cara 1: font-size heading detection)

Section headings render at ~2× body font (e.g. size 14 vs 7). The generator:
1. Estimates the body font size (mode).
2. Keeps lines that are notably larger **and** match a top-level pattern `N.N Title`
   (sub-sections `N.N.N` and in-text cross-references in body font are excluded).
3. Skips Table-of-Contents pages (high density of section patterns).
4. First occurrence of each section → its **physical** page (no printed↔physical offset
   needed; cross-references are filtered out by font size).

Validated against the manual map: matches most sections and corrected manual errors
(e.g. 2023 appendix was ~20 pages off). The previous hand-built map is kept at
`config/section_maps_manual_backup.json`.

---

## RAG + LLM verifier (highest accuracy)

`src/section_llm_verifier.py` adds an LLM decision layer on top of retrieval
(`hybrid_scores`): the top-k candidate sections per disclosure are sent to an
LLM that picks which actually report it (pages attached from the section map, so
no page hallucination). Same output schema → same evaluator.

**Setup** (DeepSeek default):
```
copy .env.example .env      # then put your key in .env:
#   DEEPSEEK_API_KEY=sk-...
```
Run:
```powershell
python scripts/run_section_eval.py --llm           # RAG+LLM F1 for 2022-2024
streamlit run app.py    # mapping mode "Section locator + LLM (RAG)"
```
Provider-agnostic (OpenAI-compatible) — switch via `.env`: `LLM_BASE_URL`,
`LLM_MODEL`, `LLM_API_KEY` (examples for Gemini/Groq/OpenAI in `.env.example`).

**Defaults that matter:** `deepseek-chat` (V3-series, non-reasoning — the task is
extraction not heavy reasoning), candidate context **4000 chars/section**
(critical — truncation hid evidence and capped F1 at ~0.45), `top_k=6`,
`max_sections=2`, balanced prompt (pick the best section; add a 2nd only if
clearly also reported). Cost ≈ a few cents per report (retrieval narrows context).

## Accuracy history (what worked / didn't)

| Change | Mean F1 |
|--------|--------:|
| BM25, initial | 0.39 |
| + threshold calibration (`rel_threshold` 0.85→0.90) | 0.415 |
| + hybrid local embedding (bge-base, `alpha=0.4`) | 0.438 |
| + RAG LLM verifier (DeepSeek V3, 4000-char candidate context) | 0.564 |
| + Long-context (DeepSeek 1M, whole report body in one call) | 0.798* |
| + recall boost (multi-section prompt, max_sections=6, 25K ctx) | 0.877* / **0.719** honest |

*tags-kept regime. Honest (tags-stripped) headline = 0.719; classmate-equivalent regime = 0.907.

Rejected (lowered F1): enriching the query with full GRI `requirements_text` /
`requirements_summary`, doubling the title, `e5-base-v2`, and pure-embedding (without
BM25). bge-base **hybrid** was the win.

---

## Dependencies

`pdfplumber`, `pymupdf`, `rank-bm25`, `numpy`, `sentence-transformers` (see
`requirements.txt`). For GPU embedding, install the CUDA build of torch:
```powershell
pip install torch --index-url https://download.pytorch.org/whl/cu126
```

---

## Limitations / next steps

- A few sections are missed by the auto map (long-title assurance sections 7.9/7.10;
  2022 chapter-level CH2/CH5) — each affects ~1 disclosure.
- Custom uploads exclude the GRI-index range heuristically; predictions can be noisier
  than the curated 2022–2024 runs.
- For samples, the query set = the codes present in ground truth (a fairer F1 would
  predict over the full 169-disclosure catalogue with a found/not-found decision).
- Accuracy levers not yet done: drop generic `3-3`→1.3 noise (many false positives),
  better chunk boundaries, a stronger embedding model (e.g. `bge-m3`).
