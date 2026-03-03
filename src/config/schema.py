"""Pydantic v2 配置 Schema 定义"""
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator


class LLMConfig(BaseModel):
    provider: Literal["openai", "claude", "ollama", "deepseek"] = "openai"
    model: str = "gpt-4o-mini"
    temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    max_tokens: int = Field(default=2000, ge=100, le=32000)
    request_timeout: int = Field(default=60, ge=10)
    max_retries: int = Field(default=3, ge=0)
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:14b"
    deepseek_api_key: Optional[str] = None
    deepseek_base_url: str = "https://api.deepseek.com"


class RiskConfig(BaseModel):
    stop_loss_pct: float = Field(default=0.05, ge=0.01, le=0.5)
    take_profit_pct: float = Field(default=0.15, ge=0.01, le=1.0)
    max_drawdown_pct: float = Field(default=0.15, ge=0.01, le=0.5)
    daily_loss_limit_pct: float = Field(default=0.03, ge=0.001, le=0.2)
    max_single_stock_pct: float = Field(default=0.30, ge=0.01, le=1.0)
    max_positions: int = Field(default=10, ge=1, le=100)
    min_confidence: float = Field(default=0.6, ge=0.0, le=1.0)
    allow_limit_price_trade: bool = False


class TradingConfig(BaseModel):
    mode: Literal["paper", "live"] = "paper"
    initial_capital: float = Field(default=100000.0, ge=10000.0)
    max_position_size: float = Field(default=0.30, ge=0.01, le=1.0)
    commission_rate: float = Field(default=0.0003, ge=0.0, le=0.01)
    stamp_tax_rate: float = Field(default=0.001, ge=0.0, le=0.01)
    transfer_fee_rate: float = Field(default=0.00001, ge=0.0)
    min_lot_size: int = Field(default=100, ge=1)
    watchlist: list[str] = Field(default_factory=list)

    @field_validator("watchlist", mode="before")
    @classmethod
    def validate_watchlist(cls, v):
        if isinstance(v, str):
            return [s.strip() for s in v.split(",") if s.strip()]
        return v or []


class DatabaseConfig(BaseModel):
    url: str = "sqlite:///./data/db/trading.db"
    echo: bool = False


class SchedulerConfig(BaseModel):
    enabled: bool = True
    morning_scan_cron: str = "30 9 * * 1-5"
    afternoon_scan_cron: str = "0 14 * * 1-5"
    report_cron: str = "30 15 * * 1-5"


class EasyTraderConfig(BaseModel):
    user: Optional[str] = None
    password: Optional[str] = None
    comm_password: Optional[str] = None
    host: str = "127.0.0.1"
    port: int = 1430


class StrategyConfig(BaseModel):
    name: str = "momentum"
    enabled: bool = True
    # Momentum
    rsi_period: int = 14
    rsi_oversold: float = 30.0
    rsi_overbought: float = 70.0
    macd_fast: int = 12
    macd_slow: int = 26
    macd_signal: int = 9
    volume_ratio_threshold: float = 1.5
    momentum_period: int = 20
    min_volume: int = 5000
    # Mean reversion
    bb_period: int = 20
    bb_std: float = 2.0
    ma_short: int = 5
    ma_long: int = 20
    zscore_entry: float = 2.0
    zscore_exit: float = 0.5
    lookback_period: int = 60


class AppSettings(BaseModel):
    llm: LLMConfig = Field(default_factory=LLMConfig)
    risk: RiskConfig = Field(default_factory=RiskConfig)
    trading: TradingConfig = Field(default_factory=TradingConfig)
    database: DatabaseConfig = Field(default_factory=DatabaseConfig)
    scheduler: SchedulerConfig = Field(default_factory=SchedulerConfig)
    easytrader: EasyTraderConfig = Field(default_factory=EasyTraderConfig)
    strategy: StrategyConfig = Field(default_factory=StrategyConfig)
    log_level: str = "INFO"
    debug: bool = False
