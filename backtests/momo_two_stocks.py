"""
Accelerating Dual Momentum.

A faster variant of Gary Antonacci's Dual Momentum (GEM), published as
"Accelerating Dual Momentum" on the Engineered Portfolio blog.

Each risky asset (US large caps vs. international small caps) is scored by the
average of its 1, 3 and 6-month total returns.

* Relative momentum: hold the asset with the higher score.
* Absolute momentum: if even the best score is not positive, hold long-term
  Treasuries instead.
* Optional bond filter (``cash_asset``): if long Treasuries do not have positive
  momentum either, hold T-bills (or cash). This guards against years such as
  2022, when stocks and long bonds fell together.

The portfolio is 100% in one asset and is re-assessed on the last trading day
of each month.
"""
from collections import deque
import datetime
import os

import numpy as np
import pandas as pd

from trending import settings

from trending.strategy.base import AbstractStrategy
from trending.position_sizer.rebalance import LiquidateRebalancePositionSizer

from trending.event import SignalEvent, EventType

import queue

from trending.trading_session import TradingSession
from trending.trading_calendar import month_end_trading_days, trading_days_from_csvs


class AcceleratingMomentumStrategy(AbstractStrategy):
    """
    tickers - every instrument traded, including the safe asset
    safe_asset - held when no risky asset has positive momentum
    events_queue - the system events queue
    month_end_dates - trading days on which to rebalance
        (see ``month_end_trading_days``)
    cash_asset - optional final fallback when the safe asset's own momentum is
        not positive: a T-bill ticker, or CASH to hold uninvested cash.
        None (default) always holds the safe asset, as in the standard rules.
    windows - lookbacks in trading days: 1, 3 and 6 months
    """

    def __init__(
            self, tickers, safe_asset, events_queue, month_end_dates,
            windows=(21, 63, 126), base_quantity=100, cash_asset=None
    ):
        self.tickers = tickers
        self.safe_asset = safe_asset
        self.cash_asset = cash_asset
        self.risky_assets = [t for t in tickers if t not in (safe_asset, cash_asset)]
        self.events_queue = events_queue
        self.month_end_dates = month_end_dates
        self.windows = windows
        self.base_quantity = base_quantity
        self.tickers_invested = {ticker: False for ticker in tickers}
        # One extra bar so that the longest window has a starting price.
        self.ticker_bars = {
            ticker: deque(maxlen=max(windows) + 1) for ticker in tickers
        }
        self.cur_time = None
        self.seen_today = set()

    @staticmethod
    def momentum_score(prices, windows=(21, 63, 126)):
        """Average simple return over each lookback window."""
        return np.mean([prices[-1] / prices[-1 - w] - 1 for w in windows])

    def which_asset_to_invest(self, scores, water_mark=0, safe_score=None):
        """
        Relative momentum picks the strongest risky asset; absolute momentum
        sends the portfolio to the safe asset if even that one is not trending up.
        With a ``cash_asset`` configured, the safe asset must also have positive
        momentum, otherwise the cash asset is held. Returns None for cash.
        """
        best = max(scores, key=scores.get)
        if scores[best] > water_mark:
            return best
        if self.cash_asset is None or (safe_score is not None and safe_score > water_mark):
            return self.safe_asset
        return None if self.cash_asset == "CASH" else self.cash_asset

    def calculate_signals(self, event):
        if (
            event.type not in [EventType.BAR, EventType.TICK] or
            event.ticker not in self.tickers
        ):
            return

        if event.time != self.cur_time:
            self.cur_time = event.time
            self.seen_today = set()
        self.ticker_bars[event.ticker].append(event.adj_close_price)
        self.seen_today.add(event.ticker)

        # Decide once every price for the day is in, and only at month end.
        if len(self.seen_today) < len(self.tickers):
            return
        if event.time not in self.month_end_dates:
            return
        if any(
            len(self.ticker_bars[t]) < self.ticker_bars[t].maxlen
            for t in self.tickers
        ):
            return

        scores = {
            t: self.momentum_score(self.ticker_bars[t], self.windows)
            for t in self.risky_assets
        }
        safe_score = self.momentum_score(self.ticker_bars[self.safe_asset], self.windows)
        target = self.which_asset_to_invest(scores, safe_score=safe_score)

        for ticker in self.tickers:
            if self.tickers_invested[ticker] and ticker != target:
                print("EXIT %s: %s" % (ticker, event.time))
                self.events_queue.put(SignalEvent(ticker, "EXIT"))
                self.tickers_invested[ticker] = False
        if target is not None and not self.tickers_invested[target]:
            print("LONG %s: %s" % (target, event.time))
            self.events_queue.put(
                SignalEvent(target, "BOT", suggested_quantity=self.base_quantity)
            )
            self.tickers_invested[target] = True


def run(config, testing, tickers, safe_asset, filename, cash_asset=None):
	# Backtest information
	title = ['Accelerating Dual Momentum: SPY / VINEX, VUSTX as safe asset']
	initial_equity = 10000.0
	start_date = datetime.datetime(2000, 1, 1)
	end_date = datetime.datetime.now()  # run to the latest bar in the data

	# Rebalance on the last day of each month that every instrument traded.
	trading_days = trading_days_from_csvs(config.CSV_DATA_DIR, tickers)

	events_queue = queue.Queue()
	strategy = AcceleratingMomentumStrategy(
		tickers, safe_asset, events_queue,
		month_end_dates=month_end_trading_days(trading_days),
		cash_asset=cash_asset
	)

	# Use the liquidate and rebalance position sizer
	# with prespecified ticker weights
	# 100% of equity in whichever single asset is held
	ticker_weights = {ticker: 1 for ticker in tickers}
	position_sizer = LiquidateRebalancePositionSizer(
		ticker_weights
	)


	# Set up the backtest
	backtest = TradingSession(
		config, strategy, tickers,
		initial_equity, start_date, end_date,
		events_queue, position_sizer=position_sizer, title=title,
		benchmark=tickers[1],
		# Mutual funds pay large distributions: trade and value on total-return
		# (adjusted) prices so the momentum signal and the P&L agree.
		adjusted_or_close='adj_close',
	)
	results = backtest.start_trading(testing=testing)
	# results = backtest.start_trading(testing=Fa)

	return results


if __name__ == "__main__":
	# Configuration data
	testing = False

	# unresolved referenece for settings
	config = settings.from_file(
		settings.DEFAULT_CONFIG_FILENAME, testing
	)
	tickers = ["VUSTX", "SPY", "VINEX"]
	safe_asset = "VUSTX"
	filename = None

	spy_momo = run(config, testing, tickers, safe_asset, filename)

	print(spy_momo['positions'])


