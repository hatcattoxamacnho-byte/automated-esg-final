#!/usr/bin/env python3
"""Streamlit UI: upload sustainability PDF → GRI Content Index Excel."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

from src.pipeline import run

st.set_page_config(
    page_title="ESG GRI Content Index Automation",
    page_icon="📊",
    layout="wide",
)

st.title("Automated ESG GRI Content Index System")
st.caption(
    "Reads sustainability reports, maps disclosures using official GRI Standards, "
    "and generates a GRI Content Index with page references."
)

col1, col2 = st.columns([2, 1])

with col1:
    uploaded = st.file_uploader(
        "Upload sustainability report (PDF)",
        type=["pdf"],
        help="Default: Cathay 2022 report in project folder",
    )

with col2:
    mode = st.radio("Mapping mode", ["GRI KB + Keywords", "LLM + GRI KB (needs API key)"])
    run_mode = st.radio("Scope", ["Demo (32 key disclosures)", "Full (169 disclosures)"])
    rebuild_kb = st.checkbox("Rebuild GRI Standards knowledge base", value=False)

default_pdf = ROOT / "2022csrReport_EN.pdf"
if uploaded:
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
    tmp.write(uploaded.read())
    tmp.close()
    pdf_path = Path(tmp.name)
    st.success(f"Using uploaded file: {uploaded.name}")
elif default_pdf.is_file():
    pdf_path = default_pdf
    st.info(f"Using default report: {default_pdf.name}")
else:
    st.error("Upload a PDF or place 2022csrReport_EN.pdf in the project folder.")
    st.stop()

demo_codes = None
if run_mode.startswith("Demo"):
    demo_path = ROOT / "config" / "demo_disclosures.json"
    demo_codes = json.loads(demo_path.read_text(encoding="utf-8"))

if st.button("Run pipeline", type="primary"):
    with st.spinner("Processing… (PDF extract → GRI map → Excel)"):
        try:
            stats = run(
                ROOT,
                pdf_path=pdf_path,
                use_llm=mode.startswith("LLM"),
                disclosure_codes=demo_codes,
                rebuild_kb=rebuild_kb,
            )
        except Exception as exc:
            st.exception(exc)
            st.stop()

    st.success("Pipeline completed.")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("PDF pages", stats.get("pages_in_pdf", "—"))
    m2.metric("Disclosures mapped", stats.get("total_mapped", "—"))
    m3.metric("Evidence found", stats.get("found", "—"))
    m4.metric("GRI KB entries", stats.get("gri_kb_disclosures", "—"))

    out_xlsx = Path(stats["output"])
    out_csv = Path(stats["mapping_report"])

    st.download_button(
        "Download GRI Content Index (Excel)",
        data=out_xlsx.read_bytes(),
        file_name=out_xlsx.name,
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    st.download_button(
        "Download mapping audit (CSV)",
        data=out_csv.read_bytes(),
        file_name=out_csv.name,
        mime="text/csv",
    )

    st.subheader("Sample mappings")
    import csv
    import io

    rows = list(csv.DictReader(io.StringIO(out_csv.read_text(encoding="utf-8"))))
    found_rows = [r for r in rows if r.get("found") == "True"][:15]
    if found_rows:
        st.dataframe(found_rows, use_container_width=True)

with st.expander("How it works"):
    st.markdown("""
1. **PDF extraction** — page-level text from your sustainability report  
2. **GRI Standards KB** — requirements parsed from official GRI PDFs in `Full set of GRI Standards - English`  
3. **Compliance mapping** — match report text to each GRI disclosure  
4. **Excel output** — fills **LOCATION** column in the official GRI Content Index template  
    """)
