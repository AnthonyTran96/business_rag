# Design

## Context

[Proposal](proposal.md) nêu phạm vi mục 3. [Spec nguồn Drive](specs/drive-source/spec.md) và [spec chuẩn hóa](specs/document-normalization/spec.md) xác định hành vi cần kiểm chứng. Runtime Windows đã có cấu hình theo project, Google API client, Docling và snapshot BGE-M3 đã khóa revision. Phép thử thật xác nhận đọc được cây pilot và tải trực tiếp một `.xlsx`. Lần tải theo khoảng byte trả HTTP 416.

## Goals / Non-Goals

**Goals**

- Tách truy cập Drive khỏi chuẩn hóa. Cùng một đầu vào chuẩn hóa dùng được cho fixture cục bộ và tệp tải từ Drive.
- Bàn giao kết quả có kiểu rõ ràng cho mục 4, gồm mức độ đầy đủ của lần quét, trạng thái xác minh tệp, metadata nguồn và các đoạn có định vị.

**Non-Goals**

- Manifest, ghi Qdrant và phục hồi đồng bộ thuộc mục 4. Tích hợp retrieval và tool MCP nghiệp vụ thuộc mục 5–6.

## Decisions

### 1. Cấp quyền qua lệnh chạy cục bộ

- Mở rộng `SourceConfig` với tùy chọn nhánh được phép, đường dẫn token, Shared Drive và giới hạn tải. Cấu hình pilot dùng ba nhánh `ISD`, `FSD`, `URD`. Giữ cấu hình bootstrap hiện có hợp lệ bằng các trường tùy chọn. Khi adapter được gọi, yêu cầu phạm vi nguồn đã cấu hình rõ. Giải đường dẫn tương đối từ tệp cấu hình như runtime hiện có. Mặc định đặt token cạnh credential và dùng vị trí đã được Git bỏ qua trong cấu hình mẫu.
- Dùng `InstalledAppFlow` với loopback và PKCE trong lệnh đăng nhập do người vận hành gọi. Adapter dùng token cục bộ và làm mới khi cần. Ghi token bằng tệp tạm cùng thư mục và thay thế nguyên tử. Khóa thao tác đọc, làm mới và ghi token nếu hai lệnh dùng cùng đường dẫn. Lỗi cấp quyền trả mã lỗi đã lọc và chỉ dẫn đăng nhập lại. Cách này giữ việc mở trình duyệt trong lệnh tương tác và giúp lệnh chạy thử hoặc MCP xử lý lỗi cấp quyền có thời hạn.

### 2. Xác minh cây theo ID và phân tách kết quả quét

- Đọc metadata root trước. Tìm từng nhánh trực tiếp theo tên chính xác trong cấu hình, sau đó duyệt theo ID. Nhánh thiếu hoặc trùng tên làm lần quét không đầy đủ. Dùng hàng đợi, tập thư mục đã duyệt và tập file ID đã thấy. Mỗi lượt liệt kê lấy đến hết `nextPageToken`, kể cả trang rỗng còn token. Token lặp, `incompleteSearch` hoặc lỗi chưa phục hồi được ghi nhận trong kết quả quét không đầy đủ cùng các ID đã thấy. Với Shared Drive, lấy `driveId` từ root và giới hạn truy vấn vào drive đó.
- Trả metadata theo file ID, gồm loại tệp, parent, `version`, `modifiedTime`, URL, checksum, quyền hoặc capability mà API thực sự trả. Biểu diễn trường không có bằng trạng thái chưa biết. Dùng ID và parent để xác minh phạm vi trước khi tải. Với tệp cũ vắng mặt sau lần quét đầy đủ, kiểm tra metadata hiện tại và đường parent đến root. Chỉ xác nhận ngoài phạm vi nếu thấy tệp đã vào thùng rác hoặc truy được chuỗi parent nằm ngoài cây đã cấu hình. Lỗi 403/404 hoặc chuỗi parent chưa kiểm tra hết để trạng thái bất định. Cơ chế này cho phép mục 4 giữ bản đã commit khi API chưa đủ bằng chứng. [Drive API `files.list`](https://developers.google.com/workspace/drive/api/reference/rest/v3/files/list) · [Shared Drive](https://developers.google.com/workspace/drive/api/guides/enable-shareddrives)

### 3. Tải trực tiếp có giới hạn và phân loại lỗi

- Dùng Google API client cho metadata. Dùng HTTP stream có OAuth cho `files.get?alt=media` và `files.export`, giữ cùng credential. Đọc tuần tự phản hồi trực tiếp để thực thi giới hạn byte mà không cần gửi yêu cầu `Range`. Kiểm tra quyền tải và kích thước trước nếu có metadata, kiểm tra số byte thực đọc kể cả khi thiếu `Content-Length`, sau đó kiểm tra size và checksum nguồn khi có. Khai báo trực tiếp các thư viện dùng ở lớp HTTP nếu hiện chỉ có qua dependency bắc cầu.
- Dùng timeout cấu hình cho kết nối và đọc, thêm hạn chót cho toàn thao tác gồm retry. Retry có backoff đối với lỗi mạng tạm thời, 429, 5xx và 403 có lý do rate limit. Mỗi lần thử dùng stream mới. Giữ lỗi quyền, giới hạn, định dạng và toàn vẹn thành các trạng thái riêng. Ánh xạ Google Workspace MIME nguồn sang MIME đích bằng cấu hình. Phạm vi định dạng tải trực tiếp gồm các tệp Office đã duyệt và `application/pdf`. Lỗi tải một tệp được trả theo file ID và trạng thái, tách khỏi tính đầy đủ của danh mục quét. [Tải và export bằng Drive API](https://developers.google.com/workspace/drive/api/guides/manage-downloads)

### 4. Chuẩn hóa tài liệu với vị trí gốc

- Dùng một luồng nhận nội dung và metadata nguồn, trả các khối có thứ tự cùng vị trí. Với `.docx`, duyệt cây Docling theo thứ tự đọc và giữ ngăn xếp heading. Vị trí dùng số thứ tự khối trong mục cùng chỉ số bảng và hàng nếu có. Bổ sung số trang khi parser cung cấp dữ liệu kiểm tra được. Định vị theo thứ tự tài liệu giữ được liên kết với bảng nhiều trang khi phân trang thay đổi theo trình xem.
- Với `.xlsx`, lấy tên sheet theo nhóm của tài liệu Docling. Đổi vị trí bảng từ tọa độ ô của Docling sang vùng A1 rồi cộng offset của từng ô để lấy hàng, cột và span tuyệt đối. Xác minh bằng fixture có bảng bắt đầu ngoài A1, nhiều sheet và header gộp. Áp dụng loại trừ trước khi tạo nội dung, kể cả header gộp giao vùng bị loại trừ. Khi tọa độ đầu ra thiếu hoặc không khớp, trả lỗi chuẩn hóa có định danh nguồn. Dùng mô hình có cấu trúc giúp giữ quan hệ hàng, cột và heading trong toàn bộ luồng.
- Với `.doc`, kiểm chứng Microsoft Word đã có trên Windows bằng fixture. Chạy chuyển đổi trong worker riêng của phiên desktop, mở bản tạm ở chế độ chỉ đọc, tắt macro khi mở bằng automation và chặn cập nhật liên kết. Lưu `.docx` trong thư mục tạm của phép chuyển đổi rồi đưa vào cùng luồng Word. Giữ file ID, URL và revision của `.doc` gốc. Đặt timeout, dọn file tạm và chỉ dừng process Word nếu xác minh nó thuộc worker. Nếu Word không sẵn sàng, conversion bị chặn hoặc vị trí nguồn không kiểm chứng được, trả lỗi rõ ràng cho tài liệu. Kết quả fixture quyết định có bật phương án Word cho pilot. [Word AutomationSecurity](https://learn.microsoft.com/office/vba/api/word.application.automationsecurity)

- Với `.pdf`, dùng pipeline PDF của Docling trên CPU để lấy văn bản, thứ tự đọc, bảng và provenance gốc. Giữ số trang theo thứ tự tệp, bắt đầu từ 1. Khi đoạn gồm dữ liệu từ nhiều trang, lưu danh sách trang thực tế. Kiểm chứng PDF nhiều trang, bảng và tài liệu khóa mật khẩu. Chuẩn bị tài nguyên mô hình PDF trong cache cục bộ theo phiên bản được ghi nhận.
- Cho phép cấu hình OCR cục bộ, ban đầu thử Docling với Tesseract CLI và dữ liệu `vie`. Dùng lớp văn bản khả dụng và áp dụng OCR với trang cần nhận dạng, kiểm tra bằng fixture PDF scan và PDF hỗn hợp. Giới hạn số trang và thời gian parse. Khi OCR bị tắt hoặc thiếu công cụ, báo trang cần OCR và trạng thái xử lý chưa đầy đủ. [Docling OCR](https://docling-project.github.io/docling/concepts/OCR/) · [Dữ liệu ngôn ngữ Tesseract](https://tesseract-ocr.github.io/tessdoc/Data-Files.html)

### 5. Chia đoạn và tạo hợp đồng đầu ra cho đồng bộ

- Chia theo mục hoặc vùng bảng. Gộp các khối liền nhau trong cùng mục khi phù hợp, tách bảng theo dải hàng và nhắc lại header. Dùng tokenizer của snapshot BGE-M3 đã khóa, tải riêng tokenizer nếu cache chưa có và đếm cả ngữ cảnh lặp. Tiêm bộ đếm giả trong unit test. Dải 300–800 token là mục tiêu ban đầu. Đoạn ngắn hợp lệ khi cấu trúc yêu cầu. Tách khối quá dài theo biên văn bản hoặc nhóm ô và giữ vị trí con.
- Tra mapping Q3 theo ID tài liệu hoặc mục rồi dùng metadata, tên và heading theo quy tắc đã cấu hình. Chỉ suy ra trạng thái duyệt hoặc phiên bản hiệu lực khi có dữ liệu rõ ràng. Lưu `unknown` khi thiếu căn cứ hoặc quy tắc xung đột. Ghi Drive version riêng như revision kỹ thuật.
- Dùng SHA-256 với UTF-8 chuẩn hóa và tuần tự hóa xác định cho nội dung dùng để embedding và metadata. Tách phần đưa vào embedding khỏi trường phục vụ lọc hoặc đối chiếu. Fingerprint metadata bao gồm các trường nghiệp vụ, tên, parent, URL, quyền và revision thuộc hợp đồng bàn giao. Dùng UUIDv5 từ project ID, Drive file ID và khóa vị trí đoạn gồm locator cấu trúc và thứ tự phần tách. Nhờ vậy đoạn trùng chữ ở hai vị trí có ID riêng và cập nhật metadata giữ được ID. Fingerprint pipeline bao gồm phiên bản parser, converter khi dùng, quy tắc chuẩn hóa, tham số chia đoạn và revision tokenizer.
- Trả dữ liệu nguồn, khối chuẩn hóa, các đoạn và lỗi có mã qua đối tượng trong process để mục 4 gọi lại. Với PDF, giữ tập trang theo thứ tự và tọa độ nếu Docling cung cấp. Gắn lựa chọn pipeline PDF, phiên bản tài nguyên mô hình và cấu hình OCR vào fingerprint pipeline khi dùng. Lệnh kiểm chứng pilot chỉ in số đếm, định dạng và trạng thái. Nội dung tài liệu đi qua parser cục bộ.

## Risks / Trade-offs

- Cây Drive có thể đổi trong lúc quét → Xác minh lại parent và phiên bản trước khi tải hoặc phân loại tệp vắng mặt. Khi thiếu checksum nguồn, đối chiếu metadata sau khi tải để phát hiện thay đổi revision trong lúc đọc. Kết quả bất định được chuyển cho luồng đồng bộ xử lý.
- Excel có header gộp, sheet ẩn hoặc ô bắt đầu ở vị trí lệch → Kiểm chứng tên sheet và vùng A1 trên fixture. Giữ trạng thái lỗi khi tọa độ không xác minh được.
- Word có thể hiện hộp thoại hoặc bị chính sách Office chặn → Kiểm chứng bằng fixture trước, giới hạn thời gian và báo lỗi chuyển đổi để người vận hành xử lý.
- OCR scan có thể nhận sai dấu tiếng Việt hoặc mã nghiệp vụ và tiêu tốn thời gian trên CPU → Dùng fixture scan tiếng Việt có kết quả mong đợi. Kiểm tra cấu hình OCR khi bật và giới hạn số trang, thời gian xử lý.
- Chèn hàng hoặc đổi bố cục có thể đổi locator và ID đoạn → Bàn giao đầy đủ ID của phiên bản hiện tại để mục 4 đối chiếu điểm cũ.

## Migration Plan

1. Chạy bộ fixture với cấu hình bootstrap và pilot. Kiểm tra luồng quét, tải, chuyển đổi, tọa độ và ID lặp lại trước khi dùng dữ liệu thật.
2. Dùng lệnh đăng nhập với cấu hình cục bộ và chạy thử adapter trên VRB. Xác minh tải `.docx`, `.doc`, `.xlsx` và PDF nếu có trong phạm vi. Nếu pilot chưa có PDF, dùng tệp PDF giả lập trong thư mục kiểm thử Drive được cấu hình riêng. Đối chiếu kết quả parse tại máy và chỉ lưu thống kê kiểm chứng vào tài liệu dự án.
3. Nếu cần rollback, dùng lại runtime và cấu hình trước change. Luồng mục 3 chưa ghi Qdrant hay manifest.
