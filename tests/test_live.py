"""
Tests for the live Bitcoin checks and the real card model. None of them needs
the internet: the feed thread is never started and lookups are replaced.
"""

import os

os.environ["DATABASE_URL"] = "sqlite:///./test_fraud.db"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend.app import database, live, lookup  # noqa: E402
from backend.app.main import app  # noqa: E402
from ml import bitcoin, real_cards  # noqa: E402

API = "/api/v1"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        with database.get_connection() as conn:
            conn.execute("DELETE FROM live_payments")
        yield c


@pytest.fixture
def monitor(monkeypatch):
    m = live.Monitor()
    m.price = {"USD": 50_000, "INR": 4_000_000}
    monkeypatch.setattr(m, "start", lambda: None)
    for module in ("backend.app.live", "backend.app.lookup", "backend.app.routers.live"):
        monkeypatch.setattr(f"{module}.monitor", m)
    return m


def raw(txid, inputs, outputs, size=250):
    """One message in the live feed's format. Values are in bitcoin."""
    sats = lambda rows: [{"addr": a, "value": round(v * bitcoin.SATS)} for a, v in rows]  # noqa: E731
    return {"hash": txid.ljust(64, "0"), "time": 1_797_000_000, "size": size,
            "inputs": [{"prev_out": i} for i in sats(inputs)], "out": sats(outputs)}


def judge(*args, **kwargs):
    return bitcoin.assess(bitcoin.from_blockchain_info(raw(*args)), **kwargs)


def codes(result):
    return {r["code"] for r in result["reasons"]}


def test_ordinary_payment_is_low():
    result = judge("a1", [("alice", 0.0101)], [("bob", 0.004), ("alice2", 0.006)])
    assert result["risk_level"] == "Low"


def test_watchlisted_address_is_critical_on_either_side():
    bad = next(iter(bitcoin.load_watchlist()))
    for args in (([(bad, 0.01)], [("bob", 0.009)]), ([("alice", 0.01)], [(bad, 0.009)])):
        result = judge("a2", *args)
        assert (result["risk_level"], result["risk_score"]) == ("Critical", 100)
        assert result["watchlist_hits"][0]["address"] == bad


def test_money_from_a_watchlisted_address_one_step_back_is_high():
    result = judge("a3", [("alice", 0.01)], [("bob", 0.009)], traced=[{"address": "x", "name": "Ransomware, Test"}])
    assert result["risk_level"] in ("High",)


def test_mixing_is_recognised():
    result = judge("a4", [(f"in{i}", 0.101) for i in range(8)], [(f"out{i}", 0.1) for i in range(8)], 1600)
    assert "mixing" in codes(result)


def test_without_watchlist_never_critical():
    result = judge("a5", [(f"in{i}", 900.0) for i in range(30)], [(f"out{i}", 890.0) for i in range(30)], 9000)
    assert result["risk_level"] != "Critical"


def test_fast_chain_counts_steps_and_ignores_own_change():
    memory = bitcoin.Memory()
    step = lambda n, a, b: memory.observe(  # noqa: E731
        bitcoin.from_blockchain_info(raw(f"c{n}", [(a, 1)], [(b, 0.5), (a, 0.49)])), now=1000 + n)
    assert [step(n, f"w{n}", f"w{n + 1}")["chain"] for n in range(4)] == [1, 2, 3, 4]
    same = bitcoin.Memory()
    for n in range(4):
        seen = same.observe(bitcoin.from_blockchain_info(raw(f"d{n}", [("me", 1)], [(f"shop{n}", 0.5), ("me", 0.49)])), now=n)
    assert seen == {"chain": 1, "chain_seconds": None, "repeats": 4}


def test_live_feed_counts_and_returns_only_new_payments(client, monitor):
    monitor.take(raw("e1", [("a", 1)], [("b", 0.9)]), "live")
    monitor.take(raw("e1", [("a", 1)], [("b", 0.9)]), "live")  # repeated message
    monitor.take(raw("e2", [("c", 1)], [("d", 0.9)]), "recording")  # late, other source
    body = client.get(f"{API}/live").json()
    assert body["payments"] == 1 and body["status"] == "live"
    assert body["items"][0]["usd"] == 45_000
    assert client.get(f"{API}/live", params={"after": body["seq"]}).json()["items"] == []


def test_flagged_payment_is_saved_and_can_be_reviewed(client, monitor):
    bad = next(iter(bitcoin.load_watchlist()))
    monitor.take(raw("f1", [("a", 1)], [(bad, 0.9)]), "live")
    txid = "f1".ljust(64, "0")
    case = next(c for c in client.get(f"{API}/live/cases").json() if c["txid"] == txid)
    assert case["review_label"] is None
    answer = client.post(f"{API}/live/review", json={"txid": txid, "label": "suspicious", "note": "on list"})
    assert answer.status_code == 200
    case = next(c for c in client.get(f"{API}/live/cases").json() if c["txid"] == txid)
    assert (case["review_label"], case["review_note"]) == ("suspicious", "on list")


def test_recorded_payments_are_not_saved_as_cases(client, monitor):
    bad = next(iter(bitcoin.load_watchlist()))
    monitor.use("recording")
    monitor.take(raw("f2", [("a", 1)], [(bad, 0.9)]), "recording")
    assert not database.live_payment_exists("f2".ljust(64, "0"))


def test_check_rejects_text_and_reads_explorer_links(client, monitor, monkeypatch):
    assert client.get(f"{API}/live/check", params={"q": "this is not a payment id"}).status_code == 422
    asked = []
    monkeypatch.setattr(lookup, "check_payment", lambda http, txid: asked.append(txid) or {"txid": txid})
    txid = "ab" * 32
    body = client.get(f"{API}/live/check", params={"q": f"https://mempool.space/tx/{txid}"}).json()
    assert asked == [txid] and body["kind"] == "payment"


def test_check_explains_when_the_ledger_is_down(client, monitor, monkeypatch):
    def down(*_):
        raise lookup.LedgerDown("x")
    monkeypatch.setattr(lookup, "_get", down)
    assert client.get(f"{API}/live/check", params={"q": "ab" * 32}).status_code == 502


def test_real_card_results_match_the_payments_shown(client):
    body = client.get(f"{API}/cards").json()
    summary, line = body["summary"], body["summary"]["line"]
    shown = [p for p in body["payments"] if p["score"] >= line]
    at_line = body["curve"][line - 1]
    # Every fraud and every alarm is on the chart, so both counts must agree.
    assert sum(p["fraud"] for p in body["payments"]) == summary["frauds"]
    assert sum(p["fraud"] for p in shown) == at_line["frauds"]
    assert sum(not p["fraud"] for p in shown) == at_line["false_alarms"]


def test_real_card_drivers(client):
    body = client.get(f"{API}/cards/0").json()
    assert len(body["drivers"]) == 6 and {d["feature"] for d in body["drivers"]} <= set(real_cards.FEATURES)
    assert client.get(f"{API}/cards/999999").status_code == 404
