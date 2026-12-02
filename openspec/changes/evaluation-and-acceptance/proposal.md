# Proposal

## Why

Pilot VRB đã kiểm chứng luồng đồng bộ, truy xuất và dẫn chiếu qua MCP, nhưng chưa đo chất lượng xếp hạng và hiệu năng trên bộ câu hỏi có nhãn. Mục 7 cần một cách đánh giá lặp lại được để chốt baseline cho template và nghiệm thu cấu hình của từng dự án.

## What Changes

- Thêm runner chạy thủ công cho Framework Eval và Project Eval, dùng chung định dạng dataset và cách tính điểm. Gắn nhãn liên quan theo `document_id` và `section_id` hoặc `rule_id` để đối chiếu dẫn chứng khi đổi cách chia đoạn.
- Chạy Framework Eval trên bộ tài liệu tham chiếu để so sánh dense, hybrid và hybrid có rerank trên cùng dữ liệu và điều kiện truy cập. Kiểm tra đầu ra parsing và chunking. Đo Recall@K, Hit Rate@K, MRR, nDCG, P95 cold/warm, RAM và thời gian sync lần đầu/no-op trên Windows.
- Chạy Project Eval trên kho pilot VRB đã đồng bộ với Golden Dataset do người hiểu nghiệp vụ duyệt. Bao phủ câu hỏi ngữ nghĩa, mã nghiệp vụ/API, ngoại lệ, nhiều tài liệu, revision, thiếu bằng chứng và phân quyền. Dùng tập tuning để điều chỉnh và tập nghiệm thu để xác nhận kết quả. Dựng lại kho tương thích khi thay đổi parser, chunker hoặc embedding ảnh hưởng fingerprint.
- Lưu báo cáo theo phiên bản dataset, project, fingerprint nguồn/index, revision model, cấu hình, môi trường đo và các ca thất bại. Phân tích ca rớt theo parsing, chunking, truy xuất, rerank, bộ lọc, ACL hoặc lỗi vận hành. Giữ dữ liệu và báo cáo VRB trong phạm vi dự án.
- Nghiệm thu theo ngưỡng chất lượng và hiệu năng đã thống nhất, kết quả kiểm thử phân quyền, idempotency, recovery và một tác vụ coding đối chiếu được dẫn chứng và business acceptance test. Áp dụng điều kiện Q4 trước khi sử dụng trích đoạn VRB trong Codex. Người duyệt Golden Dataset, các ngưỡng và quyền sử dụng trích đoạn hiện còn chờ xác nhận.

## Capabilities

### New Capabilities

- `retrieval-evaluation` — Đánh giá thủ công chất lượng truy xuất, hiệu năng và mức đáp ứng tiêu chí nghiệm thu trên bộ tài liệu tham chiếu và dữ liệu từng dự án.

### Modified Capabilities

## Impact

- Thêm runner, benchmark, corpus tham chiếu và kiểm thử Windows. Tận dụng ranx trong nhóm dependency `eval` và Pytest.
- Dùng lại dịch vụ đồng bộ, chỉ mục và kiểm tra quyền truy xuất. Các chế độ so sánh thuộc runner Eval. Eval dùng kho thử riêng hoặc mở kho dự án sau khi tiến trình MCP đã đóng kho. Giữ giao diện MCP và cấu hình truy xuất mặc định hiện hành trong quá trình đo baseline.
