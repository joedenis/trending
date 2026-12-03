import os

import numpy as np
import pandas as pd

from trending.statistics.summary_chart import _num, plot_summary, summary_stats, yearly_returns


def test_yearly_returns_drops_a_short_first_year_and_keeps_the_partial_last():
    days = pd.bdate_range("2011-12-20", "2013-06-28")
    equity = pd.Series(np.linspace(100, 200, len(days)), index=days)
    years = yearly_returns(equity)
    assert list(years.index) == [2012, 2013]
    first = equity[equity.index.year == 2012]
    assert np.isclose(years[2012], first.iloc[-1] / equity[equity.index.year == 2011].iloc[-1] - 1)


def test_summary_stats_on_a_known_curve():
    days = pd.bdate_range("2020-01-01", periods=3)
    stats = summary_stats(pd.Series([100.0, 80.0, 120.0], index=days))
    assert np.isclose(stats["max_dd"], -0.2)


def test_number_format_uses_true_minus_and_no_negative_zero():
    assert _num(-12.34, 1) == "−12.3"
    assert _num(-0.04, 0) == "0"


def test_plot_summary_writes_an_image(tmp_path):
    days = pd.bdate_range("2015-01-01", "2017-12-29")
    rng = np.random.RandomState(0)
    strategy = pd.Series(1e5 * np.cumprod(1 + rng.normal(0, 0.01, len(days))), index=days)
    benchmark = pd.Series(50 * np.cumprod(1 + rng.normal(0, 0.01, len(days))), index=days)
    path = plot_summary(strategy, benchmark, str(tmp_path / "chart.png"), "Test")
    assert os.path.getsize(path) > 10000
