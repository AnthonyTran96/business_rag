# Tasks

Phạm vi kiểm chứng theo [spec Drive](specs/drive-source/spec.md), [spec chuẩn hóa](specs/document-normalization/spec.md) và [thiết kế](design.md).

## 1. Cấu hình và OAuth Desktop

- [x] 1.1 Mở rộng cấu hình nguồn cho nhánh được phép, token cục bộ, Shared Drive, giới hạn tải và mapping export. Cập nhật cấu hình mẫu. Dùng test cấu hình để xác nhận tương thích bootstrap, giải đường dẫn tương đối, từ chối giá trị sai và yêu cầu phạm vi rõ ràng khi gọi adapter.
- [x] 1.2 Thêm lệnh đăng nhập OAuth Desktop chỉ đọc bằng loopback và PKCE, cùng luồng nạp, làm mới và lưu token có khóa và thay thế nguyên tử. Viết hướng dẫn đăng nhập lại. Dùng fixture kiểm tra token thiếu, hết hạn, bị thu hồi, hai lượt dùng chung đường dẫn và nội dung lỗi đã được lọc.

## 2. Kiểm kê Google Drive và tải nội dung

- [x] 2.1 Triển khai lấy metadata root và duyệt nhánh cấu hình theo ID, gồm Shared Drive, cây lồng nhau, phân trang và bỏ shortcut. Dùng fixture xác nhận tập ID và trường metadata đầu ra, gồm trường API không cung cấp, trang rỗng còn token và nhánh bị trùng tên hoặc thiếu.
- [x] 2.2 Trả trạng thái quét đầy đủ hoặc không đầy đủ và xác minh phạm vi tệp theo chuỗi parent. Dùng fixture cho tệp chuyển nhánh, tệp vào thùng rác, lỗi quyền với root hoặc tệp vắng mặt, `incompleteSearch`, token lặp và lỗi giữa các trang. Kiểm tra lần quét thiếu dữ liệu vẫn giữ ID đã thấy và tệp vắng mặt vẫn bất định.
- [x] 2.3 Tải nhị phân trực tiếp, gồm `application/pdf`, và export Google Workspace theo mapping với OAuth, không dùng `Range`. Dùng fixture kiểm tra xác minh quyền và phạm vi, giới hạn byte khi có hoặc thiếu `Content-Length`, checksum, thay đổi revision trong lúc tải, export chưa bật và HTTP 416.
- [x] 2.4 Áp dụng timeout và retry có backoff cho thao tác Drive. Dùng fixture với đồng hồ giả để kiểm tra ngân sách thời gian, retry lỗi mạng, 429, 5xx và 403 do rate limit. Xác nhận lỗi quyền thông thường, vượt giới hạn và sai checksum có mã riêng, và báo cáo theo file ID đã lọc thông tin nhạy cảm.

## 3. Chuẩn hóa và định vị nguồn

- [x] 3.1 Chuẩn hóa `.docx` bằng Docling thành khối văn bản và bảng theo thứ tự đọc. Dùng fixture tiếng Việt có heading lồng, mã nghiệp vụ và bảng nhiều trang để đối chiếu vị trí mục, khối, bảng và hàng.
- [x] 3.2 Chuẩn hóa `.xlsx` theo tên sheet, header và vùng A1 từ vị trí ô của Docling. Dùng fixture có nhiều sheet, bảng lệch A1, ô gộp và cấu hình loại trừ để đối chiếu tọa độ và xác nhận dữ liệu bị loại trừ không vào đầu ra.
- [x] 3.3 Kiểm chứng và tích hợp worker chuyển `.doc` bằng Microsoft Word trên Windows. Dùng fixture để xác nhận tệp nguồn nguyên vẹn, macro và cập nhật liên kết bị tắt khi mở, đầu ra giữ định danh nguồn và vị trí kiểm tra được. Kiểm tra thiếu Word, timeout, lỗi chuyển đổi và dọn tài nguyên. Ghi điều kiện sử dụng công cụ và kết quả quyết định bật cho pilot.
- [x] 3.4 Hoàn thiện giao diện chuẩn hóa dùng chung cho fixture cục bộ và dữ liệu Drive. Dùng mẫu tệp hỏng, định dạng chưa hỗ trợ và vị trí nguồn thiếu để xác nhận mã lỗi riêng theo tài liệu và log đã lọc.
- [x] 3.5 Tích hợp parser PDF của Docling trên CPU, cấu hình cache tài nguyên mô hình, giới hạn trang và thời gian. Dùng fixture nhiều trang tiếng Việt có mã nghiệp vụ và bảng để đối chiếu thứ tự đọc, số trang và vị trí bảng. Kiểm tra lỗi PDF cần mật khẩu. Ghi cách chuẩn bị tài nguyên PDF trên Windows.
- [x] 3.6 Tích hợp OCR PDF cục bộ theo cấu hình và kiểm tra phương án Tesseract CLI với dữ liệu `vie` trên Windows. Dùng fixture scan tiếng Việt và PDF hỗn hợp để kiểm chứng kết quả và số trang, cùng fixture lỗi khi OCR bị tắt, thiếu ngôn ngữ hoặc xử lý thất bại. Ghi cách bật OCR và xác minh tài nguyên.

## 4. Chia đoạn và hợp đồng đầu ra cho mục 4

- [x] 4.1 Áp dụng mapping Q3 cho module, rule ID, trạng thái duyệt và phiên bản nghiệp vụ. Dùng fixture kiểm tra mapping theo tài liệu hoặc mục, dữ liệu mâu thuẫn, `unknown` khi thiếu căn cứ và Drive version được giữ riêng. Ghi quy tắc mapping trong cấu hình mẫu hoặc hướng dẫn nguồn.
- [x] 4.2 Chia đoạn theo mục và vùng bảng với tokenizer BGE-M3 đã khóa revision và mục tiêu 300–800 token. Dùng bộ đếm giả để kiểm tra đoạn ngắn, khối dài, lặp header, vị trí con và tập trang thực tế của đoạn PDF. Chạy một fixture với tokenizer thật để xác nhận đường tích hợp trên Windows.
- [x] 4.3 Xuất metadata nguồn, khối chuẩn hóa và đoạn có SHA-256 nội dung, fingerprint metadata, UUIDv5 và fingerprint pipeline. Dùng test chạy lặp, trùng nội dung khác vị trí, đổi metadata riêng và đổi cấu hình pipeline để xác nhận điều kiện ổn định và thay đổi.

## 5. Kiểm chứng đầu cuối

- [x] 5.1 Thêm lệnh kiểm chứng nguồn chạy từ cấu hình cục bộ và ghi hướng dẫn PowerShell. Chạy đầu cuối với fixture để xác nhận lệnh báo số đếm và trạng thái theo định dạng, trả mã thoát khi lỗi và tránh ghi nội dung, credentials hay token ra console.
- [x] 5.2 Chạy lại bộ test Windows trong môi trường từ lockfile. Xác nhận fixture cho `.doc`, `.docx`, `.xlsx` và PDF có vị trí nguồn đối chiếu được và các test nền tảng pass.
- [x] 5.3 Dùng lệnh đăng nhập và kiểm chứng với tài khoản pilot để xác nhận root, ba nhánh và tải từng định dạng `.docx`, `.doc`, `.xlsx`. Kiểm thử PDF trên Drive bằng tệp trong phạm vi pilot hoặc một PDF giả lập trong thư mục kiểm thử đã cấu hình riêng. Kiểm chứng parse và định vị tại máy. Ghi số tệp, trạng thái từng định dạng, lỗi nếu có và quyết định xử lý trong `docs/PROJECT_STATUS.md`.

## Workflow follow-up

- Sau khi hoàn tất checklist, dùng `openspec-verify-change` đối chiếu triển khai với proposal, specs và design. Xử lý các phát hiện nghiêm trọng rồi kiểm chứng lại.
- Nếu chọn đồng bộ delta, hoàn tất và xác minh spec chính trước khi dùng `openspec-archive-change`. Kiểm tra trạng thái sau khi lưu trữ.
