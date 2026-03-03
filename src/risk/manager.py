"""风控管理器"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from src.config.settings import settings
from src.execution.base import Order, Portfolio
from src.utils.logger import get_logger
from src.utils.stock_utils import round_to_lot

logger = get_logger(__name__)


class RiskStatus(Enum):
    OK = "OK"
    WARNING = "WARNING"
    CIRCUIT_BREAK = "CIRCUIT_BREAK"


@dataclass
class RiskCheckResult:
    passed: bool
    violations: list[str] = field(default_factory=list)
    adjusted_quantity: Optional[int] = None
    adjusted_price: Optional[float] = None
    risk_status: RiskStatus = RiskStatus.OK


class RiskManager:
    """风控管理器"""

    def __init__(self):
        self.cfg = settings.risk

    def _refresh_config(self):
        """刷新配置（支持动态调整）"""
        self.cfg = settings.risk

    def pre_trade_check(
        self,
        order: Order,
        portfolio: Portfolio,
        current_price: float,
    ) -> RiskCheckResult:
        """
        交易前风控检查

        Args:
            order: 待执行订单
            portfolio: 当前投资组合
            current_price: 当前市场价格

        Returns:
            RiskCheckResult
        """
        self._refresh_config()
        violations = []
        adjusted_quantity = order.quantity

        symbol = order.symbol
        action = order.action.upper()
        total_assets = portfolio.total_assets

        # 1. 最小置信度（由调用方传入，此处仅框架）
        # 置信度检查在 signal_generator 节点中处理

        # 2. 仓位上限检查（买入时）
        if action == "BUY":
            order_value = current_price * order.quantity
            existing_position = portfolio.positions.get(symbol)
            existing_value = existing_position.market_value if existing_position else 0
            new_position_value = existing_value + order_value

            if total_assets > 0:
                new_pct = new_position_value / total_assets
                if new_pct > self.cfg.max_single_stock_pct:
                    # 调整数量至上限
                    max_value = total_assets * self.cfg.max_single_stock_pct - existing_value
                    max_qty = round_to_lot(int(max_value / current_price), 100)
                    if max_qty <= 0:
                        violations.append(
                            f"{symbol} 已达单股仓位上限 {self.cfg.max_single_stock_pct:.0%}"
                        )
                        adjusted_quantity = 0
                    else:
                        violations.append(
                            f"{symbol} 仓位调整至上限: {order.quantity}→{max_qty}"
                        )
                        adjusted_quantity = max_qty

            # 3. 最大持仓数量检查
            if (
                symbol not in portfolio.positions
                and len(portfolio.positions) >= self.cfg.max_positions
            ):
                violations.append(
                    f"持仓数量已达上限 {self.cfg.max_positions}"
                )
                adjusted_quantity = 0

            # 4. 现金充足性检查
            needed_cash = current_price * adjusted_quantity * (1 + settings.trading.commission_rate)
            if needed_cash > portfolio.cash:
                # 尝试缩减
                max_qty_by_cash = round_to_lot(
                    int(portfolio.cash / (current_price * (1 + settings.trading.commission_rate))),
                    100,
                )
                if max_qty_by_cash <= 0:
                    violations.append(f"现金不足: 需要 {needed_cash:.0f}，可用 {portfolio.cash:.0f}")
                    adjusted_quantity = 0
                else:
                    violations.append(f"现金不足，调整数量: {adjusted_quantity}→{max_qty_by_cash}")
                    adjusted_quantity = max_qty_by_cash

        # 5. 卖出检查
        elif action == "SELL":
            position = portfolio.positions.get(symbol)
            if position is None:
                violations.append(f"未持有 {symbol}，无法卖出")
                adjusted_quantity = 0
            elif position.available_quantity <= 0:
                violations.append(f"{symbol} T+1 限制，今日不可卖出")
                adjusted_quantity = 0
            else:
                actual_sell = min(order.quantity, position.available_quantity)
                actual_sell = round_to_lot(actual_sell, 100)
                if actual_sell != order.quantity:
                    violations.append(f"{symbol} 卖出数量调整: {order.quantity}→{actual_sell}")
                    adjusted_quantity = actual_sell

        passed = adjusted_quantity > 0
        result = RiskCheckResult(
            passed=passed,
            violations=violations,
            adjusted_quantity=adjusted_quantity,
        )

        if violations:
            logger.warning(
                "风控检查",
                symbol=symbol,
                action=action,
                passed=passed,
                violations=violations,
            )

        return result

    def check_portfolio_health(self, portfolio: Portfolio) -> RiskStatus:
        """
        检查投资组合健康状态

        Returns:
            RiskStatus: OK | WARNING | CIRCUIT_BREAK
        """
        self._refresh_config()
        total_assets = portfolio.total_assets
        initial_capital = portfolio.initial_capital

        if initial_capital <= 0:
            return RiskStatus.OK

        # 1. 总回撤检查
        total_pnl_pct = (total_assets - initial_capital) / initial_capital
        if total_pnl_pct < -self.cfg.max_drawdown_pct:
            logger.warning(
                "触发最大回撤熔断",
                drawdown=total_pnl_pct,
                limit=-self.cfg.max_drawdown_pct,
            )
            return RiskStatus.CIRCUIT_BREAK

        # 2. 检查单只股票止损
        for symbol, pos in portfolio.positions.items():
            if pos.avg_cost > 0:
                pnl_pct = (pos.current_price - pos.avg_cost) / pos.avg_cost
                if pnl_pct < -self.cfg.stop_loss_pct:
                    logger.warning(
                        "持仓止损触发",
                        symbol=symbol,
                        pnl_pct=pnl_pct,
                        stop_loss=-self.cfg.stop_loss_pct,
                    )
                    # 止损触发仅 WARNING（由 Agent 决定是否卖出）
                    return RiskStatus.WARNING

        # 3. 回撤 Warning 阈值（50% 的熔断线）
        warning_threshold = -self.cfg.max_drawdown_pct * 0.5
        if total_pnl_pct < warning_threshold:
            return RiskStatus.WARNING

        return RiskStatus.OK

    def get_stop_loss_price(self, avg_cost: float) -> float:
        """计算止损价"""
        return round(avg_cost * (1 - self.cfg.stop_loss_pct), 2)

    def get_take_profit_price(self, avg_cost: float) -> float:
        """计算止盈价"""
        return round(avg_cost * (1 + self.cfg.take_profit_pct), 2)

    def check_stop_loss_trigger(self, portfolio: Portfolio) -> list[str]:
        """返回需要止损的股票列表"""
        self._refresh_config()
        trigger_symbols = []
        for symbol, pos in portfolio.positions.items():
            if pos.avg_cost > 0 and pos.available_quantity > 0:
                pnl_pct = (pos.current_price - pos.avg_cost) / pos.avg_cost
                if pnl_pct < -self.cfg.stop_loss_pct:
                    trigger_symbols.append(symbol)
        return trigger_symbols

    def check_take_profit_trigger(self, portfolio: Portfolio) -> list[str]:
        """返回需要止盈的股票列表"""
        self._refresh_config()
        trigger_symbols = []
        for symbol, pos in portfolio.positions.items():
            if pos.avg_cost > 0 and pos.available_quantity > 0:
                pnl_pct = (pos.current_price - pos.avg_cost) / pos.avg_cost
                if pnl_pct > self.cfg.take_profit_pct:
                    trigger_symbols.append(symbol)
        return trigger_symbols


# 全局单例
_risk_manager: Optional[RiskManager] = None


def get_risk_manager() -> RiskManager:
    global _risk_manager
    if _risk_manager is None:
        _risk_manager = RiskManager()
    return _risk_manager
