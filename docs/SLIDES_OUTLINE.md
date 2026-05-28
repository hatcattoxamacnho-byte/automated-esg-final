# Slide Deck Outline — Team 5 ESG Automation

Use with `Automated ESG Scorecard System_Team 5(1).pptx` or create new slides from this outline.

---

## Slide 1 — Title

**Automated ESG Standards Mapping System**  
Team 5 | Big Data Final Project  
*From sustainability PDF to GRI compliance table in minutes*

---

## Slide 2 — The pain (before AI)

```
ESG analyst opens 202-page PDF
        ↓
Reads page by page
        ↓
Fills GRI Excel manually
        ↓
Weeks of work
```

Image: stack of PDF + empty GRI template.

---

## Slide 3 — What we build (one sentence)

> AI reads the report → maps ESG standards → generates GRI Content Index with page numbers.

---

## Slide 4 — Input / Output

| Input | Output |
|-------|--------|
| Cathay Sustainability Report 2022 (PDF) | GRI Content Index (Excel) |
| ESG knowledge base | Mapping audit (CSV) |

Show actual filenames from project folder.

---

## Slide 5 — Architecture diagram

Use diagram from [ARCHITECTURE.md](./ARCHITECTURE.md):

PDF → Extract → Map (AI + KB) → Excel

---

## Slide 6 — Example: RE100

**PDF text:**  
“Cathay joined RE100 and committed to renewable energy transition.” (p. 45)

**AI understands:** renewable energy, climate commitment

**Maps to:** GRI 302-x / 305-x / strategy disclosure

**Excel LOCATION:** `Report 2022, p. 45 — "…RE100…"`

---

## Slide 7 — GRI template is NOT the product

- Template = **official output format** (GRI Requirement 7)  
- Product = **automation pipeline**  
- Key column: **LOCATION** (page reference)

Mini-table from [GRI_TEMPLATE_ANALYSIS.md](./GRI_TEMPLATE_ANALYSIS.md).

---

## Slide 8 — Tech stack

Python | pypdf | openpyxl | ESG JSON knowledge | optional OpenAI

---

## Slide 9 — Live demo script

1. Run: `python scripts/run_pipeline.py --demo`  
2. Show terminal: 202 pages, 40 disclosures mapped  
3. Open output Excel → column C  
4. Open PDF at cited page  

**Backup:** screenshot of filled row + PDF page.

---

## Slide 10 — Evaluation

- Spot-check 5 disclosures  
- CSV audit trail (page, score, snippet)  
- RE100 / emissions / governance test cases  

---

## Slide 11 — Limitations & ethics

- Draft for human review  
- Not replacing auditor  
- Transparency via snippets  

---

## Slide 12 — Future work

- FSC indicators  
- RAG + embeddings  
- Streamlit upload UI  
- Multi-company batch  

---

## Slide 13 — Q&A

**Prepared answer:**  
*“Our system automatically reads sustainability reports, identifies ESG-related disclosures, maps them to GRI standards, and generates a compliance table with page references.”*

See [PROFESSOR_QA.md](./PROFESSOR_QA.md).

---

## Speaker notes (30 sec pitch)

“Companies publish 200-page sustainability reports. Analysts must fill a GRI index with hundreds of rows and page numbers. We built a pipeline that reads the PDF, uses an ESG knowledge base to match GRI disclosures, and fills the official Excel template — turning weeks of manual work into a few minutes, with evidence snippets for audit.”
