# Proposal

## Why

Người vận hành muốn chọn toàn bộ kho tài liệu bằng một ID thư mục Drive. Danh sách tên nhánh hiện buộc cấu hình phải liệt kê từng thư mục con và bỏ sót tệp đặt ngay ở root.

## What Changes

- Quét đệ quy từ `source.folder_id`, bao gồm tệp ngay tại root.
- **BREAKING** Bỏ `source.allowed_branches` khỏi schema. Báo lỗi cấu hình cũ để người vận hành chọn lại root và kho đích trước khi mở rộng phạm vi.
- Xác minh quyền đọc cùng quan hệ cha tới root khi tải và truy xuất. Gắn định danh kho mới với chế độ quét toàn cây.

## Capabilities

### New Capabilities

Không có.

### Modified Capabilities

- `drive-source` quy định cấu hình nguồn, quét, xác minh phạm vi và phân loại tệp đã rời cây.

## Impact

Ảnh hưởng cấu hình YAML, adapter Drive, báo cáo kiểm tra nguồn, fingerprint kho, fixture và hướng dẫn Windows. Tên và giao diện tool MCP giữ nguyên.
