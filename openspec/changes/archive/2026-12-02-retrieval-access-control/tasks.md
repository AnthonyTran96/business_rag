# Tasks

## 1. Quyền và phạm vi tại biên dịch vụ

- [x] 1.1 Bổ sung quyền đọc và sync trong `AccessConfig` cho `single-user`, mặc định bật để giữ hành vi cấu hình hiện có. Cập nhật `config.example.yaml` và kiểm thử cấu hình cũ, quyền tắt riêng, kiểu dữ liệu sai và fingerprint kho giữ nguyên.
- [x] 1.2 Dùng chung kiểm tra project và quyền tại biên dịch vụ. Áp dụng cho sync, xem trạng thái và các thao tác đọc. Kiểm thử vai trò chỉ đọc, thiếu quyền đọc và sai project bằng fixture xác nhận yêu cầu bị từ chối trước khi chạm kho, model hoặc Drive. Chạy lại kiểm thử caller sync hiện có.

## 2. Xác minh nguồn Drive

- [x] 2.1 Dùng OAuth của process để xác minh root, phân trang các thư mục trực tiếp dưới root và nhận diện các nhánh cấu hình có tên duy nhất. Dò chuỗi parent của từng tệp qua nhánh đã xác nhận. Kiểm thử cây lồng nhau, Shared Drive, nhánh trùng tên, thiếu trang, shortcut, tệp hoặc thư mục cha đã di chuyển hay vào thùng rác.
- [x] 2.2 Phân loại truy cập theo `canDownload`, định dạng nguồn, thông tin phạm vi và lỗi Drive. Kiểm thử quyền tải bị từ chối dù đọc được metadata, thiếu capability, lỗi xác thực và chuỗi parent không rõ. Xác nhận luồng xác minh không tải nội dung, sửa Drive hay ghi manifest.
- [x] 2.3 Tái sử dụng kết quả kiểm tra tệp và metadata thư mục trong cùng lời gọi. Truyền ngân sách xác minh còn lại xuống transport, kể cả retry và phân trang. Dùng clock và transport giả lập để kiểm tra hết ngân sách, các tệp chưa kiểm tra được và lần gọi kế tiếp xác minh lại sau khi quyền hoặc phạm vi đổi.

## 3. Truy vấn và đọc evidence

- [x] 3.1 Tạo bộ lọc Qdrant từ project, trạng thái duyệt, phiên bản active đã xác định, ACL snapshot và `module` khi có. Từ chối trường lọc ngoài danh sách. Dùng fixture Qdrant Local để kiểm tra cả hai nhánh hybrid và đường đọc section với bản nháp, bản cũ, metadata chưa rõ, ACL rỗng đã biết, ACL chưa biết và sai project.
- [x] 3.2 Nối BGE-M3 với hybrid/RRF, dùng lại kiểm tra vector và cho helper chọn các trường payload cần thiết. Kiểm thử query tiếng Việt, mã nghiệp vụ/API, các giới hạn Top K, embedding không hợp lệ và hành vi mặc định của caller hybrid hiện có.
- [x] 3.3 Lấy định danh point và tài liệu trong `IndexStorage.read_evidence()`, xác minh Drive rồi chỉ nạp nội dung cho point đủ quyền. Đối chiếu lại định danh với lần chọn ban đầu. Dùng fixture theo dõi lần đọc payload và đầu vào reranker để kiểm tra tài liệu đã mất quyền, ngoài phạm vi hoặc chưa xác minh không lộ nội dung hay dẫn chiếu.
- [x] 3.4 Rerank các đoạn đủ quyền, kiểm tra điểm hữu hạn và giữ thứ tự RRF khi đồng điểm. Kiểm thử thứ tự kết quả, giới hạn cuối, điểm không hợp lệ và trường hợp toàn bộ candidate bị loại trước rerank.
- [x] 3.5 Đọc section theo cặp `document_id` và `section_id` trong project cố định, sắp chunk theo vị trí nguồn. Kiểm thử section ID trùng giữa nhiều tài liệu, nhiều chunk trong một section, tài liệu nháp/cũ, mất quyền và lỗi xác minh.
- [x] 3.6 Trả evidence kèm URL, các định danh, vị trí, phiên bản và điểm khi phù hợp, cùng trạng thái tra cứu, trạng thái sync và các mốc thời gian. Kiểm thử URL dự phòng, đoạn trùng nội dung giữ dẫn chiếu riêng, kết quả rỗng, Drive xác minh một phần và lần sync lỗi còn snapshot nhất quán. Kiểm tra nội dung chỉ dẫn trong tài liệu được giữ như dữ liệu và log loại nội dung, token và credentials. Cập nhật hướng dẫn Windows về quyền cấu hình và cách đọc trạng thái trả về.

## 4. Kiểm chứng tích hợp trên Windows

- [x] 4.1 Dùng Qdrant Local và manifest sinh từ sync fixture với schema mục 4 để chạy hai luồng tìm kiếm và đọc section. Kiểm tra đường dẫn đọc giữ khóa đến lúc lấy xong evidence, trả trạng thái tương ứng khi bận, có pending hoặc kho bất nhất, và không ghi lại manifest hay point.
- [x] 4.2 Chạy bộ Pytest Windows từ lockfile với các fixture tích hợp đã cấu hình, gồm hồi quy sync, ingest và MCP stdio. Chạy `uv pip check` và `openspec validate retrieval-access-control --type change --strict`. Ghi lệnh, số test qua/bỏ qua, lỗi hoặc giới hạn và bước tiếp theo trong `docs/PROJECT_STATUS.md`.

## Workflow follow-up

- Đối chiếu triển khai và kết quả kiểm thử với hai delta trong OpenSpec Verify. Sửa sai lệch nghiêm trọng và xác minh lại trước khi lưu trữ.
- Hoàn tất và xác minh đồng bộ spec nếu chọn đồng bộ trước archive. Lưu trữ change sau khi hoàn thành kiểm chứng.
