"""
A compact strategy-vs-benchmark chart for reports and the README.

The full tearsheet (``tearsheet.py``) is a dense diagnostic page. This chart
answers the three questions a reader actually asks, in three aligned panels:

1. How much did it make?        growth of the starting capital, log scale
2. How painful was it?          drawdown from the previous peak
3. How consistent was it?       calendar-year returns, labelled

The headline numbers (CAGR, Sharpe, max drawdown) sit in the subtitle so the
picture is readable without the table beside it.
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker as mticker  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

# Validated categorical palette (slots 1-2) and neutral inks.
STRATEGY_COLOUR, BENCHMARK_COLOUR = "#257de0", "#f47230"
INK, INK_2, GRID = "#1f1f1f", "#666666", "#e7e7e7"


def summary_stats(equity, periods=252):
    """CAGR, annualised Sharpe (zero risk-free rate), volatility and max drawdown."""
    equity = equity.dropna()
    returns = equity.pct_change().dropna()
    years = (equity.index[-1] - equity.index[0]).days / 365.25
    return {
        "cagr": (equity.iloc[-1] / equity.iloc[0]) ** (1 / years) - 1,
        "sharpe": returns.mean() / returns.std() * np.sqrt(periods),
        "vol": returns.std() * np.sqrt(periods),
        "max_dd": (equity / equity.cummax() - 1).min(),
    }


def yearly_returns(equity, min_days=60):
    """
    Calendar-year returns, each measured from the previous year's close. A
    first year shorter than ``min_days`` is not reported (a two-week stub is
    noise) but still supplies the base for the next year. The last year may be
    partial (year to date).
    """
    year_end = equity.groupby(equity.index.year).last()
    start = pd.Series([equity.iloc[0]], index=[year_end.index[0]])
    previous = pd.concat([start, year_end.iloc[:-1]])
    previous.index = year_end.index
    returns = year_end / previous - 1
    if (equity.index[0].replace(month=12, day=31) - equity.index[0]).days < min_days:
        returns = returns.iloc[1:]
    return returns


def yearly_table(curves):
    """Markdown table of calendar-year returns, one column per named curve."""
    table = pd.DataFrame({name: yearly_returns(c) for name, c in curves.items()})
    lines = ["| Year | " + " | ".join(table.columns) + " |",
             "|---" * (len(table.columns) + 1) + "|"]
    for year, row in table.iterrows():
        cells = ["%+.1f%%" % (v * 100) if pd.notna(v) else "" for v in row]
        lines.append("| %d | %s |" % (year, " | ".join(c.replace("-", "−") for c in cells)))
    return "\n".join(lines)


def _num(value, decimals):
    """Format with a true minus sign, and never show "-0"."""
    text = "%.*f" % (decimals, value)
    if float(text) == 0:
        text = text.lstrip("-")
    return text.replace("-", "\u2212")


def _style(ax):
    ax.grid(True, axis="y", color=GRID, lw=0.8)
    ax.grid(False, axis="x")
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=INK_2, labelsize=9, length=0)


def plot_summary(strategy, benchmark, path, title, strategy_label="Strategy",
                 benchmark_label="Benchmark"):
    """
    Save the three-panel summary chart to ``path``.

    ``strategy`` and ``benchmark`` are equity (or price) series; both are shown
    as growth multiples of their starting value. Use adjusted prices for the
    benchmark so that dividends are included.
    """
    strategy = strategy.dropna()
    benchmark = benchmark.reindex(strategy.index).ffill().dropna()
    # Both curves as growth multiples of the starting value (1 = start).
    strategy = strategy / strategy.iloc[0]
    benchmark = benchmark / benchmark.iloc[0]
    series = [(strategy_label, strategy, STRATEGY_COLOUR, 1.5),
              (benchmark_label, benchmark, BENCHMARK_COLOUR, 1.2)]
    s, b = summary_stats(strategy), summary_stats(benchmark)

    fig, (ax_eq, ax_dd, ax_yr) = plt.subplots(
        3, 1, figsize=(10, 9), dpi=150,
        gridspec_kw={"height_ratios": [3, 1.3, 1.8], "hspace": 0.45})

    # 1. Growth of capital, with direct labels de-collided in log space.
    ends = sorted((np.log10(c.iloc[-1]), name) for name, c, _, _ in series)
    label_y = {}
    for i, (y, name) in enumerate(ends):
        if i and y - label_y[ends[i - 1][1]] < 0.05:
            y = label_y[ends[i - 1][1]] + 0.05
        label_y[name] = y
    for name, curve, colour, lw in series:
        ax_eq.plot(curve.index, curve.values, color=colour, lw=lw, label=name,
                   solid_capstyle="round")
        ax_eq.annotate("%s  %.1f\u00d7" % (name, curve.iloc[-1]),
                       xy=(curve.index[-1], 10 ** label_y[name]), xytext=(6, 0),
                       textcoords="offset points", va="center", fontsize=9, color=INK,
                       annotation_clip=False)
    ax_eq.set_yscale("log")
    ax_eq.yaxis.set_major_locator(mticker.LogLocator(base=10, subs=(1, 2, 5)))
    ax_eq.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: "%g\u00d7" % v))
    ax_eq.yaxis.set_minor_locator(mticker.NullLocator())
    ax_eq.set_ylabel("Growth multiple (log scale)", color=INK_2, fontsize=9)
    ax_eq.legend(loc="upper left", frameon=False, fontsize=9, labelcolor=INK)
    _style(ax_eq)

    # 2. Drawdown lines; only each series' worst point is labelled.
    worst_dd = 0
    for name, curve, colour, lw in series:
        dd = (curve / curve.cummax() - 1) * 100
        ax_dd.plot(dd.index, dd.values, color=colour, lw=1.1)
        worst_dd = min(worst_dd, dd.min())
        ax_dd.annotate("%s worst %s%%" % (name, _num(dd.min(), 1)), xy=(dd.idxmin(), dd.min()),
                       xytext=(6, 0), textcoords="offset points", fontsize=8, color=INK,
                       va="center", bbox=dict(fc="white", ec="none", pad=0.5, alpha=0.85))
    ax_dd.set_ylabel("Drawdown", color=INK_2, fontsize=9)
    ax_dd.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: "%s%%" % _num(v, 0)))
    ax_dd.set_ylim(worst_dd * 1.2, 0)
    _style(ax_dd)
    for ax in (ax_eq, ax_dd):
        ax.set_xlim(strategy.index[0], strategy.index[-1])

    # 3. Calendar-year returns, grouped bars with a 2px gap and value labels.
    years = pd.DataFrame({name: yearly_returns(c) * 100 for name, c, _, _ in series})
    x = np.arange(len(years))
    width = 0.4
    for i, (name, _, colour, _) in enumerate(series):
        offset = (i - 0.5) * width
        bars = ax_yr.bar(x + offset, years[name], width, color=colour,
                         edgecolor="white", linewidth=1)
        for bar, value in zip(bars, years[name]):
            ax_yr.annotate(_num(value, 0), xy=(bar.get_x() + bar.get_width() / 2, value),
                           xytext=(0, 2 if value >= 0 else -2), textcoords="offset points",
                           ha="center", va="bottom" if value >= 0 else "top",
                           fontsize=6.5, color=INK_2)
    ax_yr.axhline(0, color=INK_2, lw=0.8)
    ax_yr.set_xticks(x)
    labels = [str(y) for y in years.index]
    if strategy.index[-1] < pd.Timestamp(year=years.index[-1], month=12, day=20):
        labels[-1] += "\nto date"
    first = strategy.index[0]
    if first.year == years.index[0] and first > pd.Timestamp(year=first.year, month=1, day=10):
        labels[0] += "\nfrom %s" % first.strftime("%b")
    ax_yr.set_xticklabels(labels)
    ax_yr.set_xlim(-0.6, len(years) - 0.4)
    ax_yr.set_ylabel("Calendar-year return", color=INK_2, fontsize=9)
    ax_yr.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: "%s%%" % _num(v, 0)))
    ax_yr.margins(y=0.15)
    _style(ax_yr)

    fig.suptitle(title, x=0.125, ha="left", fontsize=13, color=INK, y=0.965)
    fig.text(0.125, 0.925,
             "%s vs %s:   CAGR %s%% vs %s%%   ·   Sharpe %.2f vs %.2f   ·   "
             "Max drawdown %s%% vs %s%%"
             % (strategy_label, benchmark_label, _num(s["cagr"] * 100, 1), _num(b["cagr"] * 100, 1),
                s["sharpe"], b["sharpe"], _num(s["max_dd"] * 100, 1), _num(b["max_dd"] * 100, 1)),
             fontsize=9.5, color=INK_2)
    fig.subplots_adjust(top=0.89, right=0.80, left=0.125, bottom=0.05)
    fig.savefig(path, facecolor="white")
    plt.close(fig)
    return path
