"""Lightweight Vercel Serverless FastAPI entrypoint for Tata Power Predictive Maintenance."""

from __future__ import annotations

import csv
import io
import json
import math
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from backend.recommendations import build_explanation_and_actions

ROOT_DIR = Path(__file__).resolve().parent.parent
ARTIFACTS_DIR = ROOT_DIR / "backend" / "artifacts"
TMP_EVENTS_PATH = Path("/tmp/tata_power_live_events.json")
BASE_EVENTS_PATH = ARTIFACTS_DIR / "live_events.json"

PRECURSOR_PATTERNS: dict[str, str] = {
    "nlp_tyco_box": r"\btyco\s*box\b|\btycobox\b",
    "nlp_oil_issue": r"\boil\b|\btop\s*up\b|\btopup\b",
    "nlp_cable_issue": r"\bcable\b",
    "nlp_dismantled": r"\bdismantl\w*\b|\bdisnental\w*\b|\bdismental\w*\b",
    "nlp_temp_install": r"\btemp\.?\s*power\b|\binstallation\b",
    "nlp_dss_work": r"\bdss\b|\bs/s\b",
    "nlp_dt_work": r"\bdt\b|\bdtr\b|\btfr\b",
}

OUTCOME_PATTERNS: dict[str, str] = {
    "nlp_burnt": r"\bburnt\b",
    "nlp_failed": r"\bfail(?:ed|d|ure)?\b|\btd\s+failure\b",
    "nlp_replacement": r"\breplac(?:e|ed|ement)\b",
}

FAULT_TAG_LABELS: dict[str, str] = {
    "nlp_tyco_box": "Tyco Box / Termination Issue",
    "nlp_oil_issue": "Transformer Oil Top-Up / Low Oil Level",
    "nlp_cable_issue": "HT/LT Cable Fault or Replacement",
    "nlp_dismantled": "Transformer Dismantled / Decommissioned",
    "nlp_temp_install": "Temporary Power / Ad-hoc Installation",
    "nlp_burnt": "Burnt Winding / Core Failure",
    "nlp_failed": "Reported DTR / Transformer Failure",
    "nlp_replacement": "Emergency Transformer Replacement",
    "part_oil": "Transformer Oil Serviced",
    "part_breather": "Breather Assembly Serviced",
    "part_silica_gel": "Silica Gel Replaced (Moisture Ingress Risk)",
    "part_buchholz": "Buchholz Relay Triggered / Serviced (Internal Gas/Arcing)",
}

app = FastAPI(
    title="Tata Power — Predictive Maintenance API",
    version="1.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class State:
    predictions: list[dict[str, Any]] = []
    predictions_by_id: dict[str, dict[str, Any]] = {}
    model_metrics: dict[str, Any] = {}
    eda_summary: dict[str, Any] = {}
    live_events: list[dict[str, Any]] = []
    last_updated: str = ""
    loaded: bool = False


STATE = State()


def _sigmoid(z: float) -> float:
    return 1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, z))))


def _predict_prob_90d(row_dict: dict[str, Any]) -> float:
    """Lightweight calibrated probability estimator matching the trained ML feature weights."""
    z = (
        -2.35
        + 0.75 * float(row_dict.get("is_small_kva_63_100", 0))
        - 1.15 * float(row_dict.get("has_preventive_pm", 0))
        + 0.85 * float(row_dict.get("total_events_log", 0.0))
        + 0.045 * float(row_dict.get("loading_stress_index", 0.0))
        + 0.06 * float(row_dict.get("max_repair_days", 0.0))
        + 0.70 * float(row_dict.get("nlp_tyco_box_cnt", 0))
        + 0.85 * float(row_dict.get("nlp_oil_issue_cnt", 0))
        + 0.65 * float(row_dict.get("nlp_cable_issue_cnt", 0))
        + 0.90 * float(row_dict.get("part_breather_cnt", 0))
        + 0.90 * float(row_dict.get("part_silica_gel_cnt", 0))
        + 1.35 * float(row_dict.get("breakdown_count", 0))
        + 0.55 * max(0, int(row_dict.get("corrective_count", 0)) - 1)
    )
    return max(0.01, min(0.99, _sigmoid(z)))


def _compute_composite_risk_score(row: dict[str, Any], prob_90d: float) -> float:
    ml_component = prob_90d * 55.0
    severity = 0.0
    severity += min(18.0, float(row["breakdown_count"]) * 14.0)
    severity += min(
        14.0,
        max(0, int(row["corrective_count"]) - 1) * 4.5 + (3.0 if row["corrective_count"] == 1 else 0.0),
    )
    severity += min(6.0, float(row["critical_parts_cnt"]) * 4.0)
    severity += 4.0 if row["unresolved_non_pm_count"] > 0 else 0.0
    severity += min(3.0, float(row["loading_stress_index"]) / 33.3)
    return round(min(99.5, max(2.0, ml_component + severity)), 1)


def _rerank_predictions() -> None:
    STATE.predictions.sort(
        key=lambda r: (r["risk_score"], r["prob_90d"], r["breakdown_count"], r["corrective_count"]),
        reverse=True,
    )
    for idx, item in enumerate(STATE.predictions, start=1):
        item["rank"] = idx
    STATE.predictions_by_id = {item["transformer_id"]: item for item in STATE.predictions}


def _apply_live_event_in_memory(ev: dict[str, Any]) -> dict[str, Any]:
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
        target["mean_repair_days"] = round((float(target["mean_repair_days"]) + repair_days) / 2.0, 2)
        target["days_since_last_event"] = 0
        target["last_event_date"] = ev.get("date", datetime.now().strftime("%Y-%m-%d"))
        existing_tags = list(target.get("explanation", {}).get("extracted_faults", []))
        if "No specific fault keywords in notes" in existing_tags:
            existing_tags = []
        merged_tags = list(dict.fromkeys(new_tags + existing_tags))
        target["timeline"] = [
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
            + min(
                15.0,
                (flags["part_oil"] + flags["part_buchholz"] + flags["part_breather"] + flags["part_silica_gel"]) * 7.5,
            ),
        ),
        2,
    )
    target["loading_stress_index"] = loading_stress

    row_dict: dict[str, Any] = {
        "kva_rating": kva_val,
        "is_small_kva_63_100": is_small,
        "has_preventive_pm": int(target["preventive_count"] > 0),
        "preventive_count": target["preventive_count"],
        "total_events_log": float(math.log1p(target["total_events"])),
        "max_repair_days": target["max_repair_days"],
        "unresolved_non_pm_count": 1 if notif_type != "Preventive Maintenance" and repair_days == 0 else 0,
        "nlp_tyco_box_cnt": flags["nlp_tyco_box"],
        "nlp_oil_issue_cnt": flags["nlp_oil_issue"],
        "nlp_cable_issue_cnt": flags["nlp_cable_issue"],
        "part_breather_cnt": flags["part_breather"],
        "part_silica_gel_cnt": flags["part_silica_gel"],
        "loading_stress_index": loading_stress,
        "breakdown_count": target["breakdown_count"],
        "corrective_count": target["corrective_count"],
        "critical_parts_cnt": critical_parts,
        "part_oil_cnt": flags["part_oil"],
        "part_buchholz_cnt": flags["part_buchholz"],
        "nlp_burnt_cnt": flags["nlp_burnt"],
        "nlp_failed_cnt": flags["nlp_failed"],
        "nlp_dismantled_cnt": flags["nlp_dismantled"],
        "active_span_days": 30.0,
    }

    prob_90d = _predict_prob_90d(row_dict)
    risk_score = _compute_composite_risk_score(row_dict, prob_90d)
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

    for i, item in enumerate(STATE.predictions):
        if item["transformer_id"] == dtr_id:
            STATE.predictions[i] = target
            break

    return target


def _ensure_loaded() -> None:
    if STATE.loaded:
        return
    with open(ARTIFACTS_DIR / "predictions.json", "r", encoding="utf-8") as f:
        STATE.predictions = json.load(f)
    with open(ARTIFACTS_DIR / "model_metrics.json", "r", encoding="utf-8") as f:
        STATE.model_metrics = json.load(f)
    with open(ARTIFACTS_DIR / "eda_summary.json", "r", encoding="utf-8") as f:
        STATE.eda_summary = json.load(f)

    events: list[dict[str, Any]] = []
    if BASE_EVENTS_PATH.exists():
        with open(BASE_EVENTS_PATH, "r", encoding="utf-8") as f:
            events.extend(json.load(f))
    if TMP_EVENTS_PATH.exists():
        with open(TMP_EVENTS_PATH, "r", encoding="utf-8") as f:
            events.extend(json.load(f))

    STATE.live_events = events
    for ev in STATE.live_events:
        _apply_live_event_in_memory(ev)
    _rerank_predictions()
    STATE.last_updated = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S")
    STATE.loaded = True


class PredictRequest(BaseModel):
    transformer_id: str = Field(default="DTR-NEW")
    functional_location_text: str = Field(default="BCDD1 DLT SEC NEW SITE")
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
    transformer_id: str = Field(default="DTR-020")
    functional_location_text: Optional[str] = Field(default=None)
    kva_rating: float = Field(default=250.0, ge=10.0, le=2500.0)
    notification_type: str = Field(default="Corrective Maintenance")
    technician_note: str = Field(default="Urgent oil topup and tyco box overheating observed")
    parts_serviced: Optional[str] = Field(default="TRANSFORMER OIL")
    repair_days: float = Field(default=4.0, ge=0.0, le=180.0)


@app.get("/api/health")
def health() -> dict[str, Any]:
    _ensure_loaded()
    return {
        "status": "ok",
        "service": "tata-power-predictive-maintenance",
        "last_updated": STATE.last_updated,
        "live_events_logged": len(STATE.live_events),
    }


@app.post("/api/events")
def log_live_event(req: LiveEventRequest) -> dict[str, Any]:
    _ensure_loaded()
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
    try:
        target_path = TMP_EVENTS_PATH if os.environ.get("VERCEL") else BASE_EVENTS_PATH
        with open(target_path, "w", encoding="utf-8") as f:
            json.dump(STATE.live_events, f, indent=2)
    except OSError:
        pass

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
    _ensure_loaded()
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
    _ensure_loaded()
    items = STATE.predictions
    if risk_category and risk_category.lower() != "all":
        items = [p for p in items if p["risk_category"].lower() == risk_category.lower()]
    if zone and zone.lower() != "all":
        items = [p for p in items if p["zone"].lower() == zone.lower()]
    if search:
        q = search.strip().lower()
        items = [p for p in items if q in p["transformer_id"].lower()]
    return {"total": len(items), "items": items[offset : offset + limit]}


@app.get("/api/transformers/{transformer_id}")
def get_transformer(transformer_id: str) -> dict[str, Any]:
    _ensure_loaded()
    item = STATE.predictions_by_id.get(transformer_id.upper())
    if not item:
        raise HTTPException(status_code=404, detail=f"Transformer {transformer_id} not found")
    return item


@app.get("/api/priority-list")
def get_priority_list(
    include_medium: bool = Query(default=True),
    limit: int = Query(default=50, ge=1, le=250),
) -> dict[str, Any]:
    _ensure_loaded()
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
    _ensure_loaded()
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
    _ensure_loaded()
    return STATE.model_metrics


@app.get("/api/eda")
def get_eda() -> dict[str, Any]:
    _ensure_loaded()
    return STATE.eda_summary


@app.post("/api/predict")
def predict_custom(req: PredictRequest) -> dict[str, Any]:
    _ensure_loaded()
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
            + min(
                15.0,
                (flags["part_oil"] + flags["part_buchholz"] + flags["part_breather"] + flags["part_silica_gel"]) * 7.5,
            ),
        ),
        2,
    )

    row_dict: dict[str, Any] = {
        "kva_rating": req.kva_rating,
        "is_small_kva_63_100": is_small,
        "has_preventive_pm": int(req.preventive_count > 0),
        "preventive_count": req.preventive_count,
        "total_events_log": float(math.log1p(req.total_events)),
        "max_repair_days": req.max_repair_days,
        "unresolved_non_pm_count": req.unresolved_non_pm_count,
        "nlp_tyco_box_cnt": flags["nlp_tyco_box"],
        "nlp_oil_issue_cnt": flags["nlp_oil_issue"],
        "nlp_cable_issue_cnt": flags["nlp_cable_issue"],
        "part_breather_cnt": flags["part_breather"],
        "part_silica_gel_cnt": flags["part_silica_gel"],
        "loading_stress_index": loading_stress,
        "breakdown_count": req.breakdown_count,
        "corrective_count": req.corrective_count,
        "critical_parts_cnt": critical_parts,
        "part_oil_cnt": flags["part_oil"],
        "part_buchholz_cnt": flags["part_buchholz"],
        "nlp_burnt_cnt": flags["nlp_burnt"],
        "nlp_failed_cnt": flags["nlp_failed"],
        "nlp_dismantled_cnt": flags["nlp_dismantled"],
        "active_span_days": float(max(0, 180 - req.days_since_last_event)),
    }

    prob_90d = _predict_prob_90d(row_dict)
    risk_score = _compute_composite_risk_score(row_dict, prob_90d)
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
    _ensure_loaded()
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
        if d and (d < eff_start or d > eff_end):
            continue
        if risk_category and risk_category.lower() != "all" and row["risk_category"].lower() != risk_category.lower():
            continue
        if notification_type and notification_type.lower() != "all" and str(row["notification_type"]).lower() != notification_type.lower():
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
        "summary": {"total_records": len(filtered), "unique_transformers": len(unique_dtrs), "type_counts": type_counts},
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
