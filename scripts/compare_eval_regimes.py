"""Friend-equivalent evaluation: long-context WITH GRI tags kept, scored on
(a) our full GT and (b) numbered-section-only GT (drops About/Message/Table-only
pairs, mimicking their section_ground_truth which only keeps numbered sections)."""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from src.pdf_extractor import extract_pages
from src.gri_standards import load_gri_standards_kb
from src.section_predictor import build_sections, load_section_map, section_key
from src.section_longcontext import get_longcontext_client, map_all_longcontext
from src.section_evaluator import load_ground_truth

ROOT = Path(".")
YEARS = ["2024", "2023", "2022"]
GRI_KB = load_gri_standards_kb(ROOT / "config/gri_standards_kb.json")


def is_numbered(k: str) -> bool:
    return bool(re.match(r"^\d", k))


def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return p, r, f


def unique_codes(appendix):
    doc = json.loads(Path(appendix).read_text(encoding="utf-8"))
    seen, out = set(), []
    for e in doc["disclosures"]:
        if e["code"] not in seen:
            seen.add(e["code"])
            out.append({"code": e["code"], "title": e.get("title", ""), "standard": e.get("standard", "")})
    return out


client, model = get_longcontext_client()
print(f"Long-context model: {model} (GRI tags KEPT)\n")
agg = {"full": [0, 0, 0], "numbered": [0, 0, 0]}
print(f"{'year':<6}{'full P/R/F1':>26}{'numbered-only P/R/F1':>30}")
for y in YEARS:
    appendix = ROOT / f"data/ground_truth_new/{y}_appendix.json"
    pages = extract_pages(ROOT / f"data/reports/{y}_Cathay_ESG_Report.pdf")
    sm = load_section_map(ROOT / "config/section_maps.json", y)
    doc = json.loads(appendix.read_text(encoding="utf-8")); rng = doc["index_pages_0based"]
    secs = build_sections(pages, sm, (rng[0], rng[-1]), strip_tags=False)  # KEEP tags
    preds = map_all_longcontext(unique_codes(appendix), secs, client, model)
    gt = load_ground_truth(appendix)

    line = {}
    for mode in ("full", "numbered"):
        tp = fp = fn = 0
        for p in preds:
            g = gt.get(p["code"])
            if not g:
                continue
            gk = set(g["section_keys"]); pk = {section_key(s) for s in p["sections"]}
            if mode == "numbered":
                gk = {k for k in gk if is_numbered(k)}; pk = {k for k in pk if is_numbered(k)}
            tp += len(gk & pk); fp += len(pk - gk); fn += len(gk - pk)
        agg[mode][0] += tp; agg[mode][1] += fp; agg[mode][2] += fn
        line[mode] = prf(tp, fp, fn)
    fp_, fr, ff = line["full"]; npn, nr, nf = line["numbered"]
    print(f"{y:<6}{f'{fp_:.2f}/{fr:.2f}/{ff:.2f}':>26}{f'{npn:.2f}/{nr:.2f}/{nf:.2f}':>30}")

print()
for mode in ("full", "numbered"):
    p, r, f = prf(*agg[mode])
    print(f"MEAN(micro) {mode:<9} P={p:.3f} R={r:.3f} F1={f:.3f}")
