import os

import matplotlib
import numpy as np
import pandas as pd
import pytest

matplotlib.use("Agg")


def write_price_csv(folder, ticker, closes, start="2020-01-02"):
    """Write a Yahoo-style daily OHLCV CSV with the given closing prices."""
    dates = pd.bdate_range(start, periods=len(closes))
    closes = np.asarray(closes, dtype=float)
    df = pd.DataFrame(
        {
            "Open": closes,
            "High": closes * 1.01,
            "Low": closes * 0.99,
            "Close": closes,
            "Volume": 1000000,
            "Adj Close": closes,
        },
        index=pd.Index(dates, name="Date"),
    )
    df.to_csv(os.path.join(str(folder), "%s.csv" % ticker))
    return df


@pytest.fixture
def price_csv(tmp_path):
    def _make(ticker, closes, start="2020-01-02"):
        return write_price_csv(tmp_path, ticker, closes, start)
    return _make
