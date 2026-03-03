"""绩效指标计算"""
from __future__ import annotations

import numpy as np
import pandas as pd


def calc_performance_metrics(
    equity_curve: pd.Series,
    trades: pd.DataFrame = None,
    risk_free_rate: float = 0.03,
    periods_per_year: int = 252,
) -> dict:
    """
    计算完整绩效指标

    Args:
        equity_curve: 资产曲线（日度，索引为日期）
        trades: 交易记录 DataFrame
        risk_free_rate: 无风险利率（年化）
        periods_per_year: 每年交易日数

    Returns:
        绩效指标字典
    """
    if equity_curve.empty or len(equity_curve) < 2:
        return {}

    initial = equity_curve.iloc[0]
    final = equity_curve.iloc[-1]

    # 日度收益率
    daily_returns = equity_curve.pct_change().dropna()

    # 总收益率
    total_return = (final - initial) / initial

    # 年化收益率
    n_days = len(equity_curve)
    annual_return = (1 + total_return) ** (periods_per_year / n_days) - 1

    # 年化波动率
    annual_vol = daily_returns.std() * np.sqrt(periods_per_year)

    # Sharpe 比率
    daily_rf = risk_free_rate / periods_per_year
    excess_returns = daily_returns - daily_rf
    sharpe = (
        excess_returns.mean() / excess_returns.std() * np.sqrt(periods_per_year)
        if excess_returns.std() > 0 else 0.0
    )

    # Sortino 比率
    downside_returns = daily_returns[daily_returns < 0]
    downside_std = downside_returns.std() * np.sqrt(periods_per_year)
    sortino = (annual_return - risk_free_rate) / downside_std if downside_std > 0 else 0.0

    # 最大回撤
    cumulative = (1 + daily_returns).cumprod()
    rolling_max = cumulative.expanding().max()
    drawdown = (cumulative - rolling_max) / rolling_max
    max_drawdown = drawdown.min()

    # Calmar 比率
    calmar = annual_return / abs(max_drawdown) if max_drawdown < 0 else 0.0

    metrics = {
        "initial_capital": initial,
        "final_capital": final,
        "total_return": total_return,
        "annual_return": annual_return,
        "annual_volatility": annual_vol,
        "sharpe_ratio": sharpe,
        "sortino_ratio": sortino,
        "max_drawdown": max_drawdown,
        "calmar_ratio": calmar,
        "trading_days": n_days,
    }

    # 交易统计
    if trades is not None and not trades.empty:
        trade_metrics = _calc_trade_metrics(trades)
        metrics.update(trade_metrics)

    return {k: round(float(v), 6) if isinstance(v, (float, np.floating)) else v
            for k, v in metrics.items()}


def _calc_trade_metrics(trades: pd.DataFrame) -> dict:
    """计算交易统计指标"""
    if trades.empty:
        return {}

    # 配对买卖计算盈亏
    pnl_list = []
    if "pnl" in trades.columns:
        pnl_list = trades["pnl"].dropna().tolist()
    elif "action" in trades.columns:
        sells = trades[trades["action"] == "SELL"]
        pnl_list = (sells.get("amount", pd.Series()) - sells.get("total_cost", pd.Series())).tolist()

    if not pnl_list:
        return {"total_trades": len(trades)}

    pnl_array = np.array(pnl_list)
    wins = pnl_array[pnl_array > 0]
    losses = pnl_array[pnl_array <= 0]

    win_rate = len(wins) / len(pnl_array) if len(pnl_array) > 0 else 0
    avg_win = wins.mean() if len(wins) > 0 else 0
    avg_loss = abs(losses.mean()) if len(losses) > 0 else 0
    profit_factor = (wins.sum() / abs(losses.sum())) if losses.sum() != 0 else float("inf")

    return {
        "total_trades": len(pnl_array),
        "win_rate": win_rate,
        "avg_win": avg_win,
        "avg_loss": avg_loss,
        "profit_factor": min(profit_factor, 999.0),
        "expectancy": pnl_array.mean(),
    }
