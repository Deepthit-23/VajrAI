# API Reference

Base URL: `http://localhost:8000/api/v1`
Interactive docs (Swagger UI): `http://localhost:8000/docs`

| Method | Endpoint          | Purpose                                      |
|--------|-------------------|----------------------------------------------|
| POST   | `/predict-fraud`  | Score one transaction and explain the result |
| GET    | `/alerts`         | List recent flagged transactions             |
| POST   | `/feedback`       | Save an analyst's fraud / genuine decision   |
| GET    | `/graph/{account_id}` | Account's transaction network          |

Health check (outside `/api/v1`): `GET http://localhost:8000/` returns
`{"status": "ok", "docs": "/docs"}`.

---

## POST `/predict-fraud`

### Request

```json
{
  "transaction_id": "TXN0001",
  "account_id": "ACC1001",
  "receiver_id": "ACC2002",
  "amount": 1250.0,
  "timestamp": "2026-10-05T02:15:00",
  "merchant_category": "shopping_net",
  "channel": "online",
  "customer_age": 34,
  "gender": "F",
  "city_pop": 150000,
  "customer_lat": 17.385,
  "customer_long": 78.4867,
  "merchant_lat": 19.076,
  "merchant_long": 72.8777
}
```

### Request fields

| Field               | Type            | Required | Notes |
|---------------------|-----------------|----------|-------|
| `transaction_id`    | string          | yes      | Unique per transaction; sending an ID that was already scored returns `409` |
| `account_id`        | string          | yes      | Sender account; not empty |
| `receiver_id`       | string          | yes      | Receiver account or merchant; not empty and not the same as `account_id` |
| `amount`            | number          | yes      | In **US dollars**, must be > 0 (the model was trained on a USD dataset) |
| `timestamp`         | ISO 8601 string | yes      | Used for `hour`, `day_of_week`, `is_night`, and time since the last transaction. At most 1 day in the future (times without a time zone are read as UTC) |
| `merchant_category` | string          | yes      | One of the 14 categories below; anything else returns `422` |
| `channel`           | string          | no       | Default `"online"`. Not used by the model yet |
| `customer_age`      | integer 0–120   | no       | Model feature `age` |
| `gender`            | `"M"` or `"F"`  | no       | Model feature `gender` |
| `city_pop`          | integer ≥ 0     | no       | Population of the customer's city |
| `customer_lat`, `customer_long` | number | no  | Customer location |
| `merchant_lat`, `merchant_long` | number | no  | Merchant location; with the customer location gives `distance_km` |

Optional fields that are left out get a default value in `ml/features.py`,
so a prediction is still returned, but it is less accurate.

**Merchant categories** (the ones the model was trained on):
`entertainment`, `food_dining`, `gas_transport`, `grocery_net`,
`grocery_pos`, `health_fitness`, `home`, `kids_pets`, `misc_net`,
`misc_pos`, `personal_care`, `shopping_net`, `shopping_pos`, `travel`.
Any other value, or a missing category, returns `422`: the model's score
depends strongly on the category, and it never saw a transaction without one.

**Features computed from the account's history** (not sent by the client):
`txn_count_1h`, `amount_to_avg_ratio_30d`, `time_delta_seconds`. These are
read from earlier transactions of the same `account_id` stored in the
database.

### Response `200 OK`

(Example values. `M`, `B`, `G` and `top_drivers` come from the trained
models.)

`summary` is two plain-English sentences written by a free LLM from
`top_drivers` and the component scores: Groq if `GROQ_API_KEY` is set, otherwise
Gemini if `GEMINI_API_KEY` is set. The LLM only rewords these facts; it does
not change the score or the level. With no key, or if the call fails or takes
more than 5 seconds, `summary` is the template sentence
`"This transaction was scored mainly because of: ..."`. The request never
fails because of the LLM. `GROQ_MODEL` / `GEMINI_MODEL` in `.env` change the
model (defaults: `openai/gpt-oss-20b`, `gemini-2.5-flash`).

`top_drivers` are SHAP values from the XGBoost model, in log-odds: positive
pushes towards fraud, negative towards genuine. Related model columns are
combined into one driver, so they add up to the same total:

- `amount`: the `amt` and `log_amt` columns; `value` is the amount in USD
- `merchant_category`: the 14 `category_*` columns; `value` is the category

Other drivers use the model column name (e.g. `hour`, `distance_km`,
`amount_to_avg_ratio_30d`). Alerts saved before this change may still show
the old column names.

```json
{
  "transaction_id": "TXN0001",
  "scores": { "M": 100.0, "B": 65.0, "S": 20.0, "G": 66.67 },
  "risk_score": 70.25,
  "risk_level": "High",
  "action": "analyst_review",
  "top_drivers": [
    { "feature": "amount", "value": 1250.0, "impact": 4.566 },
    { "feature": "hour", "value": 2, "impact": 0.682 },
    { "feature": "time_delta_seconds", "value": 2592000.0, "impact": -0.671 }
  ],
  "summary": "The large amount and the late-night hour raised the fraud score, while the time since the account's previous transaction lowered it. The high scores are fraud model 100.0 and anomaly 65.0."
}
```

### Risk levels

`R = 0.60*M + 0.20*B + 0.15*S + 0.05*G`

| Level    | Range          | Action             |
|----------|----------------|--------------------|
| Low      | 0 ≤ R ≤ 30     | `auto_approve`     |
| Medium   | 30 < R ≤ 60    | `otp_verification` |
| High     | 60 < R ≤ 85    | `analyst_review`   |
| Critical | 85 < R ≤ 100   | `freeze_account`   |

Override rules can raise `risk_level` and `action` (never lower them):
`M ≥ 57.23` → at least High; `M ≥ 90` and (`B ≥ 80` or `S ≥ 40`) → Critical.
`risk_score` is always the weighted sum, so a High alert can have `risk_score` ≤ 60.

`G` is computed from the receiver's recent payments in the database: how many
different accounts paid it in the last hour, and how many of its payments in
the last 30 days the model flagged. A receiver with no history gets `G = 0`.

Spaces around `transaction_id`, `account_id` and `receiver_id` are removed
before anything else.

Invalid input returns `422 Unprocessable Entity`, for example: a missing
required field, an empty ID, `receiver_id` equal to `account_id`, a
`timestamp` more than 1 day in the future, `amount` ≤ 0, `gender` other than
`"M"`/`"F"`, `customer_age` outside 0–120, or a latitude/longitude out of range.

A `transaction_id` that was already scored returns `409 Conflict` with
`{"detail": "Transaction already scored"}`. Nothing is saved, and the models
are not run again. Each transaction is stored once, so it appears once in
`/alerts` and is counted once in `/graph`.

---

## GET `/alerts`

Query parameters:

| Name          | Default | Description                              |
|---------------|---------|------------------------------------------|
| `include_low` | `false` | Also include Low-risk (auto-approved) rows |
| `reviewed`    | omitted | `true` for reviewed only, `false` for pending only; omit for both |
| `limit`       | `50`    | Max rows to return (1–500)               |

Rows are returned newest first. A `limit` outside 1–500 returns `422`.

### Response `200 OK`

```json
[
  {
    "transaction_id": "TXN0001",
    "account_id": "ACC1001",
    "receiver_id": "ACC2002",
    "amount": 1250.0,
    "risk_score": 70.25,
    "risk_level": "High",
    "action": "analyst_review",
    "summary": "This transaction was scored mainly because of: ...",
    "created_at": "2026-10-05 02:15:04",
    "top_drivers": [
      { "feature": "amount", "value": 1250.0, "impact": 4.566 },
      { "feature": "hour", "value": 2, "impact": 0.682 },
      { "feature": "time_delta_seconds", "value": 2592000.0, "impact": -0.671 }
    ],
    "review_label": "fraud",
    "reviewed_at": "2026-10-05 02:20:11"
  }
]
```

`top_drivers` is the same list `/predict-fraud` returned for that
transaction (see above). It is `[]` for transactions scored before drivers
were saved. `review_label` (`"fraud"`, `"genuine"`, or `null`) and `reviewed_at`
reflect the latest feedback saved for that transaction.

---

## POST `/feedback`

### Request

```json
{
  "transaction_id": "TXN0001",
  "label": "fraud",
  "analyst_note": "Customer confirmed card was stolen."
}
```

`label` must be `"fraud"` or `"genuine"`. `analyst_note` is optional.

### Response `200 OK`

```json
{ "status": "saved", "transaction_id": "TXN0001", "label": "fraud" }
```

Returns `404 Not Found` if the transaction was never scored, and
`422 Unprocessable Entity` for any other `label`.

If a transaction gets feedback more than once, every entry is kept;
retraining (`python -m scripts.retrain`) uses the latest one.

---

## GET `/graph/{account_id}`

Returns the account's transaction network for the dashboard's graph view:
the account itself, the accounts it has sent money to or received money
from, and the transfers between them.

Query parameters:

| Name    | Default | Description                                  |
|---------|---------|----------------------------------------------|
| `depth` | `1`     | How many hops from the account to include (1–2) |

### Response `200 OK`

```json
{
  "account_id": "ACC1001",
  "nodes": [
    { "id": "ACC1001", "risk": 72.5, "is_center": true },
    { "id": "ACC2002", "risk": 15.0, "is_center": false },
    { "id": "ACC3003", "risk": 88.0, "is_center": false }
  ],
  "edges": [
    { "source": "ACC1001", "target": "ACC2002", "amount": 1250.0, "count": 3 },
    { "source": "ACC3003", "target": "ACC1001", "amount": 4000.0, "count": 1 }
  ]
}
```

- `nodes[].risk`: average risk score of the transactions that account is in
  (as sender or receiver), 0–100.
- `edges[].amount`: total amount sent from `source` to `target`.
- `edges[].count`: number of transactions between them.

Returns `404 Not Found` if the account has no transactions.

The network is built from every transaction scored so far. `depth=1` gives
the accounts that sent money to or received money from this account;
`depth=2` also includes their neighbours. `depth` outside 1–2 returns `422`.

Frontend: `getGraph(accountId, depth)` in `frontend/src/api/client.js`.
