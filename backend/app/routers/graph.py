"""
GET /api/v1/graph/{account_id}                                    Owner: Team Lead

Returns an account's transaction network for the dashboard's graph view.
Built from every scored transaction: accounts are nodes, money transfers
(sender -> receiver) are edges.
"""

from collections import defaultdict

import networkx as nx
from fastapi import APIRouter, HTTPException, Query

from backend.app import database
from backend.app.schemas import GraphOut

router = APIRouter()


def build_transfer_graph(transfers: list) -> nx.DiGraph:
    """
    One edge per (sender, receiver) pair with the total amount and count.
    Each node gets `risk`: the average risk score of the transactions it is in.
    """
    graph = nx.DiGraph()
    risk_scores = defaultdict(list)

    for t in transfers:
        sender, receiver = t["account_id"], t["receiver_id"]
        if graph.has_edge(sender, receiver):
            graph[sender][receiver]["amount"] += t["amount"]
            graph[sender][receiver]["count"] += 1
        else:
            graph.add_edge(sender, receiver, amount=t["amount"], count=1)
        risk_scores[sender].append(t["risk_score"])
        risk_scores[receiver].append(t["risk_score"])

    for node, scores in risk_scores.items():
        graph.nodes[node]["risk"] = round(sum(scores) / len(scores), 2)
    return graph


@router.get("/graph/{account_id}", response_model=GraphOut)
def get_account_graph(
    account_id: str,
    depth: int = Query(1, ge=1, le=2, description="Hops from the account to include"),
):
    graph = build_transfer_graph(database.get_transfers())
    if account_id not in graph:
        raise HTTPException(status_code=404, detail="No transactions for this account")

    # Neighbours in both directions: money sent and money received.
    subgraph = nx.ego_graph(graph, account_id, radius=depth, undirected=True)

    nodes = [
        {"id": node, "risk": data["risk"], "is_center": node == account_id}
        for node, data in subgraph.nodes(data=True)
    ]
    edges = [
        {
            "source": sender,
            "target": receiver,
            "amount": round(data["amount"], 2),
            "count": data["count"],
        }
        for sender, receiver, data in subgraph.edges(data=True)
    ]
    return {"account_id": account_id, "nodes": nodes, "edges": edges}
