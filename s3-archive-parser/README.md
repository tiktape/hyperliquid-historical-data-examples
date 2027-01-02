# Hyperliquid S3 Archive Streaming Parsers & Measured Egress Economics

Verified streaming Python parsers (`boto3` + `lz4.frame`) for all 5 official Hyperliquid Requester-Pays S3 archive prefixes — no multi-gigabyte temp files required.

Full technical guide & decision matrix: **[How to Read Hyperliquid S3 Archive Files (Python, Sizes & AWS Cost)](https://tiktape.xyz/learn/how-to-read-hyperliquid-s3-archive)**

## Measured S3 Archive Sizes (`s3:ListObjectsV2`, as of 2027-01-02 UTC)

Measured directly via metadata-only `s3:ListObjectsV2` (`$0` egress) at `2027-01-02T15:00:14Z`:

| Bucket / Prefix | Region | Objects | Date Range (UTC) | Compressed GB | Recent Pace |
|---|---|---:|---|---:|---|
| `hyperliquid-archive/asset_ctxs/` | `us-east-1` | 1,320 | `2023-05-20` → `2026-12-30` | **10.70 GB** | 0.01 GB/d (~0.29 GB/mo) |
| `hl-mainnet-node-data/node_trades/hourly/` | `ap-northeast-1` | 1,542 | `2025-03-22` → `2025-06-21`* | **15.13 GB** | Legacy (0.23 GB/d) |
| `hl-mainnet-node-data/node_fills/hourly/` | `ap-northeast-1` | 1,507 | `2025-05-25` → `2025-07-27` | **31.81 GB** | Legacy (0.50 GB/d) |
| `hl-mainnet-node-data/node_fills_by_block/hourly/` | `ap-northeast-1` | 12,581 | `2025-07-27` → `2027-01-02` | **396.03 GB** | 1.01 GB/d (~32–34 GB/mo) |
| `hl-mainnet-node-data/misc_events_by_block/hourly/` | `ap-northeast-1` | 11,092 | `2025-09-27` → `2027-01-02` | **112.70 GB** | 0.33 GB/d (~10.2 GB/mo) |
| **All 3 trade/fill prefixes** | `ap-northeast-1` | **15,630** | `2025-03-22` → `2027-01-02` | **442.97 GB** | ~32–34 GB/mo |
| **All 5 prefixes combined** | 2 regions | **28,042** | `2023-05-20` → `2027-01-02` | **566.37 GB** | **~42 GB/mo** |

*\*`node_trades/hourly/` is continuous through `2025-05-25` plus one 15-byte trailing file on `2025-06-21`. Active-prefix pace is measured over the 30 complete days `2026-12-03` → `2027-01-01`.*

## AWS Requester-Pays Egress Breakdown

`hl-mainnet-node-data` is partitioned by **UTC hour, not by coin or wallet**. Querying 1 year of a single coin still forces scanning the full multi-hundred-GB archive. Official AWS S3 Data Transfer Out pricing: `$0.114/GB` (`ap-northeast-1`), `$0.09/GB` (`us-east-1`), 100 GB/mo account-wide Free Tier, `$0/GB` same-region S3→EC2.

| Scenario | Compressed GB | Egress (no Free Tier) | Egress (after 100 GB Free Tier) | Notes |
|---|---:|---:|---:|---|
| `asset_ctxs` only (`us-east-1`) | 10.70 GB | $0.96 | **$0.00** | Monthly upload lag, gaps, no candles |
| Direct download: all trade/fill prefixes | 442.97 GB | $50.50 | **$39.10** | 3 schemas, no pre-`2025-03-23` candles |
| Direct download: all 5 prefixes | 566.37 GB | $64.31 | **$52.91–$53.17** | + 50 MB single-line funding blocks |
| Same-region Tokyo EC2 (`ap-northeast-1`) one-off parse | 555.67 GB | **$0.00** | **$0.00** | ~$1–$5 EC2/EBS compute + your time |
| **TikTape Pro API & MCP** | 0 GB S3 | **$0.00** | **$0.00** | **$0** keyless 72h preview, **$0** 14d trial, **$19/mo** flat (all 5 datasets + hourly freshness + 3.2M wallets) |

**When DIY wins:** static `asset_ctxs`-only research (`10.70 GB`), one-off all-market raw dumps from existing `ap-northeast-1` EC2, or raw L2 book snapshots (`market_data/`).
**When TikTape wins:** downloads outside Tokyo, single-coin queries, ongoing freshness without running a 24/7 WebSocket recorder, pre-`2025-03-23` 1d/4h candles, indexed 3.2M+ wallet leaderboards, or AI agent / MCP workflows.

## Quickstart

```bash
pip install -r requirements.txt

# Stream BTC rows from asset_ctxs (us-east-1, Requester Pays)
python3 hl_s3_parser.py --prefix asset_ctxs --date 20230520 --coin BTC --limit 3

# Stream deduped BTC fills from node_fills_by_block (ap-northeast-1, unpadded hour 0..23)
python3 hl_s3_parser.py --prefix node_fills_by_block --date 20270101 --hour 0 --coin BTC --limit 3

# Stream liquidations only (fast pre-filter on '"liquidation":')
python3 hl_s3_parser.py --prefix node_fills_by_block --date 20270101 --hour 0 --liquidations-only --limit 5

# Or parse a local .lz4 file with no AWS credentials
python3 hl_s3_parser.py --prefix node_fills_by_block --file ./0.lz4 --coin BTC --limit 5
```

## Skip AWS Setup: Keyless 72h Preview on TikTape

Try all 5 datasets (OHLCV, funding, OI, liquidations, wallets) with **no API key and no AWS account** for the frozen 72-hour window (`2025-12-29..2025-12-31 UTC`, `BTC/ETH/SOL/HYPE/ARB/DOGE` + top-20 wallets):

```bash
curl -s "https://tiktape.xyz/api/v1/coverage"
curl -s "https://tiktape.xyz/api/v1/ohlcv?coin=BTC&interval=1h&startTime=1766966400000&endTime=1767225600000&limit=5"
```

Full guide: https://tiktape.xyz/learn/how-to-read-hyperliquid-s3-archive  
14-day free trial ($19/mo after): https://tiktape.xyz/start?plan=monthly
