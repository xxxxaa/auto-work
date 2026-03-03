"""LLM Prompt 模板"""
from langchain_core.prompts import ChatPromptTemplate, SystemMessagePromptTemplate, HumanMessagePromptTemplate

# ---- 市场分析 Prompt ----
MARKET_ANALYST_SYSTEM = """你是一位专业的 A 股市场分析师，擅长结合技术分析和基本面分析。
分析时要客观、理性，避免情绪化判断。重点关注：
1. 技术形态（均线、MACD、RSI、KDJ、布林带）
2. 量价关系（成交量、换手率）
3. 近期价格动量
4. 市场情绪
请用中文回答，简洁专业。"""

MARKET_ANALYST_HUMAN = """请分析以下股票的市场状况：

**股票**: {name}（{symbol}）
**当前价格**: {current_price}

**技术指标**:
{indicators_text}

**近5日K线**:
{kline_text}

**市场情绪**:
- 今日上涨家数: {rising} / 下跌家数: {falling}
- 涨停: {limit_up} / 跌停: {limit_down}

**近期新闻摘要**:
{news_text}

请从以下角度进行分析：
1. 当前技术形态判断（看涨/看跌/震荡）
2. 关键支撑/阻力位
3. 量价配合情况
4. 主要风险点
5. 综合市场情绪影响

分析报告（200字以内）："""

market_analyst_prompt = ChatPromptTemplate.from_messages([
    SystemMessagePromptTemplate.from_template(MARKET_ANALYST_SYSTEM),
    HumanMessagePromptTemplate.from_template(MARKET_ANALYST_HUMAN),
])

# ---- 信号生成 Prompt ----
SIGNAL_GENERATOR_SYSTEM = """你是一位 A 股量化交易信号生成器。
你的任务是基于市场分析，生成精准的交易信号。
必须以 JSON 格式返回结果，不要有任何额外文字。"""

SIGNAL_GENERATOR_HUMAN = """基于以下市场分析，生成交易信号：

**股票**: {name}（{symbol}）
**当前价格**: {current_price}

**技术指标摘要**:
- RSI: {rsi}（超卖<30，超买>70）
- MACD: {macd_hist}（正值看涨）
- 均线排列: {ma_arrangement}
- 布林带位置: 价格在 {bb_lower} ~ {bb_upper} 之间
- 量比: {vol_ratio}（>1.5 为放量）
- 5日涨幅: {mom5:.1%}

**市场分析**:
{analysis}

**当前持仓**: {current_position}

**策略参数**:
- RSI 超卖阈值: {rsi_oversold}
- RSI 超买阈值: {rsi_overbought}
- 最低置信度: {min_confidence}

请生成交易信号，返回 JSON 格式：
{{
  "action": "BUY" | "SELL" | "HOLD",
  "confidence": 0.0-1.0,
  "stop_loss": 止损价格（数字）,
  "take_profit": 止盈价格（数字）,
  "reasoning": "决策理由（50字以内）",
  "risk_level": "low" | "medium" | "high"
}}"""

signal_generator_prompt = ChatPromptTemplate.from_messages([
    SystemMessagePromptTemplate.from_template(SIGNAL_GENERATOR_SYSTEM),
    HumanMessagePromptTemplate.from_template(SIGNAL_GENERATOR_HUMAN),
])

# ---- 报告生成 Prompt ----
REPORTER_SYSTEM = """你是一位量化交易系统的报告生成器。
请用简洁专业的中文生成本次运行摘要。"""

REPORTER_HUMAN = """请生成本次 Agent 运行摘要：

**运行信息**:
- 分析股票: {symbols}
- 生成信号: {signals_count} 个
- 执行订单: {orders_count} 个

**信号详情**:
{signals_detail}

**交易执行**:
{trades_detail}

**当前组合状态**:
- 总资产: {total_assets:.2f}
- 现金: {cash:.2f}
- 持仓市值: {market_value:.2f}
- 今日盈亏: {daily_pnl:.2f}（{daily_pnl_pct:.2%}）

请生成运行摘要（100字以内），重点说明：做了什么决策、为什么、预期结果。"""

reporter_prompt = ChatPromptTemplate.from_messages([
    SystemMessagePromptTemplate.from_template(REPORTER_SYSTEM),
    HumanMessagePromptTemplate.from_template(REPORTER_HUMAN),
])
