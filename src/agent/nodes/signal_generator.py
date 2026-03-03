"""信号生成 Agent 节点 - LLM 输出 BUY/SELL/HOLD"""
from __future__ import annotations

import json
import re
import uuid
from typing import Any

from src.agent.prompts.templates import signal_generator_prompt
from src.agent.state import AgentState, SignalData
from src.config.settings import settings
from src.llm.factory import get_default_llm
from src.utils.logger import get_logger

logger = get_logger(__name__)


def _extract_json(text: str) -> dict:
    """从 LLM 输出中提取 JSON"""
    # 尝试直接解析
    try:
        return json.loads(text.strip())
    except json.JSONDecodeError:
        pass

    # 提取代码块中的 JSON
    pattern = r"```(?:json)?\s*([\s\S]*?)\s*```"
    match = re.search(pattern, text)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            pass

    # 提取花括号内容
    pattern = r"\{[\s\S]*\}"
    match = re.search(pattern, text)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass

    logger.warning("无法解析 JSON", text=text[:200])
    return {}


def signal_generator_node(state: AgentState) -> AgentState:
    """
    信号生成节点

    - 基于市场分析生成 BUY/SELL/HOLD 信号
    - 输出信号含置信度、止损、止盈价位
    - 过滤低置信度信号
    """
    logger.info("信号生成节点开始", run_id=state["run_id"])

    llm = get_default_llm()
    chain = signal_generator_prompt | llm

    signals: list[SignalData] = []
    cfg_risk = settings.risk
    cfg_strategy = settings.strategy
    portfolio = state.get("portfolio")

    for symbol in state["symbols"]:
        try:
            market_data = state["market_data"].get(symbol, {})
            analysis = state["market_analyses"].get(symbol, "")
            indicators = market_data.get("indicators", {})

            current_price = market_data.get("current_price") or indicators.get("close") or 0

            # 获取当前持仓信息
            current_position = "未持有"
            if portfolio and symbol in portfolio.positions:
                pos = portfolio.positions[symbol]
                pnl_pct = pos.unrealized_pnl_pct
                current_position = (
                    f"持有 {pos.quantity} 股，成本 {pos.avg_cost:.2f}，"
                    f"浮盈 {pnl_pct:.2%}"
                )

            response = chain.invoke({
                "name": market_data.get("name", symbol),
                "symbol": symbol,
                "current_price": f"{current_price:.2f}" if current_price else "N/A",
                "rsi": indicators.get("rsi14", "N/A"),
                "macd_hist": indicators.get("macd_hist", "N/A"),
                "ma_arrangement": indicators.get("ma_arrangement", "N/A"),
                "bb_lower": indicators.get("bb_lower", "N/A"),
                "bb_upper": indicators.get("bb_upper", "N/A"),
                "vol_ratio": indicators.get("vol_ratio", 1.0),
                "mom5": indicators.get("mom5", 0.0),
                "analysis": analysis,
                "current_position": current_position,
                "rsi_oversold": cfg_strategy.rsi_oversold,
                "rsi_overbought": cfg_strategy.rsi_overbought,
                "min_confidence": cfg_risk.min_confidence,
            })

            text = response.content if hasattr(response, "content") else str(response)
            signal_json = _extract_json(text)

            if not signal_json:
                logger.warning("信号解析失败", symbol=symbol)
                continue

            action = signal_json.get("action", "HOLD").upper()
            confidence = float(signal_json.get("confidence", 0))

            # 过滤低置信度信号
            if confidence < cfg_risk.min_confidence and action != "HOLD":
                logger.info(
                    "信号置信度不足，过滤",
                    symbol=symbol,
                    action=action,
                    confidence=confidence,
                    min_required=cfg_risk.min_confidence,
                )
                action = "HOLD"

            signal: SignalData = {
                "symbol": symbol,
                "action": action,
                "confidence": confidence,
                "stop_loss": signal_json.get("stop_loss"),
                "take_profit": signal_json.get("take_profit"),
                "reasoning": signal_json.get("reasoning", ""),
                "risk_level": signal_json.get("risk_level", "medium"),
                "price_at_signal": current_price,
                "signal_id": str(uuid.uuid4()),
            }
            signals.append(signal)

            logger.info(
                "信号生成",
                symbol=symbol,
                action=action,
                confidence=confidence,
                reasoning=signal["reasoning"][:50],
            )

        except Exception as e:
            logger.error("信号生成失败", symbol=symbol, error=str(e))

    return {**state, "signals": signals}
