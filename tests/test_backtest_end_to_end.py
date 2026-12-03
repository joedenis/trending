import pytest
import numpy as np
from munch import munchify

from backtests import buyhold


def test_buy_and_hold_backtest_runs_and_tracks_the_market(tmp_path, price_csv):
    # A steadily rising market over 2020.
    price_csv("SPY", 100 * np.exp(0.0005 * np.arange(252)))
    config = munchify({"CSV_DATA_DIR": str(tmp_path), "OUTPUT_DIR": str(tmp_path)})

    results = buyhold.run(config, True, ["SPY"], str(tmp_path / "tearsheet.png"))

    equity = results["equity"]
    assert equity.iloc[-1] > equity.iloc[0]
    assert results["max_drawdown"] == 0
    assert (tmp_path / "tearsheet.png").exists() is False  # testing mode skips plotting


def test_close_mode_values_positions_on_unadjusted_prices(tmp_path, price_csv):
    import datetime
    import queue
    from trending.trading_session import TradingSession

    # Adjusted prices far below raw closes (e.g. a fund paying big distributions).
    df = price_csv("SPY", np.full(252, 100.0))
    df["Adj Close"] = 40.0
    df.to_csv(str(tmp_path / "SPY.csv"))
    config = munchify({"CSV_DATA_DIR": str(tmp_path), "OUTPUT_DIR": str(tmp_path)})

    events = queue.Queue()
    session = TradingSession(
        config, buyhold.BuyAndHoldStrategy("SPY", events, base_quantity=500), ["SPY"],
        100000.0, datetime.datetime(2020, 1, 1), datetime.datetime(2021, 1, 1), events,
        adjusted_or_close="Close", title=["close mode"],
    )
    equity = session.start_trading(testing=True)["equity"]

    # Flat raw prices: equity should only move by commission, never collapse.
    assert equity.min() > 0.999 * equity.iloc[0]


def test_buy_and_hold_is_fully_invested_in_total_return(tmp_path, price_csv):
    df = price_csv("SPY", np.full(252, 100.0))
    df["Adj Close"] = np.linspace(50.0, 100.0, 252)   # dividends reinvested: +100%
    df.to_csv(str(tmp_path / "SPY.csv"))
    config = munchify({"CSV_DATA_DIR": str(tmp_path), "OUTPUT_DIR": str(tmp_path)})

    equity = buyhold.run(config, True, ["SPY"], None)["equity"]

    assert equity.iloc[-1] / equity.iloc[0] == pytest.approx(2.0, rel=0.01)


def test_price_handler_searches_folders_in_order(tmp_path):
    import queue
    from trending.price_handler.yahoo_daily_csv_bar import YahooDailyCsvBarPriceHandler
    from conftest import write_price_csv

    universe, prices = tmp_path / "universe", tmp_path / "prices"
    universe.mkdir(); prices.mkdir()
    write_price_csv(universe, "AAA", [10.0] * 5)          # point-in-time copy
    write_price_csv(prices, "AAA", [99.0] * 50)           # full history, must be ignored
    write_price_csv(prices, "SPY", [300.0] * 50)          # only in the general folder

    handler = YahooDailyCsvBarPriceHandler(
        [str(universe), str(prices)], queue.Queue(), ["AAA", "SPY"]
    )
    assert len(handler.tickers_data["AAA"]) == 5
    assert len(handler.tickers_data["SPY"]) == 50
