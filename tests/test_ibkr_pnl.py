import pytest
from ib_insync import IB

from core.risk import RiskManager
from interfaces.ibkr import IBKRBroker


@pytest.mark.parametrize("realized,unrealized,total,approved", [
    (0, -2100, -2100, False),
    (-1200, -900, -2100, False),
    (500, -2100, -1600, True),
])
def test_daily_limit(realized, unrealized, total, approved):
    broker = IBKRBroker()
    broker._ib = IB()
    events = broker._ib.wrapper
    events.managedAccounts("DU1")
    events.accountSummary(1, "DU1", "NetLiquidation", "100000", "USD")
    for tag, value in [("RealizedPnL", realized), ("UnrealizedPnL", unrealized)]:
        events.updateAccountValue(tag, str(value), "BASE", "DU1")
        if tag == "RealizedPnL":
            events.accountSummary(1, "DU1", tag, str(value), "BASE")
    events.updateAccountValue("UnrealizedPnL", "-5000", "EUR", "DU1")
    events.updateAccountValue("UnrealizedPnL", "-5000", "BASE", "DU2")
    assert RiskManager(broker).approve("TEST", 1, 100) is approved
    assert broker.daily_pnl() == total
