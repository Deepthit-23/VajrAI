"""
Save a few minutes of real payments, for demos without internet.

    python -m scripts.record_live_feed 8
"""

from datetime import datetime, timezone
import json
import sys
import time

import httpx
from websockets.sync.client import connect

from backend.app.live import FEED, RECORDING, TICKER


def main(minutes: float):
    body = httpx.get(TICKER, timeout=15).json()
    payments, start = [], time.time()
    with connect(FEED, open_timeout=15, max_size=None) as socket:
        socket.send('{"op":"unconfirmed_sub"}')
        while time.time() - start < minutes * 60:
            raw = json.loads(socket.recv(timeout=60))["x"]
            payments.append({
                "_at": round(time.time() - start, 2), "hash": raw["hash"], "time": raw["time"], "size": raw["size"],
                "inputs": [{"prev_out": {k: i["prev_out"].get(k) for k in ("addr", "value")}} for i in raw["inputs"]],
                "out": [{k: o.get(k) for k in ("addr", "value")} for o in raw["out"]],
            })
    RECORDING.parent.mkdir(parents=True, exist_ok=True)
    RECORDING.write_text(json.dumps({
        "recorded_at": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "price": {c: body[c]["last"] for c in ("USD", "INR")}, "payments": payments,
    }, separators=(",", ":")), encoding="utf-8")
    print(len(payments), "payments saved,", RECORDING.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main(float(sys.argv[1]) if len(sys.argv) > 1 else 8)
