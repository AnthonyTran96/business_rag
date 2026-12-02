# document-normalization Specification

## Purpose

Chuyển tài liệu pilot thành nội dung có cấu trúc và các đoạn truy xuất được về nguồn, với metadata và định danh đủ nhất quán để luồng đồng bộ so sánh các lần xử lý.

## Requirements

### Requirement: Chuẩn hóa cấu trúc Word

Bộ chuẩn hóa SHALL giữ heading, mục, bảng và thứ tự đọc của tài liệu Word, đồng thời cung cấp vị trí nguồn kiểm tra được cho các khối nội dung đã trích xuất.

#### Scenario: Tài liệu Word tiếng Việt có bảng nhiều trang
- **WHEN** mẫu `.docx` chứa heading lồng nhau, tiếng Việt, mã nghiệp vụ và bảng kéo dài qua nhiều trang
- **THEN** đầu ra giữ đúng văn bản, mã nghiệp vụ, quan hệ heading và thứ tự các hàng của bảng
- **AND** có thể đối chiếu khối văn bản hoặc hàng bảng với mục tương ứng trong tài liệu nguồn

### Requirement: Chuyển đổi Word đời cũ cục bộ

Bộ chuẩn hóa SHALL xử lý `.doc` qua đường chuyển đổi cục bộ đã kiểm chứng sang `.docx`, giữ nguyên tệp gốc và dùng định danh của tài liệu nguồn trong đầu ra.

#### Scenario: Chuyển đổi thành công
- **WHEN** mẫu `.doc` được chuyển đổi thành công trên Windows
- **THEN** đầu ra được chuẩn hóa theo yêu cầu Word và vị trí dẫn chứng gắn với tài liệu nguồn

#### Scenario: Công cụ chuyển đổi thiếu hoặc lỗi
- **WHEN** không có công cụ chuyển đổi đã cấu hình hoặc chuyển đổi thất bại
- **THEN** kết quả báo nguyên nhân xử lý `.doc` và không trả tài liệu chuẩn hóa thành công

### Requirement: Chuẩn hóa vùng bảng Excel

Bộ chuẩn hóa SHALL giữ tên sheet, header và tọa độ hàng/cột hoặc vùng bảng của dữ liệu `.xlsx`, đồng thời áp dụng cấu hình loại trừ sheet hoặc vùng nếu có.

#### Scenario: Nhiều sheet, ô gộp và vùng bị loại trừ
- **WHEN** mẫu `.xlsx` có nhiều sheet, header gộp ô, mã nghiệp vụ tiếng Việt và một sheet hoặc vùng bị loại trừ theo cấu hình
- **THEN** đầu ra giữ quan hệ header với dữ liệu, tên sheet và vùng ô nguồn cho phần được giữ lại
- **AND** phần bị loại trừ không xuất hiện trong các đoạn được tạo

### Requirement: Chuẩn hóa PDF theo trang

Bộ chuẩn hóa SHALL giữ thứ tự đọc, số trang gốc và cấu trúc bảng trích xuất được từ PDF. Mỗi đoạn SHALL tham chiếu đến trang hoặc tập trang chứa nội dung của nó.

#### Scenario: PDF tiếng Việt có lớp văn bản và bảng
- **WHEN** PDF nhiều trang có nội dung tiếng Việt, mã nghiệp vụ và bảng
- **THEN** đầu ra giữ văn bản, thứ tự đọc và quan hệ ô trong bảng của mẫu kiểm thử
- **AND** mỗi đoạn có thể đối chiếu với đúng trang hoặc tập trang của tệp PDF gốc

### Requirement: OCR PDF scan cục bộ

Bộ chuẩn hóa SHALL hỗ trợ OCR tiếng Việt cục bộ cho trang có nội dung dạng ảnh cần nhận dạng khi OCR được cấu hình. Trang cần OCR nhưng không xử lý được SHALL có trạng thái lỗi rõ ràng.

#### Scenario: PDF scan hoặc PDF hỗn hợp
- **WHEN** PDF có trang scan tiếng Việt và OCR cục bộ đã sẵn sàng
- **THEN** văn bản nhận dạng được gắn số trang gốc, cùng với các khối văn bản trích xuất từ những trang có lớp văn bản

#### Scenario: OCR chưa sẵn sàng hoặc PDF không đọc được
- **WHEN** PDF có trang cần OCR nhưng OCR chưa được bật, thiếu dữ liệu ngôn ngữ hoặc xử lý thất bại, hoặc PDF bị mã hóa cần mật khẩu
- **THEN** kết quả báo lý do theo tài liệu, kèm số trang nếu xác định được, và không báo chuẩn hóa toàn bộ tài liệu thành công

### Requirement: Báo lỗi chuẩn hóa theo tài liệu

Bộ chuẩn hóa SHALL phân biệt lỗi parse với định dạng không hỗ trợ và trả trạng thái lỗi cho tài liệu bị ảnh hưởng.

#### Scenario: Tệp hỏng hoặc định dạng chưa hỗ trợ
- **WHEN** tệp thuộc định dạng đã duyệt bị hỏng hoặc tệp thuộc định dạng chưa bật
- **THEN** kết quả trả lỗi parse hoặc lỗi định dạng tương ứng cùng định danh nguồn, không ghi nội dung tài liệu vào log

### Requirement: Ánh xạ metadata nghiệp vụ

Bộ chuẩn hóa SHALL xác định `module`, `rule_id`, trạng thái duyệt và phiên bản nghiệp vụ theo metadata, tên, tiêu đề hoặc mapping đã cấu hình. Trạng thái hoặc phiên bản chưa xác định SHALL giữ `unknown`. Drive version SHALL được giữ riêng để phát hiện thay đổi kỹ thuật.

#### Scenario: Không có căn cứ xác định đã duyệt hoặc đang hiệu lực
- **WHEN** tài liệu có Drive version nhưng không có thông tin đủ để kết luận trạng thái duyệt hoặc phiên bản đang hiệu lực
- **THEN** trường nghiệp vụ tương ứng là `unknown` và đầu ra cung cấp đủ metadata để retrieval về sau loại tài liệu khỏi kết quả nghiệp vụ mặc định

### Requirement: Chia đoạn có định vị nguồn

Bộ chuẩn hóa SHALL chia đoạn theo cấu trúc tài liệu và dùng dải 300–800 token làm mục tiêu thử ban đầu. Mỗi đoạn SHALL giữ định vị nguồn, heading path, section/rule ID khi có và ngữ cảnh cần thiết để đọc dữ liệu bảng.

#### Scenario: Mục hoặc bảng dài phải chia thành nhiều đoạn
- **WHEN** một mục hoặc vùng bảng cần chia để phù hợp ngân sách token
- **THEN** từng đoạn vẫn truy được về mục hoặc vùng ô nguồn tương ứng và giữ header hoặc ngữ cảnh bảng cần thiết

### Requirement: Hash và định danh ổn định

Đầu ra SHALL có hash nội dung chuẩn hóa, fingerprint metadata, UUID point xác định từ project, tài liệu và danh tính chunk, cùng revision nguồn và fingerprint pipeline. Các đoạn trùng nội dung trong cùng tài liệu SHALL có danh tính riêng.

#### Scenario: Xử lý lặp cùng tài liệu và cấu hình
- **WHEN** cùng tài liệu được chuẩn hóa hai lần với dữ liệu và cấu hình giống nhau, trong đó hai đoạn có nội dung giống nhau ở hai vị trí
- **THEN** các hash, fingerprint và UUID tương ứng giống nhau giữa hai lần chạy, đồng thời hai vị trí có UUID khác nhau

#### Scenario: Chỉ đổi metadata nguồn
- **WHEN** metadata thuộc phạm vi fingerprint thay đổi và nội dung dùng để embedding cùng với vị trí các đoạn giữ nguyên
- **THEN** fingerprint metadata thay đổi và hash nội dung cùng UUID đoạn giữ nguyên
