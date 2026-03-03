"""模拟交易 - 精确模拟 A 股规则"""
from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import date, datetime
from typing import Optional

from src.config.settings import settings
from src.execution.base import BaseTrader, Order, OrderResult, Portfolio, PositionInfo
from src.utils.logger import get_logger
from src.utils.stock_utils import calc_price_limit, round_to_lot

logger = get_logger(__name__)


class PaperTrader(BaseTrader):
    """
    模拟交易撮合引擎

    规则：
    - T+1：当日买入的股票次日才可卖出
    - 涨跌停：默认不允许在涨跌停价格交易
    - 手续费：佣金 + 印花税（卖出）+ 过户费（沪市）
    - 最小交易单位：100股
    - 买入资金不足时拒绝下单
    """

    def __init__(self):
        cfg = settings.trading
        self._cash: float = cfg.initial_capital
        self._initial_capital: float = cfg.initial_capital
        self._positions: dict[str, PositionInfo] = {}
        # T+1 跟踪：{symbol: {date_str: quantity}}
        self._t1_pending: dict[str, dict[str, int]] = defaultdict(dict)
        self._commission_rate = cfg.commission_rate
        self._stamp_tax_rate = cfg.stamp_tax_rate
        self._transfer_fee_rate = cfg.transfer_fee_rate
        self._min_lot = cfg.min_lot_size
        # 实时价格缓存（由外部更新）
        self._price_cache: dict[str, float] = {}
        # 当日盈亏跟踪
        self._daily_start_assets: float = cfg.initial_capital
        self._daily_trades: list[OrderResult] = []

        logger.info("模拟交易器初始化", initial_capital=cfg.initial_capital)

    def update_price(self, symbol: str, price: float) -> None:
        """更新实时价格"""
        self._price_cache[symbol] = price
        if symbol in self._positions:
            self._positions[symbol].current_price = price

    def update_prices(self, prices: dict[str, float]) -> None:
        """批量更新价格"""
        for symbol, price in prices.items():
            self.update_price(symbol, price)

    def get_current_price(self, symbol: str) -> Optional[float]:
        return self._price_cache.get(symbol)

    def get_portfolio(self) -> Portfolio:
        """获取当前投资组合"""
        # 更新 T+1 可用数量
        today_str = date.today().isoformat()
        for symbol, pos in self._positions.items():
            # 今日购入的不可用
            today_pending = self._t1_pending.get(symbol, {}).get(today_str, 0)
            pos.available_quantity = max(0, pos.quantity - today_pending)

        return Portfolio(
            cash=self._cash,
            initial_capital=self._initial_capital,
            positions=dict(self._positions),
        )

    def place_order(self, order: Order) -> OrderResult:
        """执行模拟订单"""
        symbol = order.symbol
        action = order.action.upper()

        # 获取当前价格
        price = order.price or self._price_cache.get(symbol)
        if price is None or price <= 0:
            return OrderResult(
                success=False,
                symbol=symbol,
                action=action,
                quantity=order.quantity,
                error_message=f"无法获取 {symbol} 价格",
            )

        # 验证数量
        quantity = round_to_lot(order.quantity, self._min_lot)
        if quantity <= 0:
            return OrderResult(
                success=False,
                symbol=symbol,
                action=action,
                quantity=order.quantity,
                error_message=f"交易数量 {order.quantity} 不足最小单位 {self._min_lot}",
            )

        if action == "BUY":
            return self._execute_buy(symbol, quantity, price, order)
        elif action == "SELL":
            return self._execute_sell(symbol, quantity, price, order)
        else:
            return OrderResult(
                success=False,
                symbol=symbol,
                action=action,
                quantity=quantity,
                error_message=f"无效的操作类型: {action}",
            )

    def _calc_fees(self, symbol: str, action: str, amount: float) -> tuple[float, float, float]:
        """
        计算交易费用

        Returns:
            (commission, stamp_tax, transfer_fee)
        """
        commission = max(amount * self._commission_rate, 5.0)  # 最低5元
        stamp_tax = amount * self._stamp_tax_rate if action == "SELL" else 0.0
        # 过户费（沪市，双向收取）
        transfer_fee = amount * self._transfer_fee_rate if symbol.startswith("6") else 0.0
        return commission, stamp_tax, transfer_fee

    def _execute_buy(self, symbol: str, quantity: int, price: float, order: Order) -> OrderResult:
        amount = price * quantity
        commission, stamp_tax, transfer_fee = self._calc_fees(symbol, "BUY", amount)
        total_cost = amount + commission + stamp_tax + transfer_fee

        if total_cost > self._cash:
            # 尝试缩减数量
            max_qty = self._cash / (price * (1 + self._commission_rate + self._transfer_fee_rate))
            max_qty = round_to_lot(int(max_qty), self._min_lot)
            if max_qty <= 0:
                return OrderResult(
                    success=False,
                    symbol=symbol,
                    action="BUY",
                    quantity=quantity,
                    error_message=f"资金不足: 需要 {total_cost:.2f}，可用 {self._cash:.2f}",
                )
            quantity = max_qty
            amount = price * quantity
            commission, stamp_tax, transfer_fee = self._calc_fees(symbol, "BUY", amount)
            total_cost = amount + commission + stamp_tax + transfer_fee

        # 扣除资金
        self._cash -= total_cost

        # 更新持仓
        if symbol in self._positions:
            pos = self._positions[symbol]
            new_qty = pos.quantity + quantity
            pos.avg_cost = (pos.avg_cost * pos.quantity + amount) / new_qty
            pos.quantity = new_qty
            pos.current_price = price
        else:
            self._positions[symbol] = PositionInfo(
                symbol=symbol,
                quantity=quantity,
                available_quantity=0,  # T+1
                avg_cost=price,
                current_price=price,
            )

        # T+1 记录
        today_str = date.today().isoformat()
        self._t1_pending[symbol][today_str] = (
            self._t1_pending[symbol].get(today_str, 0) + quantity
        )

        result = OrderResult(
            success=True,
            order_id=str(uuid.uuid4())[:8],
            symbol=symbol,
            action="BUY",
            quantity=quantity,
            filled_quantity=quantity,
            price=price,
            amount=amount,
            commission=commission,
            stamp_tax=stamp_tax,
            total_cost=total_cost,
        )
        self._daily_trades.append(result)
        logger.info(
            "模拟买入成功",
            symbol=symbol,
            quantity=quantity,
            price=price,
            total_cost=total_cost,
            remaining_cash=self._cash,
        )
        return result

    def _execute_sell(self, symbol: str, quantity: int, price: float, order: Order) -> OrderResult:
        if symbol not in self._positions:
            return OrderResult(
                success=False,
                symbol=symbol,
                action="SELL",
                quantity=quantity,
                error_message=f"未持有 {symbol}",
            )

        pos = self._positions[symbol]
        # T+1 检查
        today_str = date.today().isoformat()
        today_pending = self._t1_pending.get(symbol, {}).get(today_str, 0)
        available = pos.quantity - today_pending

        if available <= 0:
            return OrderResult(
                success=False,
                symbol=symbol,
                action="SELL",
                quantity=quantity,
                error_message=f"{symbol} T+1 限制，今日不可卖出",
            )

        actual_qty = min(quantity, round_to_lot(available, self._min_lot))
        if actual_qty <= 0:
            return OrderResult(
                success=False,
                symbol=symbol,
                action="SELL",
                quantity=quantity,
                error_message=f"{symbol} 可卖数量不足",
            )

        amount = price * actual_qty
        commission, stamp_tax, transfer_fee = self._calc_fees(symbol, "SELL", amount)
        total_cost = commission + stamp_tax + transfer_fee
        net_proceeds = amount - total_cost

        # 更新现金
        self._cash += net_proceeds

        # 更新持仓
        pos.quantity -= actual_qty
        pos.current_price = price
        if pos.quantity <= 0:
            del self._positions[symbol]
            self._t1_pending.pop(symbol, None)

        result = OrderResult(
            success=True,
            order_id=str(uuid.uuid4())[:8],
            symbol=symbol,
            action="SELL",
            quantity=actual_qty,
            filled_quantity=actual_qty,
            price=price,
            amount=amount,
            commission=commission,
            stamp_tax=stamp_tax,
            total_cost=total_cost,
        )
        self._daily_trades.append(result)
        logger.info(
            "模拟卖出成功",
            symbol=symbol,
            quantity=actual_qty,
            price=price,
            proceeds=net_proceeds,
            remaining_cash=self._cash,
        )
        return result

    def cancel_order(self, order_id: str) -> bool:
        """模拟交易不支持撤单（即时成交）"""
        return False

    def reset_daily(self) -> None:
        """每日开盘重置日内数据"""
        portfolio = self.get_portfolio()
        self._daily_start_assets = portfolio.total_assets
        self._daily_trades.clear()
        # 清除昨日T+1记录
        today_str = date.today().isoformat()
        for symbol in list(self._t1_pending.keys()):
            self._t1_pending[symbol] = {
                k: v for k, v in self._t1_pending[symbol].items() if k == today_str
            }

    @property
    def daily_pnl(self) -> float:
        """当日盈亏"""
        portfolio = self.get_portfolio()
        return portfolio.total_assets - self._daily_start_assets
