#Requires -Version 7.0

param(
    [string]$Config,
    [ValidateRange(1, 65535)]
    [int]$Port = 8765
)

$ErrorActionPreference = 'Stop'
$ragRoot = Split-Path -Parent $PSScriptRoot
$cpuPython = Join-Path $ragRoot '.venv\Scripts\python.exe'

if (-not $Config) {
    $Config = Join-Path $ragRoot 'config.yaml'
}
$configPath = (Resolve-Path -LiteralPath $Config).ProviderPath

if (-not (Test-Path -LiteralPath $cpuPython -PathType Leaf)) {
    throw "Chạy 'uv sync --locked --no-default-groups' trong thư mục $ragRoot trước khi bật MCP."
}

$readDevice = @'
from pathlib import Path
import sys
from business_rag.config import ConfigError, load_config

try:
    print(load_config(Path(sys.argv[1])).models.device)
except ConfigError as error:
    sys.exit(str(error))
'@
$device = & $cpuPython -c $readDevice $configPath
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$python = $cpuPython
if ($device -eq 'cuda') {
    $python = Join-Path $ragRoot '.venv-cuda\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
        $setup = Join-Path $PSScriptRoot 'setup-cuda.ps1'
        throw "Cấu hình yêu cầu CUDA. Chạy script '$setup' trước khi bật MCP."
    }
}

& $python -m business_rag.mcp_server --config $configPath --transport streamable-http --port $Port
exit $LASTEXITCODE
