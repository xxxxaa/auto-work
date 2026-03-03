"""LangGraph 状态图 + 条件路由"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Callable, Optional

from langgraph.graph import END, START, StateGraph

from src.agent.nodes.market_analyst import market_analyst_node
from src.agent.nodes.order_executor import order_executor_node, get_trader
from src.agent.nodes.portfolio_manager import portfolio_manager_node
from src.agent.nodes.reporter import emergency_liquidate_node, reporter_node
from src.agent.nodes.risk_assessor import risk_assessor_node
from src.agent.nodes.signal_generator import signal_generator_node
from src.agent.state import AgentState
from src.config.settings import settings
from src.database.models import AgentRunLog
from src.database.session import get_db
from src.risk.manager import RiskStatus
from src.utils.logger import get_logger

logger = get_logger(__name__)


def _load_portfolio_node(state: AgentState) -> AgentState:
    """加载当前投资组合"""
    try:
        trader = get_trader()
        portfolio = trader.get_portfolio()
        return {**state, "portfolio": portfolio}
    except Exception as e:
        logger.error("加载投资组合失败", error=str(e))
        return state


def _risk_router(state: AgentState) -> str:
    """风控条件路由"""
    risk_status = state.get("risk_status", RiskStatus.OK.value)

    if risk_status == RiskStatus.CIRCUIT_BREAK.value:
        logger.warning("路由至紧急清仓", risk_status=risk_status)
        return "emergency_liquidate"

    # 检查是否有有效信号（非 HOLD）
    active_signals = [s for s in state.get("signals", []) if s["action"] != "HOLD"]
    if not active_signals:
        logger.info("无有效信号，路由至报告节点")
        return "no_signal"

    return "proceed"


def build_graph() -> StateGraph:
    """构建 LangGraph 状态图"""
    graph = StateGraph(AgentState)

    # 添加节点
    graph.add_node("load_portfolio", _load_portfolio_node)
    graph.add_node("market_analyst", market_analyst_node)
    graph.add_node("signal_generator", signal_generator_node)
    graph.add_node("risk_assessor", risk_assessor_node)
    graph.add_node("portfolio_manager", portfolio_manager_node)
    graph.add_node("order_executor", order_executor_node)
    graph.add_node("reporter", reporter_node)
    graph.add_node("emergency_liquidate", emergency_liquidate_node)

    # 边定义（线性流程）
    graph.add_edge(START, "load_portfolio")
    graph.add_edge("load_portfolio", "market_analyst")
    graph.add_edge("market_analyst", "signal_generator")
    graph.add_edge("signal_generator", "risk_assessor")

    # 条件路由
    graph.add_conditional_edges(
        "risk_assessor",
        _risk_router,
        {
            "emergency_liquidate": "emergency_liquidate",
            "no_signal": "reporter",
            "proceed": "portfolio_manager",
        },
    )

    graph.add_edge("portfolio_manager", "order_executor")
    graph.add_edge("order_executor", "reporter")
    graph.add_edge("reporter", END)
    graph.add_edge("emergency_liquidate", END)

    return graph


# 编译后的图（全局单例）
_compiled_graph = None


def get_compiled_graph():
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = build_graph().compile()
    return _compiled_graph


def run_agent(
    symbols: Optional[list[str]] = None,
    trigger: str = "manual",
    run_id: Optional[str] = None,
) -> AgentState:
    """
    运行 Agent 工作流

    Args:
        symbols: 分析标的列表（None 使用 watchlist）
        trigger: 触发来源
        run_id: 运行 ID

    Returns:
        最终状态
    """
    if symbols is None:
        symbols = settings.trading.watchlist or []

    if not symbols:
        logger.warning("watchlist 为空，无法运行 Agent")
        return {}

    run_id = run_id or str(uuid.uuid4())
    started_at = datetime.utcnow().isoformat()

    logger.info(
        "Agent 工作流启动",
        run_id=run_id,
        trigger=trigger,
        symbols=symbols,
        mode=settings.trading.mode,
    )

    # 创建运行日志
    try:
        with get_db() as db:
            log = AgentRunLog(
                run_id=run_id,
                mode=settings.trading.mode,
                trigger=trigger,
                status="running",
                symbols_analyzed=symbols,
                started_at=datetime.utcnow(),
            )
            db.add(log)
    except Exception as e:
        logger.warning("创建运行日志失败", error=str(e))

    initial_state: AgentState = {
        "run_id": run_id,
        "trigger": trigger,
        "symbols": symbols,
        "current_symbol_index": 0,
        "market_data": {},
        "market_analyses": {},
        "signals": [],
        "risk_status": RiskStatus.OK.value,
        "risk_violations": [],
        "portfolio": None,
        "order_results": [],
        "summary": "",
        "error": None,
        "started_at": started_at,
        "completed_at": None,
    }

    graph = get_compiled_graph()

    try:
        final_state = graph.invoke(initial_state)
        logger.info(
            "Agent 工作流完成",
            run_id=run_id,
            summary=final_state.get("summary", "")[:80],
        )
        return final_state
    except Exception as e:
        logger.error("Agent 工作流异常", run_id=run_id, error=str(e))
        # 更新运行日志为失败
        try:
            with get_db() as db:
                log = db.query(AgentRunLog).filter(AgentRunLog.run_id == run_id).first()
                if log:
                    log.status = "failed"
                    log.error_message = str(e)
                    log.completed_at = datetime.utcnow()
        except Exception:
            pass
        return {**initial_state, "error": str(e)}
