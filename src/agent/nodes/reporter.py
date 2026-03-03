"""报告生成 + 落库 Agent 节点"""
from __future__ import annotations

from datetime import datetime

from src.agent.prompts.templates import reporter_prompt
from src.agent.state import AgentState
from src.database.session import get_db
from src.database.models import AgentRunLog, Signal, Trade, PortfolioSnapshot
from src.llm.factory import get_fast_llm
from src.utils.logger import get_logger

logger = get_logger(__name__)


def reporter_node(state: AgentState) -> AgentState:
    """
    报告生成节点

    - 生成 LLM 运行摘要
    - 将信号、交易、组合快照落库
    - 更新 AgentRunLog
    """
    logger.info("报告生成节点开始", run_id=state["run_id"])

    run_id = state["run_id"]
    portfolio = state.get("portfolio")
    signals = state.get("signals", [])
    order_results = state.get("order_results", [])
    completed_at = datetime.utcnow()

    # ---- 生成 LLM 摘要 ----
    summary = ""
    try:
        llm = get_fast_llm()
        chain = reporter_prompt | llm

        total_assets = portfolio.total_assets if portfolio else 0
        cash = portfolio.cash if portfolio else 0
        market_value = portfolio.market_value if portfolio else 0

        # 简单日盈亏（不精确，仅报告用）
        daily_pnl = sum(
            (r.amount - r.total_cost) if r.action == "SELL" else -r.total_cost
            for r in order_results if r.success
        )

        signals_detail = "\n".join(
            f"- {s['symbol']}: {s['action']} (置信度{s['confidence']:.0%}) - {s['reasoning']}"
            for s in signals
            if s["action"] != "HOLD"
        ) or "无有效信号"

        trades_detail = "\n".join(
            f"- {r.symbol}: {r.action} {r.filled_quantity}股 @{r.price:.2f}，总额{r.total_cost:.2f}"
            for r in order_results if r.success
        ) or "无成交"

        response = chain.invoke({
            "symbols": ", ".join(state.get("symbols", [])),
            "signals_count": len([s for s in signals if s["action"] != "HOLD"]),
            "orders_count": len([r for r in order_results if r.success]),
            "signals_detail": signals_detail,
            "trades_detail": trades_detail,
            "total_assets": total_assets,
            "cash": cash,
            "market_value": market_value,
            "daily_pnl": daily_pnl,
            "daily_pnl_pct": daily_pnl / total_assets if total_assets > 0 else 0,
        })
        summary = response.content if hasattr(response, "content") else str(response)
    except Exception as e:
        logger.warning("摘要生成失败", error=str(e))
        summary = f"运行完成，分析 {len(state.get('symbols', []))} 只股票"

    # ---- 落库 ----
    try:
        with get_db() as db:
            # 保存信号
            for sig in signals:
                if sig["action"] == "HOLD":
                    continue
                signal_record = Signal(
                    id=sig.get("signal_id"),
                    run_id=run_id,
                    symbol=sig["symbol"],
                    action=sig["action"],
                    confidence=sig["confidence"],
                    stop_loss=sig.get("stop_loss"),
                    take_profit=sig.get("take_profit"),
                    reasoning=sig.get("reasoning"),
                    indicators=state.get("market_data", {}).get(sig["symbol"], {}).get("indicators"),
                    risk_check_passed=True,
                    executed=sig.get("_planned_quantity", 0) > 0,
                )
                db.merge(signal_record)

            # 保存交易记录
            for result in order_results:
                if not result.success:
                    continue
                # 找对应的 signal_id
                signal_id = None
                for sig in signals:
                    if sig["symbol"] == result.symbol and sig["action"] == result.action:
                        signal_id = sig.get("signal_id")
                        break

                trade = Trade(
                    symbol=result.symbol,
                    action=result.action,
                    quantity=result.filled_quantity,
                    price=result.price,
                    amount=result.amount,
                    commission=result.commission,
                    stamp_tax=result.stamp_tax,
                    total_cost=result.total_cost,
                    mode=state.get("trigger", "manual"),
                    order_id=result.order_id,
                    run_id=run_id,
                    signal_id=signal_id,
                )
                db.add(trade)

            # 保存组合快照
            if portfolio:
                snapshot = PortfolioSnapshot(
                    run_id=run_id,
                    total_assets=portfolio.total_assets,
                    cash=portfolio.cash,
                    market_value=portfolio.market_value,
                    total_pnl=portfolio.total_pnl,
                    total_pnl_pct=portfolio.total_pnl_pct,
                    positions_count=len(portfolio.positions),
                    positions_detail={
                        sym: {
                            "quantity": pos.quantity,
                            "avg_cost": pos.avg_cost,
                            "current_price": pos.current_price,
                            "market_value": pos.market_value,
                            "unrealized_pnl": pos.unrealized_pnl,
                            "unrealized_pnl_pct": pos.unrealized_pnl_pct,
                        }
                        for sym, pos in portfolio.positions.items()
                    },
                )
                db.add(snapshot)

            # 更新 AgentRunLog
            duration = (completed_at - datetime.fromisoformat(state["started_at"])).total_seconds()
            log = db.query(AgentRunLog).filter(AgentRunLog.run_id == run_id).first()
            if log:
                log.status = "completed"
                log.signals_generated = len([s for s in signals if s["action"] != "HOLD"])
                log.orders_executed = len([r for r in order_results if r.success])
                log.summary = summary
                log.duration_seconds = duration
                log.completed_at = completed_at
            else:
                log = AgentRunLog(
                    run_id=run_id,
                    mode=state.get("trigger", "manual"),
                    trigger=state.get("trigger", "manual"),
                    status="completed",
                    symbols_analyzed=state.get("symbols", []),
                    signals_generated=len([s for s in signals if s["action"] != "HOLD"]),
                    orders_executed=len([r for r in order_results if r.success]),
                    summary=summary,
                    duration_seconds=duration,
                    completed_at=completed_at,
                )
                db.add(log)

    except Exception as e:
        logger.error("数据落库失败", error=str(e))

    logger.info("报告生成完成", run_id=run_id, summary=summary[:80])

    return {
        **state,
        "summary": summary,
        "completed_at": completed_at.isoformat(),
    }


def emergency_liquidate_node(state: AgentState) -> AgentState:
    """
    紧急清仓节点（熔断时触发）
    """
    logger.warning("触发紧急清仓！", run_id=state["run_id"], risk_status=state.get("risk_status"))

    portfolio = state.get("portfolio")
    if not portfolio or not portfolio.positions:
        return reporter_node(state)

    # 为所有可卖持仓生成 SELL 信号
    import uuid
    emergency_signals = []
    for symbol, pos in portfolio.positions.items():
        if pos.available_quantity > 0:
            emergency_signals.append({
                "symbol": symbol,
                "action": "SELL",
                "confidence": 1.0,
                "stop_loss": None,
                "take_profit": None,
                "reasoning": "熔断机制触发，紧急清仓",
                "risk_level": "high",
                "price_at_signal": pos.current_price,
                "signal_id": str(uuid.uuid4()),
                "_planned_quantity": pos.available_quantity,
            })

    new_state = {**state, "signals": emergency_signals}

    # 执行清仓订单
    from src.agent.nodes.order_executor import order_executor_node
    new_state = order_executor_node(new_state)

    return reporter_node(new_state)
