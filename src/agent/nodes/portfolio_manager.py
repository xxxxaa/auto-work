"""仓位计算 Agent 节点"""
from __future__ import annotations

from src.agent.state import AgentState, SignalData
from src.config.settings import settings
from src.execution.base import Order
from src.risk.manager import get_risk_manager
from src.utils.logger import get_logger
from src.utils.stock_utils import round_to_lot

logger = get_logger(__name__)


def portfolio_manager_node(state: AgentState) -> AgentState:
    """
    仓位管理节点

    - 计算每个信号对应的交易数量
    - 进行交易前风控检查
    - 将通过风控的信号附加计划数量
    """
    logger.info("仓位管理节点开始", run_id=state["run_id"])

    portfolio = state.get("portfolio")
    if portfolio is None:
        return state

    risk_mgr = get_risk_manager()
    cfg_trading = settings.trading
    cfg_risk = settings.risk

    processed_signals: list[SignalData] = []

    for signal in state.get("signals", []):
        if signal["action"] == "HOLD":
            processed_signals.append(signal)
            continue

        symbol = signal["symbol"]
        action = signal["action"]
        price = signal.get("price_at_signal") or 0

        if price <= 0:
            logger.warning("价格无效，跳过信号", symbol=symbol, price=price)
            processed_signals.append({**signal, "action": "HOLD"})
            continue

        # 计算目标仓位
        if action == "BUY":
            quantity = _calc_buy_quantity(signal, portfolio, price, cfg_trading, cfg_risk)
        else:  # SELL
            quantity = _calc_sell_quantity(signal, portfolio)

        if quantity <= 0:
            logger.info("计算数量为0，转为HOLD", symbol=symbol, action=action)
            processed_signals.append({**signal, "action": "HOLD"})
            continue

        # 构建订单进行风控检查
        order = Order(
            symbol=symbol,
            action=action,
            quantity=quantity,
            price=price,
            signal_id=signal.get("signal_id"),
        )
        check = risk_mgr.pre_trade_check(order, portfolio, price)

        if not check.passed:
            logger.info(
                "风控拒绝订单",
                symbol=symbol,
                action=action,
                violations=check.violations,
            )
            processed_signals.append({**signal, "action": "HOLD"})
            continue

        # 使用风控调整后的数量
        final_qty = check.adjusted_quantity or quantity
        processed_signals.append({
            **signal,
            "_planned_quantity": final_qty,
            "_risk_violations": check.violations,
        })

    return {**state, "signals": processed_signals}


def _calc_buy_quantity(
    signal: SignalData,
    portfolio,
    price: float,
    cfg_trading,
    cfg_risk,
) -> int:
    """基于仓位管理计算买入数量"""
    total_assets = portfolio.total_assets

    # 使用置信度动态调整仓位比例
    confidence = signal.get("confidence", 0.6)
    risk_level = signal.get("risk_level", "medium")

    # 基础仓位比例
    base_pct = cfg_trading.max_position_size
    risk_multiplier = {"low": 1.0, "medium": 0.75, "high": 0.5}.get(risk_level, 0.75)

    target_pct = base_pct * risk_multiplier * confidence

    # 计算目标买入金额
    existing = portfolio.positions.get(signal["symbol"])
    existing_value = existing.market_value if existing else 0
    target_value = total_assets * target_pct - existing_value

    if target_value <= 0:
        return 0

    # 不超过可用现金的 80%（留有缓冲）
    max_cash_use = portfolio.cash * 0.80
    target_value = min(target_value, max_cash_use)

    quantity = int(target_value / price)
    return round_to_lot(quantity, cfg_trading.min_lot_size)


def _calc_sell_quantity(signal: SignalData, portfolio) -> int:
    """计算卖出数量"""
    position = portfolio.positions.get(signal["symbol"])
    if not position:
        return 0

    # 默认全仓卖出
    return position.available_quantity
