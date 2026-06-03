#!/usr/bin/env python3

from __future__ import annotations

import csv
import io
import json
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

from src.excel_writer import fill_template, write_mapping_report
from src.pdf_extractor import extract_pages
from src.mapper import map_all
from src.pipeline import ensure_gri_standards_kb, load_disclosures, load_settings
from src.section_eval_service import detect_year, evaluate_report, llm_key_status, predict_report

_SECTION_METHOD_LABELS = {
    "section": "BM25 + embedding (non-LLM)",
    "section_llm": "RAG + LLM (DeepSeek)",
    "section_lc_deepseek": "Long-context (DeepSeek)",
    "section_lc_gemini": "Long-context (Gemini)",
    "section_lc_openai": "Long-context (OpenAI)",
}

st.set_page_config(
    page_title="ESG GRI Automation",
    page_icon="📊",
    layout="wide",
)

st.markdown("""
<style>
  #MainMenu, header, footer { visibility: hidden; }
  .block-container {
    padding-top: 2rem;
    padding-left: 3rem;
    padding-right: 3rem;
    overflow-x: hidden;
  }
  .block-container * { box-sizing: border-box; }

  .hero-title {
    font-size: 2.2rem; font-weight: 800;
    color: #1a1a2e; text-align: center; margin-bottom: 0.2rem;
  }
  .hero-sub {
    font-size: 1rem; color: #555;
    text-align: center; margin-bottom: 2.5rem;
  }

  .badge {
    display: inline-block;
    background: #eef2ff; color: #4f46e5;
    font-size: 0.75rem; font-weight: 600;
    padding: 3px 10px; border-radius: 999px;
    margin-bottom: 1.2rem;
  }

  div[data-testid="stButton"] > button[kind="primary"] {
    width: 100%; height: 3.2rem;
    font-size: 1.05rem; font-weight: 700;
    border-radius: 12px;
    background: linear-gradient(135deg, #4f46e5, #7c3aed);
    border: none; color: white; margin-top: 1.2rem;
  }
  div[data-testid="stButton"] > button[kind="primary"]:hover { opacity: .92; }
  div[data-testid="stButton"] > button[kind="primary"]:disabled {
    background: #d1d5db;
    color: #9ca3af;
    cursor: not-allowed;
    opacity: 1;
  }

  div[data-testid="stButton"] > button[kind="secondary"] {
    width: 100%; height: 3.2rem;
    font-size: 1.05rem; font-weight: 700;
    border-radius: 12px;
    background: linear-gradient(135deg, #10b981, #059669);
    border: none; color: white;
    margin-top: 1.2rem;
  }
  div[data-testid="stButton"] > button[kind="secondary"]:hover { opacity: .9; }

  /* Cancel button: red only when proc-banner is on screen */
  body:has(.proc-banner) div[data-testid="stButton"] > button[kind="secondary"] {
    background: #ef4444;
    margin-top: 0.6rem;
    height: 2.8rem;
  }
  body:has(.proc-banner) div[data-testid="stButton"] > button[kind="secondary"]:hover {
    background: #dc2626; opacity: 1;
  }

  /* Ghost upload elements on processing page: visible but fully disabled */
  body:has(.proc-banner) [data-testid="stFileUploader"],
  body:has(.proc-banner) [data-testid="stFileUploaderDropzone"],
  body:has(.proc-banner) [data-testid="stAlert"],
  body:has(.proc-banner) .stSuccess,
  body:has(.proc-banner) .stInfo,
  body:has(.proc-banner) .stWarning {
    pointer-events: none !important;
    user-select: none !important;
    opacity: 0.25 !important;
    cursor: not-allowed !important;
  }

  .metric-row { display: flex; gap: 1rem; margin: 1.5rem 0; }
  .metric-card {
    flex: 1; background: #f7f9fc;
    border-radius: 14px; padding: 1.2rem 1rem; text-align: center;
  }
  .metric-card .num { font-size: 2rem; font-weight: 800; color: #4f46e5; }
  .metric-card .lbl { font-size: 0.78rem; color: #666; margin-top: 2px; }

  .steps {
    display: flex; justify-content: center; gap: 0.5rem;
    margin-bottom: 2.5rem; font-size: 0.82rem;
    color: #aaa; font-weight: 600;
  }
  .steps .active { color: #4f46e5; }
  .steps .done   { color: #10b981; }
  .steps .dot {
    width: 8px; height: 8px; border-radius: 50%;
    background: #ddd; display: inline-block;
    margin: 0 2px; vertical-align: middle;
  }
  .steps .dot.on { background: #4f46e5; }
  .steps .dot.ok { background: #10b981; }

  .proc-banner {
    background: linear-gradient(135deg, #4f46e5 0%, #7c3aed 100%);
    border-radius: 20px;
    padding: 3rem 2rem 2.5rem;
    text-align: center;
    margin-bottom: 2rem;
    color: white;
  }
  .proc-banner .proc-title { font-size: 1.6rem; font-weight: 800; margin-bottom: 0.3rem; }
  .proc-banner .proc-sub   { font-size: 0.95rem; opacity: 0.8; }

  @keyframes spin { to { transform: rotate(360deg); } }
  .spin-ring {
    width: 56px; height: 56px;
    border: 5px solid rgba(255,255,255,0.3);
    border-top-color: white;
    border-radius: 50%;
    animation: spin 0.9s linear infinite;
    margin: 0 auto 1.4rem;
  }

  @keyframes pulse { 0%,80%,100%{transform:scale(0)} 40%{transform:scale(1)} }
  .dots { display:flex; justify-content:center; gap:8px; margin-top:1rem; }
  .dots span {
    width:10px; height:10px; border-radius:50%;
    background:rgba(255,255,255,0.7);
    animation: pulse 1.4s infinite ease-in-out both;
  }
  .dots span:nth-child(1){ animation-delay:-.32s; }
  .dots span:nth-child(2){ animation-delay:-.16s; }

  .divider { border: none; border-top: 1px solid #e8ecf4; margin: 1.5rem 0; }
</style>
""", unsafe_allow_html=True)

# ── session state ──────────────────────────────────────────────────────────────
for key, default in [
    ("page", "upload"),
    ("stats", None),
    ("pdf_name", None),
    ("pipeline_params", None),
    ("submitting", False),
]:
    if key not in st.session_state:
        st.session_state[key] = default

_CODE_RE = re.compile(r"^(\d+-\d+|\d{3}-\d+)\b")
_GRI_RE  = re.compile(r"^GRI \d+")


@st.cache_data
def _template_topic_order(template_path: str) -> list[tuple[str | None, str]]:
    """Return ordered [(topic_name, disclosure_code)] from the GRI template."""
    import openpyxl
    wb = openpyxl.load_workbook(template_path)
    ws = wb["1. Content index in accordance"]
    result: list[tuple[str | None, str]] = []
    current_topic: str | None = None
    for row in ws.iter_rows(min_row=9):
        a = str(row[0].value or "").strip()
        b = str(row[1].value or "").strip()
        if a and not _GRI_RE.match(a):
            raw = a.split("[")[0].strip()
            if raw and not raw.lower().startswith("material topics"):
                current_topic = raw
        m = _CODE_RE.match(b)
        if m:
            result.append((current_topic, m.group(1)))
    wb.close()
    return result


def step_indicator(active: int):
    labels = ["Upload", "Processing", "Results"]
    html = '<div class="steps">'
    for i, s in enumerate(labels, 1):
        if i < active:
            cls, dot = "done", "dot ok"
        elif i == active:
            cls, dot = "active", "dot on"
        else:
            cls, dot = "", "dot"
        html += f'<span class="{cls}">{s}</span>'
        if i < len(labels):
            html += f'<span class="{dot}"></span>'
    html += "</div>"
    st.markdown(html, unsafe_allow_html=True)


_slot = st.empty()

# ══════════════════════════════════════════════════════════════════════════════
# PAGE 1 — UPLOAD
# ══════════════════════════════════════════════════════════════════════════════
if st.session_state.page == "upload":
    if st.session_state.submitting:
        _slot.empty()
        st.session_state.submitting = False
        st.session_state.page = "processing"
        st.rerun()

    with _slot.container():
        _, center, _ = st.columns([1, 2, 1])
        with center:
            step_indicator(1)

            st.markdown('<div class="hero-title">ESG GRI Content Index</div>', unsafe_allow_html=True)
            st.markdown(
                "<div class='hero-sub'>Upload your sustainability report — we'll map it to GRI standards automatically.</div>",
                unsafe_allow_html=True,
            )

            st.markdown('<span class="badge">PDF supported</span>', unsafe_allow_html=True)

            uploaded = st.file_uploader(
                "Drop your PDF here or click to browse",
                type=["pdf"],
                label_visibility="collapsed",
            )

            if uploaded:
                st.success(f"**{uploaded.name}** ready to process.")
                pdf_name = uploaded.name
            else:
                pdf_name = None

            st.markdown('<hr class="divider">', unsafe_allow_html=True)

            with st.expander("Advanced options", expanded=True):
                mode = st.radio(
                    "Mapping mode",
                    ["GRI KB + Keywords", "LLM + GRI KB (needs API key)",
                     "Section locator",
                     "Section locator + RAG (DeepSeek)",
                     "Section locator + Long-context (DeepSeek)",
                     "Section locator + Long-context (Gemini)",
                     "Section locator + Long-context (OpenAI)"],
                    horizontal=True,
                )
                if mode.startswith("Section"):
                    # Scope / KB-rebuild don't apply to the section locator.
                    st.caption("Section locator covers the full GRI catalogue and uses the "
                               "existing knowledge base — Scope and KB-rebuild don't apply.")
                    scope = "Full (169 disclosures)"
                    rebuild_kb = False
                else:
                    scope = st.radio(
                        "Scope",
                        ["Demo (32 key disclosures)", "Full (169 disclosures)"],
                        horizontal=True,
                    )
                    rebuild_kb = st.checkbox("Rebuild GRI Standards knowledge base", value=False)

            def _launch(params: dict, name: str):
                st.session_state.pipeline_params = params
                st.session_state.pdf_name = name
                st.session_state.submitting = True
                st.rerun()

            def _method_of(m: str) -> str:
                if m.startswith("Section"):
                    if "Long-context" in m:
                        if "Gemini" in m:
                            return "section_lc_gemini"
                        if "OpenAI" in m:
                            return "section_lc_openai"
                        return "section_lc_deepseek"
                    if "RAG" in m or "LLM" in m:
                        return "section_llm"
                    return "section"
                return "llm" if m.startswith("LLM") else "keyword"

            if st.button("Process report →", type="primary",
                         disabled=(pdf_name is None), use_container_width=True):
                if uploaded:
                    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
                    tmp.write(uploaded.read())
                    tmp.close()
                    pdf_path_str = tmp.name
                else:
                    pdf_path_str = ""

                demo_codes = None
                if scope.startswith("Demo"):
                    demo_path = ROOT / "config" / "demo_disclosures.json"
                    demo_codes = json.loads(demo_path.read_text(encoding="utf-8"))

                _launch({
                    "method": _method_of(mode),
                    "pdf_path": pdf_path_str,
                    "use_llm": mode.startswith("LLM"),
                    "demo_codes": demo_codes,
                    "rebuild_kb": rebuild_kb,
                }, pdf_name)

            # Sample reports that ship with a ground-truth file (2022-2024):
            # the section locator runs and its F1 is computed instantly.
            st.markdown('<hr class="divider">', unsafe_allow_html=True)
            st.markdown(
                "<div style='font-size:0.85rem;color:#555;font-weight:600;margin-bottom:.5rem;'>"
                "🎯 Section locator — try a sample report (has ground truth, so F1 is shown)</div>",
                unsafe_allow_html=True,
            )
            sample_method = _method_of(mode) if mode.startswith("Section") else "section"
            st.caption(f"Samples run with: **{_SECTION_METHOD_LABELS.get(sample_method, sample_method)}** "
                       "(matches the selected Section-locator mode).")
            sc = st.columns(3)
            for col, yr in zip(sc, ["2022", "2023", "2024"]):
                if col.button(f"{yr} Cathay report", key=f"sample_{yr}",
                              use_container_width=True):
                    _launch({
                        "method": sample_method, "is_sample": True,
                        "pdf_path": str(ROOT / "data" / "reports" / f"{yr}_Cathay_ESG_Report.pdf"),
                        "use_llm": sample_method == "section_llm",
                        "demo_codes": None, "rebuild_kb": False,
                    }, f"{yr}_Cathay_ESG_Report.pdf")

# ══════════════════════════════════════════════════════════════════════════════
# PAGE 2 — PROCESSING
# ══════════════════════════════════════════════════════════════════════════════
elif st.session_state.page == "processing":
    with _slot.container():
        _, center, _ = st.columns([1, 2, 1])
        with center:
            step_indicator(2)

            pdf_name = st.session_state.pdf_name
            st.markdown(f"""
            <div class="proc-banner">
              <div class="spin-ring"></div>
              <div class="proc-title">Analyzing your report…</div>
              <div class="proc-sub">{pdf_name}</div>
              <div class="dots"><span></span><span></span><span></span></div>
            </div>
            """, unsafe_allow_html=True)

            params     = st.session_state.pipeline_params
            pdf_path   = Path(params["pdf_path"])
            use_llm    = params["use_llm"]
            demo_codes = params["demo_codes"]
            rebuild_kb = params["rebuild_kb"]
            method     = params.get("method", "keyword")

            settings     = load_settings(ROOT)
            paths        = settings["paths"]
            pipeline_cfg = settings["pipeline"]
            org          = settings["organization"]

            output_dir       = ROOT / paths["output_dir"]
            disclosures_path = ROOT / paths["disclosures"]
            knowledge_path   = ROOT / paths["knowledge"]
            template_path    = ROOT / paths["template"]
            kb_path          = ROOT / paths["gri_standards_kb"]

            if rebuild_kb and method != "section" and kb_path.is_file():
                kb_path.unlink()

            timestamp   = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_xlsx = output_dir / f"gri-content-index-filled_{timestamp}.xlsx"
            output_csv  = output_dir / f"mapping_report_{timestamp}.csv"

            if st.button("✕  Cancel", type="secondary", use_container_width=True):
                st.session_state.page            = "upload"
                st.session_state.pipeline_params = None
                st.session_state.submitting      = False
                st.rerun()

            # LLM modes require an API key — show an explicit error instead of
            # silently falling back to the non-LLM method.
            _key_ok, _prov, _env = llm_key_status(method)
            if not _key_ok:
                st.error(f"🔑 {_prov} API key not found. Add **{_env}** to your "
                         f"`.env` file (see `.env.example`), then process again.")
                if st.button("← Back to upload", use_container_width=True):
                    st.session_state.page            = "upload"
                    st.session_state.pipeline_params = None
                    st.session_state.submitting      = False
                    st.rerun()
                st.stop()

            try:
                with st.status("Extracting text from PDF…", expanded=True) as s:
                    pages = extract_pages(pdf_path)
                    s.update(label=f"PDF extracted — {len(pages)} pages", state="complete")

                if method in ("section", "section_llm", "section_lc_deepseek", "section_lc_gemini", "section_lc_openai"):
                    # ── Section locator: hybrid / RAG+LLM / long-context (DeepSeek|Gemini) ──
                    label = _SECTION_METHOD_LABELS[method]
                    if params.get("is_sample"):
                        # Sample report: ground truth exists → compute F1.
                        year = detect_year(st.session_state.pdf_name)
                        with st.status(f"Section locator ({label}) + F1…",
                                       expanded=True) as s:
                            ev = evaluate_report(pages, year, ROOT, method=method)
                            s.update(label=f"Section F1 = {ev['section']['f1']:.3f} "
                                           f"(vs {year} ground truth, {label})", state="complete")
                        stats = {"mode": "section", "pages_in_pdf": len(pages),
                                 "year": year, "section_eval": ev}
                        preds_for_excel = ev.get("predictions", [])
                    else:
                        # Custom upload: no ground truth → predictions only, no F1.
                        with st.status(f"Building section map + locating GRI disclosures ({label})…",
                                       expanded=True) as s:
                            res = predict_report(pdf_path, pages, ROOT, method=method)
                            s.update(label=f"Located {res['n_disclosures']} disclosures "
                                           f"across {res['n_sections']} sections",
                                     state="complete")
                        stats = {"mode": "section", "pages_in_pdf": len(pages),
                                 "section_eval": None, "predictions": res["predictions"],
                                 "n_sections": res["n_sections"]}
                        preds_for_excel = res["predictions"]

                    # Fill 2021 Excel template with section predictions
                    with st.status("Filling 2021 Excel template…", expanded=True) as s:
                        from src.excel_writer_2021 import fill_template_2021
                        from src.mapper import MappingResult as _MR
                        template_2021 = ROOT / "gri-content-index-template-2021-download.xlsx"
                        output_xlsx_2021 = output_dir / f"gri-content-index-2021-filled_{timestamp}.xlsx"
                        if template_2021.exists() and preds_for_excel:
                            _mappings = [
                                _MR(
                                    code=p["code"],
                                    title=p.get("title", ""),
                                    standard=p.get("standard"),
                                    found=bool(p.get("pages")),
                                    pages=p.get("pages", []),
                                    score=p.get("score", 0.0),
                                    evidence_snippet=", ".join(p.get("sections", [])),
                                    method="section",
                                )
                                for p in preds_for_excel
                            ]
                            fill_template_2021(
                                template_2021, output_xlsx_2021, _mappings,
                                org_name=org["name"],
                                reporting_period=org["reporting_period"],
                            )
                            stats["output_2021"] = str(output_xlsx_2021)
                            s.update(label="2021 Excel ready", state="complete")
                        else:
                            s.update(label="2021 template not found — skipped", state="error")

                else:
                    # ── EXISTING method (unchanged): GRI KB / LLM keyword mapping ──
                    with st.status("Loading GRI Standards knowledge base…", expanded=True) as s:
                        gri_kb = ensure_gri_standards_kb(ROOT, settings)
                        s.update(label=f"GRI Standards KB — {len(gri_kb)} entries loaded", state="complete")

                    with st.status("Mapping disclosures to report content…", expanded=True) as s:
                        all_disclosures = load_disclosures(disclosures_path)
                        if demo_codes:
                            code_set    = set(demo_codes)
                            disclosures = [d for d in all_disclosures if d["code"] in code_set]
                        else:
                            disclosures = all_disclosures

                        with knowledge_path.open(encoding="utf-8") as f:
                            knowledge = json.load(f)

                        limit = pipeline_cfg.get("max_disclosures")
                        mappings = map_all(
                            disclosures, pages, knowledge, gri_kb,
                            use_llm=use_llm,
                            min_score=pipeline_cfg.get("min_score", 0.12),
                            max_pages=pipeline_cfg.get("max_pages_per_disclosure", 3),
                            limit=limit if not demo_codes else None,
                        )
                        found = sum(1 for m in mappings if m.found)
                        s.update(
                            label=f"Mapped {len(mappings)} disclosures — {found} with evidence",
                            state="complete",
                        )

                    with st.status("Generating Excel output…", expanded=True) as s:
                        from src.excel_writer_2021 import fill_template_2021
                        write_mapping_report(mappings, output_csv)
                        stats = fill_template(
                            template_path, output_xlsx, mappings,
                            sheet_name=pipeline_cfg["sheet_name"],
                            org_name=org["name"],
                            reporting_period=org["reporting_period"],
                        )
                        # Also fill the 2021 template
                        template_2021 = ROOT / "gri-content-index-template-2021-download.xlsx"
                        output_xlsx_2021 = output_dir / f"gri-content-index-2021-filled_{timestamp}.xlsx"
                        if template_2021.exists():
                            fill_template_2021(
                                template_2021, output_xlsx_2021, mappings,
                                org_name=org["name"],
                                reporting_period=org["reporting_period"],
                            )
                            stats["output_2021"] = str(output_xlsx_2021)
                        stats["mode"]               = "keyword"
                        stats["mapping_report"]     = str(output_csv)
                        stats["pages_in_pdf"]       = len(pages)
                        stats["gri_kb_disclosures"] = len(gri_kb)
                        stats["found"]              = found
                        stats["not_found"]          = sum(1 for m in mappings if not m.found)
                        s.update(label="Excel file ready", state="complete")

            except Exception as exc:
                st.exception(exc)
                if st.button("← Back to upload"):
                    st.session_state.page = "upload"
                    st.rerun()
                st.stop()

            st.session_state.stats = stats
            st.session_state.page  = "results"
            st.rerun()

# ══════════════════════════════════════════════════════════════════════════════
# PAGE 3 — RESULTS
# ══════════════════════════════════════════════════════════════════════════════
elif st.session_state.page == "results":
    with _slot.container():
        stats    = st.session_state.stats
        pdf_name = st.session_state.pdf_name

        # ── NEW method results: section F1 vs ground truth ──────────────────────
        if stats.get("mode") == "section":
            ev = stats.get("section_eval")
            step_indicator(3)
            st.markdown('<div class="hero-title">Done! 🎯</div>', unsafe_allow_html=True)
            st.markdown(
                f"<div class='hero-sub'>Non-LLM section locator — <strong>{pdf_name}</strong></div>",
                unsafe_allow_html=True,
            )

            if not ev:
                # Custom upload (no ground truth): show predictions only, no F1.
                preds = stats.get("predictions") or []
                c1, c2 = st.columns(2)
                c1.markdown(f'<div class="metric-card"><div class="num">{stats.get("pages_in_pdf","—")}</div>'
                            f'<div class="lbl">PDF pages</div></div>', unsafe_allow_html=True)
                located = sum(1 for p in preds if p["sections"])
                c2.markdown(f'<div class="metric-card"><div class="num">{located}/{len(preds)}</div>'
                            f'<div class="lbl">Disclosures located</div></div>', unsafe_allow_html=True)

                st.markdown('<hr class="divider">', unsafe_allow_html=True)
                st.markdown("#### Predicted GRI → section locations")
                st.caption("No ground truth for this report, so no F1 — predictions only.")
                rows = ""
                for p in preds:
                    secs = ", ".join(p["sections"]) or "—"
                    pgs  = ", ".join(str(x) for x in p["pages"]) or "—"
                    rows += (f'<tr style="border-bottom:1px solid #edf0f7;">'
                             f'<td style="padding:7px 10px;font-weight:700;color:#4f46e5;white-space:nowrap;">{p["code"]}</td>'
                             f'<td style="padding:7px 10px;font-size:0.82rem;">{p.get("title","")}</td>'
                             f'<td style="padding:7px 10px;font-size:0.82rem;color:#555;">{secs}</td>'
                             f'<td style="padding:7px 10px;font-size:0.82rem;color:#555;white-space:nowrap;">{pgs}</td></tr>')
                st.markdown(
                    f'<div style="border-radius:14px;border:1px solid #e8ecf4;overflow:hidden;">'
                    f'<div style="overflow-y:auto;max-height:calc(100vh - 320px);">'
                    f'<table style="width:100%;border-collapse:collapse;">'
                    f'<thead><tr style="background:#eef2ff;position:sticky;top:0;">'
                    f'<th style="padding:9px 10px;text-align:left;color:#4f46e5;font-size:0.72rem;text-transform:uppercase;">Code</th>'
                    f'<th style="padding:9px 10px;text-align:left;color:#4f46e5;font-size:0.72rem;text-transform:uppercase;">Disclosure</th>'
                    f'<th style="padding:9px 10px;text-align:left;color:#4f46e5;font-size:0.72rem;text-transform:uppercase;">Predicted section(s)</th>'
                    f'<th style="padding:9px 10px;text-align:left;color:#4f46e5;font-size:0.72rem;text-transform:uppercase;">Page(s)</th>'
                    f'</tr></thead><tbody>{rows}</tbody></table></div></div>',
                    unsafe_allow_html=True,
                )
                st.markdown('<hr class="divider">', unsafe_allow_html=True)
                _out2021 = stats.get("output_2021")
                if _out2021 and Path(_out2021).exists():
                    st.download_button(
                        "⬇ GRI Content Index 2021 (Excel)",
                        data=Path(_out2021).read_bytes(),
                        file_name=Path(_out2021).name,
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        use_container_width=True,
                    )
                st.download_button(
                    "⬇ Predictions (JSON)",
                    data=json.dumps(preds, ensure_ascii=False, indent=2),
                    file_name="section_predictions.json",
                    mime="application/json", use_container_width=True,
                )
                if st.button("↩  Process another report", type="secondary", use_container_width=True):
                    st.session_state.page = "upload"
                    st.session_state.stats = None
                    st.session_state.pdf_name = None
                    st.session_state.pipeline_params = None
                    st.rerun()
                st.stop()

            sec, pg = ev["section"], ev["page"]
            cards = st.columns(4)
            for col, (num, lbl) in zip(cards, [
                (f"{sec['f1']:.2f}", "Section F1"), (f"{sec['precision']:.2f}", "Precision"),
                (f"{sec['recall']:.2f}", "Recall"), (f"{pg['f1']:.2f}", "Page F1 (±1)"),
            ]):
                col.markdown(f'<div class="metric-card"><div class="num">{num}</div>'
                             f'<div class="lbl">{lbl}</div></div>', unsafe_allow_html=True)
            cards2 = st.columns(3)
            for col, (num, lbl) in zip(cards2, [
                (stats.get("pages_in_pdf", "—"), "PDF pages"),
                (ev["n_disclosures"], "Disclosures scored"),
                (ev.get("n_sections", "—"), "Candidate sections"),
            ]):
                col.markdown(f'<div class="metric-card"><div class="num">{num}</div>'
                             f'<div class="lbl">{lbl}</div></div>', unsafe_allow_html=True)

            st.markdown('<hr class="divider">', unsafe_allow_html=True)
            st.markdown("#### Predicted vs ground-truth sections")
            rows = ""
            for d in ev["details"]:
                hit = "✓" if d["hit"] else "✗"
                hc  = "#10b981" if d["hit"] else "#ef4444"
                gtv = ", ".join(d["gt_sections"]) or "—"
                pdv = ", ".join(d["pred_sections"]) or "—"
                rows += (f'<tr style="border-bottom:1px solid #edf0f7;">'
                         f'<td style="padding:7px 10px;font-weight:700;color:#4f46e5;white-space:nowrap;">{d["code"]}</td>'
                         f'<td style="padding:7px 10px;font-size:0.82rem;">{pdv}</td>'
                         f'<td style="padding:7px 10px;font-size:0.82rem;color:#555;">{gtv}</td>'
                         f'<td style="padding:7px 10px;text-align:center;color:{hc};font-weight:800;">{hit}</td></tr>')
            st.markdown(
                f'<div style="border-radius:14px;border:1px solid #e8ecf4;overflow:hidden;">'
                f'<div style="overflow-y:auto;max-height:calc(100vh - 380px);">'
                f'<table style="width:100%;border-collapse:collapse;">'
                f'<thead><tr style="background:#eef2ff;position:sticky;top:0;">'
                f'<th style="padding:9px 10px;text-align:left;color:#4f46e5;font-size:0.72rem;text-transform:uppercase;">Code</th>'
                f'<th style="padding:9px 10px;text-align:left;color:#4f46e5;font-size:0.72rem;text-transform:uppercase;">Predicted section(s)</th>'
                f'<th style="padding:9px 10px;text-align:left;color:#4f46e5;font-size:0.72rem;text-transform:uppercase;">Ground-truth section(s)</th>'
                f'<th style="padding:9px 10px;color:#4f46e5;font-size:0.72rem;text-transform:uppercase;">Hit</th>'
                f'</tr></thead><tbody>{rows}</tbody></table></div></div>',
                unsafe_allow_html=True,
            )

            st.markdown('<hr class="divider">', unsafe_allow_html=True)
            _out2021 = stats.get("output_2021")
            if _out2021 and Path(_out2021).exists():
                st.download_button(
                    "⬇ GRI Content Index 2021 (Excel)",
                    data=Path(_out2021).read_bytes(),
                    file_name=Path(_out2021).name,
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                )
            st.download_button(
                "⬇ Evaluation detail (JSON)",
                data=json.dumps(ev, ensure_ascii=False, indent=2),
                file_name=f"section_eval_{stats.get('year', 'report')}.json",
                mime="application/json", use_container_width=True,
            )
            if st.button("↩  Process another report", type="secondary", use_container_width=True):
                st.session_state.page = "upload"
                st.session_state.stats = None
                st.session_state.pdf_name = None
                st.session_state.pipeline_params = None
                st.rerun()
            st.stop()

        out_xlsx = Path(stats["output"])
        out_csv  = Path(stats["mapping_report"])

        found = stats.get("found", 0)
        total = stats.get("total_mapped", 0)
        pages = stats.get("pages_in_pdf", "—")
        pct   = round(found / total * 100) if total else 0

        left, right = st.columns([5, 7], gap="large")

        with left:
            step_indicator(3)

            st.markdown('<div class="hero-title">Done! 🎉</div>', unsafe_allow_html=True)
            st.markdown(
                f"<div class='hero-sub'>GRI Content Index for <strong>{pdf_name}</strong></div>",
                unsafe_allow_html=True,
            )

            r1a, r1b = st.columns(2)
            r2a, r2b = st.columns(2)
            for col, num, lbl in [
                (r1a, pages, "PDF pages"),
                (r1b, total, "Disclosures mapped"),
                (r2a, found, "Evidence found"),
                (r2b, f"{pct}%", "Coverage"),
            ]:
                col.markdown(f"""
                <div class="metric-card">
                  <div class="num">{num}</div>
                  <div class="lbl">{lbl}</div>
                </div>""", unsafe_allow_html=True)

            ev = stats.get("section_eval")
            if ev:
                sec, pg = ev["section"], ev["page"]
                st.markdown(f"""
                <div style="background:#0f2a4a; border-radius:14px; padding:1.1rem 1.2rem;
                            margin-top:1.2rem; color:#fff;">
                  <div style="font-size:0.74rem; letter-spacing:.06em; text-transform:uppercase;
                              color:#93c5fd; font-weight:700; margin-bottom:.5rem;">
                    Non-LLM accuracy vs {ev['year']} ground truth
                  </div>
                  <div style="display:flex; gap:1rem; text-align:center;">
                    <div style="flex:1;">
                      <div style="font-size:2rem; font-weight:800;">{sec['f1']:.2f}</div>
                      <div style="font-size:0.72rem; opacity:.8;">Section F1</div>
                    </div>
                    <div style="flex:1;">
                      <div style="font-size:1.3rem; font-weight:700;">{sec['precision']:.2f}</div>
                      <div style="font-size:0.72rem; opacity:.8;">Precision</div>
                    </div>
                    <div style="flex:1;">
                      <div style="font-size:1.3rem; font-weight:700;">{sec['recall']:.2f}</div>
                      <div style="font-size:0.72rem; opacity:.8;">Recall</div>
                    </div>
                    <div style="flex:1;">
                      <div style="font-size:1.3rem; font-weight:700;">{pg['f1']:.2f}</div>
                      <div style="font-size:0.72rem; opacity:.8;">Page F1 (±1)</div>
                    </div>
                  </div>
                </div>""", unsafe_allow_html=True)

            st.markdown('<hr class="divider">', unsafe_allow_html=True)

            st.download_button(
                "⬇ GRI Content Index (Excel)",
                data=out_xlsx.read_bytes(),
                file_name=out_xlsx.name,
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )
            out_xlsx_2021_str = stats.get("output_2021")
            if out_xlsx_2021_str:
                out_xlsx_2021 = Path(out_xlsx_2021_str)
                if out_xlsx_2021.exists():
                    st.download_button(
                        "⬇ GRI Content Index 2021 Template (Excel)",
                        data=out_xlsx_2021.read_bytes(),
                        file_name=out_xlsx_2021.name,
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        use_container_width=True,
                    )
            st.download_button(
                "⬇ Mapping audit (CSV)",
                data=out_csv.read_bytes(),
                file_name=out_csv.name,
                mime="text/csv",
                use_container_width=True,
            )

            st.markdown('<hr class="divider">', unsafe_allow_html=True)

            if st.button("↩  Process another report", type="secondary", use_container_width=True):
                st.session_state.page            = "upload"
                st.session_state.stats           = None
                st.session_state.pdf_name        = None
                st.session_state.pipeline_params = None
                st.rerun()

        with right:
            st.markdown("#### Sample mappings")
            all_rows = list(csv.DictReader(io.StringIO(out_csv.read_text(encoding="utf-8"))))

            _settings      = load_settings(ROOT)
            _template_path = ROOT / _settings["paths"]["template"]
            topic_order    = _template_topic_order(str(_template_path))

            # Match each CSV row (pipeline order) to its template topic
            tmpl_idx = 0
            rows_with_meta = []
            for r in all_rows:
                code = r.get("code", "")
                while tmpl_idx < len(topic_order) and topic_order[tmpl_idx][1] != code:
                    tmpl_idx += 1
                topic = topic_order[tmpl_idx][0] if tmpl_idx < len(topic_order) else None
                rows_with_meta.append((topic, r))
                tmpl_idx += 1

            found_rows = [(topic, r) for topic, r in rows_with_meta
                         if r.get("found") == "True"]

            def _section(code: str) -> str:
                return "General Disclosures" if re.match(r"^2-\d+$", code) else "Material Topics"

            if found_rows:
                tbody = ""
                current_section = "__NONE__"
                current_topic   = "__NONE__"
                row_idx = 0
                for topic, r in found_rows:
                    code  = r.get("code", "")
                    title = r.get("title", "")
                    pg    = r.get("pages", "").replace("|", ", ")
                    try:
                        score = f'{float(r.get("score", 0)):.0%}'
                    except ValueError:
                        score = r.get("score", "")

                    section = _section(code)

                    if section != current_section:
                        current_section = section
                        current_topic   = "__NONE__"
                        tbody += f"""
                        <tr>
                          <td colspan="4" style="padding:10px 14px; background:#0f2a4a;
                            color:#fff; font-size:0.82rem; font-weight:800;
                            letter-spacing:.06em; text-transform:uppercase;">{section}</td>
                        </tr>"""
                        row_idx = 0

                    if section == "Material Topics" and topic and topic != current_topic:
                        current_topic = topic
                        tbody += f"""
                        <tr>
                          <td colspan="4" style="padding:7px 20px; background:#1e3a5f;
                            color:#93c5fd; font-size:0.75rem; font-weight:700;
                            letter-spacing:.04em;">▸ {topic}</td>
                        </tr>"""
                        row_idx = 0

                    bg = "#f7f9fc" if row_idx % 2 == 0 else "#ffffff"
                    row_idx += 1
                    tbody += f"""
                    <tr style="background:{bg}; border-bottom:1px solid #edf0f7;">
                      <td style="padding:9px 12px; font-weight:700; color:#4f46e5;
                                 white-space:nowrap; font-size:0.83rem;">{code}</td>
                      <td style="padding:9px 12px; color:#1a1a2e; font-size:0.86rem;">{title}</td>
                      <td style="padding:9px 12px; color:#555; white-space:nowrap;
                                 font-size:0.83rem;">{pg}</td>
                      <td style="padding:9px 12px; text-align:center;">
                        <span style="background:#eef2ff; color:#4f46e5; padding:2px 9px;
                                     border-radius:999px; font-size:0.76rem; font-weight:700;">
                          {score}
                        </span>
                      </td>
                    </tr>"""

                st.markdown(f"""
                <div style="border-radius:14px; border:1px solid #e8ecf4; overflow:hidden;">
                  <div style="overflow-y:auto; max-height:calc(100vh - 220px);">
                    <table style="width:100%; border-collapse:collapse; font-size:0.86rem;">
                      <thead>
                        <tr style="background:#eef2ff; border-bottom:2px solid #d8dff5;
                                   position:sticky; top:0; z-index:1;">
                          <th style="padding:10px 12px; text-align:left; color:#4f46e5;
                                     font-weight:700; font-size:0.73rem; text-transform:uppercase;
                                     letter-spacing:.06em; white-space:nowrap;">Code</th>
                          <th style="padding:10px 12px; text-align:left; color:#4f46e5;
                                     font-weight:700; font-size:0.73rem; text-transform:uppercase;
                                     letter-spacing:.06em;">Disclosure</th>
                          <th style="padding:10px 12px; text-align:left; color:#4f46e5;
                                     font-weight:700; font-size:0.73rem; text-transform:uppercase;
                                     letter-spacing:.06em; white-space:nowrap;">Pages</th>
                          <th style="padding:10px 12px; text-align:center; color:#4f46e5;
                                     font-weight:700; font-size:0.73rem; text-transform:uppercase;
                                     letter-spacing:.06em;">Score</th>
                        </tr>
                      </thead>
                      <tbody>{tbody}</tbody>
                    </table>
                  </div>
                </div>
                """, unsafe_allow_html=True)
            else:
                st.info("No evidence rows to preview.")
