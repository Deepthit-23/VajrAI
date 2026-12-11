"""
Watches real Bitcoin payments as they are broadcast.

A background thread listens to the public blockchain.info feed, scores each
payment with ml/bitcoin.py and keeps the latest ones in memory. Payments that
reach High or Critical are saved to SQLite for review.

The thread starts the first time the dashboard asks for live data, so tests
and scripts never open a connection.
"""

from collections import Counter, deque
import json
import logging
from pathlib import Path
import threading
import time

import httpx
from websockets.sync.client import connect

from backend.app import database
from ml import bitcoin

log = logging.getLogger("uvicorn.error")

FEED = "wss://ws.blockchain.info/inv"
TICKER = "https://blockchain.info/ticker"
RECORDING = Path(__file__).resolve().parents[2] / "data" / "live" / "recording.json"
KEEP = 600


class Monitor:
    def __init__(self):
        self.lock = threading.Lock()
        self.thread = None
        self.status = "connecting"
        self.wanted = "live"      # or "recording"
        self.price = {}
        self._reset()

    def _reset(self):
        self.memory = bitcoin.Memory()
        self.payments = deque(maxlen=KEEP)
        self.ids = deque(maxlen=20_000)
        self.known = set()
        self.seq = getattr(self, "seq", 0)
        self.started = time.time()
        self.totals = {"payments": 0, "btc": 0.0, "levels": Counter(), "arrivals": deque(maxlen=2000)}

    # --- control -----------------------------------------------------------

    def start(self):
        with self.lock:
            if self.thread and self.thread.is_alive():
                return
            self.started = time.time()
            self.thread = threading.Thread(target=self._run, daemon=True, name="live-feed")
            self.thread.start()

    def use(self, source: str):
        with self.lock:
            if source == self.wanted:
                return
            self.wanted = source
            self.status = "connecting"
            self._reset()

    # --- feed --------------------------------------------------------------

    def _run(self):
        wait = 1
        while True:
            source = self.wanted
            try:
                if source == "recording":
                    self._play_recording()
                else:
                    self._listen()
                wait = 1
            except Exception as error:  # the feed must survive anything the network does
                log.warning("live feed: %s", error)
                with self.lock:
                    if self.wanted == source:
                        self.status = "offline"
                time.sleep(wait)
                wait = min(wait * 2, 15)

    def _listen(self):
        self._update_price()
        priced = time.time()
        with connect(FEED, open_timeout=15, max_size=None) as socket:
            socket.send('{"op":"unconfirmed_sub"}')
            quiet = 0
            while self.wanted == "live":
                try:
                    message = json.loads(socket.recv(timeout=5))
                except TimeoutError:
                    quiet += 1
                    if quiet >= 6:
                        raise ConnectionError("no payments for 30 seconds")
                    continue
                quiet = 0
                if message.get("op") == "utx":
                    self.take(message["x"], "live")
                if time.time() - priced > 120:
                    priced = time.time()
                    self._update_price()

    def _play_recording(self):
        data = json.loads(RECORDING.read_text(encoding="utf-8"))
        with self.lock:
            self.price = data["price"]
        start, first = time.time(), data["payments"][0]["_at"]
        for raw in data["payments"]:
            while time.time() - start < raw["_at"] - first:
                if self.wanted != "recording":
                    return
                time.sleep(0.05)
            self.take(raw, "recording")
        with self.lock:
            if self.wanted == "recording":
                self._reset()

    def _update_price(self):
        try:
            body = httpx.get(TICKER, timeout=10).raise_for_status().json()
            with self.lock:
                self.price = {c: body[c]["last"] for c in ("USD", "INR")}
        except (httpx.HTTPError, KeyError, ValueError) as error:
            log.warning("bitcoin price: %s", error)

    # --- scoring -----------------------------------------------------------

    def take(self, raw: dict, source: str):
        payment = bitcoin.from_blockchain_info(raw)
        if not payment:
            return
        now = time.time()
        with self.lock:
            # A late payment from the other source must not be mixed in.
            if source != self.wanted or payment["txid"] in self.known:
                return
            if len(self.ids) == self.ids.maxlen:
                self.known.discard(self.ids[0])
            self.ids.append(payment["txid"])
            self.known.add(payment["txid"])
            seen = self.memory.observe(payment, now)
            price = dict(self.price)
        item = describe(payment, bitcoin.assess(payment, seen), price, now)
        with self.lock:
            if source != self.wanted:
                return
            self.status = source
            self.seq += 1
            item["seq"] = self.seq
            self.payments.append(item)
            self.totals["payments"] += 1
            self.totals["btc"] += item["btc"]
            self.totals["levels"][item["risk_level"]] += 1
            self.totals["arrivals"].append(now)
        if item["risk_level"] in ("High", "Critical") and source == "live":
            database.save_live_payment(item)

    def snapshot(self, after: int = 0) -> dict:
        now = time.time()
        with self.lock:
            rows = [p for p in self.payments if p["seq"] > after]
            recent = sum(1 for t in self.totals["arrivals"] if now - t <= 60)
            return {
                "status": self.status, "source": self.wanted, "price": self.price, "now": now,
                "started": self.started, "seq": self.seq, "per_minute": recent,
                "payments": self.totals["payments"], "btc": round(self.totals["btc"], 4),
                "levels": {l: self.totals["levels"][l] for l in ("Low", "Medium", "High", "Critical")},
                "items": rows[-300:], "recording_available": RECORDING.exists(),
            }


def _parties(rows: list, limit: int = 12) -> dict:
    """Merge rows of the same address, largest first."""
    merged = Counter()
    for address, sats in rows:
        merged[address or "no address (data or script)"] += sats
    watch = bitcoin.load_watchlist()
    return {
        "count": len(merged),
        "top": [{"address": a, "btc": v / bitcoin.SATS, "watchlist": watch.get(a)} for a, v in merged.most_common(limit)],
    }


def describe(payment: dict, result: dict, price: dict, at: float) -> dict:
    """What the dashboard shows for one payment."""
    usd, inr = price.get("USD"), price.get("INR")
    return {
        "txid": payment["txid"], "at": at, "btc": payment["btc"], "btc_sent": payment["btc_sent"],
        "usd": round(payment["btc"] * usd, 2) if usd else None,
        "inr": round(payment["btc"] * inr, 2) if inr else None,
        "fee_usd": round(payment["fee"] / bitcoin.SATS * usd, 2) if usd else None,
        "size": payment["size"],
        "senders": _parties(payment["inputs"]), "receivers": _parties(payment["outputs"]),
        **result,
    }


monitor = Monitor()
