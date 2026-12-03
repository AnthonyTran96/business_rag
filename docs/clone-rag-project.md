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

Để dùng GPU NVIDIA, chạy script bằng PowerShell 7 sau khi đã cài `.venv` ở bước trên. Script thiết lập `.venv-cuda` trong clone, cài bộ PyTorch CUDA 12.6 và chạy thử một tensor trên GPU.

```powershell
& .\scripts\setup-cuda.ps1
$cudaPython = (Resolve-Path .\.venv-cuda\Scripts\python.exe).Path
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

Tại thư mục gốc repo ứng dụng, ví dụ `E:\HTC_Company\Projects\erp-app`, tạo hoặc bổ sung `.codex/config.toml`. Chọn một trong hai cấu hình dưới đây cho `business_rag`.

### Streamable HTTP cho nhiều phiên Codex

Sau bước 3, đóng tiến trình stdio hoặc Eval đang giữ cùng kho. Từ thư mục clone RAG, chạy script trong một cửa sổ PowerShell 7 riêng và giữ cửa sổ mở.

```powershell
& .\scripts\start-mcp-http.ps1
```

Script đọc `config.yaml` của clone và chọn `.venv` hoặc `.venv-cuda` theo `models.device`. Dùng `-Config` để chọn YAML khác. Server chỉ lắng nghe tại `127.0.0.1` và dùng cổng 8765 theo mặc định. Khi chạy đồng thời nhiều clone trên một máy, đặt cổng riêng cho từng clone bằng `-Port`, ví dụ `-Port 8766`, rồi sửa URL tương ứng.

Trong `.codex/config.toml` của repo ứng dụng, dùng khối sau. Nếu đang chuyển từ stdio, thay toàn bộ khối cùng tên.

```toml
[mcp_servers.business_rag]
url = "http://127.0.0.1:8765/mcp"
startup_timeout_sec = 30
tool_timeout_sec = 1800
```

Mở phiên Codex mới và gọi `get_sync_status` với `project_id: erp-project` để thử kết nối. Các phiên dùng chung kho và quyền theo YAML. Nếu tool trả `in_progress`, đợi lời gọi đang chạy kết thúc rồi thử lại. Nhấn `Ctrl+C` trong cửa sổ chạy server để dừng và giải phóng kho.

### Stdio do Codex khởi chạy

Với cấu hình stdio, Codex tự khởi chạy MCP. Thay đường dẫn trong TOML bằng đường dẫn tuyệt đối đến clone RAG của bạn.

```toml
[mcp_servers.business_rag]
command = 'E:\HTC_Company\Projects\erp-rag\.venv\Scripts\python.exe'
args = ['-m', 'business_rag.mcp_server', '--config', 'E:\HTC_Company\Projects\erp-rag\config.yaml']
cwd = 'E:\HTC_Company\Projects\erp-rag'
startup_timeout_sec = 30
tool_timeout_sec = 1800
```

Với `models.device: cuda`, đặt `command` thành đường dẫn tuyệt đối của `$cudaPython` đã kiểm tra ở bước 1, ví dụ `E:\HTC_Company\Projects\erp-rag\.venv-cuda\Scripts\python.exe`.

Với cả hai cách kết nối, mở Codex ở repo ứng dụng đã được đánh dấu **Trusted** và gõ `/mcp` để kiểm tra `business_rag`. Nếu cấu hình chỉ dùng trên máy bạn, có thể thêm `/.codex/config.toml` vào `.git/info/exclude` của repo ứng dụng.

## 5. Đồng bộ và thử tra cứu

Trong phiên Codex ở repo ứng dụng, dùng `project_id` từ YAML.

1. Gọi `get_sync_status` rồi `sync_documents` với `project_id: erp-project`. Kiểm tra số tệp thêm và danh sách `issues`.
2. Dùng `search_documentation` hoặc `search_business_rules` với một tên tài liệu hay mã nghiệp vụ đã biết. Dùng `get_document_section` để đối chiếu nội dung, URL và vị trí dẫn chứng với nguồn.
3. Khi nguồn giữ nguyên, gọi `sync_documents` lần nữa. Kết quả kỳ vọng là `up_to_date` với `embedded_chunks=0`.

Để quan sát GPU khi sync hoặc tra cứu, chạy `nvidia-smi -l 1` trong cửa sổ PowerShell khác rồi xem mức dùng VRAM của card NVIDIA trong lúc công cụ đang chạy. Nhấn `Ctrl+C` để dừng theo dõi.

Trước khi nghiệm thu, chuẩn bị Golden Dataset riêng cho dự án và chạy [Project Eval](project-eval.md). Trước khi Eval trên cùng kho, dừng server HTTP hoặc đóng phiên Codex đang chạy MCP stdio. Qdrant Local chỉ cho một tiến trình mở mỗi đường dẫn dữ liệu tại một thời điểm.
