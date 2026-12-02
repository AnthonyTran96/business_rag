# Proposal

## Why

Các dịch vụ đồng bộ, tra cứu và kiểm soát truy cập đã được kiểm chứng bằng fixture. Entrypoint MCP stdio hiện trả danh sách tool rỗng, nên Codex chưa thể dùng các dịch vụ đó hoặc kiểm chứng luồng từ Drive tới dẫn chiếu nguồn.

## What Changes

- Công bố năm tool qua MCP stdio: `sync_documents`, `get_sync_status`, `search_business_rules`, `search_documentation` và `get_document_section`. Khai báo schema, giới hạn đầu vào và áp dụng quyền đọc/sync theo project cố định của process.
- Trả kết quả đồng bộ, trạng thái và evidence có cấu trúc. Giữ URL, định danh section, vị trí, phiên bản và trạng thái đồng bộ trong dẫn chiếu. Trả lỗi vận hành có thể xử lý và giữ nội dung nguồn, token và credentials khỏi log.
- Đo thời gian chờ lời gọi sync trên client. Kiểm chứng cách xem trạng thái và thử lại sau timeout, hủy hoặc gián đoạn. Một lần chạy bị gián đoạn phải giữ khả năng phục hồi, và client chỉ báo hoàn tất khi có kết quả sync thành công.
- Kiểm chứng Codex trên Windows với cấu hình ở phạm vi project và fixture riêng. Gọi đủ năm tool, đối chiếu dẫn chiếu và thử đầu vào sai phạm vi, lỗi dịch vụ và thao tác sync bị gián đoạn.
- Đồng bộ cục bộ dữ liệu pilot VRB theo phạm vi Drive đã chốt. Đối chiếu số tệp, số đoạn và mẫu dẫn chiếu theo `ISD`, `FSD`, `URD`. Chạy lần hai để xác nhận `up_to_date` và `embedded_chunks=0`. Kiểm tra sửa, di chuyển, xóa và thu hồi quyền bằng fixture hoặc nguồn test riêng.

## Capabilities

### New Capabilities

- `mcp-document-tools` — Giao diện MCP cho sync, trạng thái, tìm kiếm và đọc section trong phạm vi dự án, gồm schema, kết quả, lỗi và hành vi khi lời gọi gián đoạn.

### Modified Capabilities

- `document-normalization` — Bỏ ánh xạ nghiệp vụ trong cấu hình và giữ revision kỹ thuật của Drive.
- `document-retrieval` — Dùng phạm vi và quyền đọc hiện hành để xét truy xuất, bao gồm tài liệu thiếu thông tin duyệt hoặc hiệu lực.

## Impact

- Mở rộng `business_rag.mcp_server` và dùng lại dịch vụ sync/retrieval, policy truy cập, kho Qdrant Local và model runtime hiện có. Mỗi đường dẫn kho có một process sở hữu.
- Cập nhật hướng dẫn Windows cho cấu hình Codex, gọi tool và đọc trạng thái. Luồng với fixture có thể hoàn tất trước khi xác nhận quyền đưa trích đoạn VRB vào Codex theo Q4. Project Eval và ngưỡng nghiệm thu thuộc mục 7.
