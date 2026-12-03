## ADDED Requirements

### Requirement: Chạy MCP Streamable HTTP dùng chung trên máy local

Runtime SHALL cho phép khởi động MCP độc lập tại `http://127.0.0.1:<port>/mcp` với cổng mặc định 8765. HTTP SHALL chỉ lắng nghe loopback và xác thực Host cùng Origin khi có. Runtime SHALL giữ tùy chọn stdio cho client khởi chạy server.

#### Scenario: Hai phiên kết nối vào cùng một server
- **WHEN** hai MCP client độc lập khởi tạo phiên HTTP tới cùng URL
- **THEN** cả hai khám phá cùng năm tool, gọi được tool với cùng phạm vi dự án và nhận phản hồi có cấu trúc
- **AND** ngắt một phiên không làm phiên còn lại mất khả năng gọi tool

#### Scenario: Yêu cầu HTTP ngoài phạm vi local
- **WHEN** yêu cầu có Host ngoài danh sách loopback hoặc gửi Origin từ trình duyệt
- **THEN** server từ chối yêu cầu trước khi thực thi tool

### Requirement: Điều phối tool giữa các phiên HTTP

Một tiến trình HTTP SHALL giữ một kho Qdrant Local suốt vòng đời server. Mọi phiên SHALL dùng cùng giới hạn một tool đang chạy. Khi tiến trình dừng bình thường, server SHALL hoàn tất cleanup trên luồng sở hữu kho và giải phóng khóa.

#### Scenario: Hai phiên gọi tool cùng lúc
- **WHEN** một phiên đang chạy tool và phiên thứ hai gửi lời gọi hợp lệ
- **THEN** phiên thứ hai nhận `in_progress` và có thể gọi thành công sau khi tool đầu hoàn tất

#### Scenario: Khởi động lại server dùng cùng index
- **WHEN** server HTTP đã dừng bình thường
- **THEN** server mới có thể mở lại cùng kho và phục vụ các phiên mới
