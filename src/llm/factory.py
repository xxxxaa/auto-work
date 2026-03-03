"""LLM 工厂 - 统一创建 OpenAI / Claude / Ollama / DeepSeek 模型实例"""
from __future__ import annotations

import os
from functools import lru_cache
from typing import Union

from src.config.settings import settings
from src.utils.logger import get_logger

logger = get_logger(__name__)

ChatModel = Union["ChatOpenAI", "ChatAnthropic", "ChatOllama"]


def create_llm(
    provider: str = None,
    model: str = None,
    temperature: float = None,
    max_tokens: int = None,
    streaming: bool = False,
) -> ChatModel:
    """
    创建 LLM 实例

    Args:
        provider: openai | claude | ollama | deepseek（None 使用配置文件值）
        model: 模型名称
        temperature: 采样温度
        max_tokens: 最大 token 数
        streaming: 是否流式输出

    Returns:
        LangChain chat model 实例
    """
    cfg = settings.llm
    provider = provider or cfg.provider
    model = model or cfg.model
    temperature = temperature if temperature is not None else cfg.temperature
    max_tokens = max_tokens or cfg.max_tokens

    logger.debug("创建 LLM", provider=provider, model=model)

    if provider == "openai":
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=cfg.request_timeout,
            max_retries=cfg.max_retries,
            streaming=streaming,
        )

    elif provider == "claude":
        from langchain_anthropic import ChatAnthropic
        return ChatAnthropic(
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=cfg.request_timeout,
            max_retries=cfg.max_retries,
            streaming=streaming,
        )

    elif provider == "ollama":
        from langchain_ollama import ChatOllama
        return ChatOllama(
            model=cfg.ollama_model if model == cfg.model else model,
            base_url=cfg.ollama_base_url,
            temperature=temperature,
            num_predict=max_tokens,
        )

    elif provider == "deepseek":
        # DeepSeek 兼容 OpenAI 接口，直接用 ChatOpenAI 指定 base_url
        from langchain_openai import ChatOpenAI
        api_key = (
            cfg.deepseek_api_key
            or os.getenv("DEEPSEEK_API_KEY")
            or os.getenv("OPENAI_API_KEY")
        )
        return ChatOpenAI(
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=cfg.request_timeout,
            max_retries=cfg.max_retries,
            streaming=streaming,
            api_key=api_key,
            base_url=cfg.deepseek_base_url,
        )

    else:
        raise ValueError(f"不支持的 LLM 提供者: {provider}（可选: openai | claude | ollama | deepseek）")


@lru_cache(maxsize=4)
def get_default_llm() -> ChatModel:
    """获取默认 LLM 单例"""
    return create_llm()


def get_fast_llm() -> ChatModel:
    """获取快速（低成本）LLM"""
    cfg = settings.llm
    if cfg.provider == "openai":
        return create_llm(model="gpt-4o-mini")
    elif cfg.provider == "claude":
        return create_llm(model="claude-3-5-haiku-20241022")
    elif cfg.provider == "deepseek":
        return create_llm(provider="deepseek", model="deepseek-chat")
    return get_default_llm()
