"""
Download recent real Bitcoin blocks and public watchlists, then train the
"how unusual is this payment?" model.

    python -m scripts.build_bitcoin_baseline

Takes about 2 minutes. Run it again before a demo so "recent" stays true.
Sources: blockchain.info (blocks and prices), OFAC list via github.com/0xB10C,
ransomware addresses via ransomwhe.re.
"""

from datetime import datetime, timezone
import json
import re

import httpx
import joblib
import numpy as np
from sklearn.ensemble import IsolationForest

from ml.bitcoin import FEATURES, MODEL_PATH, WATCHLIST_PATH, assess, features, from_blockchain_info, load_baseline, load_watchlist, unusualness

BLOCKS, STEP = 10, 101  # ten blocks, about 17 hours apart: one week
OFAC = "https://raw.githubusercontent.com/0xB10C/ofac-sanctioned-digital-currency-addresses/lists/sanctioned_addresses_XBT.txt"
PRICES = "https://api.blockchain.info/charts/market-price?timespan=all&sampled=false&format=json"
RANSOM = "https://api.ransomwhe.re/export"


def build_watchlist(http):
    addresses = {}
    for row in http.get(RANSOM).raise_for_status().json()["result"]:
        if row["blockchain"] == "bitcoin":
            addresses[row["address"]] = f"Ransomware, {row['family']}"
    ransomware = len(addresses)
    sanctioned = re.findall(r"^\w{25,90}$", http.get(OFAC).raise_for_status().text, re.M)
    addresses.update({a: "Sanctioned by the US Treasury (OFAC)" for a in sanctioned})
    WATCHLIST_PATH.parent.mkdir(parents=True, exist_ok=True)
    WATCHLIST_PATH.write_text(json.dumps({
        "updated": datetime.now(timezone.utc).date().isoformat(),
        "sanctioned": len(sanctioned), "ransomware": ransomware, "addresses": addresses,
    }, indent=0), encoding="utf-8")
    print(f"watchlist: {len(sanctioned)} sanctioned, {ransomware} ransomware addresses")


def build_prices(http):
    rows = http.get(PRICES).raise_for_status().json()["values"]
    days = {datetime.fromtimestamp(r["x"], timezone.utc).date().isoformat(): r["y"] for r in rows if r["y"] > 0}
    (WATCHLIST_PATH.parent / "daily_prices.json").write_text(json.dumps(days, separators=(",", ":")), encoding="utf-8")
    print(f"prices: {len(days)} days")


def get_block(http, height):
    body = http.get(f"https://blockchain.info/block-height/{height}?format=json").raise_for_status().json()
    block = next(b for b in body["blocks"] if b["main_chain"])
    return block["time"], [p for p in map(from_blockchain_info, block["tx"]) if p]


def main():
    with httpx.Client(timeout=120, follow_redirects=True) as http:
        build_watchlist(http)
        build_prices(http)
        tip = int(http.get("https://blockchain.info/q/getblockcount").raise_for_status().text)
        blocks = []
        for i in range(BLOCKS):
            time, payments = get_block(http, tip - i * STEP)
            blocks.append((time, payments))
            print(f"block {tip - i * STEP}: {len(payments)} payments")

    # The newest block is kept out of training, to check how often we alarm.
    held_out = blocks[0][1]
    X = np.array([features(p) for _, ps in blocks[1:] for p in ps])
    model = IsolationForest(n_estimators=200, max_samples=1024, random_state=42, n_jobs=1).fit(X)
    reference = {name: np.sort(X[:, i]) for i, name in enumerate(FEATURES)}
    reference["anomaly"] = np.sort(-model.score_samples(X))
    info = {
        "payments": len(X), "blocks": BLOCKS - 1,
        "from": datetime.fromtimestamp(blocks[-1][0], timezone.utc).date().isoformat(),
        "to": datetime.fromtimestamp(blocks[1][0], timezone.utc).date().isoformat(),
    }
    joblib.dump({"model": model, "reference": reference, "info": info}, MODEL_PATH, compress=3)

    load_baseline.cache_clear(), load_watchlist.cache_clear()
    scores = unusualness([features(p) for p in held_out])
    results = [assess(p, unusual=float(u)) for p, u in zip(held_out, scores)]
    levels = [r["risk_level"] for r in results]
    info["check"] = {"payments": len(levels), **{l: levels.count(l) for l in ("Low", "Medium", "High", "Critical")}}
    joblib.dump({"model": model, "reference": reference, "info": info}, MODEL_PATH, compress=3)
    print(info)


if __name__ == "__main__":
    main()
