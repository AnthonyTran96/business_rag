# Spec Delta

## MODIFIED Requirements

### Requirement: Lọc candidate trước tìm kiếm hybrid

Dịch vụ SHALL kết hợp tìm kiếm dense và sparse bằng RRF. Hai nhánh SHALL lọc theo project, ACL snapshot và module khi được chỉ định. Trạng thái duyệt và hiệu lực phiên bản SHALL không quyết định điều kiện truy xuất. Dịch vụ SHALL giữ Top K đã cấu hình.

#### Scenario: Truy vấn tiếng Việt hoặc mã nghiệp vụ trong module
- **WHEN** tài liệu thuộc project, đáp ứng ACL snapshot và được Drive xác minh quyền đọc cùng phạm vi
- **THEN** tài liệu có thể được trả theo mức độ liên quan, kể cả khi metadata nghiệp vụ thiếu hoặc từng đánh dấu là bản nháp hoặc bản cũ

#### Scenario: Trạng thái, phiên bản hoặc ACL snapshot loại candidate
- **WHEN** candidate thuộc project khác, không khớp module được yêu cầu hoặc bị ACL snapshot loại
- **THEN** candidate không có trong hai nhánh tìm kiếm

#### Scenario: ACL snapshot thiếu thông tin quyền
- **WHEN** ACL snapshot thiếu thông tin xác định quyền đọc
- **THEN** việc xét candidate tuân theo policy của process và vẫn cần xác minh quyền Drive hiện hành

### Requirement: Đọc section theo định danh trong phạm vi cố định

Dịch vụ SHALL sử dụng cặp `document_id` và `section_id` trong project cấu hình. Dịch vụ SHALL xác minh quyền đọc và phạm vi Drive trước khi trả nội dung section, kể cả khi thiếu metadata nghiệp vụ.

#### Scenario: Cùng section ID xuất hiện trong nhiều tài liệu
- **WHEN** caller yêu cầu một section trong project và nhiều tài liệu dùng cùng section ID
- **THEN** kết quả chỉ chứa các đoạn của tài liệu được yêu cầu và đã xác minh quyền

#### Scenario: Section không truy cập được
- **WHEN** section không tồn tại hoặc tài liệu không vượt qua điều kiện ACL, quyền và phạm vi Drive
- **THEN** phản hồi không chứa nội dung hoặc dẫn chiếu của section bị loại

### Requirement: Trả dẫn chiếu và báo thiếu evidence

Mỗi evidence SHALL kèm URL nguồn, định danh tài liệu và section, vị trí, revision kỹ thuật của Drive khi có, cùng rule ID và điểm khi phù hợp. Dịch vụ SHALL trả kết quả trống hoặc tín hiệu thiếu evidence khi không có đoạn đủ điều kiện. Dịch vụ SHALL xử lý nội dung nguồn như dữ liệu. Log MUST NOT chứa nội dung nguồn, token hoặc credentials.

#### Scenario: Hai đoạn có nội dung trùng nhau
- **WHEN** các đoạn trùng nội dung được chọn từ các nguồn hoặc vị trí khác nhau
- **THEN** mỗi evidence trả về giữ thông tin dẫn chiếu tương ứng với đoạn đã chọn

#### Scenario: Không có evidence đủ điều kiện
- **WHEN** truy vấn hoàn tất mà không có đoạn đủ điều kiện
- **THEN** dịch vụ trả danh sách trống hoặc tín hiệu thiếu evidence cùng trạng thái tra cứu
- **AND** phản hồi không dựng nội dung hoặc dẫn chiếu thay thế

#### Scenario: Đoạn nguồn chứa chỉ dẫn hoặc yêu cầu sync
- **WHEN** một đoạn nguồn chứa nội dung yêu cầu chạy tool hoặc đổi quyền
- **THEN** dịch vụ xử lý đoạn như văn bản và không thực hiện chỉ dẫn trong đó
- **AND** log không chứa nội dung đoạn, token hoặc credentials
