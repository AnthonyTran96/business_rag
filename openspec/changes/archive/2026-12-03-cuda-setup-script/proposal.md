# Proposal

## Why

Hướng dẫn tạo clone và Eval lặp lại nhiều lệnh PowerShell để cấu hình CUDA. Người dùng cần một lệnh thiết lập dùng lại được ở mỗi clone.

## What Changes

- Thêm script PowerShell để thiết lập `.venv-cuda` trong clone và kiểm tra phép tính trên GPU.
- Dùng cùng script từ hướng dẫn tạo clone, hướng dẫn Eval và hướng dẫn vận hành Windows.

## Capabilities

### New Capabilities

### Modified Capabilities

## Impact

Script gom các lệnh hiện có. Tùy chọn `models.device`, định dạng index và phiên bản gói CUDA đã kiểm chứng giữ nguyên.
