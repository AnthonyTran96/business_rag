# Proposal

## Why

Nền tảng Windows đã sẵn sàng và phép thử OAuth Desktop đã đọc được thư mục VRB, liệt kê bốn tệp và tải một mẫu `.xlsx`. Mục 3 cần đưa luồng Drive vào ứng dụng và chuyển tài liệu thành các đoạn có định vị nguồn để mục 4 có thể phát hiện thay đổi và đồng bộ nhất quán.

## What Changes

- Kết nối Drive qua OAuth Desktop với `drive.readonly`. Giữ credential và token cục bộ, loại nội dung tài liệu và thông tin xác thực khỏi log. Áp dụng tùy chọn Shared Drive khi nguồn yêu cầu.
- Quét đệ quy phạm vi `ISD`, `FSD`, `URD`, bỏ shortcut và đọc hết trang. Thu thập file ID, Drive version, thời gian sửa, tên, parent, MIME, URL, quyền, khả năng tải và checksum nếu có. Kiểm tra root và vị trí trong cây khi cần xác minh phạm vi. Giữ trạng thái bất định khi lần quét thiếu trang hoặc quyền truy cập chưa rõ.
- Tải tệp nhị phân và export loại Google Workspace được bật, có timeout, giới hạn dung lượng và retry có backoff cho lỗi tạm thời. Phân biệt nguồn ngoài phạm vi đã xác minh với lỗi quyền, lỗi tải và định dạng chưa hỗ trợ. Đối chiếu tải trực tiếp với lỗi HTTP 416 ghi nhận khi thử tải theo từng phần.
- Chuẩn hóa `.docx` và `.xlsx` bằng Docling. Kiểm chứng đường chuyển đổi `.doc` sang `.docx` trên Windows, giữ nguyên tệp nguồn và báo nguyên nhân rõ ràng khi chuyển đổi thất bại. Giữ heading, mục, thứ tự đọc và bảng của Word, tên sheet, header và vùng ô của Excel. Kiểm thử trên mẫu tiếng Việt có mã nghiệp vụ, ô gộp và bảng nhiều trang.
- Tải `.pdf` trực tiếp qua Drive và chuẩn hóa bằng Docling. Giữ số trang và thứ tự đọc cho văn bản và bảng. Hỗ trợ PDF scan bằng OCR tiếng Việt cục bộ khi được cấu hình. Báo rõ lỗi khi trang cần OCR nhưng OCR chưa khả dụng.
- Chia đoạn theo cấu trúc, thử khoảng 300–800 token. Giữ heading path, section/rule ID và định vị nguồn. Áp dụng mapping Q3, giữ `unknown` khi chưa xác định được trạng thái hoặc phiên bản. Tạo hash nội dung, fingerprint metadata, UUID point xác định và fingerprint pipeline. Phân biệt các đoạn trùng nội dung trong cùng tài liệu.
- Kiểm chứng bằng fixture cho cây lồng nhau, phân trang, lỗi tải, truy cập không đầy đủ và định vị nguồn theo từng định dạng. Dùng tài khoản pilot xác minh tải `.docx`, `.doc` và `.xlsx` qua adapter. Dùng PDF mẫu trên Drive để kiểm tra tải và chuẩn hóa nếu corpus pilot chưa có PDF. Ghi kết quả bằng số đếm và trạng thái xử lý.

## Capabilities

### New Capabilities

- `drive-source`: Xác thực chỉ đọc, kiểm tra phạm vi, quét, tải và báo trạng thái nguồn Google Drive.
- `document-normalization`: Chuyển đổi, parse và chia đoạn tài liệu với định vị nguồn, metadata nghiệp vụ và định danh ổn định.

### Modified Capabilities

## Impact

- Bổ sung adapter Drive, parser, chunker và cấu hình nguồn cho `business_rag`. Dùng Google API client, thư viện OAuth và Docling đã khóa phiên bản. Kiểm chứng công cụ chuyển đổi `.doc` với fixture trên máy pilot trước khi chốt phương án.
- Đầu ra của change là metadata nguồn, tài liệu chuẩn hóa và đoạn có định danh để mục 4 sử dụng. Lưu manifest, ghi index, retrieval và MCP tool nghiệp vụ thuộc các mục sau của kế hoạch.
