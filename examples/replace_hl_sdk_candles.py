"""Drop-in for hyperliquid-python-sdk's Info.candles_snapshot, past 5000 candles.

    pip install requests hyperliquid-python-sdk
    TIKTAPE_API_KEY=tt_... python examples/replace_hl_sdk_candles.py BTC 1m 30

Arguments: coin, interval (1m to 1w), days back. In your own code, replace
`Info(...)` with `TikTapeInfo(...)`: candles_snapshot keeps its arguments and
its list-of-dicts result, every other method still calls Hyperliquid.
One difference: `n` (number of trades) is None, TikTape does not serve it.
"""

import sys
import time

from hyperliquid.info import Info

from tiktape_client import STEP_MS, api_key, candles


class TikTapeInfo(Info):
    def candles_snapshot(self, name, interval, startTime, endTime):
        step = STEP_MS[interval]
        coin = self.name_to_coin[name]
        # Like the official API: include the candle that contains startTime, and endTime itself.
        rows = candles(coin, interval, startTime - startTime % step, endTime + 1)
        return [{"t": t, "T": t + step - 1, "s": coin, "i": interval,
                 "o": o, "c": c, "h": h, "l": low, "v": v, "n": None}
                for t, o, h, low, c, v in rows]


def main():
    api_key()  # fail early with a clear message
    coin = sys.argv[1] if len(sys.argv) > 1 else "BTC"
    interval = sys.argv[2] if len(sys.argv) > 2 else "1m"
    days = int(sys.argv[3]) if len(sys.argv) > 3 else 30
    end = int(time.time() * 1000)
    start = end - days * 86_400_000

    for cls in (Info, TikTapeInfo):
        got = cls(skip_ws=True).candles_snapshot(coin, interval, start, end)
        first = time.strftime("%Y-%m-%d %H:%M", time.gmtime(got[0]["t"] / 1000)) if got else "-"
        print(f"{cls.__name__:12} {len(got):>7} candles, first {first} UTC")


if __name__ == "__main__":
    main()
