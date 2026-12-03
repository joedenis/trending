# trending

An event-driven backtesting engine in Python, plus some basic systematic
trend-following and momentum strategies.

- **Accelerating Dual Momentum**: rotates monthly between US stocks, international stocks and bonds.
- **Clenow-style S&P 500 momentum**: holds the S&P 500 stocks with the strongest trends, sized by volatility.

**Live use:** a reporting pipeline built on this engine, with QuantStats rendering
the HTML, produced the yearly performance reports for my personal trading in index
futures and FX. They are published at
[praescire.co.uk/performance](https://praescire.co.uk/performance/).

## Contents

- [Results](#results)
- [Architecture](#architecture)
- [Strategies](#strategies)
- [Getting started](#getting-started)
- [Configuration](#configuration)
- [Data](#data)
- [Testing](#testing)
- [Known limitations](#known-limitations)
- [Acknowledgements](#acknowledgements)

## Results

### Accelerating Dual Momentum, 2000–2026

![Accelerating Dual Momentum vs SPY](docs/images/dual_momentum.png)

| CAGR / Sharpe / Max DD | 2000 – Nov 2026 | Last 15 years (Dec 2011 – Nov 2026) |
|---|---|---|
| Bonds as the safe asset | 13.3% / 0.97 / −36.3% | 10.4% / 0.77 / −36.3% |
| Bonds or T-bills | 13.0% / 0.98 / **−22.2%** | 11.0% / 0.85 / **−22.2%** |
| SPY buy & hold | 8.1% / 0.50 / −55.2% | 14.6% / 0.90 / −33.7% |

- **It earns its keep in long bear markets.** From 2000 it beat SPY by about 5%
  a year, almost all of it from sidestepping the 2000–02 and 2008 crashes.
- **Lags in a long bull market.** From 2011 to 2026 it trailed SPY by about 4% a
  year. It sells after a sharp drop and misses the rebound (SPY −13% to Feb 2016, −19% to Dec 2018).
  It still had a smaller max drawdown (−22% vs −34%).
- **2022: bonds were not the safe asset.** Rising rates sank long bonds along
  with stocks, and the strategy lost 30% against SPY's 18%. Whether bonds are
  the right safe asset is debatable; T-bills look preferable (max drawdown −22%
  instead of −36%).

Reproduce with `python -m research.dual_momentum_variants`.

### Clenow-style momentum on the S&P 500, 2013 – 2026

![Clenow momentum vs SPY](docs/images/clenow_momentum.png)

Oct 2013 – Dec 2026, on a point-in-time universe of 832 stocks. The backtest
starts in Dec 2012, but each stock needs 200 days of history, so the first trade
is on 17 Oct 2013. Both curves are measured from that date.

| | CAGR | Sharpe | Volatility | Max DD |
|---|---|---|---|---|
| Momentum strategy | 10.4% | 0.68 | 16.6% | −26.9% |
| SPY buy & hold | 13.6% | 0.83 | 17.1% | −33.7% |

It trails SPY because 2013–2026 was led by a few mega-cap tech stocks, which an
equal-risk portfolio of 20–30 stocks underweights. The trend filter limited 2022
to −4% against SPY's −18%.

## Architecture

The engine is event-driven: a backtest replays history one bar at a time through
the same components a live system would use. A strategy sees each bar only when it
arrives, so it cannot compute a signal from future prices.

```mermaid
flowchart LR
    PH[Price handler<br/>CSV / IQFeed / IG] -- BAR --> Q[(Event queue)]
    Q -- BAR --> S[Strategy]
    S -- SIGNAL --> Q
    Q -- SIGNAL --> PF[Portfolio handler]
    PF --> PS[Position sizer] --> RM[Risk manager]
    RM -- ORDER --> Q
    Q -- ORDER --> EX[Execution handler<br/>IB commission model]
    EX -- FILL --> Q
    Q -- FILL --> PF
    PF --> ST[Statistics / tearsheet]
```

| Component | Role | Implementations |
|---|---|---|
| `price_handler` | Streams market data as `BarEvent`/`TickEvent`s | Yahoo-format daily CSV, IQFeed intraday, historic ticks, IG live stream |
| `strategy` | Turns market events into `SignalEvent`s | see [Strategies](#strategies) |
| `position_sizer` | Converts a signal into a share quantity | fixed, naive, liquidate-and-rebalance, **ATR risk parity** |
| `risk_manager` | Vetoes or amends sized orders | pass-through, **cash-constrained momentum manager** |
| `execution_handler` | Simulates fills and commissions | Interactive Brokers fee schedule |
| `statistics` | Equity curve, Sharpe, drawdown, trade stats, tearsheet | `TearsheetStatistics`, `SimpleStatistics` |
| `compliance` | Writes an audit trail of every fill | CSV trade log |

Prices are held as fixed-point integers (`PriceParser`), so cash and P&L
accounting is free of floating-point drift.

## Strategies

Each file in [`backtests/`](backtests) is a self-contained, runnable strategy.

### Exponential momentum: `backtests/expo_momo.py`

Andreas Clenow's *Stocks on the Move*, with 0.2% risk per position (book: 0.1%),
a 100-day gap lookback (book: 90) and monthly re-sizing (book: twice monthly).

- **Ranking:** fit a linear regression to the log of the last 90 closes.
  Annualise the slope and multiply it by the fit's R², which rewards steady
  trends over erratic jumps. Hold the top quintile.
- **Regime filter:** open new positions only while the S&P 500 (SPY) is above its
  200-day moving average.
- **Stock filters:** skip or exit any stock that is below its 100-day moving
  average or has gapped more than 15% within the last 100 days.
- **Sizing:** one 20-day ATR move equals 0.2% of equity:
  `shares = equity × 0.002 / ATR`.
- **Schedule:** re-rank every Wednesday; re-size on the second Wednesday of the
  month, only if a position has drifted more than 10% from target.
- **Universe:** historical S&P 500 membership; a stock is tradable only while it
  was in the index (see [Data](#data)).

### Accelerating Dual Momentum: `backtests/momo_two_stocks.py`

A faster variant of Gary Antonacci's *Dual Momentum*, published as "Accelerating
Dual Momentum" on the Engineered Portfolio blog.

| | Antonacci's book (GEM) | This backtest |
|---|---|---|
| Momentum score | 12-month return | Average of 1, 3 and 6-month returns |
| Equity choice | US vs. international stocks | SPY vs. international small caps (VINEX) |
| Safe asset | Aggregate bonds | Long-term Treasuries (VUSTX) |

- **Rule:** hold the stronger of SPY and VINEX; if neither score is positive,
  move to the safe asset.
- **Safe asset:** long-term Treasury bonds (VUSTX). Optional filter
  (`cash_asset`): if bonds are falling too, hold T-bills (VFISX) instead.
- **Schedule:** 100% in one fund, re-assessed on the last trading day of each month.

### Other strategies

| Script | Idea |
|---|---|
| `all_weather.py` | *All Weather* allocation (30% SPY / 15% IEF / 40% TLT / 7.5% GLD / 7.5% DBC), rebalanced quarterly |
| `monthly_port_rebalance.py` | 60/40 SPY/AGG, rebalanced monthly |
| `moving_average_cross_backtest.py` | 50/100-day moving-average crossover |
| `buyhold.py`, `buyhold_ng*.py` | Buy-and-hold benchmarks |

## Getting started

The pinned environment targets **Python 3.7**, which is the version these backtests
were developed and verified on.

```bash
git clone https://github.com/joedenis/trending.git
cd trending
python3.7 -m venv venv && source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
pip install -e .

cp config.example.yml config.yml   # then point it at your data
```

Download prices (saved to `CSV_DATA_DIR`):

```bash
python scripts/download_yahoo_prices.py SPY VINEX VUSTX VFISX
```

Run a backtest:

```bash
python -m backtests.buyhold SPY      # quick sanity check on one ticker
python -m backtests.expo_momo        # the full S&P 500 momentum system
```

Each run prints the Sharpe ratio and maximum drawdown, then saves a tearsheet PNG
to `OUTPUT_DIR`.

### Writing a strategy

Subclass `AbstractStrategy` and push `SignalEvent`s onto the queue. Everything else
(sizing, risk, execution, accounting, reporting) is supplied by `TradingSession`:

```python
from trending.strategy.base import AbstractStrategy
from trending.event import EventType, SignalEvent


class BuyFirstBar(AbstractStrategy):
    def __init__(self, ticker, events_queue):
        self.ticker, self.events_queue, self.invested = ticker, events_queue, False

    def calculate_signals(self, event):
        if event.type == EventType.BAR and event.ticker == self.ticker and not self.invested:
            self.events_queue.put(SignalEvent(self.ticker, "BOT", suggested_quantity=100))
            self.invested = True
```

## Configuration

Machine-specific settings are kept out of the code. `trending.settings` merges, in
order of precedence:

1. environment variables such as `TRENDING_CSV_DATA_DIR`
2. `config.yml` at the repo root (git-ignored; template in
   [`config.example.yml`](config.example.yml)), or a file named by
   `$TRENDING_CONFIG`
3. defaults relative to the repo root

| Key | Purpose |
|---|---|
| `CSV_DATA_DIR` | Daily OHLCV CSVs, one `<TICKER>.csv` per instrument |
| `OUTPUT_DIR` | Tearsheets, trade logs and other output |
| `UNIVERSE_DIR` | Point-in-time S&P 500 price files |

## Data

**Coverage.** The S&P 500 momentum results use a point-in-time universe built
entirely from freely available data. It covers 92–100% of index members from 2013
to 2017, then 84% in 2018, rising to 99% by 2026. The missing names are mostly
companies acquired since 2018, whose prices Yahoo no longer serves, so the
momentum results carry some remaining survivorship bias.

**Why point-in-time.** Testing on today's S&P 500 members silently drops every
company that failed or left the index, which overstates returns. Here each stock
has its own file, holding prices only for the days it was in the index.

- **2013 – Feb 2018:** [`scripts/download_sp500_data.py`](scripts/download_sp500_data.py),
  membership from iShares IVV holdings, prices from Quandl WIKI (now discontinued).
- **Feb 2018 – today:** [`scripts/extend_sp500_universe.py`](scripts/extend_sp500_universe.py),
  membership from the month-end revision history of Wikipedia's *List of S&P 500
  companies*, prices from Yahoo.

Each new series is validated before it is joined to the 2018 file: its daily
returns must match over the overlap (this catches tickers reused by a different
company), renamed companies are recovered under their new ticker (FB→META), and
nothing is stitched across a gap in the data.

Market data is not committed as it is large. Price files use the Yahoo layout:
`Date,Open,High,Low,Close,Volume,Adj Close`.

## Testing

```bash
pytest
```

The suite covers fixed-point price handling and ATR position sizing (new positions,
the 10% rebalance band, exits). It checks the momentum score's maths against
known cases: a perfect exponential trend, a noisy trend and a falling market.
It also tests the moving-average and gap filters, every branch of the
dual-momentum asset choice, month-end detection, config precedence, and end-to-end
backtests through the full event loop, plus regression tests for each engine bug
found while preparing the results. CI runs the suite on every push.

## Known limitations

- **Same-bar execution.** Simulated orders fill at the close of the bar that
  generated the signal. That is optimistic: a live system can only trade at the
  next open. Moving fills to the next bar is the first item on the roadmap.
- **Pinned to Python 3.7 / pandas 0.25.** The code has not been ported to current
  pandas. The test suite is the safety net for that upgrade.
- **Long-only daily equities.** The momentum stack does not model shorting,
  borrow costs or intraday stops.
- **Incomplete free constituent data.** The point-in-time universe misses up to
  16% of index members in 2018 (mostly companies acquired since), falling to 1%
  by 2026. A survivorship-free vendor (e.g. Norgate Data) would close the gap.
  See [Data](#data).
- **Mutual-fund proxies.** Dual momentum is backtested on VINEX, VUSTX and VFISX
  for their long histories. Real implementations would use ETFs (SCZ, TLT, BIL),
  and many mutual funds restrict frequent trading.

## Acknowledgements

The event-driven core (events, portfolio accounting, price handlers, IB execution
model and tearsheet) began as a fork of an early version of
[QSTrader](https://github.com/mhallsmoore/qstrader) by QuantStart, used under the
MIT License. The strategies, the ATR risk-parity position sizer, the momentum risk
manager, the point-in-time data pipeline, exchange-calendar handling, the
configuration system and the test suite were built on top of it in this repository.

## License

[MIT](LICENSE)
