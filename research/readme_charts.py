"""
Rebuild the README's strategy charts from saved equity curves.

    python -m research.readme_charts

A backtest run with an output filename also writes ``<name>_equity.csv`` next to
its tearsheet. This script turns those curves into the summary charts in
docs/images/ and prints the calendar-year tables used in the README, so the
charts can be restyled without re-running a backtest.
"""
import os

import pandas as pd

from trending import settings
from trending.statistics.summary_chart import plot_summary, summary_stats, yearly_table

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMAGES = os.path.join(REPO_ROOT, "docs", "images")

CHARTS = [
    # equity csv in OUTPUT_DIR, image name, title, strategy label
    ("expo_momo_equity.csv", "clenow_momentum.png",
     "Clenow momentum on the S&P 500 vs SPY", "Clenow momentum"),
]


def load_curves(csv_path, config):
    """
    Strategy equity and benchmark from a saved curve. Backtests run without a
    benchmark (e.g. expo_momo) fall back to SPY adjusted close from CSV_DATA_DIR.
    """
    frame = pd.read_csv(csv_path, index_col=0, parse_dates=True)
    if "benchmark" in frame:
        return frame["equity"], frame["benchmark"]
    spy_path = os.path.join(os.path.expanduser(config.CSV_DATA_DIR), "SPY.csv")
    spy = pd.read_csv(spy_path, index_col="Date", parse_dates=True)["Adj Close"]
    spy = spy.reindex(frame.index).ffill()
    return frame["equity"], spy


def from_first_trade(strategy, benchmark):
    """
    Drop the warm-up: start both curves at the close before the strategy's
    equity first moves, so idle cash days don't count against it.
    """
    moved = strategy.index[strategy != strategy.iloc[0]]
    if len(moved) == 0:
        return strategy, benchmark
    start = strategy.index[strategy.index.get_loc(moved[0]) - 1]
    return strategy[start:], benchmark[start:]


def main():
    config = settings.from_file()
    out = os.path.expanduser(config.OUTPUT_DIR)
    for csv_name, image, title, label in CHARTS:
        csv_path = os.path.join(out, csv_name)
        if not os.path.exists(csv_path):
            print("skipping %s: run the backtest first (%s missing)" % (image, csv_path))
            continue
        strategy, benchmark = from_first_trade(*load_curves(csv_path, config))
        start, end = strategy.index[0], strategy.index[-1]
        path = plot_summary(strategy, benchmark, os.path.join(IMAGES, image),
                            "%s, %d–%d" % (title, start.year + (start.month == 12), end.year),
                            strategy_label=label, benchmark_label="SPY")
        print("saved", path)
        for name, curve in ((label, strategy), ("SPY", benchmark)):
            st = summary_stats(curve)
            print("  %-16s CAGR %5.1f%%  Sharpe %.2f  vol %.1f%%  max DD %.1f%%" % (
                name, st["cagr"] * 100, st["sharpe"], st["vol"] * 100, st["max_dd"] * 100))
        print()
        print(yearly_table({label: strategy, "SPY": benchmark}))
        print()


if __name__ == "__main__":
    main()
