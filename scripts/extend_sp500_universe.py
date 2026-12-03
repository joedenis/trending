#!/usr/bin/env python3
"""
Extend the point-in-time S&P 500 universe beyond Feb 2018.

    python scripts/extend_sp500_universe.py --old-universe data --out data/sp500_pit

Membership comes from the Wikipedia "List of S&P 500 companies" article as it
stood at each month-end (its revision history is a free, dated record of the
index). A stock is treated as tradable during a month only if it was a member
at the end of the previous month, so no future information leaks in.

Prices come from Yahoo Finance. They are spliced onto the existing 2013-2018
universe files (built by download_sp500_data.py from Quandl WIKI data) and
rescaled at the join so adjusted prices are continuous. Every output file uses
the universe convention: dividend- and split-adjusted OHLC, with Adj Close equal
to Close, containing only the days the stock was in the index.

Yahoo has no history for most stocks that were acquired or went bankrupt, so
those are missing. The script prints and saves monthly coverage so the remaining
survivorship bias is measured rather than hidden.
"""
import argparse
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts.download_yahoo_prices import fetch_daily_bars  # noqa: E402

API = "https://en.wikipedia.org/w/api.php"
PAGE = "List of S&P 500 companies"
USER_AGENT = "trending-backtester/0.3 (historical index research)"
OLD_UNIVERSE_END = pd.Timestamp("2018-02-27")


def with_retries(call, attempts=6):
    """Retry ``call`` on HTTP 429/5xx, honouring Retry-After, with backoff."""
    for attempt in range(attempts):
        try:
            return call()
        except urllib.error.HTTPError as exc:
            if exc.code != 429 and exc.code < 500 or attempt == attempts - 1:
                raise
            wait = int(exc.headers.get("Retry-After") or 0) or 2 ** (attempt + 2)
            print("  HTTP %d, retrying in %ds" % (exc.code, wait))
            time.sleep(wait)


def _get(url, params=None):
    if params:
        url = url + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})

    def call():
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.read()
    return with_retries(call)


def revision_at(timestamp):
    """The id of the last revision saved at or before ``timestamp``."""
    data = json.loads(_get(API, {
        "action": "query", "prop": "revisions", "titles": PAGE, "rvlimit": 1,
        "rvstart": timestamp.strftime("%Y-%m-%dT23:59:59Z"), "rvdir": "older",
        "rvprop": "ids|timestamp", "format": "json",
    }))
    page = next(iter(data["query"]["pages"].values()))
    return page["revisions"][0]["revid"]


def members_at(month_end, cache_dir):
    """Ticker symbols listed in the article at ``month_end`` (cached)."""
    path = os.path.join(cache_dir, month_end.strftime("%Y-%m") + ".json")
    if os.path.exists(path):
        with open(path) as fd:
            return json.load(fd)
    revid = revision_at(month_end)
    html = _get("https://en.wikipedia.org/w/index.php", {"oldid": revid})
    table = pd.read_html(html.decode("utf-8"), match="(?i)symbol")[0]
    # Older revisions call the column "Ticker symbol".
    column = next(c for c in table.columns if "symbol" in str(c).lower())
    symbols = sorted(table[column].astype(str).str.strip().unique())
    with open(path, "w") as fd:
        json.dump(symbols, fd)
    time.sleep(3)  # be polite to Wikipedia
    return symbols


# Renamed or re-listed companies whose full history Yahoo now files under a
# different symbol. Only unambiguous one-to-one renames are listed; each mapped
# series must still pass validate() and cover the membership period.
RENAMES = {
    "FB": "META", "PCLN": "BKNG", "ANTM": "ELV", "ABC": "COR", "CBG": "CBRE",
    "CTL": "LUMN", "HCN": "WELL", "HCP": "DOC", "PEAK": "DOC", "KORS": "CPRI",
    "JEC": "J", "WLTW": "WTW", "DISCA": "WBD", "LB": "BBWI", "LUK": "JEF",
    "PKI": "RVTY", "RE": "EG", "DPS": "KDP", "SYMC": "GEN", "NLOK": "GEN",
    "FBHS": "FBIN", "MYL": "VTRS", "BLL": "BALL", "UTX": "RTX", "FLT": "CPAY",
    "DWDP": "DD", "HFC": "DINO", "WYN": "TNL", "HRS": "LHX",
}


NO_OVERLAP = "no overlap with the 2018 file to join on"


def validate(bars, days, old=None):
    """
    Reasons to reject a price series, or an empty list if it looks sound.

    Guards against reused tickers: Yahoo sometimes serves a different (or
    corrupt) security under a symbol that used to belong to an index member.
    """
    problems = []
    during = bars[bars.index.isin(days)]
    if len(during) < 0.9 * len(days):
        problems.append("covers %d of %d membership days" % (len(during), len(days)))
    if len(during) and during["Volume"].median() == 0:
        problems.append("zero volume")
    if len(during) and during["Close"].max() > 100000:
        problems.append("implausible price level")
    if old is not None and len(old):
        # The two files are adjusted to different dates (later splits and
        # dividends change the price scale), so compare daily *returns* over
        # the dates both cover: the same company gives near-identical returns.
        if old.index[-1] not in bars.index:
            problems.append(NO_OVERLAP)
        else:
            common = old.index.intersection(bars.index)
            if len(common) >= 15:
                ours = old.loc[common, "Close"].pct_change().dropna()
                theirs = bars.loc[common, "Close"].pct_change().dropna()
                corr = ours.corr(theirs)
                if not corr >= 0.9:
                    problems.append("returns do not match the 2018 file (corr %.2f)" % corr)
    return problems


def file_name(symbol):
    """Universe file name, matching the old universe (BRK.B -> BRK_B)."""
    return symbol.replace(".", "_").replace("-", "_")


def yahoo_symbol(symbol):
    return symbol.replace(".", "-")


def membership_days(snapshots, trading_days):
    """
    Map each ticker to the trading days it may be traded: every day of month M
    for which it was a member at the end of month M-1.
    """
    months = sorted(snapshots)
    days = {}
    for previous, current in zip(months, months[1:]):
        in_month = trading_days[(trading_days.year == current.year) &
                                (trading_days.month == current.month)]
        for symbol in snapshots[previous]:
            days.setdefault(symbol, []).extend(in_month)
    return {s: pd.DatetimeIndex(sorted(d)) for s, d in days.items()}


def adjusted_bars(bars):
    """Yahoo OHLC scaled to dividend- and split-adjusted terms; Adj Close = Close."""
    factor = bars["Adj Close"] / bars["Close"]
    out = pd.DataFrame({
        "Open": bars["Open"] * factor,
        "High": bars["High"] * factor,
        "Low": bars["Low"] * factor,
        "Close": bars["Adj Close"],
        "Volume": bars["Volume"] / factor,
    }, index=bars.index)
    out["Adj Close"] = out["Close"]
    return out


def splice(old, new):
    """
    Append ``new`` after the end of ``old``, rescaled so the two adjusted series
    agree on ``old``'s final date (both are adjusted, but to different dates).
    """
    if old is None or old.empty:
        return new
    anchor = old.index[-1]
    if anchor in new.index:
        scale = old.loc[anchor, "Close"] / new.loc[anchor, "Close"]
        for column in ("Open", "High", "Low", "Close", "Adj Close"):
            new[column] = new[column] * scale
        new["Volume"] = new["Volume"] / scale
    return pd.concat([old, new[new.index > anchor]])


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--old-universe", required=True,
                        help="folder of 2013-2018 point-in-time files")
    parser.add_argument("--out", required=True, help="folder for the extended universe")
    parser.add_argument("--start", default="2018-01-31",
                        help="first month-end snapshot (the month before the extension)")
    args = parser.parse_args()

    os.makedirs(args.out, exist_ok=True)
    cache = os.path.join(args.out, "_cache")
    os.makedirs(cache, exist_ok=True)

    # 1. Month-end membership snapshots
    today = pd.Timestamp.now().normalize()
    month_ends = pd.date_range(args.start, today, freq="M")
    snapshots = {}
    for month_end in month_ends:
        snapshots[month_end] = members_at(month_end, cache)
        print("%s  %d members" % (month_end.date(), len(snapshots[month_end])))
    # The current, unfinished month uses the latest snapshot.
    snapshots[today + pd.offsets.MonthEnd(0)] = []

    # 2. Trading calendar from SPY, and the days each symbol may be traded
    spy = with_retries(lambda: fetch_daily_bars("SPY", "2018-01-01"))
    trading_days = spy.index[spy.index > OLD_UNIVERSE_END]
    allowed = membership_days(snapshots, trading_days)

    # 3. Start from a clean copy of the old universe, then extend or add each symbol
    for name in os.listdir(args.out):
        if name.endswith(".csv") and not name.startswith("_"):
            os.remove(os.path.join(args.out, name))
    for name in os.listdir(args.old_universe):
        if name.endswith(".csv") and name != "tickers.csv":
            shutil.copy(os.path.join(args.old_universe, name), os.path.join(args.out, name))

    missing, renamed, written = {}, {}, 0
    for i, (symbol, days) in enumerate(sorted(allowed.items())):
        path = os.path.join(args.out, file_name(symbol) + ".csv")
        old = pd.read_csv(path, index_col=0, parse_dates=True) if os.path.exists(path) else None
        bars, reasons = None, []
        for candidate in [yahoo_symbol(symbol)] + ([RENAMES[symbol]] if symbol in RENAMES else []):
            try:
                attempt = adjusted_bars(with_retries(
                    lambda: fetch_daily_bars(candidate, "2018-01-01")))
            except Exception as exc:  # delisted: no Yahoo history
                reasons.append("%s: %s" % (candidate, str(exc)[:60]))
                continue
            problems = validate(attempt, days, old)
            if problems == [NO_OVERLAP]:
                # The 2013-2018 file stops before the join (stale file, or the
                # ticker now belongs to another company). Never splice across a
                # gap: store the new prices as a separate series instead.
                path = os.path.join(args.out, "%s_%d.csv" % (file_name(symbol), days[0].year))
                old = None
                problems = validate(attempt, days)
            if problems:
                reasons.append("%s: %s" % (candidate, "; ".join(problems)))
                continue
            bars = attempt
            if candidate != yahoo_symbol(symbol):
                renamed[symbol] = candidate
            break
        if bars is None:
            missing[symbol] = " | ".join(reasons)
            continue
        new = bars[bars.index.isin(days)]
        if old is not None:
            # keep the seam: include the anchor date so the scale can be matched
            new = splice(old, pd.concat([bars.loc[[old.index[-1]]], new])
                         if old.index[-1] in bars.index else new)
        new.index.name = "Date"
        new.to_csv(path)
        written += 1
        if i % 50 == 0:
            print("prices: %d/%d" % (i, len(allowed)))
        time.sleep(0.3)

    # 4. Coverage report: share of members with prices, month by month
    have = {s for s in allowed if s not in missing}
    rows = []
    for month_end in month_ends:
        members = set(snapshots[month_end])
        rows.append({"month_end": month_end.date(), "members": len(members),
                     "with_prices": len(members & have)})
    coverage = pd.DataFrame(rows)
    coverage["coverage_pct"] = (100.0 * coverage["with_prices"] / coverage["members"]).round(1)
    coverage.to_csv(os.path.join(args.out, "_coverage.csv"), index=False)
    with open(os.path.join(args.out, "_missing.json"), "w") as fd:
        json.dump(missing, fd, indent=1, sort_keys=True)

    with open(os.path.join(args.out, "_renamed.json"), "w") as fd:
        json.dump(renamed, fd, indent=1, sort_keys=True)
    print("\nwrote %d files (%d via renamed symbols); %d symbols without usable prices"
          % (written, len(renamed), len(missing)))
    print("coverage: min %.1f%%, mean %.1f%%, latest %.1f%%" % (
        coverage["coverage_pct"].min(), coverage["coverage_pct"].mean(),
        coverage["coverage_pct"].iloc[-1]))


if __name__ == "__main__":
    main()
