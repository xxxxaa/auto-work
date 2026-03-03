"""统一数据访问门面 - 整合 AKShare + 指标计算"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

import pandas as pd

from src.config.settings import settings
from src.data.processors.indicators import compute_indicators, get_latest_indicators
from src.data.providers.akshare_provider import AKShareProvider, get_provider
from src.utils.logger import get_logger

logger = get_logger(__name__)


class DataRepository:
    """数据访问门面"""

    def __init__(self, provider: Optional[AKShareProvider] = None):
        self.provider = provider or get_provider()

    def get_market_data(
        self,
        symbol: str,
        period: int = 60,
        with_indicators: bool = True,
    ) -> pd.DataFrame:
        """
        获取完整市场数据（K线 + 技术指标）

        Args:
            symbol: 股票代码
            period: 回看天数
            with_indicators: 是否计算技术指标

        Returns:
            包含 K线和指标的 DataFrame
        """
        df = self.provider.get_daily_kline(symbol=symbol, period=period)
        if df.empty:
            return df

        if with_indicators:
            strategy = settings.strategy
            df = compute_indicators(
                df,
                rsi_period=strategy.rsi_period,
                macd_fast=strategy.macd_fast,
                macd_slow=strategy.macd_slow,
                macd_signal=strategy.macd_signal,
                bb_period=strategy.bb_period,
                bb_std=strategy.bb_std,
                ma_short=strategy.ma_short,
                ma_long=strategy.ma_long,
            )
        return df

    def get_analysis_context(self, symbol: str) -> dict:
        """
        获取 LLM 分析所需的完整上下文

        Returns:
            包含指标、基本面、新闻的字典
        """
        # K线 + 指标
        df = self.get_market_data(symbol, period=90)
        indicators = get_latest_indicators(df) if not df.empty else {}

        # 实时行情
        quote = {}
        try:
            quote_df = self.provider.get_realtime_quote([symbol])
            if not quote_df.empty:
                quote = quote_df.iloc[0].to_dict()
        except Exception as e:
            logger.warning("获取实时行情失败", symbol=symbol, error=str(e))

        # 股票基本信息
        stock_info = {}
        try:
            stock_info = self.provider.get_stock_info(symbol)
        except Exception as e:
            logger.warning("获取股票信息失败", symbol=symbol, error=str(e))

        # 新闻
        news = []
        try:
            news = self.provider.get_news(symbol, limit=3)
        except Exception as e:
            logger.warning("获取新闻失败", symbol=symbol, error=str(e))

        # 近期 K线摘要（最近5天）
        recent_kline = []
        if not df.empty:
            recent = df.tail(5)[["date", "open", "high", "low", "close", "volume", "pct_change"]]
            recent_kline = recent.to_dict("records")

        return {
            "symbol": symbol,
            "name": stock_info.get("股票简称", stock_info.get("name", symbol)),
            "current_price": quote.get("price") or indicators.get("close"),
            "indicators": indicators,
            "recent_kline": recent_kline,
            "stock_info": stock_info,
            "news": news,
            "market_sentiment": self._safe_get_sentiment(),
        }

    def _safe_get_sentiment(self) -> dict:
        try:
            return self.provider.get_market_sentiment()
        except Exception:
            return {}

    def get_batch_market_data(
        self,
        symbols: list[str],
        period: int = 60,
        with_indicators: bool = True,
    ) -> dict[str, pd.DataFrame]:
        """批量获取多只股票的市场数据"""
        result = {}
        for symbol in symbols:
            try:
                result[symbol] = self.get_market_data(symbol, period, with_indicators)
            except Exception as e:
                logger.error("获取数据失败", symbol=symbol, error=str(e))
                result[symbol] = pd.DataFrame()
        return result

    def get_watchlist_data(self) -> dict[str, pd.DataFrame]:
        """获取 watchlist 所有股票的市场数据"""
        return self.get_batch_market_data(settings.trading.watchlist)


# 全局单例
_repo_instance: Optional[DataRepository] = None


def get_repository() -> DataRepository:
    global _repo_instance
    if _repo_instance is None:
        _repo_instance = DataRepository()
    return _repo_instance
