# Kiểm chứng nguồn Google Drive trên Windows

## Cấp quyền

Bật Drive API trong Google Cloud project dùng cho OAuth và tạo OAuth client loại Desktop. Tải tệp cấu hình client về máy. Sao chép `config.example.yaml` thành `config.yaml` và điền `project_id` cùng `source.folder_id`. RAG quét các tệp ngay trong thư mục này và toàn bộ thư mục lồng bên dưới. Lưu tệp OAuth client tại `credentials/credentials.json`, hoặc dùng đường dẫn cục bộ đã cấu hình. Thư mục `credentials/` được Git bỏ qua. Nếu đổi đường dẫn token, dùng một vị trí ngoài Git.

Từ PowerShell, chạy lệnh dưới đây và cấp quyền bằng tài khoản có quyền đọc thư mục nguồn.

```powershell
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
$config = (Resolve-Path .\config.yaml).Path
& $python -m business_rag.drive_auth --config $config
```

Lệnh lưu token chỉ đọc cạnh credential theo mặc định. Khi ứng dụng báo token thiếu, hết hạn mà không làm mới được hoặc bị thu hồi, chạy lại cùng lệnh để cấp quyền.

## Đầu vào Markdown

Ngoài Word, Excel và PDF, ứng dụng nhận file lưu trực tiếp trên Drive có MIME `text/markdown` hoặc `text/x-markdown`. Với MIME `text/plain` hoặc `application/octet-stream`, tên file cần có đuôi `.md` hoặc `.markdown` (không phân biệt hoa thường). Tệp `.txt` không tự được coi là Markdown. URL trình xem Google Docs không quyết định định dạng; native Google Docs vẫn dùng đường export đã cấu hình.

Markdown được tải nguyên bản, kiểm tra dung lượng/checksum/revision và quyền như file khác. File phải nằm ngay trong root hoặc thư mục lồng dưới `source.folder_id`; chia sẻ một URL riêng không tự đưa file ngoài root vào phạm vi. Không cần bật thêm trường YAML để nhận Markdown.

Nội dung cần mã hóa UTF-8, có thể có BOM và xuống dòng CRLF. Parser giữ heading ATX/Setext, bảng pipe với header/hàng, danh sách, trích dẫn, liên kết và code gồm Mermaid. Dẫn chứng dùng vị trí block/hàng và section, không phải số trang hay tọa độ dòng. Code dài vẫn chia theo ngân sách token nên một đoạn riêng có thể không chứa đầy đủ fence. Liên kết và ảnh không được tải tiếp; HTML/code/Mermaid chỉ là dữ liệu nguồn, không thực thi hay render.

Lỗi `invalid_markdown_encoding` yêu cầu lưu lại file theo UTF-8; `empty_download` là tệp tải rỗng, còn `empty_document` là nội dung không tạo được đoạn (ví dụ chỉ có khoảng trắng). Lỗi gắn với file, không ghi nội dung vào log. Bổ sung Markdown giữ fingerprint của các định dạng cũ: khi cấu hình và dependency cũ không đổi, có thể giữ kho và sync để thêm file mới, rồi sync lặp xác nhận `up_to_date` và `embedded_chunks=0`. Khởi động lại server để nạp mã mới. Nếu rollback sau khi đã index Markdown, phục hồi cặp Qdrant–manifest đã sao lưu trước nâng cấp hoặc dùng phiên bản ứng dụng hiểu Markdown.

Parser Markdown giữ các ký tự phân cách Unicode trong nội dung và giữ whitespace của code qua bước chia đoạn. Bản sửa Verify dùng revision parser Markdown 2. Nếu đã lập chỉ mục Markdown bằng bản thử nghiệm revision 1, runtime sẽ phát hiện fingerprint Markdown không tương thích: dựng lại kho theo quy trình rebuild trong hướng dẫn Windows, giữ cặp Qdrant–manifest cũ để phục hồi. Kho chỉ có Word/Excel/PDF không cần rebuild vì bản sửa này.

## Chuyển đổi Word và chuẩn bị PDF

Bật `normalization.word_conversion` sau khi kiểm tra Microsoft Word hoạt động trong phiên desktop hiện tại. Worker mở bản sao tạm của tệp `.doc` ở chế độ chỉ đọc, tắt macro và cập nhật liên kết trước khi mở, rồi lưu bản `.docx` tạm để chuẩn hóa. Tắt tùy chọn nếu máy thiếu Word hoặc chuyển đổi bị chính sách Office chặn.

Chuẩn bị mô hình bố cục và bảng cho PDF bằng lệnh sau. Nếu dùng thư mục khác, đặt `normalization.pdf.artifacts_path` trỏ vào thư mục đó.

```powershell
$artifacts = Join-Path $env:LOCALAPPDATA 'business-rag/docling'
& .\.venv\Scripts\docling-tools.exe models download layout tableformer --output-dir $artifacts
```

Với PDF dài, đặt `normalization.pdf.timeout_seconds` theo thời gian xử lý quan sát được trên máy. Lệnh kiểm chứng báo `pdf_parse_timeout` nếu Docling hết thời gian trong khi xử lý.

Để xử lý PDF scan tiếng Việt, cài Tesseract CLI và dữ liệu `vie.traineddata`, điền `normalization.pdf.tesseract_command` và `normalization.pdf.tessdata_path` nếu dùng đường dẫn riêng, rồi bật `normalization.pdf.ocr_enabled`. Dùng `tesseract --list-langs` để kiểm tra có `vie`. Thư mục dữ liệu cần chứa `configs/tsv` để Docling đọc được văn bản cùng vị trí từng từ. Tệp cần OCR sẽ báo lỗi riêng khi tính năng bị tắt hoặc thiếu tài nguyên. [Cấu hình TSV của Tesseract](https://github.com/tesseract-ocr/tesseract/blob/5.5.4/tessdata/configs/tsv)

## Phạm vi và revision

Ứng dụng lập chỉ mục tài liệu trong phạm vi nguồn đã cấu hình và kiểm tra quyền Drive hiện hành khi tra cứu. Dẫn chứng dùng revision kỹ thuật của Drive khi có. Bản nháp hoặc bản cũ trong phạm vi có thể xuất hiện. Khi tài liệu mâu thuẫn, giữ dẫn chứng của từng bản và nêu mâu thuẫn. Có thể xóa trường `normalization.business_mapping` khỏi cấu hình cũ vì runtime hiện bỏ qua trường đó.

## Chạy kiểm chứng

```powershell
& $python -m business_rag.check_drive --config $config
```

Lệnh in JSON tổng hợp số thư mục đã kiểm tra (trường `folders` tính cả root), số tệp quét, tải, chuẩn hóa, số đoạn và mã lỗi theo định dạng. Mã thoát 1 chỉ ra lỗi xác thực, quét, tải hoặc chuẩn hóa. Kết quả chuyển đổi và nội dung tệp được xử lý cục bộ, và lệnh chỉ hiển thị số đếm cùng trạng thái.
