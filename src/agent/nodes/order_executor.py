"""订单执行 Agent 节点"""
from __future__ import annotations

from src.agent.state import AgentState
from src.config.settings import settings
from src.execution.base import Order, OrderResult
from src.utils.logger import get_logger

logger = get_logger(__name__)

# 延迟初始化 trader 单例
_paper_trader = None
_live_trader = None


def _get_trader():
    global _paper_trader, _live_trader
    mode = settings.trading.mode

    if mode == "paper":
        if _paper_trader is None:
            from src.execution.paper_trader import PaperTrader
            _paper_trader = PaperTrader()
        return _paper_trader
    else:
        if _live_trader is None:
            from src.execution.live_trader import LiveTrader
            _live_trader = LiveTrader()
        return _live_trader


def get_trader():
    """外部获取 trader 实例"""
    return _get_trader()


def order_executor_node(state: AgentState) -> AgentState:
    """
    订单执行节点

    - 路由到 paper/live trader
    - 执行有效信号
    - 收集执行结果
    - 更新投资组合状态
    """
    logger.info("订单执行节点开始", run_id=state["run_id"], mode=settings.trading.mode)

    trader = _get_trader()
    order_results: list[OrderResult] = []

    # 更新价格缓存（paper trader）
    if settings.trading.mode == "paper":
        prices = {}
        for symbol, data in state.get("market_data", {}).items():
            price = data.get("current_price")
            if price:
                prices[symbol] = float(price)
        if hasattr(trader, "update_prices"):
            trader.update_prices(prices)

    for signal in state.get("signals", []):
        if signal["action"] == "HOLD":
            continue

        symbol = signal["symbol"]
        action = signal["action"]
        quantity = signal.get("_planned_quantity", 0)

        if quantity <= 0:
            logger.debug("跳过数量为0的信号", symbol=symbol, action=action)
            continue

        price = signal.get("price_at_signal")

        order = Order(
            symbol=symbol,
            action=action,
            quantity=quantity,
            price=price,
            signal_id=signal.get("signal_id"),
            run_id=state["run_id"],
            note=signal.get("reasoning", ""),
        )

        logger.info(
            "执行订单",
            symbol=symbol,
            action=action,
            quantity=quantity,
            price=price,
            mode=settings.trading.mode,
        )

        result = trader.place_order(order)
        order_results.append(result)

        if result.success:
            logger.info(
                "订单执行成功",
                symbol=symbol,
                action=action,
                filled=result.filled_quantity,
                price=result.price,
                total_cost=result.total_cost,
            )
        else:
            logger.warning(
                "订单执行失败",
                symbol=symbol,
                action=action,
                error=result.error_message,
            )

    # 更新 portfolio 状态
    updated_portfolio = trader.get_portfolio()

    return {
        **state,
        "order_results": order_results,
        "portfolio": updated_portfolio,
    }
