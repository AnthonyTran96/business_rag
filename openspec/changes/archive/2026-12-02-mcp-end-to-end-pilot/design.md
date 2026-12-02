# Design

## Context

[Proposal](proposal.md) và [spec `mcp-document-tools`](specs/mcp-document-tools/spec.md) mô tả phạm vi mục 6. Entrypoint stdio hiện mở Qdrant Local để xác nhận kho đã khởi tạo. Các dịch vụ gọi Drive, Qdrant và model đồng bộ. `DocumentSync` dùng khóa scope và ghi pending trước khi sửa point. `DocumentRetrieval` xác minh quyền Drive trước khi trả evidence. Qdrant Local dùng SQLite cho persistence, nên thiết kế cần kiểm soát luồng sử dụng client từ lúc mở đến lúc đóng.

## Goals / Non-Goals

- Giữ vòng lặp MCP phản hồi trong khi thao tác đồng bộ chạy, đồng thời bảo toàn thứ tự ghi và khả năng phục hồi của kho.
- Dùng cùng giao diện MCP cho fixture Codex và pilot VRB cục bộ. Việc đo chất lượng retrieval bằng Golden Dataset thuộc mục 7.

## Decisions

### Một luồng làm việc sở hữu kho và model

Dùng MCP `Server` low-level hiện có. Tại startup, tạo `ThreadPoolExecutor(max_workers=1)` và mở `open_storage` trên luồng này trước khi bắt đầu phục vụ. Luồng đó tạo `IndexStorage`, dịch vụ retrieval và model runtime dùng chung. Giữ model lazy-load. Cho `sync_project` nhận runtime đã có khi gọi từ MCP, vẫn hỗ trợ cách gọi hiện tại và mở Drive transport riêng cho mỗi lần sync. Chạy các thao tác dịch vụ và đóng client trên cùng luồng sở hữu. Giữ khóa kho liên process và khóa manifest hiện có. Cách này cũng tuần tự hóa truy cập model, kể cả bước rerank chạy sau khi khóa manifest đã được nhả.

### Thời gian chờ của lời gọi và vòng đời thao tác sync

Vòng lặp MCP giữ một tham chiếu đến thao tác dịch vụ đang chạy. Sau khi xác thực đầu vào và quyền, lời gọi mới trả `in_progress` khi luồng xử lý đang bận và không xếp hàng thêm thao tác. `tools/list` chỉ đọc schema và vẫn phản hồi. Đặt trạng thái bận trước khi nhường vòng lặp và chỉ bỏ khi future thật sự hoàn tất. Trả `in_progress` cho status trong lúc chờ, sau đó đọc mốc đã chốt từ kho. Khi đọc thấy pending, báo `recovery_required` cùng các mốc đã ghi, lấy cả hai từ cùng snapshot dưới khóa. Kiểm tra quyền đọc trước khi tiết lộ trạng thái bận hoặc pending.

Dùng `asyncio.shield` để tách việc hủy chờ phản hồi khỏi future của thao tác đã nhận. SDK xử lý thông báo hủy trên stdio. Với timeout hoặc hủy, client kiểm tra status sau đó thay vì suy ra kết quả của thao tác. Khi transport đóng bình thường, ngừng nhận việc, chờ thao tác đã nhận và đóng kho trên luồng sở hữu. Khi process bị kết thúc cưỡng bức, phiên kế tiếp kiểm tra và phục hồi pending theo `document-sync`. Thiết kế sử dụng timeout của client cho toàn bộ tool call và các timeout Drive/parser hiện có cho từng phụ thuộc. Một worker có thể còn chạy sau khi hết thời gian chờ của client.

### Schema, quyền và tuần tự hóa

Khai báo đầu vào từng tool bằng kiểu dữ liệu xác thực nghiêm ngặt và sinh JSON Schema từ cùng định nghĩa. Dùng giới hạn đo theo ký tự, dự kiến 4.096 cho `query`, 256 cho module và các ID. Chấp nhận `module` trong `filters` và từ chối khóa ngoài khai báo, chuỗi trắng hoặc giá trị vượt giới hạn. So khớp `project_id` chính xác với cấu hình. Dùng `require_access` ở biên MCP trước kiểm tra bận, giữ kiểm tra quyền hiện có trong dịch vụ.

Trả JSON có cấu trúc từ `SyncReport`, `Freshness` và `RetrievalResult`. Giữ mã trạng thái và lỗi của dịch vụ, tuần tự hóa timestamp, UUID và vị trí dẫn chiếu ở dạng JSON. Lỗi đầu vào/quyền dùng phản hồi lỗi của tool với mã ổn định. Lỗi vận hành đã biết giữ trạng thái có thể xử lý, và lỗi ngoài dự kiến trả mã tổng quát. Tách phản hồi `in_progress` của thao tác đang chạy khỏi báo cáo hoàn tất. Với status, biểu diễn pending bằng tín hiệu phục hồi để một `last_success_at` từ lần trước không bị hiểu là lần chạy mới đã thành công.

### Giữ sạch giao thức stdio và log

Cấp cho `stdio_server` stream UTF-8 dành riêng cho giao thức. Chuyển output ngoài giao thức của model, parser và tiến trình con ra khỏi stream đó. Giữ log ứng dụng có cấu trúc và chỉ ghi mã lỗi, tên tool cùng thông tin chẩn đoán không nhạy cảm. Lọc log của các logger SDK và thư viện có thể ghi nguyên message, query hoặc nội dung, kể cả khi log ứng dụng bật `DEBUG`. Kiểm thử với dependency giả lập ghi ra stdout và với đường dẫn tiếng Việt trên Windows.

### Kiểm chứng client và pilot

- Fixture dùng kho Qdrant và các dịch vụ sync/retrieval thật, với Drive và suy luận thay bằng dữ liệu/kết quả xác định. Dùng launcher fixture trong test để Codex chạy đúng wiring MCP, với cấu hình ở phạm vi project và đường dẫn tuyệt đối. Dùng bộ kiểm thử stdio để ép đúng thời điểm hủy sau khi sync bắt đầu, giữ worker bận, thử gọi trùng và xác minh trạng thái sau khi worker kết thúc. Chạy thêm trên Codex để ghi nhận việc khám phá và gọi cả năm tool, mở đúng section, cùng hành vi timeout, hủy và thử lại mà client quan sát được.
- Dùng `tool_timeout_sec` ở cấu hình Codex để kiểm chứng ngân sách ngắn có chủ đích trên fixture. Đo riêng thời gian khởi động, sync đầu và sync no-op trước khi chọn ngân sách cho pilot. `codex mcp get --json` trên CLI 0.172.0 đã đọc được trường này qua cấu hình ghi đè của phiên.
- Chạy pilot với launcher và cấu hình thật, kho cục bộ riêng và client MCP cục bộ. Đối chiếu danh mục Drive, báo cáo sync và số point theo từng nhánh. Kiểm tra mẫu dẫn chiếu tại máy. Nếu chưa có quyền đưa trích đoạn VRB vào Codex, giữ lượt chạy Codex trên fixture. Chạy lại pilot cùng phạm vi và pipeline để xác minh `embedded_chunks=0`. Dùng fixture hoặc thư mục test riêng cho thay đổi tài liệu và quyền.

## Risks / Trade-offs

- **Worker bận trong lần sync dài** — Các tool cần kho trả trạng thái bận nhanh. Lần sync đầu trên CPU cần ngân sách khác với lần no-op. Đo thời gian thay vì lấy timeout từng lượt Drive hoặc parser làm timeout toàn tool.
- **Process bị kết thúc khi ghi** — Kiểm chứng bằng kho test có pending, sau đó mở lại và chạy sync để phục hồi. Chặn evidence trong thời gian trạng thái chưa nhất quán.
- **Bản nháp hoặc bản cũ trong nguồn** — Tài liệu trong phạm vi vẫn có thể được trả qua MCP nếu Drive xác minh quyền đọc. Trả revision kỹ thuật của nguồn để người dùng đối chiếu. Áp dụng thống nhất cho mọi dự án.

## Migration Plan

Triển khai bằng entrypoint và schema kho hiện hành. Bỏ qua trường cấu hình và hash ánh xạ cũ khi đọc cấu hình hoặc manifest. Giữ payload đã chốt và các hash tương ứng để mở lại kho cũ mà không cần tái lập chỉ mục. Tạo cấu hình và kho fixture riêng, kiểm chứng stdio rồi mới cấu hình pilot. Khi quay lại phiên bản trước, đóng phiên MCP để nhả kho trước khi khởi chạy lại. Nếu kho còn pending, chạy phục hồi bằng luồng sync chuẩn trước khi dùng evidence.
