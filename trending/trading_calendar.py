"""
Rebalance dates derived from the price data itself.

Checking ``day == last calendar day of the month`` silently skips every month
that ends on a weekend or holiday. These helpers instead return the last date
on which the instruments actually traded.
"""
import os

import pandas as pd


def trading_days_from_csvs(csv_dir, tickers):
    """Dates on which every ticker in ``tickers`` has a bar."""
    common = None
    for ticker in tickers:
        dates = set(pd.read_csv(
            os.path.join(csv_dir, ticker + ".csv"),
            usecols=[0], index_col=0, parse_dates=True,
        ).index)
        common = dates if common is None else common & dates
    return common or set()


def month_end_trading_days(dates, months=None):
    """
    The last trading date of each calendar month in ``dates``.

    ``months`` optionally restricts the result, e.g. ``(3, 6, 9, 12)`` for
    quarter ends or ``(12,)`` for year ends.
    """
    dates = pd.DatetimeIndex(sorted(set(dates)))
    if len(dates) == 0:
        return set()
    ends = set(pd.Series(dates, index=dates).groupby([dates.year, dates.month]).max())
    # The data's final month may still be in progress: its latest bar is only a
    # month end if no business days of that month remain.
    last = dates[-1]
    if last < last + pd.offsets.BMonthEnd(0):
        ends.discard(last)
    return {d for d in ends if months is None or d.month in months}
