"""End-to-end tests for Tata Power Predictive Maintenance pipeline and FastAPI backend."""

from fastapi.testclient import TestClient

from backend.data_loader import load_and_clean_data
from backend.main import app
from backend.ml_pipeline import run_pipeline
from backend.nlp_extractor import extract_nlp_features

client = TestClient(app)


def test_data_cleaning_and_nlp():
    df, mapping = load_and_clean_data()
    assert len(df) == 283
    assert len(mapping) == 233
    assert df["transformer_id"].isna().sum() == 0
    assert df["malfunct_start_dt"].isna().sum() == 0

    df_nlp = extract_nlp_features(df)
    assert df_nlp["nlp_tyco_box"].sum() >= 20
    assert df_nlp["part_buchholz"].sum() == 1
    assert df_nlp["part_oil"].sum() == 9


def test_ml_pipeline_outputs():
    res = run_pipeline(save_artifacts=False)
    metrics = res["model_metrics"]
    preds = res["predictions"]

    assert len(preds) == 233
    assert metrics["models"][0]["roc_auc"] >= 0.90

    ranks = [p["rank"] for p in preds]
    assert ranks == list(range(1, 234))

    top = preds[0]
    assert 0 <= top["risk_score"] <= 100
    assert top["risk_category"] in {"Critical", "High", "Medium", "Low"}
    assert 1.0 <= top["prob_90d_pct"] <= 99.0
    assert len(top["explanation"]["contributing_factors"]) >= 1
    assert len(top["recommendations"]["components_to_inspect"]) >= 1
    assert len(top["recommendations"]["suggested_actions"]) >= 1


def test_fastapi_endpoints():
    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"

    r_sum = client.get("/api/summary")
    assert r_sum.status_code == 200
    assert r_sum.json()["total_transformers"] == 233

    r_tr = client.get("/api/transformers?risk_category=Critical")
    assert r_tr.status_code == 200
    assert r_tr.json()["total"] >= 1

    r_detail = client.get("/api/transformers/DTR-050")
    assert r_detail.status_code == 200
    assert r_detail.json()["transformer_id"] == "DTR-050"

    r_prio = client.get("/api/priority-list")
    assert r_prio.status_code == 200
    assert len(r_prio.json()["items"]) > 0

    r_csv = client.get("/api/export/priority-list.csv")
    assert r_csv.status_code == 200
    assert "Transformer ID" in r_csv.text

    r_pred = client.post(
        "/api/predict",
        json={
            "transformer_id": "DTR-TEST",
            "kva_rating": 63,
            "total_events": 4,
            "breakdown_count": 1,
            "corrective_count": 2,
            "preventive_count": 0,
            "mean_repair_days": 10,
            "max_repair_days": 15,
            "technician_note": "DTR oil topup and tyco box burnt",
            "parts_serviced": "TRANSFORMER OIL",
        },
    )
    assert r_pred.status_code == 200
    body = r_pred.json()
    assert body["risk_category"] in {"Critical", "High"}
    assert body["prob_90d_pct"] > 50.0
