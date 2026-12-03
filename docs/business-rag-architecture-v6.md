# Business Knowledge RAG — Kiến trúc hệ thống

> Mục tiêu: cung cấp tri thức nghiệp vụ từ Google Drive cho Claude Code / Codex qua MCP. Sử dụng BGE-M3 local, Qdrant Hybrid Search và BGE Reranker. Đồng bộ tăng dần theo yêu cầu của Agent, lưu trạng thái bằng JSON và đánh giá chất lượng khi phát triển RAG Template và khi khởi tạo từng dự án mới. Mỗi dự án sử dụng một bản clone ứng dụng chạy trực tiếp trên máy với cấu hình nguồn và dữ liệu riêng.

## 1. Kiến trúc tổng thể

Các nhóm chức năng trong sơ đồ runtime đều thuộc cùng một process Python của dự án; Google Drive là nguồn bên ngoài, Eval là công cụ phát triển độc lập.

```mermaid
flowchart TB
    subgraph CLIENT["AI Coding Agents"]
        A["Claude Code / Codex"]
    end
    subgraph APP["Python Application — MCP and orchestration"]
        M["MCP Server"]
        AUTH["Authentication + Authorization"]
        S["On-demand Sync Service"]
        R["RAG Retrieval Service"]
        M --> AUTH
        AUTH -->|"sync_documents"| S
        AUTH -->|"search / get section"| R
    end
    A <-->|"MCP stdio"| M
    subgraph ING["Incremental Ingestion"]
        DET["Detect + reconcile changes"]
        D{"Change type?"}
        P["Parse + structure-aware chunking"]
        IDX["Indexer + reconcile old chunks"]
        META["Metadata / ACL update or delete"]
        NO["Return up_to_date"]
        S --> DET --> D
        D -->|"Content changed / new"| P --> IDX
        D -->|"Metadata / removal"| META
        D -->|"No changes"| NO
    end
    DRIVE["Google Drive API"] <--> DET
    ST["JSON Sync State"]
    DET <--> ST
    IDX -->|"Pending / commit"| ST
    META -->|"Pending / commit"| ST
    subgraph MODEL["Local Model Runtime — in-process"]
        EMB["BGE-M3: Dense 1024 + Sparse"]
        RANK["BGE-Reranker-v2-M3"]
        RT["FlagEmbedding + PyTorch CPU/CUDA"]
        EMB -.-> RT
        RANK -.-> RT
    end
    Q[("Qdrant Local: project storage")]
    IDX <-->|"Embed changed chunks"| EMB
    IDX -->|"Confirmed write"| Q
    META -->|"Confirmed write"| Q
    NO --> S
    IDX --> S
    META --> S
    S -->|"Sync report"| M
    R <-->|"Embed query"| EMB
    R <-->|"Filtered Hybrid Search + RRF"| Q
    R <-->|"Candidate texts + relevance scores"| RANK
    R -->|"Evidence + source + index freshness"| M
    subgraph DEV["Development only — manual evaluation"]
        GOLD["Framework / Project Golden Dataset"] --> EV["Shared Eval Runner: ranx / Pytest"]
        EV --> REPORT["Baseline / Project Eval Report"]
    end
    EV -.->|"Test queries"| R
    R -.->|"Evidence"| EV
    classDef model fill:#e0f2fe,stroke:#0284c7,color:#0c4a6e
    classDef storage fill:#fce7f3,stroke:#be185d,color:#831843
    classDef dev fill:#f3e8ff,stroke:#9333ea,color:#581c87
    class EMB,RANK,RT model
    class Q,ST storage
    class GOLD,EV,REPORT dev
```

## 2. Nguyên tắc đồng bộ theo yêu cầu

- Đồng bộ chỉ được kích hoạt khi Agent gọi `sync_documents` theo yêu cầu của người dùng hoặc được người dùng cho phép trước một tác vụ coding.
- Lần đầu: lập chỉ mục toàn bộ tài liệu thuộc scope cấu hình. MVP: mỗi lần Agent yêu cầu, quét danh sách file theo scope và đối chiếu JSON manifest.
- Scope là project / Drive folder đã cấu hình phía server; không cho agent tùy ý mở rộng quyền truy cập.
- Kiểm tra pipeline/model fingerprint khi mở index. Dùng file ID, revision/version hoặc modifiedTime, hash nội dung chuẩn hóa và metadata để phát hiện thay đổi. Không giả định Google Docs có `md5Checksum` như file nhị phân.
- Khi không có thay đổi liên quan: không parse, không embedding, không rerank, không ghi lại vector. Cập nhật `last_checked_at`.
- Khi tài liệu mới hoặc nội dung thay đổi: parse, chunk, tái sử dụng embedding của chunk giống hệt nếu cache hợp lệ; chỉ embed chunk mới/thay đổi. MVP có thể re-embed toàn bộ chunk của riêng file thay đổi nếu chưa có chunk cache.
- Metadata, version, URL, ACL thay đổi nhưng nội dung embedding không đổi: cập nhật payload, không embedding lại. File bị xóa, di chuyển ra khỏi scope hoặc bị thu hồi quyền truy cập đã xác nhận: xóa/vô hiệu hóa point tương ứng.
- Nếu Drive API lỗi, không kết luận tài liệu đã bị xóa hay kho dữ liệu đã cập nhật đầy đủ. Báo lỗi/partial failure và cho phép retry.

### Phát hiện thay đổi an toàn

Quét đầy đủ danh sách file theo scope, xử lý phân trang và đối chiếu với manifest. Chỉ xác nhận tài liệu đã bị loại khỏi scope sau khi hoàn tất kiểm tra nguồn thành công. Đối chiếu lại phạm vi khi thư mục được di chuyển hoặc quyền truy cập thay đổi.

## 3. Sequence diagram — Agent yêu cầu cập nhật

```mermaid
sequenceDiagram
    actor U as Developer
    participant A as AI Coding Agent
    participant M as MCP Server
    participant S as Sync Service
    participant ST as JSON Sync State
    participant D as Google Drive API
    participant E as BGE-M3
    participant Q as Qdrant
    U->>A: Cập nhật tài liệu nghiệp vụ mới nhất
    A->>M: sync_documents(project_id)
    M->>M: Xác thực quyền sync và scope
    M->>S: Đồng bộ theo yêu cầu
    S->>ST: Acquire file lock + đọc JSON manifest
    S->>S: Phục hồi pending operations nếu có
    S->>D: Scoped scan
    D-->>S: File mới, thay đổi, bị xóa, metadata
    alt Không có thay đổi liên quan
        S->>ST: Lưu last_checked_at
        S-->>M: up_to_date, embedded_chunks=0
    else Có thay đổi
        loop File mới hoặc thay đổi nội dung
            S->>D: Tải / export nội dung
            S->>S: Parse + chunk + so sánh fingerprint
            opt Có chunk cần embedding
                S->>E: Batch embed changed chunks
                E-->>S: Dense + Sparse
            end
            S->>ST: Atomic write pending operation
            S->>Q: Upsert chunk mới + reconcile chunk cũ
            Q-->>S: Xác nhận write hoàn tất
            S->>ST: Commit file manifest + clear pending
        end
        opt Metadata/ACL thay đổi hoặc file bị loại bỏ
            S->>ST: Ghi pending cho file bị ảnh hưởng
            S->>Q: Update payload / delete / deactivate
            Q-->>S: Xác nhận write hoàn tất
            S->>ST: Commit file manifest + clear pending
        end
        alt Tất cả cập nhật thành công
            S->>ST: Atomic write manifest, last_success_at
            S-->>M: updated + thống kê
        else Có lỗi cập nhật
            S->>ST: Atomic write trạng thái lỗi
            S-->>M: partial_failure / failed + chi tiết
        end
    end
    Note over S,ST: Giải phóng scope lock khi kết thúc, kể cả lỗi
    M-->>A: Sync report
    A-->>U: Thông báo kết quả
```

Các kiểm tra vận hành gồm xử lý lỗi API, xác nhận ghi Qdrant và đối chiếu trạng thái.

## 4. MCP Tools

| Tool | Mục đích | Quyền |
|---|---|---|
| `sync_documents(project_id)` | Kiểm tra và cập nhật tài liệu thuộc scope | Sync operator |
| `get_sync_status(project_id)` | Xem trạng thái và lần kiểm tra/đồng bộ cuối | Read scope |
| `search_business_rules(query, project_id, module?)` | Hybrid Search + Rerank | Read scope + ACL |
| `search_documentation(query, project_id, filters?)` | Truy xuất tài liệu | Read scope + ACL |
| `get_document_section(document_id, section_id)` | Đọc phần tài liệu cụ thể | Read scope + ACL |

Tên và schema trên là giao diện đề xuất, không phải công cụ MCP đã được triển khai. Không cho phép nội dung trong tài liệu tự kích hoạt sync hoặc thay đổi quyền. Credentials Drive chỉ lưu cục bộ phía ứng dụng, ngoài Git; MCP sử dụng quyền của tài khoản local được cấu hình.

Ví dụ Agent gọi tool:

```json
{
  "project_id": "ERP"
}
```

Phản hồi minh họa khi không có thay đổi:

```json
{
  "status": "up_to_date",
  "project_id": "ERP",
  "added": 0,
  "updated": 0,
  "metadata_updated": 0,
  "removed": 0,
  "embedded_chunks": 0,
  "last_checked_at": "2026-12-01T15:11:00+07:00"
}
```

Phản hồi minh họa khi có thay đổi:

```json
{
  "status": "updated",
  "project_id": "ERP",
  "added": 2,
  "updated": 1,
  "metadata_updated": 1,
  "removed": 1,
  "embedded_chunks": 18,
  "last_checked_at": "2026-12-01T15:11:00+07:00",
  "last_success_at": "2026-12-01T15:12:00+07:00"
}
```

Trạng thái: `up_to_date`, `updated`, `partial_failure`, `failed`, `in_progress`. Mỗi MCP instance cố định một project từ cấu hình; nếu tool nhận `project_id` thì phải khớp project đã cấu hình. MVP sử dụng lời gọi blocking trong giới hạn timeout của MCP/client. Nếu vượt giới hạn, trả trạng thái chưa hoàn tất hoặc lỗi để Agent kiểm tra và yêu cầu lại. Agent không báo thành công nếu chưa có kết quả hoàn tất.

## 5. Sequence diagram — Retrieval

```mermaid
sequenceDiagram
    participant A as AI Coding Agent
    participant M as MCP Server
    participant R as Retrieval Service
    participant S as Sync State
    participant E as BGE-M3
    participant Q as Qdrant
    participant K as BGE Reranker
    A->>M: search_business_rules(query, project_id, module)
    M->>R: Query + authenticated identity
    R->>S: Read JSON state under scope lock
    R->>R: Reject affected scope if pending / inconsistent
    R->>R: Validate scope + permission policy
    R->>E: Embed query
    E-->>R: Dense + Sparse
    R->>Q: Hybrid Search with authorized filters
    Note over Q: Dense Top 50 + Sparse Top 50, RRF Top 30
    Q-->>R: Candidate chunks + metadata
    R->>R: Verify current access if required by ACL policy
    R->>K: Query + authorized candidate texts
    K-->>R: Relevance scores
    R->>R: Select Top 5-10 + source references
    Note over R,S: Giữ scope lock đến khi đọc xong evidence nhất quán
    R-->>M: Evidence + version + freshness status
    M-->>A: Context + citations
    A->>A: Implement code + business acceptance tests
```

Retrieval không gọi sync và không tự ghi Qdrant. MVP giữ scope lock trong quá trình đọc evidence hoặc trả trạng thái bận; không giữ lock khi Agent thực hiện coding. `last_checked_at` chỉ là thời điểm kiểm tra gần nhất, không chứng minh tài liệu vẫn mới nhất hiện tại. Khi cập nhật thất bại hoặc đang chạy, trả trạng thái rõ ràng. Agent nên yêu cầu sync trước khi sử dụng thông tin cần độ mới cao.

## 6. Qdrant và Sync State

Mỗi point chứa named vectors `dense` (1024, Cosine), `sparse` (token IDs, weights) và payload: `document_id`, `chunk_id`, `project_id`, `module`, `rule_id`, `section`, `content`, `source_url`, `version`, `status`, `acl`, `content_hash`, `embedding_version`, `updated_at`.

### JSON Sync State

Mỗi bản clone có một thư mục dữ liệu riêng; mỗi scope đồng bộ có một file JSON riêng trên ổ đĩa local. JSON chỉ lưu manifest và trạng thái đồng bộ; nội dung chunk và vector vẫn nằm trong Qdrant.

```text
data/
├── sync/
│   └── erp-project/
│       ├── sync_state.json
│       └── sync_state.json.lock
└── qdrant/
```

Ví dụ `sync_state.json` (giá trị minh họa):

```json
{
  "schema_version": 1,
  "project_id": "erp-project",
  "source": {
    "type": "google_drive",
    "folder_id": "folder_001"
  },
  "last_checked_at": "2026-12-01T08:00:00Z",
  "last_success_at": "2026-12-01T08:00:00Z",
  "status": "up_to_date",
  "pipeline": {
    "embedding_model": "BAAI/bge-m3",
    "embedding_dimensions": 1024,
    "pipeline_version": "1.0"
  },
  "documents": {
    "drive_file_001": {
      "name": "Order Management BRD",
      "source_version": "3",
      "modified_time": "2026-12-01T07:00:00Z",
      "content_hash": "sha256:example-content",
      "metadata_fingerprint": "sha256:example-metadata",
      "chunk_count": 2,
      "chunk_ids": [
        "b9c55d0a-8e2a-4ec4-9501-049bd07b9b81",
        "04ab3dca-1f84-4b14-80c2-724a0f0fb6b1"
      ],
      "status": "synced"
    }
  },
  "pending_operations": {},
  "last_error": null
}
```

### Repository và tính nhất quán

- `SyncStateRepository` cung cấp `load(scope)`, `save(scope, state)` và cơ chế khóa theo scope; triển khai bằng `JsonSyncStateRepository`.
- Dùng `filelock` trên cùng thư mục dữ liệu local để khóa toàn bộ quá trình sync theo scope, từ đọc manifest tới ghi trạng thái cuối. Nếu đang có sync, trả `in_progress` hoặc chờ trong giới hạn timeout. Mọi writer phải tuân thủ cùng cơ chế khóa.
- Atomic write: ghi JSON vào file tạm cùng thư mục, flush + fsync, sau đó `os.replace` vào file chính; fsync thư mục cha trên hệ điều hành hỗ trợ nếu cần độ bền khi mất điện. Không ghi đè trực tiếp file đang dùng. Kiểm tra schema và không tự coi JSON lỗi là manifest rỗng.
- Trước khi thay đổi Qdrant, ghi bền vững `pending_operations` cho file bị ảnh hưởng (operation, file ID, phiên bản/IDs cũ và đích nếu đã xác định). Đây là dấu hiệu phục hồi sau crash, không phải xác nhận đã sync.
- Qdrant: dùng point ID xác định (UUID hợp lệ), upsert/delete idempotent với xác nhận hoàn tất (`wait=true`); dọn chunk cũ không còn hợp lệ, bao gồm chunk dư khi file bị rút ngắn. Chỉ cập nhật manifest `synced` và xóa pending sau khi toàn bộ thao tác tương ứng thành công.
- Nếu bị crash giữa Qdrant và JSON, lần sync tiếp theo phải xử lý pending trước khi kết luận `up_to_date`, đối chiếu point theo project/file ID và phục hồi hoặc hoàn tất phiên bản đích. Không chỉ dựa vào modifiedTime trong trường hợp này.
- Với MVP một Application instance, khóa cả retrieval theo scope trong lúc sync hoặc từ chối/loại trừ scope đang cập nhật hay có pending chưa phục hồi. Không giả định thao tác Qdrant nhiều point có transaction cấp tài liệu; khóa và pending state tránh trả dữ liệu pha trộn. Trả lỗi/trạng thái rõ ràng nếu không thể phục vụ bằng index nhất quán.
- Khi một file lỗi, giữ trạng thái thành công cũ của file đó, ghi lỗi/pending và retry; các file đã thành công có thể commit riêng. `last_success_at` cấp scope chỉ tiến sau khi hoàn tất toàn bộ lần sync.
- Lần quét thành công mà không có thay đổi chỉ cập nhật thời điểm kiểm tra/trạng thái; không ghi vector hoặc chạy embedding/reranking.
- Nếu JSON mất/hỏng hoặc Qdrant storage bị reset, báo trạng thái không nhất quán và yêu cầu phục hồi manifest/index từ backup hoặc thực hiện full reconciliation/rebuild theo yêu cầu. Không tự xác nhận kho tri thức đã mới nhất.

```mermaid
flowchart TD
    S["Sync Service"] --> I["SyncStateRepository"]
    I --> J["JsonSyncStateRepository"]
    J --> L["Per-scope FileLock"]
    L --> F["sync_state.json"]
    J --> T["Temporary JSON + fsync"]
    T -->|"Atomic replace"| F
```

JSON phù hợp với MVP single-instance, tần suất đồng bộ thấp, số lượng tài liệu vừa phải.

### Phân quyền và độ mới

On-demand sync nghĩa là ACL và nội dung đã index có thể cũ giữa hai lần cập nhật. Nếu có nhiều người dùng hoặc quyền Drive có thể bị thu hồi, phải xác minh quyền hiện hành trước khi trả nội dung hoặc có cơ chế đảm bảo quyền tương đương; nếu không xác minh được, fail closed với tài liệu bị ảnh hưởng. Không dựa duy nhất vào ACL snapshot cũ. Với MVP single-user, giới hạn scope vào tài liệu mà người dùng đó được phép sử dụng và vẫn xử lý quyền bị thu hồi.

## 7. Evaluation — phát triển và khởi tạo dự án

Nguyên tắc: **Build once, evaluate per project.** Tái sử dụng cùng Evaluation Runner và metrics, nhưng kiểm chứng trên bộ tài liệu thực tế của từng dự án. Eval được thực hiện thủ công, độc lập với luồng đồng bộ và truy xuất thường ngày.

### 7.1 Hai cấp độ đánh giá

| Thành phần | Framework Eval | Project Eval |
|---|---|---|
| Mục đích | Xây dựng và tối ưu RAG Template | Xác nhận chất lượng trên tài liệu dự án cụ thể |
| Dataset | Bộ benchmark tham chiếu của template | Golden Dataset riêng của dự án |
| Runner / metrics | Python, ranx, Pytest | Tái sử dụng cùng runner và metrics |
| Cấu hình | Baseline mặc định của template | Kế thừa baseline, điều chỉnh nếu cần |
| Báo cáo | Baseline report | Project Eval Report riêng |
| Thời điểm | Khi phát triển template | Khi khởi tạo dự án mới, hoặc chủ động đánh giá lại khi cần |

### 7.2 Quy trình đánh giá

```mermaid
flowchart TD
    F["Framework Eval: reference dataset"] --> B["Default RAG baseline"]
    B --> C["Clone project + configure source"]
    C --> S["Initial document sync"]
    S --> G["Project Golden Dataset: reviewed queries"]
    G --> E["Shared Manual Eval Runner"]
    B --> E
    E --> M["Recall@K, MRR, nDCG, P95"]
    M --> D{"Chất lượng phù hợp?"}
    D -->|"Chưa"| T["Analyze failures + tune project config"] --> E
    D -->|"Có"| P["Save project configuration + report"]
    P --> R["Ready for AI Coding Agent"]
```

- Khi clone ứng dụng sang dự án mới, đồng bộ nguồn tài liệu trước, chuẩn bị Golden Dataset riêng rồi đánh giá bằng cấu hình mặc định. Chỉ tuning khi kết quả chưa đáp ứng mục tiêu của dự án.
- Đề xuất khởi đầu với 30–50 câu hỏi cho dự án nhỏ, 50–100 cho dự án trung bình; ưu tiên bao phủ các nghiệp vụ quan trọng hơn số lượng câu hỏi. Đây là số lượng tham khảo, không phải tiêu chuẩn cố định.
- Dataset gồm câu hỏi ngữ nghĩa, mã nghiệp vụ/API, ngoại lệ, câu hỏi cần nhiều tài liệu, phiên bản tài liệu, trường hợp thiếu bằng chứng và phân quyền. Mỗi test case có ID ổn định, câu hỏi, tài liệu/section mong đợi, relevance labels và các điều kiện kiểm tra phù hợp.
- AI Agent có thể hỗ trợ tạo dataset từ tài liệu nguồn; người hiểu nghiệp vụ cần kiểm tra nhãn và câu trả lời mong đợi. Dùng source document ID và section/rule ID ổn định để đối chiếu evidence khi thử các chiến lược chunking khác nhau. Giữ tập test độc lập với tập tuning.
- Đánh giá parsing, chunking, retrieval, reranking, phân quyền và latency. Dùng ranx/Pytest để đo Recall@K, Hit Rate@K, MRR, nDCG và P95; có thể dùng business acceptance tests để đánh giá Agent. Retrieval Eval dựa trên relevance labels không cần LLM judge.
- Báo cáo lưu project ID, dataset version, snapshot/fingerprint nguồn và index, model/pipeline version, cấu hình retrieval, kết quả từng metric và các test case thất bại. Ngưỡng chấp nhận được xác định theo yêu cầu nghiệp vụ và baseline của từng dự án.
- Nếu tuning thay đổi cấu hình ảnh hưởng đến index (embedding, chunking, parsing), xây dựng lại index phù hợp trước khi đánh giá. Các tham số chỉ ảnh hưởng retrieval có thể thử trên cùng index nếu tương thích.
- Sau khi chốt cấu hình, Agent sử dụng RAG bình thường. Developer có thể chạy lại Eval thủ công khi thay đổi đáng kể corpus hoặc pipeline, hoặc khi phát hiện chất lượng truy xuất suy giảm. Cập nhật tài liệu thông thường không kích hoạt Eval.

### 7.3 Tổ chức dữ liệu Eval theo dự án

```text
evaluation/
├── runner.py                     # Logic dùng chung
├── metrics.py                    # Metrics dùng chung
├── benchmark.py                  # So sánh cấu hình
├── datasets/
│   └── golden_dataset.json       # Riêng từng dự án
└── reports/
    └── evaluation_report.json   # Riêng từng dự án
```

Mỗi clone có dataset, báo cáo và cấu hình riêng; không sao chép Golden Dataset nghiệp vụ của dự án cũ sang dự án mới. Source code runner/metrics và baseline template được tái sử dụng. Dữ liệu đánh giá nhạy cảm được lưu trong phạm vi dự án có phân quyền phù hợp. Eval mở kho Qdrant test riêng hoặc chạy khi process MCP đã đóng kho dữ liệu của dự án.

## 8. Tech Stack và cấu hình

| Layer | Công nghệ |
|---|---|
| Source | Google Drive / Docs API |
| On-demand sync | Python + scoped reconciliation |
| Parsing | Docling / Google Workspace Export |
| Chunking | Structure-aware, 300–800 tokens tham khảo |
| Embedding | BAAI/bge-m3 (dense 1024 + sparse) |
| Reranker | BAAI/bge-reranker-v2-m3 |
| Runtime | FlagEmbedding + PyTorch (CPU/CUDA) |
| Model inference | Gọi trực tiếp FlagEmbedding trong process Python |
| Vector DB | Qdrant Local (`qdrant-client`, persistent path riêng) |
| Retrieval | Dense 50 + Sparse 50 → RRF 30 → Reranker 5–10 |
| Filters | Project, module khi có metadata, ACL và quyền hiện hành trên Drive |
| Sync State | JSON manifest theo scope + FileLock + atomic write |
| Integration | MCP Python SDK, stdio |
| Evaluation | Python, ranx, Pytest; shared runner, project-specific dataset/report |
| Execution | Python virtual environment, một bản clone cho mỗi dự án |
| Operations | Structured logs, sync status, latency, error reporting |

## 9. Chạy trực tiếp trên máy — Project-per-instance

### 9.1 Kiến trúc triển khai

```mermaid
flowchart TB
    subgraph HOST["Developer machine"]
        subgraph PA["Clone A — ERP"]
            AA["AI Coding Agent A"] <-->|"MCP stdio"| MA["Python app A"]
            MA --> SA["Sync + Retrieval modules"]
            SA <--> EA["In-process embedding + reranker"]
            SA <--> QA[("data/qdrant A")]
            SA <--> JA["data/sync A"]
            MA --> CA["config.yaml A"]
        end
        subgraph PB["Clone B — CRM"]
            AB["AI Coding Agent B"] <-->|"MCP stdio"| MB["Python app B"]
            MB --> SB["Sync + Retrieval modules"]
            SB <--> EB["In-process embedding + reranker"]
            SB <--> QB[("data/qdrant B")]
            SB <--> JB["data/sync B"]
            MB --> CB["config.yaml B"]
        end
        CACHE[("Shared Hugging Face model cache")]
        EA <--> CACHE
        EB <--> CACHE
    end
    SA <-->|"Authorized scope A"| DA["Google Drive folder A"]
    SB <-->|"Authorized scope B"| DB["Google Drive folder B"]
```

- Mỗi bản clone là một ứng dụng Python độc lập, gồm MCP, Sync, Retrieval, Model Runtime và Qdrant Local trong cùng process. AI Agent khởi chạy MCP qua stdio; log ghi stderr, không ghi vào luồng stdout của giao thức.
- Mỗi bản clone sử dụng virtual environment, cấu hình, credentials và thư mục dữ liệu riêng. Cấu hình cố định project và Drive folder được phép truy cập. Giải quyết đường dẫn tuyệt đối dựa trên vị trí file cấu hình, không dựa vào working directory của Agent.
- Qdrant Local lưu bền vững trực tiếp vào thư mục của dự án. Chỉ một process được mở một đường dẫn storage tại cùng thời điểm. Không mở cùng một kho dữ liệu từ hai phiên Agent hoặc Eval đồng thời; nếu bận, báo lỗi rõ ràng. Các dự án có storage khác nhau có thể chạy song song.
- Load model theo nhu cầu, tái sử dụng model đã load trong vòng đời process. Các clone dùng chung Hugging Face cache để giảm dung lượng đĩa; mỗi process vẫn có thể chiếm RAM/VRAM riêng. Pin model revision và dependency tương thích.
- Model cache có thể đặt tại thư mục người dùng thông qua `HF_HOME` trước khi import thư viện model. Lần đầu cần tải model và cài dependency; Google Drive cần mạng và xác thực hợp lệ.

### 9.2 Cấu trúc thư mục

```text
workspace/
├── erp-rag/
│   ├── .venv/
│   ├── config.yaml
│   ├── .env
│   ├── pyproject.toml
│   ├── src/business_rag/
│   ├── evaluation/
│   │   ├── datasets/
│   │   └── reports/
│   └── data/
│       ├── qdrant/
│       └── sync/erp-project/
│           ├── sync_state.json
│           └── sync_state.json.lock
└── crm-rag/
    ├── .venv/
    ├── config.yaml
    ├── .env
    ├── pyproject.toml
    ├── src/business_rag/
    ├── evaluation/
    │   ├── datasets/
    │   └── reports/
    └── data/
        ├── qdrant/
        └── sync/crm-project/
            ├── sync_state.json
            └── sync_state.json.lock
```

Repository lưu source code, dependency lockfile và `config.example.yaml`; loại `.venv/`, `.env`, credentials, `data/` và dữ liệu Eval nghiệp vụ nhạy cảm khỏi Git. Khi clone sang project mới, tạo cấu hình và kho dữ liệu mới, không sao chép index, manifest, Golden Dataset hoặc báo cáo nghiệp vụ của project cũ.

### 9.3 Cấu hình theo dự án

Ví dụ `config.yaml` của ERP (tên trường đề xuất, giá trị minh họa):

```yaml
project_id: erp-project
source:
  type: google_drive
  folder_id: ERP_DRIVE_FOLDER_ID
  credentials_env: GOOGLE_APPLICATION_CREDENTIALS
storage:
  qdrant_path: ./data/qdrant
  collection: business_knowledge
  sync_state_path: ./data/sync/erp-project/sync_state.json
models:
  embedding: BAAI/bge-m3
  reranker: BAAI/bge-reranker-v2-m3
  device: cpu
retrieval:
  dense_top_k: 50
  sparse_top_k: 50
  fusion_top_k: 30
  final_top_k: 10
```

CRM sử dụng cùng source code, đổi `project_id`, `folder_id`, đường dẫn state và credentials tương ứng. Collection có thể trùng tên giữa các clone vì storage độc lập. Không cho Agent sửa scope hoặc truyền đường dẫn tùy ý qua MCP Tool. Nếu cấu hình nguồn thay đổi trong clone hiện có, yêu cầu xác nhận khởi tạo index/state mới hoặc reconcile đầy đủ trước khi phục vụ truy vấn.

### 9.4 Khởi tạo Qdrant Local

```python
from pathlib import Path
from qdrant_client import QdrantClient

# root là thư mục chứa config.yaml đã xác thực.
client = QdrantClient(path=str(Path(root) / "data/qdrant"))
```

Sử dụng một client trong suốt vòng đời process; khởi tạo collection với named dense/sparse vectors, kiểm tra schema khi mở lại và đóng client khi thoát. Kiểm thử Hybrid Search + RRF với phiên bản `qdrant-client` đã pin; có thể thực hiện fusion theo thứ hạng tại Retrieval Module để bảo đảm hành vi mong đợi. Qdrant Local tìm kiếm chính xác trên dữ liệu nhỏ; latency/RAM tăng theo số chunk. Đây là lựa chọn MVP, cần xác nhận bằng Eval ban đầu, không coi là tương đương hoàn toàn với Qdrant server.

### 9.5 Cài đặt và tích hợp Agent

Khi nhiều phiên Codex cần dùng cùng index, khởi động một tiến trình RAG với `--transport streamable-http` rồi cấu hình các phiên tới cùng URL loopback. Tiến trình đó giữ Qdrant Local và điều phối một tool đang chạy tại một thời điểm trên các phiên. Xem [hướng dẫn Windows](windows-runtime.md#streamable-http-cho-nhiều-phiên-codex) để chuyển cấu hình client.

Quy trình dự kiến sau khi code ứng dụng được triển khai (ví dụ shell Unix):

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e .
cp config.example.yaml config.yaml
# Sửa config.yaml và thiết lập credentials cho dự án.
python -m business_rag.mcp_server --config ./config.yaml
```

MCP stdio được Agent khởi chạy; lệnh cuối chỉ minh họa entrypoint, không cần giữ một process stdio riêng trước khi Agent kết nối. Ví dụ cấu hình MCP cho client sử dụng JSON `mcpServers`:

```json
{
  "mcpServers": {
    "business-rag-erp": {
      "command": "/absolute/path/erp-rag/.venv/bin/python",
      "args": [
        "-m",
        "business_rag.mcp_server",
        "--config",
        "/absolute/path/erp-rag/config.yaml"
      ]
    }
  }
}
```

Đường dẫn trên là ví dụ Unix; Windows dùng `.venv/Scripts/python.exe`. Client Claude Code và Codex có cơ chế cấu hình riêng; dùng cấu hình project-local của client với command/args tương ứng, không giả định cả hai cùng dùng JSON. Credentials được cấu hình local và truyền cho process theo cách phù hợp, không ghi token vào tài liệu hoặc source code.

Sau khi kết nối, Agent gọi `sync_documents` khi người dùng yêu cầu, rồi `search_business_rules` hoặc `search_documentation` để lấy nghiệp vụ. Khi khởi tạo dự án mới, chuẩn bị Golden Dataset riêng và chạy Project Eval thủ công theo mục 7, sử dụng kho test riêng hoặc đóng MCP đang giữ storage trước khi chạy. Chốt cấu hình dự án trước khi sử dụng cho coding thường ngày.

## 10. Giả định và giới hạn

- Giả định triển khai: mỗi project một clone, một process sở hữu Qdrant Local storage, JSON manifest theo scope và scoped scan. Quy mô phù hợp là kho tài liệu vừa phải, một người dùng local; phải kiểm tra RAM, latency và hành vi hybrid trên dữ liệu thật. File lock, atomic write và pending operations phục vụ an toàn dữ liệu.
- Không tự đổi model hoặc tái index toàn bộ khi sync thông thường. Nếu đổi embedding model không tương thích, developer cần rebuild index và có thể đánh giá lại trong development.
- Reranker không phục hồi tài liệu bị retrieval bỏ sót. Top K/chunk size cần xác nhận bằng Project Eval ban đầu trên tài liệu của từng dự án.
- Local embedding không đồng nghĩa toàn bộ dữ liệu luôn local: context trả về coding agent có thể được gửi đến nhà cung cấp LLM.
- Độ mới của dữ liệu phụ thuộc vào thời điểm kiểm tra nguồn gần nhất.
- Kiến trúc và các schema là đề xuất, chưa triển khai, chưa chạy thử Google Drive/Qdrant/MCP và chưa benchmark trên tài liệu thực tế. Sơ đồ Mermaid được soạn ở dạng source Markdown, chưa xác nhận render bằng Mermaid renderer.

## 11. Tài liệu kỹ thuật tham chiếu

- [Qdrant Python Client — Local mode](https://github.com/qdrant/qdrant-client)
- [Qdrant Local implementation — storage locking and search](https://github.com/qdrant/qdrant-client/blob/master/qdrant_client/local/qdrant_local.py)
- [MCP Python SDK — run and transports](https://github.com/modelcontextprotocol/python-sdk/blob/main/docs/run/index.md)
