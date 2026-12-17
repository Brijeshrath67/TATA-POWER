"""End-to-end ML training, calibration, evaluation, and risk scoring pipeline."""

from __future__ import annotations

import json
import pickle
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from .data_loader import DEFAULT_XLSX_PATH, load_and_clean_data
from .feature_eng import ML_FEATURE_COLUMNS, build_transformer_features
from .nlp_extractor import extract_nlp_features
from .recommendations import build_explanation_and_actions

ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"


def _compute_composite_risk_score(row: pd.Series, prob_90d: float) -> float:
    """
    Combine calibrated ML 90-day failure probability (55%) with
    operational severity & recurrence indicators (45%) into a 0-100 risk score.
    """
    ml_component = prob_90d * 55.0

    severity = 0.0
    severity += min(18.0, float(row["breakdown_count"]) * 14.0)
    severity += min(14.0, max(0, int(row["corrective_count"]) - 1) * 4.5 + (3.0 if row["corrective_count"] == 1 else 0.0))
    severity += min(6.0, float(row["critical_parts_cnt"]) * 4.0)
    severity += 4.0 if row["unresolved_non_pm_count"] > 0 else 0.0
    severity += min(3.0, float(row["loading_stress_index"]) / 33.3)

    score = min(99.5, max(2.0, ml_component + severity))
    return round(score, 1)


def _compute_eda_summary(events_df: pd.DataFrame, feat_df: pd.DataFrame) -> dict[str, Any]:
    """Compute EDA statistics from the cleaned dataset."""
    type_counts = events_df["notification_type"].value_counts().to_dict()
    parts_counts = events_df["parts_serviced"].dropna().value_counts().to_dict()

    kva_breakdown = (
        feat_df.groupby("kva_rating")
        .agg(
            transformers=("transformer_id", "count"),
            breakdowns=("breakdown_count", "sum"),
            corrective=("corrective_count", "sum"),
        )
        .reset_index()
        .sort_values("kva_rating")
        .to_dict(orient="records")
    )

    zone_summary = (
        feat_df.groupby("zone")
        .agg(
            transformers=("transformer_id", "count"),
            breakdowns=("breakdown_count", "sum"),
            corrective=("corrective_count", "sum"),
            preventive=("preventive_count", "sum"),
        )
        .reset_index()
        .sort_values("transformers", ascending=False)
        .to_dict(orient="records")
    )

    # Monthly trend of events
    events_tmp = events_df.dropna(subset=["malfunct_start_dt"]).copy()
    events_tmp["month"] = events_tmp["malfunct_start_dt"].dt.to_period("M").astype(str)
    monthly = (
        events_tmp.groupby(["month", "notification_type"])
        .size()
        .unstack(fill_value=0)
        .reset_index()
        .sort_values("month")
        .to_dict(orient="records")
    )

    # NLP fault tag distribution
    tag_counts: dict[str, int] = {}
    for tags in events_df["extracted_fault_tags"]:
        for t in tags:
            tag_counts[t] = tag_counts.get(t, 0) + 1
    top_fault_tags = [
        {"fault": k, "count": v}
        for k, v in sorted(tag_counts.items(), key=lambda x: x[1], reverse=True)
    ]

    return {
        "total_records": int(len(events_df)),
        "total_transformers": int(len(feat_df)),
        "date_range": {
            "start": events_df["malfunct_start_dt"].min().strftime("%Y-%m-%d"),
            "end": events_df["malfunct_start_dt"].max().strftime("%Y-%m-%d"),
        },
        "notification_type_counts": type_counts,
        "parts_serviced_counts": parts_counts,
        "kva_distribution": kva_breakdown,
        "zone_summary": zone_summary,
        "monthly_events": monthly,
        "top_fault_tags": top_fault_tags,
    }


def run_pipeline(xlsx_path: Path | str = DEFAULT_XLSX_PATH, save_artifacts: bool = True) -> dict[str, Any]:
    """Execute the full data -> NLP -> features -> ML -> calibration -> scoring pipeline."""
    events_df, _ = load_and_clean_data(xlsx_path)
    events_df = extract_nlp_features(events_df)
    feat_df, notes_by_id = build_transformer_features(events_df)

    X = feat_df[ML_FEATURE_COLUMNS].fillna(0.0).to_numpy(dtype=float)
    y = feat_df["y_high_risk"].to_numpy(dtype=int)

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)

    candidates = {
        "Random Forest": RandomForestClassifier(
            n_estimators=300, max_depth=6, min_samples_leaf=2, class_weight="balanced", random_state=42
        ),
        "Gradient Boosting": GradientBoostingClassifier(
            n_estimators=150, max_depth=3, learning_rate=0.05, subsample=0.85, random_state=42
        ),
        "Logistic Regression": Pipeline(
            [
                ("scaler", StandardScaler()),
                ("clf", LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)),
            ]
        ),
    }

    model_results: list[dict[str, Any]] = []
    oof_probs: dict[str, np.ndarray] = {}

    for name, est in candidates.items():
        probs = cross_val_predict(est, X, y, cv=cv, method="predict_proba")[:, 1]
        preds = (probs >= 0.5).astype(int)
        oof_probs[name] = probs
        model_results.append(
            {
                "model": name,
                "roc_auc": round(float(roc_auc_score(y, probs)), 4),
                "pr_auc": round(float(average_precision_score(y, probs)), 4),
                "f1": round(float(f1_score(y, preds, zero_division=0)), 4),
                "precision": round(float(precision_score(y, preds, zero_division=0)), 4),
                "recall": round(float(recall_score(y, preds, zero_division=0)), 4),
                "brier_score": round(float(brier_score_loss(y, probs)), 4),
            }
        )

    model_results.sort(key=lambda r: (r["roc_auc"], r["pr_auc"]), reverse=True)
    best_model_name = model_results[0]["model"]
    best_base_est = candidates[best_model_name]

    # Calibrated 90-day probability model
    calibrated_model = CalibratedClassifierCV(estimator=best_base_est, method="sigmoid", cv=cv)
    calibrated_model.fit(X, y)

    # Out-of-fold calibrated probabilities for unbiased scoring on training set
    oof_cal_probs = cross_val_predict(
        CalibratedClassifierCV(estimator=best_base_est, method="sigmoid", cv=3),
        X,
        y,
        cv=cv,
        method="predict_proba",
    )[:, 1]

    # Fit base estimator on full data for feature importances
    best_base_est.fit(X, y)
    if hasattr(best_base_est, "feature_importances_"):
        importances = best_base_est.feature_importances_
    elif isinstance(best_base_est, Pipeline) and hasattr(best_base_est.named_steps["clf"], "coef_"):
        importances = np.abs(best_base_est.named_steps["clf"].coef_[0])
        importances = importances / (importances.sum() + 1e-9)
    else:
        importances = np.ones(len(ML_FEATURE_COLUMNS)) / len(ML_FEATURE_COLUMNS)

    feature_importances = [
        {"feature": col, "importance": round(float(imp), 4)}
        for col, imp in sorted(zip(ML_FEATURE_COLUMNS, importances), key=lambda x: x[1], reverse=True)
    ]

    # Score and enrich every transformer
    scored_rows: list[dict[str, Any]] = []
    for idx, row in feat_df.iterrows():
        prob_90d = float(np.clip(oof_cal_probs[idx], 0.01, 0.99))
        risk_score = _compute_composite_risk_score(row, prob_90d)
        row_dict = row.to_dict()
        row_dict["prob_90d"] = round(prob_90d, 4)
        row_dict["prob_90d_pct"] = round(prob_90d * 100.0, 1)
        row_dict["risk_score"] = risk_score

        dtr_id = str(row["transformer_id"])
        notes_info = notes_by_id.get(dtr_id, {"fault_tags": [], "recent_notes": [], "timeline": []})
        expl_actions = build_explanation_and_actions(row_dict, notes_info)

        scored_rows.append(
            {
                "transformer_id": dtr_id,
                "canonical_maint_id": row_dict["canonical_maint_id"],
                "functional_location_text": row_dict["functional_location_text"],
                "zone": row_dict["zone"],
                "equipment_text": row_dict["equipment_text"],
                "kva_rating": int(row_dict["kva_rating"]),
                "risk_score": risk_score,
                "risk_category": expl_actions["risk_category"],
                "prob_90d": row_dict["prob_90d"],
                "prob_90d_pct": row_dict["prob_90d_pct"],
                "inspection_priority": expl_actions["inspection_priority"],
                "headline_action": expl_actions["headline_action"],
                "total_events": int(row_dict["total_events"]),
                "breakdown_count": int(row_dict["breakdown_count"]),
                "corrective_count": int(row_dict["corrective_count"]),
                "preventive_count": int(row_dict["preventive_count"]),
                "mean_repair_days": float(row_dict["mean_repair_days"]),
                "max_repair_days": float(row_dict["max_repair_days"]),
                "loading_stress_index": float(row_dict["loading_stress_index"]),
                "first_event_date": row_dict["first_event_date"],
                "last_event_date": row_dict["last_event_date"],
                "days_since_last_event": int(row_dict["days_since_last_event"]),
                "explanation": expl_actions["explanation"],
                "recommendations": expl_actions["recommendations"],
                "recent_notes": notes_info.get("recent_notes", []),
                "timeline": notes_info.get("timeline", []),
            }
        )

    # Sort highest risk first and assign 1-based rank
    scored_rows.sort(key=lambda r: (r["risk_score"], r["prob_90d"], r["breakdown_count"], r["corrective_count"]), reverse=True)
    for rank_idx, item in enumerate(scored_rows, start=1):
        item["rank"] = rank_idx

    eda_summary = _compute_eda_summary(events_df, feat_df)
    model_metrics = {
        "best_model": best_model_name,
        "target_positive_rate": round(float(y.mean()), 4),
        "target_positive_count": int(y.sum()),
        "total_transformers": int(len(y)),
        "cv_folds": 5,
        "models": model_results,
        "feature_importances": feature_importances,
    }

    if save_artifacts:
        ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
        with open(ARTIFACTS_DIR / "model.pkl", "wb") as f:
            pickle.dump({"model": calibrated_model, "feature_columns": ML_FEATURE_COLUMNS}, f)
        with open(ARTIFACTS_DIR / "predictions.json", "w", encoding="utf-8") as f:
            json.dump(scored_rows, f, indent=2)
        with open(ARTIFACTS_DIR / "model_metrics.json", "w", encoding="utf-8") as f:
            json.dump(model_metrics, f, indent=2)
        with open(ARTIFACTS_DIR / "eda_summary.json", "w", encoding="utf-8") as f:
            json.dump(eda_summary, f, indent=2)

    return {
        "predictions": scored_rows,
        "model_metrics": model_metrics,
        "eda_summary": eda_summary,
    }


if __name__ == "__main__":
    res = run_pipeline(save_artifacts=True)
    print("=== Model Comparison (5-Fold Stratified CV) ===")
    for m in res["model_metrics"]["models"]:
        print(m)
    print("\n=== Top 12 Highest-Risk Transformers ===")
    for r in res["predictions"][:12]:
        print(
            f"#{r['rank']:2d} | {r['transformer_id']} | {r['risk_category']:8s} | "
            f"Score={r['risk_score']:5.1f} | P(90d)={r['prob_90d_pct']:5.1f}% | "
            f"{r['functional_location_text']} | {r['headline_action']}"
        )
