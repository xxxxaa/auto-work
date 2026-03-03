#!/usr/bin/env python
"""A股 AI Agent 量化交易系统 - 主入口"""
import argparse
import sys
import uuid
from pathlib import Path

# 确保项目根目录在 Python 路径中
ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))


def parse_args():
    parser = argparse.ArgumentParser(
        description="A股 AI Agent 量化交易系统",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
运行模式:
  python main.py --mode once              一次性运行 Agent 工作流
  python main.py --mode scheduler         启动调度器（定时运行）
  python main.py --mode ui                启动 Streamlit Web UI
  python main.py --mode init-db           初始化数据库
  python main.py --mode backtest          运行回测
        """,
    )
    parser.add_argument(
        "--mode",
        choices=["once", "scheduler", "ui", "init-db", "backtest"],
        default="once",
        help="运行模式（默认: once）",
    )
    parser.add_argument(
        "--symbols",
        nargs="+",
        help="指定分析的股票代码（覆盖 watchlist）",
    )
    parser.add_argument(
        "--trigger",
        default="manual",
        help="触发来源标识（默认: manual）",
    )
    parser.add_argument(
        "--start-date",
        help="回测开始日期 YYYYMMDD",
    )
    parser.add_argument(
        "--end-date",
        help="回测结束日期 YYYYMMDD",
    )
    return parser.parse_args()


def run_once(symbols=None, trigger="manual"):
    """运行一次 Agent 工作流"""
    from src.utils.logger import get_logger, configure_logging
    from src.config.settings import settings

    configure_logging(settings.log_level)
    logger = get_logger("main")

    logger.info("启动 Agent 工作流", mode=settings.trading.mode)

    from src.agent.graph import run_agent
    final_state = run_agent(
        symbols=symbols,
        trigger=trigger,
        run_id=str(uuid.uuid4()),
    )

    if final_state.get("error"):
        logger.error("工作流异常结束", error=final_state["error"])
        sys.exit(1)

    summary = final_state.get("summary", "")
    logger.info("工作流完成", summary=summary)
    print(f"\n运行摘要: {summary}")

    # 打印持仓信息
    portfolio = final_state.get("portfolio")
    if portfolio:
        print(f"\n资产状态:")
        print(f"  总资产: {portfolio.total_assets:,.2f}")
        print(f"  现金:   {portfolio.cash:,.2f}")
        print(f"  市值:   {portfolio.market_value:,.2f}")
        print(f"  盈亏:   {portfolio.total_pnl:+,.2f} ({portfolio.total_pnl_pct:+.2%})")

        if portfolio.positions:
            print(f"\n持仓明细:")
            for sym, pos in portfolio.positions.items():
                print(
                    f"  {sym}: {pos.quantity}股 @{pos.avg_cost:.2f} "
                    f"现价{pos.current_price:.2f} "
                    f"盈亏{pos.unrealized_pnl_pct:+.2%}"
                )


def run_scheduler(symbols=None):
    """启动定时调度器"""
    import time
    from src.utils.logger import get_logger, configure_logging
    from src.config.settings import settings

    configure_logging(settings.log_level)
    logger = get_logger("main")

    logger.info("启动调度器")

    def agent_func(trigger: str, run_id: str):
        from src.agent.graph import run_agent
        run_agent(symbols=symbols, trigger=trigger, run_id=run_id)

    from src.scheduler.jobs import start_scheduler, stop_scheduler
    start_scheduler(agent_func)

    logger.info("调度器运行中，按 Ctrl+C 停止...")
    try:
        while True:
            time.sleep(60)
    except KeyboardInterrupt:
        logger.info("收到停止信号")
        stop_scheduler()


def run_ui():
    """启动 Streamlit UI"""
    import subprocess
    ui_path = ROOT / "ui" / "app.py"
    subprocess.run([sys.executable, "-m", "streamlit", "run", str(ui_path)], check=True)


def run_init_db():
    """初始化数据库"""
    from src.database.session import init_db
    from src.utils.logger import get_logger, configure_logging
    configure_logging("INFO")
    logger = get_logger("main")
    logger.info("初始化数据库...")
    init_db()
    logger.info("数据库初始化完成")


def run_backtest(start_date=None, end_date=None, symbols=None):
    """运行回测"""
    from datetime import datetime, timedelta
    from src.utils.logger import get_logger, configure_logging
    from src.config.settings import settings

    configure_logging(settings.log_level)
    logger = get_logger("main")

    if not start_date:
        start_date = (datetime.now() - timedelta(days=365)).strftime("%Y%m%d")
    if not end_date:
        end_date = datetime.now().strftime("%Y%m%d")
    if not symbols:
        symbols = settings.trading.watchlist[:3]  # 默认取前3只

    logger.info("运行回测", symbols=symbols, start=start_date, end=end_date)

    from src.backtest.engine import get_backtest_engine
    engine = get_backtest_engine()
    result = engine.run(
        symbols=symbols,
        start_date=start_date,
        end_date=end_date,
        initial_capital=settings.trading.initial_capital,
    )

    if "error" in result:
        print(f"回测失败: {result['error']}")
        sys.exit(1)

    print("\n===== 回测结果 =====")
    print(f"区间: {start_date} ~ {end_date}")
    print(f"标的: {', '.join(symbols)}")
    print(f"初始资金: {result.get('initial_capital', 0):,.2f}")
    print(f"最终资金: {result.get('final_capital', 0):,.2f}")
    print(f"总收益率: {result.get('total_return', 0):+.2%}")
    print(f"年化收益: {result.get('annual_return', 0):+.2%}")
    print(f"Sharpe:   {result.get('sharpe_ratio', 0):.3f}")
    print(f"最大回撤: {result.get('max_drawdown', 0):.2%}")
    print(f"胜率:     {result.get('win_rate', 0):.1%}")
    print(f"总交易次数: {result.get('total_trades', 0)}")


def main():
    args = parse_args()

    # 确保数据目录存在
    for d in ["data/db", "data/chroma", "logs"]:
        Path(d).mkdir(parents=True, exist_ok=True)

    if args.mode == "init-db":
        run_init_db()
    elif args.mode == "once":
        run_once(symbols=args.symbols, trigger=args.trigger)
    elif args.mode == "scheduler":
        run_scheduler(symbols=args.symbols)
    elif args.mode == "ui":
        run_ui()
    elif args.mode == "backtest":
        run_backtest(
            start_date=args.start_date,
            end_date=args.end_date,
            symbols=args.symbols,
        )


if __name__ == "__main__":
    main()
