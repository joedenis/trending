#!/usr/bin/env python3
"""
Download daily OHLCV + adjusted close from Yahoo Finance into CSV_DATA_DIR.

    python scripts/download_yahoo_prices.py SPY VINEX VUSTX
    python scripts/download_yahoo_prices.py AAPL --start 2010-01-01

Files are written in the layout the backtester reads
(Date,Open,High,Low,Close,Volume,Adj Close). An existing file is moved to
CSV_DATA_DIR/_archive/<TICKER>_<timestamp>.csv before being replaced, because
Yahoo re-bases adjusted prices on every new dividend, so old and new files are
not row-for-row comparable.

Note: Yahoo only serves instruments that still trade, so this is not suitable
for building survivorship-free stock universes.
"""
import argparse
import datetime as dt
import json
import os
import shutil
import sys
import time
import urllib.request

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from trending import settings  # noqa: E402

CHART_URL = (
    "https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"
    "?period1={start}&period2={end}&interval=1d"
    "&events=div%2Csplit&includeAdjustedClose=true"
)


def fetch_daily_bars(ticker, start="1990-01-01"):
    start_ts = int(pd.Timestamp(start, tz="UTC").timestamp())
    end_ts = int(time.time())
    request = urllib.request.Request(
        CHART_URL.format(ticker=ticker, start=start_ts, end=end_ts),
        headers={"User-Agent": "Mozilla/5.0"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.load(response)

    error = payload["chart"].get("error")
    if error:
        raise RuntimeError("%s: %s" % (ticker, error.get("description", error)))
    result = payload["chart"]["result"][0]
    quote = result["indicators"]["quote"][0]
    tz = result["meta"]["exchangeTimezoneName"]

    dates = (
        pd.to_datetime(result["timestamp"], unit="s", utc=True)
        .tz_convert(tz).normalize().tz_localize(None)
    )
    bars = pd.DataFrame(
        {
            "Open": quote["open"],
            "High": quote["high"],
            "Low": quote["low"],
            "Close": quote["close"],
            "Volume": quote["volume"],
            "Adj Close": result["indicators"]["adjclose"][0]["adjclose"],
        },
        index=pd.Index(dates, name="Date"),
    )
    bars = bars.dropna(subset=["Close", "Adj Close"])
    # Today's bar is still forming while the market is open.
    today = pd.Timestamp.now(tz=tz).normalize().tz_localize(None)
    bars = bars[bars.index < today]
    bars["Volume"] = bars["Volume"].fillna(0)
    return bars[~bars.index.duplicated(keep="last")]


def save(ticker, bars, csv_dir):
    os.makedirs(csv_dir, exist_ok=True)
    path = os.path.join(csv_dir, ticker + ".csv")
    if os.path.exists(path):
        archive = os.path.join(csv_dir, "_archive")
        os.makedirs(archive, exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        target = os.path.join(archive, "%s_%s.csv" % (ticker, stamp))
        if os.path.exists(target):
            raise FileExistsError(target)
        shutil.move(path, target)
    bars.to_csv(path)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("tickers", nargs="+")
    parser.add_argument("--start", default="1990-01-01")
    args = parser.parse_args()

    csv_dir = settings.from_file().CSV_DATA_DIR
    for ticker in args.tickers:
        bars = fetch_daily_bars(ticker, args.start)
        path = save(ticker, bars, csv_dir)
        print("%-6s %s -> %s  %5d rows  %s" % (
            ticker, bars.index[0].date(), bars.index[-1].date(), len(bars), path))
        time.sleep(1)


if __name__ == "__main__":
    main()
