from types import SimpleNamespace

from trending.order.suggested import SuggestedOrder
from trending.position_sizer.risk_parity_atr import RiskParityATRPositionSizer
from trending.price_parser import PriceParser


def make_portfolio(equity, positions=None):
    return SimpleNamespace(
        equity=PriceParser.parse(float(equity)),
        cur_cash=PriceParser.parse(float(equity)),
        positions={t: SimpleNamespace(quantity=q) for t, q in (positions or {}).items()},
        price_handler=SimpleNamespace(tickers={"AAPL": {"adj_close": PriceParser.parse(100.0)}}),
    )


def atr_order(action, atr):
    # Strategies pass the ATR (in fixed-point price units) as the suggested quantity.
    return SuggestedOrder("AAPL", action, PriceParser.parse(float(atr)))


def test_new_position_risks_fixed_fraction_of_equity_per_atr():
    sizer = RiskParityATRPositionSizer({"AAPL": 0.002})
    order = sizer.size_order(make_portfolio(100000), atr_order("BOT", 2.0))
    # 0.2% of $100k = $200 of daily risk / $2 ATR = 100 shares
    assert order.action == "BOT"
    assert order.quantity == 100


def test_rebalance_ignored_within_ten_percent_band():
    sizer = RiskParityATRPositionSizer({"AAPL": 0.002})
    order = sizer.size_order(make_portfolio(100000, {"AAPL": 95}), atr_order("BOT", 2.0))
    assert order.quantity == 0


def test_rebalance_trims_oversized_position():
    sizer = RiskParityATRPositionSizer({"AAPL": 0.002})
    order = sizer.size_order(make_portfolio(100000, {"AAPL": 150}), atr_order("BOT", 2.0))
    assert order.action == "SLD"
    assert order.quantity == 50


def test_exit_liquidates_whole_position():
    sizer = RiskParityATRPositionSizer({"AAPL": 0.002})
    order = sizer.size_order(make_portfolio(100000, {"AAPL": 70}), SuggestedOrder("AAPL", "EXIT"))
    assert (order.action, order.quantity) == ("SLD", 70)


def test_exit_without_position_is_a_no_op():
    sizer = RiskParityATRPositionSizer({"AAPL": 0.002})
    order = sizer.size_order(make_portfolio(100000), SuggestedOrder("AAPL", "EXIT"))
    assert order.quantity == 0


def test_rebalance_sizer_uses_the_portfolio_price_mode():
    from trending.position_sizer.rebalance import LiquidateRebalancePositionSizer

    def portfolio(mode):
        return SimpleNamespace(
            adj=mode,
            equity=PriceParser.parse(100000.0),
            positions={},
            price_handler=SimpleNamespace(tickers={"AGG": {
                "close": PriceParser.parse(100.0),      # raw price
                "adj_close": PriceParser.parse(50.0),   # dividend-adjusted
            }}),
        )

    sizer = LiquidateRebalancePositionSizer({"AGG": 0.4})
    # $40k at the raw $100 close is 400 shares, not 800 (which would be 80% of equity).
    assert sizer.size_order(portfolio("Close"), SuggestedOrder("AGG", "BOT")).quantity == 400
    assert sizer.size_order(portfolio("adj_close"), SuggestedOrder("AGG", "BOT")).quantity == 800
