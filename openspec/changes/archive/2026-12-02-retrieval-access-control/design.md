# Design

## Context

Xem [proposal](proposal.md) và hai spec delta [document-retrieval](specs/document-retrieval/spec.md), [drive-source](specs/drive-source/spec.md). `IndexStorage.read_evidence()` đã giữ khóa, kiểm tra binding, pending, pipeline và đối chiếu point với manifest. `hybrid_search()` đã áp dụng cùng bộ lọc cho hai nhánh Qdrant. Payload hiện lưu `status`, `active`, `version`, `acl` và `acl_known`.

## Goals / Non-Goals

- Cung cấp dịch vụ Python dùng chung cho tìm quy tắc, tìm tài liệu và mở section để MCP và Eval gọi qua cùng đường kiểm soát truy cập.
- Giữ khả năng đọc index đã tạo ở mục 4 và giữ ngữ nghĩa sync hiện hành. Đăng ký MCP tool, chính sách nhiều người dùng và Project Eval thuộc phạm vi các change sau.

## Decisions

### Quyền gắn với process và project

- Mở rộng `AccessConfig` của policy `single-user` bằng hai quyền boolean đọc và sync, mặc định bật để tương thích với cấu hình pilot hiện có. Danh tính hiệu lực là tài khoản OAuth Desktop do cấu hình process chọn. Quyền đọc điều khiển tìm kiếm, mở section và xem trạng thái. Quyền sync điều khiển gọi đồng bộ. Kiểm tra tại biên dịch vụ trước khi truy cập kho, tải model hay mở kết nối Drive. Giữ lời gọi Python hiện có tương thích bằng cách suy ra project từ cấu hình khi điểm gọi nội bộ hiện hành chưa nhận `project_id`.
- Dịch vụ chỉ nhận trường lọc nghiệp vụ cho phép. MVP dùng `module` cho cả hai đường tìm kiếm. Section nhận `document_id` và `section_id` và luôn dùng project của process. Dựng bộ lọc có kiểu từ các giá trị này cùng ràng buộc bắt buộc của server. Đầu vào sai project hoặc trường lọc ngoài danh sách trả lỗi chuẩn hóa. Cách này tránh đưa cú pháp filter của Qdrant ra giao diện dịch vụ.

### Lọc trên payload mục 4

- Dùng chung điều kiện `project_id`, `status=approved`, `active=true` và `version` có giá trị nghiệp vụ đã xác định. Thêm `module` khi được chỉ định. Áp dụng bộ lọc trước Top K ở cả dense và sparse, và áp dụng cùng điều kiện nghiệp vụ cho đọc section. Truy vấn nghiệp vụ giữ `rule_id` khi có để hỗ trợ cả nội dung quy tắc chưa được gán mã riêng.
- Policy một người dùng loại snapshot được ghi nhận là đã biết nhưng có ACL rỗng. Snapshot chưa biết (`acl_known=false`, `acl` rỗng hoặc null) và snapshot đã biết có danh sách quyền được xét tiếp theo các điều kiện còn lại. Payload thiếu cờ hoặc có cờ mâu thuẫn với trạng thái rỗng bị loại. Thử trực tiếp trên Qdrant Local với `MatchValue` và `IsEmptyCondition` đã cho đúng kết quả với năm trạng thái mẫu. Danh sách ACL lưu từ Drive mô tả người được cấp quyền và có thể thiếu khi tài khoản hiện hành không có quyền chia sẻ tệp. Quyền hiệu lực của tài khoản được xác minh qua `capabilities.canDownload` trong lần đọc. [Tài nguyên files của Drive](https://developers.google.com/workspace/drive/api/reference/rest/v3/files) · [Quyền chia sẻ và capabilities](https://developers.google.com/workspace/drive/api/guides/manage-sharing)

### Xác minh Drive trong từng lời gọi

- Tra metadata bằng OAuth đã cấu hình. Với một lời gọi có candidate, xác minh root và lấy danh sách trực tiếp dưới root để nhận diện nhánh cấu hình theo cùng quy tắc tên duy nhất và phân trang của sync. Dò chuỗi parent từ mỗi tệp tới nhánh đã xác nhận. Dùng lại logic đối chiếu cây hiện có cho Shared Drive, thư mục lồng nhau, thư mục trong thùng rác và quan hệ parent bất định. Khi cần, kiểm tra danh tính của mục trả về và sự nhất quán giữa nhánh đã liệt kê với cây parent đang đọc.
- Với tệp nguồn hợp lệ, `canDownload=true` là tín hiệu quyền lấy nội dung hiện hành cho pilot. `false` là từ chối. Giá trị thiếu, lỗi xác thực, lỗi mạng, root hoặc chuỗi parent không xác minh được đều loại evidence bị ảnh hưởng. File đã vào thùng rác, shortcut, tệp ngoài cây đã xác nhận và định dạng ngoài phạm vi đọc cấu hình cũng bị loại. Dùng metadata để kiểm tra phạm vi và quyền theo yêu cầu, thay cho việc tải lại nội dung hoặc quét đệ quy toàn bộ kho mỗi lần đọc. [Giới hạn tải nội dung trên Drive](https://developers.google.com/workspace/drive/api/guides/content-restrictions)
- Chỉ giữ kết quả theo `document_id` và metadata thư mục dùng chung trong lời gọi hiện tại. Dùng một ngân sách xác minh dựa trên `timeout_seconds` cho nhóm yêu cầu Drive, truyền thời gian còn lại xuống các yêu cầu có retry. Khi hết ngân sách, đánh dấu phần chưa xác minh là không đủ quyền để trả evidence. Kết quả xác minh chỉ phục vụ retrieval, không sửa manifest và không phân loại tệp là đã xóa cho sync.

### Đọc nội dung sau khi xác minh

- Trong `read_evidence()`, chuẩn hóa embedding query và tái sử dụng kiểm tra định dạng dense/sparse của luồng sync. Dùng Top K hiện có, mặc định dense 50, sparse 50, RRF 30 và 10 kết quả cuối. Mở rộng helper `hybrid_search()` bằng tùy chọn chọn trường payload, giữ mặc định hiện hành cho caller cũ. Tìm kiếm và duyệt section lấy point ID, document ID và metadata cần định danh. Sau khi xác minh Drive, chỉ nạp payload của các point đã xác minh và đối chiếu lại project, document, section khi áp dụng và point ID với lần chọn ban đầu.
- Rerank các cặp query và nội dung đã xác minh bằng runtime hiện có. Xếp theo điểm rerank giảm dần, dùng thứ tự RRF để phân xử đồng điểm và kiểm tra điểm hữu hạn. Section trả các chunk đã chọn theo thứ tự vị trí nguồn, dùng chunk ID để phân xử đồng vị trí. Giữ các dẫn chiếu riêng cho đoạn trùng văn bản. Đọc payload và tạo evidence nhất quán dưới khóa. Bản chụp evidence đã xác minh có thể đưa vào reranker sau khi nhả khóa vì reranker chỉ sắp xếp dữ liệu đã đọc, còn việc sync có thể tiếp tục.
- Dùng một kiểu kết quả cho hai đường tìm kiếm và đọc section. Trả nội dung đã xác minh, URL nguồn, định danh tài liệu/chunk/section, vị trí, phiên bản nghiệp vụ và nguồn, rule ID khi có, điểm với kết quả tìm kiếm, trạng thái và mốc sync. Dùng link Drive theo file ID khi payload thiếu `webViewLink`. Trả chỉ báo thiếu evidence nếu danh sách rỗng và trạng thái tổng quát nếu xác minh Drive không đầy đủ. Chuẩn hóa lỗi kho/model và lỗi Drive để phản hồi, log và biểu diễn kết quả không lộ nội dung ngoài quyền, token, credentials hay định danh của tài liệu bị loại.

## Risks / Trade-offs

- Độ trễ Drive tăng theo số tài liệu và độ sâu của cây thư mục. Dùng một lần xác định nhánh cho mỗi lời gọi, tái sử dụng metadata cha trong lời gọi và dừng khi hết ngân sách.
- RRF có thể trả ít hơn `final_top_k` sau khi lọc quyền hiện hành. Trả số evidence đủ điều kiện đã tìm thấy và trạng thái xác minh để caller phân biệt lần tra cứu thiếu evidence với lần kiểm tra Drive chưa đầy đủ.
- Metadata Drive và index cục bộ được quan sát ở hai thời điểm. Khóa giữ nhất quán cho index trong lần đọc. Xác minh từng lời gọi thu hẹp khoảng thời gian áp dụng quyền. Các mốc sync vẫn mô tả phiên bản nội dung đã lập chỉ mục.

## Migration Plan

- Giữ schema payload, manifest, cấu hình storage và fingerprint pipeline hiện có. Quyền đọc/sync mới là quyền ở biên dịch vụ và không tham gia fingerprint. Cấu hình cũ dùng giá trị mặc định, cấu hình mới có thể tắt từng quyền theo nhu cầu. Khi quay về runtime cũ, bỏ các trường quyền mới khỏi cấu hình vì runtime cũ kiểm tra trường dư.
- Kiểm chứng mở index do sync tạo bằng fixture, cùng hồi quy sync, ingest và MCP stdio. Kiểm tra quyền trên cả hai nhánh hybrid và đường đọc section. Pilot thực hiện theo kế hoạch mục 6.
