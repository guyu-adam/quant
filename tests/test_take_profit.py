import pandas as pd
from ib_insync import IB, Stock

from core.backtest import BacktestBroker
from core.data_feed import CachedFeed, YFinanceFeed
from core.engine import TradingEngine


def price_feed():
    # Alternating closes keep RSI near 50, below the take-profit ceiling.
    prices = pd.Series([109., 110.] * 40)
    bars = pd.DataFrame(dict(open=prices, high=prices + 1, low=prices - 1,
                             close=prices, volume=10000))
    feed = CachedFeed(YFinanceFeed())
    feed._cache["TEST:6mo:1d"] = (feed._time.time(), bars)
    return feed


def test_engine_executes_take_profit():
    engine = TradingEngine(price_feed())
    broker = engine.broker = BacktestBroker()
    broker.set_prices({"TEST": 100})
    broker.market_order("TEST", 10, "BUY")
    engine._position_owner["TEST"] = engine.strategy.name
    broker.set_prices({"TEST": 110})
    engine._process_symbol("TEST")
    assert broker._trade_log[-1]["action"] == "SELL"
    assert broker._trade_log[-1]["shares"] == 10
    assert not broker.positions()


def test_zero_cost_skips_take_profit():
    result = TradingEngine().strategy.evaluate(
        price_feed(), "TEST", positions={"TEST": {"avg_cost": 0}})
    assert result["signal"] == "hold"


def test_ibkr_position_cost():
    broker = TradingEngine().broker
    broker._ib = IB()
    broker._ib.wrapper.position("DU1", Stock("TEST"), 10, 100.25)
    assert broker.average_cost("TEST") == 100.25
