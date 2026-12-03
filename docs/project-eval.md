# Chạy Project Eval cho Business RAG

Project Eval đo chất lượng truy xuất và thời gian xử lý trên tài liệu của một dự án. Chạy các lệnh PowerShell ở thư mục gốc của **clone Business RAG** sau khi đã cấp quyền Drive và đồng bộ thành công ít nhất một lần. [Hướng dẫn tạo clone và đồng bộ](clone-rag-project.md)

## 1. Chuẩn bị môi trường và Golden Dataset

```powershell
uv sync --locked --group dev --group eval
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
$config = 'config.yaml'
$dataset = 'evaluation/datasets/golden.json'
$runId = Get-Date -Format 'yyyyMMdd-HHmmss'
$mode = 'hybrid-rerank'
$k = 5
```

### Chọn thiết bị chạy Eval

- **CPU** dùng Python từ `.venv` và YAML có `models.device: cpu`.
- **GPU** dùng Python từ môi trường CUDA của clone và YAML có `models.device: cuda`. BGE-M3 chạy FP16 trên GPU. Với `hybrid-rerank`, reranker cũng chạy FP16 trên GPU.

Để chuẩn bị CUDA, chạy khối dưới đây bằng PowerShell 7 từ gốc clone sau khi đã cài nhóm `dev` và `eval` ở trên. Đặt `$trial` theo tên môi trường của clone. Nếu đã tạo môi trường này cho MCP, lệnh sẽ dùng lại nó. Các gói Eval được lấy từ `.venv` của clone.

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

$sourcePath = ConvertTo-Json -InputObject (Join-Path $ragRoot 'src') -Compress -EscapeHandling EscapeNonAscii
$packagePath = ConvertTo-Json -InputObject (Join-Path $ragRoot '.venv\Lib\site-packages') -Compress -EscapeHandling EscapeNonAscii
"import sys, site; sys.path.append($sourcePath); site.addsitedir($packagePath)" |
    Set-Content -Encoding ascii -LiteralPath (Join-Path $trial 'Lib\site-packages\business_rag_trial.pth')

& $cudaPython -c 'import torch; assert torch.cuda.is_available(); print(torch.__version__, torch.cuda.get_device_name(), torch.ones(1).cuda().item())'
if ($LASTEXITCODE -ne 0) { throw 'CUDA chua san sang trong Python da chon' }
$python = $cudaPython
```

Lệnh kiểm tra phải in phiên bản PyTorch có hậu tố `+cu126`, tên GPU và `1.0`. Tạo YAML riêng cho đợt GPU nếu `config.yaml` đang dùng CPU. Nếu clone đã có YAML CUDA, đặt `$config` thành đường dẫn tới tệp đó.

```powershell
$config = 'config.local.cuda.yaml'
if (-not (Test-Path -LiteralPath $config)) {
    Copy-Item -LiteralPath '.\config.yaml' -Destination $config
}
$runId = 'cuda-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
```

Trong mục `models` của YAML đã chọn, cập nhật các giá trị sau và giữ các revision đã ghim. `batch_size: 4` là mức đã thử trên RTX 3050 Ti Laptop 4 GB.

```yaml
models:
  device: cuda
  batch_size: 4
```

Khi so sánh CPU và GPU, dùng cùng Golden Dataset, nguồn tài liệu, revision model, batch size, mode và K. Chạy tuần tự mỗi thiết bị với `$runId` riêng, rồi dùng kho thử và báo cáo sync tương ứng cho bước nghiệm thu của từng lượt. Kiểm tra `models.device` trong báo cáo runner hoặc `results.<mode>.report.models.device` trong báo cáo benchmark.

Chọn `hybrid-rerank` nếu `retrieval.rerank: true`, hoặc `hybrid` nếu đặt `false`. Đặt K trong khoảng từ 1 đến `retrieval.final_top_k`. Các tiến trình benchmark dùng snapshot model sẵn trong cache Hugging Face. Hãy chạy thử tra cứu bằng chế độ đã chọn để tải đủ model trước khi benchmark.

Dùng [dataset mẫu](../evaluation/dataset.example.json) để soạn `golden.json`. Mỗi ca có ID riêng, câu hỏi, tập `tuning` hoặc `acceptance` và dẫn chứng kỳ vọng. Với `level: section`, dùng `document_id` và điền `section_id` vào `evidence_id`. Lấy hai giá trị từ kết quả MCP và kiểm tra với tài liệu gốc. Gán `relevance` có `grade` cho các ca cần đánh giá xếp hạng. Dùng `conditions` để kiểm tra dẫn chứng bắt buộc, dẫn chứng bị loại, revision hoặc trạng thái `insufficient_evidence`.

Giữ câu hỏi nghiệm thu riêng khỏi tập dùng để điều chỉnh cấu hình. Bộ dữ liệu dùng cho nghiệm thu cần có đủ hai tập và bao phủ bảy nhóm `semantic`, `identifier`, `exception`, `multi_document`, `revision`, `missing_evidence` và `access`. Tập `acceptance` cần có các ca gắn nhãn `relevance` để tính các chỉ số xếp hạng. Người phụ trách nghiệp vụ duyệt câu hỏi, dẫn chứng và các điều kiện trước khi chốt bộ dữ liệu.

## 2. Chạy tuning trên kho của dự án

Đóng phiên Codex hoặc tiến trình MCP đang giữ kho Qdrant trước khi chạy trên cùng đường dẫn.

```powershell
$tuningReport = "evaluation/reports/tuning-$runId.json"
& $python -m evaluation.runner --config $config --dataset $dataset --split tuning --mode $mode --k $k --report $tuningReport
```

Xem `metrics` và từng phần tử trong `cases`. Dùng `missed_relevance` để tìm dẫn chứng bị bỏ sót, `condition_failures` để xem điều kiện sai và `issue` để tìm lỗi vận hành. Nếu thay đổi cấu hình ảnh hưởng index, dựng lại và đồng bộ kho tương ứng trước khi đo lại. Chốt mode và K trên tập `tuning` trước khi chạy nghiệm thu.

## 3. Đo sync và chuẩn bị kho nghiệm thu

Benchmark đọc cùng nguồn Drive và tạo kho thử riêng để đo lần sync đầu và lần lặp. Mỗi lần chạy dùng thư mục làm việc và tên báo cáo mới.

```powershell
$work = "evaluation/reports/sync-work-$runId"
$syncReport = "evaluation/reports/sync-$runId.json"
& $python -m evaluation.benchmark sync --config $config --work-dir $work --report $syncReport
```

Trong báo cáo, kiểm tra `sync.runs.initial.status` là `updated`, `sync.runs.repeat.status` là `up_to_date`, `sync.runs.repeat.embedded_chunks` bằng 0 và `sync.no_op` là `true`.

```powershell
$evalConfig = "config.local.eval-$runId.yaml"
Copy-Item -LiteralPath $config -Destination $evalConfig
Write-Output "storage.qdrant_path = ./$work/qdrant"
Write-Output "storage.sync_state_path = ./$work/state/sync_state.json"
```

Mở YAML mới và đặt hai trường `storage` theo các đường dẫn vừa in. Giữ nguyên cấu hình nguồn, model và pipeline. Dùng đúng kho thử vừa đồng bộ để báo cáo sync và truy xuất có cùng fingerprint nguồn.

## 4. Ghi tiêu chí nghiệm thu

Tạo `evaluation/datasets/project-criteria.json`. Lấy `dataset_fingerprint` từ báo cáo runner trên đúng tệp Golden Dataset đã duyệt. Fingerprint tính trên cả hai tập, nên nếu chỉnh dataset sau lần chạy tuning, hãy tạo báo cáo mới để lấy fingerprint mới.

```powershell
(Get-Content -Raw -Encoding utf8 -LiteralPath $tuningReport | ConvertFrom-Json).dataset_fingerprint
```

Ví dụ dưới đây minh họa định dạng JSON. Thay số liệu bằng ngưỡng đã thống nhất cho dự án. Cập nhật `passed` và `reference` theo kết quả kiểm chứng thực tế. Tên metric dùng đúng K đã chọn.

```json
{
  "dataset_fingerprint": "FINGERPRINT_TU_BAO_CAO",
  "reviewer": "TEN_NGUOI_DUYET",
  "approval_reference": "THAM_CHIEU_PHE_DUYET_DATASET",
  "minimum_metrics": {
    "recall@5": 0.8,
    "ndcg@5": 0.75
  },
  "max_warm_p95_seconds": 5,
  "max_initial_sync_seconds": 1800,
  "max_no_op_sync_seconds": 15,
  "permissions": {"passed": false, "reference": "THAM_CHIEU_KIEM_TRA_QUYEN"},
  "idempotency": {"passed": false, "reference": "THAM_CHIEU_SYNC_LAP"},
  "recovery": {"passed": false, "reference": "THAM_CHIEU_PHUC_HOI"},
  "coding": {"passed": false, "reference": "THAM_CHIEU_TAC_VU_CODING"}
}
```

`minimum_metrics` cần có Recall và ít nhất một trong MRR hoặc nDCG. Phần `permissions` ghi bằng chứng quyền đọc, `idempotency` ghi kết quả sync lặp, `recovery` ghi kết quả phục hồi sau gián đoạn và `coding` ghi bằng chứng một tác vụ coding dùng đúng dẫn chứng RAG.

## 5. Chạy nghiệm thu và đọc báo cáo

```powershell
$criteria = 'evaluation/datasets/project-criteria.json'
$acceptanceReport = "evaluation/reports/acceptance-$runId.json"
& $python -m evaluation.benchmark project --config $evalConfig --dataset $dataset --split acceptance --mode $mode --k $k --criteria $criteria --sync-report $syncReport --report $acceptanceReport
```

Đọc `acceptance.status` trong báo cáo JSON.

| Trạng thái | Cách đọc |
| --- | --- |
| `passed` | Đạt các tiêu chí đã duyệt. |
| `pending` | Xem `acceptance.missing` để bổ sung dữ liệu hoặc bằng chứng. Nếu thiếu số đo sync, đối chiếu `sync.source_fingerprint` trong báo cáo sync với `results.<mode>.report.snapshot.source` trong báo cáo nghiệm thu. |
| `failed` | Xem `acceptance.failed` và `acceptance.observed` để đối chiếu kết quả với ngưỡng. Với lỗi theo câu hỏi, xem `results.<mode>.report.cases`. |

Lưu Golden Dataset, tiêu chí và báo cáo của từng đợt trong phạm vi dự án. Các thư mục `evaluation/datasets/` và `evaluation/reports/` đã được bỏ qua bởi Git.
