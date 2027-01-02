#!/usr/bin/env python3
"""Hyperliquid historical wallet leaderboard & daily PnL preview.

Runs out-of-the-box with ZERO API key using TikTape's Keyless Preview Mode
(frozen 72h window: 2025-12-29..2025-12-31 UTC, top-20 wallets).

Usage:
    python examples/wallet_leaderboard_preview.py
    python examples/wallet_leaderboard_preview.py 10 3
"""

from __future__ import annotations

import json
import os
import sys
import urllib.parse
import urllib.request

BASE_URL = os.environ.get("TIKTAPE_BASE_URL", "https://tiktape.xyz").rstrip("/")
API_KEY = os.environ.get("TIKTAPE_API_KEY", "").strip()

PREVIEW_DATE = "2025-12-31"
PREVIEW_START_DATE = "2025-12-29"
PREVIEW_END_DATE = "2025-12-31"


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


def short_addr(address: str) -> str:
    return f"{address[:6]}...{address[-4:]}" if len(address) > 12 else address


def main() -> int:
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    detail_count = int(sys.argv[2]) if len(sys.argv) > 2 else 3

    print(f"TikTape Hyperliquid Wallet Leaderboard Preview (as of {PREVIEW_DATE}, 30d window, exclude_mm=true)")
    print(f"Auth: {'API key' if API_KEY else 'Keyless 72h Preview (no API key required)'}\n")

    lb = fetch_json(
        "/api/v1/wallets/leaderboard",
        {
            "date": PREVIEW_DATE,
            "window": "30d",
            "exclude_mm": "true",
            "limit": limit,
        },
    )
    rows = lb.get("data") or []
    if not rows:
        print("No leaderboard rows returned.", file=sys.stderr)
        return 1

    print(
        f"{'Rank':>4} {'Address':<14} {'30d Net PnL':>15} {'30d Volume':>16} "
        f"{'Fills':>8} {'Maker%':>7} {'Days':>5} {'Mkts':>5} {'Liqs':>5}"
    )
    print("-" * 88)
    for r in rows:
        maker_pct = float(r.get("maker_ratio") or 0.0) * 100.0
        print(
            f"{int(r['rank']):>4d} {short_addr(r['address']):<14} "
            f"${float(r['net_pnl']):>13,.0f} ${float(r['volume']):>14,.0f} "
            f"{int(r['fills']):>8,d} {maker_pct:>6.1f}% "
            f"{int(r['active_days']):>5d} {int(r['markets_count']):>5d} "
            f"{int(r['liquidations_count']):>5d}"
        )

    print(f"\nDaily PnL & Top Coins ({PREVIEW_START_DATE}..{PREVIEW_END_DATE}) for Top {min(detail_count, len(rows))} Traders:")
    for r in rows[:detail_count]:
        addr = r["address"]
        daily = fetch_json(
            f"/api/v1/wallets/{addr}/daily",
            {"startDate": PREVIEW_START_DATE, "endDate": PREVIEW_END_DATE},
        ).get("data") or []
        print(f"\n  #{r['rank']} {addr} (30d net PnL: ${float(r['net_pnl']):,.0f})")
        for d in daily:
            vol = float(d.get("buy_notional") or 0.0) + float(d.get("sell_notional") or 0.0)
            coins = ", ".join((d.get("top_coins") or [])[:5]) or "-"
            print(
                f"    {d['date']}  realized=${float(d.get('realized_pnl') or 0.0):>11,.0f}  "
                f"fees=${float(d.get('fees') or 0.0):>7,.0f}  vol=${vol:>12,.0f}  "
                f"fills={int(d.get('fills') or 0):>5,d}  coins=[{coins}]"
            )

    print("\nFull history (3.2M+ addresses from 2025-11-18): https://tiktape.xyz/learn/hyperliquid-wallet-history")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
