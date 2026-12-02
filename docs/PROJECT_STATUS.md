# Trạng thái dự án Business Knowledge RAG

Cập nhật ngày **2026-12-02** (Asia/Saigon). Đã hoàn tất **mục 2 — khởi tạo dự án và kiểm tra môi trường**. Mục 3 đang chờ triển khai.

## Đã hoàn thành

- Đã có [kiến trúc v6](business-rag-architecture-v6.md) và [kế hoạch triển khai](PLAN.md) với tiêu chí kiểm thử và nghiệm thu theo từng giai đoạn. Các quyết định trong [questions.md](questions.md) đã được đưa vào kế hoạch.
- Đã chốt pilot một người dùng qua OAuth Desktop quyền đọc, quét đệ quy `ISD`, `FSD`, `URD`, ưu tiên Codex qua MCP stdio và dùng CPU ban đầu. Phương án chuẩn hóa metadata, trạng thái duyệt và phiên bản nằm trong mục Q3 của kế hoạch.
- Connector Drive đã liệt kê hai tệp `.docx`, một `.doc` và một `.xlsx` trong thư mục pilot. Mới xác minh danh mục qua connector.
- Đã bootstrap OpenSpec 1.14.3 cho Codex với schema `spec-driven`, 10 skill do CLI tạo và 4 skill workflow của dự án. `openspec doctor` đã xác nhận root hợp lệ khi bootstrap.
- Đã triển khai change `bootstrap-windows-runtime` cho mục 2 theo Exploratory workflow. [Thiết kế đã lưu trữ](../openspec/changes/archive/2026-12-02-bootstrap-windows-runtime/design.md) mô tả cách khóa môi trường với `uv`, khởi tạo kho riêng và kiểm chứng bằng fixture trên Windows.
- Đã tạo cấu trúc package, cấu hình mẫu, lockfile, lệnh khởi tạo Qdrant, entrypoint MCP và [hướng dẫn kiểm chứng Windows](windows-runtime.md). Kết quả hoàn thành được ghi trong [checklist đã lưu trữ](../openspec/changes/archive/2026-12-02-bootstrap-windows-runtime/tasks.md).
- Bộ kiểm tra fixture cấu hình, cache model, Qdrant và MCP qua 14 test trên Python 3.12.12 với wheel sẵn trong cache. Fixture xác nhận API Qdrant Local hỗ trợ hybrid/RRF theo tiêu chí, quyền giữ kho giữa hai process và handshake MCP với đường dẫn tiếng Việt.
- Chạy lại riêng `tests/test_mcp_stdio.py` bằng đường dẫn tuyệt đối tới `.venv\Scripts\python.exe` trong PowerShell với wheel từ cache. Cả 3 test qua, gồm handshake, phản hồi `tools/list` và kiểm tra tách stdout khỏi log stderr/tệp.
- Đã tải hai snapshot model theo revision trong cấu hình mẫu, kiểm tra runtime chọn đúng hai snapshot dưới `HF_HOME` trên ổ C:. Thời gian tải song song khoảng 1.292 giây cho BGE-M3 và 1.176 giây cho reranker.
- Resolve được cho Python 3.12.12 và 3.13.14. Chốt Python 3.12.12 cho Windows x64 dựa trên kết quả cài và chạy, với `.python-version` và `uv.lock`. Smoke dependency qua Docling 2.155.0, PyTorch 2.15.0+cpu, FlagEmbedding 1.4.2, Qdrant client 1.20.0, Google API client 2.202.0, Google OAuth library 1.5.0, MCP 1.30.0, filelock 4.3.2, Pytest 9.2.0 và ranx 0.3.21. Fixture ranx cho Recall@1 bằng 1, có cảnh báo ép kiểu của Numba.
- Smoke CPU với snapshot đã nằm trong cache, mỗi model chạy một process và PyTorch dùng 4 luồng trên Ryzen 7 4800H, RAM 15,42 GiB. BGE-M3 trả 1.024 giá trị dense hữu hạn và 9 token sparse, cold/warm 47,959/0,375 giây, RAM đỉnh 1.931 MiB. Reranker trả điểm 4,959, cold/warm 23,867/0,873 giây, RAM đỉnh 2.755 MiB. Cả hai lần warm tái sử dụng model. Lệnh kiểm chứng nằm trong hướng dẫn Windows.
- Kiểm chứng lại trên môi trường Windows sạch bằng `uv sync --locked --offline`: cài runtime trước, thêm dev/eval sau, SHA-256 của `uv.lock` giữ nguyên. Cả 14 test Pytest qua trong 18,17 giây. Smoke dependency và hai model CPU đều qua. Với snapshot đã cache, lần chạy lại đo BGE-M3 cold/warm 49,560/0,382 giây và reranker 18,321/0,564 giây. Hoàn tất 12/12 đầu việc triển khai và đạt điều kiện qua mục 2.
- Verify OpenSpec đã đối chiếu 7 yêu cầu và 10 kịch bản của `project-runtime` với mã và kết quả kiểm chứng. `openspec validate --strict` qua, `uv pip check` xác nhận 172 package đã cài tương thích.
- Đã đồng bộ [spec chính `project-runtime`](../openspec/specs/project-runtime/spec.md), đối chiếu nội dung với delta và chạy thành công `openspec validate --specs --strict`. Change đã chuyển vào `openspec/changes/archive/2026-12-02-bootstrap-windows-runtime/`, với 4/4 artifact và 12/12 đầu việc hoàn tất. Danh sách change đang hoạt động trống.

## Kết quả rà soát ngày 2026-12-02

- `openspec doctor` xác nhận root hợp lệ. Trước khi tạo `bootstrap-windows-runtime`, danh sách change và danh sách spec đều trống. Các tệp bootstrap đã có trong commit `749683f` (`init ai-system`).
- Máy Windows có Python 3.13.14, `uv` 0.13.1, RAM 15,4 GiB và RTX 3050 Ti Laptop GPU với 4 GiB VRAM. Tại thời điểm kiểm tra, ổ E: còn 6,1 GiB và ổ C: còn 27,6 GiB. Chưa kiểm tra tương thích dependency hoặc chạy model với môi trường này.
- Khi khảo sát change, `uv python list --only-installed` xác nhận có thêm Python 3.12.12 do `uv` quản lý. Cache `uv` hiện nằm trên ổ C:. Lần đo lại ghi nhận ổ E: còn 8,5 GiB và ổ C: còn 27,6 GiB.

## Chưa thực hiện và các điều kiện còn chờ

- Kiểm kê trước khi cài cho change `bootstrap-windows-runtime`: Windows x64, Ryzen 7 4800H, RAM 15,4 GiB, Python 3.12.12 và 3.13.14, RTX 3050 Ti 4 GiB, driver báo CUDA 12.7. Ổ E: còn 8,52 GiB và ổ C: còn 27,73 GiB. Dự kiến đặt `.venv` tại clone trên E:, dùng cache `uv` mặc định và `HF_HOME` tại `%LOCALAPPDATA%\business-rag\huggingface` trên C:. Baseline dùng CPU.

- Sync, retrieval nghiệp vụ và Project Eval thuộc các giai đoạn sau.
- Chạy thử với Drive thật cần cấu hình OAuth Desktop trên máy và kiểm chứng quyền tải, parse và lập chỉ mục. Phát triển và kiểm thử bằng dữ liệu mẫu có thể tiến hành trước bước này.
- Trước khi đưa trích đoạn VRB vào Codex, cần xác nhận quyền sử dụng dữ liệu thật trong Codex. Trước nghiệm thu cần mapping tài liệu đã duyệt, người duyệt Golden Dataset và ngưỡng chất lượng, độ trễ, thời gian sync.

## Bước tiếp theo

- Bước triển khai tiếp theo là mục 3 của kế hoạch về kết nối Drive và chuẩn hóa tài liệu.
