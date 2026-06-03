# Automated ESG GRI Content Index System

**AI document intelligence + ESG compliance automation** — not manual Excel editing.

Reads a sustainability report PDF, uses **official GRI Standard PDFs** as knowledge base, maps content to **GRI disclosures**, and fills the official **GRI Content Index** template with **page references**.

---

## Quick start (Windows)

```powershell
cd "Final Projec"
.\scripts\setup.ps1
```

Or manually:

```bash
pip install -r requirements.txt
python scripts/build_gri_kb.py      # once: parse 42 GRI Standard PDFs
python scripts/run_pipeline.py      # full 169 disclosures
python -m streamlit run app.py      # web UI (Windows: dùng -m nếu 'streamlit' not recognized)
```

See **[docs/SETUP.md](docs/SETUP.md)** for full Vietnamese guide.

**Outputs** (in `data/output/`):

- `gri-content-index-filled_*.xlsx` — filled GRI template  
- `mapping_report_*.csv` — audit trail (code, pages, snippet)

Optional LLM mode (needs `OPENAI_API_KEY` in `.env`):

```bash
python scripts/run_pipeline.py --llm --limit 20
```

---

## Project structure

```
Final Projec/
├── 2022csrReport_EN.pdf                    # Input report
├── gri-content-index-template-*.xlsx       # Output template
├── Full set of GRI Standards - English/    # 42 official GRI PDFs
├── config/
│   ├── gri_standards_kb.json               # Built from GRI PDFs
│   ├── gri_disclosures_full.json           # 169 rows from template
│   └── esg_knowledge.json                  # Concept aliases (RE100…)
├── src/                                    # Pipeline modules
├── app.py                                  # Streamlit UI
├── scripts/
│   ├── build_gri_kb.py                     # Build GRI knowledge base
│   ├── run_pipeline.py                       # CLI
│   └── setup.ps1                           # Windows one-shot setup
├── docs/
│   ├── PROPOSAL.md
│   ├── ARCHITECTURE.md
│   ├── GRI_TEMPLATE_ANALYSIS.md
│   ├── PROFESSOR_QA.md
│   └── SLIDES_OUTLINE.md
└── data/output/                      # Generated files
```

---

## What the system does

| Step | Description |
|------|-------------|
| 1 | Build/load **GRI Standards KB** from official PDFs (`build_gri_kb.py`) |
| 2 | Extract text from sustainability report (page-level) |
| 3 | Match each disclosure using GRI requirements + ESG keywords |
| 4 | Write page refs + snippets to Excel **LOCATION** column |

**Latest full run:** 169/169 disclosures mapped, 136 GRI KB entries, Cathay 2022 (202 pages).

---

## Documentation

| Doc | Content |
|-----|---------|
| [docs/SECTION_LOCATOR.md](docs/SECTION_LOCATOR.md) | **Section locator** — BM25 + embedding, RAG+LLM, and long-context methods + F1 |
| [docs/METHOD_COMPARISON.md](docs/METHOD_COMPARISON.md) | **Method & evaluation-regime comparison** (incl. vs external Gemini pipeline) |
| [docs/METHOD_COMPARISON_ID.md](docs/METHOD_COMPARISON_ID.md) | Versi Bahasa Indonesia dari perbandingan metode & evaluasi |
| [docs/PROPOSAL.md](docs/PROPOSAL.md) | Full project proposal |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Technical design |
| [docs/GRI_TEMPLATE_ANALYSIS.md](docs/GRI_TEMPLATE_ANALYSIS.md) | Excel columns & mapping |
| [docs/PROFESSOR_QA.md](docs/PROFESSOR_QA.md) | Viva / presentation answers |
| [docs/SLIDES_OUTLINE.md](docs/SLIDES_OUTLINE.md) | Slide-by-slide outline |

---

## One-liner for professors

> Our system automatically reads sustainability reports, identifies ESG-related disclosures, maps them to GRI standards, and generates an ESG compliance table with page references.
