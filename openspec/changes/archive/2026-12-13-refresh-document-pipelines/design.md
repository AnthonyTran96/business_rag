## Context

Binding bao gồm phạm vi, schema, model và cấu hình chung. Fingerprint riêng trong IndexedFile còn phụ thuộc vào Word, parser Markdown hoặc tài nguyên PDF.

## Goals / Non-Goals

Đồng bộ theo tệp và trả bằng chứng còn tương thích. Giữ nguyên định dạng lưu trữ và cơ chế đồng bộ theo yêu cầu.

## Decisions

- So sánh fingerprint trước khi bỏ qua tệp. Dùng cache theo đuôi trong từng lần sync. Đi qua bước chuẩn hóa và đối chiếu hash hiện có để tránh tin vào kết quả cũ.
- Đếm cập nhật riêng manifest là metadata_updated. Giữ nguyên generation nếu payload không đổi.
- Lọc ID chưa tương thích trước truy vấn Qdrant dưới cùng khóa. Phát tín hiệu cần sync. Giữ đường kiểm tra nghiêm ngặt cho bên cần toàn bộ kho.

## Risks / Trade-offs

Nguồn lỗi có thể thiếu kết quả đến lần sync thành công. Lỗi binding hoặc pending vẫn chặn toàn kho. Sao lưu cặp kho trước khi chuyển runtime.
