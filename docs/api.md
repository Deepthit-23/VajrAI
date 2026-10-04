# API Reference

Base URL: `http://localhost:8000/api/v1`
Interactive docs (Swagger UI): `http://localhost:8000/docs`

| Method | Endpoint          | Purpose                                      |
|--------|-------------------|----------------------------------------------|
| POST   | `/predict-fraud`  | Score one transaction and explain the result |
| GET    | `/alerts`         | List recent flagged transactions             |
| POST   | `/feedback`       | Save an analyst's fraud / genuine decision   |

---

## POST `/predict-fraud`

### Request

```json
{
  "transaction_id": "TXN0001",
  "account_id": "ACC1001",
  "receiver_id": "ACC2002",
  "amount": 12500.0,
  "timestamp": "2026-10-05T02:15:00",
  "merchant_category": "electronics",
  "channel": "online"
}
```

### Response `200 OK`

(Values below come from the current mock stubs.)

```json
{
  "transaction_id": "TXN0001",
  "scores": { "M": 100.0, "B": 65.0, "S": 20.0, "G": 66.67 },
  "risk_score": 70.25,
  "risk_level": "High",
  "action": "analyst_review",
  "top_drivers": [
    { "feature": "amount_to_avg_ratio", "value": 5.0, "impact": 0.8 },
    { "feature": "is_night", "value": 1, "impact": 0.15 },
    { "feature": "hour", "value": 2, "impact": 0.01 }
  ],
  "summary": "This transaction was scored mainly because of: amount_to_avg_ratio, is_night, hour. Model score M=100.0, anomaly score B=65.0."
}
```

### Risk levels

`R = 0.40*M + 0.25*B + 0.20*S + 0.15*G`

| Level    | Range          | Action             |
|----------|----------------|--------------------|
| Low      | 0 ≤ R ≤ 30     | `auto_approve`     |
| Medium   | 30 < R ≤ 60    | `otp_verification` |
| High     | 60 < R ≤ 85    | `analyst_review`   |
| Critical | 85 < R ≤ 100   | `freeze_account`   |

Invalid input (e.g. missing fields or a negative amount) returns `422 Unprocessable Entity`.

---

## GET `/alerts`

Query parameters:

| Name          | Default | Description                              |
|---------------|---------|------------------------------------------|
| `include_low` | `false` | Also include Low-risk (auto-approved) rows |
| `limit`       | `50`    | Max rows to return (1–500)               |

### Response `200 OK`

```json
[
  {
    "transaction_id": "TXN0001",
    "account_id": "ACC1001",
    "receiver_id": "ACC2002",
    "amount": 12500.0,
    "risk_score": 70.25,
    "risk_level": "High",
    "action": "analyst_review",
    "summary": "This transaction was scored mainly because of: ...",
    "created_at": "2026-10-05 02:15:04"
  }
]
```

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

Returns `404 Not Found` if the transaction was never scored.
