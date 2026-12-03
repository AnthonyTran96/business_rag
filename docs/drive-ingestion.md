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
