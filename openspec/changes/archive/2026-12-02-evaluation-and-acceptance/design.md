# Design

## Context

Xem [proposal](proposal.md) và [spec retrieval-evaluation](specs/retrieval-evaluation/spec.md). `DocumentRetrieval` hiện truy vấn hybrid/RRF, xác minh quyền Drive, nạp evidence đã chốt rồi rerank. `IndexStorage.read_evidence()` kiểm tra liên kết manifest–collection, pipeline, inventory và pending. Qdrant Local chỉ cho một process mở cùng đường dẫn kho.

## Goals / Non-Goals

- Dùng một quy trình chấm và báo cáo cho bộ tham chiếu và VRB, với phép đo CPU tái lập được trên Windows.
- Giới hạn thay đổi luồng truy xuất ở điểm chọn chiến lược truy vấn và xếp hạng cho Eval. Hợp đồng MCP và cấu hình mặc định của ứng dụng được giữ nguyên.

## Decisions

### Chạy Eval qua CLI cục bộ

Đặt runner, metrics và benchmark trong `evaluation/`. CLI nhận cấu hình dự án, dataset JSON, tập cần chạy, chế độ và đường dẫn báo cáo. Project Eval mở kho đã đồng bộ bằng `open_storage` và kiểm tra bằng `IndexStorage.read_evidence()`. Runner sở hữu vòng đời Qdrant trong lượt chạy và đóng client cả khi lỗi. Kiểm tra fingerprint snapshot trước và sau lượt đo để phát hiện thay đổi trong quá trình chạy.

Framework Eval dùng corpus tham chiếu tiếng Việt có mã nghiệp vụ, ngoại lệ, dẫn chứng nhiều tài liệu và ca phân quyền. Corpus có fixture Drive xác định để dùng chung luồng chuẩn hóa, chunking và sync, đồng thời dùng BGE-M3 và reranker thật trong lượt benchmark. Kiểm thử tự động dùng kho tạm với embedding và kết quả xác minh xác định để đo đúng hành vi.

Phép đo sync là lệnh riêng. Lệnh này tạo kho thử mới cho cả Qdrant và manifest, sau đó chạy `DocumentSync` cho corpus tham chiếu hoặc luồng `sync_project` cho nguồn đã cấu hình. Lượt hai dùng cùng kho và kiểm tra `up_to_date` cùng `embedded_chunks=0`. Với VRB, chỉ thực hiện benchmark sync trên kho thử có đường dẫn tách khỏi kho pilot.

### Dùng chung đường đọc evidence cho ba chế độ

Runner chọn chiến lược truy xuất qua điểm mở rộng nội bộ của `DocumentRetrieval`. Cả ba chế độ dùng cùng embed query, filter project/module/ACL, khóa kho, xác minh quyền và phạm vi Drive, cùng kiểm tra hash payload theo manifest. Dense lấy candidate từ vector tên `dense` với `dense_top_k`. Hai chế độ hybrid dùng `hybrid_search` với cấu hình RRF hiện có. Chế độ có rerank xếp lại evidence đã xác minh. Cả ba chế độ cắt kết quả ở cùng `final_top_k`. Runner kiểm tra mức cắt K của benchmark nằm trong giới hạn này.

MCP của pilot VRB dùng `retrieval.rerank: false` để khớp chế độ hybrid/RRF đã duyệt. Cấu hình bỏ trường này mặc định dùng hybrid có rerank. Trong mỗi lượt xác minh Drive, các yêu cầu metadata dùng lại kết nối của phiên HTTP dành riêng cho lượt gọi, với cùng ngân sách thời gian và quy tắc xác minh quyền, phạm vi.

Framework Eval cố định snapshot, thứ tự câu hỏi, thiết lập CPU và kết quả kiểm tra quyền từ fixture cho cả ba chế độ. Báo cáo ghi `dense_top_k`, `sparse_top_k`, `fusion_top_k`, `final_top_k` và K chấm điểm. Chọn baseline dựa trên bảng metric của các chế độ, kết quả kiểm tra phân quyền và độ trễ đo được.

### Chấm theo định danh dẫn chứng

Dataset JSON có phiên bản và danh sách case với ID duy nhất, câu hỏi, tập, nhóm tình huống và bộ lọc module khi cần. Ca xếp hạng chọn một mức đối chiếu là section hoặc rule và khai báo danh sách dẫn chứng liên quan có điểm relevance. Đối chiếu bằng cặp `document_id`–`section_id` hoặc `document_id`–`rule_id`. VRB dùng section vì pipeline hiện chưa điền rule ID. Nếu ca cần đúng revision, so thêm `source_version`. Người duyệt đối chiếu lại nhãn section khi parser thay đổi thứ tự tạo section ID.

Chuyển danh sách evidence đã trả thành thứ tự định danh duy nhất theo lần xuất hiện đầu tiên. Lấy K định danh đầu từ danh sách đó và cấp điểm số giảm dần theo thứ tự cho ranx. Qrels dùng nhãn đã duyệt, bao gồm cả dẫn chứng bị bỏ sót. Tính Recall@K, Hit Rate@K, MRR@K và nDCG@K theo case và trung bình theo tập. Ca xếp hạng có kết quả rỗng vẫn thuộc mẫu số và nhận điểm 0. Lỗi phụ thuộc được ghi riêng với mã lỗi để người đọc nhận biết lượt đo chưa hợp lệ.

Ca điều kiện có thể yêu cầu dẫn chứng, revision, loại trừ dẫn chứng hoặc trạng thái cụ thể. Ca thiếu bằng chứng yêu cầu `insufficient_evidence` với danh sách evidence rỗng và không có lỗi xác minh. Tách kết quả các ca này khỏi mẫu số xếp hạng. Ghi kỳ vọng chưa đạt theo case ID. Dùng đối chiếu block chuẩn hóa, chunk đã lập chỉ mục, kết quả các chế độ và trạng thái quyền để xác định bước gây lỗi khi có đủ bằng chứng.

### Đo theo tiến trình và ghi báo cáo

Dùng đồng hồ đơn điệu để đo lời gọi retrieval từ lúc bắt đầu truy vấn đến khi có kết quả gồm cả kiểm tra kho và quyền. Mẫu cold chạy bằng process mới với snapshot model đã có trong cache và chưa được nạp. Mẫu warm dùng process đã chạy warm-up cho chế độ tương ứng. Ghi số mẫu, P95 theo nearest-rank, cấu hình luồng, CPU, RAM, phiên bản Windows/Python và trạng thái cache. Đo RAM đỉnh của process bằng peak working set trên Windows. Ghi rõ phép đo thiếu mẫu hoặc lượt lỗi.

Hash snapshot nguồn từ phạm vi và danh sách đã sắp xếp của ID tệp, revision và hash nguồn trong manifest. Hash snapshot index từ binding, fingerprint pipeline và danh sách đã sắp xếp của point ID và hash payload đã chốt. Tách mốc sync khỏi hash để lượt no-op giữ cùng fingerprint. Báo cáo JSON ghi hash, cấu hình hiệu lực, revision của hai model, phiên bản và tập dataset, metric, số đo sync và ca thất bại. Báo cáo mặc định dùng case ID, số đếm và mã lỗi. Chỉ ghi định danh dẫn chứng từ kết quả đã xác minh quyền khi cần đối chiếu trong phạm vi dự án. Dataset và báo cáo VRB lưu trong thư mục cục bộ đã được Git bỏ qua.

### Đối chiếu điều kiện nghiệm thu

Khi chạy tập nghiệm thu, dùng cấu hình đã chốt từ tập tuning. Báo cáo đối chiếu số đo với ngưỡng do dự án xác nhận và ghi nguồn xác nhận cho Golden Dataset, các lần kiểm tra phân quyền, idempotency, recovery và tác vụ coding. Ghi kết quả đạt, không đạt hoặc chưa đủ điều kiện theo những mục đã kiểm tra. Ngưỡng, người duyệt và kết quả tác vụ coding do nhóm dự án cung cấp khi nghiệm thu. Tác vụ dùng trích đoạn VRB trong Codex thực hiện sau khi có xác nhận theo Q4.

## Risks / Trade-offs

- Quyền Drive có thể đổi giữa các lượt → Framework Eval dùng quyền cố định từ fixture. Project Eval xác minh quyền từng lời gọi và ghi tình trạng xác minh bất toàn để phân biệt với lỗi xếp hạng.
- Section ID hiện dựa trên thứ tự do parser tạo → giữ nhãn theo snapshot đã duyệt và đối chiếu lại khi đổi parser. Thay đổi chunking dùng cùng khóa đối chiếu nếu section giữ nguyên.
- Mẫu cold có chi phí nạp model và dễ dao động khi máy bận → ghi cấu hình máy, cache, số mẫu và tách số đo cold/warm theo từng chế độ.

## Migration Plan

Thêm runner và bộ tham chiếu qua môi trường `uv` có nhóm Eval. Kho và cấu hình hiện có dùng trực tiếp cho lượt truy xuất khi vượt qua kiểm tra tương thích. Khi thay đổi pipeline ảnh hưởng fingerprint, dựng kho thử mới để đo và giữ kho cũ cho đến khi chọn cấu hình. Dừng dùng runner để quay lại luồng MCP thường ngày.
