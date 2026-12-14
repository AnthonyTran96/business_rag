# Bàn giao và vận hành trên Windows

Dùng PowerShell trên Windows x64 với Git và `uv`. Thay đường dẫn nguồn trong ví dụ bằng URL hoặc đường dẫn Git của template. Dùng một thư mục mới cho mỗi dự án.

## Tạo clone và môi trường riêng

```powershell
$sourceRepo = 'C:\work\business-rag-template'
git clone --no-local -- $sourceRepo 'erp-rag'
Set-Location -LiteralPath .\erp-rag
uv sync --locked --no-default-groups
# Cài thêm dev/eval khi cần smoke test hoặc Project Eval.
uv sync --locked --group dev --group eval
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $python .\tests\smoke_dependencies.py
& $python -m pytest -q -p no:faulthandler
```

`uv` dùng phiên bản Python từ `.python-version`. Nếu đã có Python và tất cả artifact trong cache, có thể thêm `--offline` vào `uv sync`. Mỗi clone có `.venv` riêng. Pytest tạo kho tạm cho fixture. Để kiểm tra cài đặt, chạy `uv pip check --python $python` và `git diff --exit-code -- uv.lock`.

```powershell
Copy-Item .\config.example.yaml .\config.yaml
$config = (Resolve-Path .\config.yaml).Path
```

Trong `config.yaml`, điền `project_id`, `source.folder_id`, `source.credentials_path`, `source.token_path`, `storage.qdrant_path` và `storage.sync_state_path`. Chọn ID của đúng thư mục cần quét, kể cả khi thư mục đó nằm sâu trong Drive. RAG quét tệp ngay tại thư mục đã chọn và trong toàn bộ cây bên dưới. Đường dẫn tương đối tính từ tệp YAML. Giữ `credentials/`, `data/`, cấu hình local, dataset và report của dự án ngoài Git. Có thể kiểm tra với `git check-ignore config.yaml credentials/credentials.json credentials/token.json data/qdrant evaluation/datasets/golden.json evaluation/reports/project.json`.

Khi nâng cấp YAML cũ, kiểm tra lại thư mục sẽ được quét rồi xóa `source.allowed_branches`. Đặt cả `storage.qdrant_path` và `storage.sync_state_path` sang đường dẫn mới, khởi tạo bằng `init_storage`, rồi chạy đồng bộ lần đầu. Runtime sẽ báo lỗi nếu YAML vẫn chứa trường cũ hoặc nếu cặp Qdrant và manifest thuộc phạm vi quét theo nhánh trước đây. Giữ cặp dữ liệu cũ cùng phiên bản runtime cũ nếu cần quay lại.

### Thử model trên GPU NVIDIA

`models.device: cuda` chạy BGE-M3 và BGE reranker ở FP16. Cấu hình mặc định dùng `cpu`. Sau khi cài `.venv` theo lockfile, chạy script bằng PowerShell 7 để chuẩn bị `.venv-cuda` trong clone, rồi lấy đường dẫn Python để cấu hình launcher.

```powershell
& .\scripts\setup-cuda.ps1
$cudaPython = (Resolve-Path .\.venv-cuda\Scripts\python.exe).Path
```

Dùng bản sao cấu hình với `models.device: cuda`, `models.batch_size: 4` và hai đường dẫn lưu trữ dành riêng cho kho thử. Dùng `$cudaPython` cho `init_storage` và launcher MCP. Để so sánh với CPU, chạy cùng bộ tài liệu và Golden Dataset với cùng revision model, batch size và tham số truy xuất. Ghi riêng thời gian chuẩn hóa, embedding, đồng bộ tổng và P95 truy xuất.

## Cấp quyền và khởi tạo kho

Chuẩn bị OAuth Desktop client và parser theo định dạng nguồn. Dùng tài khoản có quyền đọc thư mục đã cấu hình. Kiểm tra trước các tệp cần Microsoft Word hoặc OCR. [Hướng dẫn nguồn Google Drive](drive-ingestion.md)

```powershell
& $python -m business_rag.drive_auth --config $config
& $python -m business_rag.init_storage --config $config
```

Kiểm tra từng lệnh có mã thoát 0 trước khi tiếp tục. `init_storage` liên kết collection với manifest. Dừng process đang mở Qdrant trước khi khởi tạo.

## Gắn Codex và đồng bộ

### Streamable HTTP cho nhiều phiên Codex

Đóng các phiên stdio hoặc Eval đang giữ kho. Từ thư mục RAG, chạy script trong PowerShell 7 và giữ cửa sổ mở. Script chọn Python theo `models.device` trong YAML.

```powershell
& .\scripts\start-mcp-http.ps1
```

Script mặc định dùng `config.yaml` của clone. Dùng `-Config` để chỉ định tệp YAML khác. Cổng mặc định là 8765. Nếu cần cổng khác, thêm `-Port 8766` và cập nhật URL bên dưới. Server chỉ lắng nghe trên `127.0.0.1`. Các client local dùng chung quyền theo YAML của RAG.

Trong `.codex/config.toml` của project Codex đã được tin cậy, dùng khối dưới đây. Nếu đã có cấu hình stdio cùng tên, thay cả khối và giữ tên MCP hiện có.

```toml
[mcp_servers.business_rag_erp]
url = "http://127.0.0.1:8765/mcp"
startup_timeout_sec = 30
tool_timeout_sec = 1800
```

Mở phiên Codex mới trong project và gọi `get_sync_status`. Các phiên cùng dùng một index. Khi một tool đang chạy, lời gọi hợp lệ đến từ phiên khác nhận `in_progress` và có thể thử lại khi thao tác kết thúc. Nhấn Ctrl+C trong terminal server để dừng và giải phóng kho. Khi quay lại stdio, dừng server HTTP trước rồi dùng cấu hình bên dưới.

### Stdio do Codex khởi chạy

Thêm cấu hình MCP vào `.codex/config.toml` của project. Thay `command` và tệp YAML bằng đường dẫn tuyệt đối từ `$python` và `$config`. Codex khởi chạy process stdio khi mở project.

```toml
[mcp_servers.business_rag_erp]
command = 'C:\work\erp-rag\.venv\Scripts\python.exe'
args = ['-m', 'business_rag.mcp_server', '--config', 'C:\work\erp-rag\config.yaml']
startup_timeout_sec = 30
tool_timeout_sec = 1800
```

Đặt `tool_timeout_sec` theo thời gian xử lý trên máy và corpus. Từ Codex, kiểm tra `get_sync_status` với `project_id` đã cấu hình, rồi yêu cầu `sync_documents`. Đối chiếu `added`, `updated`, `metadata_updated`, `removed`, `embedded_chunks`, `issues`, `last_checked_at` và `last_success_at`. Khi nguồn giữ nguyên, lần lặp trả `up_to_date` với `embedded_chunks=0`. Dùng `search_business_rules`, `search_documentation` rồi `get_document_section` để đối chiếu ID, URL, revision và vị trí dẫn chứng. Đo thời gian sync từ phía client hoặc bằng Eval benchmark. Báo cáo Eval đo riêng P95 cold/warm.

## Chẩn đoán vận hành

| Tín hiệu | Thao tác |
|---|---|
| Lỗi OAuth, `permission_denied` từ Drive, `network_error` hoặc `drive_verification_incomplete` | Kiểm tra mạng, quyền đọc và tải của tài khoản trong cây bắt đầu tại root và token của clone. Cấp lại token bằng `drive_auth` nếu cần. Kiểm tra `issues` của sync. |
| `embedding_failed` hoặc `rerank_failed` | Kiểm tra dung lượng đĩa, quyền ghi cache, kết nối Hugging Face và revision trong YAML. Chạy smoke model tương ứng để kiểm tra việc lấy snapshot và suy luận CPU. |
| `parse_failed`, `pdf_parse_timeout` hoặc lỗi OCR | Đối chiếu file ID và mã lỗi trong `issues`. Kiểm tra Word, cache Docling, Tesseract và ngân sách parser theo định dạng. Chạy `check_drive` để xem số đếm và lỗi chuẩn hóa. |
| `Qdrant storage is already in use` | Đóng MCP/Eval đang giữ cùng đường dẫn kho hoặc chọn kho thử độc lập. |
| `in_progress` hoặc client timeout | Gọi `get_sync_status` và chờ thao tác hiện tại kết thúc rồi kiểm tra lại. |
| `recovery_required` | Chạy lại `sync_documents` để xử lý pending. Xác nhận trạng thái cuối và thử đọc dẫn chứng. |
| `document_pipeline_sync_required` | Một hoặc nhiều tệp cần xử lý lại. Gọi `sync_documents` trên kho hiện tại rồi kiểm tra `issues`. |
| `pipeline_fingerprint_unavailable` | Kiểm tra bộ chuyển đổi hoặc tài nguyên parser theo định dạng của tệp lỗi. Khắc phục rồi chạy lại sync. |
| Mã kết thúc bằng `restore_or_rebuild` | Đối chiếu cặp kho, project, root, collection và pipeline. Làm theo quy trình sao lưu/phục hồi hoặc rebuild bên dưới. |
| `partial_failure` | Xem từng mã lỗi và chạy lại sync sau khi xử lý. Dùng `last_success_at` và `freshness.sync_status` để xác định lần đồng bộ hoàn tất gần nhất. |

## Quyền và trạng thái retrieval

Với `acl.policy: single-user`, ứng dụng dùng tài khoản OAuth Desktop của cấu hình local. `acl.can_read` cấp quyền tìm kiếm, đọc section và xem trạng thái đồng bộ. `acl.can_sync` cấp quyền đồng bộ. Hai quyền mặc định bật cho cấu hình đã có. Đặt `can_read: true` và `can_sync: false` để chạy chỉ đọc.

Dịch vụ Python trả `ok` khi có evidence và `insufficient_evidence` khi danh sách rỗng. `issue: drive_verification_incomplete` cho biết ít nhất một tài liệu cần dùng chưa xác minh được qua Drive. Kết quả chỉ chứa nội dung đã xác minh. `in_progress` nghĩa là chưa lấy được khóa. `recovery_required` yêu cầu chạy lại sync để xử lý thao tác đang dở. Mã kết thúc bằng `restore_or_rebuild` chỉ kho cần phục hồi hoặc dựng lại theo hướng dẫn trên.

`freshness.sync_status`, `last_checked_at` và `last_success_at` mô tả lần đồng bộ đã ghi nhận. Ví dụ, `partial_failure` cho biết lần sync gần nhất chưa hoàn tất dù vẫn có thể đọc evidence đã chốt và xác minh quyền hiện hành. Tra cứu giữ index ở chế độ chỉ đọc. Kiểm chứng luồng này với `& $python -m pytest -q tests/test_retrieval.py tests/test_drive_source.py tests/test_access.py`.

## Kiểm chứng Codex với fixture

Sao chép `config.example.yaml` vào một thư mục test riêng. Giữ `storage` trỏ vào kho mới trong thư mục đó. Launcher mô phỏng toàn bộ cây của `source.folder_id`.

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

## Sao lưu và phục hồi Qdrant và manifest

Chọn đúng cấu hình đang vận hành. Kiểm tra trạng thái sync đã chốt và ghi lại một dẫn chứng gồm document ID, section ID, revision, URL và vị trí. Nếu còn pending, chạy sync để phục hồi trước. Thoát Codex và chờ launcher kết thúc. Đóng mọi tiến trình Eval hoặc MCP khác đang giữ kho. Giữ kho đóng cho đến khi xác minh xong bản sao.

Dùng đường dẫn thực tế từ `storage.qdrant_path` và `storage.sync_state_path`. Chọn đích mới nằm ngoài thư mục dữ liệu gốc. Bản sao có thể chứa nội dung tài liệu, vì vậy lưu trong vị trí có quyền truy cập phù hợp. Giữ OAuth client và token tại đường dẫn được cấu hình riêng.

### Sao lưu cặp đã đóng

Chạy khối sau trong PowerShell từ root clone. Hai hàm kiểm tra danh sách tệp theo đường dẫn tương đối và SHA-256, rồi ghi `backup.json` khi xác minh xong.

```powershell
$ErrorActionPreference = 'Stop'
$qdrant = 'C:\work\erp-rag\data\qdrant'
$manifest = 'C:\work\erp-rag\data\sync\erp-project\sync_state.json'
$backup = 'D:\rag-backups\erp-2026-12-02'

function Get-RagPairInventory($storePath, $manifestPath) {
    $root = (Resolve-Path -LiteralPath $storePath).Path
    Get-ChildItem -LiteralPath $root -File -Recurse -Force |
        Sort-Object FullName |
        ForEach-Object {
            $relative = $_.FullName.Substring($root.Length + 1)
            $hash = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash
            "$hash qdrant/$relative"
        }
    $hash = (Get-FileHash -LiteralPath $manifestPath -Algorithm SHA256).Hash
    "$hash sync_state.json"
}

function Copy-RagPair($storePath, $manifestPath, $destination) {
    if (Test-Path -LiteralPath $destination) {
        throw "Choose a new destination: $destination"
    }
    $expected = @(Get-RagPairInventory $storePath $manifestPath)
    New-Item -ItemType Directory -Path $destination | Out-Null
    $storeCopy = Join-Path $destination 'qdrant'
    $manifestCopy = Join-Path $destination 'sync_state.json'
    Copy-Item -LiteralPath $storePath -Destination $storeCopy -Recurse -Force
    Copy-Item -LiteralPath $manifestPath -Destination $manifestCopy
    $actual = @(Get-RagPairInventory $storeCopy $manifestCopy)
    if (Compare-Object -ReferenceObject $expected -DifferenceObject $actual -CaseSensitive) {
        throw 'Qdrant and manifest copy did not pass verification.'
    }
    $expected
}

$state = Get-Content -LiteralPath $manifest -Raw -Encoding UTF8 | ConvertFrom-Json
if ($state.initializing -or !$state.last_success_at -or @($state.pending_operations.PSObject.Properties).Count) {
    throw 'Select an initialized store with a successful sync and no pending operations.'
}
$commit = git rev-parse HEAD
if ($LASTEXITCODE -ne 0) { throw 'Run this from the project clone.' }
$inventory = @(Copy-RagPair $qdrant $manifest $backup)
[ordered]@{
    commit = $commit
    created_at = (Get-Date).ToString('o')
    binding = $state.binding
    qdrant_path = $qdrant
    manifest_path = $manifest
    inventory = $inventory
} | ConvertTo-Json -Depth 8 |
    Set-Content -LiteralPath (Join-Path $backup 'backup.json') -Encoding UTF8
```

Nếu xác minh lỗi, giữ cấu hình hiện tại và thực hiện lại với đích mới sau khi xác định nguyên nhân. Dùng bản có `backup.json` và bộ hash khớp khi phục hồi.

### Phục hồi sang đường dẫn mới

Dùng cùng phiên PowerShell hoặc nạp lại hai hàm trên. Chọn đích mới, rồi đối chiếu hash trước khi chép.

```powershell
$ErrorActionPreference = 'Stop'
$backup = 'D:\rag-backups\erp-2026-12-02'
$restore = 'C:\work\erp-rag\data\recovered'
$copyStore = Join-Path $backup 'qdrant'
$copyManifest = Join-Path $backup 'sync_state.json'
$record = Get-Content -LiteralPath (Join-Path $backup 'backup.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$current = @(Get-RagPairInventory $copyStore $copyManifest)
if (Compare-Object -ReferenceObject @($record.inventory) -DifferenceObject $current -CaseSensitive) {
    throw 'Backup contents differ from backup.json.'
}
Copy-RagPair $copyStore $copyManifest $restore | Out-Null
```

Tạo một bản YAML mới bên cạnh cấu hình gốc, đổi `storage.qdrant_path` và `storage.sync_state_path` sang hai đường dẫn vừa phục hồi. Giữ project, thư mục nguồn, collection và pipeline tương thích với binding trong `backup.json`. Điểm vào MCP có thể mở trực tiếp cặp đã khởi tạo. Trỏ client vào cấu hình mới, kiểm tra `get_sync_status` rồi đọc lại dẫn chứng đã ghi, trước khi sync. Nếu Drive giữ nguyên, sync lặp trả `up_to_date` và `embedded_chunks=0`. Nếu nguồn đã đổi, xem số đếm và các mã lỗi của lần sync. Khi kho báo bất nhất, kiểm tra nguồn gốc của cả hai thành phần và binding trước khi thử bản sao khác.

### Khi Word hoặc parser của một định dạng thay đổi

Sau khi nâng cấp runtime, khởi động lại MCP để nạp mã mới. Khi Office thay đổi phiên bản, lần kiểm tra tiếp theo tự nhận diện fingerprint mới của tệp `.doc`. `get_sync_status.status` báo `document_pipeline_sync_required` còn `sync_status` giữ kết quả lần đồng bộ trước. Tìm kiếm bỏ qua các tệp cần xử lý lại và báo mã này trong `issue`. Đọc trực tiếp mục của tệp đó trả `insufficient_evidence`. Nếu việc xác minh Drive cũng gặp lỗi, `issue` ưu tiên báo lỗi xác minh quyền.

Gọi `sync_documents` trên cùng kho. Tệp có fingerprint cũ được tải và chuẩn hóa lại ngay cả khi revision Drive giữ nguyên. Khi các đoạn và payload giữ nguyên, chỉ manifest thay đổi và bộ đếm `metadata_updated` tăng. Tệp có nội dung thay đổi có thể cần embedding mới. Khi gặp lỗi theo tệp, kiểm tra `issues` rồi chạy lại sau khi khắc phục. Project Eval cần toàn bộ kho tương thích. Một lần sync lặp trên nguồn và runtime ổn định phải trả `up_to_date` với `embedded_chunks=0`.

### Dựng lại sau khi đổi phạm vi, schema hoặc pipeline toàn kho

Tạo cấu hình riêng với hai đường dẫn chưa dùng cho Qdrant và manifest. Áp dụng thay đổi dự kiến, lưu thành `config.local.rebuild.yaml` rồi chạy từ root clone.

```powershell
$rebuildConfig = (Resolve-Path .\config.local.rebuild.yaml).Path
& $python -m business_rag.init_storage --config $rebuildConfig
```

Dùng cấu hình mới trong MCP để sync từ nguồn. Kiểm tra số tệp, chunk, dẫn chứng và Project Eval trước khi chuyển client sang kho mới để sử dụng. Giữ nguyên cấu hình và cặp dữ liệu cũ trong thời gian kiểm chứng. Để quay lại, đóng process đang chạy và đổi đối số `--config` của MCP về tệp YAML cũ, rồi kiểm tra trạng thái và dẫn chứng.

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

Khi nhân bản, lặp lại các bước cài đặt, cấp OAuth, khởi tạo và sync với root nguồn của dự án mới. Mỗi clone dùng tài khoản có quyền trên nguồn được chỉ định, cùng tệp credentials và token ở đường dẫn riêng. Kiểm tra hai clone có project ID, root nguồn, Qdrant và manifest riêng. Dùng truy vấn có dấu hiệu đặc trưng của từng nguồn để đối chiếu dẫn chứng. Mỗi clone chuẩn bị và duyệt Golden Dataset riêng, lưu dataset và báo cáo cục bộ trong phạm vi truy cập của dự án.

Cài dependency đã khóa cho cả runner và fixture. Lệnh Framework Eval tự tạo kho thử, chạy corpus tham chiếu tiếng Việt bằng model CPU đã pin và so sánh ba chế độ trên cùng snapshot. Dùng tên mới cho thư mục làm việc và tệp báo cáo mỗi lần chạy.

```powershell
uv sync --locked --offline --group dev --group eval
.\.venv\Scripts\python.exe -m evaluation.benchmark framework --config config.example.yaml --work-dir evaluation/reports/framework-work --report evaluation/reports/framework.json --k 3 --threads 4 --cold-samples 3
```

Benchmark chạy ngoài mạng cho Hugging Face và cần snapshot model trong cache. Mỗi mẫu cold đo truy vấn đầu tiên trong một tiến trình mới. Nhóm warm đo các câu hỏi sau khi nạp model và chạy warm-up. Báo cáo lưu số mẫu, P95, lỗi và peak working set. Phép đo sync chạy lần đầu và lặp lại trên cùng kho thử.

Dùng [dataset mẫu](../evaluation/dataset.example.json) làm mẫu định dạng. Lưu Golden Dataset và báo cáo nghiệp vụ cục bộ trong `evaluation/datasets/` và `evaluation/reports/`. Chọn tập `tuning` để đo với baseline ghi trong Framework Eval và điều chỉnh khi cần. Lệnh đầu minh họa baseline dense của corpus tham chiếu hiện tại. Hai chế độ MCP hiện có là hybrid và hybrid có rerank, chọn qua `retrieval.rerank`. Đo lại chế độ dự kiến dùng trong MCP trước khi chốt. Trước khi Eval, đóng tiến trình MCP đang giữ kho dự án.

```powershell
& $python -m evaluation.runner --config $config --dataset evaluation/datasets/golden.json --split tuning --mode dense --k 3 --report evaluation/reports/project-tuning.json
& $python -m evaluation.benchmark sync --config $config --work-dir evaluation/reports/project-sync-work --report evaluation/reports/project-sync.json
```

Trong lần nghiệm thu, đặt `--mode`, K và các ngưỡng theo cấu hình đã chốt cho dự án. Tệp criteria JSON chứa `dataset_fingerprint` từ báo cáo chạy trên dataset đã duyệt, `reviewer`, `approval_reference`, `minimum_metrics` với ngưỡng Recall và MRR hoặc nDCG như `recall@5` và `ndcg@5`, cùng `max_warm_p95_seconds`, `max_initial_sync_seconds` và `max_no_op_sync_seconds`. Các mục `permissions`, `idempotency`, `recovery` và `coding` dùng đối tượng có `passed` và `reference` trỏ đến kết quả kiểm chứng. Báo cáo sync và truy xuất dùng cùng fingerprint nguồn. Để đo truy xuất trên chính kho thử của sync benchmark, sao chép cấu hình và trỏ hai đường dẫn lưu trữ tới `<work-dir>/qdrant` và `<work-dir>/state/sync_state.json`. Xác nhận quyền sử dụng trước khi đưa trích đoạn VRB vào Codex.

```powershell
& $python -m evaluation.benchmark project --config $config --dataset evaluation/datasets/golden.json --split acceptance --mode hybrid --k 5 --criteria evaluation/datasets/project-criteria.json --sync-report evaluation/reports/project-sync.json --report evaluation/reports/project-acceptance.json
```

Đọc `acceptance.status` và các danh sách `missing`, `failed` trong báo cáo. Dùng case ID và chỉ số kỳ vọng để đối chiếu với Golden Dataset trong phạm vi dự án. Kiểm tra project ID, phiên bản dataset, fingerprint nguồn/index và chế độ retrieval trước khi dùng báo cáo để chốt cấu hình.

## Hồ sơ diễn tập bàn giao

Ngày 2026-12-02, hai clone thử trên Windows dùng commit `aaaa16a`, Python 3.12.12 và môi trường ảo riêng. `git clone --no-local`, `uv sync --locked --offline --link-mode hardlink --group dev --group eval` và `uv pip check` chạy thành công cho cả hai. Mỗi môi trường có 173 package tương thích. SHA-256 của `uv.lock` giữ nguyên. Các điểm vào `init_storage`, `drive_auth`, `mcp_server`, `evaluation.runner` và `evaluation.benchmark` đều trả hướng dẫn CLI từ Python của từng clone.

| Kiểm chứng | Kết quả |
|---|---|
| MCP trên hai clone | Hai tiến trình mở đồng thời, mỗi clone gọi đủ năm tool, lập chỉ mục 1 tài liệu và 1 đoạn. Alpha sync đầu/lặp trong 12,791/0,033 giây, Beta trong 5,827/0,035 giây. Hai lượt lặp đều `up_to_date` với `embedded_chunks=0`. |
| Cách ly phạm vi | Hai clone có binding, point ID, document ID, URL và dấu hiệu truy vấn riêng. Gọi với project của clone kia trả `project_mismatch`. Đọc section của clone kia trả `insufficient_evidence`. `git check-ignore` xác nhận các đường dẫn dữ liệu thử nằm ngoài Git. |
| Sao lưu và phục hồi | Chạy hai khối PowerShell ở trên với đường dẫn của kho mẫu đã đóng. Đối chiếu SHA-256 của 4 tệp trong cặp. Bản phục hồi trả cùng dẫn chứng trước sync và lặp `up_to_date` trong 0,036 giây, tạo 0 embedding. Cặp ghép từ hai index bị từ chối với `index_binding_missing_or_changed_restore_or_rebuild`. |
| Rebuild và quay lại | Đổi root nguồn trên cặp cũ trả `binding_changed_restore_or_rebuild`. Khởi tạo đường dẫn mới và sync 1 tài liệu, 1 đoạn trong 5,822 giây. Lần lặp mất 0,042 giây và tạo 0 embedding. Mở lại cấu hình cũ trả đúng dẫn chứng ban đầu. |
| Project Eval | Dùng runner với baseline dense, K=1 và nhãn section riêng cho Alpha, Beta và kho dựng lại. Cả ba đạt Recall, Hit Rate, MRR và nDCG bằng 1,0, điều kiện revision đạt. Báo cáo Alpha và Beta có định danh dự án, fingerprint nguồn/index và phiên bản dataset tương ứng. |
| Hồi quy | `python -m pytest -q -p no:faulthandler` qua 156 test trong 116,78 giây. Bốn test tích hợp Word, PDF, OCR và tokenizer bỏ qua theo cấu hình mặc định. `openspec validate --specs --strict` qua 8 spec chính và kiểm tra strict cho change cũng qua. |

Diễn tập dùng Drive và model fixture. Các tệp credentials mẫu chỉ kiểm tra đường dẫn và cách ly clone. Quyền OAuth và chất lượng trên tài liệu thật dùng kết quả nghiệm thu VRB đã ghi. Dự án thật cần thiết lập OAuth, duyệt dataset và đo theo ngưỡng riêng. Script và báo cáo chi tiết của lần diễn tập được lưu cục bộ ở `evaluation/reports/handover-3089659e/`.
