"""Load TikTape candles as NautilusTrader bars and write them to a data catalog.

    pip install requests pandas nautilus_trader
    TIKTAPE_API_KEY=tt_... python examples/nautilustrader_loader.py BTC 1h 365

Arguments: perp, interval (1m to 1d), days back. Writes ./catalog, which a
BacktestNode can read; or pass the instrument and bars to a BacktestEngine.
"""

import sys
import time
from decimal import Decimal

import pandas as pd
import requests
from nautilus_trader.model.data import BarType
from nautilus_trader.model.identifiers import InstrumentId, Symbol
from nautilus_trader.model.instruments import CryptoPerpetual
from nautilus_trader.model.objects import Currency, Price, Quantity
from nautilus_trader.persistence.catalog import ParquetDataCatalog
from nautilus_trader.persistence.wranglers import BarDataWrangler

from tiktape_client import STEP_MS, candles

UNITS = {"m": "MINUTE", "h": "HOUR", "d": "DAY"}


def perp(coin):
    """Instrument with Hyperliquid's own precision: sizes szDecimals, prices 6 - szDecimals."""
    meta = requests.post("https://api.hyperliquid.xyz/info", json={"type": "meta"}, timeout=30).json()
    size_dp = next(a["szDecimals"] for a in meta["universe"] if a["name"] == coin)
    price_dp = 6 - size_dp
    usdc = Currency.from_str("USDC")
    return CryptoPerpetual(
        instrument_id=InstrumentId.from_str(f"{coin}-USD-PERP.HYPERLIQUID"),
        raw_symbol=Symbol(coin),
        base_currency=Currency.from_str(coin),
        quote_currency=usdc,
        settlement_currency=usdc,
        is_inverse=False,
        price_precision=price_dp,
        size_precision=size_dp,
        price_increment=Price(10 ** -price_dp, price_dp),
        size_increment=Quantity(10 ** -size_dp, size_dp),
        ts_event=0,
        ts_init=0,
        # Base-tier fees and example margins; set your own.
        maker_fee=Decimal("0.00015"),
        taker_fee=Decimal("0.00045"),
        margin_init=Decimal("0.1"),
        margin_maint=Decimal("0.05"),
    )


def load_bars(instrument, interval, start_ms, end_ms):
    step = STEP_MS[interval]
    df = pd.DataFrame(candles(instrument.raw_symbol.value, interval, start_ms, end_ms),
                      columns=["timestamp", "open", "high", "low", "close", "volume"]).astype(
                          {c: float for c in ("open", "high", "low", "close", "volume")})
    # TikTape stamps the open. Nautilus must see a bar at its close, or a backtest looks ahead.
    df["timestamp"] = pd.to_datetime(df["timestamp"] + step, unit="ms", utc=True)
    bar_type = BarType.from_str(f"{instrument.id}-{interval[:-1]}-{UNITS[interval[-1]]}-LAST-EXTERNAL")
    return BarDataWrangler(bar_type, instrument).process(df.set_index("timestamp"))


def main():
    coin = sys.argv[1] if len(sys.argv) > 1 else "BTC"
    interval = sys.argv[2] if len(sys.argv) > 2 else "1h"
    days = int(sys.argv[3]) if len(sys.argv) > 3 else 365
    step = STEP_MS[interval]
    end = int(time.time() * 1000) // step * step  # closed bars only
    instrument = perp(coin)
    bars = load_bars(instrument, interval, end - days * 86_400_000, end)

    catalog = ParquetDataCatalog("./catalog")
    catalog.write_data([instrument])
    catalog.write_data(bars)
    print(f"wrote {len(bars)} bars to ./catalog\nfirst {bars[0]}\nlast  {bars[-1]}")


if __name__ == "__main__":
    main()
