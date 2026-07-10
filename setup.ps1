# Customer service automation - one-click setup for Windows
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$OutputEncoding = [Console]::OutputEncoding = [Text.Encoding]::UTF8

function Pause-And-Exit($Code) {
    Write-Host ""
    Read-Host "Press Enter to exit"
    exit $Code
}

function Read-DotEnv($Path) {
    $values = [ordered]@{}
    if (!(Test-Path $Path)) { return $values }
    foreach ($line in [IO.File]::ReadAllLines($Path, [Text.Encoding]::UTF8)) {
        if ([string]::IsNullOrWhiteSpace($line) -or $line.TrimStart().StartsWith("#")) { continue }
        $idx = $line.IndexOf("=")
        if ($idx -le 0) { continue }
        $name = $line.Substring(0, $idx).Trim()
        $value = $line.Substring($idx + 1)
        $values[$name] = $value
    }
    return $values
}

function Convert-SecureStringToPlainText($SecureValue) {
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($SecureValue)
    try {
        return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
    } finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
    }
}

function Read-RequiredSecret($Name, $Label, $ExistingValue) {
    while ($true) {
        if ([string]::IsNullOrWhiteSpace($ExistingValue)) {
            $secure = Read-Host "Enter ${Label}" -AsSecureString
        } else {
            $secure = Read-Host "Enter ${Label} (press Enter to keep current value)" -AsSecureString
        }
        $value = Convert-SecureStringToPlainText $secure
        if (![string]::IsNullOrWhiteSpace($value)) { return $value }
        if (![string]::IsNullOrWhiteSpace($ExistingValue)) { return $ExistingValue }
        Write-Host "    ${Name} is required." -ForegroundColor Yellow
    }
}

function Save-DotEnv($Path, $Values) {
    $lines = @(
        "DEEPSEEK_API_KEY=$($Values['DEEPSEEK_API_KEY'])",
        "ERP_USERNAME=$($Values['ERP_USERNAME'])",
        "ERP_PASSWORD=$($Values['ERP_PASSWORD'])"
    )
    [IO.File]::WriteAllText($Path, ($lines -join [Environment]::NewLine) + [Environment]::NewLine, (New-Object Text.UTF8Encoding $false))
}

function Force-ManualSendMode() {
    $cfgPath = Join-Path $PSScriptRoot "config.yaml"
    if (!(Test-Path $cfgPath)) { return }
    $txt = [IO.File]::ReadAllText($cfgPath, [Text.Encoding]::UTF8)
    $txt = $txt -replace '(?m)^(\s*auto_send:\s*)true', '${1}false'
    [IO.File]::WriteAllText($cfgPath, $txt, (New-Object Text.UTF8Encoding $false))
}

Write-Host "==================================================" -ForegroundColor Cyan
Write-Host "  Customer service automation - one-click setup" -ForegroundColor Cyan
Write-Host "==================================================" -ForegroundColor Cyan

try {
    Write-Host "[1/6] Checking Python..." -ForegroundColor Green
    $pythonCandidates = @()
    $pythonCommands = @(Get-Command python.exe -CommandType Application -All -ErrorAction SilentlyContinue)
    foreach ($command in $pythonCommands) {
        $pythonCandidates += [PSCustomObject]@{ Path = $command.Source; Args = @() }
    }
    $pyCommands = @(Get-Command py.exe -CommandType Application -All -ErrorAction SilentlyContinue)
    foreach ($command in $pyCommands) {
        $pythonCandidates += [PSCustomObject]@{ Path = $command.Source; Args = @("-3") }
    }

    $basePython = $null
    $basePythonArgs = @()
    foreach ($candidate in $pythonCandidates) {
        $candidatePath = $candidate.Path
        $candidateArgs = @($candidate.Args)
        try {
            & $candidatePath @candidateArgs -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"
            if ($LASTEXITCODE -eq 0) {
                $basePython = $candidatePath
                $basePythonArgs = $candidateArgs
                break
            }
        } catch {
            continue
        }
    }
    if (-not $basePython) {
        Write-Host "[错误] 未找到可用的 Python 3.10 或更高版本。" -ForegroundColor Red
        Write-Host "    请安装 Python 3.10+（推荐 Python 3.12），并勾选 Add python.exe to PATH。"
        Pause-And-Exit 1
    }

    $venvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
    if (!(Test-Path $venvPython -PathType Leaf)) {
        Write-Host "    Creating project virtual environment..."
        & $basePython @basePythonArgs -m venv (Join-Path $PSScriptRoot ".venv")
        if ($LASTEXITCODE -ne 0) { throw "virtual environment creation failed" }
    }
    $venvUsable = $true
    try {
        & $venvPython -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"
    } catch {
        $venvUsable = $false
    }
    if (!$venvUsable -or $LASTEXITCODE -ne 0) {
        throw "project virtual environment must be Python 3.10+ and executable"
    }

    Write-Host "[2/6] Installing Python dependencies..." -ForegroundColor Green
    & $venvPython -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed" }
    & $venvPython -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw "dependency install failed" }

    Write-Host "[3/6] Installing Playwright Chromium..." -ForegroundColor Green
    & $venvPython -m playwright install chromium
    if ($LASTEXITCODE -ne 0) { throw "Chromium install failed. Check network and retry." }

    Write-Host "[4/6] Configuring .env..." -ForegroundColor Green
    $envPath = Join-Path $PSScriptRoot ".env"
    $envValues = Read-DotEnv $envPath
    $envValues["DEEPSEEK_API_KEY"] = Read-RequiredSecret "DEEPSEEK_API_KEY" "DeepSeek API Key (sk-xxxx)" $envValues["DEEPSEEK_API_KEY"]
    $envValues["ERP_USERNAME"] = Read-RequiredSecret "ERP_USERNAME" "ERP username" $envValues["ERP_USERNAME"]
    $envValues["ERP_PASSWORD"] = Read-RequiredSecret "ERP_PASSWORD" "ERP password" $envValues["ERP_PASSWORD"]
    Save-DotEnv $envPath $envValues
    Write-Host "    .env saved." -ForegroundColor Green

    Write-Host "[5/6] Enforcing first-run safe mode..." -ForegroundColor Green
    Force-ManualSendMode
    New-Item -ItemType Directory -Force -Path "data", "screenshots" | Out-Null
    Write-Host "    auto_send: false is enforced." -ForegroundColor Green

    Write-Host "[6/6] Self-check..." -ForegroundColor Green
    $importCheck = "import ddddocr, playwright, openpyxl, yaml, requests, bs4; print('    dependency import OK')"
    & $venvPython -c $importCheck
    if ($LASTEXITCODE -ne 0) { throw "dependency import failed" }
    $conn = Test-NetConnection -ComputerName 180.167.156.35 -Port 7071 -WarningAction SilentlyContinue
    if ($conn.TcpTestSucceeded) {
        Write-Host "    ERP network OK (180.167.156.35:7071)" -ForegroundColor Green
    } else {
        Write-Host "    [!] ERP is not reachable. Connect company network or VPN before running." -ForegroundColor Yellow
    }

    Write-Host "==================================================" -ForegroundColor Cyan
    Write-Host "  Setup complete. Double-click run.bat or the Chinese run script to start." -ForegroundColor Green
    Write-Host "  First run is manual-review mode. Edit config.yaml send.auto_send only after testing." -ForegroundColor Cyan
    Write-Host "==================================================" -ForegroundColor Cyan
    Pause-And-Exit 0
} catch {
    Write-Host "[X] Setup failed: $($_.Exception.Message)" -ForegroundColor Red
    Pause-And-Exit 1
}
