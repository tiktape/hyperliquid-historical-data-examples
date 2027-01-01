"""Small TikTape API client shared by the examples: paging, rate limit, errors.

Docs: https://tiktape.xyz/docs  Contract: https://tiktape.xyz/openapi.yaml
"""

import os
import sys
import time

import requests

API = "https://tiktape.xyz/api/v1"
GET_KEY_URL = "https://tiktape.xyz/start?plan=monthly&utm_source=github&utm_medium=example&utm_campaign=hl-data-examples"
STEP_MS = {"1m": 60_000, "3m": 180_000, "5m": 300_000, "15m": 900_000, "30m": 1_800_000,
           "1h": 3_600_000, "2h": 7_200_000, "4h": 14_400_000, "6h": 21_600_000,
           "8h": 28_800_000, "12h": 43_200_000, "1d": 86_400_000, "3d": 259_200_000,
           "1w": 604_800_000}
LIMIT = 10_000  # API maximum rows per request


def api_key():
    key = os.environ.get("TIKTAPE_API_KEY", "").strip()
    if not key:
        sys.exit(f"Set TIKTAPE_API_KEY first. Get a key (14-day free trial, then $19/month, card required): {GET_KEY_URL}")
    return key


def get(path, **params):
    while True:
        r = requests.get(f"{API}/{path}", headers={"X-API-Key": api_key()}, params=params, timeout=60)
        if r.status_code == 429 and "daily_scan_cap" not in r.text:  # 60 requests/min per key
            time.sleep(int(r.headers.get("Retry-After", "5")))
            continue
        if not r.ok:
            raise RuntimeError(f"TikTape {path} HTTP {r.status_code}: {r.text.strip()}")
        return r.json()


def _windows(path, step, start_ms, end_ms, **params):
    """Read [start_ms, end_ms) in windows that hold at most LIMIT rows."""
    rows = []
    for a in range(start_ms, end_ms, LIMIT * step):
        rows += get(path, startTime=a, endTime=min(a + LIMIT * step, end_ms), limit=LIMIT, **params)["data"]
    return rows


def candles(coin, interval, start_ms, end_ms):
    """Rows of [open_time_ms, open, high, low, close, volume]; prices are strings."""
    return _windows("ohlcv", STEP_MS[interval], start_ms, end_ms, coin=coin, interval=interval)


def funding(coin, start_ms, end_ms):
    """Hourly settlements: [time_ms, fundingRate, premium]."""
    return _windows("funding", STEP_MS["1h"], start_ms, end_ms, coin=coin)


def open_interest(coin, interval, start_ms, end_ms):
    """Dicts with t, open_interest, mark_px, oracle_px, ... Missing hours are not filled."""
    rows, cursor = [], start_ms
    while cursor is not None and cursor < end_ms:
        page = get("oi", coin=coin, interval=interval, startTime=cursor, endTime=end_ms, limit=LIMIT)
        rows += page["data"]
        cursor = page["meta"].get("nextStartTime")
    return rows
