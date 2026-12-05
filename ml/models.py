"""
Component model scores M, B, S, G.                               Owner: Member 2

    M = XGBoost fraud probability       (0-100)
    B = Isolation Forest anomaly score  (0-100)
    S = Sequence / velocity score       (0-100)
    G = Graph score from graph_engine   (0-100)
"""

from ml.graph_engine import compute_graph_score


def _to_100(value: float) -> float:
    """Clamp to 0-100 and round to 2 decimals."""
    return float(round(max(0.0, min(100.0, float(value))), 2))


def evaluate_scores(feature_dict: dict) -> dict:
    """
    Run every model on one transaction's features.

    Args:
        feature_dict: output of ml.features.transform_raw_transaction.

    Returns:
        {"M": float, "B": float, "S": float, "G": float}, each 0-100.
    """
    # TODO (Member 2): STUB - load the trained models from models/ and use them.
    # The mock rules below only make the scores react to the input so the
    # dashboard shows a mix of risk levels during development.
    ratio = feature_dict.get("amount_to_avg_ratio", 1.0)
    is_night = feature_dict.get("is_night", 0)
    txn_count = feature_dict.get("txn_count_last_1h", 1)

    # M: XGBoost - TODO: model.predict_proba(features)[0][1] * 100
    m_score = 10 + ratio * 15 + is_night * 20

    # B: Isolation Forest - TODO: scale -model.score_samples(features) to 0-100
    b_score = 5 + ratio * 12

    # S: velocity - TODO: based on number/amount of recent transactions
    s_score = 10 + (txn_count - 1) * 15 + is_night * 10

    # G: graph centrality (also a stub, see graph_engine.py)
    g_score = compute_graph_score(
        feature_dict.get("account_id", ""), feature_dict.get("receiver_id", "")
    )

    return {
        "M": _to_100(m_score),
        "B": _to_100(b_score),
        "S": _to_100(s_score),
        "G": _to_100(g_score),
    }
