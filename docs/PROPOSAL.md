# Project Proposal — Automated ESG Standards Mapping System

**Team:** Team 5  
**Course:** Big Data — Final Project  
**Working title:** Automated ESG Scorecard / GRI Content Index System

---

## 1. Problem statement

Companies publish long sustainability reports (e.g. Cathay Financial Holdings — **202 pages**). ESG analysts must manually:

1. Read each section  
2. Identify which **GRI disclosures** are addressed  
3. Record **page numbers** in a **GRI Content Index** (Excel)

This process takes **weeks** and is error-prone.

---

## 2. Proposed solution

An **AI-powered document intelligence system** that:

1. Accepts a **sustainability report PDF**  
2. Extracts and analyzes ESG-related content  
3. **Maps** findings to **GRI indicators** using an ESG knowledge base  
4. **Generates** a completed **GRI Content Index** (Excel) with page references

> **Input:** PDF sustainability report  
> **Output:** GRI mapping table (official template format)

---

## 3. Objectives

| # | Objective | Success metric |
|---|-----------|----------------|
| O1 | Automate PDF → GRI mapping | End-to-end pipeline runs without manual copy-paste |
| O2 | Provide page-level evidence | Each mapping includes page number + snippet |
| O3 | Use official GRI output format | Output matches `gri-content-index-template` structure |
| O4 | Demonstrate semantic ESG understanding | e.g. RE100 → energy/climate disclosures |
| O5 | Enable human audit | CSV mapping report for verification |

---

## 4. System overview

```
Upload PDF  →  Extract pages  →  Match GRI disclosures  →  Fill Excel  →  Download
     ↑              ↑                    ↑                      ↑
  Cathay 2022    pypdf              knowledge + AI         openpyxl
```

See [ARCHITECTURE.md](./ARCHITECTURE.md) for technical detail.

---

## 5. Scope

### In scope (MVP — current)

- GRI Content Index (“in accordance” sheet)  
- Cathay 2022 Sustainability Report as primary test case  
- Keyword + ESG knowledge base mapping  
- Optional OpenAI enhancement  
- Audit CSV export  

### Out of scope (phase 2)

- FSC indicator mapping (same architecture, different knowledge base)  
- Materiality assessment (GRI 3 topic selection)  
- Web UI / multi-tenant deployment  
- Regulatory filing submission  

---

## 6. Dataset & artifacts

| Artifact | Role |
|----------|------|
| `2022csrReport_EN.pdf` | Input report (Cathay, 202 pages) |
| `gri-content-index-template-2021-download.xlsx` | Official output template |
| `config/gri_disclosures_full.json` | 169 disclosure definitions |
| `config/esg_knowledge.json` | ESG concept synonyms |
| `Full set of GRI Standards - English/` | 42 official GRI Standard PDFs |
| `config/gri_standards_kb.json` | Parsed disclosure requirements (auto-built) |

---

## 7. Methodology

| Step | Method |
|------|--------|
| GRI knowledge | Parse official GRI Standard PDFs → `gri_standards_kb.json` |
| Document ingestion | Page-level text extraction (pypdf) |
| ESG understanding | GRI requirements + concept ontology; optional LLM |
| Compliance reasoning | Disclosure ↔ evidence matching with confidence score |
| Report generation | Template-preserving Excel write to LOCATION column |

---

## 8. Expected results

| Manual process | Automated system |
|----------------|------------------|
| Weeks | Minutes |
| Subjective search | Traceable page + snippet |
| Inconsistent indexing | Standardized GRI template |

**Demo narrative:** Upload Cathay PDF → run pipeline → open filled GRI index showing energy/emissions/governance rows with page 45, 52, etc.

---

## 9. Risks & mitigations

| Risk | Mitigation |
|------|------------|
| PDF extraction quality | Page-level validation; sample pages in demo |
| Wrong GRI mapping | CSV audit; human review; LLM optional |
| Over-claiming “in accordance” | Position as *draft* index for analyst review |
| API cost (LLM) | Default keyword mode; LLM only when needed |

---

## 10. Timeline (suggested)

| Week | Deliverable |
|------|-------------|
| 1–2 | Template analysis + PDF extractor + disclosure JSON |
| 3–4 | Mapper + Excel writer + demo on Cathay |
| 5 | LLM/RAG enhancement + evaluation |
| 6 | Final report, slides, live demo |

---

## 11. Contribution statement

This project demonstrates **Big Data + AI** applied to **ESG compliance automation**: large unstructured documents (PDF), structured standards (GRI), and automated tabular output (Excel) — not manual spreadsheet work.
