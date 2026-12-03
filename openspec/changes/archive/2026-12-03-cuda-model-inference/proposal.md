## Why

Lần đồng bộ VRB đầu tiên mất hơn 19 phút trên CPU. Cần đo hiệu quả của CUDA cho embedding và reranking trên máy Windows pilot.

## What Changes

- Cho phép cấu hình CUDA tùy chọn cho BGE-M3 và BGE reranker.
- Đo thời gian đồng bộ và truy xuất, VRAM và chất lượng xếp hạng trên hai backend.

## Capabilities

### New Capabilities

### Modified Capabilities

- `project-runtime` cho phép chọn thiết bị suy luận model và báo lỗi rõ khi CUDA không khả dụng.

## Impact

Cấu hình model, runtime suy luận và môi trường thử PyTorch CUDA trên Windows.
