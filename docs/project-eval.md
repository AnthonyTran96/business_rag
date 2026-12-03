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

Lưu Golden Dataset, tiêu chí và báo cáo của từng đợt trong phạm vi dự án. Các thư mục `evaluation/datasets/` và `evaluation/reports/` đã được bỏ qua bởi Git. [Hướng dẫn vận hành và Framework Eval](windows-runtime.md#evaluation-và-nghiệm-thu)
