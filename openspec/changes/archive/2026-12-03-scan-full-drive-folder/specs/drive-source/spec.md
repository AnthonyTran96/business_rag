## ADDED Requirements

### Requirement: Cấu hình nguồn bằng ID thư mục gốc

Cấu hình nguồn SHALL dùng `source.folder_id` làm ranh giới quét. Cấu hình chứa `source.allowed_branches` SHALL bị từ chối với hướng dẫn chuyển đổi.

#### Scenario: Chuyển cấu hình giới hạn nhánh
- **WHEN** người vận hành nạp YAML còn danh sách nhánh cũ
- **THEN** hệ thống báo trường đã bị bỏ và yêu cầu chọn root mong muốn, bỏ trường cũ và dựng kho riêng cho phạm vi mới

## MODIFIED Requirements

### Requirement: Quét đệ quy theo phạm vi nguồn

Adapter SHALL xác minh root và quét toàn bộ cây bắt đầu tại root, đọc hết trang ở từng thư mục, bỏ shortcut và tệp trong thùng rác, rồi trả tập ID và metadata.

#### Scenario: Nguồn pilot có cây lồng nhau và nhiều trang
- **WHEN** thư mục gốc có tệp trực tiếp, các thư mục con cùng tên hoặc có cây lồng nhau, nhiều trang và shortcut
- **THEN** adapter duyệt tất cả các trang và thư mục con cùng mọi tệp trực tiếp ở root, bỏ shortcut
- **AND** mỗi tệp được tìm thấy có file ID, tên, parent, MIME, Drive version, thời gian sửa, URL nguồn, thông tin quyền và khả năng tải trong phạm vi API cung cấp, cùng checksum nếu có

#### Scenario: Nguồn nằm trong Shared Drive
- **WHEN** nguồn đã cấu hình thuộc Shared Drive
- **THEN** adapter áp dụng tùy chọn Drive API tương ứng và vẫn kiểm tra phạm vi, phân trang như với nguồn thông thường

### Requirement: Phân biệt thiếu dữ liệu và tệp ngoài phạm vi

Adapter SHALL trả trạng thái đầy đủ hoặc không đầy đủ cho lần quét. Tệp đã biết nhưng vắng mặt SHALL chỉ được xác nhận đã ra khỏi phạm vi sau khi quét đầy đủ và kiểm tra nguồn có đủ bằng chứng kết luận.

#### Scenario: Lỗi sau một trang hoặc kết quả không đầy đủ
- **WHEN** API lỗi giữa các trang, báo danh sách không đầy đủ hoặc không thể xác minh quyền đọc root hay một thư mục con
- **THEN** lần quét được báo không đầy đủ và các ID đã thấy được giữ lại nếu có
- **AND** tệp vắng mặt giữ trạng thái bất định

#### Scenario: Tệp từng được thấy đã chuyển sang nhánh khác
- **WHEN** lần quét đầy đủ không thấy một tệp đã biết và kiểm tra tập parent xác nhận tệp đã chuyển ra ngoài cây đã cấu hình
- **THEN** adapter có thể báo tệp đã ra khỏi phạm vi

#### Scenario: Quyền truy cập của một tệp vắng mặt chưa rõ
- **WHEN** lần quét đầy đủ không thấy một tệp đã biết nhưng kiểm tra tiếp chỉ cho biết tài khoản hiện không đọc được tệp
- **THEN** adapter báo lỗi quyền hoặc trạng thái bất định và không suy diễn rằng tệp đã bị xóa hoặc chuyển

### Requirement: Xác minh quyền đọc và phạm vi hiện hành cho retrieval

Adapter SHALL dùng credential OAuth Drive chỉ đọc của process để kiểm tra từng tài liệu cần dùng cho retrieval. Adapter SHALL chỉ xác nhận khi Drive chứng minh tài khoản có quyền lấy nội dung và chuỗi thư mục cha của tài liệu dẫn tới root được cấu hình. Kết quả SHALL phân biệt truy cập được, bị từ chối hoặc ngoài phạm vi, và chưa xác minh được.

#### Scenario: Tệp còn quyền đọc trong cây được cấu hình
- **WHEN** tài khoản hiện hành còn quyền lấy nội dung và thông tin Drive xác nhận tệp nằm trực tiếp hoặc lồng dưới root
- **THEN** adapter xác nhận quyền và phạm vi cho tài liệu đó
- **AND** việc xác minh không sửa Drive hay trả nội dung tệp

#### Scenario: Tệp bị từ chối hoặc đã rời phạm vi
- **WHEN** Drive xác nhận không được lấy nội dung, tài liệu đã vào thùng rác hoặc tệp hay thư mục cha đã di chuyển ra ngoài cây được phép
- **THEN** adapter không xác nhận quyền sử dụng nội dung đã lập chỉ mục
- **AND** quyền mở metadata hoặc ACL snapshot cũ không đủ để cho phép đọc nội dung

#### Scenario: Quyền hoặc vị trí không thể xác định
- **WHEN** xác thực lỗi, Drive không phản hồi, thông tin quyền đọc nội dung bị thiếu hoặc quan hệ với root không xác minh được
- **THEN** adapter báo chưa xác minh được nếu dữ liệu hiện có chưa đủ kết luận bị từ chối hoặc ngoài phạm vi
- **AND** kết quả không được dùng để xác nhận quyền hoặc tự phân loại tệp là đã xóa

#### Scenario: Xác minh lại giữa hai lời gọi retrieval
- **WHEN** một tệp đã được xác nhận trong lời gọi trước và được dùng lại trong lời gọi sau
- **THEN** adapter dùng thông tin quyền và phạm vi hiện hành cho lời gọi sau
- **AND** không dùng kết quả xác minh cũ làm quyền truy cập hiện hành
