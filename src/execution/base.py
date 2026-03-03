"""BaseTrader 抽象类"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class Order:
    """订单"""
    symbol: str
    action: str          # BUY | SELL
    quantity: int
    price: Optional[float] = None  # None 表示市价
    order_type: str = "market"     # market | limit
    signal_id: Optional[str] = None
    run_id: Optional[str] = None
    note: Optional[str] = None


@dataclass
class OrderResult:
    """订单结果"""
    success: bool
    order_id: Optional[str] = None
    symbol: str = ""
    action: str = ""
    quantity: int = 0
    filled_quantity: int = 0
    price: float = 0.0
    amount: float = 0.0
    commission: float = 0.0
    stamp_tax: float = 0.0
    total_cost: float = 0.0
    error_message: Optional[str] = None
    timestamp: datetime = field(default_factory=datetime.now)


@dataclass
class Portfolio:
    """投资组合"""
    cash: float
    initial_capital: float
    positions: dict[str, "PositionInfo"] = field(default_factory=dict)

    @property
    def market_value(self) -> float:
        return sum(p.market_value for p in self.positions.values())

    @property
    def total_assets(self) -> float:
        return self.cash + self.market_value

    @property
    def total_pnl(self) -> float:
        return self.total_assets - self.initial_capital

    @property
    def total_pnl_pct(self) -> float:
        return self.total_pnl / self.initial_capital if self.initial_capital > 0 else 0.0


@dataclass
class PositionInfo:
    """持仓信息"""
    symbol: str
    name: str = ""
    quantity: int = 0
    available_quantity: int = 0   # T+1 可卖出数量
    avg_cost: float = 0.0
    current_price: float = 0.0

    @property
    def market_value(self) -> float:
        return self.current_price * self.quantity

    @property
    def unrealized_pnl(self) -> float:
        return (self.current_price - self.avg_cost) * self.quantity

    @property
    def unrealized_pnl_pct(self) -> float:
        return (self.current_price - self.avg_cost) / self.avg_cost if self.avg_cost > 0 else 0.0

    @property
    def position_pct(self) -> float:
        """仓位比例（相对市值，外部需传入 total_assets）"""
        return 0.0


class BaseTrader(ABC):
    """交易者基类"""

    @abstractmethod
    def get_portfolio(self) -> Portfolio:
        """获取当前投资组合"""
        ...

    @abstractmethod
    def place_order(self, order: Order) -> OrderResult:
        """下单"""
        ...

    @abstractmethod
    def cancel_order(self, order_id: str) -> bool:
        """撤单"""
        ...

    @abstractmethod
    def get_current_price(self, symbol: str) -> Optional[float]:
        """获取当前价格"""
        ...

    def buy(
        self,
        symbol: str,
        quantity: int,
        price: Optional[float] = None,
        **kwargs,
    ) -> OrderResult:
        """买入"""
        order = Order(symbol=symbol, action="BUY", quantity=quantity, price=price, **kwargs)
        return self.place_order(order)

    def sell(
        self,
        symbol: str,
        quantity: int,
        price: Optional[float] = None,
        **kwargs,
    ) -> OrderResult:
        """卖出"""
        order = Order(symbol=symbol, action="SELL", quantity=quantity, price=price, **kwargs)
        return self.place_order(order)
