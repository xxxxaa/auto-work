"""策略配置页面 - 可视化调参"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import streamlit as st

st.set_page_config(page_title="策略配置", page_icon="⚙️", layout="wide")
st.title("策略配置")
st.info("注意：修改后的配置仅在本次会话生效，永久修改请更新 .env 文件或 config/ 目录下的 YAML 文件")

from src.config.settings import settings, reload_settings
import os

tab_strategy, tab_risk, tab_trading, tab_watchlist = st.tabs(
    ["策略参数", "风控参数", "交易参数", "监视列表"]
)

with tab_strategy:
    st.subheader("动量策略参数")
    cfg = settings.strategy

    col1, col2, col3 = st.columns(3)

    with col1:
        st.markdown("**RSI 参数**")
        rsi_period = st.slider("RSI 周期", 7, 28, cfg.rsi_period)
        rsi_oversold = st.slider("超卖阈值", 20, 40, int(cfg.rsi_oversold))
        rsi_overbought = st.slider("超买阈值", 60, 80, int(cfg.rsi_overbought))

    with col2:
        st.markdown("**MACD 参数**")
        macd_fast = st.slider("快线周期", 5, 20, cfg.macd_fast)
        macd_slow = st.slider("慢线周期", 15, 40, cfg.macd_slow)
        macd_signal = st.slider("信号线周期", 5, 15, cfg.macd_signal)

    with col3:
        st.markdown("**其他参数**")
        ma_short = st.slider("短期均线", 3, 15, cfg.ma_short)
        ma_long = st.slider("长期均线", 10, 60, cfg.ma_long)
        vol_ratio = st.slider("量比阈值", 1.0, 3.0, cfg.volume_ratio_threshold, step=0.1)

    if st.button("应用策略参数", type="primary"):
        os.environ["STRATEGY__RSI_PERIOD"] = str(rsi_period)
        os.environ["STRATEGY__RSI_OVERSOLD"] = str(rsi_oversold)
        os.environ["STRATEGY__RSI_OVERBOUGHT"] = str(rsi_overbought)
        os.environ["STRATEGY__MACD_FAST"] = str(macd_fast)
        os.environ["STRATEGY__MACD_SLOW"] = str(macd_slow)
        os.environ["STRATEGY__MACD_SIGNAL"] = str(macd_signal)
        os.environ["STRATEGY__MA_SHORT"] = str(ma_short)
        os.environ["STRATEGY__MA_LONG"] = str(ma_long)
        os.environ["STRATEGY__VOLUME_RATIO_THRESHOLD"] = str(vol_ratio)
        reload_settings()
        st.success("策略参数已应用！")

with tab_risk:
    st.subheader("风控参数")
    risk_cfg = settings.risk

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("**止损止盈**")
        stop_loss = st.slider("止损比例", 0.01, 0.20, risk_cfg.stop_loss_pct, step=0.005,
                               format="%.1%%")
        take_profit = st.slider("止盈比例", 0.05, 0.50, risk_cfg.take_profit_pct, step=0.01,
                                format="%.0%%")
        min_confidence = st.slider("最低置信度", 0.4, 0.9, risk_cfg.min_confidence, step=0.05,
                                    format="%.0%%")

    with col2:
        st.markdown("**仓位控制**")
        max_drawdown = st.slider("最大回撤熔断", 0.05, 0.30, risk_cfg.max_drawdown_pct, step=0.01,
                                  format="%.0%%")
        daily_loss = st.slider("单日亏损上限", 0.01, 0.10, risk_cfg.daily_loss_limit_pct, step=0.005,
                                format="%.1%%")
        max_single = st.slider("单股仓位上限", 0.10, 0.80, risk_cfg.max_single_stock_pct, step=0.05,
                                format="%.0%%")
        max_positions = st.slider("最大持仓数量", 1, 20, risk_cfg.max_positions)

    if st.button("应用风控参数", type="primary"):
        os.environ["RISK__STOP_LOSS_PCT"] = str(stop_loss)
        os.environ["RISK__TAKE_PROFIT_PCT"] = str(take_profit)
        os.environ["RISK__MIN_CONFIDENCE"] = str(min_confidence)
        os.environ["RISK__MAX_DRAWDOWN_PCT"] = str(max_drawdown)
        os.environ["RISK__DAILY_LOSS_LIMIT_PCT"] = str(daily_loss)
        os.environ["RISK__MAX_SINGLE_STOCK_PCT"] = str(max_single)
        os.environ["RISK__MAX_POSITIONS"] = str(max_positions)
        reload_settings()
        st.success("风控参数已应用！")

with tab_trading:
    st.subheader("交易参数")
    trade_cfg = settings.trading

    col1, col2 = st.columns(2)
    with col1:
        mode = st.selectbox("交易模式", ["paper", "live"],
                             index=0 if trade_cfg.mode == "paper" else 1)
        initial_capital = st.number_input("初始资金（元）", 10000.0, 10000000.0,
                                           trade_cfg.initial_capital, step=10000.0)
        max_position = st.slider("最大仓位比例", 0.1, 1.0, trade_cfg.max_position_size, step=0.05,
                                  format="%.0%%")

    with col2:
        commission = st.number_input("佣金率（万分之N）",
                                      0.0, 10.0, trade_cfg.commission_rate * 10000, step=0.5)
        stamp_tax = st.number_input("印花税率（千分之N）",
                                    0.0, 5.0, trade_cfg.stamp_tax_rate * 1000, step=0.1)

    if mode == "live":
        st.warning("实盘模式需要东方财富客户端在线，且仅支持 Windows 系统")

    if st.button("应用交易参数", type="primary"):
        os.environ["TRADING__MODE"] = mode
        os.environ["TRADING__INITIAL_CAPITAL"] = str(initial_capital)
        os.environ["TRADING__MAX_POSITION_SIZE"] = str(max_position)
        os.environ["TRADING__COMMISSION_RATE"] = str(commission / 10000)
        os.environ["TRADING__STAMP_TAX_RATE"] = str(stamp_tax / 1000)
        reload_settings()
        st.success("交易参数已应用！")

with tab_watchlist:
    st.subheader("监视列表")
    current_watchlist = settings.trading.watchlist

    watchlist_text = st.text_area(
        "每行一个股票代码",
        value="\n".join(current_watchlist),
        height=200,
        help="输入6位股票代码，每行一个",
    )

    if st.button("更新监视列表", type="primary"):
        new_watchlist = [s.strip() for s in watchlist_text.strip().split("\n") if s.strip()]
        # 验证代码格式
        from src.utils.stock_utils import is_valid_symbol
        invalid = [s for s in new_watchlist if not is_valid_symbol(s)]
        if invalid:
            st.error(f"以下代码格式无效: {', '.join(invalid)}")
        else:
            os.environ["TRADING__WATCHLIST"] = ",".join(new_watchlist)
            reload_settings()
            st.success(f"监视列表已更新，共 {len(new_watchlist)} 只股票")

    st.markdown("**当前监视列表：**")
    cols = st.columns(4)
    for i, sym in enumerate(current_watchlist):
        cols[i % 4].code(sym)
