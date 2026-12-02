# Kiểm chứng runtime trên Windows

Chạy các lệnh từ root của clone bằng PowerShell. Dùng Python và các dependency đã khóa trong `uv.lock`.

```powershell
uv sync --locked --no-default-groups
uv sync --locked --group dev --group eval
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $python .\tests\smoke_dependencies.py
& $python -m pytest -q
```

Pytest tạo kho tạm cho các fixture cấu hình, Qdrant Local và MCP stdio. Để khởi tạo và chạy server bằng cấu hình riêng, chỉnh `project_id` và đường dẫn lưu trữ trong bản sao của cấu hình mẫu.

```powershell
Copy-Item .\config.example.yaml .\config.yaml
& $python -m business_rag.init_storage --config .\config.yaml
$config = (Resolve-Path .\config.yaml).Path
& $python -m business_rag.mcp_server --config $config
```

Khi tích hợp với MCP client, trỏ command tới `$python` và truyền các đối số entrypoint và config cho client. Client sẽ khởi động server. Các fixture gọi phiên MCP stdio từ tiến trình Python chạy trong PowerShell và xác minh stdout chỉ chứa giao thức.

Lệnh `init_storage` liên kết collection với manifest ở `storage.sync_state_path`. Dừng process đang mở Qdrant trước khi khởi tạo. Có thể dùng cùng lệnh để gắn collection rỗng đã tạo ở mục 2 hoặc tiếp tục lần khởi tạo liên kết bị gián đoạn.

Khi kho đã liên kết báo mất hoặc sai manifest, collection hoặc fingerprint, đóng process rồi phục hồi Qdrant và manifest từ cùng một bản sao nhất quán. Để dựng lại, đặt cả hai đường dẫn sang vị trí mới trong cấu hình, chạy `init_storage` và đồng bộ lại. Giữ cặp dữ liệu cũ cho đến khi kiểm tra xong cặp mới.

Chạy từng model CPU trong một process riêng để đo cold và warm. Chọn cache ngoài thư mục dữ liệu với đủ dung lượng cho hai snapshot.

```powershell
$env:HF_HOME = Join-Path $env:LOCALAPPDATA 'business-rag\huggingface'
$env:OMP_NUM_THREADS = '4'
& $python .\tests\smoke_models.py --config .\config.example.yaml --model embedding
& $python .\tests\smoke_models.py --config .\config.example.yaml --model reranker
```

`snapshot_seconds` đo thời gian tìm snapshot và tải phần còn thiếu. `snapshot_cache_hit` cho biết snapshot đã đầy đủ khi bắt đầu lệnh. `cold_seconds` gồm lần load model và suy luận đầu tiên trong process mới. `warm_seconds` đo lần suy luận kế tiếp trên cùng instance.
