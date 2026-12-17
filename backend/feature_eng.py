"""Transformer-level feature engineering for predictive maintenance."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .nlp_extractor import summarize_notes_for_transformer

# Features used by the supervised ML models (strictly non-leaky operational & precursor signals)
ML_FEATURE_COLUMNS: list[str] = [
    "kva_rating",
    "is_small_kva_63_100",
    "has_preventive_pm",
    "preventive_count",
    "total_events_log",
    "active_span_days",
    "days_since_last_event",
    "recent_90d_events",
    "mean_repair_days",
    "max_repair_days",
    "unresolved_non_pm_count",
    "nlp_tyco_box_cnt",
    "nlp_oil_issue_cnt",
    "nlp_cable_issue_cnt",
    "nlp_temp_install_cnt",
    "nlp_dss_work_cnt",
    "nlp_dt_work_cnt",
    "part_breather_cnt",
    "part_silica_gel_cnt",
    "loading_stress_index",
    "zone_risk_prior",
]


def build_transformer_features(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, dict]]:
    """
    Aggregate event-level records into one row per transformer (`functional_location_text`).
    Returns (features_df, notes_summary_by_dtr_id).
    """
    ref_date = df["malfunct_start_dt"].max()

    # Zone-level historical corrective/breakdown rate (smoothed prior)
    df_tmp = df.copy()
    df_tmp["is_severe_event"] = (
        df_tmp["notification_type"].isin(["Breakdown Maintenance", "Corrective Maintenance"])
    ).astype(int)
    zone_stats = df_tmp.groupby("zone")["is_severe_event"].mean().to_dict()

    records: list[dict] = []
    notes_by_id: dict[str, dict] = {}

    for dtr_id, grp in df.groupby("transformer_id"):
        grp_sorted = grp.sort_values("malfunct_start_dt")
        loc = str(grp_sorted["functional_location_text"].iloc[0])
        maint_id = str(grp_sorted["canonical_maint_id"].iloc[0])
        zone = str(grp_sorted["zone"].iloc[0])
        equip = str(grp_sorted["equipment_text"].mode().iloc[0])
        kva = float(grp_sorted["kva_rating"].median())

        total_events = int(len(grp_sorted))
        breakdown_cnt = int((grp_sorted["notification_type"] == "Breakdown Maintenance").sum())
        corrective_cnt = int((grp_sorted["notification_type"] == "Corrective Maintenance").sum())
        preventive_cnt = int((grp_sorted["notification_type"] == "Preventive Maintenance").sum())

        first_dt = grp_sorted["malfunct_start_dt"].min()
        last_dt = grp_sorted["malfunct_start_dt"].max()
        active_span_days = float((last_dt - first_dt).days) if total_events > 1 else 0.0
        days_since_last = float((ref_date - last_dt).days)

        corr_dates = grp_sorted.loc[
            grp_sorted["notification_type"].isin(["Corrective Maintenance", "Breakdown Maintenance"]),
            "malfunct_start_dt",
        ]
        days_since_last_corr = float((ref_date - corr_dates.max()).days) if len(corr_dates) > 0 else 365.0

        recent_90d_events = int(((ref_date - grp_sorted["malfunct_start_dt"]).dt.days <= 90).sum())

        repair_vals = grp_sorted["repair_duration_days"].dropna()
        mean_repair_days = float(repair_vals.mean()) if len(repair_vals) > 0 else 0.0
        max_repair_days = float(repair_vals.max()) if len(repair_vals) > 0 else 0.0

        non_pm = grp_sorted[grp_sorted["notification_type"] != "Preventive Maintenance"]
        unresolved_non_pm = int(non_pm["malfunct_end_dt"].isna().sum())

        # NLP & parts counts
        nlp_tyco = int(grp_sorted["nlp_tyco_box"].sum())
        nlp_oil = int(grp_sorted["nlp_oil_issue"].sum())
        nlp_cable = int(grp_sorted["nlp_cable_issue"].sum())
        nlp_dismantled = int(grp_sorted["nlp_dismantled"].sum())
        nlp_temp = int(grp_sorted["nlp_temp_install"].sum())
        nlp_dss = int(grp_sorted["nlp_dss_work"].sum())
        nlp_dt = int(grp_sorted["nlp_dt_work"].sum())
        nlp_burnt = int(grp_sorted["nlp_burnt"].sum())
        nlp_failed = int(grp_sorted["nlp_failed"].sum())

        part_oil = int(grp_sorted["part_oil"].sum())
        part_breather = int(grp_sorted["part_breather"].sum())
        part_silica = int(grp_sorted["part_silica_gel"].sum())
        part_buchholz = int(grp_sorted["part_buchholz"].sum())
        critical_parts_cnt = part_oil + part_buchholz

        is_small_kva = int(kva <= 100.0)
        # Loading & operational stress proxy: smaller capacity units + frequent visits + long repair durations + no PM
        loading_stress_index = round(
            min(
                100.0,
                (25.0 if kva <= 63 else (15.0 if kva <= 100 else 8.0))
                + min(35.0, (corrective_cnt + breakdown_cnt * 2) * 10.0)
                + min(20.0, max_repair_days * 1.2)
                + (15.0 if preventive_cnt == 0 else 0.0)
                + min(15.0, (part_oil + part_buchholz + part_breather + part_silica) * 7.5),
            ),
            2,
        )

        # Supervised target: historical severe risk / failure-prone transformer
        y_high_risk = int(
            breakdown_cnt >= 1
            or corrective_cnt >= 2
            or critical_parts_cnt >= 1
            or nlp_dismantled >= 1
        )

        notes_by_id[dtr_id] = summarize_notes_for_transformer(grp_sorted)

        # Build event timeline for UI drilldown
        timeline = []
        for _, ev in grp_sorted.sort_values("malfunct_start_dt", ascending=False).iterrows():
            timeline.append(
                {
                    "date": ev["malfunct_start_dt"].strftime("%Y-%m-%d") if pd.notna(ev["malfunct_start_dt"]) else None,
                    "end_date": ev["malfunct_end_dt"].strftime("%Y-%m-%d") if pd.notna(ev["malfunct_end_dt"]) else None,
                    "type": str(ev["notification_type"]),
                    "note": str(ev["notification_text"]),
                    "parts_serviced": str(ev["parts_serviced"]) if pd.notna(ev["parts_serviced"]) else None,
                    "repair_days": float(ev["repair_duration_days"]) if pd.notna(ev["repair_duration_days"]) else None,
                    "fault_tags": list(ev["extracted_fault_tags"]),
                }
            )
        notes_by_id[dtr_id]["timeline"] = timeline

        records.append(
            {
                "transformer_id": dtr_id,
                "canonical_maint_id": maint_id,
                "functional_location_text": loc,
                "zone": zone,
                "equipment_text": equip,
                "kva_rating": kva,
                "is_small_kva_63_100": is_small_kva,
                "total_events": total_events,
                "total_events_log": float(np.log1p(total_events)),
                "breakdown_count": breakdown_cnt,
                "corrective_count": corrective_cnt,
                "preventive_count": preventive_cnt,
                "has_preventive_pm": int(preventive_cnt > 0),
                "active_span_days": active_span_days,
                "days_since_last_event": days_since_last,
                "days_since_last_corrective": days_since_last_corr,
                "recent_90d_events": recent_90d_events,
                "mean_repair_days": round(mean_repair_days, 2),
                "max_repair_days": round(max_repair_days, 2),
                "unresolved_non_pm_count": unresolved_non_pm,
                "nlp_tyco_box_cnt": nlp_tyco,
                "nlp_oil_issue_cnt": nlp_oil,
                "nlp_cable_issue_cnt": nlp_cable,
                "nlp_dismantled_cnt": nlp_dismantled,
                "nlp_temp_install_cnt": nlp_temp,
                "nlp_dss_work_cnt": nlp_dss,
                "nlp_dt_work_cnt": nlp_dt,
                "nlp_burnt_cnt": nlp_burnt,
                "nlp_failed_cnt": nlp_failed,
                "part_oil_cnt": part_oil,
                "part_breather_cnt": part_breather,
                "part_silica_gel_cnt": part_silica,
                "part_buchholz_cnt": part_buchholz,
                "critical_parts_cnt": critical_parts_cnt,
                "loading_stress_index": loading_stress_index,
                "zone_risk_prior": round(float(zone_stats.get(zone, 0.5)), 4),
                "first_event_date": first_dt.strftime("%Y-%m-%d") if pd.notna(first_dt) else None,
                "last_event_date": last_dt.strftime("%Y-%m-%d") if pd.notna(last_dt) else None,
                "y_high_risk": y_high_risk,
            }
        )

    feat_df = pd.DataFrame(records)
    return feat_df, notes_by_id
