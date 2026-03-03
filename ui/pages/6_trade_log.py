"""交易记录页面 - 交易表格 + LLM 推理详情"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import streamlit as st
import pandas as pd
from sqlalchemy import desc

st.set_page_config(page_title="交易记录", page_icon="📝", layout="wide")
st.title("交易记录")

from src.database.session import get_db
from src.database.models import Trade, Signal, AgentRunLog

tab_trades, tab_signals, tab_logs = st.tabs(["交易记录", "信号记录", "运行日志"])

with tab_trades:
    st.subheader("成交记录")

    # 筛选条件
    col1, col2, col3 = st.columns(3)
    with col1:
        limit = st.selectbox("显示条数", [20, 50, 100, 200], key="trade_limit")
    with col2:
        action_filter = st.selectbox("交易类型", ["全部", "BUY", "SELL"], key="trade_action")
    with col3:
        symbol_filter = st.text_input("股票代码筛选", placeholder="留空显示全部", key="trade_symbol")

    try:
        with get_db() as db:
            query = db.query(Trade).order_by(desc(Trade.created_at))

            if action_filter != "全部":
                query = query.filter(Trade.action == action_filter)
            if symbol_filter.strip():
                query = query.filter(Trade.symbol == symbol_filter.strip())

            trades = query.limit(limit).all()

        if trades:
            data = []
            for t in trades:
                data.append({
                    "时间": str(t.created_at)[:19],
                    "代码": t.symbol,
                    "方向": t.action,
                    "数量": f"{t.quantity:,}",
                    "价格": f"{t.price:.2f}",
                    "金额": f"¥{t.amount:,.2f}",
                    "佣金": f"¥{t.commission:.2f}",
                    "印花税": f"¥{t.stamp_tax:.2f}",
                    "总费用": f"¥{t.total_cost:,.2f}",
                    "模式": t.mode,
                    "状态": t.status,
                })
            st.dataframe(pd.DataFrame(data), use_container_width=True, hide_index=True)

            # 统计摘要
            buy_trades = [t for t in trades if t.action == "BUY"]
            sell_trades = [t for t in trades if t.action == "SELL"]
            total_commission = sum(t.commission for t in trades)
            st.caption(
                f"共 {len(trades)} 笔 | 买入 {len(buy_trades)} 笔 | "
                f"卖出 {len(sell_trades)} 笔 | 总手续费 ¥{total_commission:.2f}"
            )
        else:
            st.info("暂无交易记录")
    except Exception as e:
        st.error(f"加载交易记录失败: {e}")

with tab_signals:
    st.subheader("交易信号")

    try:
        with get_db() as db:
            signals = (
                db.query(Signal)
                .order_by(desc(Signal.created_at))
                .limit(50)
                .all()
            )

        if signals:
            for sig in signals:
                action_color = {"BUY": "green", "SELL": "red", "HOLD": "gray"}.get(sig.action, "gray")
                with st.expander(
                    f":{action_color}[{sig.action}] {sig.symbol} | "
                    f"置信度 {sig.confidence:.0%} | "
                    f"{str(sig.created_at)[:19]}"
                ):
                    col1, col2 = st.columns([3, 2])
                    with col1:
                        st.markdown(f"**推理依据**: {sig.reasoning or '无'}")
                        if sig.stop_loss:
                            st.markdown(f"**止损价**: {sig.stop_loss:.2f}")
                        if sig.take_profit:
                            st.markdown(f"**止盈价**: {sig.take_profit:.2f}")
                        st.markdown(f"**风控通过**: {'是' if sig.risk_check_passed else '否'}")
                        if sig.risk_violations:
                            st.warning(f"风控提示: {sig.risk_violations}")

                    with col2:
                        if sig.indicators:
                            st.markdown("**技术指标快照**")
                            key_indicators = {
                                k: v for k, v in sig.indicators.items()
                                if k in ["close", "rsi14", "macd_hist", "vol_ratio", "trend", "ma_arrangement"]
                            }
                            st.json(key_indicators)
        else:
            st.info("暂无信号记录")
    except Exception as e:
        st.error(f"加载信号记录失败: {e}")

with tab_logs:
    st.subheader("Agent 运行日志")

    try:
        with get_db() as db:
            logs = (
                db.query(AgentRunLog)
                .order_by(desc(AgentRunLog.started_at))
                .limit(30)
                .all()
            )

        if logs:
            for log in logs:
                status_map = {"completed": "✅", "failed": "❌", "running": "⏳"}
                icon = status_map.get(log.status, "?")

                with st.expander(
                    f"{icon} {str(log.started_at)[:19]} | "
                    f"触发: {log.trigger} | "
                    f"信号 {log.signals_generated or 0} | "
                    f"成交 {log.orders_executed or 0} | "
                    f"耗时 {log.duration_seconds:.1f}s" if log.duration_seconds else
                    f"{icon} {str(log.started_at)[:19]} | {log.trigger}"
                ):
                    if log.summary:
                        st.markdown(f"**摘要**: {log.summary}")
                    if log.error_message:
                        st.error(f"错误: {log.error_message}")
                    st.markdown(
                        f"标的: {', '.join(log.symbols_analyzed or [])} | "
                        f"模式: {log.mode} | "
                        f"状态: {log.status}"
                    )
        else:
            st.info("暂无运行日志")
    except Exception as e:
        st.error(f"加载运行日志失败: {e}")
