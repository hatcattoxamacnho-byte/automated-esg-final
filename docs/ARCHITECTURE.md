# System Architecture — Automated ESG GRI Content Index

## One-line description

**AI system that reads sustainability PDFs, maps disclosures to GRI standards, and generates a GRI Content Index Excel with page references.**

---

## High-level flow

```mermaid
flowchart TB
    subgraph Input
        PDF[Sustainability Report PDF]
        TPL[GRI Excel Template]
        GRI_PDFs[Official GRI Standard PDFs x42]
        KB[ESG Concept Aliases]
        GRI[GRI Disclosure List 169]
    end

    subgraph Processing
        BUILD[build_gri_kb.py]
        KB_JSON[gri_standards_kb.json]
        EXT[PDF Extractor\npage-level text]
        MAP[Compliance Mapper\nGRI KB + keyword / LLM]
    end

    GRI_PDFs --> BUILD --> KB_JSON
    KB_JSON --> MAP

    subgraph Output
        XLSX[Filled GRI Content Index]
        CSV[Mapping Audit Report]
    end

    PDF --> EXT
    EXT --> MAP
    GRI --> MAP
    KB --> MAP
    TPL --> XLSX
    MAP --> XLSX
    MAP --> CSV
```

---

## Components

| Module | File | Responsibility |
|--------|------|----------------|
| PDF Extractor | `src/pdf_extractor.py` | Extract text per page (202 pages for Cathay 2022) |
| GRI Standards KB | `config/gri_standards_kb.json` | Official disclosure requirements (from 42 PDFs) |
| ESG Concepts | `config/esg_knowledge.json` | Aliases (RE100, TCFD, Scope 2…) |
| KB Builder | `scripts/build_gri_kb.py` | Parse GRI Standard PDFs → JSON |
| Disclosure Registry | `config/gri_disclosures_full.json` | 169 GRI codes from official template |
| Mapper | `src/mapper.py` | Match disclosure → pages + evidence |
| Excel Writer | `src/excel_writer.py` | Fill **LOCATION** column + header metadata |
| Pipeline | `src/pipeline.py` | Orchestrate end-to-end run |

---

## Mapping strategies

### Phase 1 — Keyword + knowledge (default, no API key)

- Build keyword set per disclosure from title + `esg_knowledge.json`
- Score each PDF page; keep top N pages above threshold
- Extract snippet around best keyword hit

**Pros:** Fast, free, reproducible, good for demo  
**Cons:** May miss paraphrased disclosures

### Phase 2 — LLM + RAG (optional, `--llm`)

- Pre-filter candidate pages with keywords
- Send excerpts to OpenAI with structured JSON response
- Returns `found`, `pages`, `quote`, `reason`

**Pros:** Understands “RE100 → climate commitment” semantics  
**Cons:** Requires API key, cost, needs validation

### Phase 3 — Full RAG (future)

- Chunk PDF → embeddings → vector store
- Retrieve top-k chunks per disclosure
- LLM reasons over chunks with GRI requirement text

---

## Data flow example

**Input (page 45):**  
`Cathay joined RE100 and committed to renewable energy transition.`

**Knowledge:**  
`renewable_energy` → ["RE100", "renewable energy", …]

**Disclosure:** `302-4` Reduction of energy consumption

**Output (Excel column C):**  
`Sustainability Report 2022, p. 45 — "…joined RE100 and committed to renewable energy…"`

---

## Configuration

| File | Purpose |
|------|---------|
| `config/settings.yaml` | Paths, org name, reporting period, thresholds |
| `config/esg_knowledge.json` | ESG concepts + per-disclosure hints |
| `.env` | `OPENAI_API_KEY` (optional) |

---

## Deployment options

| Mode | Command | Use case |
|------|---------|----------|
| Build GRI KB | `python scripts/build_gri_kb.py` | First-time / after adding PDFs |
| CLI demo (32 disclosures) | `python scripts/run_pipeline.py --demo` | Class presentation |
| Full run (169) | `python scripts/run_pipeline.py` | Complete index |
| Web UI | `streamlit run app.py` | Upload PDF → download Excel |
| LLM-enhanced | `python scripts/run_pipeline.py --llm` | Higher accuracy |

---

## Non-goals (scope boundaries)

- Not replacing ESG auditor sign-off
- Not determining material topics automatically (GRI 3 — org-specific)
- FSC mapping — phase 2 extension using same pipeline pattern

---

## Tech stack

| Layer | Choice |
|-------|--------|
| Language | Python 3.12+ |
| PDF | pypdf |
| Excel | openpyxl |
| Config | YAML + JSON |
| LLM (optional) | OpenAI API |
