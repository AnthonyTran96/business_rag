# Tasks

## 1. Nhận diện nguồn Markdown

- [x] 1.1 Thêm resolver định dạng dùng chung cho download, sync và xác minh quyền retrieval; kiểm thử MIME Markdown, fallback `.md`/`.markdown` hoa thường, MIME không hỗ trợ, export cũ và đường tải trực tiếp với checksum/giới hạn/revision/phạm vi trong `tests/test_drive_source.py`.
- [x] 1.2 Cập nhật `docs/drive-ingestion.md` về MIME/đuôi hỗ trợ, tải nguyên bản và yêu cầu file thuộc root; đối chiếu hướng dẫn với resolver và fixture loại trừ `.txt`/Google Workspace không bật export.

## 2. Chuẩn hóa và chia đoạn

- [x] 2.1 Khai báo trực tiếp `markdown-it-py`, cập nhật lockfile và thêm parser UTF-8/BOM cùng dispatch `.md`; kiểm thử normalization với fixture tự tạo tiếng Việt, ATX/Setext, heading trùng, bảng có pipe escape/code inline, danh sách lồng, quote, link/ảnh/HTML, fenced/indented code và Mermaid, không phát sinh network hay thực thi nội dung.
- [x] 2.2 Xử lý encoding lỗi bằng mã riêng và kiểm tra file chỉ có khoảng trắng; xác minh lỗi có file ID và không lộ nội dung trong test normalization/sync, cập nhật hướng dẫn Drive về giới hạn UTF-8 và lỗi có thể xử lý.
- [x] 2.3 Bổ sung fingerprint Markdown theo parser/version/rules và giữ nguyên binding cùng fingerprint cũ; kiểm thử ingestion về BOM/CRLF, hash/UUID lặp, vị trí khác nhau, chunk code/bảng dài trong ngân sách token và thay parser làm đổi fingerprint `.md`. Kiểm tra lockfile không đổi dependency xử lý cũ và ghi rõ vị trí dẫn chứng block/hàng trong hướng dẫn.

## 3. Kiểm chứng tích hợp

- [x] 3.1 Thêm test sync/retrieval/MCP với parser Markdown thật và model/Drive fixture: initial sync, no-op `up_to_date` với 0 embedding, sửa/rút ngắn nội dung, metadata-only, search và open section có URL/revision/heading/vị trí; xác minh thu hồi quyền và chuyển ngoài root không trả nội dung, kho định dạng cũ vẫn mở và no-op sau nâng cấp.
- [x] 3.2 Kiểm tra mẫu thật bằng OAuth ứng dụng: xác minh quyền và chuỗi cha về root trước khi tải; nếu đủ điều kiện, chuẩn hóa/chunk trong bộ nhớ hoặc kho thử riêng và đối chiếu heading/bảng/code với mẫu. Ghi thống kê cùng kết quả thực tế vào `docs/PROJECT_STATUS.md`; nếu không đủ quyền hoặc ngoài root, ghi giới hạn kiểm chứng, không đổi root hay báo đã pilot thành công.
- [x] 3.3 Chạy Pytest hồi quy trên Windows bằng `.venv/Scripts/python.exe -m pytest -q -p no:faulthandler`, `uv lock --check --offline`, `uv pip check`, OpenSpec strict cho change và specs chính; đối chiếu đủ 5 yêu cầu/13 kịch bản, ghi test đã chạy, test bỏ qua và bước vận hành tiếp theo trong trạng thái dự án.

## 4. Khắc phục phát hiện Verify

- [x] 4.1 Sửa ánh xạ dòng Markdown theo LF, kiểm thử U+2028/U+2029/U+0085 trong nội dung và trước heading/bảng/code để không mất văn bản hay lệch vị trí; xác minh test hồi quy mới thất bại trước sửa và qua sau sửa.
- [x] 4.2 Giữ indentation của Markdown qua parser và chunker, kiểm thử indented/fenced code nhiều dòng và code dài bị chia; chỉ đổi xử lý Markdown, tăng revision parser Markdown và xác nhận fingerprint Word/Excel/PDF giữ nguyên. Cập nhật design/hướng dẫn tương ứng.
- [x] 4.3 Chạy lại hồi quy, OpenSpec strict và dependency checks, Verify lại 5 yêu cầu/13 kịch bản cùng hai phát hiện, ghi kết quả và giới hạn kiểm chứng vào trạng thái dự án.

## Workflow follow-up

- Sau khi Apply và các kiểm chứng hoàn tất, đồng bộ hai delta vào spec chính, xác minh strict và thực hiện archive theo skill của dự án.
