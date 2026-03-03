"""Streamlit 主入口"""
import sys
from pathlib import Path

# 确保项目根目录在路径中
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

import streamlit as st

st.set_page_config(
    page_title="A股 AI Agent 量化交易系统",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

# 初始化数据库
@st.cache_resource
def init_app():
    from src.database.session import init_db
    init_db()
    return True


init_app()


# 侧边栏
with st.sidebar:
    st.title("A股 AI Agent")
    st.markdown("---")

    # 系统状态
    try:
        from src.config.settings import settings
        mode_color = "green" if settings.trading.mode == "paper" else "red"
        st.markdown(
            f"**交易模式**: :{mode_color}[{settings.trading.mode.upper()}]"
        )
        st.markdown(f"**LLM**: {settings.llm.provider} / {settings.llm.model}")
    except Exception:
        st.error("配置加载失败")

    st.markdown("---")

    # 快速操作
    st.subheader("快速操作")
    if st.button("运行 Agent 分析", type="primary", use_container_width=True):
        with st.spinner("Agent 分析中..."):
            try:
                from src.agent.graph import run_agent
                state = run_agent(trigger="manual_ui")
                st.session_state["last_run_state"] = state
                st.success("分析完成！")
                st.rerun()
            except Exception as e:
                st.error(f"运行失败: {e}")

    st.markdown("---")
    st.caption("© 2024 A股 AI Agent 量化交易系统")


# 主页面
st.title("A股 AI Agent 量化交易系统")
st.markdown("---")

# 概览卡片
col1, col2, col3, col4 = st.columns(4)

try:
    from src.agent.nodes.order_executor import get_trader
    trader = get_trader()
    portfolio = trader.get_portfolio()

    with col1:
        st.metric(
            "总资产",
            f"¥{portfolio.total_assets:,.0f}",
            f"{portfolio.total_pnl:+,.0f}",
        )
    with col2:
        st.metric("现金", f"¥{portfolio.cash:,.0f}")
    with col3:
        st.metric("持仓市值", f"¥{portfolio.market_value:,.0f}")
    with col4:
        pnl_pct = portfolio.total_pnl_pct
        st.metric(
            "总盈亏率",
            f"{pnl_pct:+.2%}",
            delta_color="normal",
        )
except Exception as e:
    with col1:
        st.metric("总资产", "¥100,000")
    with col2:
        st.metric("现金", "¥100,000")
    with col3:
        st.metric("持仓市值", "¥0")
    with col4:
        st.metric("总盈亏率", "0.00%")

st.markdown("---")
st.info("通过左侧导航栏访问各功能页面：仪表板、市场分析、持仓管理、策略配置、回测、交易记录、系统设置")

# 最近运行摘要
st.subheader("最近运行记录")
try:
    from src.database.session import get_db
    from src.database.models import AgentRunLog
    from sqlalchemy import desc

    with get_db() as db:
        logs = db.query(AgentRunLog).order_by(desc(AgentRunLog.started_at)).limit(5).all()

    if logs:
        for log in logs:
            status_icon = {"completed": "✅", "failed": "❌", "running": "⏳"}.get(log.status, "?")
            with st.expander(
                f"{status_icon} {str(log.started_at)[:19]} | {log.trigger} | "
                f"信号{log.signals_generated}个 成交{log.orders_executed}笔"
            ):
                if log.summary:
                    st.write(log.summary)
                if log.error_message:
                    st.error(log.error_message)
    else:
        st.info("暂无运行记录，点击左侧「运行 Agent 分析」开始第一次分析")

except Exception as e:
    st.warning(f"加载运行记录失败: {e}")
