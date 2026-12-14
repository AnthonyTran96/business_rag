## ADDED Requirements

### Requirement: Cô lập tài liệu cần đồng bộ lại

Dịch vụ SHALL loại tệp có fingerprint định dạng cũ hoặc không xác minh được trước khi tìm kiếm hoặc đọc section. Kiểm tra binding, inventory, pending và quyền SHALL vẫn áp dụng.

#### Scenario: Có tài liệu tương thích
- **WHEN** một định dạng cần đồng bộ lại nhưng định dạng khác vẫn tương thích
- **THEN** tìm kiếm chỉ xét tài liệu tương thích và báo cần đồng bộ
- **AND** đọc section hợp lệ của tài liệu tương thích vẫn hoạt động

#### Scenario: Tài liệu cần xử lý lại
- **WHEN** yêu cầu section của tài liệu chưa tương thích hoặc toàn bộ kho đều cần xử lý lại
- **THEN** dịch vụ báo cần đồng bộ và không trả bằng chứng cũ hoặc tự sửa kho
