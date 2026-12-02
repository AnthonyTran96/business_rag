# drive-source Spec Delta

## ADDED Requirements

### Requirement: Xác minh quyền đọc và phạm vi hiện hành cho retrieval

Adapter SHALL dùng credential OAuth Drive chỉ đọc của process để kiểm tra từng tài liệu cần dùng cho retrieval. Adapter SHALL chỉ xác nhận khi Drive chứng minh tài khoản có quyền lấy nội dung và tài liệu hiện nằm dưới root và nhánh được cấu hình. Kết quả SHALL phân biệt truy cập được, bị từ chối hoặc ngoài phạm vi, và chưa xác minh được.

#### Scenario: Tệp còn quyền đọc trong cây được cấu hình
- **WHEN** tài khoản hiện hành còn quyền lấy nội dung và thông tin Drive xác nhận tệp nằm trong một nhánh được phép dưới root, kể cả qua thư mục lồng nhau
- **THEN** adapter xác nhận quyền và phạm vi cho tài liệu đó
- **AND** việc xác minh không sửa Drive hay trả nội dung tệp

#### Scenario: Tệp bị từ chối hoặc đã rời phạm vi
- **WHEN** Drive xác nhận không được lấy nội dung, tài liệu đã vào thùng rác hoặc tệp hay thư mục cha đã di chuyển ra ngoài cây được phép
- **THEN** adapter không xác nhận quyền sử dụng nội dung đã lập chỉ mục
- **AND** quyền mở metadata hoặc ACL snapshot cũ không đủ để cho phép đọc nội dung

#### Scenario: Quyền hoặc vị trí không thể xác định
- **WHEN** xác thực lỗi, Drive không phản hồi, thông tin quyền đọc nội dung bị thiếu hoặc quan hệ với root và nhánh được phép không xác minh được
- **THEN** adapter báo chưa xác minh được nếu dữ liệu hiện có chưa đủ kết luận bị từ chối hoặc ngoài phạm vi
- **AND** kết quả không được dùng để xác nhận quyền hoặc tự phân loại tệp là đã xóa

#### Scenario: Xác minh lại giữa hai lời gọi retrieval
- **WHEN** một tệp đã được xác nhận trong lời gọi trước và được dùng lại trong lời gọi sau
- **THEN** adapter dùng thông tin quyền và phạm vi hiện hành cho lời gọi sau
- **AND** không dùng kết quả xác minh cũ làm quyền truy cập hiện hành
