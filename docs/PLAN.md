# Kế hoạch triển khai Business Knowledge RAG

Căn cứ [kiến trúc v6](business-rag-architecture-v6.md). Workspace hiện có tài liệu kiến trúc và chưa có mã ứng dụng. MVP chạy cục bộ trên Windows, mỗi dự án một bản clone, một process Python phục vụ MCP stdio và sở hữu kho Qdrant Local riêng. Đồng bộ Google Drive khi người dùng yêu cầu hoặc đã cho phép. Đánh giá retrieval chạy thủ công khi xây template và khi khởi tạo dự án.

## 1. Nguồn thử nghiệm và các quyết định đã chốt

Nguồn pilot là [HTC - VRB - Flexible Deposit](https://drive.google.com/drive/u/1/folders/15w_XHQ6Z539CQu1j0mY-Ajyk6pHII3jy), folder ID `15w_XHQ6Z539CQu1j0mY-Ajyk6pHII3jy`. Connector Drive đã liệt kê được `ISD` (1 `.docx`), `FSD` (1 `.docx`) và `URD` (1 `.doc`, 1 `.xlsx`) qua tài khoản công việc. Việc này xác nhận danh mục quan sát được qua connector. Quyền của credential ứng dụng và khả năng tải, parse hay lập chỉ mục sẽ được kiểm tra bằng pilot.

Áp dụng các xác nhận trong [questions.md](questions.md).

| Mục | Quyết định | Điều kiện cho bước phụ thuộc |
|---|---|---|
| Q1 | Pilot một người dùng qua OAuth Desktop với quyền đọc Drive. Người vận hành local yêu cầu sync qua MCP. | Khi chạy với Drive thật, bật Drive API, cấu hình OAuth client loại Desktop và đăng nhập bằng tài khoản có quyền đọc thư mục VRB. Lưu `credentials.json` và token OAuth trên máy, ngoài Git. |
| Q2 | Quét đệ quy folder root gồm `ISD`, `FSD`, `URD` và các thư mục con trong phạm vi. Bỏ shortcut. Giữ nguyên file nguồn, chuyển `.doc` sang `.docx` cục bộ nếu cần, lập chỉ mục `.xlsx` theo sheet/vùng bảng. | Kiểm chứng parser trên từng định dạng. Cấu hình loại trừ sheet hoặc vùng nếu được chỉ định trước sync thật. |
| Q3 | Dùng metadata, tên tệp, tiêu đề hoặc mapping cấu hình để xác định `module`, `rule_id`, trạng thái approved và phiên bản active. Giữ `unknown` khi chưa rõ trạng thái hoặc phiên bản và loại khỏi kết quả nghiệp vụ mặc định. Dùng Drive `version` để phát hiện thay đổi kỹ thuật. | Chủ tài liệu duyệt mapping thực tế trước nghiệm thu. Khi URD, FSD và ISD mâu thuẫn, áp dụng thứ tự ưu tiên nếu đã được chủ tài liệu chốt. Trường hợp chưa có quy tắc thì giữ dẫn chứng của các bản đủ điều kiện và báo mâu thuẫn. |
| Q4 | Ưu tiên tích hợp Codex qua MCP stdio. Chạy kiểm thử Codex bằng fixture giả lập trước. | Xác nhận Codex được phép nhận trích đoạn VRB trước khi đưa nội dung thật vào ngữ cảnh. |
| Q5 | Dùng CPU làm cấu hình khởi đầu. Đo RAM và P95 trên máy pilot để quyết định có cần CUDA. Chuẩn bị khoảng 30–50 câu nếu phù hợp corpus. | Chỉ định người hiểu nghiệp vụ duyệt Golden Dataset. Thống nhất ngưỡng Recall@K, MRR/nDCG, P95 và thời gian sync trước nghiệm thu. |

Có thể phát triển và kiểm thử bằng fixture trước khi cấu hình OAuth cho thư mục pilot. BGE-M3 và BGE Reranker v2 M3 tải công khai từ Hugging Face, chạy cục bộ và không yêu cầu token để tải mặc định.

## 2. Khởi tạo dự án và kiểm tra môi trường

- [ ] Kiểm tra Python, RAM, ổ đĩa và CUDA (nếu có). Tạo `.venv`, thử cài và chạy tối thiểu Docling, PyTorch, FlagEmbedding, `qdrant-client`, Drive/Docs API client, MCP Python SDK, `filelock`, Pytest và ranx. Chốt và pin các phiên bản đã chạy trên Windows cùng revision của hai model. Tách dependency runtime khỏi nhóm dev/eval khi phù hợp.
- [ ] Tạo `pyproject.toml`, lockfile, `config.example.yaml`, `.gitignore`, `src/business_rag/`, `tests/` và `evaluation/`. Tách cấu hình, Drive adapter, parser/chunker, model runtime, storage, sync, retrieval và MCP theo trách nhiệm. Đưa credentials, `.env`, config riêng, `.venv/`, `data/` và dữ liệu Eval nhạy cảm ra ngoài Git.
- [ ] Validate config lúc startup. Cố định `project_id`, root folder ID, đường dẫn data/state theo config, collection, ACL policy, device, model revision, batch size, timeout và Top K. Giải đường dẫn tương đối theo thư mục chứa config. Tách model cache (`HF_HOME`) khỏi dữ liệu dự án. Chỉ tạo kho mới qua luồng khởi tạo rõ ràng.
- [ ] Thử BGE-M3 trả dense 1024 và sparse token ID/weight hợp lệ, thử BGE reranker cho cặp query–chunk và đo cold/warm start. Dùng một Qdrant client trong suốt vòng đời process. Tạo collection có named vectors `dense` (Cosine) và `sparse`; thử persistence, hybrid/RRF, filter, xác nhận ghi và tranh chấp khi mở cùng path. Nếu hybrid API local không đáp ứng baseline, thử truy vấn dense/sparse riêng rồi RRF trong retrieval.
- [ ] Kiểm tra đường dẫn có khoảng trắng, dấu tiếng Việt và đường dẫn tuyệt đối tới `.venv\Scripts\python.exe` trên PowerShell. Dành stdout cho MCP stdio, ghi log có cấu trúc sang stderr hoặc tệp local theo cấu hình.

**Điều kiện qua bước** — Cài lại được từ lockfile và chạy smoke test model, Qdrant Local và MCP trên Windows bằng fixture.

## 3. Kết nối Drive và chuẩn hóa tài liệu

- [ ] Cấu hình OAuth Desktop quyền đọc theo Q1. Xác nhận đọc được root, liệt kê các thư mục con và tải thử từng định dạng đã duyệt theo Q2. Bật các tùy chọn Shared Drive khi nguồn thực tế yêu cầu. Lưu token/credentials ở máy local và loại khỏi log.
- [ ] Xây scoped scan đệ quy, xử lý phân trang đến hết, nhận biết danh sách không đầy đủ và giữ tập file ID đã thấy. Đối chiếu file ID, Drive version/modifiedTime, tên, parent, MIME, URL, quyền và khả năng tải. Dùng checksum nếu có cho file nhị phân và hash nội dung chuẩn hóa để so sánh nhất quán. Kiểm tra root và cây khi thư mục thay đổi phạm vi hoặc quyền.
- [ ] Triển khai download cho file nhị phân và đường export cho Google Workspace khi loại tương ứng được bật. Đặt timeout, retry có backoff cho lỗi tạm thời và giới hạn tải/export. Báo rõ tệp không hỗ trợ, lỗi quyền, lỗi parse và lần quét thiếu trang. Chỉ phân loại file bị loại khỏi scope sau lần quét hoàn chỉnh và kiểm tra cần thiết; lỗi API hoặc quyền root chưa rõ phải giữ trạng thái bất định.
- [ ] Dùng Docling và bộ chuyển đổi đã được kiểm chứng trên mẫu. Với `.xlsx`, giữ tên sheet, header, hàng/cột hoặc vùng nguồn để dẫn chứng. Với Word, giữ heading, mục, bảng và thứ tự đọc. Kiểm tra tiếng Việt, mã nghiệp vụ, ô gộp và bảng nhiều trang trên mẫu có các đặc điểm đó. Truyền metadata và trạng thái nghiệp vụ theo Q3.
- [ ] Chunk theo cấu trúc, bắt đầu thử dải 300–800 tokens. Giữ heading path, section/rule ID, bảng và thông tin định vị. Tạo `content_hash`, fingerprint metadata và UUID point xác định theo project, document và danh tính chunk. Chọn quy tắc nhất quán để phân biệt các đoạn trùng nội dung. Gắn revision và pipeline fingerprint cho dữ liệu index.

**Điều kiện qua bước** — Mỗi định dạng đã duyệt có mẫu parse kiểm tra được với định vị nguồn. Fixture bao phủ cây lồng nhau, phân trang, lỗi tải và truy cập không đầy đủ. Tệp cần chuyển đổi hoặc chưa phù hợp có nguyên nhân và quyết định xử lý rõ ràng trước pilot.

## 4. Lưu trữ và đồng bộ theo yêu cầu

- [ ] Triển khai `SyncStateRepository` và `JsonSyncStateRepository` theo scope. Validate schema, lưu trạng thái bằng file tạm cùng thư mục, flush, fsync và `os.replace`. Dùng `filelock` cho toàn bộ lần sync và quá trình đọc evidence. Khi không lấy được lock trong ngân sách thời gian, trả trạng thái bận. Duy trì liên kết giữa manifest và collection qua định danh nguồn, schema và pipeline fingerprint.
- [ ] Tạo payload theo v6 gồm project, document, chunk, section, content, URL, version, status, ACL, content hash và embedding version. Bổ sung dữ liệu định vị và cờ active phục vụ retrieval. Validate collection khi mở lại. Phát hiện JSON mất/hỏng, index mất, scope đổi hoặc pipeline không tương thích và báo cần phục hồi/rebuild có chủ đích.
- [ ] Trình tự sync gồm khóa scope, kiểm tra trạng thái và xử lý pending, quét nguồn, lập danh sách thay đổi, áp dụng theo từng file, chốt báo cáo rồi giải phóng khóa. Lần đầu index toàn scope đã duyệt. Lần lặp không đổi chỉ cập nhật trạng thái/thời điểm kiểm tra với `embedded_chunks=0`. Nội dung thay đổi thì parse/chunk/embed theo batch. MVP có thể embed lại các chunk của riêng file đổi nếu chưa có cache. Metadata/ACL đổi thì cập nhật payload. Tệp bị loại theo kết quả xác nhận thì xóa hoặc vô hiệu hóa point.
- [ ] Trước mọi thay đổi Qdrant, ghi bền vững `pending_operations` gồm loại thao tác, file ID, version và ID cũ/đích khi biết. Upsert, update và delete idempotent với xác nhận hoàn tất. Reconcile point dư sau khi tài liệu rút ngắn hoặc được chia lại. Commit manifest và xóa pending sau khi hoàn thành mọi thao tác của file. Recovery đọc cả Qdrant lẫn pending để hoàn tất hoặc phục hồi trạng thái nhất quán trước khi phục vụ scope.
- [ ] Cho phép commit theo file và báo lỗi từng file khi sync một phần. Trả `updated`, `up_to_date`, `partial_failure`, `failed` hoặc `in_progress` kèm số đếm, lỗi có thể hành động và thời điểm. `last_checked_at` ghi nhận lần kiểm tra, `last_success_at` chỉ tiến khi cả lần sync hoàn tất thành công. Chặn retrieval nếu dữ liệu có thể pha trộn do pending hoặc bất nhất. Khi lần sync lỗi nhưng index đã commit còn nhất quán, trả thông tin độ mới và áp dụng kiểm tra quyền hiện hành.

**Điều kiện qua bước** — Pytest kiểm tra lần chạy đầu, chạy lặp không embed/ghi vector, sửa nội dung, metadata-only, file rút ngắn, chuyển/xóa, lỗi Drive giữa trang, thu hồi quyền đã xác nhận, concurrent call và crash trước/sau ghi Qdrant. Retry phải khôi phục trạng thái hoặc báo lỗi rõ ràng, đồng thời giữ các mốc thời gian đúng.

## 5. Retrieval và kiểm soát truy cập

- [ ] Ánh xạ danh tính và quyền đọc/sync từ cấu hình tin cậy của process. Mọi tool xác thực scope; `project_id` truyền vào phải khớp project cấu hình. `get_document_section` dùng scope cố định của server và kiểm tra document/section trong scope. Chặn filter tùy ý làm mở rộng quyền hoặc chọn kho khác.
- [ ] Embed query BGE-M3, áp filter `project_id`, module khi có, approved, active version và ACL trước khi lấy candidate theo policy của từng tool. Bắt đầu dense 50 + sparse 50, RRF 30, rerank lấy 5–10. Giữ khóa đến khi đọc xong evidence nhất quán. Trả trạng thái bận hoặc bất nhất khi không thể phục vụ.
- [ ] Kiểm tra quyền Drive hiện hành trước khi đưa candidate vào reranker hoặc trả nội dung, kể cả truy xuất section trực tiếp. Kiểm tra phạm vi nếu có khả năng file đã di chuyển. Loại tài liệu bị thu hồi hoặc chưa xác minh được và báo tình trạng phù hợp. ACL snapshot dùng trong lọc ban đầu.
- [ ] Trả evidence với source URL, document/section/rule ID, vị trí, version, score khi phù hợp và trạng thái độ mới của index. Với truy vấn thiếu bằng chứng, trả kết quả trống hoặc tín hiệu thiếu bằng chứng theo tiêu chí Eval. Retrieval chỉ đọc, sync cần lời gọi riêng. Xử lý nội dung nguồn như dữ liệu và loại nội dung, token, credential khỏi log.

**Điều kiện qua bước** — Test tiếng Việt, mã nghiệp vụ/API, trùng nội dung, filter module, bản nháp/cũ, sai project, thu hồi quyền sau sync và lỗi xác minh. Tài liệu ngoài quyền không xuất hiện trong candidate đưa vào reranker hoặc trong phản hồi.

## 6. MCP và chạy thử đầu cuối

- [ ] Tạo entrypoint `python -m business_rag.mcp_server --config <đường-dẫn>`. Khai báo schema cho `sync_documents`, `get_sync_status`, `search_business_rules`, `search_documentation` và `get_document_section` theo v6. Giới hạn kích cỡ query/filter, xử lý lỗi cấu hình/Drive/model/storage thành phản hồi có thể hiểu được và đóng client khi process thoát.
- [ ] Đo timeout client cho sync blocking. Đồng bộ dài quá ngân sách cần báo trạng thái hoặc lỗi rõ ràng, giữ index có thể phục hồi và cho phép kiểm tra lại bằng `get_sync_status`. Kiểm thử cancellation và retry; agent chỉ báo hoàn tất khi có kết quả thành công.
- [ ] Cấu hình Codex ở phạm vi project bằng Python trong `.venv` và đường dẫn config tuyệt đối. Codex khởi chạy MCP stdio. Dùng fixture để xác nhận khám phá tool, gọi status, yêu cầu sync, tìm nghiệp vụ/tài liệu, mở section và kiểm tra trích dẫn. Áp dụng điều kiện Q4 trước khi đưa trích đoạn thật vào Codex.
- [ ] Pilot Drive chạy sync lần đầu, đối chiếu số file/chunk và duyệt vài trích đoạn theo ba thư mục con. Chạy sync lần hai để xác nhận no-op. Dùng fixture hoặc thư mục test dành riêng cho sửa, đổi metadata, di chuyển, xóa và thu hồi quyền; dùng một kho tách biệt hoặc đóng MCP trước khi một process khác mở kho.

**Điều kiện qua bước** — Client gọi được đủ năm tool, số liệu lần đầu phù hợp danh mục được duyệt, lần hai có `embedded_chunks=0`, trích dẫn mở đúng nguồn và kịch bản lỗi trả trạng thái rõ ràng.

## 7. Evaluation và nghiệm thu

- [ ] Xây runner dùng chung với ranx/Pytest. Đánh giá parsing và chunking, đo Recall@K, Hit Rate@K, MRR, nDCG và P95. Đo RAM và thời gian sync lần đầu/no-op; ghi môi trường chạy và phân biệt cold/warm cho latency. Dùng document ID kết hợp section/rule ID làm khóa ground truth ổn định.
- [ ] Chạy Framework Eval trên corpus tham chiếu. So sánh dense, hybrid và hybrid kèm rerank để chốt baseline mặc định. Chạy Project Eval độc lập trên index pilot sau initial sync. Golden Dataset của pilot bao phủ câu hỏi ngữ nghĩa, mã nghiệp vụ/API, ngoại lệ, nhiều tài liệu, khác phiên bản, thiếu bằng chứng và phân quyền. Người duyệt theo Q5 xác nhận relevance và nguồn mong đợi. Tách tập tuning và tập nghiệm thu.
- [ ] Phân tích từng case rớt theo parsing, chunking, recall, rerank, filter hoặc ACL. Tune dựa trên tập tuning. Rebuild index nếu đổi parser/chunker/model ảnh hưởng fingerprint; thử tham số retrieval trên index tương thích. Đánh giá lại trên tập nghiệm thu và ghi project ID, version dataset, fingerprint nguồn/index, model revision, cấu hình, metric và case rớt.
- [ ] Nghiệm thu theo ngưỡng Q5 và toàn bộ kiểm thử phân quyền, idempotency và recovery. Chạy thử một tác vụ coding có thể đối chiếu evidence và business acceptance test trên client đã duyệt. Lưu report và Golden Dataset nghiệp vụ trong phạm vi dự án. Eval chạy thủ công, ngoài luồng sync thường ngày.

## 8. Bàn giao và nhân bản cho dự án khác

- [ ] Viết hướng dẫn PowerShell cho cài từ lockfile, chuẩn bị credential, tạo config, gắn MCP client, sync đầu tiên, tra cứu, đọc báo cáo lỗi và chạy Eval. Ghi cách chẩn đoán lỗi Drive, model download, storage lock, fingerprint mismatch và pending. Hướng dẫn theo dõi trạng thái sync, số file/chunk, latency và lỗi parser.
- [ ] Kiểm chứng backup/restore Qdrant và JSON như một cặp nhất quán khi process đã đóng kho. Mô tả cách rebuild có chủ đích trong kho mới khi schema, scope hoặc model thay đổi. Giữ bản cũ để phục hồi nếu kiểm tra hoặc Eval của kho mới thất bại.
- [ ] Khi tạo dự án mới, clone source, tạo `.venv`, config, credentials và storage riêng, sync nguồn, duyệt Golden Dataset riêng, chạy Project Eval với baseline, điều chỉnh nếu cần và chốt cấu hình. Kiểm tra hai clone độc lập về project, nguồn, index, manifest, dataset và report.

**Hoàn tất MVP** — Cài lại được trên Windows theo lockfile, Drive pilot chạy qua tài khoản và phạm vi đã chốt, năm MCP tool làm việc trên client đã duyệt, sync và recovery vượt qua kiểm thử, Project Eval đạt ngưỡng đã thống nhất và có hướng dẫn phục hồi/nhân bản.
