"""SQLAlchemy ORM 模型定义"""
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Column, DateTime, Float, Integer, JSON, String, Text, Boolean,
    ForeignKey, Index
)
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


class Trade(Base):
    """交易记录"""
    __tablename__ = "trades"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    symbol = Column(String(10), nullable=False, index=True)
    action = Column(String(10), nullable=False)          # BUY | SELL
    quantity = Column(Integer, nullable=False)
    price = Column(Float, nullable=False)
    amount = Column(Float, nullable=False)               # 成交金额
    commission = Column(Float, default=0.0)              # 手续费
    stamp_tax = Column(Float, default=0.0)               # 印花税
    total_cost = Column(Float, nullable=False)           # 总费用（含税费）
    mode = Column(String(10), default="paper")           # paper | live
    status = Column(String(20), default="filled")        # filled | partial | failed
    order_id = Column(String(50), nullable=True)         # 券商订单号
    run_id = Column(String(36), nullable=True, index=True)  # Agent 运行 ID
    signal_id = Column(String(36), ForeignKey("signals.id"), nullable=True)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    signal = relationship("Signal", back_populates="trades")

    __table_args__ = (
        Index("ix_trades_symbol_created", "symbol", "created_at"),
    )


class Position(Base):
    """持仓记录"""
    __tablename__ = "positions"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    symbol = Column(String(10), nullable=False, unique=True, index=True)
    name = Column(String(50), nullable=True)
    quantity = Column(Integer, nullable=False, default=0)
    available_quantity = Column(Integer, nullable=False, default=0)  # T+1 可用
    avg_cost = Column(Float, nullable=False)              # 平均成本
    current_price = Column(Float, nullable=True)
    market_value = Column(Float, nullable=True)           # 市值
    unrealized_pnl = Column(Float, default=0.0)           # 未实现盈亏
    unrealized_pnl_pct = Column(Float, default=0.0)       # 未实现盈亏%
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)


class Signal(Base):
    """交易信号"""
    __tablename__ = "signals"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    run_id = Column(String(36), nullable=True, index=True)
    symbol = Column(String(10), nullable=False, index=True)
    action = Column(String(10), nullable=False)           # BUY | SELL | HOLD
    confidence = Column(Float, nullable=False)            # 0-1 置信度
    price_target = Column(Float, nullable=True)           # 目标价
    stop_loss = Column(Float, nullable=True)              # 止损价
    take_profit = Column(Float, nullable=True)            # 止盈价
    reasoning = Column(Text, nullable=True)               # LLM 推理文本
    indicators = Column(JSON, nullable=True)              # 技术指标快照
    risk_check_passed = Column(Boolean, default=True)
    risk_violations = Column(JSON, nullable=True)
    executed = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    trades = relationship("Trade", back_populates="signal")

    __table_args__ = (
        Index("ix_signals_symbol_created", "symbol", "created_at"),
    )


class PortfolioSnapshot(Base):
    """投资组合快照（每日/每次运行）"""
    __tablename__ = "portfolio_snapshots"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    run_id = Column(String(36), nullable=True, index=True)
    total_assets = Column(Float, nullable=False)          # 总资产
    cash = Column(Float, nullable=False)                  # 现金
    market_value = Column(Float, nullable=False)          # 持仓市值
    total_pnl = Column(Float, default=0.0)                # 总盈亏
    total_pnl_pct = Column(Float, default=0.0)            # 总盈亏%
    daily_pnl = Column(Float, default=0.0)                # 日盈亏
    max_drawdown = Column(Float, default=0.0)             # 最大回撤
    positions_count = Column(Integer, default=0)
    positions_detail = Column(JSON, nullable=True)        # 持仓详情 JSON
    created_at = Column(DateTime, default=datetime.utcnow, index=True)


class BacktestResult(Base):
    """回测结果"""
    __tablename__ = "backtest_results"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(100), nullable=False)
    strategy = Column(String(50), nullable=False)
    symbols = Column(JSON, nullable=False)                # 回测标的列表
    start_date = Column(String(20), nullable=False)
    end_date = Column(String(20), nullable=False)
    initial_capital = Column(Float, nullable=False)
    final_capital = Column(Float, nullable=True)
    total_return = Column(Float, nullable=True)           # 总收益率
    annual_return = Column(Float, nullable=True)          # 年化收益率
    sharpe_ratio = Column(Float, nullable=True)
    max_drawdown = Column(Float, nullable=True)
    win_rate = Column(Float, nullable=True)
    total_trades = Column(Integer, nullable=True)
    profit_factor = Column(Float, nullable=True)
    params = Column(JSON, nullable=True)                  # 策略参数
    equity_curve = Column(JSON, nullable=True)            # 资产曲线数据
    trade_history = Column(JSON, nullable=True)           # 交易历史
    created_at = Column(DateTime, default=datetime.utcnow, index=True)


class AgentRunLog(Base):
    """Agent 运行日志"""
    __tablename__ = "agent_run_logs"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    run_id = Column(String(36), nullable=False, index=True, unique=True)
    mode = Column(String(10), default="paper")
    trigger = Column(String(20), default="manual")        # manual | scheduled
    status = Column(String(20), default="running")        # running | completed | failed
    symbols_analyzed = Column(JSON, nullable=True)
    signals_generated = Column(Integer, default=0)
    orders_executed = Column(Integer, default=0)
    error_message = Column(Text, nullable=True)
    summary = Column(Text, nullable=True)                 # LLM 生成的运行摘要
    duration_seconds = Column(Float, nullable=True)
    started_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)
