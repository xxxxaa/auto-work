"""AKShare 数据提供者 - 封装行情/基本面/新闻数据获取"""
from __future__ import annotations

import time
from datetime import datetime, timedelta
from functools import lru_cache
from typing import Optional

import pandas as pd
from tenacity import retry, stop_after_attempt, wait_exponential

from src.utils.logger import get_logger
from src.utils.stock_utils import normalize_symbol, get_exchange

logger = get_logger(__name__)

# 延迟导入 akshare，避免启动时间过长
_ak = None


def _get_ak():
    global _ak
    if _ak is None:
        import akshare as ak
        _ak = ak
    return _ak


class AKShareProvider:
    """AKShare 数据提供者"""

    # 简单内存缓存
    _cache: dict = {}
    _cache_ttl: dict = {}
    CACHE_SECONDS = 300  # 5 分钟缓存

    def _cache_get(self, key: str) -> Optional[pd.DataFrame]:
        if key in self._cache:
            if time.time() < self._cache_ttl.get(key, 0):
                return self._cache[key]
        return None

    def _cache_set(self, key: str, data: pd.DataFrame, ttl: int = None):
        self._cache[key] = data
        self._cache_ttl[key] = time.time() + (ttl or self.CACHE_SECONDS)

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    def get_daily_kline(
        self,
        symbol: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        period: int = 60,
        adjust: str = "qfq",
    ) -> pd.DataFrame:
        """
        获取日K线数据（前复权）

        Args:
            symbol: 股票代码（如 000001）
            start_date: 开始日期 YYYYMMDD
            end_date: 结束日期 YYYYMMDD
            period: 回看天数（当 start_date 为 None 时使用）
            adjust: 复权方式 qfq/hfq/""

        Returns:
            DataFrame: date, open, high, low, close, volume, amount, ...
        """
        ak = _get_ak()
        norm_symbol = normalize_symbol(symbol)

        if end_date is None:
            end_date = datetime.now().strftime("%Y%m%d")
        if start_date is None:
            start_dt = datetime.now() - timedelta(days=period * 1.5)
            start_date = start_dt.strftime("%Y%m%d")

        cache_key = f"kline_{norm_symbol}_{start_date}_{end_date}_{adjust}"
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached

        logger.debug("获取K线数据", symbol=norm_symbol, start=start_date, end=end_date)

        df = ak.stock_zh_a_hist(
            symbol=norm_symbol,
            period="daily",
            start_date=start_date,
            end_date=end_date,
            adjust=adjust,
        )

        if df is None or df.empty:
            logger.warning("K线数据为空", symbol=norm_symbol)
            return pd.DataFrame()

        # 标准化列名
        df = df.rename(columns={
            "日期": "date",
            "开盘": "open",
            "最高": "high",
            "最低": "low",
            "收盘": "close",
            "成交量": "volume",
            "成交额": "amount",
            "振幅": "amplitude",
            "涨跌幅": "pct_change",
            "涨跌额": "price_change",
            "换手率": "turnover",
        })
        df["date"] = pd.to_datetime(df["date"])
        df = df.sort_values("date").reset_index(drop=True)

        self._cache_set(cache_key, df)
        return df

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    def get_realtime_quote(self, symbols: list[str]) -> pd.DataFrame:
        """
        获取实时行情

        Returns:
            DataFrame: symbol, name, price, open, high, low, pre_close, volume, amount, ...
        """
        ak = _get_ak()
        logger.debug("获取实时行情", count=len(symbols))

        df = ak.stock_zh_a_spot_em()
        if df is None or df.empty:
            return pd.DataFrame()

        # 标准化
        df = df.rename(columns={
            "代码": "symbol",
            "名称": "name",
            "最新价": "price",
            "开盘": "open",
            "最高": "high",
            "最低": "low",
            "昨收": "pre_close",
            "成交量": "volume",
            "成交额": "amount",
            "涨跌幅": "pct_change",
            "涨跌额": "price_change",
            "换手率": "turnover",
            "市盈率-动态": "pe_ratio",
            "市净率": "pb_ratio",
            "总市值": "total_mkt_cap",
            "流通市值": "circ_mkt_cap",
        })

        # 过滤指定股票
        norm_symbols = [normalize_symbol(s) for s in symbols]
        df = df[df["symbol"].isin(norm_symbols)].reset_index(drop=True)
        return df

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    def get_stock_info(self, symbol: str) -> dict:
        """获取股票基本信息"""
        ak = _get_ak()
        norm_symbol = normalize_symbol(symbol)
        cache_key = f"info_{norm_symbol}"
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached

        try:
            df = ak.stock_individual_info_em(symbol=norm_symbol)
            info = dict(zip(df.iloc[:, 0], df.iloc[:, 1]))
            self._cache_set(cache_key, info, ttl=3600)
            return info
        except Exception as e:
            logger.warning("获取股票信息失败", symbol=norm_symbol, error=str(e))
            return {}

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    def get_financial_indicator(self, symbol: str) -> pd.DataFrame:
        """获取财务指标（ROE、PE、PB等）"""
        ak = _get_ak()
        norm_symbol = normalize_symbol(symbol)
        cache_key = f"financial_{norm_symbol}"
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached

        try:
            df = ak.stock_financial_abstract_ths(symbol=norm_symbol, indicator="按年度")
            self._cache_set(cache_key, df, ttl=3600)
            return df
        except Exception as e:
            logger.warning("获取财务指标失败", symbol=norm_symbol, error=str(e))
            return pd.DataFrame()

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    def get_news(self, symbol: str, limit: int = 5) -> list[dict]:
        """获取股票相关新闻"""
        ak = _get_ak()
        norm_symbol = normalize_symbol(symbol)
        cache_key = f"news_{norm_symbol}"
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached[:limit]

        try:
            df = ak.stock_news_em(symbol=norm_symbol)
            if df is None or df.empty:
                return []
            news_list = df.head(limit).to_dict("records")
            self._cache_set(cache_key, news_list, ttl=600)
            return news_list
        except Exception as e:
            logger.warning("获取新闻失败", symbol=norm_symbol, error=str(e))
            return []

    def get_market_sentiment(self) -> dict:
        """获取市场情绪（上涨/下跌家数、涨停/跌停数）"""
        ak = _get_ak()
        cache_key = "market_sentiment"
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached

        try:
            df = ak.stock_zh_a_spot_em()
            if df is None or df.empty:
                return {}

            total = len(df)
            rising = len(df[df["涨跌幅"] > 0])
            falling = len(df[df["涨跌幅"] < 0])
            flat = total - rising - falling
            limit_up = len(df[df["涨跌幅"] >= 9.9])
            limit_down = len(df[df["涨跌幅"] <= -9.9])

            result = {
                "total": total,
                "rising": rising,
                "falling": falling,
                "flat": flat,
                "limit_up": limit_up,
                "limit_down": limit_down,
                "rising_pct": rising / total if total > 0 else 0,
            }
            self._cache_set(cache_key, result, ttl=120)
            return result
        except Exception as e:
            logger.warning("获取市场情绪失败", error=str(e))
            return {}

    def is_limit_up(self, symbol: str, price: float, pre_close: float) -> bool:
        """判断是否涨停"""
        limit = pre_close * 1.10
        return abs(price - limit) / limit < 0.001

    def is_limit_down(self, symbol: str, price: float, pre_close: float) -> bool:
        """判断是否跌停"""
        limit = pre_close * 0.90
        return abs(price - limit) / limit < 0.001


# 全局单例
_provider_instance: Optional[AKShareProvider] = None


def get_provider() -> AKShareProvider:
    global _provider_instance
    if _provider_instance is None:
        _provider_instance = AKShareProvider()
    return _provider_instance
