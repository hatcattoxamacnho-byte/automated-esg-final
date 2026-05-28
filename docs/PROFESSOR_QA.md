# Professor Q&A — Quick Answers

Use these verbatim or adapt for presentation / viva.

---

## “What is your system doing?”

> Our system automatically reads sustainability reports, identifies ESG-related disclosures, maps them to GRI standards, and generates an ESG compliance table with page references.

---

## “Is this just making an Excel file?”

No. Excel is only the **output format** (the official GRI Content Index template). The project is the **AI pipeline**:

- PDF document intelligence  
- ESG knowledge-based matching  
- Automated compliance table generation  

Making Excel by hand would be a clerical task; we automate what ESG analysts do for weeks.

---

## “What is the input and output?”

| | |
|---|---|
| **Input** | Sustainability report PDF (e.g. Cathay 2022, 202 pages) |
| **Output** | Filled GRI Content Index (`.xlsx`) + mapping audit (`.csv`) |

---

## “What does ‘Automated standards mapping table’ mean?”

It means building a table that links **each GRI disclosure** to **evidence in the report** (page numbers), without manual reading of every page.

Example:

| GRI Disclosure | Location (auto-filled) |
|----------------|------------------------|
| 302-4 Reduction of energy consumption | Report p. 45 — “joined RE100…” |
| 305-2 Scope 2 emissions | Report p. 88 — “Scope 2 GHG…” |

---

## “How does AI understand RE100?”

We use an **ESG knowledge base**: concepts like `renewable_energy` include aliases (RE100, clean energy, solar…). The mapper links report text to GRI disclosures (e.g. 302-x, 305-x). With `--llm`, a language model can reason over full sentences, not just keywords.

---

## “What technologies did you use?”

| Component | Technology |
|-----------|------------|
| PDF reading | Python, pypdf |
| Standards list | GRI template → JSON (169 disclosures) |
| Matching | Keyword + knowledge base; optional OpenAI |
| Excel output | openpyxl |
| Orchestration | Python pipeline script |

---

## “How do you evaluate accuracy?”

1. **Mapping report CSV** — every row has page, score, snippet  
2. **Manual spot-check** — professor picks 5 disclosures, we show PDF pages  
3. **Known cases** — RE100 should appear on energy/climate-related pages  

---

## “What is Big Data about this?”

- **Volume:** 200+ page unstructured PDFs  
- **Variety:** Free text + tables + ESG standards (structured)  
- **Velocity:** Batch pipeline; extensible to many reports  
- **Value:** Compliance automation at scale  

---

## “What if the mapping is wrong?”

The system produces a **draft** for human review — same as AI-assisted coding. Omission columns and material topics remain analyst responsibilities per GRI rules.

---

## “Can you add FSC?”

Yes — phase 2: duplicate the knowledge base (`fsc_indicators.json`) and output column mapping. Architecture is standard-agnostic.

---

## “Show me a 30-second demo.”

1. `python scripts/run_pipeline.py --demo`  
2. Open `data/output/gri-content-index-filled_*.xlsx`  
3. Show column **LOCATION** filled with `p. 45, 52…`  
4. Open PDF at that page — evidence visible  

---

## “Limitations?”

- PDF text extraction imperfect on scanned pages  
- Keyword mode may miss paraphrases (LLM helps)  
- Material topics (GRI 3) are company-specific — not fully automated  
- Not a substitute for external assurance  
