#!/usr/bin/env python3
"""Hyperliquid liquidation clusters, open interest delta & funding preview.

Runs out-of-the-box with ZERO API key using TikTape's Keyless Preview Mode
(frozen 72h window: 2025-12-29 00:00 UTC to 2025-12-31 23:59:59 UTC,
BTC/ETH/SOL/HYPE/ARB/DOGE).

Usage:
    python examples/liquidation_oi_cascade_preview.py
    python examples/liquidation_oi_cascade_preview.py BTC ETH SOL HYPE
"""

from __future__ import annotations

import json
import os
import sys
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone

BASE_URL = os.environ.get("TIKTAPE_BASE_URL", "https://tiktape.xyz").rstrip("/")
API_KEY = os.environ.get("TIKTAPE_API_KEY", "").strip()

# Keyless 72h Preview window: 2025-12-29T00:00:00Z .. 2025-12-31T23:59:59Z
PREVIEW_START_MS = 1766966400000
PREVIEW_END_MS = 1767225600000
DEFAULT_COINS = ["BTC", "ETH", "HYPE"]


def fetch_json(path: str, params: dict) -> dict:
    url = f"{BASE_URL}{path}?{urllib.parse.urlencode(params)}"
    headers = {
        "Accept": "application/json",
        "User-Agent": "tiktape-examples/keyless-preview",
    }
    if API_KEY:
        headers["X-API-Key"] = API_KEY
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def hour_bucket(ts_ms: int) -> int:
    return (int(ts_ms) // 3_600_000) * 3_600_000


def fmt_utc(ts_ms: int) -> str:
    return datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d %H:00Z")


def analyze_coin(coin: str) -> tuple[dict, list[dict]]:
    liqs_resp = fetch_json(
        "/api/v1/liquidations",
        {
            "coin": coin,
            "startTime": PREVIEW_START_MS,
            "endTime": PREVIEW_END_MS,
            "limit": 500,
        },
    )
    oi_resp = fetch_json(
        "/api/v1/oi",
        {
            "coin": coin,
            "interval": "1h",
            "startTime": PREVIEW_START_MS,
            "endTime": PREVIEW_END_MS,
            "limit": 72,
        },
    )
    funding_resp = fetch_json(
        "/api/v1/funding",
        {
            "coin": coin,
            "startTime": PREVIEW_START_MS,
            "endTime": PREVIEW_END_MS,
            "limit": 72,
        },
    )

    liqs = liqs_resp.get("data") or []
    oi_rows = oi_resp.get("data") or []
    funding_rows = funding_resp.get("data") or []

    oi_by_hour: dict[int, dict] = {}
    for row in oi_rows:
        oi_by_hour[hour_bucket(row["t"])] = row

    oi_start = oi_rows[0]["open_interest"] if oi_rows else None
    oi_end = oi_rows[-1]["open_interest"] if oi_rows else None
    oi_delta_pct = (
        ((oi_end - oi_start) / oi_start) * 100.0
        if oi_start and oi_end is not None and oi_start != 0
        else 0.0
    )

    funding_rates = [float(r[1]) for r in funding_rows]
    avg_ann_funding_pct = (
        (sum(funding_rates) / len(funding_rates)) * 24 * 365 * 100.0
        if funding_rates
        else 0.0
    )

    total_notional = 0.0
    long_notional = 0.0
    short_notional = 0.0
    clusters_by_hour: dict[int, dict] = defaultdict(
        lambda: {"fills": 0, "notional": 0.0, "long_usd": 0.0, "short_usd": 0.0}
    )

    for fill in liqs:
        notional = float(fill.get("notional_usd") or 0.0)
        side = str(fill.get("side") or "").lower()
        total_notional += notional
        if side == "long":
            long_notional += notional
        elif side == "short":
            short_notional += notional

        hb = hour_bucket(fill["t"])
        bucket = clusters_by_hour[hb]
        bucket["fills"] += 1
        bucket["notional"] += notional
        if side == "long":
            bucket["long_usd"] += notional
        elif side == "short":
            bucket["short_usd"] += notional

    hourly_clusters = []
    for hb, stats in clusters_by_hour.items():
        cur_oi = oi_by_hour.get(hb)
        prev_oi = oi_by_hour.get(hb - 3_600_000)
        hour_oi_delta_pct = None
        if cur_oi and prev_oi and prev_oi.get("open_interest"):
            hour_oi_delta_pct = (
                (cur_oi["open_interest"] - prev_oi["open_interest"])
                / prev_oi["open_interest"]
            ) * 100.0
        dominant = "long" if stats["long_usd"] >= stats["short_usd"] else "short"
        hourly_clusters.append(
            {
                "coin": coin,
                "hour_ms": hb,
                "fills": stats["fills"],
                "notional": stats["notional"],
                "dominant": dominant,
                "oi_delta_pct": hour_oi_delta_pct,
                "mark_px": cur_oi.get("mark_px") if cur_oi else None,
            }
        )

    summary = {
        "coin": coin,
        "mode": liqs_resp.get("mode", "full"),
        "liq_fills": len(liqs),
        "liq_notional": total_notional,
        "long_notional": long_notional,
        "short_notional": short_notional,
        "oi_start": oi_start,
        "oi_end": oi_end,
        "oi_delta_pct": oi_delta_pct,
        "avg_ann_funding_pct": avg_ann_funding_pct,
    }
    return summary, hourly_clusters


def main() -> int:
    coins = [c.upper() for c in sys.argv[1:]] if len(sys.argv) > 1 else DEFAULT_COINS
    print("TikTape Hyperliquid Liquidations + OI + Funding Preview (2025-12-29..2025-12-31 UTC)")
    print(f"Auth: {'API key' if API_KEY else 'Keyless 72h Preview (no API key required)'}\n")

    summaries = []
    all_clusters = []
    for coin in coins:
        summary, clusters = analyze_coin(coin)
        summaries.append(summary)
        all_clusters.extend(clusters)

    print(
        f"{'Coin':<6} {'Liq Fills':>9} {'Liq Notional':>14} {'Long Liqs':>12} "
        f"{'Short Liqs':>12} {'72h OI Delta':>13} {'Avg Ann Fund':>13}"
    )
    print("-" * 85)
    for s in summaries:
        print(
            f"{s['coin']:<6} {s['liq_fills']:>9d} ${s['liq_notional']:>12,.0f} "
            f"${s['long_notional']:>10,.0f} ${s['short_notional']:>10,.0f} "
            f"{s['oi_delta_pct']:>+12.2f}% {s['avg_ann_funding_pct']:>+12.2f}%"
        )

    all_clusters.sort(key=lambda c: c["notional"], reverse=True)
    print("\nTop 8 Hourly Liquidation Clusters:")
    print(
        f"{'Hour (UTC)':<18} {'Coin':<6} {'Fills':>6} {'Notional':>14} "
        f"{'Dominant':<9} {'1h OI Delta':>12} {'Mark Px':>11}"
    )
    print("-" * 82)
    for c in all_clusters[:8]:
        oi_str = f"{c['oi_delta_pct']:+.2f}%" if c["oi_delta_pct"] is not None else "n/a"
        px_str = f"${c['mark_px']:,.2f}" if c["mark_px"] is not None else "n/a"
        print(
            f"{fmt_utc(c['hour_ms']):<18} {c['coin']:<6} {c['fills']:>6d} "
            f"${c['notional']:>12,.0f} {c['dominant']:<9} {oi_str:>12} {px_str:>11}"
        )

    print("\nFull history (970+ markets, OI from 2023-05, liquidations from 2025-07): https://tiktape.xyz/docs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
