# Design

## Context

`storage.py` đã quản lý một Qdrant Local client theo vòng đời process, có khóa sở hữu đường dẫn và kiểm tra hai named vectors khi mở collection. `DriveSource` cung cấp kết quả quét theo scope và phân loại tệp vắng mặt. `Ingestion.prepare` trả tài liệu và chunk có định danh ổn định, hash và vị trí nguồn. `ModelRuntime` đã tải lười BGE-M3 và tái sử dụng model trong process. Xem [proposal](proposal.md) và hai spec [index-storage](specs/index-storage/spec.md), [document-sync](specs/document-sync/spec.md).

## Goals / Non-Goals

- Cung cấp dịch vụ Python dùng lại Qdrant client của process. Dịch vụ nhận cấu hình scope cố định và cho phép kiểm thử với nguồn, embedding và đồng hồ giả lập. Giữ đường khởi tạo `business_rag.init_storage` cho người vận hành.
- Cung cấp giao diện đọc trạng thái và giữ khóa evidence để mục 5 dùng. Việc áp filter, kiểm tra quyền Drive trước khi trả evidence và khai báo tool MCP thuộc các mục 5–6.

## Decisions

### 1. Liên kết manifest và collection khi khởi tạo có chủ đích

Triển khai `SyncStateRepository` và `JsonSyncStateRepository` theo đường dẫn `sync_state_path` đã giải từ cấu hình. Manifest chứa schema version, định danh kho ngẫu nhiên, định danh dự án và nguồn, tên collection, fingerprint tương thích, trạng thái và thời điểm, bản ghi đã chốt theo file ID và `pending_operations`. Dùng schema kiểm tra dữ liệu lồng nhau, định danh và quan hệ giữa các trường. Ghi tệp tạm cùng thư mục, `flush`, `fsync` và `os.replace`. Đồng bộ thư mục cha trên hệ điều hành hỗ trợ.

Lưu định danh kho và thông tin tương thích trong metadata của collection qua API Qdrant. Phiên bản cài đặt hiện có cho phép đặt metadata và lưu lại qua lần mở kho. Metadata cấp collection giữ liên kết kể cả khi index có 0 point. Collection riêng của dự án chỉ chứa point tài liệu, nhờ đó số đếm và truy vấn không cần loại point đánh dấu.

Luồng khởi tạo đầy đủ dùng cùng khóa scope, rồi mở hoặc tạo collection theo luồng khởi tạo hiện có. Cho phép gắn một collection cũ khi thao tác khởi tạo được gọi rõ ràng, collection đúng schema, thực sự rỗng, chưa mang liên kết và chưa có manifest. Ghi manifest với cờ `initializing`, đặt metadata collection, đọc lại để kiểm tra rồi chuyển manifest sang trạng thái sẵn sàng. Chỉ lệnh khởi tạo được tiếp tục trạng thái `initializing`, với collection rỗng và metadata trống hoặc khớp đúng định danh đang khởi tạo. Scope đã liên kết chỉ được mở khi cả hai bên khớp, kể cả khi chạy lại lệnh khởi tạo. Lỗi mất một bên, sai định danh hoặc sai fingerprint ở trạng thái đã liên kết yêu cầu phục hồi hoặc dựng lại có chủ đích.

Fingerprint cấp kho được tính từ scope nguồn đã chuẩn hóa, phiên bản schema/pipeline, model embedding và revision, tokenizer, cấu hình ảnh hưởng nội dung hoặc chia đoạn và chế độ chuyển đổi/export. Tách fingerprint cấu hình mapping nghiệp vụ dùng cho đối chiếu metadata. Giữ fingerprint xử lý theo định dạng mà ingestion đã trả, gồm revision tài nguyên PDF/OCR hoặc Word khi áp dụng. Khi kiểm tra tính tương thích, kiểm tra fingerprint theo các định dạng đã có bản ghi. Cache phép kiểm tra trong một lần gọi để tránh mở model hoặc đọc tài nguyên lặp theo tệp. Cấu hình đường dẫn cache, batch size, thời gian chờ và reranker không làm đổi định danh vector.

### 2. Dùng một khóa cho mọi thao tác trên phạm vi

Dùng `FileLock` cạnh manifest cho lần sync, khởi tạo liên kết và toàn bộ đoạn đọc evidence. Phân biệt khóa sở hữu Qdrant theo process, được giữ bởi lớp lưu trữ hiện có, với khóa theo scope cho các lời gọi trong process. Đường chạy thông thường nhận client đang mở và giữ khóa scope khi truy cập state hoặc point. Lệnh khởi tạo chỉ thử mở Qdrant trong thời gian hữu hạn khi đang giữ khóa scope. Giữ nguyên lỗi kho bận nếu một process khác đang sở hữu đường dẫn. Khi khóa scope hết ngân sách theo cấu hình timeout hiện có, trả bận ngay. Lời gọi đọc evidence chỉ được tiếp tục khi manifest và collection hợp lệ, đồng thời mọi pending đã được xử lý.

Đọc và đối chiếu tập point ID của collection bằng scroll phân trang với payload kỹ thuật cần thiết, bỏ vectors và nội dung khi chỉ kiểm tra tồn tại và phiên ghi. Tập đã chốt ngoài các tệp pending phải khớp manifest theo project, document và phiên ghi. Đối chiếu này phát hiện mất point, point mồ côi hoặc point sai scope kể cả khi metadata cấp collection vẫn khớp. Tính chi phí kiểm tra theo số point của MVP.

### 3. Phân loại thay đổi trước khi gọi model

Lưu revision kỹ thuật, modified time, checksum nếu có, fingerprint metadata nguồn, fingerprint mapping và trạng thái đã chốt theo tệp. Khi các tín hiệu đáng tin cậy đều khớp, dùng đường no-op. Khi chúng thiếu hoặc thay đổi, dùng `DriveSource.download` để kiểm tra lại quyền, phạm vi và revision, rồi dùng `Ingestion.prepare` để so sánh tập `(point_id, content_hash)` và payload dự kiến. So sánh fingerprint payload dựa trên dữ liệu nghiệp vụ và định vị thực tế, tách các trường do lần ghi sinh ra. Cách này cũng áp dụng khi mapping thay đổi và ảnh hưởng ranh giới đoạn. Chỉ cập nhật payload nếu tập point và nội dung embedding giữ nguyên, kể cả khi phải chuẩn hóa lại để xác minh. Nếu thay đổi nội dung hoặc tập point thì embed theo batch cho riêng tệp đó, kiểm tra kích thước dense, dữ liệu sparse, tính hữu hạn và số kết quả trước khi ghi.

Ánh xạ `Chunk` và `DriveFile` sang payload thống nhất theo v6. Giữ `version` nghiệp vụ và `source_version` kỹ thuật riêng, giữ `unknown` khi thiếu căn cứ, và ghi cờ `active` theo trạng thái phiên bản. Giữ định vị Word, sheet/range hoặc tập trang PDF, content hash, revision embedding, `updated_at` và snapshot ACL tối thiểu từ dữ liệu Drive quan sát được. Ghi dấu khi ACL không có dữ liệu. Kiểm tra quyền Drive hiện hành thuộc luồng đọc ở mục 5.

Dùng phân loại nguồn đã có để xử lý tệp chuyển ra ngoài hoặc vào thùng rác. Nếu lần quét hoàn chỉnh trả bằng chứng xác định tệp đã bị xóa hoặc quyền đọc đã bị thu hồi, chuyển nó thành kết quả loại tệp rõ ràng. Với kết quả vắng mặt kèm `403`/`404`, lỗi root, quét thiếu hoặc giới hạn `canDownload` đơn thuần, giữ trạng thái bất định hoặc báo lỗi tương ứng. Adapter hiện chỉ kết luận ngoài phạm vi khi có bằng chứng từ metadata và cây parent. Ca thu hồi đã xác nhận dùng fixture có tín hiệu rõ. Khi lần quét không đầy đủ, có thể chốt các tệp đã xác minh độc lập, còn các tệp vắng mặt giữ nguyên.

### 4. Ghi pending và phục hồi dựa trên point thực tế

Với mỗi tệp, chuẩn bị phiên ghi đích và tập point dự kiến, rồi ghi pending nguyên tử trước khi thay đổi Qdrant. Pending lưu loại thao tác, file ID và dấu vết phiên cũ/đích gồm revision, point ID và fingerprint liên quan. Payload của mọi point thuộc phiên đích mang định danh phiên ghi của tệp. UUID chunk có thể giữ nguyên khi văn bản hoặc metadata thay đổi, nên phiên ghi giúp phân biệt point đã áp dụng và point cũ. Manifest chỉ chứa metadata cần để đối chiếu. Nội dung chunk và vector được lưu trong Qdrant.

Upsert point, thay payload hoặc xóa theo tập ID thuộc đúng project và document. Yêu cầu xác nhận `wait=true` cho thao tác Qdrant và kiểm tra kết quả. Dọn các point dư trước khi xác nhận tập đích. Không sửa point ngoài tệp đang xử lý. Chốt trạng thái thành công của tệp và xóa pending trong cùng một lần ghi manifest. Lỗi trước pending giữ nguyên bản đã chốt. Lỗi sau pending giữ dấu vết để lần chạy sau phục hồi.

Phục hồi mọi pending dưới khóa trước khi áp dụng thay đổi mới. Đối chiếu point thực tế với bản đã chốt và đích theo ID, phiên ghi và fingerprint tương ứng.

- Nếu tập đích đã đủ và đúng, chốt manifest từ dữ liệu pending. Với thao tác loại tệp, tập đích là rỗng.
- Nếu bản đã chốt còn nguyên, khôi phục trạng thái đã chốt bằng cách bỏ pending rồi đối chiếu với nguồn hiện tại trong cùng lần sync.
- Nếu point đang ở trạng thái pha trộn trong các phiên mà pending nhận diện được, dùng lần quét và xác minh nguồn hiện tại để chuẩn bị lại đích. Khi tệp còn trong scope, ghi lại đầy đủ từ bản đọc hợp lệ mới nhất. Khi đã xác nhận tệp bị loại, dọn các point còn lại. Trước khi ghi lại, cập nhật pending với danh sách `(point ID, phiên ghi)` thực tế và tập đích mới. Giữ bản chốt cũ trong manifest cho đến khi xác nhận đích mới. Dấu vết của bản chốt, trạng thái quan sát trước lần ghi và đích cho phép lần retry kế tiếp phân biệt point đang dở với point bất thường.
- Nếu chưa thể xác minh nguồn hoặc nhất quán hóa point, giữ pending, báo lỗi có thể hành động, dừng áp dụng thay đổi mới và chặn đọc evidence của scope. Có thể dùng chung kết quả quét trong bước phục hồi và đối chiếu để tránh quét hai lần.

### 5. Chốt kết quả theo từng tệp và cấp phạm vi

Ghi `last_checked_at` khi bắt đầu kiểm tra nguồn dưới khóa và giữ nó nếu lần quét lỗi. Chỉ tiến `last_success_at` ở lần chốt thành công toàn bộ, kể cả no-op. Trả `updated` khi có thay đổi đã chốt, `up_to_date` khi kiểm tra xong và không có thay đổi, `partial_failure` khi có cả phần đã xử lý thành công và phần lỗi, `failed` khi không thể hoàn tất hữu ích và `in_progress` khi bận. Báo số tệp thêm, cập nhật, chỉ đổi metadata, bị loại và `embedded_chunks` của lần gọi. Mỗi lỗi dùng mã và file ID hoặc phạm vi để chẩn đoán, tránh ghi nội dung hoặc thông tin xác thực. Khi có lỗi nhưng index đã chốt vẫn nhất quán, luồng đọc sau này có thể dùng index cùng trạng thái độ mới và kiểm tra quyền hiện hành.

## Risks / Trade-offs

- Qdrant Local và JSON không có giao dịch chung. Pending, phiên ghi và khóa giới hạn trạng thái pha trộn vào luồng phục hồi. Kiểm thử phải đóng và mở lại kho tại các điểm gián đoạn khác nhau.
- Phục hồi trạng thái pha trộn có thể cần đọc, chuẩn hóa và embed lại tệp. Khi Drive chưa xác minh được, scope có pending sẽ bận phục hồi và chưa trả evidence. Không cần một bản sao cục bộ chứa nội dung và vector để phục hồi.
- Kiểm tra toàn bộ point và xử lý lại tệp có Drive version đổi nhưng thiếu checksum làm tăng thời gian sync. Giữ đường no-op không gọi parser hay model khi nguồn có đủ tín hiệu ổn định. Đo trên pilot ở mục 6.

## Migration Plan

1. Chạy lệnh khởi tạo với cấu hình dự án sau khi dừng process sở hữu kho. Kiểm tra khả năng gắn collection rỗng từ mục 2 và khả năng chạy lại sau khi dừng giữa các bước thiết lập liên kết.
2. Chạy initial sync và no-op trên kho fixture tách biệt. Kiểm tra phục hồi với một lần mở lại Qdrant Local thực, và kiểm tra lại khởi tạo MCP hiện có.
3. Nếu kho đã liên kết cần phục hồi, đóng process và phục hồi manifest cùng Qdrant từ một bản sao nhất quán, hoặc khởi tạo kho và manifest ở đường dẫn mới rồi sync lại. Giữ cặp kho cũ trong lúc kiểm tra cặp mới.
