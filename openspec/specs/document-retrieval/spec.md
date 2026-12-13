# document-retrieval Specification

## Purpose

Cho phép tìm quy tắc nghiệp vụ, tìm tài liệu và đọc section trong phạm vi dự án được cấp quyền. Kết quả cung cấp dẫn chiếu và trạng thái đồng bộ để caller kiểm tra nguồn và độ mới của evidence.

## Requirements

### Requirement: Cấp quyền theo cấu hình process và project cố định

Dịch vụ SHALL xác định danh tính của pilot một người dùng và quyền đọc/sync từ cấu hình tin cậy của process. Mỗi thao tác SHALL kiểm tra quyền và dùng đúng project đã cấu hình trước khi truy cập dữ liệu. Caller MUST NOT thay đổi danh tính, quyền, phạm vi nguồn hoặc kho qua đầu vào.

#### Scenario: Sai project hoặc yêu cầu mở rộng phạm vi
- **WHEN** caller truyền project khác project đã cấu hình hoặc bộ lọc cố gắng thay đổi project, phạm vi nguồn hay kho
- **THEN** dịch vụ từ chối yêu cầu trước khi truy vấn kho hoặc Drive
- **AND** phản hồi không chứa evidence hoặc thông tin của project khác

#### Scenario: Chỉ được cấp quyền đọc
- **WHEN** cấu hình cho phép đọc và không cấp quyền sync
- **THEN** dịch vụ cho phép các thao tác tìm kiếm, đọc section và xem trạng thái trong phạm vi đọc
- **AND** yêu cầu sync bị từ chối trước khi có thay đổi kho

#### Scenario: Thiếu quyền đọc
- **WHEN** danh tính của process không được cấp quyền đọc
- **THEN** dịch vụ từ chối tìm kiếm, đọc section và xem trạng thái trước khi truy cập dữ liệu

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

### Requirement: Xác minh quyền Drive trước khi dùng nội dung

Dịch vụ SHALL dùng credential Drive của process để xác minh quyền đọc nội dung và phạm vi hiện hành cho từng tài liệu cần dùng trong lời gọi. Dịch vụ SHALL loại nội dung bị từ chối, ngoài phạm vi hoặc chưa xác minh khỏi đầu vào reranker và phản hồi.

#### Scenario: Quyền Drive đổi sau sync
- **WHEN** ACL snapshot vẫn cho phép xét một candidate nhưng tài liệu đã mất quyền đọc nội dung hoặc đã chuyển ra ngoài phạm vi Drive
- **THEN** nội dung của tài liệu đó không đến reranker hoặc caller
- **AND** các candidate khác đã xác minh vẫn có thể được trả nếu đủ điều kiện

#### Scenario: Xác minh Drive thất bại
- **WHEN** Drive lỗi hoặc cung cấp thiếu thông tin để xác minh một tài liệu
- **THEN** dịch vụ loại nội dung của tài liệu bị ảnh hưởng và báo tình trạng xác minh không đầy đủ
- **AND** phản hồi không tiết lộ nội dung hay định danh nguồn của tài liệu bị loại

### Requirement: Đọc section theo định danh trong phạm vi cố định

Dịch vụ SHALL sử dụng cặp `document_id` và `section_id` trong project cấu hình. Dịch vụ SHALL xác minh quyền đọc và phạm vi Drive trước khi trả nội dung section, kể cả khi thiếu metadata nghiệp vụ.

#### Scenario: Cùng section ID xuất hiện trong nhiều tài liệu
- **WHEN** caller yêu cầu một section trong project và nhiều tài liệu dùng cùng section ID
- **THEN** kết quả chỉ chứa các đoạn của tài liệu được yêu cầu và đã xác minh quyền

#### Scenario: Section không truy cập được
- **WHEN** section không tồn tại hoặc tài liệu không vượt qua điều kiện ACL, quyền và phạm vi Drive
- **THEN** phản hồi không chứa nội dung hoặc dẫn chiếu của section bị loại

### Requirement: Đọc evidence nhất quán và báo độ mới

Dịch vụ SHALL giữ khóa theo phạm vi cho đến khi đọc xong evidence nhất quán. Kết quả SHALL phản ánh trạng thái sync và `last_checked_at`, `last_success_at` khi có. Retrieval SHALL chỉ đọc và MUST NOT tự kích hoạt sync hoặc ghi index.

#### Scenario: Kho bận hoặc bất nhất
- **WHEN** hết ngân sách chờ khóa, có pending chưa phục hồi hoặc manifest và index bất nhất
- **THEN** dịch vụ trả trạng thái tương ứng và không trả evidence

#### Scenario: Sync gần nhất không hoàn tất
- **WHEN** lần sync gần nhất lỗi hoặc chỉ thành công một phần nhưng kho đã chốt vẫn nhất quán
- **THEN** dịch vụ có thể trả evidence đã xác minh hiện hành cùng trạng thái và các mốc sync đã ghi nhận
- **AND** phản hồi không coi mốc kiểm tra gần nhất là xác nhận index vẫn mới tại thời điểm đọc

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

### Requirement: Cô lập tài liệu cần đồng bộ lại

Dịch vụ SHALL loại tệp có fingerprint định dạng cũ hoặc không xác minh được trước khi tìm kiếm hoặc đọc section. Kiểm tra binding, inventory, pending và quyền SHALL vẫn áp dụng.

#### Scenario: Có tài liệu tương thích
- **WHEN** một định dạng cần đồng bộ lại nhưng định dạng khác vẫn tương thích
- **THEN** tìm kiếm chỉ xét tài liệu tương thích và báo cần đồng bộ
- **AND** đọc section hợp lệ của tài liệu tương thích vẫn hoạt động

#### Scenario: Tài liệu cần xử lý lại
- **WHEN** yêu cầu section của tài liệu chưa tương thích hoặc toàn bộ kho đều cần xử lý lại
- **THEN** dịch vụ báo cần đồng bộ và không trả bằng chứng cũ hoặc tự sửa kho
