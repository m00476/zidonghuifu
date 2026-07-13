# 生成干净的分发 zip (在【源机器】运行)
# 排除登录缓存/git/运行数据/截图/侦察脚本/缓存/密钥, 生成可拷给同事的压缩包。
$ErrorActionPreference = "Stop"
$src = $PSScriptRoot
$OutputEncoding = [Console]::OutputEncoding = [Text.Encoding]::UTF8

$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$staging = Join-Path $env:TEMP "kefu_dist_$stamp"
$distDir = Join-Path $src "dist"
$zip = Join-Path $distDir "客服自动化_$stamp.zip"

Write-Host "打包中 (排除缓存/密钥/运行数据)..." -ForegroundColor Cyan

# robocopy 复制, /XD 排除目录 /XF 排除文件; robocopy 退出码 <8 视为成功
$null = robocopy $src $staging /E `
    /XD "$src\.userdata" "$src\.git" "$src\.worktrees" "$src\data" "$src\screenshots" "$src\_recon" "$src\.venv" "$src\.pytest_cache" "$src\.claude" "$src\dist" "__pycache__" `
    /XF "*.pyc" ".env"
if ($LASTEXITCODE -ge 8) { Write-Host "[X] 复制失败 (robocopy=$LASTEXITCODE)" -ForegroundColor Red; exit 1 }

# 分发包强制 dry-run(auto_send:false), 防止对方首次运行即真发给客户
$cfgPath = Join-Path $staging "config.yaml"
if (Test-Path $cfgPath) {
    $txt = [IO.File]::ReadAllText($cfgPath)
    $txt = $txt -replace '(?m)^(\s*auto_send:\s*)true', '${1}false'
    [IO.File]::WriteAllText($cfgPath, $txt, (New-Object Text.UTF8Encoding $false))  # 不带BOM
}

if (!(Test-Path $distDir)) { New-Item -ItemType Directory -Path $distDir | Out-Null }
if (Test-Path $zip) { Remove-Item $zip -Force }
Compress-Archive -Path "$staging\*" -DestinationPath $zip
Remove-Item $staging -Recurse -Force

Add-Type -AssemblyName System.IO.Compression.FileSystem
$privateEntryPatterns = @(
    '(^|/)\.env$',
    '(^|/)logs\.xlsx$',
    '(^|/)data/.*\.md$',
    '(^|/)data/agent_evaluations/',
    '(^|/)data/',
    '(^|/)screenshots/',
    '(^|/)\.userdata/',
    '(^|/)\.worktrees/',
    '(^|/)\.git/',
    '(^|/)_recon/'
)
$archive = [System.IO.Compression.ZipFile]::OpenRead($zip)
try {
    $privateEntries = @(
        $archive.Entries |
            ForEach-Object { $_.FullName.Replace('\', '/') } |
            Where-Object {
                $entryName = $_
                $privateEntryPatterns | Where-Object { $entryName -match $_ } | Select-Object -First 1
            }
    )
}
finally {
    $archive.Dispose()
}

if ($privateEntries) {
    Remove-Item -LiteralPath $zip -Force
    throw "Package contains private entries and was deleted: $($privateEntries -join ', ')"
}

Write-Host "完成! 分发包: $zip" -ForegroundColor Green
Write-Host "把它拷到同事电脑解压, 按【docs\部署手册.md】操作即可。" -ForegroundColor Cyan
Write-Host "(注意: 分发包不含你的 .env / DeepSeek key, 对方在 setup.ps1 时粘贴自己的 key)" -ForegroundColor Yellow
if ([Environment]::UserInteractive -and $Host.Name -ne "ConsoleHost") {
    Read-Host "按回车退出"
}
