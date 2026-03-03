"""市场分析页面 - K线图 + LLM 分析报告"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import streamlit as st
import pandas as pd

st.set_page_config(page_title="市场分析", page_icon="📉", layout="wide")
st.title("市场分析")

from src.config.settings import settings
from src.data.repository import get_repository
from ui.components.charts import candlestick_chart, rsi_chart


# 股票选择
col1, col2, col3, col4 = st.columns([2, 1, 1, 1])
with col1:
    watchlist = settings.trading.watchlist
    symbol_options = watchlist if watchlist else ["000001"]
    selected = st.selectbox("选择股票", symbol_options, key="ma_symbol")
    custom = st.text_input("或输入股票代码", placeholder="如: 600519", key="ma_custom")
    if custom.strip():
        selected = custom.strip()

with col2:
    period = st.selectbox("时间周期", [30, 60, 90, 120, 180, 252], index=1, key="ma_period")

with col3:
    show_bb = st.checkbox("布林带", value=False)
    show_volume = st.checkbox("成交量", value=True)

with col4:
    show_macd = st.checkbox("MACD", value=True)
    show_ma = st.checkbox("均线", value=True)

if selected:
    with st.spinner(f"加载 {selected} 数据..."):
        try:
            repo = get_repository()
            df = repo.get_market_data(selected, period=period)

            if df.empty:
                st.warning("暂无数据")
            else:
                # K线图
                title = f"{selected} K线图 (最近{period}天)"
                fig = candlestick_chart(
                    df,
                    title=title,
                    show_volume=show_volume,
                    show_ma=show_ma,
                    show_bb=show_bb,
                    show_macd=show_macd,
                    height=700,
                )
                st.plotly_chart(fig, use_container_width=True)

                # RSI 图
                col_rsi, col_info = st.columns([2, 1])
                with col_rsi:
                    st.plotly_chart(rsi_chart(df), use_container_width=True)

                with col_info:
                    st.subheader("最新指标")
                    if not df.empty:
                        last = df.iloc[-1]
                        indicators = {
                            "收盘价": f"{last.get('close', 0):.2f}",
                            "涨跌幅": f"{last.get('pct_change', 0):.2f}%",
                            "RSI(14)": f"{last.get('rsi14', 0):.1f}",
                            "MACD柱": f"{last.get('macd_hist', 0):.4f}",
                            "量比": f"{last.get('vol_ratio', 0):.2f}",
                            "5日涨幅": f"{last.get('mom5', 0)*100:.2f}%" if last.get('mom5') else "N/A",
                            "20日涨幅": f"{last.get('mom20', 0)*100:.2f}%" if last.get('mom20') else "N/A",
                            "均线排列": last.get("ma_arrangement", "N/A"),
                            "趋势": last.get("trend", "N/A"),
                        }
                        for k, v in indicators.items():
                            st.metric(k, v)

        except Exception as e:
            st.error(f"加载数据失败: {e}")

st.markdown("---")

# LLM 实时分析
st.subheader("LLM 智能分析")
if st.button("生成 AI 分析报告", type="primary"):
    with st.spinner("AI 分析中..."):
        try:
            from src.data.processors.indicators import get_latest_indicators
            from src.agent.prompts.templates import market_analyst_prompt
            from src.llm.factory import get_default_llm

            repo = get_repository()
            context = repo.get_analysis_context(selected)
            indicators = context.get("indicators", {})
            sentiment = context.get("market_sentiment", {})

            llm = get_default_llm()
            chain = market_analyst_prompt | llm

            from ui.components.charts import candlestick_chart
            from src.agent.nodes.market_analyst import _format_indicators, _format_kline, _format_news

            response = chain.invoke({
                "name": context.get("name", selected),
                "symbol": selected,
                "current_price": context.get("current_price", "N/A"),
                "indicators_text": _format_indicators(indicators),
                "kline_text": _format_kline(context.get("recent_kline", [])),
                "rising": sentiment.get("rising", "N/A"),
                "falling": sentiment.get("falling", "N/A"),
                "limit_up": sentiment.get("limit_up", "N/A"),
                "limit_down": sentiment.get("limit_down", "N/A"),
                "news_text": _format_news(context.get("news", [])),
            })

            analysis = response.content if hasattr(response, "content") else str(response)
            st.success("分析完成")
            st.markdown(f"### AI 分析报告\n{analysis}")

        except Exception as e:
            st.error(f"分析失败: {e}")
            st.info("请检查 LLM 配置（API Key 等）是否正确")
