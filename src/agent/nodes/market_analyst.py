"""市场分析 Agent 节点 - 获取行情数据 + LLM 分析"""
from __future__ import annotations

import json
from typing import Any

from src.agent.prompts.templates import market_analyst_prompt
from src.agent.state import AgentState
from src.data.repository import get_repository
from src.llm.factory import get_default_llm
from src.utils.logger import get_logger

logger = get_logger(__name__)


def _format_indicators(indicators: dict) -> str:
    """格式化指标为可读文本"""
    lines = []
    field_map = {
        "close": "收盘价", "open": "开盘", "high": "最高", "low": "最低",
        "volume": "成交量", "pct_change": "涨跌幅",
        "ma5": "MA5", "ma20": "MA20", "ma60": "MA60",
        "rsi14": "RSI(14)",
        "macd": "MACD", "macd_signal": "MACD信号线", "macd_hist": "MACD柱",
        "bb_upper": "布林上轨", "bb_mid": "布林中轨", "bb_lower": "布林下轨",
        "kdj_k": "KDJ-K", "kdj_d": "KDJ-D", "kdj_j": "KDJ-J",
        "vol_ratio": "量比", "mom5": "5日涨幅", "mom20": "20日涨幅",
        "trend": "趋势", "ma_arrangement": "均线排列", "macd_cross": "MACD交叉",
    }
    for key, label in field_map.items():
        val = indicators.get(key)
        if val is not None:
            if isinstance(val, float):
                if "pct" in key or "mom" in key:
                    lines.append(f"- {label}: {val:.2%}")
                else:
                    lines.append(f"- {label}: {val:.4f}")
            else:
                lines.append(f"- {label}: {val}")
    return "\n".join(lines) if lines else "暂无指标数据"


def _format_kline(kline_list: list) -> str:
    """格式化K线为表格"""
    if not kline_list:
        return "暂无K线数据"
    lines = ["日期 | 开盘 | 最高 | 最低 | 收盘 | 涨跌幅"]
    for row in kline_list:
        date = str(row.get("date", ""))[:10]
        pct = row.get("pct_change", 0) or 0
        lines.append(
            f"{date} | {row.get('open',''):.2f} | {row.get('high',''):.2f} | "
            f"{row.get('low',''):.2f} | {row.get('close',''):.2f} | {pct:.2f}%"
        )
    return "\n".join(lines)


def _format_news(news_list: list) -> str:
    """格式化新闻"""
    if not news_list:
        return "暂无相关新闻"
    items = []
    for n in news_list[:3]:
        title = n.get("新闻标题") or n.get("title") or str(n)
        items.append(f"- {title}")
    return "\n".join(items)


def market_analyst_node(state: AgentState) -> AgentState:
    """
    市场分析节点

    - 从 AKShare 获取行情数据和技术指标
    - 使用 LLM 生成市场分析报告
    - 更新 state.market_data 和 state.market_analyses
    """
    logger.info("市场分析节点开始", run_id=state["run_id"])

    repo = get_repository()
    llm = get_default_llm()
    chain = market_analyst_prompt | llm

    symbols = state["symbols"]
    market_data: dict[str, Any] = {}
    market_analyses: dict[str, str] = {}

    for symbol in symbols:
        try:
            logger.debug("分析股票", symbol=symbol)
            context = repo.get_analysis_context(symbol)
            market_data[symbol] = context

            # 准备 LLM 输入
            indicators = context.get("indicators", {})
            sentiment = context.get("market_sentiment", {})

            response = chain.invoke({
                "name": context.get("name", symbol),
                "symbol": symbol,
                "current_price": context.get("current_price", "N/A"),
                "indicators_text": _format_indicators(indicators),
                "kline_text": _format_kline(context.get("recent_kline", [])),
                "rising": sentiment.get("rising", "N/A"),
                "falling": sentiment.get("falling", "N/A"),
                "limit_up": sentiment.get("limit_up", "N/A"),
                "limit_down": sentiment.get("limit_down", "N/A"),
                "news_text": _format_news(context.get("news", [])),
            })

            analysis_text = response.content if hasattr(response, "content") else str(response)
            market_analyses[symbol] = analysis_text
            logger.debug("市场分析完成", symbol=symbol, length=len(analysis_text))

        except Exception as e:
            logger.error("市场分析失败", symbol=symbol, error=str(e))
            market_data[symbol] = {}
            market_analyses[symbol] = f"分析失败: {str(e)}"

    return {
        **state,
        "market_data": market_data,
        "market_analyses": market_analyses,
    }
