# Tasks

## 1. Giao diện MCP và quyền truy cập

- [x] 1.1 Đăng ký năm tool và sinh JSON Schema từ cùng định nghĩa dùng khi xác thực. Kiểm thử `tools/list`, trường bắt buộc, `filters.module`, sai kiểu, trường thừa, chuỗi trắng và các giá trị tại hoặc vượt giới hạn độ dài. Xác nhận yêu cầu sai không chạy dịch vụ.
- [x] 1.2 Nối năm tool vào sync và retrieval. Kiểm tra quyền và project trước khi đọc trạng thái hoặc báo bận. Kiểm thử sai project, cấu hình chỉ đọc, cấu hình thiếu quyền đọc và việc các tool đọc không kích hoạt sync.
- [x] 1.3 Tuần tự hóa báo cáo sync, trạng thái và evidence thành JSON có cấu trúc. Kiểm thử số đếm, timestamp, UUID, vị trí và phiên bản, cùng việc dùng `document_id` và `section_id` từ kết quả tìm kiếm để đọc section. Kiểm thử mã lỗi của Drive, model, kho và phản hồi thiếu evidence hoặc xác minh quyền không đầy đủ.

## 2. Vòng đời stdio, kho và thao tác sync

- [x] 2.1 Mở, sử dụng và đóng Qdrant trên một luồng làm việc. Cho sync và retrieval dùng chung model runtime lazy-load. Kiểm thử khởi động không tải model, không tạo kho chưa khởi tạo, từ chối process thứ hai và mở lại được kho sau shutdown.
- [x] 2.2 Giữ một thao tác đang chạy và trả `in_progress` cho lời gọi cần kho khi bận. Tách hủy lời gọi khỏi thao tác đã nhận và chờ thao tác kết thúc trước khi đóng kho. Dùng fixture giữ sync đang chạy để kiểm chứng timeout, thông báo hủy MCP, `tools/list` vẫn hoạt động, thử gọi sync trùng và trạng thái sau khi worker hoàn tất.
- [x] 2.3 Đọc trạng thái và dấu hiệu pending từ cùng snapshot. Kiểm chứng bằng kho test bị dừng giữa ghi point và chốt manifest, sau đó khởi động lại. Xác nhận `recovery_required`, retrieval không trả evidence, retry phục hồi được kho và lần sync sau trên nguồn không đổi có `embedded_chunks=0`.
- [x] 2.4 Dành stdout cho JSON-RPC UTF-8 và lọc chẩn đoán có thể ghi dữ liệu nguồn hoặc credentials. Kiểm thử đường dẫn có khoảng trắng và dấu tiếng Việt, stderr hoặc tệp log, dependency ghi stdout và lỗi vận hành khi log ứng dụng bật `DEBUG`.

## 3. Kiểm chứng trên Codex với fixture

- [x] 3.1 Tạo launcher fixture dùng cùng wiring MCP với Qdrant và dịch vụ thật, Drive và suy luận có dữ liệu xác định. Viết hướng dẫn PowerShell cho cấu hình Codex ở phạm vi project và kiểm chứng cấu hình dùng Python `.venv`, đường dẫn tuyệt đối và kho fixture riêng.
- [x] 3.2 Chạy trên Codex Windows, khám phá và gọi đủ năm tool. Ghi kết quả status, sync đầu, sync no-op, tìm nghiệp vụ và tài liệu, đọc section và đối chiếu URL/vị trí. Xác nhận ít nhất một lỗi trả mã có thể xử lý và các lời gọi đọc không sửa index.
- [x] 3.3 Đo thời gian khởi động và thời gian sync trên fixture. Dùng `tool_timeout_sec` ngắn có chủ đích và một lượt hủy riêng để kiểm tra hành vi Codex quan sát được. Ghi lại lỗi hoặc trạng thái, kiểm tra lại bằng `get_sync_status`, rồi thử sync lại và đối chiếu kết quả với kiểm thử stdio.
- [x] 3.4 Dùng fixture hoặc nguồn test riêng để kiểm chứng qua MCP việc sửa nội dung, đổi metadata, di chuyển, xóa và thu hồi quyền. Đối chiếu số đếm sync và xác nhận tài liệu đã mất quyền không xuất hiện trong tìm kiếm hoặc khi đọc section, kể cả trước lần sync tiếp theo.

## 4. Pilot Drive cục bộ và hồi quy Windows

- [x] 4.1 Chạy launcher MCP với OAuth Desktop và kho pilot cục bộ riêng. Đối chiếu danh mục đã chốt với báo cáo sync đầu và số point theo `ISD`, `FSD`, `URD`. Ghi thời gian, số tệp, số đoạn và lỗi theo mã vào trạng thái dự án. Chạy sync lần hai trên cùng cấu hình và xác nhận `up_to_date` với `embedded_chunks=0`.
- [x] 4.2 Đối chiếu tại máy mẫu dẫn chiếu của cả ba nhánh với tài liệu nguồn. Kiểm chứng đọc section và tra cứu trên tài liệu được Drive xác minh quyền mà không khai báo mapping. Ghi phạm vi và kết quả kiểm chứng, áp dụng Q4 trước khi đưa trích đoạn VRB vào Codex. Cập nhật hướng dẫn Windows với cách chạy pilot và diễn giải số đếm, lỗi, trạng thái bận hoặc cần phục hồi.
- [x] 4.3 Chạy bộ Pytest Windows theo lockfile, gồm các ca stdio mới và các fixture tích hợp Word, PDF, OCR tiếng Việt và tokenizer. Chạy `openspec validate mcp-end-to-end-pilot --type change --strict` và ghi lại kết quả, ca bỏ qua hoặc điều kiện còn chờ.

## 5. Gỡ ánh xạ nghiệp vụ

- [x] 5.1 Bỏ ánh xạ khỏi cấu hình, chuẩn hóa và đồng bộ. Mở được kho cũ, đọc tài liệu không có mapping qua MCP và vẫn áp dụng ACL cùng xác minh quyền/phạm vi Drive. Chạy lại bộ Windows sau thay đổi và kiểm chứng no-op trên kho pilot.

## Workflow follow-up

- Chạy OpenSpec Verify sau khi hoàn tất triển khai. Sửa các phát hiện nghiêm trọng và xác minh lại trước khi lưu trữ.
- Nếu đồng bộ delta vào spec chính, đối chiếu nội dung đã đồng bộ và chạy kiểm tra strict cho spec chính trước khi lưu trữ change. Kiểm tra kết quả lưu trữ và trạng thái dự án.
