"""回测页面"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import streamlit as st
import pandas as pd
from datetime import datetime, timedelta

st.set_page_config(page_title="策略回测", page_icon="🔬", layout="wide")
st.title("策略回测")

from src.config.settings import settings
from ui.components.charts import equity_curve_chart, drawdown_chart

# 回测参数设置
st.subheader("回测参数")

col1, col2, col3 = st.columns(3)

with col1:
    end_date = datetime.now()
    start_date = end_date - timedelta(days=365)

    bt_start = st.date_input("开始日期", value=start_date)
    bt_end = st.date_input("结束日期", value=end_date)
    initial_cap = st.number_input("初始资金", 10000, 10000000,
                                   int(settings.trading.initial_capital), step=10000)

with col2:
    all_symbols = settings.trading.watchlist or ["000001"]
    selected_symbols = st.multiselect(
        "选择回测标的",
        options=all_symbols,
        default=all_symbols[:3],
    )
    custom_sym = st.text_input("添加自定义代码", placeholder="000001")
    if custom_sym.strip():
        from src.utils.stock_utils import is_valid_symbol
        if is_valid_symbol(custom_sym.strip()):
            selected_symbols.append(custom_sym.strip())

with col3:
    st.markdown("**策略参数（可覆盖默认值）**")
    strategy_name = st.selectbox("策略", ["momentum", "mean_reversion"])
    rsi_os = st.slider("RSI 超卖", 20, 40, int(settings.strategy.rsi_oversold))
    rsi_ob = st.slider("RSI 超买", 60, 80, int(settings.strategy.rsi_overbought))
    stop_loss = st.slider("止损比例", 0.02, 0.15, settings.risk.stop_loss_pct, step=0.01,
                           format="%.0%%")
    take_profit = st.slider("止盈比例", 0.05, 0.30, settings.risk.take_profit_pct, step=0.01,
                             format="%.0%%")

run_col, _ = st.columns([1, 3])
with run_col:
    run_bt = st.button("运行回测", type="primary", use_container_width=True,
                        disabled=len(selected_symbols) == 0)

if run_bt and selected_symbols:
    with st.spinner("回测运行中..."):
        try:
            from src.backtest.engine import get_backtest_engine
            engine = get_backtest_engine()

            result = engine.run(
                symbols=selected_symbols,
                start_date=bt_start.strftime("%Y%m%d"),
                end_date=bt_end.strftime("%Y%m%d"),
                initial_capital=float(initial_cap),
                strategy_params={
                    "name": strategy_name,
                    "rsi_oversold": rsi_os,
                    "rsi_overbought": rsi_ob,
                    "stop_loss_pct": stop_loss,
                    "take_profit_pct": take_profit,
                },
            )

            if "error" in result:
                st.error(f"回测失败: {result['error']}")
            else:
                st.session_state["backtest_result"] = result
                st.success("回测完成！")

        except Exception as e:
            st.error(f"回测失败: {e}")
            import traceback
            st.code(traceback.format_exc())

# 显示回测结果
if "backtest_result" in st.session_state:
    result = st.session_state["backtest_result"]
    st.markdown("---")
    st.subheader("回测结果")

    # 核心指标
    cols = st.columns(6)
    metrics = [
        ("总收益率", f"{result.get('total_return', 0):+.2%}"),
        ("年化收益", f"{result.get('annual_return', 0):+.2%}"),
        ("Sharpe", f"{result.get('sharpe_ratio', 0):.3f}"),
        ("最大回撤", f"{result.get('max_drawdown', 0):.2%}"),
        ("胜率", f"{result.get('win_rate', 0):.1%}"),
        ("盈亏比", f"{result.get('profit_factor', 0):.2f}"),
    ]
    for i, (label, value) in enumerate(metrics):
        cols[i].metric(label, value)

    st.markdown(f"**初始资金**: ¥{result.get('initial_capital', 0):,.0f} → "
                f"**最终资金**: ¥{result.get('final_capital', 0):,.0f} | "
                f"**总交易次数**: {result.get('total_trades', 0)}")

    # 资产曲线
    equity_curve = result.get("equity_curve", [])
    if equity_curve:
        col_curve, col_dd = st.columns([2, 1])
        with col_curve:
            st.plotly_chart(
                equity_curve_chart(equity_curve, "回测资产曲线"),
                use_container_width=True,
            )
        with col_dd:
            st.plotly_chart(
                drawdown_chart(equity_curve),
                use_container_width=True,
            )

    # 交易记录
    trade_history = result.get("trade_history", [])
    if trade_history:
        st.subheader("交易记录")
        df_trades = pd.DataFrame(trade_history)
        # 格式化
        for col in ["amount", "total_cost"]:
            if col in df_trades.columns:
                df_trades[col] = df_trades[col].apply(lambda x: f"¥{x:,.2f}" if pd.notna(x) else "-")
        if "pnl" in df_trades.columns:
            df_trades["pnl_fmt"] = df_trades["pnl"].apply(
                lambda x: f"¥{x:+,.2f}" if pd.notna(x) else "-"
            )
        st.dataframe(df_trades, use_container_width=True, hide_index=True)

st.markdown("---")

# 历史回测记录
st.subheader("历史回测记录")
try:
    from src.database.session import get_db
    from src.database.models import BacktestResult
    from sqlalchemy import desc

    with get_db() as db:
        records = db.query(BacktestResult).order_by(desc(BacktestResult.created_at)).limit(20).all()

    if records:
        record_data = []
        for r in records:
            record_data.append({
                "名称": r.name,
                "策略": r.strategy,
                "标的": ", ".join(r.symbols or [])[:30],
                "区间": f"{r.start_date}~{r.end_date}",
                "总收益率": f"{r.total_return:+.2%}" if r.total_return is not None else "-",
                "年化收益": f"{r.annual_return:+.2%}" if r.annual_return is not None else "-",
                "Sharpe": f"{r.sharpe_ratio:.3f}" if r.sharpe_ratio is not None else "-",
                "最大回撤": f"{r.max_drawdown:.2%}" if r.max_drawdown is not None else "-",
                "胜率": f"{r.win_rate:.1%}" if r.win_rate is not None else "-",
                "创建时间": str(r.created_at)[:16],
            })

        selected_row = st.dataframe(
            pd.DataFrame(record_data),
            use_container_width=True,
            hide_index=True,
            selection_mode="single-row",
            on_select="rerun",
        )
    else:
        st.info("暂无历史回测记录")
except Exception as e:
    st.error(f"加载历史记录失败: {e}")
