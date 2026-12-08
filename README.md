# AI-Based Financial Fraud Detection System

An academic mini project that scores every financial transaction with a
**Dynamic Risk Score**, explains *why* it was flagged, and gives analysts a
dashboard to review alerts and send feedback for retraining.

## How it works

Each transaction gets four component scores (each 0–100):

| Score | Source                     | Weight |
|-------|----------------------------|--------|
| **M** | XGBoost fraud probability  | 0.60   |
| **B** | Isolation Forest anomaly   | 0.20   |
| **S** | Sequence / velocity score  | 0.15   |
| **G** | Live transaction-network score | 0.05 |

```
R = 0.60*M + 0.20*B + 0.15*S + 0.05*G
```

| Level    | Range        | Action            |
|----------|--------------|-------------------|
| Low      | 0 – 30       | Auto-approve      |
| Medium   | >30 – 60     | OTP verification  |
| High     | >60 – 85     | Analyst review    |
| Critical | >85 – 100    | Freeze account    |

Two override rules can raise the level (never lower it):

- `M >= 57.23` (the model's own decision threshold) → at least **High**
- `M >= 90` and (`B >= 80` or `S >= 40`) → **Critical**

The weights and rules were chosen on the validation split with
`python -m scripts.tune_risk`. On the test split, 84.2% of frauds reach High or
Critical (31.5% Critical) while 0.045% of genuine transactions are sent to
review. The first version (0.40/0.25/0.20/0.15, no overrides) reached only
46.8%. Details: `ml/risk.py` and `models/metrics.json` → `risk_bands`.

**SHAP** finds the top features behind each score, and a free-tier **LLM**
(Groq or Gemini) turns them into a short plain-English summary.

## Architecture

```
 React + Tailwind dashboard  (frontend/)
            │  HTTP (Axios)
            ▼
 FastAPI backend  (backend/app/)
   POST /api/v1/predict-fraud
            │
            ├─► ml/features.py      transform_raw_transaction()   → features
            ├─► ml/models.py        evaluate_scores()             → M, B, S, G
            │      └─ ml/graph_engine.py                          → G
            ├─► ml/risk.py          compute_risk_score()          → R, level, action
            └─► ml/explain.py       explain()                     → SHAP drivers + summary
            │
            ▼
 SQLite (fraud.db): predictions + analyst feedback
            │
            ▼
 scripts/retrain.py  → retrains models with analyst labels
```

> All ML functions are currently **stubs** returning realistic mock data, so
> the full pipeline runs end to end before any real model is trained.
> Search for `TODO` to find what each role needs to implement.

## Limitations

Know these for the demo and the viva:

- **Synthetic dataset.** The models are trained on Sparkov, a simulated credit
  card dataset. Very high XGBoost scores (test PR-AUC 0.92) are partly because
  simulated fraud follows simple patterns.
- **Amounts are in US dollars.** Sparkov is in USD, so the API and dashboard
  use USD. An amount typed in rupees would look like a huge purchase.
- **The category drives the score.** The model learned Sparkov's patterns:
  the same $300 at 3 PM scores about 99% fraud as `grocery_pos` and about 0%
  as `shopping_net`. That is why `merchant_category` is required.
- **The graph score G is weak here.** Every Sparkov receiver is a merchant and
  fraud comes from stolen cards, so receiver-network signals are close to
  random on this data (validation PR-AUC 0.007 vs 0.006 for random). G is
  computed from the live network and has only 5% weight. The first version
  used a simulated device graph that never matched live accounts.
- **Velocity alone does not raise the level.** Six payments in ten minutes
  raise S from 3 to 56, but if the model (M) sees nothing unusual the
  transaction stays Low: S separates fraud weakly on this data (PR-AUC 0.10).
- **About 11% of frauds stay Low.** The model gives them a low M, and no
  combination of the scores can fix that; it needs a better model or more
  features.
- **A customer's first transaction** gets a fairly high anomaly score B,
  because "no earlier transaction" is filled with a 30-day gap.

## Project structure

```
backend/app/     FastAPI app, schemas, SQLite, routers
ml/              features, models, graph, risk, explain, train
scripts/         retraining script
data/            raw/ and processed/ datasets (not committed)
models/          trained model files (not committed)
notebooks/       exploration notebooks
tests/           contract tests + API tests
docs/            API documentation
frontend/        React + Vite + Tailwind dashboard
```

## Dataset

Training uses the **Credit Card Fraud Detection** dataset by [kartik2112 on Kaggle](https://www.kaggle.com/datasets/kartik2112/fraud-detection). It contains the Sparkov synthetic transaction files `fraudTrain.csv` and `fraudTest.csv`; download the dataset archive from Kaggle and extract both files into `data/raw/` in the project root:

```
data/raw/fraudTrain.csv
data/raw/fraudTest.csv
```

Install the Python requirements listed in [Setup](#setup), then run training from the `VajrAI` project root:

```bash
python -m ml.train
```

Training processes about 1.85 million transactions and fits XGBoost and Isolation Forest models. On a typical CPU this should take several minutes; the exact time depends on your hardware. The generated model files and metrics are saved in `models/`.

## Setup

Requirements: Python 3.10+ and Node.js 18+.

```bash
# 1. Python environment (from the project root)
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS / Linux
pip install -r requirements.txt

# 2. Environment variables
copy .env.example .env          # Windows  (cp on macOS / Linux)
# then add your GROQ_API_KEY (free at console.groq.com) or GEMINI_API_KEY.
# Without a key, summaries use a template sentence. Tests never call the LLM.

# 3. Start the backend  →  http://localhost:8000/docs
uvicorn backend.app.main:app --reload

# 4. Run the tests
pytest

# 5. Start the frontend (in a second terminal)  →  http://localhost:5173
cd frontend
npm install
npm run dev
```

If the backend is not running, the dashboard falls back to
`frontend/src/mock/sampleAlerts.json`.

## Role ownership

| Person | GitHub | Role | Owns |
|--------|--------|------|------|
| Deepthi (Team Lead) | [@Deepthit-23](https://github.com/Deepthit-23) | Backend & integration | `backend/` (API, schemas, database), graph endpoint, `scripts/retrain.py`, `tests/`, `docs/`, PR reviews |
| Sneha | [@Sneham-06](https://github.com/Sneham-06) | Models (done) | `ml/models.py`, `ml/graph_engine.py`, `ml/train.py`, `models/`, reviews ML pull requests |
| Ananya | [@ananyaprabhu378](https://github.com/ananyaprabhu378) | Live features & dashboard | `ml/features.py` (live features from account history), frontend transaction form, alerts filters and polish |
| Dhakshayani | [@Gurram-Dhakshayani](https://github.com/Gurram-Dhakshayani) | Explainability & visuals | `ml/explain.py` (SHAP + LLM summary), `ml/risk.py`, frontend SHAP chart and network graph |

Code comments that say `TODO (Member 1)` belong to Ananya, and
`TODO (Member 3)` to Dhakshayani. `TODO (Member 2)` items that are left
over now belong to Deepthi.

### Module contracts

Do not change these signatures or return keys without telling the team —
`tests/test_contracts.py` checks them.

| Function                                     | Returns                                |
|----------------------------------------------|----------------------------------------|
| `transform_raw_transaction(raw_dict) -> dict` | flat feature dict                      |
| `evaluate_scores(feature_dict) -> dict`      | `{"M", "B", "S", "G"}` (floats 0–100)  |
| `compute_risk_score(scores) -> dict`         | `{"R", "level", "action"}`             |
| `explain(feature_dict, scores) -> dict`      | `{"top_drivers", "summary"}`           |

## Branch naming

Work on one branch per module, named `feature/<module>`, for example:

- `feature/features`
- `feature/models`
- `feature/graph-engine`
- `feature/risk`
- `feature/explain`
- `feature/api`
- `feature/dashboard`

Open a pull request into `main` and make sure `pytest` passes before merging.
