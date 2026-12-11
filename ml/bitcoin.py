"""
Risk checks for real Bitcoin payments.

Nobody can label a payment that is happening right now, so this module does
not claim to predict fraud. It uses three signals that stay valid without
labels:

  watchlist   is either side a sanctioned or known ransomware address?
  unusual     Isolation Forest trained on last week's real blocks
  pattern     shapes used in laundering: mixing, splitting, fast chains

A supervised model was tested and rejected: see scripts.measure_bitcoin_decay.py.
"""

from collections import Counter, OrderedDict
from functools import lru_cache
import json
from pathlib import Path

import joblib
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "models" / "bitcoin_baseline.joblib"
WATCHLIST_PATH = ROOT / "data" / "live" / "watchlist.json"
SATS = 100_000_000

FEATURES = [
    "log_btc", "inputs", "outputs", "log_fee_rate", "fee_share",
    "largest_output_share", "largest_input_share", "equal_outputs", "pays_itself",
]


# --- one shape for both public APIs ------------------------------------------

def from_blockchain_info(tx: dict) -> dict | None:
    """blockchain.info format: the live feed and /rawblock. None for coinbase."""
    inputs = [(i.get("prev_out") or {}) for i in tx["inputs"]]
    if not inputs or any("value" not in i for i in inputs):
        return None
    return _payment(
        tx["hash"], tx.get("time"), tx["size"],
        [(i.get("addr"), i["value"]) for i in inputs],
        [(o.get("addr"), o["value"]) for o in tx["out"]],
    )


def from_esplora(tx: dict) -> dict | None:
    """Format of blockstream.info and mempool.space: used to look up one payment."""
    if any(not i.get("prevout") for i in tx["vin"]):
        return None
    return _payment(
        tx["txid"], tx["status"].get("block_time"), tx["size"],
        [(i["prevout"].get("scriptpubkey_address"), i["prevout"]["value"]) for i in tx["vin"]],
        [(o.get("scriptpubkey_address"), o["value"]) for o in tx["vout"]],
    )


def _payment(txid, time, size, inputs, outputs) -> dict:
    paid_in = sum(v for _, v in inputs)
    paid_out = sum(v for _, v in outputs)
    senders = {a for a, _ in inputs if a}
    # Money that returns to a sending address is change, not a payment.
    sent = sum(v for a, v in outputs if a not in senders)
    return {
        "txid": txid, "time": time, "size": size, "inputs": inputs, "outputs": outputs,
        "btc": paid_out / SATS, "btc_sent": sent / SATS, "fee": max(0, paid_in - paid_out),
    }


# --- features ----------------------------------------------------------------

def features(p: dict) -> list:
    ins = [v for _, v in p["inputs"]]
    outs = [v for _, v in p["outputs"] if v > 0]
    total_in, total_out = max(1, sum(ins)), max(1, sum(outs))
    senders = {a for a, _ in p["inputs"] if a}
    return [
        np.log10(max(p["btc"], 1e-8)),
        np.log1p(len(ins)),
        np.log1p(len(p["outputs"])),
        np.log10(p["fee"] / p["size"] + 0.01),
        p["fee"] / total_in,
        max(outs, default=0) / total_out,
        max(ins) / total_in,
        max(Counter(outs).values(), default=0),
        float(any(a in senders for a, _ in p["outputs"])),
    ]


@lru_cache(maxsize=1)
def load_baseline() -> dict:
    return joblib.load(MODEL_PATH)


@lru_cache(maxsize=1)
def load_watchlist() -> dict:
    """{address: "name of the list entry"}"""
    return json.loads(WATCHLIST_PATH.read_text(encoding="utf-8"))["addresses"]


def percentile(name: str, value: float) -> float:
    """Share of recent real payments that are below this value, 0-100."""
    ref = load_baseline()["reference"][name]
    return float(np.searchsorted(ref, value) / len(ref) * 100)


# --- what the live feed remembers ----------------------------------------------

class Memory:
    """Addresses seen in the last minutes, to spot fast chains and repeats."""

    def __init__(self, window: float = 1800, size: int = 200_000):
        self.window, self.size = window, size
        self.received = OrderedDict()  # address -> (time, steps in the chain)
        self.sent = OrderedDict()      # address -> [times]

    def observe(self, p: dict, now: float) -> dict:
        """Read what is known about the senders, then remember this payment."""
        senders = {a for a, _ in p["inputs"] if a}
        steps, seconds = 0, None
        for a in senders:
            seen = self.received.get(a)
            # The whole chain must be young, so compare with the last step only.
            if seen and now - seen[0] <= self.window and seen[1] >= steps:
                steps, seconds = seen[1], now - seen[0]
        repeats = 0
        for a in senders:
            times = [t for t in self.sent.get(a, []) if now - t <= 600] + [now]
            repeats = max(repeats, len(times))
            self._put(self.sent, a, times[-50:])
        for a, _ in p["outputs"]:
            # Change that comes back to the sender is not a new step.
            if a and a not in senders:
                self._put(self.received, a, (now, steps + 1))
        return {"chain": steps + 1, "chain_seconds": seconds, "repeats": repeats}

    def _put(self, store, key, value):
        store[key] = value
        store.move_to_end(key)
        if len(store) > self.size:
            store.popitem(last=False)


# --- the decision ----------------------------------------------------------------

def level_for(score: float) -> str:
    # Same bands as ml/risk.py
    return "Low" if score <= 30 else "Medium" if score <= 60 else "High" if score <= 85 else "Critical"


def unusualness(batch: list) -> np.ndarray:
    """Percentile of the Isolation Forest score for each payment, 0-100."""
    base = load_baseline()
    raw = -base["model"].score_samples(np.array(batch))
    return np.searchsorted(base["reference"]["anomaly"], raw) / len(base["reference"]["anomaly"]) * 100


def assess(p: dict, seen: dict | None = None, unusual: float | None = None, traced: list | None = None) -> dict:
    """
    Score one payment. Each reason says how many points it added.

    No single unusual shape can reach High: it takes several together, because
    exchanges and payroll also send large or split payments. Only a watchlist
    match can be Critical.
    """
    x = features(p)
    if unusual is None:
        unusual = float(unusualness([x])[0])
    reasons = []

    def add(points, code, title, detail):
        reasons.append({"points": round(points), "code": code, "title": title, "detail": detail})

    watch = load_watchlist()
    hits = []
    for side, rows in (("sender", p["inputs"]), ("receiver", p["outputs"])):
        for address in dict.fromkeys(a for a, _ in rows if a in watch):
            hits.append({"side": side, "address": address, "name": watch[address]})
    for hit in hits[:5]:
        add(100, "watchlist", f"The {hit['side']} is on a watchlist", f"{hit['name']}: {hit['address']}")
    for hit in (traced or [])[:3]:
        add(70, "traced", "Funded by a watchlisted address one step earlier", f"{hit['name']}: {hit['address']}")

    n_in = len({a or i for i, (a, _) in enumerate(p["inputs"])})
    n_out = len(p["outputs"])
    equal = int(x[7])
    size_pct = percentile("log_btc", x[0])
    if unusual >= 90:
        add(min(35, 5 + (unusual - 90) * 3), "unusual", f"More unusual than {min(unusual, 99.9):.1f}% of recent payments",
            "Isolation Forest, compared with real payments from recent blocks.")
    if size_pct >= 99:
        add(20, "large", f"Larger than {min(size_pct, 99.9):.1f}% of recent payments",
            f"{p['btc']:,.4f} BTC moved in one payment.")
    if equal >= 5 and n_in >= 5:
        add(35, "mixing", "Looks like mixing",
            f"{n_in} senders and {equal} outputs of exactly the same amount, which hides who paid whom.")
    elif n_out >= 20 and n_in <= 3:
        add(15, "split", f"One payment split to {n_out} receivers",
            "Used to scatter stolen money. Exchanges and payroll also do this.")
    if n_in >= 20 and n_out <= 2:
        add(15, "gather", f"{n_in} addresses emptied into one place",
            "Used to collect scattered money. Exchanges also tidy up this way.")
    if seen:
        if seen["chain"] >= 4:
            add(min(30, 10 + 5 * (seen["chain"] - 3)), "chain", f"Step {seen['chain']} of a fast chain",
                f"Money received and passed on again, the last time after {duration(seen['chain_seconds'])}.")
        if seen["repeats"] >= 4:
            add(10, "repeat", f"{seen['repeats']} payments by one sender in 10 minutes",
                "A burst like this is often automated.")

    score = sum(r["points"] for r in reasons)
    score = 100 if hits else min(85, score)
    reasons.sort(key=lambda r: -r["points"])
    return {
        "risk_score": score, "risk_level": level_for(score), "unusual": round(unusual, 1),
        "reasons": reasons, "watchlist_hits": hits,
    }


def duration(seconds) -> str:
    s = int(seconds or 0)
    return f"{s} seconds" if s < 90 else f"{s // 60} minutes"
