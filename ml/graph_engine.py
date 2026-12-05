"""
Transaction graph and graph-based risk score (G).                Owner: Member 2

Accounts are nodes, transactions are directed edges (sender -> receiver).
Accounts that sit at the centre of many money flows get a higher score.
"""

from functools import lru_cache
from pathlib import Path

import joblib
import networkx as nx

_MODELS_DIR = Path(__file__).resolve().parents[1] / "models"
_GRAPH_LOOKUP_PATH = _MODELS_DIR / "graph_lookup.pkl"

# Small fallback graph used when graph_lookup.pkl is absent or an account is unseen.
_SAMPLE_EDGES = [
    ("ACC1001", "ACC2002"),
    ("ACC1002", "ACC2002"),
    ("ACC1003", "ACC2002"),
    ("ACC2002", "ACC9999"),
    ("ACC1004", "ACC1005"),
]


def build_graph(edges: list) -> nx.DiGraph:
    """Build a directed graph from a list of (sender, receiver) pairs."""
    graph = nx.DiGraph()
    graph.add_edges_from(edges)
    return graph


_GRAPH = build_graph(_SAMPLE_EDGES)


@lru_cache(maxsize=1)
def _load_graph_lookup() -> dict | None:
    """Load precomputed device/component graph lookup if trained artifacts exist."""
    if not _GRAPH_LOOKUP_PATH.exists():
        return None
    return joblib.load(_GRAPH_LOOKUP_PATH)


def _resolve_account_key(account_id: str, device_map: dict):
    """Match string or numeric card/account IDs against keys in device_map."""
    if account_id in device_map:
        return account_id
    try:
        numeric_id = int(account_id)
    except (TypeError, ValueError):
        return None
    return numeric_id if numeric_id in device_map else None


def compute_graph_score(account_id: str, receiver_id: str) -> float:
    """
    Return a graph risk score G between 0 and 100.

    Uses the trained device/component lookup in models/graph_lookup.pkl when
    the account exists there, falling back to NetworkX degree centrality on the
    in-memory graph for unseen or demo accounts.
    """
    lookup = _load_graph_lookup()
    if lookup is not None:
        key = _resolve_account_key(account_id, lookup["device"])
        if key is not None:
            device_id = lookup["device"][key]
            dev_degree = lookup["dev_cards"].get(device_id, 1)
            comp_size = lookup["comp_cards"].get(key, 1)
            score = 100.0 * (
                0.6 * min((dev_degree - 1) / 5.0, 1.0)
                + 0.4 * min((comp_size - 1) / 9.0, 1.0)
            )
            return float(round(max(0.0, min(100.0, score)), 2))

    if receiver_id not in _GRAPH:
        return 10.0  # unknown receiver -> small baseline risk

    centrality = nx.degree_centrality(_GRAPH)
    return round(min(100.0, centrality[receiver_id] * 100), 2)
