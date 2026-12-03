# Design

## Context

Qdrant Local và các tool hiện chạy trên cùng một worker trong tiến trình stdio. Khóa kho được giữ từ lúc khởi động đến lúc đóng dịch vụ.

## Goals

- Cho Codex kết nối qua URL trong cấu hình của project Windows.
- Duy trì schema, phạm vi Drive, kết quả có cấu trúc và hành vi khi tool đang bận trên cả hai transport.

## Decisions

- Đăng ký tool một lần trên MCP Server. Cả hai transport gọi chung các handler và dùng chung worker sở hữu Qdrant.
- Dùng session manager Streamable HTTP của MCP SDK với phiên riêng cho từng client và phản hồi JSON. Uvicorn phục vụ ASGI, Starlette định tuyến `/mcp` và quản lý lifespan của session manager.
- Cố định bind IPv4 loopback, cho phép chọn cổng. Chấp nhận Host loopback và yêu cầu không có Origin, phù hợp với Codex chạy trực tiếp trên máy. Quyền tool vẫn lấy từ cấu hình dự án.
- Giữ mặc định stdio để lệnh và cấu hình đang dùng tiếp tục hoạt động. Chọn HTTP qua tham số khởi chạy.

## Risks / Trade-offs

- Mọi tiến trình local kết nối được endpoint sẽ dùng chung quyền của cấu hình RAG. Chạy endpoint trong môi trường máy local tin cậy.
- Một sync dài giữ worker. Phiên gọi chồng nhận `in_progress` và có thể thử lại.
- Index chỉ có một tiến trình sở hữu. Khi chuyển transport cần đóng phiên stdio đang giữ kho trước khi bật HTTP.

## Migration Plan

Bật server HTTP với YAML hiện có và đổi cấu hình Codex sang URL, sau đó mở các phiên mới. Khi quay lại stdio, dừng HTTP rồi phục hồi cấu hình command và args. Cả hai luồng dùng cùng dữ liệu hiện có.
