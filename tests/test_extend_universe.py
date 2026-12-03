import pandas as pd
import pytest

from scripts.extend_sp500_universe import adjusted_bars, membership_days, splice


def frame(dates, closes):
    df = pd.DataFrame({"Open": closes, "High": closes, "Low": closes, "Close": closes,
                       "Volume": 100.0}, index=pd.DatetimeIndex(dates))
    df["Adj Close"] = df["Close"]
    return df


def test_splice_rescales_new_prices_to_join_without_a_jump():
    old = frame(["2018-02-26", "2018-02-27"], [50.0, 51.0])
    # Same stock, adjusted to a later date, so every price is 2x lower.
    new = frame(["2018-02-27", "2018-02-28", "2018-03-01"], [25.5, 26.0, 26.5])

    joined = splice(old, new)

    assert list(joined.index.strftime("%m-%d")) == ["02-26", "02-27", "02-28", "03-01"]
    assert joined["Close"].tolist() == pytest.approx([50.0, 51.0, 52.0, 53.0])
    assert joined.index.is_unique


def test_adjusted_bars_scale_ohlc_by_the_adjustment_factor():
    raw = frame(["2020-01-02"], [100.0])
    raw["Adj Close"] = 80.0
    adj = adjusted_bars(raw)
    assert adj.loc["2020-01-02", ["Open", "Close", "Adj Close"]].tolist() == [80.0, 80.0, 80.0]


def test_membership_uses_previous_month_end_snapshot():
    snapshots = {
        pd.Timestamp("2020-01-31"): ["AAA"],
        pd.Timestamp("2020-02-29"): ["AAA", "BBB"],   # BBB joins during February
        pd.Timestamp("2020-03-31"): [],
    }
    days = pd.bdate_range("2020-02-01", "2020-03-31")
    allowed = membership_days(snapshots, days)
    # BBB is only tradable from March: it was not a member at the end of January.
    assert allowed["BBB"].min() == pd.Timestamp("2020-03-02")
    assert allowed["AAA"].min() == pd.Timestamp("2020-02-03")


def test_validate_rejects_a_reused_ticker_with_junk_data():
    from scripts.extend_sp500_universe import validate
    days = pd.bdate_range("2023-12-11", "2023-12-15")
    junk = frame(days, [1.0e8] * 5)
    junk["Volume"] = 0.0
    problems = validate(junk, days)
    assert "zero volume" in problems and "implausible price level" in problems


def _walk(seed, n=40):
    import numpy as np
    rng = np.random.RandomState(seed)
    return list(100 * np.cumprod(1 + rng.normal(0, 0.02, n)))


def test_validate_rejects_a_different_company_under_the_same_ticker():
    from scripts.extend_sp500_universe import validate
    dates = pd.bdate_range("2018-01-02", periods=40)
    old = frame(dates, _walk(1))
    other_company = frame(dates, _walk(2))
    problems = validate(other_company, dates[-1:], old)
    assert any("returns do not match" in p for p in problems)


def test_validate_accepts_the_same_company_after_a_stock_split():
    from scripts.extend_sp500_universe import validate
    dates = pd.bdate_range("2018-01-02", periods=40)
    old = frame(dates, _walk(1))
    # Same returns, but a later 20:1 split makes every adjusted price 20x lower.
    same_company = frame(dates, [p / 20 for p in _walk(1)])
    assert validate(same_company, dates[-1:], old) == []
