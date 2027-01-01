"""Load TikTape candles, funding and open interest into pandas, backtest in VectorBT.

    pip install requests pandas vectorbt
    TIKTAPE_API_KEY=tt_... python examples/vectorbt_funding_oi_backtest.py BTC 180

Arguments: perp, days back (1h bars). The rule only shows the plumbing, it is
not a trading idea: long while open interest grew over 24h and the 24h average
funding is negative (shorts pay longs), flat otherwise.

Needs Pro or its free trial: candle packs do not include funding and open interest.
"""

import sys
import time

import pandas as pd
import vectorbt as vbt

from tiktape_client import candles, funding, open_interest

HOUR = 3_600_000
FEES = 0.00045  # taker fee per side; set your own tier


def load(coin, start_ms, end_ms):
    """One row per hour, indexed by bar open time (UTC)."""
    df = pd.DataFrame(candles(coin, "1h", start_ms, end_ms),
                      columns=["t", "open", "high", "low", "close", "volume"]).astype(float).set_index("t")
    # Settled at the bar's open; stamps are a few ms after the hour.
    df["funding"] = pd.Series({t // HOUR * HOUR: float(rate) for t, rate, _ in funding(coin, start_ms, end_ms)})
    # Last snapshot inside the bar, so known at the bar's close. Gaps stay NaN.
    df["oi"] = pd.Series({r["t"]: r["open_interest"] for r in open_interest(coin, "1h", start_ms, end_ms)})
    df.index = pd.to_datetime(df.index.astype("int64"), unit="ms", utc=True)
    return df.asfreq("1h")


def backtest(df):
    # NaN compares as False: no position while open interest or funding is missing.
    want_long = (df["oi"] > df["oi"].shift(24)) & (df["funding"].rolling(24).mean() < 0)
    hold = want_long.shift(1, fill_value=False)  # decided at a close, traded at the next open
    pf = vbt.Portfolio.from_signals(df["close"], entries=hold, exits=~hold, price=df["open"],
                                    fees=FEES, init_cash=10_000, freq="1h")
    # VectorBT does not model funding: a long open at the settlement pays notional * rate.
    # (Hyperliquid uses the oracle price for the notional; the bar open is close to it.)
    held = pf.assets().shift(1, fill_value=0.0)
    paid = (held * df["open"] * df["funding"]).fillna(0.0)
    return pf, paid


def main():
    coin = sys.argv[1] if len(sys.argv) > 1 else "BTC"
    days = int(sys.argv[2]) if len(sys.argv) > 2 else 180
    end = int(time.time() * 1000) // HOUR * HOUR  # closed bars only
    df = load(coin, end - days * 24 * HOUR, end)
    print(df.tail(3).to_string())
    print(f"{len(df)} bars, missing: " + ", ".join(f"{c} {df[c].isna().sum()}" for c in ("close", "funding", "oi")))

    pf, paid = backtest(df)
    print(f"trades {pf.trades.count()}, pnl before funding {pf.total_profit():.2f}, "
          f"funding received {-paid.sum():.2f}, pnl after funding {pf.total_profit() - paid.sum():.2f} USDC")


if __name__ == "__main__":
    main()
