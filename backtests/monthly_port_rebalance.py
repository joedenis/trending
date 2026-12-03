import calendar
import datetime

from trending import settings
from trending.strategy.base import AbstractStrategy
from trending.position_sizer.rebalance import LiquidateRebalancePositionSizer
from trending.event import SignalEvent, EventType
import queue
from trending.trading_session import TradingSession
from trending.trading_calendar import month_end_trading_days, trading_days_from_csvs


class MonthlyLiquidateRebalanceStrategy(AbstractStrategy):
	"""
    A generic strategy that allows monthly rebalancing of a
    set of tickers, via full liquidation and dollar-weighting
    of new positions.
    Must be used in conjunction with the
    LiquidateRebalancePositionSizer object to work correctly.
    """

	def __init__(self, tickers, events_queue, rebalance_dates):
		self.tickers = tickers
		self.events_queue = events_queue
		# last trading day of each rebalance period (see trending.trading_calendar)
		self.rebalance_dates = rebalance_dates
		self.tickers_invested = self._create_invested_list()

	def _end_of_month(self, cur_time):
		"""
        Determine if the current day is at the end of the month.
        """
		cur_day = cur_time.day
		end_day = calendar.monthrange(cur_time.year, cur_time.month)[1]
		return cur_day == end_day

	def _create_invested_list(self):
		"""
        Create a dictionary with each ticker as a key, with
        a boolean value depending upon whether the ticker has
        been "invested" yet. This is necessary to avoid sending
        a liquidation signal on the first allocation.
        """
		tickers_invested = {ticker:False for ticker in self.tickers}
		return tickers_invested

	def calculate_signals(self, event):
		"""
        For a particular received BarEvent, determine whether
        it is the end of the month (for that bar) and generate
        a liquidation signal, as well as a purchase signal,
        for each ticker.
        """
		if (
				event.type in [EventType.BAR, EventType.TICK] and
				event.time in self.rebalance_dates
		):
			ticker = event.ticker
			if self.tickers_invested[ticker]:
				liquidate_signal = SignalEvent(ticker, "EXIT")
				self.events_queue.put(liquidate_signal)
			long_signal = SignalEvent(ticker, "BOT")
			self.events_queue.put(long_signal)
			self.tickers_invested[ticker] = True


def run(config, testing, tickers, filename):
	# Backtest information
	title = [
		'Monthly Liquidate/Rebalance on 60%/40% SPY/AGG Portfolio'
	]
	initial_equity = 500000.0
	start_date = datetime.datetime(2006, 11, 1)
	end_date = datetime.datetime.now()  # run to the latest bar in the data

	# Use the Monthly Liquidate And Rebalance strategy
	events_queue = queue.Queue()
	strategy = MonthlyLiquidateRebalanceStrategy(
		tickers, events_queue,
		rebalance_dates=month_end_trading_days(
			trading_days_from_csvs(config.CSV_DATA_DIR, tickers)
		)
	)

	# Use the liquidate and rebalance position sizer
	# with prespecified ticker weights
	ticker_weights = {
		"SPY":0.6,
		"AGG":0.4,
	}
	position_sizer = LiquidateRebalancePositionSizer(
		ticker_weights
	)

	# Set up the backtest
	backtest = TradingSession(
		config, strategy, tickers,
		initial_equity, start_date, end_date,
		events_queue, position_sizer=position_sizer,
		title=title, benchmark=tickers[0],
		adjusted_or_close='adj_close',  # total return, dividends included
	)
	results = backtest.start_trading(testing=testing)
	return results


if __name__ == "__main__":
	# Configuration data
	testing = False
	config = settings.from_file(
		settings.DEFAULT_CONFIG_FILENAME, testing
	)
	tickers = ["SPY", "AGG"]
	filename = None
	rebalancing = run(config, testing, tickers, filename)
	print(rebalancing['positions'])
