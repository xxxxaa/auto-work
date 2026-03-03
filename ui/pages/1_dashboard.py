"""仪表板页面 - 总览：资产曲线、持仓、Agent 日志"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import streamlit as st
import pandas as pd
from sqlalchemy import desc

st.set_page_config(page_title="仪表板", page_icon="📊", layout="wide")
st.title("仪表板")

from src.database.session import get_db
from src.database.models import PortfolioSnapshot, AgentRunLog, Trade
from ui.components.charts import equity_curve_chart, portfolio_pie_chart, drawdown_chart


# 资产曲线
st.subheader("资产曲线")

try:
    with get_db() as db:
        snapshots = (
            db.query(PortfolioSnapshot)
            .order_by(PortfolioSnapshot.created_at)
            .all()
        )

    if snapshots:
        equity_data = [
            {"date": str(s.created_at)[:16], "value": s.total_assets}
            for s in snapshots
        ]
        col1, col2 = st.columns([3, 1])
        with col1:
            st.plotly_chart(equity_curve_chart(equity_data, "资产曲线"), use_container_width=True)
        with col2:
            st.plotly_chart(drawdown_chart(equity_data), use_container_width=True)

        # 关键指标
        latest = snapshots[-1]
        first = snapshots[0]
        cols = st.columns(4)
        with cols[0]:
            st.metric("当前总资产", f"¥{latest.total_assets:,.2f}")
        with cols[1]:
            total_return = (latest.total_assets - first.total_assets) / first.total_assets
            st.metric("累计收益率", f"{total_return:+.2%}")
        with cols[2]:
            st.metric("当前现金", f"¥{latest.cash:,.2f}")
        with cols[3]:
            st.metric("持仓股数", f"{latest.positions_count}")
    else:
        st.info("暂无资产曲线数据，请先运行 Agent 分析")
except Exception as e:
    st.error(f"加载资产曲线失败: {e}")

st.markdown("---")

# 持仓 + 组合分布
col_left, col_right = st.columns([3, 2])

with col_left:
    st.subheader("当前持仓")
    try:
        from src.agent.nodes.order_executor import get_trader
        trader = get_trader()
        portfolio = trader.get_portfolio()

        if portfolio.positions:
            pos_data = []
            for sym, pos in portfolio.positions.items():
                pos_data.append({
                    "股票代码": sym,
                    "持仓量": pos.quantity,
                    "可卖数量": pos.available_quantity,
                    "成本价": f"{pos.avg_cost:.2f}",
                    "现价": f"{pos.current_price:.2f}",
                    "市值": f"¥{pos.market_value:,.2f}",
                    "浮盈亏": f"{pos.unrealized_pnl:+,.2f}",
                    "浮盈率": f"{pos.unrealized_pnl_pct:+.2%}",
                })
            df_pos = pd.DataFrame(pos_data)
            st.dataframe(df_pos, use_container_width=True, hide_index=True)
        else:
            st.info("当前无持仓")
    except Exception as e:
        st.error(f"加载持仓失败: {e}")

with col_right:
    st.subheader("仓位分布")
    try:
        portfolio = get_trader().get_portfolio()
        if portfolio.positions or portfolio.cash > 0:
            st.plotly_chart(
                portfolio_pie_chart(portfolio.positions, portfolio.cash),
                use_container_width=True,
            )
    except Exception as e:
        st.error(f"加载仓位图失败: {e}")

st.markdown("---")

# Agent 运行日志
st.subheader("近期 Agent 运行记录")
try:
    with get_db() as db:
        logs = (
            db.query(AgentRunLog)
            .order_by(desc(AgentRunLog.started_at))
            .limit(10)
            .all()
        )

    if logs:
        log_data = []
        for log in logs:
            log_data.append({
                "时间": str(log.started_at)[:19],
                "触发": log.trigger,
                "状态": log.status,
                "分析": len(log.symbols_analyzed or []),
                "信号": log.signals_generated or 0,
                "成交": log.orders_executed or 0,
                "耗时(s)": f"{log.duration_seconds:.1f}" if log.duration_seconds else "-",
                "摘要": (log.summary or "")[:40],
            })
        st.dataframe(pd.DataFrame(log_data), use_container_width=True, hide_index=True)
    else:
        st.info("暂无运行记录")
except Exception as e:
    st.error(f"加载运行记录失败: {e}")
