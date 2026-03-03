#Requires -Version 5.1
<#
.SYNOPSIS
    A股 AI Agent 量化交易系统 - 启动脚本

.DESCRIPTION
    自动完成环境检测、依赖安装、数据库初始化，然后启动指定模式。

.PARAMETER Mode
    运行模式: ui(默认) | once | scheduler | backtest | init-db

.PARAMETER Symbols
    指定分析的股票代码（空格分隔），覆盖 watchlist
    示例: -Symbols 000001 600519 000858

.PARAMETER StartDate
    回测开始日期 YYYYMMDD（backtest 模式专用）

.PARAMETER EndDate
    回测结束日期 YYYYMMDD（backtest 模式专用）

.PARAMETER SkipInstall
    跳过依赖检查和安装（已安装过时使用，加快启动速度）

.EXAMPLE
    .\start.ps1                          # 启动 Web UI
    .\start.ps1 -Mode once               # 运行一次 Agent 分析
    .\start.ps1 -Mode scheduler          # 启动定时调度器
    .\start.ps1 -Mode backtest -StartDate 20240101
    .\start.ps1 -Mode once -Symbols 600519 000001
    .\start.ps1 -SkipInstall             # 跳过依赖检查，直接启动 UI
#>

param(
    [ValidateSet("ui", "once", "scheduler", "backtest", "init-db")]
    [string]$Mode = "ui",

    [string[]]$Symbols = @(),

    [string]$StartDate = "",
    [string]$EndDate   = "",

    [switch]$SkipInstall
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

# ── 颜色输出辅助函数 ─────────────────────────────────────────
function Write-Header {
    Write-Host ""
    Write-Host " ╔═══════════════════════════════════════════╗" -ForegroundColor Cyan
    Write-Host " ║   A股 AI Agent 量化交易系统                ║" -ForegroundColor Cyan
    Write-Host " ╚═══════════════════════════════════════════╝" -ForegroundColor Cyan
    Write-Host ""
}

function Write-Step([string]$msg) {
    Write-Host "[STEP] $msg" -ForegroundColor Cyan
}

function Write-OK([string]$msg) {
    Write-Host "  [OK] $msg" -ForegroundColor Green
}

function Write-Warn([string]$msg) {
    Write-Host "[WARN] $msg" -ForegroundColor Yellow
}

function Write-Fail([string]$msg) {
    Write-Host " [ERR] $msg" -ForegroundColor Red
}

function Write-Info([string]$msg) {
    Write-Host "[INFO] $msg" -ForegroundColor White
}

# ── 路径定义 ─────────────────────────────────────────────────
$ROOT   = $PSScriptRoot
$VENV   = Join-Path $ROOT ".venv"
$PYTHON = Join-Path $VENV "Scripts\python.exe"
$PIP    = Join-Path $VENV "Scripts\pip.exe"
$REQ    = Join-Path $ROOT "requirements.txt"
$ENV    = Join-Path $ROOT ".env"
$ENV_EX = Join-Path $ROOT ".env.example"
$DB     = Join-Path $ROOT "data\db\trading.db"

Write-Header
Write-Info "根目录: $ROOT"
Write-Info "运行模式: $Mode"
Write-Host ""

# ── Step 1: 检查 Python 版本 ─────────────────────────────────
Write-Step "检查 Python 环境 ..."
try {
    $pyVersion = (python --version 2>&1).ToString()
    $verMatch  = [regex]::Match($pyVersion, "(\d+)\.(\d+)")
    $major = [int]$verMatch.Groups[1].Value
    $minor = [int]$verMatch.Groups[2].Value

    if ($major -lt 3 -or ($major -eq 3 -and $minor -lt 10)) {
        Write-Fail "需要 Python 3.10+，当前: $pyVersion"
        exit 1
    }
    Write-OK "$pyVersion"
} catch {
    Write-Fail "未找到 Python，请先安装 Python 3.10+ 并添加到 PATH"
    exit 1
}

# ── Step 2: 创建/检查虚拟环境 ────────────────────────────────
Write-Step "检查虚拟环境 ..."
if (-not (Test-Path $PYTHON)) {
    Write-Info "创建虚拟环境 .venv ..."
    python -m venv $VENV
    if ($LASTEXITCODE -ne 0) {
        Write-Fail "虚拟环境创建失败"
        exit 1
    }
    Write-OK "虚拟环境已创建: $VENV"
    # 强制安装依赖
    $SkipInstall = $false
} else {
    Write-OK "虚拟环境已存在"
}

# ── Step 3: 安装/检查依赖 ────────────────────────────────────
if (-not $SkipInstall) {
    Write-Step "检查依赖包 ..."
    $sentinel = & $PYTHON -c "import pydantic, sqlalchemy, structlog, colorama" 2>&1
    if ($LASTEXITCODE -ne 0) {
        Write-Info "安装依赖包（首次约需 2-5 分钟）..."
        & $PYTHON -m pip install --upgrade pip -q
        & $PYTHON -m pip install -r $REQ -q
        if ($LASTEXITCODE -ne 0) {
            Write-Fail "依赖安装失败，请检查网络连接"
            Write-Info "手动安装命令: $PYTHON -m pip install -r requirements.txt"
            exit 1
        }
        Write-OK "依赖安装完成"
    } else {
        Write-OK "依赖包已就绪"
    }
} else {
    Write-Warn "跳过依赖检查（-SkipInstall）"
}

# ── Step 4: 检查 .env 配置 ───────────────────────────────────
Write-Step "检查配置文件 ..."
if (-not (Test-Path $ENV)) {
    Write-Warn ".env 不存在，从模板创建 ..."
    Copy-Item $ENV_EX $ENV

    Write-Host ""
    Write-Host " ┌─────────────────────────────────────────────────────┐" -ForegroundColor Yellow
    Write-Host " │  .env 文件已创建，请填写以下关键配置后重新运行:      │" -ForegroundColor Yellow
    Write-Host " │                                                       │" -ForegroundColor Yellow
    Write-Host " │  OPENAI_API_KEY=sk-...   (或 ANTHROPIC_API_KEY)      │" -ForegroundColor Yellow
    Write-Host " │  LLM__PROVIDER=openai    (openai|claude|ollama)      │" -ForegroundColor Yellow
    Write-Host " │  TRADING__MODE=paper     (paper|live)                │" -ForegroundColor Yellow
    Write-Host " └─────────────────────────────────────────────────────┘" -ForegroundColor Yellow
    Write-Host ""

    # 打开编辑器
    $editors = @("code", "notepad++", "notepad")
    foreach ($editor in $editors) {
        if (Get-Command $editor -ErrorAction SilentlyContinue) {
            Write-Info "正在用 $editor 打开 .env ..."
            & $editor $ENV
            break
        }
    }
    Read-Host "配置完成后按 Enter 继续，或 Ctrl+C 退出"
}

# 检查 API Key 是否已填写（避免带着占位符跑）
$envContent = Get-Content $ENV -Raw
if ($envContent -match "your-api-key-here" -or $envContent -match "sk-your-openai") {
    Write-Warn ".env 中检测到未修改的占位符 API Key"
    Write-Warn "如果使用 Ollama 本地模型可忽略此提示"
    Write-Host ""
}

Write-OK ".env 配置文件就绪"

# ── Step 5: 创建必要目录 ─────────────────────────────────────
@("data\db", "data\chroma", "logs") | ForEach-Object {
    $dir = Join-Path $ROOT $_
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
}

# ── Step 6: 初始化数据库 ─────────────────────────────────────
Write-Step "检查数据库 ..."
if (-not (Test-Path $DB)) {
    Write-Info "初始化数据库 ..."
    & $PYTHON "$ROOT\main.py" --mode init-db
    if ($LASTEXITCODE -ne 0) {
        Write-Fail "数据库初始化失败"
        exit 1
    }
    Write-OK "数据库初始化完成"
} else {
    Write-OK "数据库已存在: $DB"
}

# ── Step 7: 构建启动参数 ─────────────────────────────────────
$extraArgs = @()
if ($Symbols.Count -gt 0) {
    $extraArgs += "--symbols"
    $extraArgs += $Symbols
}
if ($StartDate) { $extraArgs += "--start-date"; $extraArgs += $StartDate }
if ($EndDate)   { $extraArgs += "--end-date";   $extraArgs += $EndDate }

# ── Step 8: 启动 ────────────────────────────────────────────
Write-Host ""
Write-Host "═" * 50 -ForegroundColor Cyan

switch ($Mode) {
    "ui" {
        Write-Info "启动 Streamlit Web UI ..."
        Write-Info "地址: http://localhost:8501"
        Write-Info "按 Ctrl+C 停止"
        Write-Host ""
        & $PYTHON -m streamlit run "$ROOT\ui\app.py" `
            --server.port 8501 `
            --server.headless true `
            --browser.gatherUsageStats false `
            --server.fileWatcherType none
    }

    "once" {
        Write-Info "运行一次 Agent 分析工作流 ..."
        if ($Symbols.Count -gt 0) {
            Write-Info "分析标的: $($Symbols -join ', ')"
        }
        Write-Host ""
        & $PYTHON "$ROOT\main.py" --mode once @extraArgs
    }

    "scheduler" {
        Write-Info "启动定时调度器"
        Write-Info "  早盘扫描: 09:30 (周一至周五)"
        Write-Info "  午后扫描: 14:00 (周一至周五)"
        Write-Info "  收盘报告: 15:30 (周一至周五)"
        Write-Info "按 Ctrl+C 停止"
        Write-Host ""
        & $PYTHON "$ROOT\main.py" --mode scheduler @extraArgs
    }

    "backtest" {
        $sdInfo = if ($StartDate) { $StartDate } else { "一年前" }
        $edInfo = if ($EndDate) { $EndDate } else { "今天" }
        Write-Info "运行策略回测: $sdInfo ~ $edInfo"
        if ($Symbols.Count -gt 0) {
            Write-Info "回测标的: $($Symbols -join ', ')"
        }
        Write-Host ""
        & $PYTHON "$ROOT\main.py" --mode backtest @extraArgs
    }

    "init-db" {
        Write-Info "重新初始化数据库（将清空现有数据！）"
        $confirm = Read-Host "确认重新初始化? [y/N]"
        if ($confirm -ne "y" -and $confirm -ne "Y") {
            Write-Info "已取消"
            exit 0
        }
        & $PYTHON "$ROOT\main.py" --mode init-db
    }
}

$exitCode = $LASTEXITCODE
Write-Host ""
if ($exitCode -eq 0) {
    Write-OK "正常退出"
} else {
    Write-Fail "退出码: $exitCode"
    if ($Mode -ne "ui") { Read-Host "按 Enter 关闭" }
}
exit $exitCode
