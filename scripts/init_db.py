#!/usr/bin/env python
"""数据库初始化脚本"""
import sys
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.database.session import init_db
from src.utils.logger import get_logger

logger = get_logger(__name__)


def main():
    logger.info("开始初始化数据库...")
    try:
        init_db()
        logger.info("数据库初始化完成")
    except Exception as e:
        logger.error("数据库初始化失败", error=str(e))
        sys.exit(1)


if __name__ == "__main__":
    main()
