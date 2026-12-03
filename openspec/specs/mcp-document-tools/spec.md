# mcp-document-tools Specification

## Purpose

Cho phép Codex gọi các dịch vụ đồng bộ và tra cứu tài liệu qua MCP stdio trong phạm vi dự án. Giao diện cung cấp trạng thái có thể kiểm tra sau gián đoạn và dẫn chiếu có thể đối chiếu với nguồn.

## Requirements

### Requirement: Công bố năm tool MCP với schema đầu vào

MCP SHALL công bố đủ năm tool và khai báo kiểu, trường bắt buộc cùng giới hạn độ dài của đầu vào văn bản trong schema. Server SHALL từ chối giá trị sai kiểu, chuỗi bắt buộc rỗng hoặc chỉ có khoảng trắng, giá trị vượt giới hạn, trường thừa và bộ lọc ngoài danh sách cho phép trước khi gọi dịch vụ.

#### Scenario: Client khám phá năm tool
- **WHEN** client đã khởi tạo phiên stdio và gọi `tools/list`
- **THEN** danh sách công bố đúng các tool và đối số sau
  - `sync_documents(project_id)`
  - `get_sync_status(project_id)`
  - `search_business_rules(query, project_id, module?)`
  - `search_documentation(query, project_id, filters?)`, với `module` là trường tùy chọn duy nhất trong `filters`
  - `get_document_section(document_id, section_id)`

#### Scenario: Đối số không hợp lệ
- **WHEN** caller gửi query quá giới hạn đã công bố, ID sai kiểu, trường ngoài schema hoặc bộ lọc không được hỗ trợ
- **THEN** client nhận lỗi xác thực đầu vào và yêu cầu không truy cập Drive, model hay kho

### Requirement: Giữ quyền và phạm vi tại biên MCP

MCP SHALL áp dụng quyền đọc và sync theo cấu hình tin cậy của process. Tool nhận `project_id` SHALL yêu cầu giá trị khớp project đã cấu hình. Tool đọc section SHALL dùng project cố định của process. Chỉ lời gọi `sync_documents` có quyền SHALL kích hoạt sync.

#### Scenario: Sai project hoặc thiếu quyền
- **WHEN** caller gửi project khác, dùng danh tính chỉ có quyền đọc để yêu cầu sync, hoặc gọi tool đọc khi thiếu quyền đọc
- **THEN** yêu cầu bị từ chối trước khi thực hiện thao tác tương ứng
- **AND** phản hồi không tiết lộ thông tin của project hoặc tài liệu ngoài quyền

#### Scenario: Tra cứu độc lập với đồng bộ
- **WHEN** caller có quyền đọc và gọi status, tìm kiếm hoặc đọc section
- **THEN** tool chỉ đọc trạng thái hoặc evidence trong phạm vi cho phép và không kích hoạt đồng bộ

### Requirement: Trả báo cáo sync và trạng thái có cấu trúc

`sync_documents` SHALL trả trạng thái, số đếm, mốc thời gian và mã lỗi khi có theo hợp đồng `document-sync`. `get_sync_status` SHALL trả trạng thái và mốc thời gian đã ghi nhận khi có thể đọc kho nhất quán, hoặc báo trạng thái bận hay lỗi có thể xử lý.

#### Scenario: Đồng bộ lần đầu và lần lặp không đổi
- **WHEN** lần sync đầu lập chỉ mục nguồn hợp lệ và lần sync tiếp theo gặp nguồn cùng metadata và pipeline
- **THEN** lần đầu trả `updated` cùng số đếm tương ứng, lần sau trả `up_to_date` với `embedded_chunks=0`
- **AND** `get_sync_status` trả trạng thái và mốc thời gian đã chốt của lần sync gần nhất

#### Scenario: Đang có sync hoặc sync gặp lỗi
- **WHEN** caller kiểm tra trạng thái trong lúc sync giữ khóa hoặc lần sync kết thúc với lỗi
- **THEN** client nhận trạng thái bận trong ngân sách chờ cho phép hoặc nhận kết quả tương ứng với trạng thái đã ghi
- **AND** `partial_failure`, `failed` và `in_progress` không được báo là hoàn tất thành công

### Requirement: Duy trì khả năng kiểm tra và phục hồi khi lời gọi gián đoạn

Khi lời gọi sync hết thời gian hoặc bị hủy, client SHALL nhận trạng thái chưa xác nhận hoàn tất hoặc lỗi tương ứng. Server SHALL cho phép kiểm tra lại bằng `get_sync_status` và thử `sync_documents` an toàn. Hai lời gọi SHALL không đồng thời ghi cùng kho. Client chỉ SHALL báo thành công dựa trên kết quả sync đã xác nhận.

#### Scenario: Client hết thời gian hoặc hủy trong lúc sync
- **WHEN** một lời gọi sync đang chạy vượt ngân sách của client hoặc client hủy lời gọi
- **THEN** client không nhận xác nhận sync thành công từ lời gọi đã gián đoạn
- **AND** client có thể kiểm tra lại để thấy trạng thái bận, trạng thái đã chốt, hoặc lỗi yêu cầu phục hồi
- **AND** thử lại không tạo hai tác vụ ghi đồng thời

#### Scenario: Process dừng giữa các bước ghi
- **WHEN** process dừng sau khi đã ghi pending và trước khi chốt tài liệu
- **THEN** phiên mới cho phép thử sync lại để xử lý pending theo hợp đồng `document-sync`
- **AND** dữ liệu chưa nhất quán không được trả dưới dạng evidence hoặc báo `up_to_date`

### Requirement: Trả evidence có cấu trúc với dẫn chiếu nguồn

Ba tool truy xuất SHALL trả trạng thái, evidence và độ mới theo hợp đồng `document-retrieval`. Mỗi evidence SHALL giữ URL, document ID, section ID, vị trí và phiên bản, cùng rule ID hoặc điểm nếu có. Client SHALL có thể dùng định danh từ kết quả tìm kiếm để gọi `get_document_section`.

#### Scenario: Tìm và mở section của tài liệu mẫu
- **WHEN** caller tìm bằng câu hỏi tiếng Việt hoặc mã nghiệp vụ, rồi dùng cặp ID từ kết quả để mở section
- **THEN** cả hai phản hồi cho phép đối chiếu nội dung, URL và vị trí với tài liệu mẫu

#### Scenario: Evidence thiếu hoặc quyền Drive thay đổi
- **WHEN** không có đoạn phù hợp hoặc tài liệu đã mất quyền đọc, ra ngoài phạm vi hoặc chưa xác minh được
- **THEN** phản hồi không chứa evidence hay dẫn chiếu của tài liệu bị loại
- **AND** trạng thái hoặc mã lỗi cho biết thiếu evidence hay xác minh không đầy đủ khi phù hợp

### Requirement: Báo lỗi vận hành qua kênh phù hợp

MCP SHALL giữ stdout dành riêng cho giao thức. Lỗi khởi động SHALL có chẩn đoán trên stderr hoặc tệp log. Lỗi Drive, model và kho trong lời gọi SHALL có mã hoặc thông báo cho phép client xử lý. Log và thông báo lỗi SHALL không chứa nội dung nguồn, token hoặc credentials.

#### Scenario: Cấu hình hoặc kho không mở được khi khởi động
- **WHEN** cấu hình thiếu trường bắt buộc hoặc kho local chưa được khởi tạo hay đang do process khác giữ
- **THEN** process thoát với trạng thái lỗi và cung cấp chẩn đoán phù hợp ngoài stdout

#### Scenario: Phụ thuộc lỗi trong phiên MCP
- **WHEN** Drive, model hoặc kho trả lỗi trong lúc chạy tool
- **THEN** client nhận phản hồi giao thức hợp lệ có trạng thái lỗi hoặc mã lỗi có thể xử lý, không kèm stack trace chứa dữ liệu nguồn hoặc bí mật

### Requirement: Kiểm chứng trên Codex trước khi dùng trích đoạn pilot

Luồng MCP SHALL được kiểm chứng trên Codex Windows bằng fixture với cấu hình phạm vi project. Pilot Drive SHALL xác minh lần sync đầu và lần sync không đổi với kho cục bộ. Trích đoạn VRB chỉ SHALL được đưa vào Codex sau khi quyền sử dụng đã được xác nhận.

#### Scenario: Chạy đầu cuối trên Codex với fixture riêng
- **WHEN** Codex khởi chạy MCP bằng Python trong `.venv` và đường dẫn cấu hình tuyệt đối
- **THEN** client khám phá và gọi được cả năm tool, đối chiếu được dẫn chiếu và ghi nhận kết quả timeout, hủy và thử lại

#### Scenario: Chạy pilot với phạm vi Drive đã chốt
- **WHEN** người vận hành đồng bộ nguồn pilot với cấu hình đã duyệt
- **THEN** kết quả lần đầu cho phép đối chiếu số tệp và số đoạn với phạm vi pilot và kiểm tra mẫu dẫn chiếu theo `ISD`, `FSD`, `URD`
- **AND** lần chạy lại trên nguồn không đổi xác nhận `up_to_date` và `embedded_chunks=0`
- **AND** dùng fixture hoặc thư mục test riêng cho các kịch bản sửa nội dung, đổi metadata, di chuyển, xóa hoặc thu hồi quyền

### Requirement: Chạy MCP Streamable HTTP dùng chung trên máy local

Runtime SHALL cho phép khởi động MCP độc lập tại `http://127.0.0.1:<port>/mcp` với cổng mặc định 8765. HTTP SHALL chỉ lắng nghe loopback và xác thực Host cùng Origin khi có. Runtime SHALL giữ tùy chọn stdio cho client khởi chạy server.

#### Scenario: Hai phiên kết nối vào cùng một server
- **WHEN** hai MCP client độc lập khởi tạo phiên HTTP tới cùng URL
- **THEN** cả hai khám phá cùng năm tool, gọi được tool với cùng phạm vi dự án và nhận phản hồi có cấu trúc
- **AND** ngắt một phiên không làm phiên còn lại mất khả năng gọi tool

#### Scenario: Yêu cầu HTTP ngoài phạm vi local
- **WHEN** yêu cầu có Host ngoài danh sách loopback hoặc gửi Origin từ trình duyệt
- **THEN** server từ chối yêu cầu trước khi thực thi tool

### Requirement: Điều phối tool giữa các phiên HTTP

Một tiến trình HTTP SHALL giữ một kho Qdrant Local suốt vòng đời server. Mọi phiên SHALL dùng cùng giới hạn một tool đang chạy. Khi tiến trình dừng bình thường, server SHALL hoàn tất cleanup trên luồng sở hữu kho và giải phóng khóa.

#### Scenario: Hai phiên gọi tool cùng lúc
- **WHEN** một phiên đang chạy tool và phiên thứ hai gửi lời gọi hợp lệ
- **THEN** phiên thứ hai nhận `in_progress` và có thể gọi thành công sau khi tool đầu hoàn tất

#### Scenario: Khởi động lại server dùng cùng index
- **WHEN** server HTTP đã dừng bình thường
- **THEN** server mới có thể mở lại cùng kho và phục vụ các phiên mới
