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

| Report | Section F1 |
|--------|-----------:|
| 2024 | 0.456 |
| 2023 | 0.428 |
| 2022 | 0.431 |
| **Mean** | **0.438** |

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

## Accuracy history (what worked / didn't)

| Change | Mean F1 |
|--------|--------:|
| BM25, initial | 0.39 |
| + threshold calibration (`rel_threshold` 0.85→0.90) | 0.415 |
| + hybrid local embedding (bge-base, `alpha=0.4`) | **0.438** |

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
