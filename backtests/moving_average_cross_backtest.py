from collections import deque
import datetime

import numpy as np

# removed this setting will lhave to iput this manually
from trending import settings

from trending.strategy.base import AbstractStrategy
from trending.event import SignalEvent, EventType
# from qstrader.compat import queue

# not sure which queue which actually need to use here:
import queue

from trending.trading_session import TradingSession
from trending.position_sizer.rebalance import LiquidateRebalancePositionSizer

class MovingAverageCrossStrategy(AbstractStrategy):
    """
    Requires:
    ticker - The ticker symbol being used for moving averages
    events_queue - A handle to the system events queue
    short_window - Lookback period for short moving average
    long_window - Lookback period for long moving average
    """
    def __init__(
        self, ticker,
        events_queue,
        short_window=100,
        long_window=300,
        base_quantity=100
    ):
        self.ticker = ticker
        self.events_queue = events_queue
        self.short_window = short_window
        self.long_window = long_window
        self.base_quantity = base_quantity
        self.bars = 0
        self.invested = False
        self.sw_bars = deque(maxlen=self.short_window)
        self.lw_bars = deque(maxlen=self.long_window)

    def calculate_signals(self, event):
        if (
            event.type == EventType.BAR and
            event.ticker == self.ticker
        ):
            # Add latest adjusted closing price to the
            # short and long window bars
            self.lw_bars.append(event.adj_close_price)
            if self.bars > self.long_window - self.short_window:
                self.sw_bars.append(event.adj_close_price)

            # Enough bars are present for trading
            if self.bars > self.long_window:
                # Calculate the simple moving averages
                short_sma = np.mean(self.sw_bars)
                long_sma = np.mean(self.lw_bars)
                # Trading signals based on moving average cross
                if short_sma > long_sma and not self.invested:
                    print("LONG %s: %s" % (self.ticker, event.time))
                    signal = SignalEvent(
                        self.ticker, "BOT",
                        suggested_quantity=self.base_quantity
                    )
                    self.events_queue.put(signal)
                    self.invested = True
                elif short_sma < long_sma and self.invested:
                    print("EXIT %s: %s" % (self.ticker, event.time))
                    signal = SignalEvent(self.ticker, "EXIT")
                    self.events_queue.put(signal)
                    self.invested = False
            self.bars += 1


def run(config, testing, tickers, filename):
    # Backtest information
    short_window, long_window = 50, 100
    title = ['Moving Average Crossover on %s: %dx%d' % (tickers[0], short_window, long_window)]
    initial_equity = 10000.0
    start_date = datetime.datetime(2000, 1, 1)
    end_date = datetime.datetime.now()  # run to the latest bar in the data

    # Use the MAC Strategy
    events_queue = queue.Queue()
    strategy = MovingAverageCrossStrategy(
        tickers[0], events_queue,
        short_window=short_window,
        long_window=long_window
    )

    # Set up the backtest
    backtest = TradingSession(
        config, strategy, tickers,
        initial_equity, start_date, end_date,
        events_queue, title=title,
        benchmark=tickers[1],
        # 100% of equity in the stock when long, cash when flat
        position_sizer=LiquidateRebalancePositionSizer({tickers[0]: 1.0}),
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


    tickers = ["AAPL", "SPY"]
    filename = None
    ma_crossover = run(config, testing, tickers, filename)
    for key in ma_crossover:
        print(key)
    positions_history = ma_crossover['positions']
    print(ma_crossover['positions'])