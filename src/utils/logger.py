"""structlog 日志配置"""
import logging
import sys
from functools import lru_cache

import structlog


def configure_logging(log_level: str = "INFO") -> None:
    """配置 structlog 和 stdlib logging"""
    level = getattr(logging, log_level.upper(), logging.INFO)

    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=level,
    )

    # Use colors only when colorama is available (required on Windows)
    try:
        import colorama
        colorama.init()
        colors = True
    except ImportError:
        colors = False

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.stdlib.add_log_level,
            structlog.processors.TimeStamper(fmt="%Y-%m-%d %H:%M:%S", utc=False),
            structlog.dev.ConsoleRenderer(colors=colors),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=False,
    )


@lru_cache(maxsize=None)
def get_logger(name: str) -> structlog.BoundLogger:
    """获取命名 logger"""
    return structlog.get_logger(name)


# 初始化（导入时执行）
try:
    from src.config.settings import settings
    configure_logging(settings.log_level)
except Exception:
    configure_logging("INFO")
