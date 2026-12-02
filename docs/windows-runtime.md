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

## Kiểm chứng Codex với fixture

Sao chép `config.example.yaml` vào một thư mục test riêng. Đặt `source.allowed_branches` cho tài liệu mẫu như sau. Giữ `storage` trỏ vào kho mới trong thư mục đó.

```yaml
source:
  allowed_branches: [ISD]
```

Từ root repository, khởi tạo kho fixture và lấy đường dẫn tuyệt đối.

```powershell
$fixture = (Resolve-Path 'C:\work\rag-fixture\fixture.yaml').Path
$launcher = (Resolve-Path .\tests\mcp_fixture.py).Path
& $python $launcher --config $fixture --init
```

Trong `.codex/config.toml` của project thử nghiệm, thay các đường dẫn mẫu bằng giá trị `$python`, `$launcher` và `$fixture`. TOML dùng chuỗi dấu nháy đơn để giữ dấu `\` trong đường dẫn Windows.

```toml
[mcp_servers.business_rag_fixture]
command = 'C:\work\business-rag\.venv\Scripts\python.exe'
args = ['C:\work\business-rag\tests\mcp_fixture.py', '--config', 'C:\work\rag-fixture\fixture.yaml']
startup_timeout_sec = 30
tool_timeout_sec = 120
```

Mở Codex trong project thử nghiệm. Kiểm tra `get_sync_status`, yêu cầu `sync_documents`, rồi tìm `FIX-01` bằng cả hai tool tìm kiếm. Dùng `document_id` và `section_id` trả về để gọi `get_document_section`. Dẫn chiếu của fixture là `https://example.test/fixture-rule` và vị trí block có trong `locations`. Lần sync thứ hai phải trả `up_to_date` với `embedded_chunks=0`. Bộ kiểm thử `tests/test_mcp_tools.py` tái lập các ca timeout, hủy, thử lại, gián đoạn giữa lúc ghi và thu hồi quyền qua stdio.

## Pilot Drive cục bộ

Dùng cấu hình OAuth Desktop đã cấp quyền đọc và khởi tạo kho pilot riêng với `init_storage`. Trong MCP client cục bộ, dùng cùng Python tuyệt đối và thay đối số launcher bằng `-m`, `business_rag.mcp_server`, `--config` và đường dẫn tuyệt đối tới cấu hình pilot. Xác nhận quyền Q4 trước khi dùng Codex để nhận trích đoạn VRB. Tránh mở cùng kho từ hai client.

Pilot VRB dùng `retrieval.rerank: false` để MCP trả thứ hạng hybrid/RRF. Đặt `OMP_NUM_THREADS` và `MKL_NUM_THREADS` bằng `4` trong môi trường khởi chạy MCP khi đối chiếu với cấu hình benchmark đã duyệt.

Yêu cầu sync lần đầu và đối chiếu `added`, `embedded_chunks` và các mã trong `issues` với danh mục Drive. Dùng nguyên cấu hình cho lần thứ hai. Kỳ vọng `up_to_date` và `embedded_chunks=0`. Kiểm tra `last_success_at` để đối chiếu lần hoàn tất đã ghi nhận. Giới hạn chờ của client áp dụng cho toàn bộ lời gọi, trong khi các giới hạn Drive và parser áp dụng cho từng bước phụ thuộc. Chừa thời gian cho chuẩn hóa PDF, tải model lần đầu và embedding trên CPU.

Tra cứu xét tài liệu trong phạm vi theo quyền đọc hiện hành trên Drive. Tài liệu thiếu thông tin duyệt, bản nháp hoặc bản cũ có thể xuất hiện. Nếu cấu hình cũ chứa `normalization.business_mapping`, ứng dụng bỏ qua trường này. Kho đã lập chỉ mục tiếp tục dùng được. Kết quả hiển thị revision kỹ thuật khi Drive cung cấp.

Sau khi client hủy hoặc hết thời gian chờ, gọi `get_sync_status`. `in_progress` báo worker vẫn bận. Khi thao tác kết thúc hoặc gặp `recovery_required`, dùng `sync_documents` để xác nhận hoặc phục hồi. Chỉ báo lần sync thành công khi nhận được `updated` hoặc `up_to_date` từ lời gọi sync. `partial_failure` giữ các tệp đã chốt và liệt kê các lỗi còn lại.

## Model CPU

Chạy từng model CPU trong một process riêng để đo cold và warm. Chọn cache ngoài thư mục dữ liệu với đủ dung lượng cho hai snapshot.

```powershell
$env:HF_HOME = Join-Path $env:LOCALAPPDATA 'business-rag\huggingface'
$env:OMP_NUM_THREADS = '4'
& $python .\tests\smoke_models.py --config .\config.example.yaml --model embedding
& $python .\tests\smoke_models.py --config .\config.example.yaml --model reranker
```

`snapshot_seconds` đo thời gian tìm snapshot và tải phần còn thiếu. `snapshot_cache_hit` cho biết snapshot đã đầy đủ khi bắt đầu lệnh. `cold_seconds` gồm lần load model và suy luận đầu tiên trong process mới. `warm_seconds` đo lần suy luận kế tiếp trên cùng instance.

## Evaluation và nghiệm thu

Cài dependency đã khóa cho cả runner và fixture. Lệnh Framework Eval tự tạo kho thử, chạy corpus tham chiếu tiếng Việt bằng model CPU đã pin và so sánh ba chế độ trên cùng snapshot. Dùng tên mới cho thư mục làm việc và tệp báo cáo mỗi lần chạy.

```powershell
uv sync --locked --offline --group dev --group eval
.\.venv\Scripts\python.exe -m evaluation.benchmark framework --config config.example.yaml --work-dir evaluation/reports/framework-work --report evaluation/reports/framework.json --k 3 --threads 4 --cold-samples 3
```

Benchmark chạy ngoài mạng cho Hugging Face và cần snapshot model trong cache. Mỗi mẫu cold đo truy vấn đầu tiên trong một tiến trình mới. Nhóm warm đo các câu hỏi sau khi nạp model và chạy warm-up. Báo cáo lưu số mẫu, P95, lỗi và peak working set. Phép đo sync chạy lần đầu và lặp lại trên cùng kho thử.

Dùng [dataset mẫu](../evaluation/dataset.example.json) làm mẫu định dạng. Lưu Golden Dataset và báo cáo nghiệp vụ cục bộ trong `evaluation/datasets/` và `evaluation/reports/`. Chọn tập `tuning` để điều chỉnh. Trước khi truy xuất, đóng tiến trình MCP đang giữ kho dự án.

```powershell
.\.venv\Scripts\python.exe -m evaluation.runner --config config.local.vrb.yaml --dataset evaluation/datasets/vrb.json --split tuning --mode hybrid-rerank --k 3 --report evaluation/reports/vrb-tuning.json
.\.venv\Scripts\python.exe -m evaluation.benchmark sync --config config.local.vrb.yaml --work-dir evaluation/reports/vrb-sync-work --report evaluation/reports/vrb-sync.json
```

Trong lần nghiệm thu, dùng lệnh sau với K và cấu hình đã chốt. Tệp criteria JSON chứa `dataset_fingerprint` từ báo cáo chạy trên dataset đã duyệt, `reviewer`, `approval_reference`, `minimum_metrics` với ngưỡng Recall và MRR hoặc nDCG như `recall@3` và `ndcg@3`, cùng `max_warm_p95_seconds`, `max_initial_sync_seconds` và `max_no_op_sync_seconds`. Các mục `permissions`, `idempotency`, `recovery` và `coding` dùng đối tượng có `passed` và `reference` trỏ đến kết quả kiểm chứng. Xác nhận quyền sử dụng trước khi đưa trích đoạn VRB vào Codex.

```powershell
.\.venv\Scripts\python.exe -m evaluation.benchmark project --config config.local.vrb.yaml --dataset evaluation/datasets/vrb.json --split acceptance --mode hybrid-rerank --k 3 --criteria evaluation/datasets/vrb-criteria.json --sync-report evaluation/reports/vrb-sync.json --report evaluation/reports/vrb-acceptance.json
```

Đọc `acceptance.status` và các danh sách `missing`, `failed` trong báo cáo. Dùng case ID và chỉ số kỳ vọng để đối chiếu với Golden Dataset trong phạm vi dự án.
