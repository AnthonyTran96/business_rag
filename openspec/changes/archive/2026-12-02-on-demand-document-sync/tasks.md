# Tasks

## 1. Manifest và liên kết kho

- [x] 1.1 Triển khai schema manifest, `SyncStateRepository` và `JsonSyncStateRepository` với ghi nguyên tử, khóa theo scope và ngân sách chờ. Kiểm thử đọc lại đầy đủ bản ghi/pending, JSON hỏng, schema sai, lỗi trước `os.replace` và tranh khóa.
- [x] 1.2 Tạo định danh kho và fingerprint tương thích từ cấu hình chuẩn hóa. Tách fingerprint mapping nghiệp vụ và tái sử dụng fingerprint xử lý theo định dạng từ ingestion. Kiểm thử đổi scope, model hoặc cấu hình chia đoạn cần phục hồi, đổi đường dẫn cache hoặc thông số runtime vẫn mở được, và đổi mapping đi qua luồng cập nhật tệp.
- [x] 1.3 Nối `business_rag.init_storage` với luồng khởi tạo liên kết có thể chạy lại. Kiểm thử bằng Qdrant Local cho kho mới, collection rỗng từ mục 2, gián đoạn trước/sau khi đặt metadata, và chạy lại trên cặp đã liên kết. Xác nhận collection có dữ liệu chưa liên kết, kho sai định danh, kho bị đặt lại hoặc mất một bên đều báo lỗi phù hợp. Cập nhật hướng dẫn Windows cho cách khởi tạo, gắn kho cũ và phục hồi cặp kho.

## 2. Point Qdrant và trạng thái đọc

- [x] 2.1 Ánh xạ `PreparedDocument` và `Chunk` sang payload có định vị nguồn, phiên bản kỹ thuật và nghiệp vụ, ACL snapshot, hash và phiên ghi. Kiểm thử payload Word, Excel và PDF bằng fixture, gồm metadata chưa rõ, sau đó đọc lại point dense/sparse qua lần đóng và mở Qdrant Local.
- [x] 2.2 Thêm các thao tác ghi point, thay payload và xóa có xác nhận cùng kiểm kê point theo trang. Kiểm thử cập nhật payload giữ vector, tập point đích chính xác sau khi tệp rút ngắn, thao tác chạy lại an toàn và không sửa point của tệp khác.
- [x] 2.3 Cung cấp giao diện đọc trạng thái và kho evidence dưới khóa dùng chung. Kiểm thử khóa bận, còn pending, manifest sai, collection có point thiếu/thừa/sai scope hoặc sai phiên ghi và trường hợp index vẫn nhất quán sau lỗi nguồn.

## 3. Đồng bộ theo yêu cầu

- [x] 3.1 Nối dịch vụ sync áp dụng phạm vi cố định với Drive scan/download, ingestion và runtime BGE-M3 theo batch. Kiểm thử phân loại tệp mới, tệp không đổi, revision đổi, thay mapping và ACL. Kiểm tra số lượng, kích thước và tính hữu hạn của kết quả embedding trước khi sửa Qdrant.
- [x] 3.2 Áp dụng từng tệp theo trình tự lưu pending, sửa Qdrant, đối chiếu tập point đích, chốt manifest và xóa pending. Kiểm thử lần đầu, no-op không gọi chuẩn hóa/model hay ghi point, cập nhật nội dung chỉ cho tệp đổi, cập nhật payload không embed và tệp rút ngắn.
- [x] 3.3 Đối chiếu tệp vắng mặt theo bằng chứng Drive. Kiểm thử tệp chuyển ra ngoài, vào thùng rác, tín hiệu xóa hoặc thu hồi đã xác nhận bằng fixture, cùng kết quả `403`/`404` bất định, quét thiếu và lỗi quyền root. Xác nhận lần quét thiếu giữ point của tệp chưa xác minh và báo lỗi.
- [x] 3.4 Chốt báo cáo có trạng thái, số đếm, thời điểm và mã lỗi theo tệp hoặc scope. Dùng đồng hồ giả và hai lời gọi đồng thời để kiểm tra `updated`, `up_to_date`, `partial_failure`, `failed`, `in_progress`, việc chốt độc lập theo tệp, việc tiến `last_checked_at` đúng lần kiểm tra và việc giữ `last_success_at` khi chưa thành công toàn scope. Xác nhận báo cáo và log loại nội dung và thông tin xác thực.

## 4. Phục hồi và kiểm chứng tích hợp

- [x] 4.1 Phục hồi pending trước thay đổi mới. Kiểm thử dừng sau pending trước khi ghi, sau khi ghi toàn bộ đích trước khi chốt, và khi chỉ một phần point đã đổi. Đóng/mở Qdrant Local trong các ca này, kiểm tra so sánh cả phiên ghi khi UUID giữ nguyên và chạy lại không nhân đôi point.
- [x] 4.2 Kiểm thử phục hồi trạng thái pha trộn khi nguồn đã có revision mới, tệp đã bị loại hoặc nguồn chưa xác minh được. Xác nhận pending cập nhật an toàn qua hai lần gián đoạn liên tiếp, evidence được mở lại sau khi phục hồi và point bất thường hoặc pending chưa xử lý khiến scope báo trạng thái rõ ràng.
- [x] 4.3 Chạy luồng tích hợp trên Windows với fixture Drive và Qdrant Local, gồm khởi tạo bằng cấu hình cục bộ, initial sync, no-op, restart, retry và hồi quy MCP stdio. Chạy toàn bộ Pytest trong môi trường dự án, xác nhận `openspec validate on-demand-document-sync --type change --strict` và ghi kết quả thực tế cùng bước kế tiếp vào `docs/PROJECT_STATUS.md`.

## Workflow follow-up

- Chạy OpenSpec Verify sau khi hoàn tất checklist. Sửa mọi phát hiện nghiêm trọng và kiểm chứng lại trước khi lưu trữ.
- Nếu đồng bộ spec chính, đồng bộ cả `index-storage` và `document-sync`, kiểm tra nội dung và chạy kiểm tra strict trước khi lưu trữ. Sau khi lưu trữ, kiểm tra trạng thái OpenSpec và cập nhật `docs/PROJECT_STATUS.md`.
