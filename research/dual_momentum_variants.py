"""
Compare Accelerating Dual Momentum variants against SPY and chart them.

    python -m research.dual_momentum_variants

Prints CAGR / Sharpe / max drawdown for the full period and the last 15 years,
then saves
docs/images/dual_momentum.png.
"""
import contextlib
import io
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from backtests import momo_two_stocks  # noqa: E402
from trending import settings  # noqa: E402

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHART_PATH = os.path.join(REPO_ROOT, "docs", "images", "dual_momentum.png")

VARIANTS = [
    # label, tickers, cash_asset
    ("Bonds as the safe asset", ["VUSTX", "SPY", "VINEX"], None),
    ("Bonds or T-bills (T-bills when bonds fall)", ["VUSTX", "SPY", "VINEX", "VFISX"], "VFISX"),
    ("Bonds or cash (0%) when bonds fall", ["VUSTX", "SPY", "VINEX"], "CASH"),
]

# Validated categorical palette (slots 1-3) and neutral inks.
COLOURS = ["#257de0", "#f47230", "#00b894"]
INK, INK_2, GRID = "#1f1f1f", "#666666", "#e7e7e7"


def summary(equity):
    years = (equity.index[-1] - equity.index[0]).days / 365.25
    returns = equity.pct_change().dropna()
    return {
        "CAGR": (equity.iloc[-1] / equity.iloc[0]) ** (1 / years) - 1,
        "Sharpe": np.sqrt(252) * returns.mean() / returns.std(),
        "Max DD": (equity / equity.cummax() - 1).min(),
    }


def run_variants(config):
    curves = {}
    for label, tickers, cash_asset in VARIANTS:
        with contextlib.redirect_stdout(io.StringIO()):
            results = momo_two_stocks.run(
                config, True, tickers, "VUSTX", None, cash_asset=cash_asset
            )
        curves[label] = results["equity"]
    start, end = curves[VARIANTS[0][0]].index[[0, -1]]
    spy = pd.read_csv(
        os.path.join(config.CSV_DATA_DIR, "SPY.csv"), index_col=0, parse_dates=True
    )["Adj Close"][start:end]
    curves["SPY buy & hold"] = spy / spy.iloc[0] * curves[VARIANTS[0][0]].iloc[0]
    return curves


def print_tables(curves):
    end = max(c.index[-1] for c in curves.values())
    windows = [
        ("Full period", None, None),
        ("Last 15 years (Dec 2011 - %s)" % end.strftime("%b %Y"), "2011-12-01", None),
    ]
    for title, start, stop in windows:
        rows = {name: summary(curve[start:stop]) for name, curve in curves.items()}
        table = pd.DataFrame(rows).T
        print("\n" + title)
        print(table.to_string(formatters={
            "CAGR": "{:.1%}".format, "Sharpe": "{:.2f}".format, "Max DD": "{:.1%}".format,
        }))


def plot(curves, path):
    shown = [VARIANTS[0][0], VARIANTS[1][0], "SPY buy & hold"]
    short = {
        VARIANTS[0][0]: "Bonds as safe asset",
        VARIANTS[1][0]: "Bonds or T-bills",
        "SPY buy & hold": "SPY",
    }
    fig, ax = plt.subplots(figsize=(10, 5.2), dpi=150)
    end = curves[shown[0]].index[-1]
    # Direct labels at the line ends, nudged apart in log space so they never overlap.
    min_gap = 0.06
    ends = sorted((np.log10(curves[n].iloc[-1]), n) for n in shown)
    label_y = {}
    for i, (y, name) in enumerate(ends):
        if i and y - label_y[ends[i - 1][1]] < min_gap:
            y = label_y[ends[i - 1][1]] + min_gap
        label_y[name] = y

    for name, colour in zip(shown, COLOURS):
        curve = curves[name]
        ax.plot(curve.index, curve.values, color=colour, lw=1.6, label=short[name],
                solid_capstyle="round")
        ax.annotate(
            "%s  %.0f\u00d7" % (short[name], curve.iloc[-1] / curve.iloc[0]),
            xy=(curve.index[-1], 10 ** label_y[name]), xytext=(6, 0),
            textcoords="offset points", va="center", fontsize=9, color=INK,
            annotation_clip=False,
        )

    ax.set_yscale("log")
    ticks = [5000, 10000, 20000, 50000, 100000, 200000]
    ax.set_yticks(ticks)
    ax.set_yticklabels(["%g\u00d7" % (t / 10000) for t in ticks])
    ax.minorticks_off()
    ax.set_ylabel("Growth multiple (log scale)", color=INK_2, fontsize=9)
    ax.grid(True, axis="y", color=GRID, lw=0.8)
    ax.grid(False, axis="x")
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=INK_2, labelsize=9, length=0)
    ax.set_xlim(curves[shown[0]].index[0], end + pd.Timedelta(days=5))
    ax.legend(loc="upper left", frameon=False, fontsize=9, labelcolor=INK)
    ax.set_title("Accelerating Dual Momentum vs SPY, %d-%d" % (
        curves[shown[0]].index[0].year, end.year), loc="left", fontsize=12, color=INK)

    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.tight_layout()
    fig.subplots_adjust(right=0.78)
    fig.savefig(path, facecolor="white")
    print("\nSaved %s" % path)


if __name__ == "__main__":
    curves = run_variants(settings.from_file())
    print_tables(curves)
    plot(curves, CHART_PATH)
