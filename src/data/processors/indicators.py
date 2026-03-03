"""技术指标计算 - 基于 pandas-ta"""
from __future__ import annotations

from typing import Optional

import pandas as pd

from src.utils.logger import get_logger

logger = get_logger(__name__)

# 延迟导入 pandas_ta
_pta = None


def _get_pta():
    global _pta
    if _pta is None:
        import pandas_ta as pta
        _pta = pta
    return _pta


def compute_indicators(
    df: pd.DataFrame,
    rsi_period: int = 14,
    macd_fast: int = 12,
    macd_slow: int = 26,
    macd_signal: int = 9,
    bb_period: int = 20,
    bb_std: float = 2.0,
    ma_short: int = 5,
    ma_long: int = 20,
    volume_ma: int = 20,
) -> pd.DataFrame:
    """
    计算全套技术指标

    Args:
        df: 包含 open/high/low/close/volume 的 K线 DataFrame

    Returns:
        原始 DataFrame 加上各技术指标列
    """
    if df.empty or len(df) < max(macd_slow, bb_period, ma_long) + 10:
        logger.warning("数据不足，无法计算指标", rows=len(df))
        return df

    pta = _get_pta()
    result = df.copy()

    # ---- 移动平均线 ----
    result[f"ma{ma_short}"] = pta.sma(result["close"], length=ma_short)
    result[f"ma{ma_long}"] = pta.sma(result["close"], length=ma_long)
    result["ma60"] = pta.sma(result["close"], length=60)

    # ---- EMA ----
    result["ema12"] = pta.ema(result["close"], length=12)
    result["ema26"] = pta.ema(result["close"], length=26)

    # ---- RSI ----
    result[f"rsi{rsi_period}"] = pta.rsi(result["close"], length=rsi_period)

    # ---- MACD ----
    macd = pta.macd(result["close"], fast=macd_fast, slow=macd_slow, signal=macd_signal)
    if macd is not None and not macd.empty:
        result["macd"] = macd[f"MACD_{macd_fast}_{macd_slow}_{macd_signal}"]
        result["macd_signal"] = macd[f"MACDs_{macd_fast}_{macd_slow}_{macd_signal}"]
        result["macd_hist"] = macd[f"MACDh_{macd_fast}_{macd_slow}_{macd_signal}"]

    # ---- 布林带 ----
    bb = pta.bbands(result["close"], length=bb_period, std=bb_std)
    if bb is not None and not bb.empty:
        result["bb_upper"] = bb[f"BBU_{bb_period}_{bb_std}"]
        result["bb_mid"] = bb[f"BBM_{bb_period}_{bb_std}"]
        result["bb_lower"] = bb[f"BBL_{bb_period}_{bb_std}"]
        result["bb_width"] = (result["bb_upper"] - result["bb_lower"]) / result["bb_mid"]

    # ---- KDJ ----
    stoch = pta.stoch(result["high"], result["low"], result["close"])
    if stoch is not None and not stoch.empty:
        result["kdj_k"] = stoch["STOCHk_14_3_3"]
        result["kdj_d"] = stoch["STOCHd_14_3_3"]
        result["kdj_j"] = 3 * result["kdj_k"] - 2 * result["kdj_d"]

    # ---- ATR（真实波动范围）----
    result["atr14"] = pta.atr(result["high"], result["low"], result["close"], length=14)

    # ---- 成交量指标 ----
    result[f"vol_ma{volume_ma}"] = pta.sma(result["volume"], length=volume_ma)
    result["vol_ratio"] = result["volume"] / result[f"vol_ma{volume_ma}"]

    # ---- OBV ----
    result["obv"] = pta.obv(result["close"], result["volume"])

    # ---- 动量（N日涨幅）----
    result["mom5"] = result["close"].pct_change(5)
    result["mom10"] = result["close"].pct_change(10)
    result["mom20"] = result["close"].pct_change(20)

    # ---- 趋势判断 ----
    result["trend"] = "neutral"
    if f"ma{ma_short}" in result.columns and f"ma{ma_long}" in result.columns:
        result.loc[result[f"ma{ma_short}"] > result[f"ma{ma_long}"], "trend"] = "up"
        result.loc[result[f"ma{ma_short}"] < result[f"ma{ma_long}"], "trend"] = "down"

    return result


def get_latest_indicators(df: pd.DataFrame) -> dict:
    """获取最新一行的指标快照（用于 LLM 分析）"""
    if df.empty:
        return {}

    last = df.iloc[-1]
    prev = df.iloc[-2] if len(df) >= 2 else last

    snapshot = {}
    indicator_cols = [
        "close", "open", "high", "low", "volume", "pct_change",
        "ma5", "ma20", "ma60", "ema12", "ema26",
        "rsi14", "macd", "macd_signal", "macd_hist",
        "bb_upper", "bb_mid", "bb_lower", "bb_width",
        "kdj_k", "kdj_d", "kdj_j",
        "atr14", "vol_ratio", "obv",
        "mom5", "mom10", "mom20", "trend",
    ]

    for col in indicator_cols:
        if col in last.index:
            val = last[col]
            if pd.notna(val):
                snapshot[col] = round(float(val), 4) if isinstance(val, float) else val

    # 计算 MACD 金叉/死叉
    if "macd" in last.index and "macd_signal" in last.index:
        curr_above = last.get("macd", 0) > last.get("macd_signal", 0)
        prev_above = prev.get("macd", 0) > prev.get("macd_signal", 0)
        if curr_above and not prev_above:
            snapshot["macd_cross"] = "golden_cross"
        elif not curr_above and prev_above:
            snapshot["macd_cross"] = "death_cross"
        else:
            snapshot["macd_cross"] = "none"

    # 均线多头/空头排列
    ma5 = snapshot.get("ma5", 0)
    ma20 = snapshot.get("ma20", 0)
    ma60 = snapshot.get("ma60", 0)
    if ma5 and ma20 and ma60:
        if ma5 > ma20 > ma60:
            snapshot["ma_arrangement"] = "bullish"
        elif ma5 < ma20 < ma60:
            snapshot["ma_arrangement"] = "bearish"
        else:
            snapshot["ma_arrangement"] = "mixed"

    return snapshot
