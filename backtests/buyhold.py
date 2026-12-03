import os
import datetime

from trending import settings

from trending.strategy.base import AbstractStrategy
from trending.event import SignalEvent, EventType
from trending.position_sizer.rebalance import LiquidateRebalancePositionSizer

import queue

from trending.trading_session import TradingSession


class BuyAndHoldStrategy(AbstractStrategy):
    """
    A testing strategy that simply purchases (longs) an asset
    upon first receipt of the relevant bar event and
    then holds until the completion of a backtest.
    """
    def __init__(
        self, ticker, events_queue,
        base_quantity=100
    ):
        self.ticker = ticker
        self.events_queue = events_queue
        self.base_quantity = base_quantity
        self.bars = 0
        self.invested = False

    def calculate_signals(self, event):
        if (
            event.type in [EventType.BAR, EventType.TICK] and
            event.ticker == self.ticker
        ):
            if not self.invested and self.bars == 0:
                signal = SignalEvent(
                    self.ticker, "BOT",
                    suggested_quantity=self.base_quantity
                )
                self.events_queue.put(signal)
                self.invested = True
            self.bars += 1


def run(config, testing, tickers, _filename):

    # Backtest information
    title = ['Buy and Hold on %s (total return)' % tickers[0]]
    initial_equity = 100000.0
    start_date = datetime.datetime(2000, 1, 1)  # or the first bar in the data

    end_date = datetime.datetime.now()  # run to the latest bar in the data

    # Use the Buy and Hold Strategy
    events_queue = queue.Queue()
    strategy = BuyAndHoldStrategy(tickers[0], events_queue)

    # Set up the backtest
    # Invest 100% of equity, valued on dividend-adjusted (total-return) prices.
    backtest = TradingSession(
        config, strategy, tickers,
        initial_equity, start_date, end_date,
        events_queue, title=title,
        position_sizer=LiquidateRebalancePositionSizer({tickers[0]: 1.0}),
        adjusted_or_close='adj_close',
    )
    results = backtest.start_trading(testing=testing, filename=_filename)
    return results


if __name__ == "__main__":
    import sys

    # Usage: python -m backtests.buyhold [TICKER]   (default: SPY)
    testing = False
    config = settings.from_file(
        settings.DEFAULT_CONFIG_FILENAME, testing
    )
    tickers = [sys.argv[1] if len(sys.argv) > 1 else "SPY"]
    filename = os.path.join(os.path.expanduser(config.OUTPUT_DIR), tickers[0] + ".png")
    run(config, testing, tickers, filename)
