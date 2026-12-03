# Design

## Context

Drive inventory và xác minh quyền dùng chung phạm vi. Manifest và collection hiện gắn fingerprint với danh sách nhánh, nên cần phân biệt kho cũ và kho quét toàn cây.

## Goals / Non-Goals

- Dùng một root Drive cho quét, tải và tra cứu.
- Giữ mô hình một nguồn cho mỗi instance và quyền bắt đầu từ root do người vận hành chọn.

## Decisions

- Đưa root vào hàng đợi duyệt và dùng ID để chống lặp. Quyền tải và truy xuất dựa trên metadata hiện hành và chuỗi parent dẫn đến root. Cache parent chỉ dùng trong một lời gọi xác minh.
- Từ chối trường cũ bằng lỗi có hướng dẫn thay vì bỏ qua giá trị và tự mở rộng nguồn. Dùng dấu hiệu quét toàn cây trong fingerprint để cặp Qdrant và manifest cũ báo không tương thích.
- Báo cáo kiểm tra Drive đếm thư mục đã duyệt theo ID. MCP giữ giao diện hiện có.

## Risks / Trade-offs

Root cũ có thể chứa thêm dữ liệu ngoài các nhánh đã chọn trước đây. Người vận hành chọn lại root và dựng kho ở đường dẫn mới. Kho cũ được giữ để có thể quay về cùng phiên bản runtime cũ.
