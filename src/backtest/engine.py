"""回测引擎 - 基于向量化回测"""
from __future__ import annotations

import uuid
from datetime import datetime, date
from typing import Optional

import numpy as np
import pandas as pd

from src.backtest.metrics import calc_performance_metrics
from src.config.settings import settings
from src.data.repository import get_repository
from src.database.models import BacktestResult
from src.database.session import get_db
from src.utils.logger import get_logger

logger = get_logger(__name__)


class BacktestEngine:
    """简化向量化回测引擎（不依赖 VectorBT，纯 pandas 实现）"""

    def __init__(self):
        self.repo = get_repository()

    def run(
        self,
        symbols: list[str],
        start_date: str,
        end_date: str,
        initial_capital: float = 100000.0,
        strategy_params: Optional[dict] = None,
        name: Optional[str] = None,
    ) -> dict:
        """
        运行回测

        Args:
            symbols: 回测标的列表
            start_date: 开始日期 YYYYMMDD 或 YYYY-MM-DD
            end_date: 结束日期
            initial_capital: 初始资金
            strategy_params: 策略参数覆盖
            name: 回测名称

        Returns:
            回测结果字典
        """
        start_date = start_date.replace("-", "")
        end_date = end_date.replace("-", "")
        name = name or f"回测_{start_date}_{end_date}"

        logger.info("回测开始", name=name, symbols=symbols, start=start_date, end=end_date)

        params = self._get_strategy_params(strategy_params)

        # 收集所有标的数据
        all_results = []
        for symbol in symbols:
            try:
                result = self._run_single(
                    symbol=symbol,
                    start_date=start_date,
                    end_date=end_date,
                    capital_per_symbol=initial_capital / len(symbols),
                    params=params,
                )
                all_results.append(result)
            except Exception as e:
                logger.error("单标回测失败", symbol=symbol, error=str(e))

        if not all_results:
            return {"error": "所有标的回测均失败"}

        # 合并结果
        combined = self._combine_results(all_results, initial_capital)
        combined.update({
            "name": name,
            "strategy": params.get("name", "momentum"),
            "symbols": symbols,
            "start_date": start_date,
            "end_date": end_date,
            "initial_capital": initial_capital,
            "params": params,
        })

        # 落库
        self._save_result(combined)

        logger.info(
            "回测完成",
            name=name,
            total_return=combined.get("total_return"),
            sharpe=combined.get("sharpe_ratio"),
        )
        return combined

    def _get_strategy_params(self, overrides: Optional[dict]) -> dict:
        """获取策略参数"""
        base = {
            "name": settings.strategy.name,
            "rsi_period": settings.strategy.rsi_period,
            "rsi_oversold": settings.strategy.rsi_oversold,
            "rsi_overbought": settings.strategy.rsi_overbought,
            "macd_fast": settings.strategy.macd_fast,
            "macd_slow": settings.strategy.macd_slow,
            "macd_signal": settings.strategy.macd_signal,
            "ma_short": settings.strategy.ma_short,
            "ma_long": settings.strategy.ma_long,
            "stop_loss_pct": settings.risk.stop_loss_pct,
            "take_profit_pct": settings.risk.take_profit_pct,
            "commission_rate": settings.trading.commission_rate,
            "stamp_tax_rate": settings.trading.stamp_tax_rate,
        }
        if overrides:
            base.update(overrides)
        return base

    def _run_single(
        self,
        symbol: str,
        start_date: str,
        end_date: str,
        capital_per_symbol: float,
        params: dict,
    ) -> dict:
        """运行单只股票回测"""
        from src.data.processors.indicators import compute_indicators

        df = self.repo.provider.get_daily_kline(
            symbol=symbol,
            start_date=start_date,
            end_date=end_date,
            adjust="qfq",
        )

        if df.empty or len(df) < 30:
            raise ValueError(f"数据不足: {symbol}")

        df = compute_indicators(
            df,
            rsi_period=params.get("rsi_period", 14),
            macd_fast=params.get("macd_fast", 12),
            macd_slow=params.get("macd_slow", 26),
            macd_signal=params.get("macd_signal", 9),
            ma_short=params.get("ma_short", 5),
            ma_long=params.get("ma_long", 20),
        )
        df = df.dropna().reset_index(drop=True)

        # 动量策略信号生成
        df = self._generate_signals(df, params)

        # 模拟交易
        equity_curve, trades = self._simulate_trades(df, capital_per_symbol, params)

        # 计算指标
        metrics = calc_performance_metrics(equity_curve, trades)

        return {
            "symbol": symbol,
            "equity_curve": equity_curve,
            "trades": trades,
            "metrics": metrics,
        }

    def _generate_signals(self, df: pd.DataFrame, params: dict) -> pd.DataFrame:
        """生成交易信号"""
        rsi_col = f"rsi{params.get('rsi_period', 14)}"
        ma_short_col = f"ma{params.get('ma_short', 5)}"
        ma_long_col = f"ma{params.get('ma_long', 20)}"

        rsi_os = params.get("rsi_oversold", 30)
        rsi_ob = params.get("rsi_overbought", 70)

        df["signal"] = 0

        # 买入条件：RSI 超卖 + MACD 金叉 + 均线多头
        if rsi_col in df.columns and "macd_hist" in df.columns:
            buy_cond = (
                (df[rsi_col] < rsi_os) &
                (df["macd_hist"] > 0) &
                (df["macd_hist"].shift(1) <= 0)
            )
            if ma_short_col in df.columns and ma_long_col in df.columns:
                buy_cond &= df[ma_short_col] > df[ma_long_col]
            df.loc[buy_cond, "signal"] = 1

            # 卖出条件：RSI 超买 或 MACD 死叉
            sell_cond = (
                (df[rsi_col] > rsi_ob) |
                (
                    (df["macd_hist"] < 0) &
                    (df["macd_hist"].shift(1) >= 0)
                )
            )
            df.loc[sell_cond, "signal"] = -1

        return df

    def _simulate_trades(
        self,
        df: pd.DataFrame,
        initial_capital: float,
        params: dict,
    ) -> tuple[pd.Series, pd.DataFrame]:
        """模拟交易执行"""
        commission = params.get("commission_rate", 0.0003)
        stamp_tax = params.get("stamp_tax_rate", 0.001)
        stop_loss = params.get("stop_loss_pct", 0.05)
        take_profit = params.get("take_profit_pct", 0.15)

        cash = initial_capital
        position = 0
        avg_cost = 0.0
        equity_values = []
        trades = []

        for i, row in df.iterrows():
            price = row["close"]
            signal = row.get("signal", 0)

            # 止损/止盈检查
            if position > 0 and avg_cost > 0:
                pnl_pct = (price - avg_cost) / avg_cost
                if pnl_pct < -stop_loss or pnl_pct > take_profit:
                    signal = -1

            # 执行信号
            if signal == 1 and position == 0 and cash > price * 100:
                qty = int(cash * 0.95 / price / 100) * 100
                if qty >= 100:
                    cost = price * qty * (1 + commission)
                    cash -= cost
                    position = qty
                    avg_cost = price
                    trades.append({
                        "date": row["date"],
                        "action": "BUY",
                        "price": price,
                        "quantity": qty,
                        "amount": price * qty,
                        "total_cost": cost,
                    })

            elif signal == -1 and position > 0:
                proceed = price * position * (1 - commission - stamp_tax)
                pnl = proceed - avg_cost * position
                cash += proceed
                trades.append({
                    "date": row["date"],
                    "action": "SELL",
                    "price": price,
                    "quantity": position,
                    "amount": price * position,
                    "total_cost": price * position * (commission + stamp_tax),
                    "pnl": pnl,
                })
                position = 0
                avg_cost = 0.0

            equity = cash + position * price
            equity_values.append(equity)

        equity_curve = pd.Series(equity_values, index=df["date"])
        trades_df = pd.DataFrame(trades) if trades else pd.DataFrame()
        return equity_curve, trades_df

    def _combine_results(self, results: list[dict], initial_capital: float) -> dict:
        """合并多标的回测结果"""
        if len(results) == 1:
            r = results[0]
            metrics = r["metrics"]
            equity_curve = r["equity_curve"]
            trades = r["trades"]
        else:
            # 合并资产曲线（简单相加）
            curves = [r["equity_curve"] for r in results if not r["equity_curve"].empty]
            if not curves:
                return {}
            combined_curve = sum(curves)
            equity_curve = combined_curve

            all_trades = pd.concat(
                [r["trades"] for r in results if not r["trades"].empty],
                ignore_index=True
            ) if any(not r["trades"].empty for r in results) else pd.DataFrame()
            trades = all_trades
            metrics = calc_performance_metrics(equity_curve, trades)

        equity_list = [
            {"date": str(d)[:10], "value": round(float(v), 2)}
            for d, v in equity_curve.items()
        ]
        trades_list = trades.to_dict("records") if not trades.empty else []

        result = {
            "final_capital": float(equity_curve.iloc[-1]),
            "equity_curve": equity_list,
            "trade_history": trades_list,
        }
        result.update(metrics)
        return result

    def _save_result(self, result: dict) -> None:
        """保存回测结果到数据库"""
        try:
            with get_db() as db:
                record = BacktestResult(
                    name=result.get("name", ""),
                    strategy=result.get("strategy", ""),
                    symbols=result.get("symbols", []),
                    start_date=result.get("start_date", ""),
                    end_date=result.get("end_date", ""),
                    initial_capital=result.get("initial_capital", 0),
                    final_capital=result.get("final_capital"),
                    total_return=result.get("total_return"),
                    annual_return=result.get("annual_return"),
                    sharpe_ratio=result.get("sharpe_ratio"),
                    max_drawdown=result.get("max_drawdown"),
                    win_rate=result.get("win_rate"),
                    total_trades=result.get("total_trades"),
                    profit_factor=result.get("profit_factor"),
                    params=result.get("params"),
                    equity_curve=result.get("equity_curve"),
                    trade_history=result.get("trade_history"),
                )
                db.add(record)
        except Exception as e:
            logger.error("保存回测结果失败", error=str(e))


_engine_instance: Optional[BacktestEngine] = None


def get_backtest_engine() -> BacktestEngine:
    global _engine_instance
    if _engine_instance is None:
        _engine_instance = BacktestEngine()
    return _engine_instance
