## MODIFIED Requirements

### Requirement: Đầu ra model trên CPU
Runtime SHALL chạy BGE-M3 và BGE reranker trên CPU hoặc CUDA theo thiết bị đã cấu hình, với revision đã khóa. Embedding SHALL có 1024 giá trị dense hữu hạn và cặp token ID, trọng số sparse hợp lệ. Reranker SHALL trả điểm hữu hạn cho cặp query và chunk.

#### Scenario: Chạy smoke test model bằng fixture
- **WHEN** người vận hành chạy kiểm tra CPU trên query và chunk mẫu
- **THEN** kết quả xác nhận định dạng embedding dense, sparse và điểm rerank
- **AND** báo cáo ghi riêng số đo cold và warm với trạng thái cache tương ứng

#### Scenario: Chạy hai model trên CUDA
- **WHEN** cấu hình chọn CUDA và runtime có GPU CUDA khả dụng
- **THEN** embedding và reranking thực thi trên GPU và trả đầu ra đúng hợp đồng

#### Scenario: CUDA không khả dụng
- **WHEN** cấu hình chọn CUDA và runtime không có GPU CUDA khả dụng
- **THEN** runtime báo yêu cầu GPU NVIDIA và PyTorch hỗ trợ CUDA trước khi tải model hoặc mở kho trong entrypoint MCP
