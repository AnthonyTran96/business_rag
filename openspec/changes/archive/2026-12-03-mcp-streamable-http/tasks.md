# Tasks

## 1. Runtime MCP

- [x] 1.1 Phục vụ Streamable HTTP với cùng tool handler và worker của stdio. Kiểm tra hai client đồng thời khám phá và gọi status qua HTTP.
- [x] 1.2 Kiểm tra bind loopback, từ chối Host và Origin ngoài cấu hình, điều phối `in_progress` giữa hai phiên và giải phóng khóa khi dừng.
- [x] 1.3 Khai báo phụ thuộc ASGI và kiểm tra lockfile trên Windows.

## 2. Tích hợp Codex

- [x] 2.1 Ghi hướng dẫn khởi chạy, cấu hình URL và chuyển về stdio. Xác nhận Codex Windows kết nối và gọi status qua URL.
- [x] 2.2 Chạy bộ Pytest mặc định và OpenSpec strict để kiểm tra hồi quy trước khi lưu trữ.
