# Proposal

## Why

MVP cần một môi trường Windows có thể cài lại để kiểm chứng model, kho vector và giao tiếp MCP trước khi xây pipeline nghiệp vụ. Mục 2 của [kế hoạch triển khai](../../../docs/PLAN.md#2-khởi-tạo-dự-án-và-kiểm-tra-môi-trường) đặt tiêu chí kiểm chứng bằng fixture.

## What Changes

- Kiểm tra tương thích của bộ dependency trên Windows x64, với Python 3.12.12 và 3.13.14 đã có trên máy. Khóa bộ phiên bản đã chạy và revision của hai model. Kiểm tra dung lượng cho `.venv`, cache dependency và `HF_HOME` trước khi tải model.
- Tạo `pyproject.toml`, lockfile, cấu hình mẫu, `.gitignore`, package `src/business_rag/`, `tests/` và `evaluation/`. Giữ môi trường ảo, dữ liệu local, credentials và dữ liệu Eval nhạy cảm ngoài Git.
- Validate cấu hình lúc khởi động. Cố định phạm vi dự án, đường dẫn lưu trữ, ACL policy và các tham số model/retrieval từ cấu hình. Giải đường dẫn tương đối theo thư mục cấu hình và chỉ tạo kho qua luồng khởi tạo rõ ràng.
- Chạy smoke test CPU với BGE-M3 dense 1024 và sparse, BGE reranker và số đo cold/warm start. Kiểm chứng Qdrant Local với named vectors, persistence, filter, xác nhận ghi, hybrid/RRF và tranh chấp đường dẫn kho.
- Chạy smoke test MCP stdio bằng fixture trên PowerShell, dùng Python tuyệt đối trong `.venv` và đường dẫn có khoảng trắng hoặc dấu tiếng Việt. Dành stdout cho giao thức và đưa log có cấu trúc sang stderr hoặc tệp local theo cấu hình.

## Capabilities

### New Capabilities

- `project-runtime`: Khởi động Business RAG cục bộ trên Windows từ cấu hình hợp lệ, với môi trường có thể tái tạo và kiểm chứng model, Qdrant Local và MCP stdio bằng fixture.

### Modified Capabilities

## Impact

- Bổ sung dependency runtime và dev/eval phù hợp cho Docling, PyTorch, FlagEmbedding, `qdrant-client`, Drive/Docs API client, MCP Python SDK, `filelock`, Pytest và ranx.
- Kết quả xác minh gồm cài lại từ lockfile và chạy thành công các smoke test model, Qdrant Local và MCP stdio trên Windows. OAuth Drive, đồng bộ, retrieval nghiệp vụ và Project Eval thuộc các mục triển khai sau.
