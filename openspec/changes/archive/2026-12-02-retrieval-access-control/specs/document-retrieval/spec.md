# document-retrieval Spec Delta

## Purpose

Cho phép tìm quy tắc nghiệp vụ, tìm tài liệu và đọc section trong phạm vi dự án được cấp quyền. Kết quả cung cấp dẫn chiếu và trạng thái đồng bộ để caller kiểm tra nguồn và độ mới của evidence.

## ADDED Requirements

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

Dịch vụ SHALL kết hợp tìm kiếm dense và sparse bằng RRF. Cả hai nhánh SHALL lọc theo project, trạng thái đã duyệt, phiên bản active, ACL snapshot theo policy và module khi caller chỉ định. Dịch vụ SHALL chỉ nhận bộ lọc được hỗ trợ và giới hạn số candidate hợp nhất cùng số kết quả cuối bằng Top K đã cấu hình.

#### Scenario: Truy vấn tiếng Việt hoặc mã nghiệp vụ trong module
- **WHEN** caller có quyền tìm theo nội dung tiếng Việt hoặc mã nghiệp vụ/API và chỉ định module
- **THEN** candidate từ cả hai nhánh chỉ gồm đoạn đủ điều kiện của module trong project và được hợp nhất theo RRF
- **AND** kết quả cuối được xếp hạng lại trên candidate đã xác minh quyền, trong giới hạn đã cấu hình

#### Scenario: Trạng thái, phiên bản hoặc ACL snapshot loại candidate
- **WHEN** index có đoạn khớp query nhưng thuộc project khác, bản nháp, bản cũ, trạng thái hoặc phiên bản chưa rõ hay bị ACL snapshot loại theo policy
- **THEN** đoạn đó không có trong candidate của cả hai nhánh tìm kiếm

#### Scenario: ACL snapshot thiếu thông tin quyền
- **WHEN** ACL snapshot thiếu thông tin xác định quyền đọc cho tài liệu
- **THEN** việc xét candidate tuân theo policy của process
- **AND** snapshot thiếu thông tin không được coi là xác nhận quyền Drive hiện hành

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

Dịch vụ SHALL dùng cặp `document_id` và `section_id` trong project cấu hình, áp dụng điều kiện về trạng thái duyệt, phiên bản active và ACL như khi tìm kiếm. Dịch vụ SHALL xác minh quyền Drive trước khi trả nội dung section.

#### Scenario: Cùng section ID xuất hiện trong nhiều tài liệu
- **WHEN** caller có quyền đọc section và nhiều tài liệu dùng cùng `section_id`
- **THEN** kết quả chỉ chứa các đoạn của tài liệu được yêu cầu trong project cấu hình và đã xác minh quyền Drive

#### Scenario: Section không truy cập được
- **WHEN** section không có trong tài liệu và project được phép, thuộc bản nháp/cũ hoặc quyền Drive không được xác minh
- **THEN** phản hồi không chứa nội dung hoặc dẫn chiếu của section đó
- **AND** lỗi xác minh chỉ được báo bằng trạng thái tổng quát, không kèm định danh nguồn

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

Mỗi evidence SHALL kèm URL nguồn, định danh tài liệu và section, vị trí, phiên bản cùng rule ID và điểm khi phù hợp. Dịch vụ SHALL trả kết quả trống hoặc tín hiệu thiếu evidence khi không có đoạn đủ điều kiện. Dịch vụ SHALL xử lý nội dung nguồn như dữ liệu. Log MUST NOT chứa nội dung nguồn, token hoặc credentials.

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
