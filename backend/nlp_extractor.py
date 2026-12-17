"""NLP fault, component, and warning-sign extractor for technician maintenance notes."""

from __future__ import annotations

import re
from typing import Any

import pandas as pd

# Precursor / operational patterns (safe for ML features — do not leak breakdown outcome words)
PRECURSOR_PATTERNS: dict[str, str] = {
    "nlp_tyco_box": r"\btyco\s*box\b|\btycobox\b",
    "nlp_oil_issue": r"\boil\b|\btop\s*up\b|\btopup\b",
    "nlp_cable_issue": r"\bcable\b",
    "nlp_dismantled": r"\bdismantl\w*\b|\bdisnental\w*\b|\bdismental\w*\b",
    "nlp_temp_install": r"\btemp\.?\s*power\b|\binstallation\b",
    "nlp_dss_work": r"\bdss\b|\bs/s\b",
    "nlp_dt_work": r"\bdt\b|\bdtr\b|\btfr\b",
    "nlp_preventive_note": r"\bdtpm\b|\bpreventive\b|\bpm\b",
}

# Outcome / severe failure keywords (used for historical breakdown explanation & labeling, NOT ML input)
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


def extract_nlp_features(df: pd.DataFrame) -> pd.DataFrame:
    """Annotate event-level DataFrame with NLP fault flags and human-readable fault tags."""
    out = df.copy()
    text_series = out["notification_text"].fillna("").astype(str).str.lower()
    parts_series = out["parts_serviced_clean"].fillna("").astype(str).str.upper()

    for col, pattern in {**PRECURSOR_PATTERNS, **OUTCOME_PATTERNS}.items():
        out[col] = text_series.str.contains(pattern, regex=True).astype(int)

    out["part_oil"] = (parts_series == "TRANSFORMER OIL").astype(int)
    out["part_breather"] = (parts_series == "BREATHER").astype(int)
    out["part_silica_gel"] = (parts_series == "SILICA GEL").astype(int)
    out["part_buchholz"] = (parts_series == "BUCHHOLTZ RELAY").astype(int)

    def _collect_tags(row: pd.Series) -> list[str]:
        tags: list[str] = []
        for key, label in FAULT_TAG_LABELS.items():
            if int(row.get(key, 0)) == 1:
                tags.append(label)
        if not tags and str(row.get("notification_type", "")) == "Corrective Maintenance":
            tags.append("Unscheduled Corrective Maintenance")
        return tags

    out["extracted_fault_tags"] = out.apply(_collect_tags, axis=1)
    return out


def summarize_notes_for_transformer(events: pd.DataFrame) -> dict[str, Any]:
    """Summarize NLP-extracted faults and technician notes for a single transformer."""
    all_tags: list[str] = []
    for tags in events["extracted_fault_tags"]:
        for t in tags:
            if t not in all_tags:
                all_tags.append(t)

    notes = (
        events.sort_values("malfunct_start_dt", ascending=False)["notification_text"]
        .dropna()
        .astype(str)
        .unique()
        .tolist()
    )
    return {
        "fault_tags": all_tags,
        "recent_notes": notes[:5],
    }
