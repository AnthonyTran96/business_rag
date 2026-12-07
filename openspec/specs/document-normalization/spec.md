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

Bộ chuẩn hóa SHALL giữ revision kỹ thuật của Drive để đối chiếu nguồn. Việc chuẩn hóa và chia đoạn SHALL hoạt động mà không cần cấu hình ánh xạ nghiệp vụ.

#### Scenario: Không có căn cứ xác định đã duyệt hoặc đang hiệu lực
- **WHEN** người vận hành mở cấu hình cũ chứa `business_mapping`
- **THEN** ứng dụng bỏ qua trường này và giữ revision Drive cùng thông tin dẫn chiếu nguồn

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

### Requirement: Chuẩn hóa Markdown có cấu trúc

Bộ chuẩn hóa SHALL đọc Markdown UTF-8 với BOM tùy chọn, giữ tiếng Việt, mã kỹ thuật, thứ tự đọc, heading path và section ID. Văn bản, danh sách, trích dẫn, bảng dạng pipe và code block SHALL được chuyển thành nội dung truy xuất được với vị trí block; hàng bảng SHALL giữ header và vị trí hàng.

#### Scenario: Markdown kiến thức kỹ thuật
- **WHEN** tài liệu có heading ATX hoặc Setext lồng nhau, danh sách, trích dẫn, liên kết và bảng pipe
- **THEN** đầu ra giữ văn bản, đích liên kết, mã kỹ thuật và quan hệ heading theo thứ tự nguồn
- **AND** hàng bảng có ngữ cảnh header và vị trí phân biệt để đối chiếu nguồn

#### Scenario: Code và Mermaid chứa cú pháp giống heading
- **WHEN** fenced hoặc indented code chứa ký tự `#`, pipe, code tiếng Việt hoặc cú pháp Mermaid
- **THEN** nội dung code được giữ dưới dạng văn bản nguồn và không bị hiểu thành heading hoặc bảng bên ngoài code
- **AND** code không được thực thi và Mermaid không cần render

#### Scenario: Nội dung dài và heading trùng tên
- **WHEN** nhiều mục trùng tên hoặc một block code hay bảng dài phải chia theo ngân sách token
- **THEN** các đoạn giữ section và vị trí block/hàng tương ứng, với heading path hoặc header cần thiết
- **AND** xử lý lặp cùng đầu vào cho cùng hash và UUID, trong khi hai vị trí khác nhau có danh tính riêng

### Requirement: Giới hạn xử lý nội dung Markdown

Bộ chuẩn hóa SHALL xử lý Markdown cục bộ như dữ liệu nguồn; không tải đích liên kết hay ảnh, không thực thi code hoặc HTML, và không làm theo chỉ dẫn trong nội dung. Bytes không hợp lệ UTF-8 SHALL gây lỗi chuẩn hóa theo tài liệu, không âm thầm thay ký tự.

#### Scenario: Liên kết hoặc chỉ dẫn trong tài liệu
- **WHEN** Markdown chứa liên kết tương đối, URL, ảnh, HTML hoặc chỉ dẫn vận hành
- **THEN** pipeline chỉ trích xuất nội dung nguồn phù hợp và không phát sinh tải tài nguyên hoặc hành động theo các chỉ dẫn đó

#### Scenario: Encoding không hợp lệ
- **WHEN** tệp có bytes không giải mã được theo UTF-8
- **THEN** kết quả trả lỗi encoding phân biệt được kèm định danh tài liệu và không ghi nội dung vào log

#### Scenario: BOM và xuống dòng Windows
- **WHEN** hai tệp có cùng nội dung UTF-8 nhưng một tệp có BOM hoặc dùng CRLF
- **THEN** nội dung chuẩn hóa và định danh đoạn tương ứng nhất quán

### Requirement: Tương thích kho khi bổ sung Markdown

Việc bổ sung Markdown SHALL giữ fingerprint xử lý và khả năng mở kho của Word, Excel và PDF hiện có khi các cấu hình và phiên bản dependency liên quan không đổi. Markdown SHALL có fingerprint phản ánh phiên bản parser và quy tắc chuẩn hóa của nó.

#### Scenario: Nâng cấp trên kho chưa có Markdown
- **WHEN** kho hiện có chỉ chứa định dạng cũ và cấu hình cùng dependency xử lý cũ được giữ nguyên
- **THEN** hệ thống tiếp tục mở kho và sync no-op với `embedded_chunks=0`, không yêu cầu rebuild chỉ vì thêm hỗ trợ Markdown

#### Scenario: Quy tắc parser Markdown thay đổi
- **WHEN** phiên bản parser hoặc quy tắc chuẩn hóa Markdown thay đổi sau khi đã lập chỉ mục Markdown
- **THEN** fingerprint Markdown thay đổi và cơ chế phát hiện pipeline không tương thích hiện hành được áp dụng
