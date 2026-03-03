"""实盘交易 - easytrader 东方财富封装（Windows only）"""
from __future__ import annotations

import time
from typing import Optional

from src.config.settings import settings
from src.execution.base import BaseTrader, Order, OrderResult, Portfolio, PositionInfo
from src.utils.logger import get_logger
from src.utils.stock_utils import get_exchange, normalize_symbol

logger = get_logger(__name__)


class LiveTrader(BaseTrader):
    """
    东方财富实盘交易接口

    依赖 easytrader 库，需要：
    1. Windows 系统
    2. 东方财富客户端已登录
    3. 配置 EasyTraderConfig
    """

    def __init__(self):
        self._client = None
        self._connected = False
        cfg = settings.easytrader
        self._user = cfg.user
        self._password = cfg.password
        self._comm_password = cfg.comm_password

    def connect(self) -> bool:
        """连接东方财富客户端"""
        try:
            import easytrader
            self._client = easytrader.use("eastmoney")
            self._client.connect(
                user=self._user,
                password=self._password,
                comm_password=self._comm_password,
            )
            self._connected = True
            logger.info("东方财富客户端连接成功")
            return True
        except ImportError:
            logger.error("easytrader 未安装，无法使用实盘交易")
            return False
        except Exception as e:
            logger.error("连接东方财富客户端失败", error=str(e))
            self._connected = False
            return False

    def _ensure_connected(self) -> bool:
        if not self._connected or self._client is None:
            return self.connect()
        return True

    def get_portfolio(self) -> Portfolio:
        """从券商获取持仓和资金信息"""
        if not self._ensure_connected():
            raise ConnectionError("未连接到东方财富客户端")

        try:
            balance = self._client.balance
            positions_raw = self._client.position

            cash = float(balance.get("可用资金", 0))
            initial_capital = float(balance.get("资产", cash))

            positions: dict[str, PositionInfo] = {}
            for row in positions_raw:
                symbol = normalize_symbol(str(row.get("证券代码", "")))
                if not symbol:
                    continue
                qty = int(row.get("股票余额", 0))
                avail = int(row.get("可用余额", 0))
                avg_cost = float(row.get("成本价", 0))
                curr_price = float(row.get("当前价", avg_cost))
                name = str(row.get("证券名称", symbol))

                positions[symbol] = PositionInfo(
                    symbol=symbol,
                    name=name,
                    quantity=qty,
                    available_quantity=avail,
                    avg_cost=avg_cost,
                    current_price=curr_price,
                )

            return Portfolio(
                cash=cash,
                initial_capital=initial_capital,
                positions=positions,
            )
        except Exception as e:
            logger.error("获取持仓信息失败", error=str(e))
            raise

    def get_current_price(self, symbol: str) -> Optional[float]:
        """获取实时价格（通过 AKShare）"""
        try:
            from src.data.providers.akshare_provider import get_provider
            provider = get_provider()
            df = provider.get_realtime_quote([symbol])
            if not df.empty:
                return float(df.iloc[0]["price"])
        except Exception as e:
            logger.warning("获取实时价格失败", symbol=symbol, error=str(e))
        return None

    def place_order(self, order: Order) -> OrderResult:
        """向券商发送订单"""
        if not self._ensure_connected():
            return OrderResult(
                success=False,
                symbol=order.symbol,
                action=order.action,
                quantity=order.quantity,
                error_message="未连接到东方财富客户端",
            )

        symbol = normalize_symbol(order.symbol)
        action = order.action.upper()

        # 获取价格
        price = order.price or self.get_current_price(symbol)
        if not price:
            return OrderResult(
                success=False,
                symbol=symbol,
                action=action,
                quantity=order.quantity,
                error_message=f"无法获取 {symbol} 价格",
            )

        max_retries = 3
        for attempt in range(max_retries):
            try:
                if action == "BUY":
                    result = self._client.buy(
                        security=symbol,
                        price=round(price, 2),
                        amount=order.quantity,
                    )
                else:
                    result = self._client.sell(
                        security=symbol,
                        price=round(price, 2),
                        amount=order.quantity,
                    )

                order_id = str(result.get("entrust_no", ""))
                amount = price * order.quantity
                commission = amount * settings.trading.commission_rate

                logger.info(
                    "实盘订单提交成功",
                    symbol=symbol,
                    action=action,
                    quantity=order.quantity,
                    price=price,
                    order_id=order_id,
                )

                return OrderResult(
                    success=True,
                    order_id=order_id,
                    symbol=symbol,
                    action=action,
                    quantity=order.quantity,
                    filled_quantity=order.quantity,
                    price=price,
                    amount=amount,
                    commission=commission,
                    stamp_tax=amount * settings.trading.stamp_tax_rate if action == "SELL" else 0,
                    total_cost=amount + commission,
                )

            except Exception as e:
                logger.warning(
                    "订单提交失败，重试",
                    symbol=symbol,
                    attempt=attempt + 1,
                    error=str(e),
                )
                if attempt < max_retries - 1:
                    time.sleep(2)
                    self._connected = False  # 强制重连
                else:
                    return OrderResult(
                        success=False,
                        symbol=symbol,
                        action=action,
                        quantity=order.quantity,
                        error_message=f"订单提交失败（已重试 {max_retries} 次）: {str(e)}",
                    )

        return OrderResult(success=False, symbol=symbol, action=action, quantity=order.quantity)

    def cancel_order(self, order_id: str) -> bool:
        """撤单"""
        if not self._ensure_connected():
            return False
        try:
            self._client.cancel_entrust(order_id)
            logger.info("撤单成功", order_id=order_id)
            return True
        except Exception as e:
            logger.error("撤单失败", order_id=order_id, error=str(e))
            return False
