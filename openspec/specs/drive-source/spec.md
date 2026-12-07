# drive-source Specification

## Purpose

Cung cấp kết nối Google Drive chỉ đọc để kiểm kê và tải tài liệu trong phạm vi đã cấu hình cho dự án. Kết quả quét cho biết dữ liệu nào đã được xác minh để luồng đồng bộ có thể xử lý thay đổi an toàn.

## Requirements

### Requirement: Xác thực Google Drive chỉ đọc

Nguồn Drive SHALL dùng OAuth Desktop với scope `drive.readonly` và lưu credentials, token ở máy người vận hành ngoài Git. Kết quả và log của adapter SHALL loại bỏ credentials, token và nội dung tài liệu.

#### Scenario: Cấp quyền bằng tài khoản pilot
- **WHEN** người vận hành cấp quyền bằng tài khoản có quyền đọc thư mục pilot
- **THEN** adapter dùng quyền chỉ đọc để kiểm tra root, liệt kê và tải tệp đủ điều kiện

#### Scenario: Token hết hạn hoặc bị thu hồi
- **WHEN** adapter gặp token hết hạn hoặc không thể làm mới
- **THEN** adapter làm mới token nếu có thể, hoặc báo cần cấp quyền lại mà không ghi thông tin xác thực vào log

### Requirement: Cấu hình nguồn bằng ID thư mục gốc

Cấu hình nguồn SHALL dùng `source.folder_id` làm ranh giới quét. Cấu hình chứa `source.allowed_branches` SHALL bị từ chối với hướng dẫn chuyển đổi.

#### Scenario: Chuyển cấu hình giới hạn nhánh
- **WHEN** người vận hành nạp YAML còn danh sách nhánh cũ
- **THEN** hệ thống báo trường đã bị bỏ và yêu cầu chọn root mong muốn, bỏ trường cũ và dựng kho riêng cho phạm vi mới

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

### Requirement: Tải và export có giới hạn

Adapter SHALL tải tệp nhị phân trong phạm vi và export loại Google Workspace được bật. Adapter SHALL áp dụng timeout, giới hạn dung lượng và retry hữu hạn có backoff cho lỗi tạm thời, đồng thời trả lỗi có thể phân biệt khi không lấy được nội dung.

#### Scenario: Tải tệp nhị phân đã duyệt
- **WHEN** tệp `.docx`, `.doc`, `.xlsx` hoặc `.pdf` nằm trong phạm vi, có quyền tải và đáp ứng giới hạn cấu hình
- **THEN** adapter trả nội dung nhị phân và metadata nguồn, đồng thời báo lỗi nếu checksum sẵn có không khớp

#### Scenario: Export tài liệu Google Workspace
- **WHEN** tệp Google Workspace trong phạm vi có loại export được cấu hình
- **THEN** adapter trả nội dung ở định dạng đích đã cấu hình và giữ định danh của tệp nguồn
- **AND** loại chưa bật được báo là không hỗ trợ

#### Scenario: Lỗi tạm thời hoặc tải bị từ chối
- **WHEN** thao tác gặp lỗi tạm thời, thiếu quyền tải hoặc vượt giới hạn dung lượng
- **THEN** adapter chỉ retry lỗi tạm thời trong giới hạn cho phép và báo loại lỗi tương ứng nếu thao tác thất bại
- **AND** dữ liệu thiếu hoặc lỗi không được trả như nội dung tải thành công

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
