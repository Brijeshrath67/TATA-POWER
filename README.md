# Tata Power — Predictive Maintenance of Distribution Transformers

End-to-end AI/ML, NLP, FastAPI, and React system built on `train.xlsx` (`283` maintenance records across `233` distribution transformers).

## Project Structure
- `backend/data_loader.py` — Excel parser, date normalization, ID imputation (`DTR-001`..`DTR-233`), kVA & zone extraction
- `backend/nlp_extractor.py` — NLP fault & component extractor for technician notes and `parts_serviced`
- `backend/feature_eng.py` — Transformer-level feature aggregation, repeat-issue metrics, and loading/stress proxy
- `backend/ml_pipeline.py` — 5-fold Stratified CV comparison (Gradient Boosting, Random Forest, Logistic Regression), Sigmoid probability calibration, 0–100 risk scoring, and artifact generation
- `backend/recommendations.py` — Failure risk explanation & component-level maintenance recommendation engine
- `backend/main.py` — FastAPI REST API (`/api/summary`, `/api/transformers`, `/api/priority-list`, `/api/model-metrics`, `/api/eda`, `/api/predict`, `/api/export/priority-list.csv`)
- `frontend/` — Vite + React + TypeScript + Tailwind + Recharts dashboard
- `tests/test_pipeline.py` — Automated verification tests

## Quick Start
```bash
chmod +x start.sh
./start.sh
```
Then open `http://127.0.0.1:5173` in your browser.
