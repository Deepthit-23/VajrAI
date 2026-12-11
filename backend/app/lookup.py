"""
Look up one real Bitcoin payment or address on the public ledger and check it
with ml/bitcoin.py. Two public services offer the same data: if the first does
not answer, the second is asked.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from functools import lru_cache
import json
import re
import time

import httpx

from backend.app.live import describe, monitor
from ml import bitcoin

APIS = ("https://blockstream.info/api", "https://mempool.space/api")
TXID = re.compile(r"[0-9a-fA-F]{64}")
ADDRESS = re.compile(r"(bc1[02-9ac-hj-np-z]{20,87}|[13][1-9A-HJ-NP-Za-km-z]{25,39})")
PARENTS = 8
PRICES_PATH = bitcoin.ROOT / "data" / "live" / "daily_prices.json"


class NotFound(Exception):
    pass


class LedgerDown(Exception):
    pass


def _get(http, path):
    problem = ""
    for api in APIS:
        try:
            response = http.get(api + path)
        except httpx.HTTPError as error:
            problem = str(error)
            continue
        if response.status_code in (400, 404):
            raise NotFound(path)
        if response.status_code == 200:
            return response.json()
        problem = f"{api} answered {response.status_code}"
    raise LedgerDown(problem)


def check(query: str) -> dict:
    # People paste explorer links, so take the ID out of whatever was given.
    txid = TXID.search(query)
    with httpx.Client(timeout=httpx.Timeout(10, connect=4)) as http:
        if txid:
            return {"kind": "payment", **check_payment(http, txid.group().lower())}
        address = ADDRESS.search(query)
        if address:
            return {"kind": "address", **check_address(http, address.group())}
    raise ValueError("not a payment ID or address")


def check_payment(http, txid: str) -> dict:
    raw = _get(http, f"/tx/{txid}")
    payment = bitcoin.from_esplora(raw)
    if not payment:
        raise NotFound("Newly mined coins have no sender to check.")
    confirmed = payment["time"]
    traced, parents = trace_back(http, raw, payment)
    result = bitcoin.assess(payment, traced=traced)
    item = describe(payment, result, price_at(confirmed), confirmed or time.time())
    return {**item, "confirmed": bool(confirmed), "block": raw["status"].get("block_height"), "parents_checked": parents}


def trace_back(http, raw, payment) -> tuple:
    """Who funded the senders? Looks one payment back, at the largest inputs."""
    watch = bitcoin.load_watchlist()
    direct = {a for a, _ in payment["inputs"]} | {a for a, _ in payment["outputs"]}
    largest = sorted(raw["vin"], key=lambda i: -i["prevout"]["value"])
    parents = list(dict.fromkeys(i["txid"] for i in largest))[:PARENTS]

    def senders(parent):
        try:
            return [(i.get("prevout") or {}).get("scriptpubkey_address") for i in _get(http, f"/tx/{parent}")["vin"]]
        except (NotFound, LedgerDown):
            return None

    with ThreadPoolExecutor(4) as pool:
        found = [f for f in pool.map(senders, parents) if f is not None]
    addresses = dict.fromkeys(a for rows in found for a in rows if a in watch and a not in direct)
    return [{"address": a, "name": watch[a]} for a in addresses], len(found)


@lru_cache(maxsize=1)
def _daily_prices() -> dict:
    return json.loads(PRICES_PATH.read_text(encoding="utf-8"))


def price_at(timestamp) -> dict:
    """Value on the day of the payment, not today's value."""
    if timestamp:
        day = datetime.fromtimestamp(timestamp, timezone.utc).date().isoformat()
        if day in _daily_prices():
            return {"USD": _daily_prices()[day]}
        if time.time() - timestamp > 30 * 86400:
            return {}  # before Bitcoin had a price, or the price file is old
    if not monitor.price:
        monitor._update_price()
    return dict(monitor.price)


def check_address(http, address: str) -> dict:
    with ThreadPoolExecutor(2) as pool:
        account, recent = pool.map(lambda path: _get(http, path), (f"/address/{address}", f"/address/{address}/txs"))
    info = account["chain_stats"]
    payments = [p for p in map(bitcoin.from_esplora, recent[:25]) if p]
    unusual = bitcoin.unusualness([bitcoin.features(p) for p in payments]) if payments else []
    rows = []
    for payment, u in zip(payments, unusual):
        change = sum(v for a, v in payment["outputs"] if a == address) - sum(v for a, v in payment["inputs"] if a == address)
        result = bitcoin.assess(payment, unusual=float(u))
        rows.append({"txid": payment["txid"], "time": payment["time"], "btc": change / bitcoin.SATS,
                     "risk_level": result["risk_level"], "risk_score": result["risk_score"]})
    usd = price_at(None).get("USD")
    balance = (info["funded_txo_sum"] - info["spent_txo_sum"]) / bitcoin.SATS
    return {
        "address": address, "watchlist": bitcoin.load_watchlist().get(address),
        "payments": info["tx_count"], "received_btc": info["funded_txo_sum"] / bitcoin.SATS,
        "balance_btc": balance, "balance_usd": round(balance * usd, 2) if usd else None, "recent": rows,
    }
