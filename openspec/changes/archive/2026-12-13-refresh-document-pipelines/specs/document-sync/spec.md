## ADDED Requirements

### Requirement: Đồng bộ lại tệp khi pipeline định dạng thay đổi

Nếu binding toàn kho còn hợp lệ, dịch vụ SHALL xử lý lại từng tệp có fingerprint định dạng thay đổi ngay cả khi phiên bản Drive giữ nguyên. Dịch vụ SHALL giữ cơ chế phục hồi và chỉ chốt fingerprint mới sau khi xác minh kết quả.

#### Scenario: Nâng cấp Word với nội dung giữ nguyên
- **WHEN** phiên bản Word thay đổi, .doc cho cùng đoạn và payload, các tệp còn lại không đổi
- **THEN** chỉ tệp .doc được tải và xử lý lại, manifest ghi fingerprint mới mà không ghi point hoặc tạo embedding
- **AND** lần sync kế tiếp báo up_to_date

#### Scenario: Nội dung mới hoặc xử lý thất bại
- **WHEN** bộ xử lý mới thay đổi nội dung một tệp và không đọc được tệp khác
- **THEN** dịch vụ cập nhật point của tệp thành công và giữ trạng thái cũ của tệp lỗi để thử lại
- **AND** dịch vụ báo partial_failure và giữ mốc thành công trước đó
