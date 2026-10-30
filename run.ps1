param(
    [string]$Date,
    [switch]$Comic
)

$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path $project '.venv\Scripts\python.exe'

if (-not (Test-Path -LiteralPath $python)) {
    throw "找不到已验证的 Python 环境：$python"
}

$env:GROUPBRIEF_CACHE_ROOT = Join-Path $project '.cache'
$env:PYTHONIOENCODING = 'utf-8'
if ($Comic -and -not $env:OPENAI_API_KEY) {
    $env:OPENAI_API_KEY = [Environment]::GetEnvironmentVariable('OPENAI_API_KEY', 'User')
}
$arguments = @((Join-Path $project 'groupbrief_v2.py'))
if ($Date) {
    $arguments += @('--date', $Date)
}
if ($Comic) {
    $arguments += '--comic'
}

Push-Location $project
try {
    & $python @arguments
    if ($LASTEXITCODE -ne 0) {
        throw "群报生成失败，退出码：$LASTEXITCODE"
    }
}
finally {
    Pop-Location
}
