"""LangGraph AgentState TypedDict 定义"""
from __future__ import annotations

from typing import Any, Optional, TypedDict

from src.execution.base import OrderResult, Portfolio
from src.risk.manager import RiskStatus


class SignalData(TypedDict):
    symbol: str
    action: str           # BUY | SELL | HOLD
    confidence: float
    stop_loss: Optional[float]
    take_profit: Optional[float]
    reasoning: str
    risk_level: str
    price_at_signal: Optional[float]
    signal_id: Optional[str]


class AgentState(TypedDict):
    # 运行标识
    run_id: str
    trigger: str          # manual | morning_scan | afternoon_scan | closing_report

    # 分析标的
    symbols: list[str]
    current_symbol_index: int

    # 市场数据与分析
    market_data: dict[str, Any]       # {symbol: {indicators, kline, ...}}
    market_analyses: dict[str, str]   # {symbol: LLM分析文本}

    # 信号
    signals: list[SignalData]

    # 风控
    risk_status: str                  # OK | WARNING | CIRCUIT_BREAK
    risk_violations: list[str]

    # 投资组合
    portfolio: Optional[Portfolio]

    # 订单执行结果
    order_results: list[OrderResult]

    # 报告
    summary: str
    error: Optional[str]

    # 元数据
    started_at: str
    completed_at: Optional[str]
