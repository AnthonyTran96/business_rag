# Proposal

## Why

Sau khi Office cập nhật, fingerprint chuyển đổi .doc thay đổi. Một tệp cũ chặn cả đồng bộ lẫn tra cứu của các định dạng khác.

## What Changes

- Đồng bộ lại từng tệp có fingerprint cũ, giữ vector khi nội dung và ID đoạn không đổi.
- Loại tệp chưa tương thích khi tra cứu. Giữ kiểm tra toàn kho, quyền và phục hồi pending.

## Capabilities

### New Capabilities

Không thêm capability.

### Modified Capabilities

- `document-sync` xử lý thay đổi pipeline cục bộ theo tệp.
- `document-retrieval` chỉ tìm trong các tệp tương thích.

## Impact

DocumentSync, IndexStorage và DocumentRetrieval. Giữ schema manifest, API MCP và dependency.
