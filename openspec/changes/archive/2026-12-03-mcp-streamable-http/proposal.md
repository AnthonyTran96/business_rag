# Proposal

## Why

Các phiên Codex dùng stdio khởi chạy tiến trình riêng và tranh khóa khi cùng trỏ vào kho Qdrant Local. Một MCP server chạy sẵn cho phép các phiên dùng chung index qua HTTP.

## What Changes

- Bổ sung Streamable HTTP tại `127.0.0.1:8765/mcp`, với cổng có thể cấu hình.
- Dùng chung kho, model runtime và giới hạn một tool đang chạy trên toàn bộ kết nối.
- Giữ chế độ stdio cho cấu hình hiện có và hướng dẫn cấu hình Codex bằng URL.

## Capabilities

### Modified Capabilities

- `mcp-document-tools` mở rộng khám phá và gọi tool qua Streamable HTTP, với ràng buộc loopback và vòng đời kho.

## Impact

Entrypoint MCP, phụ thuộc ASGI, tài liệu Windows và kiểm thử hai client MCP.
