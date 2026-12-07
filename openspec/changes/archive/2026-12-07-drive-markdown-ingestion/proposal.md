# Proposal

## Why

Nguồn Drive có tài liệu Markdown nhưng pipeline hiện chỉ nhận Word, Excel và PDF, khiến các tài liệu kiến thức kỹ thuật chưa được lập chỉ mục. File mẫu người dùng cung cấp được xác minh là `knowledge.md`, MIME `text/markdown`, 14.712 byte, có heading, bảng, danh sách và fenced code gồm Mermaid.

## What Changes

- Nhận Markdown lưu trực tiếp trên Drive qua MIME Markdown hoặc đuôi `.md`/`.markdown` với MIME văn bản thông thường; tải bytes gốc theo giới hạn và quyền hiện hành.
- Chuẩn hóa UTF-8 Markdown thành block có heading path, section ID, vị trí block và hàng bảng; giữ code fence, mã kỹ thuật, liên kết và thứ tự đọc.
- Dùng cùng quy tắc nhận dạng trong download, sync và kiểm tra quyền retrieval để Markdown đã index có thể được tìm kiếm và mở section.
- Giữ fingerprint các định dạng cũ; bổ sung fingerprint parser riêng cho Markdown và kiểm thử sync/no-op/retrieval.
- Không bao gồm export Google Docs thành Markdown, render Mermaid, theo liên kết/ảnh từ tài liệu hoặc thay root/kho pilot.

## Capabilities

### New Capabilities

Không có.

### Modified Capabilities

- `drive-source`: nhận diện và tải file Markdown trong cây Drive, áp dụng cùng kiểm tra quyền cho retrieval.
- `document-normalization`: chuẩn hóa Markdown có cấu trúc, định vị và lỗi encoding rõ ràng.

## Impact

Các điểm sửa dự kiến: `drive_source.py`, `document_sync.py`, `normalization.py`, `ingestion.py`, một module parser Markdown, dependency trực tiếp `markdown-it-py` và lockfile, các test Drive/normalization/ingestion/sync/retrieval/MCP, hướng dẫn Drive và trạng thái dự án. Giữ contract MCP và payload Location hiện có. Mẫu được đọc qua connector tài khoản công việc; quyền và phạm vi của OAuth ứng dụng vẫn phải kiểm tra riêng khi pilot.
