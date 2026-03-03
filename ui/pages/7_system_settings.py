"""系统设置页面 - LLM / 交易模式 / 通知配置"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import streamlit as st
import os

st.set_page_config(page_title="系统设置", page_icon="🔧", layout="wide")
st.title("系统设置")

from src.config.settings import settings, reload_settings

tab_llm, tab_db, tab_system = st.tabs(["LLM 配置", "数据库 & 调度", "系统信息"])

with tab_llm:
    st.subheader("LLM 配置")
    cfg = settings.llm

    col1, col2 = st.columns(2)

    with col1:
        _providers = ["openai", "claude", "ollama", "deepseek"]
        provider = st.selectbox("LLM 提供者", _providers,
                                 index=_providers.index(cfg.provider) if cfg.provider in _providers else 0)

        if provider == "openai":
            model = st.selectbox("模型", ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo"],
                                  index=0 if cfg.model not in ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo"] else
                                  ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo"].index(cfg.model))
            api_key = st.text_input("OpenAI API Key", type="password",
                                     value=os.getenv("OPENAI_API_KEY", ""))

        elif provider == "claude":
            model = st.selectbox(
                "模型",
                ["claude-opus-4-5", "claude-3-5-sonnet-20241022", "claude-3-5-haiku-20241022"],
                index=2,
            )
            api_key = st.text_input("Anthropic API Key", type="password",
                                     value=os.getenv("ANTHROPIC_API_KEY", ""))

        elif provider == "deepseek":
            model = st.selectbox("模型", ["deepseek-chat", "deepseek-reasoner"], index=0)
            api_key = st.text_input("DeepSeek API Key", type="password",
                                     value=os.getenv("DEEPSEEK_API_KEY", ""))

        else:  # ollama
            model = st.text_input("Ollama 模型", value=cfg.ollama_model)
            base_url = st.text_input("Ollama URL", value=cfg.ollama_base_url)
            api_key = None

    with col2:
        temperature = st.slider("Temperature", 0.0, 2.0, cfg.temperature, step=0.1)
        max_tokens = st.slider("Max Tokens", 500, 8000, cfg.max_tokens, step=100)
        request_timeout = st.number_input("超时（秒）", 10, 300, cfg.request_timeout)
        max_retries = st.number_input("最大重试次数", 0, 5, cfg.max_retries)

    if st.button("保存 LLM 配置", type="primary"):
        os.environ["LLM__PROVIDER"] = provider
        os.environ["LLM__MODEL"] = model
        os.environ["LLM__TEMPERATURE"] = str(temperature)
        os.environ["LLM__MAX_TOKENS"] = str(max_tokens)
        os.environ["LLM__REQUEST_TIMEOUT"] = str(request_timeout)
        os.environ["LLM__MAX_RETRIES"] = str(max_retries)
        if api_key and provider == "openai":
            os.environ["OPENAI_API_KEY"] = api_key
        elif api_key and provider == "claude":
            os.environ["ANTHROPIC_API_KEY"] = api_key
        elif api_key and provider == "deepseek":
            os.environ["DEEPSEEK_API_KEY"] = api_key
        if provider == "ollama" and "base_url" in dir():
            os.environ["LLM__OLLAMA_BASE_URL"] = base_url

        # 清除 LLM 缓存
        from src.llm.factory import get_default_llm
        get_default_llm.cache_clear()

        reload_settings()
        st.success("LLM 配置已保存！")

    # 连通性测试
    st.markdown("---")
    if st.button("测试 LLM 连通性"):
        with st.spinner("测试中..."):
            try:
                from src.llm.factory import create_llm
                test_llm = create_llm(provider=provider)
                response = test_llm.invoke("请回答：你是哪个 AI 模型？（一句话）")
                answer = response.content if hasattr(response, "content") else str(response)
                st.success(f"连通成功！回复: {answer[:100]}")
            except Exception as e:
                st.error(f"连接失败: {e}")

with tab_db:
    st.subheader("数据库")
    st.markdown(f"当前数据库: `{settings.database.url}`")

    col1, col2 = st.columns(2)
    with col1:
        if st.button("重新初始化数据库"):
            try:
                from src.database.session import init_db
                init_db()
                st.success("数据库初始化完成")
            except Exception as e:
                st.error(f"初始化失败: {e}")

    with col2:
        if st.button("清空交易数据", type="secondary"):
            if st.checkbox("确认清空（不可恢复）"):
                try:
                    from src.database.session import get_db
                    from src.database.models import Trade, Signal, PortfolioSnapshot, AgentRunLog
                    with get_db() as db:
                        db.query(Trade).delete()
                        db.query(Signal).delete()
                        db.query(PortfolioSnapshot).delete()
                        db.query(AgentRunLog).delete()
                    st.success("交易数据已清空")
                except Exception as e:
                    st.error(f"清空失败: {e}")

    st.markdown("---")
    st.subheader("调度器")
    sched_cfg = settings.scheduler
    st.markdown(f"- 早盘扫描: `{sched_cfg.morning_scan_cron}`")
    st.markdown(f"- 午后扫描: `{sched_cfg.afternoon_scan_cron}`")
    st.markdown(f"- 收盘报告: `{sched_cfg.report_cron}`")

    from src.scheduler.jobs import get_scheduler
    sched = get_scheduler()
    if sched and sched.running:
        st.success("调度器运行中")
        jobs = sched.get_jobs()
        for job in jobs:
            next_run = job.next_run_time
            st.markdown(f"  - {job.name}: 下次运行 {str(next_run)[:19] if next_run else '未知'}")
    else:
        st.info("调度器未启动（请通过 `python main.py --mode scheduler` 启动）")

with tab_system:
    st.subheader("系统信息")

    import platform
    import sys

    info = {
        "Python 版本": sys.version.split()[0],
        "操作系统": platform.system() + " " + platform.release(),
        "交易模式": settings.trading.mode,
        "LLM 提供者": settings.llm.provider,
        "LLM 模型": settings.llm.model,
        "Watchlist 数量": len(settings.trading.watchlist),
        "最大持仓数": settings.risk.max_positions,
        "初始资金": f"¥{settings.trading.initial_capital:,.0f}",
    }

    for k, v in info.items():
        st.markdown(f"**{k}**: {v}")

    st.markdown("---")
    st.subheader("当前配置详情")

    with st.expander("完整配置（只读）"):
        import json
        config_dict = settings.model_dump()
        # 隐藏敏感信息
        st.json(config_dict)

    st.markdown("---")
    st.subheader("数据目录")
    root = Path(__file__).parent.parent.parent
    for d in ["data/db", "data/chroma", "logs", "config"]:
        p = root / d
        exists = "存在" if p.exists() else "不存在"
        files = len(list(p.iterdir())) if p.exists() else 0
        st.markdown(f"- `{d}`: {exists}，{files} 个文件")
