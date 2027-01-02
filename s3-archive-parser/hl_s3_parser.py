"""Streaming Python parsers for Hyperliquid's official Requester-Pays S3 archives.

Supports all 5 archive prefixes without downloading huge temp files to disk:
  1. s3://hyperliquid-archive/asset_ctxs/YYYYMMDD.csv.lz4                 (us-east-1)
  2. s3://hl-mainnet-node-data/node_trades/hourly/YYYYMMDD/H.lz4          (ap-northeast-1)
  3. s3://hl-mainnet-node-data/node_fills/hourly/YYYYMMDD/H.lz4           (ap-northeast-1)
  4. s3://hl-mainnet-node-data/node_fills_by_block/hourly/YYYYMMDD/H.lz4  (ap-northeast-1)
  5. s3://hl-mainnet-node-data/misc_events_by_block/hourly/YYYYMMDD/H.lz4 (ap-northeast-1)

Full guide, measured sizes & AWS egress breakdown:
  https://tiktape.xyz/learn/how-to-read-hyperliquid-s3-archive

Note: Hours are unpadded (0..23, NOT 00..23). All buckets are Requester Pays.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
from contextlib import contextmanager
from typing import Iterator

import boto3
import lz4.frame

BUCKET_REGIONS = {
    "hyperliquid-archive": "us-east-1",
    "hl-mainnet-node-data": "ap-northeast-1",
}

NON_TRADE_DIRS = frozenset({
    "Spot Dust Conversion",
    "Settlement",
    "Split Outcome",
    "Merge Outcome",
    "Negate Outcome",
    "Merge Question",
})


@contextmanager
def open_s3_lz4(bucket: str, key: str, region: str | None = None) -> Iterator[io.TextIOWrapper]:
    """Stream-decompress an LZ4 object directly from a Requester-Pays S3 bucket."""
    region = region or BUCKET_REGIONS.get(bucket, "ap-northeast-1")
    s3 = boto3.client("s3", region_name=region)
    resp = s3.get_object(Bucket=bucket, Key=key, RequestPayer="requester")
    body = resp["Body"]
    try:
        with lz4.frame.LZ4FrameFile(body, mode="rb") as lz4_stream:
            yield io.TextIOWrapper(lz4_stream, encoding="utf-8", newline="")
    finally:
        body.close()


@contextmanager
def open_local_lz4(path: str) -> Iterator[io.TextIOWrapper]:
    """Stream-decompress a local .lz4 file."""
    with lz4.frame.open(path, mode="rb") as lz4_stream:
        yield io.TextIOWrapper(lz4_stream, encoding="utf-8", newline="")


def iter_asset_ctxs(text_stream: io.TextIOBase, coin: str | None = None) -> Iterator[dict]:
    """Yield rows from hyperliquid-archive/asset_ctxs/YYYYMMDD.csv.lz4."""
    for row in csv.DictReader(text_stream):
        if coin and row.get("coin") != coin:
            continue
        yield row


def iter_node_trades(text_stream: io.TextIOBase, coin: str | None = None) -> Iterator[dict]:
    """Yield trades from hl-mainnet-node-data/node_trades/hourly/YYYYMMDD/H.lz4."""
    for line in text_stream:
        line = line.strip()
        if not line:
            continue
        row = json.loads(line)
        if coin and row.get("coin") != coin:
            continue
        yield row


def iter_node_fills(
    text_stream: io.TextIOBase,
    coin: str | None = None,
    dedup_buy_only: bool = True,
) -> Iterator[tuple[str, dict]]:
    """Yield (address, fill) from hl-mainnet-node-data/node_fills/hourly/YYYYMMDD/H.lz4."""
    seen_tids: set[tuple[str, int]] = set()
    for line in text_stream:
        line = line.strip()
        if not line:
            continue
        addr, fill = json.loads(line)
        if coin and fill.get("coin") != coin:
            continue
        if dedup_buy_only:
            if fill.get("dir") in NON_TRADE_DIRS or float(fill.get("sz", 0)) == 0:
                continue
            if fill.get("side") != "B":
                continue
            tid = fill.get("tid")
            if tid:
                key = (fill["coin"], int(tid))
                if key in seen_tids:
                    continue
                seen_tids.add(key)
        yield addr, fill


def iter_node_fills_by_block(
    text_stream: io.TextIOBase,
    coin: str | None = None,
    dedup_buy_only: bool = True,
    liquidations_only: bool = False,
) -> Iterator[tuple[str, dict]]:
    """Yield (address, fill) from node_fills_by_block/hourly/YYYYMMDD/H.lz4."""
    seen_tids: set[tuple[str, int]] = set()
    for line in text_stream:
        if not line.strip():
            continue
        if liquidations_only and '"liquidation":' not in line:
            continue
        block = json.loads(line)
        for addr, fill in block.get("events", ()):
            if coin and fill.get("coin") != coin:
                continue
            if liquidations_only:
                liq = fill.get("liquidation")
                if not liq or addr.lower() != liq.get("liquidatedUser", "").lower():
                    continue
                yield addr, fill
                continue
            if dedup_buy_only:
                if fill.get("dir") in NON_TRADE_DIRS or float(fill.get("sz", 0)) == 0:
                    continue
                if fill.get("side") != "B":
                    continue
                tid = fill.get("tid")
                if tid:
                    key = (fill["coin"], int(tid))
                    if key in seen_tids:
                        continue
                    seen_tids.add(key)
            yield addr, fill


def iter_misc_events_by_block(
    text_stream: io.TextIOBase,
    event_types: set[str] | None = None,
) -> Iterator[dict]:
    """Yield events from misc_events_by_block/hourly/YYYYMMDD/H.lz4.

    Warning: hourly Funding blocks can exceed 50 MB on a single JSON line;
    Python's streaming line iterator handles arbitrary line lengths cleanly.
    """
    for line in text_stream:
        if not line.strip():
            continue
        block = json.loads(line)
        for ev in block.get("events", ()):
            inner = ev.get("inner") or {}
            if event_types and not (set(inner.keys()) & event_types):
                continue
            yield ev


def classify_coin(coin: str) -> str:
    """Classify a Hyperliquid coin string into perp, spot, hip3, or outcome."""
    if coin.startswith("#"):
        return "outcome"
    if coin.startswith("@") or "/" in coin:
        return "spot"
    if ":" in coin:
        return "hip3"
    return "perp"


def main() -> None:
    p = argparse.ArgumentParser(description="Stream-parse a Hyperliquid S3 .lz4 archive file.")
    p.add_argument("--prefix", required=True, choices=[
        "asset_ctxs", "node_trades", "node_fills", "node_fills_by_block", "misc_events_by_block",
    ])
    p.add_argument("--date", help="UTC date YYYYMMDD (for S3 mode)")
    p.add_argument("--hour", type=int, help="Unpadded UTC hour 0..23 (for hourly prefixes)")
    p.add_argument("--file", help="Local .lz4 file path instead of fetching from S3")
    p.add_argument("--coin", help="Filter by exact coin symbol (e.g. BTC, @107, xyz:NVDA)")
    p.add_argument("--liquidations-only", action="store_true", help="Only liquidation fills (node_fills_by_block)")
    p.add_argument("--limit", type=int, default=5, help="Max rows to print (default: 5)")
    args = p.parse_args()

    if args.file:
        ctx = open_local_lz4(args.file)
    else:
        if not args.date:
            p.error("--date YYYYMMDD is required when --file is not set")
        if args.prefix == "asset_ctxs":
            bucket, key = "hyperliquid-archive", f"asset_ctxs/{args.date}.csv.lz4"
        else:
            if args.hour is None:
                p.error(f"--hour 0..23 is required for {args.prefix}")
            bucket, key = "hl-mainnet-node-data", f"{args.prefix}/hourly/{args.date}/{args.hour}.lz4"
        ctx = open_s3_lz4(bucket, key)

    with ctx as stream:
        if args.prefix == "asset_ctxs":
            it = iter_asset_ctxs(stream, coin=args.coin)
        elif args.prefix == "node_trades":
            it = iter_node_trades(stream, coin=args.coin)
        elif args.prefix == "node_fills":
            it = iter_node_fills(stream, coin=args.coin)
        elif args.prefix == "node_fills_by_block":
            it = iter_node_fills_by_block(stream, coin=args.coin, liquidations_only=args.liquidations_only)
        else:
            it = iter_misc_events_by_block(stream)

        for i, item in enumerate(it):
            if i >= args.limit:
                break
            print(json.dumps(item))


if __name__ == "__main__":
    main()
