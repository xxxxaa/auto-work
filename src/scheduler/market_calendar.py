"""A股交易日历"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Optional

from src.utils.logger import get_logger

logger = get_logger(__name__)

# 延迟导入
_chinese_calendar = None


def _get_cc():
    global _chinese_calendar
    if _chinese_calendar is None:
        import chinese_calendar
        _chinese_calendar = chinese_calendar
    return _chinese_calendar


# A股固定休市时间（非节假日）
TRADING_MORNING_START = time(9, 30)
TRADING_MORNING_END = time(11, 30)
TRADING_AFTERNOON_START = time(13, 0)
TRADING_AFTERNOON_END = time(15, 0)


def is_trading_day(dt: date = None) -> bool:
    """判断是否为 A 股交易日"""
    if dt is None:
        dt = date.today()
    if isinstance(dt, datetime):
        dt = dt.date()

    # 周末
    if dt.weekday() >= 5:
        return False

    try:
        cc = _get_cc()
        return cc.is_workday(dt)
    except Exception:
        # 如果 chinese_calendar 失败，退化为仅判断周末
        return dt.weekday() < 5


def is_trading_time(dt: datetime = None) -> bool:
    """判断当前时间是否在交易时段"""
    if dt is None:
        dt = datetime.now()

    if not is_trading_day(dt.date()):
        return False

    t = dt.time()
    morning_session = TRADING_MORNING_START <= t <= TRADING_MORNING_END
    afternoon_session = TRADING_AFTERNOON_START <= t <= TRADING_AFTERNOON_END
    return morning_session or afternoon_session


def get_next_trading_day(dt: date = None) -> date:
    """获取下一个交易日"""
    if dt is None:
        dt = date.today()
    candidate = dt + timedelta(days=1)
    while not is_trading_day(candidate):
        candidate += timedelta(days=1)
    return candidate


def get_prev_trading_day(dt: date = None) -> date:
    """获取上一个交易日"""
    if dt is None:
        dt = date.today()
    candidate = dt - timedelta(days=1)
    while not is_trading_day(candidate):
        candidate -= timedelta(days=1)
    return candidate


def get_trading_days_in_range(start: date, end: date) -> list[date]:
    """获取日期范围内的所有交易日"""
    days = []
    current = start
    while current <= end:
        if is_trading_day(current):
            days.append(current)
        current += timedelta(days=1)
    return days


def seconds_to_next_trading_session() -> Optional[int]:
    """返回距离下一个交易时段开始的秒数（None 表示当前在交易时段）"""
    now = datetime.now()
    if is_trading_time(now):
        return None

    today = now.date()
    t = now.time()

    if is_trading_day(today):
        # 今天是交易日，检查是否在早盘前
        if t < TRADING_MORNING_START:
            next_session = datetime.combine(today, TRADING_MORNING_START)
            return int((next_session - now).total_seconds())
        # 午休
        if TRADING_MORNING_END < t < TRADING_AFTERNOON_START:
            next_session = datetime.combine(today, TRADING_AFTERNOON_START)
            return int((next_session - now).total_seconds())

    # 今天没有交易时段了，等下一个交易日
    next_day = get_next_trading_day(today)
    next_session = datetime.combine(next_day, TRADING_MORNING_START)
    return int((next_session - now).total_seconds())
