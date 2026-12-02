# Spec Delta

## MODIFIED Requirements

### Requirement: Ánh xạ metadata nghiệp vụ

Bộ chuẩn hóa SHALL giữ revision kỹ thuật của Drive để đối chiếu nguồn. Việc chuẩn hóa và chia đoạn SHALL hoạt động mà không cần cấu hình ánh xạ nghiệp vụ.

#### Scenario: Không có căn cứ xác định đã duyệt hoặc đang hiệu lực
- **WHEN** người vận hành mở cấu hình cũ chứa `business_mapping`
- **THEN** ứng dụng bỏ qua trường này và giữ revision Drive cùng thông tin dẫn chiếu nguồn
