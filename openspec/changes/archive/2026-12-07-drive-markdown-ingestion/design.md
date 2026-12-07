# Design

## Context

Xem `proposal.md` về nhu cầu và mẫu đã đọc. `DriveSource.download()` và `_verify_file()` dùng `BINARY_FORMATS`; `DocumentSync._reconcile()` cũng kiểm tra MIME riêng. Chỉ thêm parser sẽ khiến file bị bỏ qua khi sync hoặc bị loại khỏi retrieval. `Normalizer` hiện đi qua Docling cho Office/PDF; `Chunker` nhận `Block`, nhóm theo section, heading và bảng, giữ `Location` trong evidence. Fingerprint toàn kho dùng `PIPELINE_VERSION`, còn từng tài liệu có fingerprint theo định dạng.

## Goals / Non-Goals

**Goals:** nối Markdown vào contract `DownloadedDocument -> Block -> Chunk` hiện có, đồng nhất nhận diện định dạng và duy trì kho cũ. Kiểm thử bằng fixture tự tạo có cùng loại cấu trúc với mẫu để không đưa nội dung nghiệp vụ vào Git.

**Non-Goals:** mở rộng MCP schema, thêm số trang giả hoặc tọa độ dòng vào payload, đọc thư mục ngoài root, export native Google Docs thành Markdown hoặc thực thi/render nội dung nguồn.

## Decisions

1. **Một hàm resolve định dạng dùng chung.** Đặt tại lớp nguồn, nhận metadata và cấu hình export, trả extension chuẩn hoặc không hỗ trợ. Giữ thứ tự nhận dạng MIME Office/PDF và export cũ; thêm `text/markdown`, `text/x-markdown` thành `.md`. Chỉ fallback theo đuôi `.md`/`.markdown` với `text/plain` và `application/octet-stream`, không phân biệt hoa thường. Download, sync và kiểm tra quyền retrieval cùng gọi hàm này. Không suy từ URL Google Docs, vì mẫu có URL đó nhưng MIME là file Markdown lưu trực tiếp. Chỉ mở rộng dict MIME không giải quyết được fallback theo tên ở cả ba điểm.

2. **Parser Markdown riêng, đầu vào UTF-8 nghiêm ngặt.** Dùng `markdown-it-py` như dependency runtime trực tiếp, bật bảng pipe trên CommonMark, giữ HTML như dữ liệu và không render. Decode `utf-8-sig`, chuẩn hóa CRLF/CR thành LF. Dùng token và source map để lấy block theo thứ tự, giữ source code/fence và liên kết; quản lý stack heading ATX/Setext theo level. Dùng ordinal block xác định làm `Location.block` và `section-<ordinal>` cho heading để phân biệt tên trùng. Bảng phát block theo hàng, chung table ordinal, row đánh số từ 1 gồm header, và header context cho hàng dữ liệu. List/blockquote giữ marker và thứ tự ở block nguồn; code token không tham gia suy heading/bảng. HTML và image syntax được giữ ở dạng nguồn khi có văn bản; không chạy HTML, code hay gọi mạng. Cách này kiểm soát việc giữ code và link tốt hơn chuyển qua Office hoặc render Markdown sang HTML rồi parse lại.

3. **Tận dụng chunker và vị trí hiện có.** `Normalizer` dispatch `.md` trước nhánh Docling Office/PDF. `Block` giữ heading và table context hiện hành; `Chunker` chia cả block dài theo token và giữ character span trong block đã chuẩn hóa. Vị trí dẫn chứng là ordinal block/hàng, không cam kết tọa độ dòng hoặc anchor heading của trình xem Drive. Không thêm field vào `Location`, tránh đổi serialization và hash/UUID của định dạng cũ. Code dài có thể bị chia và không bảo đảm mỗi chunk riêng render được như một fenced block hoàn chỉnh.

4. **Fingerprint tách theo định dạng.** Giữ `PIPELINE_VERSION`, binding toàn kho và nhánh fingerprint cũ nguyên trạng. Riêng `.md` bổ sung version `markdown-it-py`, revision parser Markdown và các tùy chọn ảnh hưởng đầu ra. Không thay phiên bản Docling hay dependency xử lý cũ khi cập nhật lockfile. Nếu resolver dependency buộc thay đổi chúng, phải xử lý lại tương thích trước khi hoàn tất Apply. Không dùng thay đổi global version để buộc toàn kho rebuild.

5. **Lỗi theo tài liệu.** Bytes không hợp lệ trả `invalid_markdown_encoding`; lỗi parser khác trả `parse_failed` với file ID. File tải rỗng tiếp tục theo `empty_download`, còn file chỉ có khoảng trắng đi theo kiểm tra không có chunk của dịch vụ sync. Không ghi nội dung nguồn vào log. Markdown có cú pháp không hoàn chỉnh vẫn được parse theo quy tắc CommonMark, không coi mọi đoạn chưa đóng là lỗi.

### Khắc phục sau Verify

Source map của CommonMark đếm dòng LF. Sau chuẩn hóa CRLF/CR, parser dùng `split("\n")` và ghép bằng LF, không dùng `str.splitlines()` vì hàm đó tách thêm U+2028/U+2029/U+0085 làm sai vị trí nguồn. Các ký tự này được giữ trong nội dung UTF-8.

Source slice Markdown chỉ bỏ LF ở biên, giữ khoảng trắng thụt lề và khoảng trắng cuối dòng. `Chunker.build()` có tùy chọn giữ whitespace, được `Ingestion.prepare()` bật riêng cho `.md`; fragments và character span dùng nội dung này để code nhiều dòng hoặc code dài bị chia vẫn khôi phục đúng từ nguồn. Mặc định của chunker, normalization NFC và fingerprint các định dạng cũ giữ nguyên. Revision parser Markdown tăng từ 1 lên 2 để phát hiện kho đã tạo bằng cách chuẩn hóa cũ.

## Risks / Trade-offs

- MIME không đúng → fallback giới hạn theo tên và MIME trung tính; fixture kiểm tra cả tệp không phải Markdown để không mở rộng tùy tiện.
- Chỉ sửa download khiến retrieval loại file → dùng resolver chung và kiểm thử đến MCP search/open section.
- Bảng có pipe escape hoặc code inline → dùng token parser của thư viện, fixture xác nhận cell/header và thứ tự, không tự split mọi ký tự pipe.
- Phiên bản parser làm đổi chunk → fingerprint `.md` riêng và kiểm thử tính lặp, code dài, bảng dài, heading trùng.
- Mẫu có chỉ dẫn và URL → luôn xem là dữ liệu, không thực hiện các lệnh hoặc truy cập URL trong mẫu.
- Connector đọc được file không chứng minh OAuth runtime đọc được hoặc file thuộc root cấu hình → kiểm tra bằng ứng dụng khi pilot, báo rõ nếu chưa xác minh; không tự sửa YAML/di chuyển nguồn để ép file vào phạm vi.

## Migration Plan

1. Thêm dependency trực tiếp và code/test; kiểm tra lockfile không đổi dependency pipeline cũ, chạy hồi quy và OpenSpec strict.
2. Khởi động lại process RAG sau khi cập nhật môi trường. Với root không đổi, giữ kho cũ và sync bình thường để thêm Markdown; sync lặp phải trả `up_to_date`, `embedded_chunks=0`.
3. Mẫu `knowledge.md` chỉ được pilot qua OAuth ứng dụng khi đã xác minh nằm trong root được cấu hình. Dùng kho kiểm chứng riêng nếu cần lập chỉ mục để không tranh chấp process đang giữ Qdrant; không đổi root hoặc ghi kho vận hành trong đợt lập kế hoạch.
4. Trước khi rollback sau khi đã index Markdown, giữ bản backup cặp Qdrant–manifest; phục hồi cặp trước nâng cấp hoặc dùng bản ứng dụng hiểu Markdown. Không giả định bản cũ đọc được record `.md`.
