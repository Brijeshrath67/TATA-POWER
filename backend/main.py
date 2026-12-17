"""FastAPI backend for Tata Power Predictive Maintenance of Distribution Transformers."""

from __future__ import annotations

import csv
import io
import json
import pickle
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .data_loader import DEFAULT_XLSX_PATH, load_and_clean_data
from .feature_eng import ML_FEATURE_COLUMNS, build_transformer_features
from .ml_pipeline import ARTIFACTS_DIR, _compute_composite_risk_score, run_pipeline
from .nlp_extractor import FAULT_TAG_LABELS, OUTCOME_PATTERNS, PRECURSOR_PATTERNS, extract_nlp_features
from .recommendations import build_explanation_and_actions

app = FastAPI(
    title="Tata Power — Predictive Maintenance API",
    description="Live AI/ML & NLP-powered failure risk prediction for distribution transformers",
    version="1.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

LIVE_EVENTS_PATH = ARTIFACTS_DIR / "live_events.json"


class AppState:
    predictions: list[dict[str, Any]] = []
    predictions_by_id: dict[str, dict[str, Any]] = {}
    model_metrics: dict[str, Any] = {}
    eda_summary: dict[str, Any] = {}
    model_bundle: dict[str, Any] = {}
    live_events: list[dict[str, Any]] = []
    last_updated: str = ""


STATE = AppState()


def _load_live_events() -> list[dict[str, Any]]:
    if LIVE_EVENTS_PATH.exists():
        with open(LIVE_EVENTS_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


def _save_live_events(events: list[dict[str, Any]]) -> None:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    with open(LIVE_EVENTS_PATH, "w", encoding="utf-8") as f:
        json.dump(events, f, indent=2)


def _refresh_state(force_retrain: bool = False) -> None:
    pred_path = ARTIFACTS_DIR / "predictions.json"
    metrics_path = ARTIFACTS_DIR / "model_metrics.json"
    eda_path = ARTIFACTS_DIR / "eda_summary.json"
    model_path = ARTIFACTS_DIR / "model.pkl"

    if force_retrain or not (pred_path.exists() and metrics_path.exists() and eda_path.exists() and model_path.exists()):
        run_pipeline(DEFAULT_XLSX_PATH, save_artifacts=True)

    with open(pred_path, "r", encoding="utf-8") as f:
        STATE.predictions = json.load(f)
    with open(metrics_path, "r", encoding="utf-8") as f:
        STATE.model_metrics = json.load(f)
    with open(eda_path, "r", encoding="utf-8") as f:
        STATE.eda_summary = json.load(f)
    with open(model_path, "rb") as f:
        STATE.model_bundle = pickle.load(f)

    STATE.live_events = _load_live_events()

    # Apply any live-logged events on top of base predictions so live updates persist across reloads
    if STATE.live_events:
        for ev in STATE.live_events:
            _apply_live_event_in_memory(ev)
        _rerank_predictions()

    STATE.predictions_by_id = {item["transformer_id"]: item for item in STATE.predictions}
    STATE.last_updated = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S")


def _rerank_predictions() -> None:
    STATE.predictions.sort(
        key=lambda r: (r["risk_score"], r["prob_90d"], r["breakdown_count"], r["corrective_count"]),
        reverse=True,
    )
    for idx, item in enumerate(STATE.predictions, start=1):
        item["rank"] = idx
    STATE.predictions_by_id = {item["transformer_id"]: item for item in STATE.predictions}


def _apply_live_event_in_memory(ev: dict[str, Any]) -> dict[str, Any]:
    """Update or add a transformer record in memory and re-score with ML + NLP."""
    import re

    dtr_id = ev["transformer_id"].strip().upper()
    existing = next((p for p in STATE.predictions if p["transformer_id"] == dtr_id), None)

    note = str(ev.get("technician_note", ""))
    note_lower = note.lower()
    parts = ev.get("parts_serviced")
    parts_upper = str(parts or "").upper()
    notif_type = str(ev.get("notification_type", "Corrective Maintenance"))
    repair_days = float(ev.get("repair_days", 0.0) or 0.0)

    flags = {k: int(bool(re.search(pat, note_lower))) for k, pat in {**PRECURSOR_PATTERNS, **OUTCOME_PATTERNS}.items()}
    flags["part_oil"] = int(parts_upper == "TRANSFORMER OIL")
    flags["part_breather"] = int(parts_upper == "BREATHER")
    flags["part_silica_gel"] = int(parts_upper == "SILICA GEL")
    flags["part_buchholz"] = int(parts_upper == "BUCHHOLTZ RELAY")
    new_tags = [label for k, label in FAULT_TAG_LABELS.items() if flags.get(k, 0) == 1]

    if existing:
        target = dict(existing)
        target["total_events"] += 1
        if notif_type == "Breakdown Maintenance":
            target["breakdown_count"] += 1
        elif notif_type == "Corrective Maintenance":
            target["corrective_count"] += 1
        else:
            target["preventive_count"] += 1
        target["max_repair_days"] = max(float(target["max_repair_days"]), repair_days)
        target["mean_repair_days"] = round(
            (float(target["mean_repair_days"]) + repair_days) / 2.0, 2
        )
        target["days_since_last_event"] = 0
        target["last_event_date"] = ev.get("date", datetime.now().strftime("%Y-%m-%d"))
        existing_tags = list(target.get("explanation", {}).get("extracted_faults", []))
        if "No specific fault keywords in notes" in existing_tags:
            existing_tags = []
        merged_tags = list(dict.fromkeys(new_tags + existing_tags))
        timeline = [
            {
                "date": target["last_event_date"],
                "end_date": None,
                "type": notif_type,
                "note": note,
                "parts_serviced": parts,
                "repair_days": repair_days if repair_days > 0 else None,
                "fault_tags": new_tags or [notif_type],
            }
        ] + list(target.get("timeline", []))
        target["timeline"] = timeline
        target["recent_notes"] = [note] + list(target.get("recent_notes", []))[:4]
    else:
        kva = float(ev.get("kva_rating", 250.0))
        target = {
            "rank": len(STATE.predictions) + 1,
            "transformer_id": dtr_id,
            "canonical_maint_id": ev.get("canonical_maint_id", f"LIVE-{dtr_id}"),
            "functional_location_text": ev.get("functional_location_text", f"BCDD1 LIVE SEC {dtr_id}"),
            "zone": ev.get("zone", "BCDD1 LIVE"),
            "equipment_text": f"{int(kva)} KVA TRANSFORMER",
            "kva_rating": int(kva),
            "total_events": 1,
            "breakdown_count": 1 if notif_type == "Breakdown Maintenance" else 0,
            "corrective_count": 1 if notif_type == "Corrective Maintenance" else 0,
            "preventive_count": 1 if notif_type == "Preventive Maintenance" else 0,
            "mean_repair_days": repair_days,
            "max_repair_days": repair_days,
            "first_event_date": ev.get("date", datetime.now().strftime("%Y-%m-%d")),
            "last_event_date": ev.get("date", datetime.now().strftime("%Y-%m-%d")),
            "days_since_last_event": 0,
            "recent_notes": [note],
            "timeline": [
                {
                    "date": ev.get("date", datetime.now().strftime("%Y-%m-%d")),
                    "end_date": None,
                    "type": notif_type,
                    "note": note,
                    "parts_serviced": parts,
                    "repair_days": repair_days if repair_days > 0 else None,
                    "fault_tags": new_tags or [notif_type],
                }
            ],
        }
        merged_tags = new_tags
        STATE.predictions.append(target)

    kva_val = float(target["kva_rating"])
    is_small = int(kva_val <= 100.0)
    critical_parts = flags["part_oil"] + flags["part_buchholz"]
    loading_stress = round(
        min(
            100.0,
            (25.0 if kva_val <= 63 else (15.0 if kva_val <= 100 else 8.0))
            + min(35.0, (target["corrective_count"] + target["breakdown_count"] * 2) * 10.0)
            + min(20.0, float(target["max_repair_days"]) * 1.2)
            + (15.0 if target["preventive_count"] == 0 else 0.0)
            + min(15.0, (flags["part_oil"] + flags["part_buchholz"] + flags["part_breather"] + flags["part_silica_gel"]) * 7.5),
        ),
        2,
    )
    target["loading_stress_index"] = loading_stress

    row_dict: dict[str, Any] = {
        "kva_rating": kva_val,
        "is_small_kva_63_100": is_small,
        "has_preventive_pm": int(target["preventive_count"] > 0),
        "preventive_count": target["preventive_count"],
        "total_events_log": float(np.log1p(target["total_events"])),
        "active_span_days": 30.0,
        "days_since_last_event": 0.0,
        "recent_90d_events": target["total_events"],
        "mean_repair_days": target["mean_repair_days"],
        "max_repair_days": target["max_repair_days"],
        "unresolved_non_pm_count": 1 if notif_type != "Preventive Maintenance" and repair_days == 0 else 0,
        "nlp_tyco_box_cnt": flags["nlp_tyco_box"],
        "nlp_oil_issue_cnt": flags["nlp_oil_issue"],
        "nlp_cable_issue_cnt": flags["nlp_cable_issue"],
        "nlp_temp_install_cnt": flags["nlp_temp_install"],
        "nlp_dss_work_cnt": flags["nlp_dss_work"],
        "nlp_dt_work_cnt": flags["nlp_dt_work"],
        "part_breather_cnt": flags["part_breather"],
        "part_silica_gel_cnt": flags["part_silica_gel"],
        "loading_stress_index": loading_stress,
        "zone_risk_prior": 0.55,
        "breakdown_count": target["breakdown_count"],
        "corrective_count": target["corrective_count"],
        "critical_parts_cnt": critical_parts,
        "part_oil_cnt": flags["part_oil"],
        "part_buchholz_cnt": flags["part_buchholz"],
        "nlp_burnt_cnt": flags["nlp_burnt"],
        "nlp_failed_cnt": flags["nlp_failed"],
        "nlp_dismantled_cnt": flags["nlp_dismantled"],
    }

    X_new = np.array([[row_dict[col] for col in ML_FEATURE_COLUMNS]], dtype=float)
    prob_90d = float(np.clip(STATE.model_bundle["model"].predict_proba(X_new)[0, 1], 0.01, 0.99))
    risk_score = _compute_composite_risk_score(pd.Series(row_dict), prob_90d)
    row_dict["risk_score"] = risk_score

    expl_actions = build_explanation_and_actions(row_dict, {"fault_tags": merged_tags})
    target["risk_score"] = risk_score
    target["prob_90d"] = round(prob_90d, 4)
    target["prob_90d_pct"] = round(prob_90d * 100.0, 1)
    target["risk_category"] = expl_actions["risk_category"]
    target["inspection_priority"] = expl_actions["inspection_priority"]
    target["headline_action"] = expl_actions["headline_action"]
    target["explanation"] = expl_actions["explanation"]
    target["recommendations"] = expl_actions["recommendations"]

    # Replace in list
    for i, item in enumerate(STATE.predictions):
        if item["transformer_id"] == dtr_id:
            STATE.predictions[i] = target
            break

    return target


_refresh_state(force_retrain=False)


class PredictRequest(BaseModel):
    transformer_id: str = Field(default="DTR-NEW", description="Transformer identifier")
    functional_location_text: str = Field(default="BCDD1 DLT SEC NEW SITE", description="Location / Feeder")
    kva_rating: float = Field(default=63.0, ge=10.0, le=2500.0)
    total_events: int = Field(default=3, ge=1, le=50)
    breakdown_count: int = Field(default=0, ge=0, le=20)
    corrective_count: int = Field(default=2, ge=0, le=30)
    preventive_count: int = Field(default=0, ge=0, le=30)
    mean_repair_days: float = Field(default=5.0, ge=0.0, le=180.0)
    max_repair_days: float = Field(default=8.0, ge=0.0, le=180.0)
    unresolved_non_pm_count: int = Field(default=0, ge=0, le=10)
    days_since_last_event: int = Field(default=15, ge=0, le=365)
    recent_90d_events: int = Field(default=2, ge=0, le=20)
    technician_note: str = Field(default="tyco box heating and oil topup required")
    parts_serviced: Optional[str] = Field(default="TRANSFORMER OIL")


class LiveEventRequest(BaseModel):
    transformer_id: str = Field(default="DTR-020", description="Existing DTR ID (e.g. DTR-020) or new ID")
    functional_location_text: Optional[str] = Field(default=None)
    kva_rating: float = Field(default=250.0, ge=10.0, le=2500.0)
    notification_type: str = Field(default="Corrective Maintenance")
    technician_note: str = Field(default="Urgent oil topup and tyco box overheating observed")
    parts_serviced: Optional[str] = Field(default="TRANSFORMER OIL")
    repair_days: float = Field(default=4.0, ge=0.0, le=180.0)


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "tata-power-predictive-maintenance",
        "last_updated": STATE.last_updated,
        "live_events_logged": len(STATE.live_events),
    }


@app.post("/api/retrain")
def retrain_pipeline() -> dict[str, Any]:
    """Re-run ML/NLP training from train.xlsx and refresh live state."""
    _refresh_state(force_retrain=True)
    return {
        "status": "retrained",
        "last_updated": STATE.last_updated,
        "total_transformers": len(STATE.predictions),
        "best_model": STATE.model_metrics["best_model"],
        "best_model_roc_auc": STATE.model_metrics["models"][0]["roc_auc"],
    }


@app.post("/api/events")
def log_live_event(req: LiveEventRequest) -> dict[str, Any]:
    """Log a live maintenance event / technician note and immediately re-score the transformer."""
    ev = {
        "transformer_id": req.transformer_id.strip().upper(),
        "functional_location_text": req.functional_location_text,
        "kva_rating": req.kva_rating,
        "notification_type": req.notification_type,
        "technician_note": req.technician_note,
        "parts_serviced": req.parts_serviced,
        "repair_days": req.repair_days,
        "date": datetime.now().strftime("%Y-%m-%d"),
    }
    STATE.live_events.append(ev)
    _save_live_events(STATE.live_events)

    updated = _apply_live_event_in_memory(ev)
    _rerank_predictions()
    STATE.last_updated = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S")

    return {
        "status": "logged",
        "last_updated": STATE.last_updated,
        "transformer": STATE.predictions_by_id[updated["transformer_id"]],
    }


@app.get("/api/summary")
def get_summary() -> dict[str, Any]:
    total = len(STATE.predictions)
    counts = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0}
    for p in STATE.predictions:
        counts[p["risk_category"]] = counts.get(p["risk_category"], 0) + 1

    pcts = {k: round((v / total) * 100.0, 1) if total else 0.0 for k, v in counts.items()}
    high_or_critical = counts["Critical"] + counts["High"]

    zone_risk: dict[str, dict[str, Any]] = {}
    for p in STATE.predictions:
        z = p["zone"]
        if z not in zone_risk:
            zone_risk[z] = {"zone": z, "total": 0, "critical_high": 0, "avg_risk": 0.0, "_sum": 0.0}
        zone_risk[z]["total"] += 1
        zone_risk[z]["_sum"] += p["risk_score"]
        if p["risk_category"] in ("Critical", "High"):
            zone_risk[z]["critical_high"] += 1

    zone_list = []
    for z_info in zone_risk.values():
        z_info["avg_risk"] = round(z_info["_sum"] / z_info["total"], 1)
        del z_info["_sum"]
        zone_list.append(z_info)
    zone_list.sort(key=lambda x: (x["critical_high"], x["avg_risk"]), reverse=True)

    return {
        "total_transformers": total,
        "total_records": STATE.eda_summary["total_records"] + len(STATE.live_events),
        "live_events_logged": len(STATE.live_events),
        "last_updated": STATE.last_updated,
        "date_range": STATE.eda_summary["date_range"],
        "risk_counts": counts,
        "risk_percentages": pcts,
        "high_or_critical_count": high_or_critical,
        "high_or_critical_pct": round((high_or_critical / total) * 100.0, 1) if total else 0.0,
        "best_model": STATE.model_metrics["best_model"],
        "best_model_roc_auc": STATE.model_metrics["models"][0]["roc_auc"],
        "top_risk_transformers": STATE.predictions[:5],
        "zone_risk_breakdown": zone_list,
    }


@app.get("/api/transformers")
def list_transformers(
    risk_category: Optional[str] = Query(default=None),
    zone: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=250, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    items = STATE.predictions
    if risk_category and risk_category.lower() != "all":
        items = [p for p in items if p["risk_category"].lower() == risk_category.lower()]
    if zone and zone.lower() != "all":
        items = [p for p in items if p["zone"].lower() == zone.lower()]
    if search:
        q = search.strip().lower()
        items = [
            p
            for p in items
            if q in p["transformer_id"].lower()
            or q in p["functional_location_text"].lower()
            or q in p["canonical_maint_id"].lower()
            or q in p["equipment_text"].lower()
        ]

    total = len(items)
    return {
        "total": total,
        "items": items[offset : offset + limit],
    }


@app.get("/api/transformers/{transformer_id}")
def get_transformer(transformer_id: str) -> dict[str, Any]:
    item = STATE.predictions_by_id.get(transformer_id.upper())
    if not item:
        raise HTTPException(status_code=404, detail=f"Transformer {transformer_id} not found")
    return item


@app.get("/api/priority-list")
def get_priority_list(
    include_medium: bool = Query(default=True),
    limit: int = Query(default=50, ge=1, le=250),
) -> dict[str, Any]:
    allowed = {"Critical", "High", "Medium"} if include_medium else {"Critical", "High"}
    filtered = [p for p in STATE.predictions if p["risk_category"] in allowed]
    rows = [
        {
            "rank": p["rank"],
            "transformer_id": p["transformer_id"],
            "canonical_maint_id": p["canonical_maint_id"],
            "location": p["functional_location_text"],
            "zone": p["zone"],
            "kva_rating": p["kva_rating"],
            "risk_category": p["risk_category"],
            "risk_score": p["risk_score"],
            "prob_90d_pct": p["prob_90d_pct"],
            "inspection_priority": p["inspection_priority"],
            "recommended_action": p["headline_action"],
            "components_to_inspect": p["recommendations"]["components_to_inspect"],
            "detected_faults": p["explanation"]["extracted_faults"],
        }
        for p in filtered[:limit]
    ]
    return {"total": len(filtered), "items": rows}


@app.get("/api/export/priority-list.csv")
def export_priority_csv() -> StreamingResponse:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "Rank",
            "Transformer ID",
            "Maint ID",
            "Location",
            "Zone",
            "kVA Rating",
            "Risk Category",
            "Risk Score (0-100)",
            "90-Day Failure Prob (%)",
            "Inspection Priority",
            "Recommended Action",
            "Components to Inspect",
            "Detected Faults",
        ]
    )
    for p in STATE.predictions:
        writer.writerow(
            [
                p["rank"],
                p["transformer_id"],
                p["canonical_maint_id"],
                p["functional_location_text"],
                p["zone"],
                p["kva_rating"],
                p["risk_category"],
                p["risk_score"],
                p["prob_90d_pct"],
                p["inspection_priority"],
                p["headline_action"],
                "; ".join(p["recommendations"]["components_to_inspect"]),
                "; ".join(p["explanation"]["extracted_faults"]),
            ]
        )

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=tata_power_maintenance_priority_list.csv"},
    )


@app.get("/api/model-metrics")
def get_model_metrics() -> dict[str, Any]:
    return STATE.model_metrics


@app.get("/api/eda")
def get_eda() -> dict[str, Any]:
    return STATE.eda_summary


@app.post("/api/predict")
def predict_custom(req: PredictRequest) -> dict[str, Any]:
    import re

    note_lower = req.technician_note.lower()
    parts_upper = (req.parts_serviced or "").upper()

    flags = {k: int(bool(re.search(pat, note_lower))) for k, pat in {**PRECURSOR_PATTERNS, **OUTCOME_PATTERNS}.items()}
    flags["part_oil"] = int(parts_upper == "TRANSFORMER OIL")
    flags["part_breather"] = int(parts_upper == "BREATHER")
    flags["part_silica_gel"] = int(parts_upper == "SILICA GEL")
    flags["part_buchholz"] = int(parts_upper == "BUCHHOLTZ RELAY")

    fault_tags = [label for k, label in FAULT_TAG_LABELS.items() if flags.get(k, 0) == 1]
    is_small = int(req.kva_rating <= 100.0)
    critical_parts = flags["part_oil"] + flags["part_buchholz"]

    loading_stress = round(
        min(
            100.0,
            (25.0 if req.kva_rating <= 63 else (15.0 if req.kva_rating <= 100 else 8.0))
            + min(35.0, (req.corrective_count + req.breakdown_count * 2) * 10.0)
            + min(20.0, req.max_repair_days * 1.2)
            + (15.0 if req.preventive_count == 0 else 0.0)
            + min(15.0, (flags["part_oil"] + flags["part_buchholz"] + flags["part_breather"] + flags["part_silica_gel"]) * 7.5),
        ),
        2,
    )

    row_dict: dict[str, Any] = {
        "kva_rating": req.kva_rating,
        "is_small_kva_63_100": is_small,
        "has_preventive_pm": int(req.preventive_count > 0),
        "preventive_count": req.preventive_count,
        "total_events_log": float(np.log1p(req.total_events)),
        "active_span_days": float(max(0, 180 - req.days_since_last_event)),
        "days_since_last_event": float(req.days_since_last_event),
        "recent_90d_events": req.recent_90d_events,
        "mean_repair_days": req.mean_repair_days,
        "max_repair_days": req.max_repair_days,
        "unresolved_non_pm_count": req.unresolved_non_pm_count,
        "nlp_tyco_box_cnt": flags["nlp_tyco_box"],
        "nlp_oil_issue_cnt": flags["nlp_oil_issue"],
        "nlp_cable_issue_cnt": flags["nlp_cable_issue"],
        "nlp_temp_install_cnt": flags["nlp_temp_install"],
        "nlp_dss_work_cnt": flags["nlp_dss_work"],
        "nlp_dt_work_cnt": flags["nlp_dt_work"],
        "part_breather_cnt": flags["part_breather"],
        "part_silica_gel_cnt": flags["part_silica_gel"],
        "loading_stress_index": loading_stress,
        "zone_risk_prior": 0.55,
        "breakdown_count": req.breakdown_count,
        "corrective_count": req.corrective_count,
        "critical_parts_cnt": critical_parts,
        "part_oil_cnt": flags["part_oil"],
        "part_buchholz_cnt": flags["part_buchholz"],
        "nlp_burnt_cnt": flags["nlp_burnt"],
        "nlp_failed_cnt": flags["nlp_failed"],
        "nlp_dismantled_cnt": flags["nlp_dismantled"],
    }

    X_new = np.array([[row_dict[col] for col in ML_FEATURE_COLUMNS]], dtype=float)
    prob_90d = float(np.clip(STATE.model_bundle["model"].predict_proba(X_new)[0, 1], 0.01, 0.99))
    risk_score = _compute_composite_risk_score(pd.Series(row_dict), prob_90d)
    row_dict["risk_score"] = risk_score

    expl_actions = build_explanation_and_actions(row_dict, {"fault_tags": fault_tags})

    return {
        "transformer_id": req.transformer_id,
        "functional_location_text": req.functional_location_text,
        "kva_rating": req.kva_rating,
        "risk_score": risk_score,
        "risk_category": expl_actions["risk_category"],
        "prob_90d": round(prob_90d, 4),
        "prob_90d_pct": round(prob_90d * 100.0, 1),
        "inspection_priority": expl_actions["inspection_priority"],
        "headline_action": expl_actions["headline_action"],
        "loading_stress_index": loading_stress,
        "explanation": expl_actions["explanation"],
        "recommendations": expl_actions["recommendations"],
    }


def _filter_report_rows(
    days: Optional[int],
    start_date: Optional[str],
    end_date: Optional[str],
    risk_category: Optional[str],
    notification_type: Optional[str],
) -> dict[str, Any]:
    from datetime import timedelta

    all_events: list[dict[str, Any]] = []
    all_dates: list[str] = []
    for p in STATE.predictions:
        for ev in p.get("timeline", []):
            ev_date = ev.get("date")
            if ev_date:
                all_dates.append(ev_date)
            all_events.append(
                {
                    "date": ev_date,
                    "end_date": ev.get("end_date"),
                    "transformer_id": p["transformer_id"],
                    "canonical_maint_id": p["canonical_maint_id"],
                    "location": p["functional_location_text"],
                    "zone": p["zone"],
                    "kva_rating": p["kva_rating"],
                    "rank": p["rank"],
                    "risk_score": p["risk_score"],
                    "risk_category": p["risk_category"],
                    "prob_90d_pct": p["prob_90d_pct"],
                    "notification_type": ev.get("type"),
                    "technician_note": ev.get("note"),
                    "parts_serviced": ev.get("parts_serviced") or "NONE",
                    "repair_days": ev.get("repair_days"),
                    "fault_tags": ev.get("fault_tags", []),
                    "recommended_action": p["headline_action"],
                }
            )

    min_bound = min(all_dates) if all_dates else "2025-06-10"
    max_bound = max(all_dates) if all_dates else "2026-03-26"

    eff_start = start_date
    eff_end = end_date or max_bound
    if days is not None and days > 0:
        end_dt = datetime.strptime(eff_end, "%Y-%m-%d")
        eff_start = (end_dt - timedelta(days=days)).strftime("%Y-%m-%d")
    elif not eff_start:
        eff_start = min_bound

    filtered: list[dict[str, Any]] = []
    for row in all_events:
        d = row["date"]
        if d:
            if d < eff_start or d > eff_end:
                continue
        if risk_category and risk_category.lower() != "all":
            if row["risk_category"].lower() != risk_category.lower():
                continue
        if notification_type and notification_type.lower() != "all":
            if str(row["notification_type"]).lower() != notification_type.lower():
                continue
        filtered.append(row)

    filtered.sort(key=lambda r: (r["date"] or "", -r["risk_score"]), reverse=True)

    type_counts = {"Breakdown Maintenance": 0, "Corrective Maintenance": 0, "Preventive Maintenance": 0}
    unique_dtrs = set()
    for r in filtered:
        unique_dtrs.add(r["transformer_id"])
        nt = r["notification_type"]
        if nt in type_counts:
            type_counts[nt] += 1

    return {
        "date_bounds": {"min": min_bound, "max": max_bound},
        "active_window": {"start": eff_start, "end": eff_end, "days": days},
        "summary": {
            "total_records": len(filtered),
            "unique_transformers": len(unique_dtrs),
            "type_counts": type_counts,
        },
        "total": len(filtered),
        "items": filtered,
    }


@app.get("/api/reports/preview")
def preview_report(
    days: Optional[int] = Query(default=None, ge=1, le=3650),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    risk_category: Optional[str] = Query(default="All"),
    notification_type: Optional[str] = Query(default="All"),
) -> dict[str, Any]:
    return _filter_report_rows(days, start_date, end_date, risk_category, notification_type)


@app.get("/api/reports/export.csv")
def export_filtered_report_csv(
    days: Optional[int] = Query(default=None, ge=1, le=3650),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    risk_category: Optional[str] = Query(default="All"),
    notification_type: Optional[str] = Query(default="All"),
) -> StreamingResponse:
    report = _filter_report_rows(days, start_date, end_date, risk_category, notification_type)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "Date",
            "Transformer ID",
            "Maint ID",
            "Location",
            "Zone",
            "kVA",
            "Rank",
            "Risk Score",
            "Risk Category",
            "90-Day Prob (%)",
            "Notification Type",
            "Technician Note",
            "Parts Serviced",
            "Repair Days",
            "Detected Faults",
            "Recommended Action",
        ]
    )
    for r in report["items"]:
        writer.writerow(
            [
                r["date"] or "",
                r["transformer_id"],
                r["canonical_maint_id"],
                r["location"],
                r["zone"],
                r["kva_rating"],
                r["rank"],
                r["risk_score"],
                r["risk_category"],
                r["prob_90d_pct"],
                r["notification_type"],
                r["technician_note"],
                r["parts_serviced"],
                r["repair_days"] if r["repair_days"] is not None else "",
                "; ".join(r["fault_tags"]),
                r["recommended_action"],
            ]
        )

    output.seek(0)
    win = report["active_window"]
    fname = f"tata_power_report_{win['start']}_to_{win['end']}.csv"
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={fname}"},
    )
