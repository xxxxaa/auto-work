"""风控检查 Agent 节点"""
from __future__ import annotations

from src.agent.state import AgentState
from src.risk.manager import RiskStatus, get_risk_manager
from src.utils.logger import get_logger

logger = get_logger(__name__)


def risk_assessor_node(state: AgentState) -> AgentState:
    """
    风控检查节点

    - 检查投资组合健康状态
    - 检查止损/止盈触发
    - 输出 risk_status 和 risk_violations
    """
    logger.info("风控检查节点开始", run_id=state["run_id"])

    risk_mgr = get_risk_manager()
    portfolio = state.get("portfolio")
    violations = []

    if portfolio is None:
        return {
            **state,
            "risk_status": RiskStatus.OK.value,
            "risk_violations": [],
        }

    # 检查组合健康状态
    risk_status = risk_mgr.check_portfolio_health(portfolio)

    # 检查止损触发
    stop_loss_symbols = risk_mgr.check_stop_loss_trigger(portfolio)
    if stop_loss_symbols:
        violations.append(f"止损触发: {', '.join(stop_loss_symbols)}")
        logger.warning("止损触发", symbols=stop_loss_symbols)

    # 检查止盈触发
    take_profit_symbols = risk_mgr.check_take_profit_trigger(portfolio)
    if take_profit_symbols:
        violations.append(f"止盈触发: {', '.join(take_profit_symbols)}")
        logger.info("止盈触发", symbols=take_profit_symbols)

    # 如果有止损/止盈触发，将对应 HOLD 信号修改为 SELL
    signals = list(state.get("signals", []))
    trigger_symbols = set(stop_loss_symbols + take_profit_symbols)

    for i, signal in enumerate(signals):
        if signal["symbol"] in trigger_symbols and signal["action"] == "HOLD":
            signals[i] = {
                **signal,
                "action": "SELL",
                "confidence": 0.9,
                "reasoning": (
                    f"止损/止盈触发: {signal['reasoning']}"
                    if signal["reasoning"]
                    else "止损/止盈触发自动卖出"
                ),
            }

    logger.info(
        "风控检查完成",
        status=risk_status.value,
        violations=violations,
        stop_loss_triggers=stop_loss_symbols,
        take_profit_triggers=take_profit_symbols,
    )

    return {
        **state,
        "signals": signals,
        "risk_status": risk_status.value,
        "risk_violations": violations,
    }
