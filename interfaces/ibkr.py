"""
IBKR — Interactive Brokers 适配器。

Usage:
    from interfaces.ibkr import IBKRBroker
    broker = IBKRBroker()
    broker.connect()
    broker.market_order("AAPL", 100, "BUY")
"""

import logging
import math
from core.broker_interface import BrokerInterface
from config.settings import IBKR_HOST, IBKR_PORT, IBKR_CLIENT

log = logging.getLogger(__name__)


class IBKRBroker(BrokerInterface):
    """ib_insync wrapper for Interactive Brokers."""

    def __init__(self, host=IBKR_HOST, port=IBKR_PORT, client_id=IBKR_CLIENT):
        self.host = host
        self.port = port
        self.client_id = client_id
        self._ib = None
        self._connected = False

    def connect(self):
        try:
            from ib_insync import IB
            self._ib = IB()
            self._ib.connect(self.host, self.port, clientId=self.client_id)
            self._connected = True
            log.info(f"IBKR connected {self.host}:{self.port}")
        except Exception as e:
            log.error(f"IBKR connect failed: {e}")
            raise

    def disconnect(self):
        if self._ib and self._connected:
            self._ib.disconnect()
            self._connected = False
            log.info("IBKR disconnected")

    def account(self):
        return self._ib.managedAccounts()[0] if self._ib else ""

    def net_liquidation(self) -> float:
        try:
            acct = self._ib.accountSummary()
            for a in acct:
                if a.tag == "NetLiquidation":
                    return float(a.value)
        except Exception:
            pass
        return 0.0

    def daily_pnl(self) -> float:
        """Signed account P&L in base currency, including open positions."""
        if not self._ib:
            return 0.0
        account = self.account()
        if not account:
            return 0.0
        summary = self._ib.accountSummary(account)
        currency = next((a.currency for a in summary if a.tag == "NetLiquidation"), None)
        # BASE already consolidates currency rows. Prefer account updates
        # over duplicate ledger summary entries for the same tag/currency.
        amounts = {}
        for a in summary + self._ib.accountValues(account):
            if a.modelCode or a.tag not in ("RealizedPnL", "UnrealizedPnL"):
                continue
            try:
                value = float(a.value)
            except (TypeError, ValueError):
                continue
            if math.isfinite(value):
                amounts[a.tag, a.currency] = value
        return sum(amounts.get((tag, "BASE"), amounts.get((tag, currency), 0.0))
                   for tag in ("RealizedPnL", "UnrealizedPnL"))

    def positions(self) -> dict:
        try:
            return {p.contract.symbol: p.position for p in self._ib.positions()}
        except Exception:
            return {}

    def average_cost(self, symbol: str) -> float:
        # Match positions() when more than one position has the same symbol.
        costs = {p.contract.symbol: p.avgCost for p in self._ib.positions()}
        return costs.get(symbol) or 0.0

    def last_price(self, symbol: str) -> float:
        try:
            from ib_insync import Stock
            contract = Stock(symbol, "SMART", "USD")
            self._ib.qualifyContracts(contract)
            ticker = self._ib.reqMktData(contract)
            self._ib.sleep(1)
            return float(ticker.last or 0)
        except Exception:
            return 0.0

    def get_bars(self, symbol: str, duration: str = "3 D",
                 bar_size: str = "5 mins"):
        """Fetch historical bars from IBKR."""
        try:
            from ib_insync import Stock
            contract = Stock(symbol, "SMART", "USD")
            self._ib.qualifyContracts(contract)
            bars = self._ib.reqHistoricalData(
                contract, endDateTime="", durationStr=duration,
                barSizeSetting=bar_size, whatToShow="TRADES",
                useRTH=True, formatDate=1,
            )
            import pandas as pd
            df = pd.DataFrame(bars)
            if df.empty or "close" not in df.columns:
                return None
            df = df.rename(columns={
                "open": "open", "high": "high", "low": "low",
                "close": "close", "volume": "volume",
            })
            return df[["open", "high", "low", "close", "volume"]]
        except Exception as e:
            log.error(f"IBKR get_bars failed: {e}")
            return None

    def market_order(self, symbol: str, shares: int, action: str):
        try:
            from ib_insync import Stock, MarketOrder
            contract = Stock(symbol, "SMART", "USD")
            self._ib.qualifyContracts(contract)
            order = MarketOrder(action.upper(), abs(shares))
            trade = self._ib.placeOrder(contract, order)
            log.info(f"IBKR {action} {shares} {symbol}")
            return trade
        except Exception as e:
            log.error(f"IBKR order failed: {e}")
            raise
