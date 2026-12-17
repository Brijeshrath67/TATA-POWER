"""Risk explanation and maintenance recommendation engine."""

from __future__ import annotations

from typing import Any


def classify_risk_category(risk_score: float) -> str:
    if risk_score >= 75.0:
        return "Critical"
    if risk_score >= 55.0:
        return "High"
    if risk_score >= 30.0:
        return "Medium"
    return "Low"


def _priority_from_category(category: str) -> str:
    return {
        "Critical": "P1 - Immediate (Within 48 hrs)",
        "High": "P2 - Urgent (Within 7 days)",
        "Medium": "P3 - Scheduled (Within 30 days)",
        "Low": "P4 - Routine Preventive Cycle",
    }[category]


def build_explanation_and_actions(row: dict[str, Any], notes_info: dict[str, Any]) -> dict[str, Any]:
    """Generate structured risk explanation and recommended maintenance actions for a transformer."""
    category = classify_risk_category(float(row["risk_score"]))
    fault_tags: list[str] = notes_info.get("fault_tags", [])

    # 1. Main contributing factors (ranked)
    drivers: list[dict[str, Any]] = []
    if row["breakdown_count"] > 0:
        drivers.append({
            "factor": "Historical Breakdown Events",
            "impact": "High",
            "detail": f"{int(row['breakdown_count'])} recorded breakdown failure(s) requiring emergency intervention.",
        })
    if row["corrective_count"] >= 2:
        drivers.append({
            "factor": "Repeated Corrective Maintenance",
            "impact": "High",
            "detail": f"{int(row['corrective_count'])} unscheduled corrective visits indicate recurring unresolved faults.",
        })
    elif row["corrective_count"] == 1:
        drivers.append({
            "factor": "Prior Corrective Intervention",
            "impact": "Medium",
            "detail": "1 corrective maintenance event logged; monitor for recurrence.",
        })
    if row["part_buchholz_cnt"] > 0 or row["part_oil_cnt"] > 0 or row["nlp_oil_issue_cnt"] > 0:
        drivers.append({
            "factor": "Internal Cooling / Insulation Warning",
            "impact": "High",
            "detail": "Oil top-up/servicing or Buchholz relay activity signals internal thermal or dielectric stress.",
        })
    if row["part_breather_cnt"] > 0 or row["part_silica_gel_cnt"] > 0:
        drivers.append({
            "factor": "Moisture Ingress Risk (Breather / Silica Gel)",
            "impact": "Medium",
            "detail": "Breather or silica gel servicing indicates humidity/seal degradation.",
        })
    if row["nlp_tyco_box_cnt"] > 0 or row["nlp_cable_issue_cnt"] > 0:
        drivers.append({
            "factor": "LT/HT Termination & Cable Stress",
            "impact": "Medium",
            "detail": "Tyco box or cable replacement notes indicate connection/termination heating or fault risk.",
        })
    if row["has_preventive_pm"] == 0:
        drivers.append({
            "factor": "Missing Preventive Maintenance (DTPM)",
            "impact": "Medium",
            "detail": "No scheduled DTPM preventive inspection recorded in the observation window.",
        })
    if row["is_small_kva_63_100"] == 1:
        drivers.append({
            "factor": f"Small-Capacity Unit ({int(row['kva_rating'])} kVA)",
            "impact": "Medium",
            "detail": "63–100 kVA units show disproportionately higher historical breakdown rates under peak load.",
        })
    if row["unresolved_non_pm_count"] > 0:
        drivers.append({
            "factor": "Unclosed Malfunction Record",
            "impact": "High",
            "detail": f"{int(row['unresolved_non_pm_count'])} non-preventive record(s) without a logged completion date.",
        })

    if not drivers:
        drivers.append({
            "factor": "Normal Preventive Profile",
            "impact": "Low",
            "detail": "Only scheduled DTPM preventive maintenance recorded with no recurring faults.",
        })

    # 2. Structured patterns
    breakdown_pattern = (
        f"{int(row['breakdown_count'])} breakdown(s) logged"
        + (" — burnt/failed unit history." if row["nlp_burnt_cnt"] > 0 or row["nlp_failed_cnt"] > 0 else ".")
        if row["breakdown_count"] > 0
        else "No prior breakdown events recorded."
    )

    repeat_pattern = (
        f"High recurrence: {int(row['corrective_count'])} corrective visits across {int(row['active_span_days'])} days."
        if row["corrective_count"] >= 2
        else (
            f"Single corrective visit; {int(row['preventive_count'])} preventive check(s)."
            if row["corrective_count"] == 1
            else f"Preventive-only history ({int(row['preventive_count'])} DTPM check(s))."
        )
    )

    loading_pattern = (
        f"Elevated stress index ({row['loading_stress_index']}/100) on {int(row['kva_rating'])} kVA unit"
        + (f" with up to {int(row['max_repair_days'])}d repair outage." if row["max_repair_days"] > 0 else ".")
    )

    # 3. Component inspection & recommended actions
    components: list[str] = []
    problems: list[str] = []
    actions: list[str] = []

    if row["breakdown_count"] > 0 or row["nlp_burnt_cnt"] > 0 or row["nlp_dismantled_cnt"] > 0:
        components.extend(["HV/LV Windings & Core", "Protection Fuse / Circuit Breaker"])
        problems.append("Winding insulation breakdown, thermal overload, or post-replacement alignment issues")
        actions.append("Perform Megger insulation resistance & winding resistance test; verify protection coordination")

    if row["part_oil_cnt"] > 0 or row["nlp_oil_issue_cnt"] > 0 or row["part_buchholz_cnt"] > 0:
        components.extend(["Cooling Radiators & Oil Tank", "Buchholz Relay & Conservator"])
        problems.append("Dielectric oil degradation, gasket leaks, or incipient internal arcing/gas accumulation")
        actions.append("Conduct Dissolved Gas Analysis (DGA), BDV oil test, and inspect tank/gasket seals")

    if row["part_breather_cnt"] > 0 or row["part_silica_gel_cnt"] > 0:
        components.append("Silica Gel Breather Assembly")
        problems.append("Moisture ingress reducing transformer oil dielectric strength")
        actions.append("Replace saturated silica gel and check breather oil cup seal")

    if row["nlp_tyco_box_cnt"] > 0 or row["nlp_cable_issue_cnt"] > 0:
        components.extend(["Tyco Distribution Box", "HT/LT Cable Terminations & Bushings"])
        problems.append("Loose lugs, contact overheating, or cable insulation tracking")
        actions.append("Run infrared thermography on terminations; tighten/replace Tyco box lugs and cable joints")

    if not components:
        if category in ("Critical", "High"):
            components.extend(["Cooling System & Oil Level", "Bushings & Tap Changer"])
            problems.append("Potential thermal stress or unscheduled load spike")
            actions.append("Immediate field inspection, thermal scan, and oil level verification")
        elif category == "Medium":
            components.extend(["General External Assembly", "Oil Gauge & Breather"])
            problems.append("Early-stage wear or missed preventive maintenance cycle")
            actions.append("Schedule DTPM preventive inspection and load balancing check")
        else:
            components.append("Standard DTPM Checklist")
            problems.append("No active anomaly detected")
            actions.append("Continue routine periodic preventive maintenance")

    # Deduplicate preserving order
    components = list(dict.fromkeys(components))
    problems = list(dict.fromkeys(problems))
    actions = list(dict.fromkeys(actions))

    primary_action = actions[0]
    if category == "Critical":
        headline_action = f"Immediate inspection — {primary_action}"
    elif category == "High":
        headline_action = f"Urgent inspection — {primary_action}"
    elif category == "Medium":
        headline_action = f"Schedule inspection — {primary_action}"
    else:
        headline_action = "Routine preventive maintenance"

    return {
        "risk_category": category,
        "inspection_priority": _priority_from_category(category),
        "headline_action": headline_action,
        "explanation": {
            "contributing_factors": drivers,
            "breakdown_patterns": breakdown_pattern,
            "repeated_maintenance_issues": repeat_pattern,
            "loading_stress_patterns": loading_pattern,
            "extracted_faults": fault_tags if fault_tags else ["No specific fault keywords in notes"],
        },
        "recommendations": {
            "components_to_inspect": components,
            "potential_problems": problems,
            "suggested_actions": actions,
        },
    }
