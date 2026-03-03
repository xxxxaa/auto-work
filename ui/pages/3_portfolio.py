"""持仓管理页面"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import streamlit as st
import pandas as pd

st.set_page_config(page_title="持仓管理", page_icon="💼", layout="wide")
st.title("持仓管理")

from src.agent.nodes.order_executor import get_trader
from src.risk.manager import get_risk_manager, RiskStatus
from ui.components.charts import portfolio_pie_chart

try:
    trader = get_trader()
    portfolio = trader.get_portfolio()
    risk_mgr = get_risk_manager()

    # 风险状态
    risk_status = risk_mgr.check_portfolio_health(portfolio)
    status_map = {
        RiskStatus.OK: ("green", "正常", "✅"),
        RiskStatus.WARNING: ("orange", "预警", "⚠️"),
        RiskStatus.CIRCUIT_BREAK: ("red", "熔断", "🚨"),
    }
    color, label, icon = status_map.get(risk_status, ("gray", "未知", "?"))
    st.markdown(f"**风控状态**: :{color}[{icon} {label}]")

    # 资产概览
    st.subheader("资产概览")
    col1, col2, col3, col4, col5 = st.columns(5)
    with col1:
        st.metric("总资产", f"¥{portfolio.total_assets:,.2f}")
    with col2:
        st.metric("现金", f"¥{portfolio.cash:,.2f}")
    with col3:
        st.metric("持仓市值", f"¥{portfolio.market_value:,.2f}")
    with col4:
        st.metric("总盈亏", f"¥{portfolio.total_pnl:+,.2f}", f"{portfolio.total_pnl_pct:+.2%}")
    with col5:
        cash_pct = portfolio.cash / portfolio.total_assets if portfolio.total_assets > 0 else 1
        st.metric("仓位使用率", f"{1-cash_pct:.1%}")

    st.markdown("---")

    col_table, col_pie = st.columns([3, 2])

    with col_table:
        st.subheader("持仓明细")
        if portfolio.positions:
            data = []
            for sym, pos in portfolio.positions.items():
                stop_loss_price = risk_mgr.get_stop_loss_price(pos.avg_cost)
                take_profit_price = risk_mgr.get_take_profit_price(pos.avg_cost)
                data.append({
                    "代码": sym,
                    "持仓量": f"{pos.quantity:,}",
                    "可卖": f"{pos.available_quantity:,}",
                    "成本价": f"{pos.avg_cost:.2f}",
                    "现价": f"{pos.current_price:.2f}",
                    "市值": f"¥{pos.market_value:,.2f}",
                    "浮盈亏": f"¥{pos.unrealized_pnl:+,.2f}",
                    "浮盈率": f"{pos.unrealized_pnl_pct:+.2%}",
                    "止损价": f"{stop_loss_price:.2f}",
                    "止盈价": f"{take_profit_price:.2f}",
                })

            df = pd.DataFrame(data)

            # 高亮盈亏
            def highlight_pnl(val):
                if "+" in str(val):
                    return "color: #26a69a"
                elif "-" in str(val):
                    return "color: #ef5350"
                return ""

            styled = df.style.map(highlight_pnl, subset=["浮盈亏", "浮盈率"])
            st.dataframe(styled, use_container_width=True, hide_index=True)

            # 止损/止盈提醒
            stop_loss_symbols = risk_mgr.check_stop_loss_trigger(portfolio)
            take_profit_symbols = risk_mgr.check_take_profit_trigger(portfolio)

            if stop_loss_symbols:
                st.warning(f"止损提醒: {', '.join(stop_loss_symbols)} 已触发止损线！")
            if take_profit_symbols:
                st.success(f"止盈提醒: {', '.join(take_profit_symbols)} 已触发止盈线！")
        else:
            st.info("当前无持仓")

    with col_pie:
        st.subheader("仓位分布")
        if portfolio.positions or portfolio.cash > 0:
            st.plotly_chart(
                portfolio_pie_chart(portfolio.positions, portfolio.cash, height=400),
                use_container_width=True,
            )

    st.markdown("---")

    # 风控参数展示
    st.subheader("风控参数")
    from src.config.settings import settings
    risk_cfg = settings.risk
    cols = st.columns(4)
    risk_params = [
        ("止损比例", f"{risk_cfg.stop_loss_pct:.1%}"),
        ("止盈比例", f"{risk_cfg.take_profit_pct:.1%}"),
        ("最大回撤熔断", f"{risk_cfg.max_drawdown_pct:.1%}"),
        ("单日亏损上限", f"{risk_cfg.daily_loss_limit_pct:.1%}"),
        ("单股仓位上限", f"{risk_cfg.max_single_stock_pct:.1%}"),
        ("最大持仓数", f"{risk_cfg.max_positions}"),
        ("最低置信度", f"{risk_cfg.min_confidence:.0%}"),
        ("允许涨跌停交易", "是" if risk_cfg.allow_limit_price_trade else "否"),
    ]
    for i, (label, value) in enumerate(risk_params):
        cols[i % 4].metric(label, value)

except Exception as e:
    st.error(f"加载持仓信息失败: {e}")
    st.info("请先初始化系统并配置 .env 文件")
