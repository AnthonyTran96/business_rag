# Proposal

## Why

Đồng bộ theo yêu cầu đã lưu nội dung và metadata nghiệp vụ vào Qdrant Local. Mục 5 cần chuyển chỉ mục đó thành evidence có thể dẫn chiếu, đồng thời kiểm tra quyền Drive vì tài liệu có thể bị di chuyển hoặc thu hồi quyền giữa hai lần sync.

## What Changes

- Ánh xạ danh tính và quyền đọc/sync của pilot một người dùng từ cấu hình tin cậy của process. Kiểm tra project cho thao tác có `project_id`, dùng project cố định khi đọc section và giới hạn các trường lọc mà caller được truyền.
- Tìm quy tắc nghiệp vụ và tài liệu bằng BGE-M3, hybrid dense/sparse và RRF. Áp dụng project, module khi có, trạng thái đã duyệt, phiên bản active và ACL snapshot theo policy trước khi lấy candidate. Dùng Top K đã cấu hình và rerank các candidate đủ quyền.
- Xác minh quyền đọc nội dung và phạm vi Drive hiện hành bằng credential của ứng dụng cho cả tìm kiếm và đọc section. Bỏ tài liệu bị từ chối, đã ra khỏi phạm vi hoặc chưa xác minh được trước khi chuyển nội dung vào reranker hoặc trả evidence.
- Dùng khóa đọc evidence của mục 4 và báo trạng thái khi kho bận, còn pending hoặc bất nhất. Trả evidence kèm URL, định danh tài liệu và section, rule ID và điểm khi có, vị trí, phiên bản và trạng thái đồng bộ. Trả tín hiệu thiếu evidence khi phù hợp. Retrieval chỉ đọc, còn sync dùng lời gọi riêng.
- Kiểm chứng trên Windows bằng fixture tiếng Việt, mã nghiệp vụ/API, đoạn trùng nội dung, lọc module, tài liệu nháp/cũ, sai project, tài liệu đổi phạm vi, thu hồi quyền sau sync và lỗi xác minh. Kiểm tra nội dung ngoài quyền ở cả đầu vào reranker và phản hồi.

## Capabilities

### New Capabilities

- `document-retrieval` — Tìm kiếm và đọc evidence trong phạm vi được cấp quyền, có dẫn chiếu nguồn và trạng thái đồng bộ. Bao gồm quy tắc cấp quyền đọc/sync tại biên dịch vụ theo cấu hình process.

### Modified Capabilities

- `drive-source` — Xác minh quyền đọc nội dung và vị trí hiện hành của tài liệu đã lập chỉ mục để phục vụ retrieval giữa các lần sync.

## Impact

- Dùng lại khóa đọc của `IndexStorage`, Qdrant hybrid/RRF và model runtime đã pin. Rà soát cách dùng `acl` và `acl_known` với policy một người dùng và xác minh Drive bằng cùng danh tính OAuth Desktop.
- Cung cấp giao diện dịch vụ cho ba thao tác đọc dự kiến của MCP. Đăng ký tool và lập chỉ mục pilot thuộc mục 6. Project Eval thuộc mục 7.
