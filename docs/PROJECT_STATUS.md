# Trạng thái dự án Business Knowledge RAG

Cập nhật ngày **2026-12-02** (Asia/Saigon). Giai đoạn hiện tại là **chuẩn bị triển khai**.

## Đã hoàn thành

- Đã có [kiến trúc v6](business-rag-architecture-v6.md) và [kế hoạch triển khai](PLAN.md) với tiêu chí kiểm thử và nghiệm thu theo từng giai đoạn. Các quyết định trong [questions.md](questions.md) đã được đưa vào kế hoạch.
- Đã chốt pilot một người dùng qua OAuth Desktop quyền đọc, quét đệ quy `ISD`, `FSD`, `URD`, ưu tiên Codex qua MCP stdio và dùng CPU ban đầu. Phương án chuẩn hóa metadata, trạng thái duyệt và phiên bản nằm trong mục Q3 của kế hoạch.
- Connector Drive đã liệt kê hai tệp `.docx`, một `.doc` và một `.xlsx` trong thư mục pilot. Mới xác minh danh mục qua connector.
- Đã bootstrap OpenSpec 1.14.3 cho Codex với schema `spec-driven`, 10 skill do CLI tạo và 4 skill workflow của dự án. `openspec doctor` đã xác nhận root hợp lệ khi bootstrap. `openspec list --json` xác nhận hiện chưa có change.

## Chưa thực hiện và các điều kiện còn chờ

- Chưa có mã ứng dụng, dependency lockfile hoặc kiểm thử RAG. Chưa chạy model, sync, retrieval hay Project Eval.
- Chạy thử với Drive thật cần cấu hình OAuth Desktop trên máy và kiểm chứng quyền tải, parse và lập chỉ mục. Phát triển và kiểm thử bằng dữ liệu mẫu có thể tiến hành trước bước này.
- Trước khi đưa trích đoạn VRB vào Codex, cần xác nhận quyền sử dụng dữ liệu thật trong Codex. Trước nghiệm thu cần mapping tài liệu đã duyệt, người duyệt Golden Dataset và ngưỡng chất lượng, độ trễ, thời gian sync.

## Bước tiếp theo

- Khi bắt đầu triển khai, tạo OpenSpec change từ `PLAN.md` và kiến trúc v6. Sau khi change sẵn sàng, bắt đầu khởi tạo môi trường Windows và kiểm thử bằng dữ liệu mẫu theo mục 2 của kế hoạch.
