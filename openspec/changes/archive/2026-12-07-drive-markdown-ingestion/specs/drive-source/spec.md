# Spec Delta

## ADDED Requirements

### Requirement: Nhận diện và tải Markdown lưu trên Drive

Adapter SHALL nhận file MIME `text/markdown` hoặc `text/x-markdown`, và file có đuôi `.md`/`.markdown` không phân biệt hoa thường với MIME `text/plain` hoặc `application/octet-stream`. Markdown SHALL được tải nguyên bản trong phạm vi và giới hạn hiện hành, giữ định danh, revision và URL Drive.

#### Scenario: File Markdown có MIME chuyên biệt
- **WHEN** file `knowledge.md` có MIME `text/markdown` nằm trong cây nguồn và có quyền tải
- **THEN** file được chọn để đồng bộ và tải trực tiếp thành tài liệu Markdown, không gọi export Google Workspace
- **AND** áp dụng kiểm tra revision, phạm vi, dung lượng và checksum khi có như các file tải trực tiếp khác

#### Scenario: MIME thông thường với tên Markdown
- **WHEN** file tên `KNOWLEDGE.MD` hoặc `rules.markdown` có MIME `text/plain` hoặc `application/octet-stream`
- **THEN** file được nhận diện là Markdown trong tải, đồng bộ và xác minh quyền retrieval

#### Scenario: File ngoài phạm vi định dạng
- **WHEN** file `.txt` có MIME `text/plain`, hoặc file `.md` có MIME Google Workspace hay một MIME nhị phân không hỗ trợ
- **THEN** đuôi tên không được dùng để mở rộng hỗ trợ sang các loại đó
- **AND** các đường xử lý định dạng đã hỗ trợ và export được cấu hình vẫn áp dụng như trước

### Requirement: Truy xuất Markdown theo quyền Drive hiện hành

Adapter SHALL cho phép xác minh tài liệu Markdown bằng cùng quy tắc định dạng dùng khi tải và đồng bộ. Mỗi lần retrieval SHALL tiếp tục kiểm tra quyền lấy nội dung và chuỗi thư mục cha về root, không dựa vào ACL snapshot hoặc kết quả xác minh của lời gọi trước.

#### Scenario: Tìm và đọc section Markdown đã đồng bộ
- **WHEN** Markdown đã index vẫn ở trong cây nguồn và tài khoản hiện hành có quyền lấy nội dung
- **THEN** kiểm tra định dạng không loại tài liệu đó khỏi tìm kiếm hoặc đọc section

#### Scenario: Markdown mất quyền hoặc rời phạm vi
- **WHEN** tài liệu Markdown bị từ chối tải, di chuyển ra ngoài root hoặc không thể xác minh quyền hiện hành
- **THEN** nội dung không được đưa vào reranker hoặc trả về như evidence đủ quyền
