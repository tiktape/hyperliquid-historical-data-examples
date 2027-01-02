# Hyperliquid historical data examples

Runnable Python for getting Hyperliquid historical candles (OHLCV), including
data older than the official API's 5000-candle window, plus requests for hourly
funding rates, open interest, liquidations and wallet history.

## The limit

Hyperliquid's `candleSnapshot` info request serves
["only the most recent 5000 candles"](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint)
per coin and interval: about 3.5 days of 1m bars. The official S3 archive has L2
book snapshots, asset contexts and node fills, but
["no other historical data sets ... (e.g. candles)"](https://hyperliquid.gitbook.io/hyperliquid-docs/historical-data).

See it yourself (no key needed):

```bash
pip install requests
python official_api_limit.py
# asked for 7 days (10080 candles) from ...
# got 5000 candles, earliest ...
```

## Getting older candles

`download_ohlcv.py` pages through the [TikTape](https://tiktape.xyz/?utm_source=github&utm_medium=readme&utm_campaign=hl-data-examples)
archive, 10,000 candles per request, and writes CSV:

```bash
TIKTAPE_API_KEY=tt_... python download_ohlcv.py BTC 1m 7
# wrote 10080 candles to BTC_1m.csv
```

- 970+ markets: perps (delisted ones included), spot (`@1`) and HIP-3
  (`cash:NVDA`); the script takes intervals 1m to 1w, the API also has 1M.
- Every interval goes back to 2025-03-23 (HIP-3 from listing), 4h to 2024-08-13, 1d
  and longer to each market's first candle.
- Rows are `[timestamp_ms, open, high, low, close, volume]`; prices are strings.
- Needs an API key for full history: see [Get an API key](#get-an-api-key). **Keyless Preview Mode** (no API key required) is available for live schema/coverage (`GET https://tiktape.xyz/api/v1/coverage`, `/api/v1/metadata`) and the frozen 72h window (`2025-12-29..2025-12-31`, `BTC/ETH/SOL/HYPE/ARB/DOGE` + top-20 wallets) across all 5 datasets and `/mcp`.

Using CCXT? [ccxt-tiktape](https://github.com/tiktape/ccxt-tiktape) is a
drop-in `ccxt.hyperliquid` subclass with the same `fetch_ohlcv()` signature.

## Try it with zero API key (Keyless 72h Preview)

Two self-contained scripts in [`examples/`](examples) run out of the box with
**no API key** and **no third-party dependencies** (Python standard library only)
against TikTape's live Keyless 72h Preview (`2025-12-29..2025-12-31 UTC`,
`BTC/ETH/SOL/HYPE/ARB/DOGE` + top-20 wallets):

| Script | What it does |
|---|---|
| [`liquidation_oi_cascade_preview.py`](examples/liquidation_oi_cascade_preview.py) | Pulls BTC, ETH and HYPE liquidations, hourly open interest and funding rates; summarizes 72h OI delta and ranks top hourly liquidation clusters |
| [`wallet_leaderboard_preview.py`](examples/wallet_leaderboard_preview.py) | Pulls the historical 30-day Hyperliquid trader leaderboard (`exclude_mm=true`) and daily realized PnL / top coins for the top 3 traders |

```bash
python3 examples/liquidation_oi_cascade_preview.py
python3 examples/wallet_leaderboard_preview.py
```

Both scripts also honor `TIKTAPE_API_KEY` if you want to adapt them for full history.
Need to read Hyperliquid's official Requester-Pays S3 archives directly? See [`s3-archive-parser/`](s3-archive-parser) for verified streaming Python parsers (`boto3` + `lz4.frame`) across all 5 prefixes and our [measured S3 archive sizes & AWS egress economics guide](https://tiktape.xyz/learn/how-to-read-hyperliquid-s3-archive).
See the [API docs](https://tiktape.xyz/docs),
[historical open interest guide](https://tiktape.xyz/learn/hyperliquid-historical-open-interest-api),
[wallet history guide](https://tiktape.xyz/learn/hyperliquid-wallet-history),
[Hyperliquid S3 data traps](https://tiktape.xyz/learn/hyperliquid-s3-traps),
[TikTape vs 0xArchive](https://tiktape.xyz/compare/0xarchive-alternative), and
[TikTape vs Hyperdash](https://tiktape.xyz/compare/hyperdash-alternative).

## Funding rates, open interest, liquidations and wallets

The same key reads four more datasets (Pro and its free trial, not Candle Packs):

```bash
# Hourly funding for perps, from 2023-05-12: [time_ms, fundingRate, premium]
curl -H "X-API-Key: $TIKTAPE_API_KEY" \
  "https://tiktape.xyz/api/v1/funding?coin=BTC&startTime=1767139200000&limit=24"

# Open interest for perps, 1m to 1d, from 2023-05-20 (HIP-3 from 2026-12-11)
curl -H "X-API-Key: $TIKTAPE_API_KEY" \
  "https://tiktape.xyz/api/v1/oi?coin=BTC&interval=1h&startTime=1767139200000&limit=24"

# Liquidation fills for perps, from 2025-07-28, updated hourly
curl -H "X-API-Key: $TIKTAPE_API_KEY" \
  "https://tiktape.xyz/api/v1/liquidations?coin=BTC&startTime=1760130900000&limit=24"

# Top traders as they ranked on a past date, from 2025-11-18, updated daily
curl -H "X-API-Key: $TIKTAPE_API_KEY" \
  "https://tiktape.xyz/api/v1/wallets/leaderboard?date=2026-06-30&window=30d&exclude_mm=true&limit=25"
```

| Dataset | Endpoint | MCP tool |
|---|---|---|
| OHLCV candles, 1m to 1M | `GET /api/v1/ohlcv` | `get_ohlcv` |
| Hourly funding rates | `GET /api/v1/funding` | `get_funding` |
| Open interest, with mark and oracle price | `GET /api/v1/oi` | `get_open_interest` |
| Liquidation fills | `GET /api/v1/liquidations` | `get_liquidations` |
| Wallet directory, 3.2M+ addresses | `GET /api/v1/wallets` | `list_wallets` |
| One wallet's PnL and volume per day | `GET /api/v1/wallets/{address}/daily` | `get_wallet_daily` |
| Top traders as of a past date | `GET /api/v1/wallets/leaderboard` | `get_wallet_leaderboard` |
| Market list | `GET /api/v1/metadata` | `list_markets` |

Open interest has some missing hours; each response lists them in `meta.gaps`.
Liquidations up to 2026-12-20, and wallet history from 2025-11-18 to 2026-12-20: [Data: Hydromancer Reservoir (reservoir.hydromancer.xyz)](https://reservoir.hydromancer.xyz), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), re-partitioned, re-sorted and added up per wallet and day by TikTape.
Parameters, paging and coverage: [API docs](https://tiktape.xyz/docs?utm_source=github&utm_medium=readme&utm_campaign=hl-data-examples).

## Load it into your backtester

Three runnable examples in [`examples/`](examples). They share one small client,
`tiktape_client.py`, that handles paging and the rate limit.

| Example | What it does |
|---|---|
| [`replace_hl_sdk_candles.py`](examples/replace_hl_sdk_candles.py) | Drop-in for `Info.candles_snapshot` in `hyperliquid-python-sdk`, without the 5,000-candle cap |
| [`vectorbt_funding_oi_backtest.py`](examples/vectorbt_funding_oi_backtest.py) | Candles, funding and open interest in one pandas frame, then a VectorBT backtest with funding payments in the result |
| [`nautilustrader_loader.py`](examples/nautilustrader_loader.py) | Candles as NautilusTrader bars, stamped at the close, written to a `ParquetDataCatalog` |

```bash
export TIKTAPE_API_KEY=tt_...
pip install requests hyperliquid-python-sdk
python examples/replace_hl_sdk_candles.py BTC 1m 30
# Info            5000 candles, first 2026-12-28 18:12 UTC
# TikTapeInfo    43201 candles, first 2026-12-02 05:31 UTC

pip install pandas vectorbt nautilus_trader
python examples/vectorbt_funding_oi_backtest.py BTC 180
python examples/nautilustrader_loader.py BTC 1h 365
```

The VectorBT example needs funding and open interest, so a
[Pro key or its free trial](https://tiktape.xyz/start?plan=monthly&utm_source=github&utm_medium=readme&utm_campaign=hl-data-examples);
the other two also work with a Candle Pack. The trading rule in it only shows the
plumbing. Hours without open interest stay empty and are counted in the output.

## Use it from an AI agent (MCP)

The remote MCP server at `https://tiktape.xyz/mcp` has the eight tools above. In
Claude Code:

```bash
claude mcp add --transport http tiktape https://tiktape.xyz/mcp --header "Authorization: Bearer $TIKTAPE_API_KEY"
```

## Get an API key

- **Pro Monthly**: [14-day free trial, then $19/month](https://tiktape.xyz/start?plan=monthly&utm_source=github&utm_medium=readme&utm_campaign=hl-data-examples).
  Card required, cancel anytime. OHLCV, funding, open interest, liquidations, wallets and MCP.
- **Candle Packs**: [$7, $12 or $17, one-time](https://tiktape.xyz/pricing?utm_source=github&utm_medium=readme&utm_campaign=hl-data-examples#candlePackCard)
  for 500k, 2M or 10M candles, valid 12 months. OHLCV only.

## More answers

- [Why the API stops at 5,000 candles](https://tiktape.xyz/learn/hyperliquid-5000-candle-limit?utm_source=github&utm_medium=readme&utm_campaign=hl-data-examples)
- [Where Hyperliquid historical data lives (API, S3, archives)](https://tiktape.xyz/learn/hyperliquid-historical-data-sources?utm_source=github&utm_medium=readme&utm_campaign=hl-data-examples)
- [Historical open interest](https://tiktape.xyz/learn/hyperliquid-historical-open-interest-api?utm_source=github&utm_medium=readme&utm_campaign=hl-data-examples)
- [Liquidations](https://tiktape.xyz/learn/hyperliquid-liquidations?utm_source=github&utm_medium=readme&utm_campaign=hl-data-examples)
- [Wallet history and past leaderboards](https://tiktape.xyz/learn/hyperliquid-wallet-history?utm_source=github&utm_medium=readme&utm_campaign=hl-data-examples)
- [Tick and trade data](https://tiktape.xyz/learn/hyperliquid-tick-data?utm_source=github&utm_medium=readme&utm_campaign=hl-data-examples)

- [Hyperliquid S3 data traps (asset_ctxs, funding, Parquet)](https://tiktape.xyz/learn/hyperliquid-s3-traps)
- [Hyperliquid remote MCP server for AI agents (Claude Code)](https://tiktape.xyz/learn/historical-perp-data-api-ai-agents-mcp)
- [Hyperliquid historical data APIs compared (2027)](https://tiktape.xyz/compare/hyperliquid-ohlcv)
- [TikTape vs 0xArchive (0xArchive alternative)](https://tiktape.xyz/compare/0xarchive-alternative)
- [TikTape vs Hyperdash (Hyperdash alternative)](https://tiktape.xyz/compare/hyperdash-alternative)
- [TikTape vs Tardis.dev](https://tiktape.xyz/compare/tardis-hyperliquid)

## License

MIT for the code. Market data is subject to the
[TikTape terms](https://tiktape.xyz/terms-and-conditions) and Hyperliquid's own terms.
