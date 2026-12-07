# Spec Delta

## ADDED Requirements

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
