# Tạo Business RAG cho dự án mới trên Windows

Mỗi dự án dùng một bản clone Business RAG riêng với `.venv`, cấu hình Drive và kho Qdrant riêng. Trong ví dụ này, `erp-rag` chạy MCP còn `erp-app` là repo ứng dụng nơi bạn mở Codex. Thay tên và đường dẫn trong ví dụ bằng thông tin dự án của bạn.

## 1. Clone Business RAG

Cần Git, `uv`, PowerShell và Codex trên Windows. Chạy từ thư mục bất kỳ.

```powershell
$ragTemplate = 'E:\HTC_Company\Projects\business-rag'
$ragRoot = 'E:\HTC_Company\Projects\erp-rag'

git clone --no-local -- $ragTemplate $ragRoot
Set-Location -LiteralPath $ragRoot
uv sync --locked --no-default-groups

Copy-Item .\config.example.yaml .\config.yaml
New-Item -ItemType Directory -Path .\credentials -Force | Out-Null
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
$config = (Resolve-Path .\config.yaml).Path
```

Thư mục đích phải mới hoặc rỗng. Bản clone dùng mã đã commit và phiên bản Python ghim trong `.python-version`.

### Chọn CPU hoặc GPU NVIDIA

`config.yaml` mặc định đặt `models.device: cpu` và dùng `$python` từ `.venv` như trên. Trường `models.device` áp dụng cho cả BGE-M3 và reranker.

Để dùng GPU NVIDIA, chạy khối sau bằng PowerShell 7 từ gốc clone, sau khi đã cài `.venv` ở bước trên. Dùng tên môi trường CUDA riêng cho từng clone. Ví dụ dưới đây dùng bộ PyTorch CUDA 12.6 đã kiểm tra trên RTX 3050 Ti Laptop 4 GB.

```powershell
nvidia-smi
$ragRoot = (Get-Location).Path
$trial = Join-Path $env:LOCALAPPDATA 'business-rag\erp-rag-cuda'
$cudaPython = Join-Path $trial 'Scripts\python.exe'
$pythonVersion = (Get-Content -Raw .\.python-version).Trim()

if (-not (Test-Path -LiteralPath $cudaPython)) {
    uv venv $trial --python $pythonVersion
    if ($LASTEXITCODE -ne 0) { throw 'Khong tao duoc moi truong CUDA' }
}
uv pip install --python $cudaPython --no-deps --index https://download.pytorch.org/whl/cu126 'torch==2.14.1+cu126' 'torchvision==0.29.1+cu126'
if ($LASTEXITCODE -ne 0) { throw 'Khong cai duoc PyTorch CUDA' }

# Nap ma nguon va cac goi con lai tu clone hien tai.
$sourcePath = ConvertTo-Json -InputObject (Join-Path $ragRoot 'src') -Compress -EscapeHandling EscapeNonAscii
$packagePath = ConvertTo-Json -InputObject (Join-Path $ragRoot '.venv\Lib\site-packages') -Compress -EscapeHandling EscapeNonAscii
"import sys, site; sys.path.append($sourcePath); site.addsitedir($packagePath)" |
    Set-Content -Encoding ascii -LiteralPath (Join-Path $trial 'Lib\site-packages\business_rag_trial.pth')

& $cudaPython -c 'import torch; assert torch.cuda.is_available(); print(torch.__version__, torch.cuda.get_device_name(), torch.ones(1).cuda().item())'
if ($LASTEXITCODE -ne 0) { throw 'CUDA chua san sang trong Python da chon' }
$python = $cudaPython
```

Lệnh kiểm tra phải in phiên bản PyTorch có hậu tố `+cu126`, tên GPU và `1.0` từ một tensor trên CUDA. Trong mục `models` của `config.yaml`, sửa hai giá trị sau và giữ nguyên các revision đã có. Runtime tự dùng FP16 cho hai model trên CUDA.

```yaml
models:
  device: cuda
  batch_size: 4
```

## 2. Chọn thư mục Google Drive

Mở thư mục cần quét và lấy đoạn sau `/folders/` trong URL, đến trước dấu `?` nếu có. Ví dụ `https://drive.google.com/drive/u/1/folders/EXAMPLE_FOLDER_ID?usp=sharing` có ID là `EXAMPLE_FOLDER_ID`.

Sửa các giá trị tương ứng trong `config.yaml` đã sao chép và giữ các mục còn lại của tệp mẫu.

```yaml
project_id: erp-project
source:
  folder_id: 'EXAMPLE_FOLDER_ID'
  credentials_path: ./credentials/credentials.json
  token_path: ./credentials/token.json
  shared_drive: false
storage:
  qdrant_path: ./data/qdrant
  sync_state_path: ./data/sync/erp-project/sync_state.json
  collection: business_knowledge
```

RAG quét tài liệu ngay trong thư mục đã chọn và quét đệ quy qua mọi cấp thư mục con. Muốn chỉ lấy một thư mục con, dùng chính ID của thư mục đó. Đặt `shared_drive: true` nếu thư mục nằm trong một Google Shared Drive. Các đường dẫn tương đối trong YAML tính từ thư mục chứa `config.yaml`.

## 3. Cấp quyền Drive và tạo kho

Bật Google Drive API trong Google Cloud project dùng cho OAuth. Tạo OAuth client loại **Desktop app**, tải JSON về và đặt tại `credentials/credentials.json` trong clone. Cấp quyền bằng tài khoản có thể đọc và tải tài liệu nguồn. [Hướng dẫn OAuth, Word và PDF](drive-ingestion.md)

```powershell
& $python -m business_rag.drive_auth --config $config
& $python -m business_rag.init_storage --config $config
```

Chạy lệnh thứ hai sau khi lệnh đầu thành công. OAuth tạo token chỉ đọc tại `credentials/token.json`. Lệnh khởi tạo tạo và liên kết Qdrant với manifest. Giữ `config.yaml`, credentials, token và `data/` cục bộ trong clone.

## 4. Kết nối Codex của repo ứng dụng

Tại thư mục gốc repo ứng dụng, ví dụ `E:\HTC_Company\Projects\erp-app`, tạo hoặc bổ sung `.codex/config.toml`. Thay đường dẫn trong TOML bằng đường dẫn tuyệt đối đến clone RAG của bạn.

```toml
[mcp_servers.business_rag]
command = 'E:\HTC_Company\Projects\erp-rag\.venv\Scripts\python.exe'
args = ['-m', 'business_rag.mcp_server', '--config', 'E:\HTC_Company\Projects\erp-rag\config.yaml']
cwd = 'E:\HTC_Company\Projects\erp-rag'
startup_timeout_sec = 30
tool_timeout_sec = 1800
```

Với `models.device: cuda`, đặt `command` thành đường dẫn tuyệt đối của `$cudaPython` đã kiểm tra ở bước 1, ví dụ `C:\Users\PC\AppData\Local\business-rag\erp-rag-cuda\Scripts\python.exe`.

Mở phiên Codex mới ở repo ứng dụng đã được đánh dấu **Trusted** và gõ `/mcp` để kiểm tra `business_rag`. Codex tự khởi chạy MCP qua stdio. Nếu đường dẫn này chỉ có trên máy bạn, có thể thêm `/.codex/config.toml` vào `.git/info/exclude` của repo ứng dụng để giữ cấu hình riêng trên máy.

## 5. Đồng bộ và thử tra cứu

Trong phiên Codex ở repo ứng dụng, dùng `project_id` từ YAML.

1. Gọi `get_sync_status` rồi `sync_documents` với `project_id: erp-project`. Kiểm tra số tệp thêm và danh sách `issues`.
2. Dùng `search_documentation` hoặc `search_business_rules` với một tên tài liệu hay mã nghiệp vụ đã biết. Dùng `get_document_section` để đối chiếu nội dung, URL và vị trí dẫn chứng với nguồn.
3. Khi nguồn giữ nguyên, gọi `sync_documents` lần nữa. Kết quả kỳ vọng là `up_to_date` với `embedded_chunks=0`.

Để quan sát GPU khi sync hoặc tra cứu, chạy `nvidia-smi -l 1` trong cửa sổ PowerShell khác rồi xem mức dùng VRAM của card NVIDIA trong lúc công cụ đang chạy. Nhấn `Ctrl+C` để dừng theo dõi.

Trước khi nghiệm thu, chuẩn bị Golden Dataset riêng cho dự án và chạy [Project Eval](project-eval.md). Đóng phiên MCP đang giữ kho trước khi Eval trên cùng kho vì Qdrant Local chỉ cho một tiến trình mở mỗi đường dẫn dữ liệu tại một thời điểm.
