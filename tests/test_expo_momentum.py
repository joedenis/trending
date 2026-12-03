from collections import deque

import numpy as np
import pytest

from backtests.expo_momo import ExponentialMomentum


def test_perfect_exponential_trend_scores_annualised_growth():
    daily_growth = 0.001
    prices = 100 * np.exp(daily_growth * np.arange(90))
    # R^2 == 1 for a perfect log-linear trend, so the score is the annualised slope.
    assert ExponentialMomentum.expo_momentum(prices) == pytest.approx((1 + daily_growth) ** 252)


def test_noisy_trend_is_penalised_by_r_squared():
    rng = np.random.RandomState(0)
    smooth = 100 * np.exp(0.001 * np.arange(90))
    noisy = smooth * np.exp(rng.normal(0, 0.03, 90))
    assert ExponentialMomentum.expo_momentum(noisy) < ExponentialMomentum.expo_momentum(smooth)


def test_falling_market_scores_below_one():
    prices = 100 * np.exp(-0.002 * np.arange(90))
    assert ExponentialMomentum.expo_momentum(prices) < 1


def _strategy_with_history(prices):
    strategy = ExponentialMomentum.__new__(ExponentialMomentum)
    strategy.ticker_bars = {"X": deque(prices, maxlen=100)}
    return strategy


def test_below_100_dma():
    strategy = _strategy_with_history([100.0] * 100)
    assert strategy.below_100_dma(99.0, "X")
    assert not strategy.below_100_dma(101.0, "X")


def test_gap_filter_flags_moves_over_15_percent():
    calm = [100.0 + i * 0.1 for i in range(100)]
    assert not _strategy_with_history(calm).move_greater_than_15("X")

    gapped = calm[:50] + [p * 1.2 for p in calm[50:]]
    assert _strategy_with_history(gapped).move_greater_than_15("X")


@pytest.mark.parametrize("day, expected", [(8, False), (11, True), (18, False)])
def test_second_wednesday_rebalance_day(day, expected):
    import datetime
    # March 2020: Wednesdays fall on 4, 11, 18, 25
    date = datetime.datetime(2020, 3, day)
    assert ExponentialMomentum.is_second_wed(date) == expected
