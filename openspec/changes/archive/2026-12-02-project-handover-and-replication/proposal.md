# Proposal

## Why

Pilot VRB đã đạt nghiệm thu và mục 8 cần hoàn tất trước khi bàn giao MVP. Người vận hành cần một quy trình PowerShell có thể làm theo từ clone sạch, cùng kết quả kiểm chứng rằng kho có thể phục hồi và các dự án vận hành độc lập.

## What Changes

- Hoàn thiện hướng dẫn bàn giao Windows từ cài theo lockfile, cấp OAuth Desktop, cấu hình và khởi tạo kho đến kết nối Codex MCP, sync đầu tiên, tra cứu và Project Eval. Ghi cách đọc số file/chunk, trạng thái sync, latency và xử lý lỗi Drive, parser, model cache, storage lock, fingerprint và pending.
- Kiểm chứng sao lưu và phục hồi thư mục Qdrant Local cùng JSON manifest khi tiến trình đã đóng kho. Mở cặp đã phục hồi để đối chiếu dẫn chứng và xác nhận sync lặp trả `up_to_date` với `embedded_chunks=0` khi nguồn giữ nguyên.
- Kiểm chứng dựng lại kho ở đường dẫn mới khi phạm vi, schema hoặc pipeline đổi. Giữ cặp kho cũ để có thể quay lại nếu kho mới chưa qua kiểm tra hoặc Eval.
- Diễn tập trên hai clone Windows với project ID, môi trường, cấu hình nguồn và lưu trữ, tệp thông tin xác thực, Golden Dataset và báo cáo riêng. Kiểm tra bằng dữ liệu mẫu rằng mỗi clone chỉ trả dẫn chứng của nguồn mình và báo cáo Eval mang đúng định danh dự án. Khi áp dụng cho dự án thật, cấp quyền nguồn riêng và dùng Golden Dataset được duyệt cùng baseline của template trước khi điều chỉnh cấu hình.

## Capabilities

### New Capabilities

### Modified Capabilities

## Impact

- Hướng dẫn vận hành Windows, tài liệu cấp quyền Drive và checklist bàn giao.
- Kiểm chứng bằng các điểm vào hiện có gồm `init_storage`, MCP stdio và Evaluation Runner, với kho thử riêng.
