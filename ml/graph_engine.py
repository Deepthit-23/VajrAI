"""
Transaction graph and graph-based risk score (G).                Owner: Member 2

Accounts are nodes, transactions are directed edges (sender -> receiver).
Accounts that sit at the centre of many money flows get a higher score.
"""

import networkx as nx

# A tiny in-memory graph so the API works before real data is loaded.
# TODO (Member 2): build this from the processed transaction dataset instead.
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


def compute_graph_score(account_id: str, receiver_id: str) -> float:
    """
    Return a graph risk score G between 0 and 100.

    STUB: uses degree centrality of the receiver on the sample graph.
    """
    # TODO (Member 2): STUB - use PageRank / community detection / ring
    # detection on the real graph and calibrate the 0-100 scale.
    if receiver_id not in _GRAPH:
        return 10.0  # unknown receiver -> small baseline risk

    centrality = nx.degree_centrality(_GRAPH)
    return round(min(100.0, centrality[receiver_id] * 100), 2)
