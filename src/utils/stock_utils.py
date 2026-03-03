"""股票代码处理工具"""
from __future__ import annotations

import re


def normalize_symbol(symbol: str) -> str:
    """
    标准化股票代码（去除前缀，保留6位数字）

    Examples:
        sh600519 → 600519
        SZ000001 → 000001
        600519.SH → 600519
    """
    if not symbol:
        return symbol
    # 去除常见前缀/后缀
    symbol = symbol.strip().upper()
    symbol = re.sub(r"^(SH|SZ|BJ|HK)", "", symbol)
    symbol = re.sub(r"\.(SH|SZ|BJ|HK|SS|OF)$", "", symbol)
    # 只保留数字
    digits = re.sub(r"\D", "", symbol)
    return digits.zfill(6) if digits else symbol


def get_exchange(symbol: str) -> str:
    """
    根据股票代码判断交易所

    Returns:
        "SH" | "SZ" | "BJ" | "UNKNOWN"
    """
    code = normalize_symbol(symbol)
    if not code or not code.isdigit():
        return "UNKNOWN"

    prefix = code[:3]
    # 上交所
    if code.startswith(("60", "68", "900")):
        return "SH"
    # 深交所
    if code.startswith(("00", "30", "002")):
        return "SZ"
    # 北交所
    if code.startswith(("43", "83", "87", "88")):
        return "BJ"
    return "UNKNOWN"


def get_full_symbol(symbol: str) -> str:
    """获取带交易所后缀的完整代码，如 600519.SH"""
    code = normalize_symbol(symbol)
    exchange = get_exchange(code)
    if exchange == "UNKNOWN":
        return code
    return f"{code}.{exchange}"


def format_amount(amount: float) -> str:
    """格式化金额显示"""
    if amount >= 1e8:
        return f"{amount / 1e8:.2f}亿"
    if amount >= 1e4:
        return f"{amount / 1e4:.2f}万"
    return f"{amount:.2f}"


def calc_price_limit(pre_close: float, is_st: bool = False) -> tuple[float, float]:
    """
    计算涨跌停价格

    Returns:
        (limit_up_price, limit_down_price)
    """
    rate = 0.05 if is_st else 0.10
    limit_up = round(pre_close * (1 + rate), 2)
    limit_down = round(pre_close * (1 - rate), 2)
    return limit_up, limit_down


def round_to_lot(quantity: int, lot_size: int = 100) -> int:
    """将数量向下取整到最小交易单位"""
    return (quantity // lot_size) * lot_size


def is_valid_symbol(symbol: str) -> bool:
    """验证是否为有效的 A 股代码"""
    code = normalize_symbol(symbol)
    return bool(code and code.isdigit() and len(code) == 6)
