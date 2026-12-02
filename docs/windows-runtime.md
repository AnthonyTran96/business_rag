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

## Quyền và trạng thái retrieval

Với `acl.policy: single-user`, ứng dụng dùng tài khoản OAuth Desktop của cấu hình local. `acl.can_read` cấp quyền tìm kiếm, đọc section và xem trạng thái đồng bộ. `acl.can_sync` cấp quyền đồng bộ. Hai quyền mặc định bật cho cấu hình đã có. Đặt `can_read: true` và `can_sync: false` để chạy chỉ đọc.

Dịch vụ Python trả `ok` khi có evidence và `insufficient_evidence` khi danh sách rỗng. `issue: drive_verification_incomplete` cho biết ít nhất một tài liệu cần dùng chưa xác minh được qua Drive. Kết quả chỉ chứa nội dung đã xác minh. `in_progress` nghĩa là chưa lấy được khóa. `recovery_required` yêu cầu chạy lại sync để xử lý thao tác đang dở. Mã kết thúc bằng `restore_or_rebuild` chỉ kho cần phục hồi hoặc dựng lại theo hướng dẫn trên.

`freshness.sync_status`, `last_checked_at` và `last_success_at` mô tả lần đồng bộ đã ghi nhận. Ví dụ, `partial_failure` cho biết lần sync gần nhất chưa hoàn tất dù vẫn có thể đọc evidence đã chốt và xác minh quyền hiện hành. Tra cứu giữ index ở chế độ chỉ đọc. Kiểm chứng luồng này với `& $python -m pytest -q tests/test_retrieval.py tests/test_drive_source.py tests/test_access.py`.

## Model CPU

Chạy từng model CPU trong một process riêng để đo cold và warm. Chọn cache ngoài thư mục dữ liệu với đủ dung lượng cho hai snapshot.

```powershell
$env:HF_HOME = Join-Path $env:LOCALAPPDATA 'business-rag\huggingface'
$env:OMP_NUM_THREADS = '4'
& $python .\tests\smoke_models.py --config .\config.example.yaml --model embedding
& $python .\tests\smoke_models.py --config .\config.example.yaml --model reranker
```

`snapshot_seconds` đo thời gian tìm snapshot và tải phần còn thiếu. `snapshot_cache_hit` cho biết snapshot đã đầy đủ khi bắt đầu lệnh. `cold_seconds` gồm lần load model và suy luận đầu tiên trong process mới. `warm_seconds` đo lần suy luận kế tiếp trên cùng instance.
