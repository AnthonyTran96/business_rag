# Proposal

## Why

Pipeline Drive đã tải, chuẩn hóa và chia đoạn tài liệu pilot. Mục 4 cần lưu các đoạn vào Qdrant Local và theo dõi trạng thái từng tệp để lần đồng bộ tiếp theo chỉ xử lý thay đổi, kể cả sau khi tiến trình bị gián đoạn.

## What Changes

- Thêm manifest JSON có schema, ghi nguyên tử và khóa theo phạm vi. Liên kết manifest với collection qua định danh dự án, nguồn, schema và fingerprint pipeline. Báo cần phục hồi hoặc dựng lại có chủ đích khi hai bên không nhất quán.
- Ghi vector dense/sparse cùng payload chứa nội dung, định vị nguồn, phiên bản, trạng thái nghiệp vụ và ACL. Duy trì điều kiện để luồng đọc evidence giữ cùng khóa và từ chối phạm vi đang cập nhật hoặc có thao tác chưa phục hồi.
- Thêm luồng đồng bộ theo yêu cầu cho phạm vi cấu hình. Lần đầu lập chỉ mục tài liệu thuộc phạm vi. Lần lặp không đổi trả `embedded_chunks=0` mà không ghi vector. Tệp đổi nội dung được xử lý theo batch. Thay đổi metadata hoặc ACL chỉ cập nhật payload khi nội dung embedding giữ nguyên.
- Ghi `pending_operations` bền vững trước khi sửa Qdrant. Xác nhận ghi, dọn point dư khi tài liệu rút ngắn hoặc chia đoạn lại, rồi chốt manifest theo từng tệp. Lần chạy lại xử lý pending trước khi kết luận dữ liệu đã cập nhật.
- Loại point khi có bằng chứng xác nhận tệp đã rời phạm vi, bị xóa hoặc bị thu hồi quyền truy cập. Giữ trạng thái bất định nếu Drive quét thiếu hoặc lỗi quyền chưa đủ để kết luận. Báo trạng thái và lỗi theo tệp, ghi `last_checked_at` cho lần kiểm tra và chỉ tiến `last_success_at` khi cả lần sync thành công.
- Kiểm chứng bằng fixture trên Windows, dùng Qdrant Local cho các ca ghi, mở lại và phục hồi. Bao phủ lần đầu, no-op, đổi nội dung, đổi metadata, tệp rút ngắn, tệp bị loại, lỗi quét, gọi đồng thời và gián đoạn trước hoặc sau thao tác ghi.

## Capabilities

### New Capabilities

- `index-storage`: Lưu point và manifest theo phạm vi, xác thực tính tương thích của kho, khóa truy cập và ghi nhận thao tác đang dở để bảo vệ tính nhất quán.
- `document-sync`: Đồng bộ tăng dần khi được yêu cầu, đối chiếu trạng thái Drive với index, xử lý thay đổi theo từng tệp, phục hồi thao tác đang dở và báo kết quả đồng bộ.

### Modified Capabilities

## Impact

- Tái sử dụng adapter Drive, đầu ra chuẩn hóa/chia đoạn, BGE-M3 đã khóa revision, `filelock` và Qdrant Local. Bổ sung hợp đồng ghi index, kho trạng thái và dịch vụ sync cho `business_rag`.
- Mục 4 cung cấp dịch vụ sync và trạng thái index để retrieval sử dụng ở mục 5 và MCP sử dụng ở mục 6. Pilot lập chỉ mục trên Drive và phép đo nghiệm thu thuộc các mục 6–7.
