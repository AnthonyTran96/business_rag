# index-storage Specification

## Purpose

Giữ manifest và chỉ mục vector cục bộ nhất quán theo phạm vi dự án. Cung cấp dữ liệu có thể dẫn chiếu và trạng thái đủ để phát hiện kho cần phục hồi trước khi đồng bộ hoặc đọc evidence.

## Requirements

### Requirement: Lưu manifest theo phạm vi

Kho trạng thái SHALL lưu manifest JSON có schema theo phạm vi cố định của dự án. Mỗi lần lưu SHALL thay thế manifest nguyên tử để lần đọc sau chỉ thấy trạng thái hoàn chỉnh.

#### Scenario: Gián đoạn khi lưu manifest
- **WHEN** tiến trình bị dừng khi đang lưu thay đổi vào manifest đã tồn tại
- **THEN** lần mở lại đọc được bản cũ hoặc bản mới hoàn chỉnh
- **AND** tệp ghi dở không được dùng làm manifest

#### Scenario: Mở lại trạng thái đã lưu
- **WHEN** mở lại một phạm vi đã được đồng bộ
- **THEN** manifest giữ được định danh nguồn, revision tệp, hash nội dung, fingerprint metadata, tập point ID đã chốt và trạng thái đồng bộ

### Requirement: Xác thực tính tương thích của kho

Kho SHALL liên kết manifest với collection qua định danh dự án, nguồn, schema và fingerprint pipeline. Kho SHALL báo cần phục hồi hoặc dựng lại có chủ đích khi phát hiện mất dữ liệu hoặc bất nhất.

#### Scenario: Mở kho đã được khởi tạo từ mục 2
- **WHEN** người vận hành bắt đầu dùng mục 4 với collection rỗng đã được khởi tạo có chủ đích và xác minh được chưa từng có dữ liệu sync
- **THEN** có thể thiết lập manifest ban đầu cho phạm vi cấu hình

#### Scenario: Manifest hoặc index bị mất hay hỏng
- **WHEN** một phần của cặp kho đã liên kết bị mất, manifest hỏng hoặc index bị đặt lại
- **THEN** kho báo trạng thái bất nhất và chặn sử dụng cho đến khi phục hồi hoặc dựng lại có chủ đích

#### Scenario: Phạm vi hoặc pipeline thay đổi
- **WHEN** định danh dự án, phạm vi nguồn, schema hoặc fingerprint pipeline trong cấu hình không tương thích với cặp kho đã liên kết
- **THEN** kho báo nguyên nhân cần phục hồi hoặc dựng lại
- **AND** thao tác mở kho không tự ghi đè trạng thái hiện có

### Requirement: Lưu point có định vị và metadata truy xuất

Kho SHALL dùng UUID chunk xác định để lưu vector `dense` 1024 chiều theo Cosine, vector `sparse` và payload có đủ dữ liệu định vị, lọc và dẫn chiếu.

#### Scenario: Đọc lại point sau khi mở kho
- **WHEN** một đoạn tài liệu đã được ghi thành công và collection được đóng rồi mở lại
- **THEN** point theo UUID chứa hai named vectors cùng định danh project, document, chunk và section
- **AND** payload giữ nội dung, vị trí nguồn, URL, module, rule ID, version, trạng thái duyệt, cờ active, ACL, content hash và embedding version khi áp dụng

### Requirement: Khóa đồng bộ và đọc evidence theo phạm vi

Kho SHALL dùng chung khóa theo phạm vi cho toàn bộ lần sync và quá trình đọc evidence. Khi không lấy được khóa trong ngân sách chờ, thao tác SHALL trả trạng thái bận.

#### Scenario: Hai lời gọi sync trùng thời điểm
- **WHEN** một lần sync đang giữ khóa và lần gọi thứ hai hết ngân sách chờ
- **THEN** lần gọi thứ hai trả `in_progress` mà không sửa manifest hoặc collection

#### Scenario: Đọc evidence khi trạng thái chưa nhất quán
- **WHEN** phạm vi đang được cập nhật và quá thời gian chờ, hoặc còn pending chưa phục hồi hay kho bất nhất
- **THEN** luồng đọc trả trạng thái tương ứng và không trả evidence có thể pha trộn

### Requirement: Ghi bền vững thao tác đang dở

Kho SHALL lưu pending theo tệp trước khi thay đổi các point của tệp đó. Kho SHALL chỉ chốt trạng thái tệp và xóa pending sau khi xác nhận toàn bộ thay đổi point tương ứng đã hoàn tất.

#### Scenario: Dừng giữa ghi point và chốt manifest
- **WHEN** tiến trình dừng sau khi ghi pending nhưng trước khi chốt manifest
- **THEN** lần mở lại nhận biết thao tác đang dở và còn thông tin loại thao tác, file ID, phiên bản và point ID cũ hoặc đích đã biết
- **AND** pending không được coi là trạng thái đã đồng bộ

#### Scenario: Chốt thay đổi đã hoàn tất
- **WHEN** kho đã xác nhận mọi thao tác ghi hoặc dọn point cho một tệp hoàn tất
- **THEN** một lần lưu manifest chốt trạng thái mới của tệp và xóa pending tương ứng
