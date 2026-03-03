"""配置加载器 - YAML + .env 合并，支持环境变量覆盖"""
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

from .schema import AppSettings

# 项目根目录
ROOT_DIR = Path(__file__).parent.parent.parent


def _load_yaml(path: Path) -> dict:
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {}


def _deep_merge(base: dict, override: dict) -> dict:
    """深度合并两个字典"""
    result = base.copy()
    for k, v in override.items():
        if k in result and isinstance(result[k], dict) and isinstance(v, dict):
            result[k] = _deep_merge(result[k], v)
        else:
            result[k] = v
    return result


def _flatten_env_overrides(prefix: str = "") -> dict:
    """
    从环境变量中提取配置覆盖。
    支持格式：RISK__STOP_LOSS_PCT=0.05 → {"risk": {"stop_loss_pct": 0.05}}
    """
    result: dict[str, Any] = {}
    for key, value in os.environ.items():
        if "__" not in key:
            continue
        parts = key.lower().split("__")
        node = result
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        # 尝试类型转换
        final_key = parts[-1]
        node[final_key] = _cast_value(value)
    return result


def _cast_value(value: str) -> Any:
    """将字符串环境变量值转换为合适的 Python 类型"""
    if value.lower() in ("true", "yes", "1"):
        return True
    if value.lower() in ("false", "no", "0"):
        return False
    try:
        return int(value)
    except ValueError:
        pass
    try:
        return float(value)
    except ValueError:
        pass
    return value


def _load_raw_config() -> dict:
    """加载并合并所有配置源"""
    # 加载 .env 文件
    load_dotenv(ROOT_DIR / ".env")

    # 读取基础 YAML 配置
    raw: dict = {}
    for yaml_file in ["default.yaml", "risk.yaml", "trading.yaml"]:
        data = _load_yaml(ROOT_DIR / "config" / yaml_file)
        raw = _deep_merge(raw, data)

    # 读取 LLM 配置（根据 LLM__PROVIDER 环境变量选择）
    llm_provider = os.getenv("LLM__PROVIDER", raw.get("llm", {}).get("provider", "openai"))
    llm_config_file = ROOT_DIR / "config" / "llm" / f"{llm_provider}.yaml"
    llm_data = _load_yaml(llm_config_file)
    raw = _deep_merge(raw, llm_data)

    # 读取策略配置（默认 momentum）
    strategy_name = os.getenv("STRATEGY__NAME", raw.get("strategy", {}).get("name", "momentum"))
    strategy_config_file = ROOT_DIR / "config" / "strategy" / f"{strategy_name}.yaml"
    strategy_data = _load_yaml(strategy_config_file)
    raw = _deep_merge(raw, strategy_data)

    # 环境变量覆盖（最高优先级）
    env_overrides = _flatten_env_overrides()
    raw = _deep_merge(raw, env_overrides)

    return raw


@lru_cache(maxsize=1)
def get_settings() -> AppSettings:
    """获取全局配置单例"""
    raw = _load_raw_config()
    return AppSettings.model_validate(raw)


# 全局单例
settings = get_settings()


def reload_settings() -> AppSettings:
    """重新加载配置（清除缓存）"""
    get_settings.cache_clear()
    global settings
    settings = get_settings()
    return settings
