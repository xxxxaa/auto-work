"""APScheduler 定时任务"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Callable, Optional

from src.config.settings import settings
from src.scheduler.market_calendar import is_trading_day
from src.utils.logger import get_logger

if TYPE_CHECKING:
    from apscheduler.schedulers.background import BackgroundScheduler

logger = get_logger(__name__)

_scheduler: Optional["BackgroundScheduler"] = None


def _parse_cron(cron_str: str) -> dict:
    """解析 cron 表达式为 APScheduler kwargs"""
    parts = cron_str.strip().split()
    if len(parts) != 5:
        raise ValueError(f"无效的 cron 表达式: {cron_str}")
    minute, hour, day, month, day_of_week = parts
    return {
        "minute": minute,
        "hour": hour,
        "day": day,
        "month": month,
        "day_of_week": day_of_week,
    }


def create_scheduler(run_agent_func: Callable) -> "BackgroundScheduler":
    """
    创建并配置定时任务调度器

    Args:
        run_agent_func: Agent 主运行函数（接受 trigger 参数）
    """
    from apscheduler.schedulers.background import BackgroundScheduler
    from apscheduler.executors.pool import ThreadPoolExecutor

    executors = {"default": ThreadPoolExecutor(2)}
    job_defaults = {"coalesce": True, "max_instances": 1, "misfire_grace_time": 300}

    scheduler = BackgroundScheduler(
        executors=executors,
        job_defaults=job_defaults,
        timezone="Asia/Shanghai",
    )

    def _safe_run(trigger: str):
        """带交易日检查的安全运行包装"""
        if not is_trading_day():
            logger.info("非交易日，跳过任务", trigger=trigger)
            return
        run_id = str(uuid.uuid4())
        logger.info("定时任务触发", trigger=trigger, run_id=run_id)
        try:
            run_agent_func(trigger=trigger, run_id=run_id)
        except Exception as e:
            logger.error("定时任务执行失败", trigger=trigger, error=str(e))

    cfg = settings.scheduler

    # 早盘扫描
    morning_cron = _parse_cron(cfg.morning_scan_cron)
    scheduler.add_job(
        _safe_run,
        "cron",
        id="morning_scan",
        name="早盘行情扫描",
        kwargs={"trigger": "morning_scan"},
        **morning_cron,
    )

    # 午后扫描
    afternoon_cron = _parse_cron(cfg.afternoon_scan_cron)
    scheduler.add_job(
        _safe_run,
        "cron",
        id="afternoon_scan",
        name="午后行情扫描",
        kwargs={"trigger": "afternoon_scan"},
        **afternoon_cron,
    )

    # 收盘报告
    report_cron = _parse_cron(cfg.report_cron)
    scheduler.add_job(
        _safe_run,
        "cron",
        id="closing_report",
        name="收盘报告",
        kwargs={"trigger": "closing_report"},
        **report_cron,
    )

    global _scheduler
    _scheduler = scheduler
    return scheduler


def get_scheduler() -> Optional["BackgroundScheduler"]:
    return _scheduler


def start_scheduler(run_agent_func: Callable) -> None:
    """启动调度器"""
    if not settings.scheduler.enabled:
        logger.info("调度器已禁用")
        return

    scheduler = create_scheduler(run_agent_func)
    scheduler.start()
    logger.info("调度器已启动", jobs=[j.name for j in scheduler.get_jobs()])


def stop_scheduler() -> None:
    """停止调度器"""
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("调度器已停止")
