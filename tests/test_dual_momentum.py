import queue

import numpy as np
import pandas as pd
import pytest

from backtests.momo_two_stocks import AcceleratingMomentumStrategy
from trending.trading_calendar import month_end_trading_days


@pytest.fixture
def strategy():
    return AcceleratingMomentumStrategy(
        ["VUSTX", "SPY", "VINEX"], "VUSTX", queue.Queue(), month_end_dates=set()
    )


@pytest.mark.parametrize("spy, vinex, expected", [
    (0.04, 0.02, "SPY"),      # both up: strongest wins
    (0.04, -0.01, "SPY"),     # markets disagree: still hold the winner
    (-0.01, 0.03, "VINEX"),
    (-0.02, -0.01, "VUSTX"),  # best score negative: absolute momentum -> bonds
    (0.0, -0.01, "VUSTX"),    # flat is not positive
])
def test_relative_then_absolute_momentum(strategy, spy, vinex, expected):
    assert strategy.which_asset_to_invest({"SPY": spy, "VINEX": vinex}) == expected


def test_momentum_score_uses_simple_returns_from_start_price():
    prices = np.ones(127)
    prices[-1] = 1.5                    # +50% over every window
    assert AcceleratingMomentumStrategy.momentum_score(prices) == pytest.approx(0.5)


def test_six_month_window_reaches_back_126_bars():
    prices = np.full(127, 2.0)
    prices[0] = 1.0                     # only the 126-bar-ago price differs
    score = AcceleratingMomentumStrategy.momentum_score(prices)
    assert score == pytest.approx(1.0 / 3)  # (0 + 0 + 100%) / 3


def test_month_end_uses_last_trading_day_not_calendar_day():
    # August 2019 ended on a Saturday; the last trading day was Friday 30th.
    dates = pd.bdate_range("2019-08-01", "2019-09-30")
    ends = month_end_trading_days(dates)
    assert pd.Timestamp("2019-08-30") in ends
    assert pd.Timestamp("2019-09-30") in ends
    assert len(ends) == 2


@pytest.mark.parametrize("cash_asset, bond_score, expected", [
    (None, -0.05, "VUSTX"),     # original rules: always bonds
    ("VFISX", 0.02, "VUSTX"),   # bonds trending up: hold bonds
    ("VFISX", -0.05, "VFISX"),  # bonds falling too (e.g. 2022): T-bills
    ("CASH", -0.05, None),      # or plain cash
])
def test_bond_filter_falls_back_to_tbills(cash_asset, bond_score, expected):
    tickers = ["VUSTX", "SPY", "VINEX"] + (["VFISX"] if cash_asset == "VFISX" else [])
    strategy = AcceleratingMomentumStrategy(
        tickers, "VUSTX", queue.Queue(),
        month_end_dates=set(), cash_asset=cash_asset,
    )
    assert strategy.risky_assets == ["SPY", "VINEX"]
    scores = {"SPY": -0.02, "VINEX": -0.01}
    assert strategy.which_asset_to_invest(scores, safe_score=bond_score) == expected


def test_quarter_ends_only():
    dates = pd.bdate_range("2012-01-01", "2012-12-31")
    ends = month_end_trading_days(dates, months=(3, 6, 9, 12))
    # 31 Mar 2012 was a Saturday: the rebalance must fall on Friday 30th.
    assert sorted(d.strftime("%m-%d") for d in ends) == ["03-30", "06-29", "09-28", "12-31"]


def test_unfinished_final_month_is_not_a_month_end():
    dates = pd.bdate_range("2026-10-01", "2026-12-01")   # data stops on 1 December
    ends = month_end_trading_days(dates)
    assert pd.Timestamp("2026-12-01") not in ends
    assert pd.Timestamp("2026-11-30") in ends
