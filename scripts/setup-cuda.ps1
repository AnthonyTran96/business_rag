#Requires -Version 7.0

$ErrorActionPreference = 'Stop'
$ragRoot = Split-Path -Parent $PSScriptRoot
$packages = Join-Path $ragRoot '.venv\Lib\site-packages'
$cudaEnv = Join-Path $ragRoot '.venv-cuda'
$cudaPython = Join-Path $cudaEnv 'Scripts\python.exe'

if (-not (Test-Path -LiteralPath $packages -PathType Container)) {
    throw "Chạy 'uv sync --locked --no-default-groups' trong thư mục $ragRoot trước khi thiết lập CUDA."
}

if (-not (Test-Path -LiteralPath $cudaPython -PathType Leaf)) {
    $pythonVersion = (Get-Content -Raw -LiteralPath (Join-Path $ragRoot '.python-version')).Trim()
    uv venv $cudaEnv --python $pythonVersion
    if ($LASTEXITCODE -ne 0) { throw 'Không tạo được .venv-cuda.' }
}

uv pip install --python $cudaPython --no-deps --index https://download.pytorch.org/whl/cu126 'torch==2.14.1+cu126' 'torchvision==0.29.1+cu126'
if ($LASTEXITCODE -ne 0) { throw 'Không cài được PyTorch CUDA.' }

# Reuse the clone's dependencies while keeping CUDA Torch in .venv-cuda.
$sourcePath = ConvertTo-Json -InputObject (Join-Path $ragRoot 'src') -Compress -EscapeHandling EscapeNonAscii
$packagePath = ConvertTo-Json -InputObject $packages -Compress -EscapeHandling EscapeNonAscii
$pathFile = Join-Path $cudaEnv 'Lib\site-packages\business_rag_trial.pth'
"import sys, site; sys.path.append($sourcePath); site.addsitedir($packagePath)" |
    Set-Content -Encoding ascii -LiteralPath $pathFile

& $cudaPython -c 'import torch, business_rag.config; assert torch.cuda.is_available(), "CUDA unavailable"; print(torch.__version__, torch.cuda.get_device_name(), torch.ones(1).cuda().item())'
if ($LASTEXITCODE -ne 0) { throw 'Không chạy được phép thử CUDA. Kiểm tra lỗi phía trên và driver bằng nvidia-smi.' }

Write-Host "Python CUDA: $cudaPython"
