# 客服消息自动化系统 - 一键安装 (Windows)
# 双击运行, 或右键“使用 PowerShell 运行”
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$OutputEncoding = [Console]::OutputEncoding = [Text.Encoding]::UTF8

Write-Host "==================================================" -ForegroundColor Cyan
Write-Host "  客服消息自动化系统 - 一键安装" -ForegroundColor Cyan
Write-Host "==================================================" -ForegroundColor Cyan

# 1. 检查 Python
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) {
    Write-Host "[X] 未检测到 Python。" -ForegroundColor Red
    Write-Host "    请先安装 Python 3.12: https://www.python.org/downloads/"
    Write-Host "    安装时务必勾选【Add python.exe to PATH】, 装完重开本窗口再运行。"
    Read-Host "按回车退出"; exit 1
}
Write-Host "[1/5] Python: $(python --version)" -ForegroundColor Green

# 2. 安装依赖
Write-Host "[2/5] 安装依赖 (pip install)..." -ForegroundColor Green
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { Write-Host "[X] 依赖安装失败" -ForegroundColor Red; Read-Host "按回车退出"; exit 1 }

# 3. 下载浏览器内核 (关键, 约150MB)
Write-Host "[3/5] 下载 Chromium 浏览器内核 (约150MB, 请耐心等待)..." -ForegroundColor Green
python -m playwright install chromium
if ($LASTEXITCODE -ne 0) { Write-Host "[X] 浏览器内核下载失败, 检查网络后重试" -ForegroundColor Red; Read-Host "按回车退出"; exit 1 }

# 4. 创建 .env (DeepSeek key)
Write-Host "[4/5] 配置 DeepSeek API Key" -ForegroundColor Green
if (Test-Path ".env") {
    Write-Host "    .env 已存在, 跳过。如需更换 key 请手动编辑 .env。"
} else {
    $key = Read-Host "    请粘贴 DeepSeek API Key (形如 sk-xxxx)"
    [IO.File]::WriteAllText("$PSScriptRoot\.env", "DEEPSEEK_API_KEY=$key", [Text.Encoding]::ASCII)
    Write-Host "    .env 已创建。"
}

# 5. 自检
Write-Host "[5/5] 自检..." -ForegroundColor Green
python -c "import ddddocr, playwright, openpyxl, yaml, requests, bs4; print('    依赖导入 OK')"
if ($LASTEXITCODE -ne 0) { Write-Host "[X] 依赖导入失败" -ForegroundColor Red; Read-Host "按回车退出"; exit 1 }
$conn = Test-NetConnection -ComputerName 180.167.156.35 -Port 7071 -WarningAction SilentlyContinue
if ($conn.TcpTestSucceeded) {
    Write-Host "    ERP 内网连通 OK (180.167.156.35:7071)" -ForegroundColor Green
} else {
    Write-Host "    [!] 连不上 ERP (180.167.156.35:7071) - 请确认已连公司内网/VPN, 否则无法登录" -ForegroundColor Yellow
}

Write-Host "==================================================" -ForegroundColor Cyan
Write-Host "  安装完成! 双击【运行.bat】即可启动。" -ForegroundColor Green
Write-Host "  首次默认干跑模式(只填不发); 发送行为见 config.yaml 的 send.auto_send。" -ForegroundColor Cyan
Write-Host "==================================================" -ForegroundColor Cyan
Read-Host "按回车退出"
