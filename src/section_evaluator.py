"""Evaluate non-LLM section predictions against data/ground_truth_new/.

Primary metric: micro precision/recall/F1 over (code -> section) pairs, where a
section is matched by its canonical key (see section_predictor.section_key).
Ground-truth entries that repeat a code (e.g. 3-3 across topics) are merged.
Secondary: page precision/recall (a predicted page counts as correct if within
+/- tol of any ground-truth page for that code).
"""

from __future__ import annotations

import json
from pathlib import Path

from src.section_predictor import section_key


def load_ground_truth(path: Path) -> dict:
    """Return {code: {title, standard, section_keys:set, sections:list, pages:set}}."""
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    gt: dict[str, dict] = {}
    for e in doc["disclosures"]:
        code = e["code"]
        slot = gt.setdefault(code, {
            "title": e.get("title", ""), "standard": e.get("standard", ""),
            "section_keys": set(), "sections": [], "pages": set(),
        })
        for s in e.get("sections", []):
            k = section_key(s)
            if k not in slot["section_keys"]:
                slot["section_keys"].add(k)
                slot["sections"].append(s)
        for p in e.get("pages", []):
            if isinstance(p, int):
                slot["pages"].add(p)
    return gt


def _prf(tp: int, fp: int, fn: int) -> dict:
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
    return {"precision": round(prec, 4), "recall": round(rec, 4),
            "f1": round(f1, 4), "tp": tp, "fp": fp, "fn": fn}


def evaluate(predictions: list[dict], gt: dict, *, page_tol: int = 1) -> dict:
    s_tp = s_fp = s_fn = 0
    p_tp = p_fp = p_fn = 0
    details = []

    for pred in predictions:
        code = pred["code"]
        g = gt.get(code)
        if g is None:
            continue
        gt_keys = set(g["section_keys"])
        pred_keys = {section_key(s) for s in pred["sections"]}

        tp = len(gt_keys & pred_keys)
        fp = len(pred_keys - gt_keys)
        fn = len(gt_keys - pred_keys)
        s_tp += tp; s_fp += fp; s_fn += fn

        gt_pages = g["pages"]
        pred_pages = set(pred.get("pages", []))
        ptp = sum(1 for p in pred_pages if any(abs(p - q) <= page_tol for q in gt_pages))
        pfp = len(pred_pages) - ptp
        pfn = sum(1 for q in gt_pages if not any(abs(p - q) <= page_tol for p in pred_pages))
        p_tp += ptp; p_fp += pfp; p_fn += pfn

        details.append({
            "code": code,
            "gt_sections": g["sections"],
            "pred_sections": pred["sections"],
            "section_f1": _prf(tp, fp, fn)["f1"],
            "hit": tp > 0,
        })

    return {
        "section": _prf(s_tp, s_fp, s_fn),
        "page": _prf(p_tp, p_fp, p_fn),
        "n_disclosures": len(details),
        "details": details,
    }
