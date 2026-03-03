@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

:: ============================================================
::  A股 AI Agent 量化交易系统 - 启动脚本
::  用法: start.bat [模式]
::    模式: ui(默认) | once | scheduler | backtest | init-db
:: ============================================================

set "ROOT=%~dp0"
set "VENV=%ROOT%.venv"
set "PYTHON=%VENV%\Scripts\python.exe"
set "MODE=%~1"
if "%MODE%"=="" set "MODE=ui"

title A股 AI Agent - %MODE%
color 0A

echo.
echo  ╔═══════════════════════════════════════╗
echo  ║   A股 AI Agent 量化交易系统            ║
echo  ║   模式: %MODE%
echo  ╚═══════════════════════════════════════╝
echo.

:: ── 1. 检查虚拟环境 ──────────────────────────────────────────
if not exist "%PYTHON%" (
    echo [SETUP] 未检测到虚拟环境，正在创建 .venv ...
    python -m venv "%VENV%"
    if errorlevel 1 (
        echo [ERROR] 创建虚拟环境失败，请确认已安装 Python 3.10+
        pause & exit /b 1
    )
    echo [SETUP] 虚拟环境创建完成
    goto :install_deps
)

:: ── 2. 检查依赖是否已安装（用 pydantic 作为哨兵包）──────────
"%PYTHON%" -c "import pydantic, sqlalchemy, structlog" 2>nul
if errorlevel 1 (
    :install_deps
    echo [SETUP] 安装依赖包（首次安装可能需要几分钟）...
    "%PYTHON%" -m pip install --upgrade pip -q
    "%PYTHON%" -m pip install -r "%ROOT%requirements.txt" -q
    if errorlevel 1 (
        echo [ERROR] 依赖安装失败，请检查网络或手动运行:
        echo         pip install -r requirements.txt
        pause & exit /b 1
    )
    echo [SETUP] 依赖安装完成
)

:: ── 3. 检查 .env 配置文件 ────────────────────────────────────
if not exist "%ROOT%.env" (
    echo [SETUP] 未找到 .env 配置文件，从模板创建 ...
    copy "%ROOT%.env.example" "%ROOT%.env" >nul
    echo.
    echo  ┌─────────────────────────────────────────────────────┐
    echo  │  请编辑 .env 文件，填写 API Key 等配置后重新运行     │
    echo  │  文件位置: %ROOT%.env
    echo  └─────────────────────────────────────────────────────┘
    echo.
    start notepad "%ROOT%.env"
    pause & exit /b 0
)

:: ── 4. 初始化数据库（如果数据库文件不存在）───────────────────
if not exist "%ROOT%data\db\trading.db" (
    echo [SETUP] 初始化数据库 ...
    "%PYTHON%" "%ROOT%main.py" --mode init-db
    if errorlevel 1 (
        echo [ERROR] 数据库初始化失败
        pause & exit /b 1
    )
    echo [SETUP] 数据库初始化完成
)

:: ── 5. 创建必要目录 ──────────────────────────────────────────
if not exist "%ROOT%logs" mkdir "%ROOT%logs"
if not exist "%ROOT%data\chroma" mkdir "%ROOT%data\chroma"

:: ── 6. 根据模式启动 ──────────────────────────────────────────
echo [START] 启动模式: %MODE%
echo.

if "%MODE%"=="ui" (
    echo [INFO] 浏览器将自动打开 http://localhost:8501
    echo [INFO] 按 Ctrl+C 停止服务
    echo.
    "%PYTHON%" -m streamlit run "%ROOT%ui\app.py" ^
        --server.port 8501 ^
        --server.headless true ^
        --browser.gatherUsageStats false ^
        --server.fileWatcherType none
    goto :end
)

if "%MODE%"=="once" (
    echo [INFO] 运行一次 Agent 分析工作流 ...
    "%PYTHON%" "%ROOT%main.py" --mode once %2 %3 %4 %5
    goto :end
)

if "%MODE%"=="scheduler" (
    echo [INFO] 启动定时调度器（早盘09:30 / 午后14:00 / 收盘15:30）
    echo [INFO] 按 Ctrl+C 停止
    "%PYTHON%" "%ROOT%main.py" --mode scheduler %2 %3 %4 %5
    goto :end
)

if "%MODE%"=="backtest" (
    echo [INFO] 运行策略回测 ...
    "%PYTHON%" "%ROOT%main.py" --mode backtest %2 %3 %4 %5
    goto :end
)

if "%MODE%"=="init-db" (
    echo [INFO] 重新初始化数据库 ...
    "%PYTHON%" "%ROOT%main.py" --mode init-db
    goto :end
)

echo [ERROR] 未知模式: %MODE%
echo 可用模式: ui ^| once ^| scheduler ^| backtest ^| init-db
exit /b 1

:end
if errorlevel 1 (
    echo.
    echo [ERROR] 运行出错，退出码: %errorlevel%
    pause
) else (
    echo.
    echo [DONE] 完成
)
endlocal
