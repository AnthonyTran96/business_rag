## Context

ModelRuntime dùng snapshot đã khóa, nạp model theo nhu cầu và cấu hình chung cho cả hai model. PyTorch trong lockfile dùng CPU. Máy pilot có 4 GiB VRAM.

## Goals / Non-Goals

- Dùng CUDA cho cả hai model khi được chọn, giữ đường chạy CPU hiện có và đo chất lượng truy xuất.
- Phạm vi đo gồm inference, thời gian sync, latency truy xuất và VRAM. GPU cho Docling và Qdrant nằm ngoài change này.

## Decisions

- Mở rộng `models.device` với `cuda`. Giữ môi trường CPU theo lockfile và tạo môi trường CUDA riêng cho thử nghiệm.
- Dùng FP16 trên CUDA để giới hạn VRAM. Thử batch size bằng cấu hình hiện có và đo chất lượng trên index riêng trước khi dùng cho pilot.
- So sánh cùng revision và corpus. Ghi thời gian embedding riêng với thời gian toàn pipeline và ghi lượng VRAM đỉnh từ bộ cấp phát PyTorch.

## Risks / Trade-offs

- FP16 có thể đổi thứ hạng gần nhau. So sánh chỉ số trên dataset đã gắn nhãn.
- Hai model có thể vượt VRAM khi cùng được nạp. Đo trên phần cứng đích với batch nhỏ.

## Migration Plan

Dùng bản sao cấu hình với đường dẫn dữ liệu riêng để benchmark. Cấu hình CPU hiện tại tiếp tục chạy bằng môi trường theo lockfile.
