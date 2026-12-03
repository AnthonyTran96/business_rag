# Design

## Context

Runtime CPU lấy package từ `.venv`. Cấu hình CUDA đã kiểm chứng đặt Torch và TorchVision riêng trong `.venv-cuda` và dùng `.pth` để nạp mã và dependency của clone.

## Goals / Non-Goals

Một script PowerShell chạy từ bất kỳ thư mục nào để chuẩn bị `.venv-cuda` và in đường dẫn Python đã kiểm chứng. Việc chọn YAML và launcher nằm ở bước cấu hình người dùng.

## Decisions

Xác định thư mục clone từ đường dẫn script. Yêu cầu `.venv` đã được chuẩn bị bằng `uv sync` như quy trình clone và Eval hiện có. Cài đúng phiên bản cu126 khi chạy lại và để `uv` dùng cache. Kiểm tra cả import runtime và phép tính trên CUDA.

## Risks / Trade-offs

Lỗi tạo môi trường, cài package hoặc khởi tạo CUDA dừng script với thông báo theo bước. Sau khi xử lý nguyên nhân, người dùng có thể chạy lại cùng lệnh.
