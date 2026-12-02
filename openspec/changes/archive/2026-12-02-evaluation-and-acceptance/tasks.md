# Tasks

## 1. Dataset và chấm điểm

- [x] 1.1 Định nghĩa và kiểm tra đầu vào dataset JSON, gồm phiên bản, tập tuning/nghiệm thu, case ID, câu hỏi, nhóm tình huống, bộ lọc module, mức đối chiếu, nhãn relevance và điều kiện. Viết ví dụ bằng dữ liệu giả lập và kiểm thử trường thiếu, ID trùng, case thuộc cả hai tập và tập được chọn không có case.
- [x] 1.2 Chuyển evidence thành thứ hạng dẫn chứng duy nhất theo document–section hoặc document–rule và đối chiếu `source_version` khi được yêu cầu. Kiểm thử tài liệu trùng section ID, nhiều chunk cùng dẫn chứng, revision sai và thứ tự sau khi bỏ trùng.
- [x] 1.3 Tính Recall@K, Hit Rate@K, MRR@K và nDCG@K bằng ranx theo từng case và theo tập. Đối chiếu với kết quả tính tay cho nhãn nhiều mức, nhiều dẫn chứng đúng, mất một phần và kết quả rỗng. Kiểm tra ca điều kiện nằm ngoài mẫu số xếp hạng.
- [x] 1.4 Chấm riêng các điều kiện về dẫn chứng bắt buộc, dẫn chứng bị cấm, revision và thiếu bằng chứng. Kiểm thử kết quả rỗng hợp lệ và kết quả rỗng hoặc một phần do lỗi quyền hay lỗi phụ thuộc.

## 2. Truy xuất thử nghiệm và chạy Project Eval

- [x] 2.1 Bổ sung chọn dense, hybrid và hybrid có rerank cho runner tại điểm dùng chung của dịch vụ truy xuất. Kiểm thử cả ba chế độ với cùng kho, filter, xác minh quyền và giới hạn trả kết quả. Xác nhận dữ liệu ngoài quyền hoặc ngoài phạm vi không được nạp để rerank hay đưa vào kết quả. Chạy hồi quy hợp đồng MCP và truy xuất mặc định.
- [x] 2.2 Nối CLI Project Eval với kho đã chốt, kiểm tra K, giữ vòng đời client và tính fingerprint nguồn/index trước và sau lượt đo. Kiểm thử kho bận, pending, fingerprint không tương thích và mở lại sau lỗi. Đối chiếu trên kho mẫu rằng lượt đọc không gọi sync và không đổi manifest hay point. Kiểm tra fingerprint giữ nguyên qua no-op và đổi khi snapshot đổi.
- [x] 2.3 Ghi báo cáo JSON với project, tập, phiên bản dataset, fingerprint, pipeline, model, cấu hình, metric, trạng thái và kỳ vọng chưa đạt theo case ID. Phân loại lỗi khi có đủ bằng chứng từ parsing, chunking, truy xuất, rerank, bộ lọc, ACL hoặc phụ thuộc. Kiểm thử báo cáo không chứa nội dung nguồn, credential hoặc định danh dẫn chứng bị từ chối, và hướng dẫn chạy CLI bằng dữ liệu mẫu trên PowerShell.

## 3. Framework Eval và hiệu năng

- [x] 3.1 Tạo corpus tham chiếu tiếng Việt cùng dataset có nhãn và fixture Drive xác định. Kiểm tra dẫn chứng mong đợi sau chuẩn hóa và lập chỉ mục, gồm mã nghiệp vụ/API, ngoại lệ, nhiều tài liệu, revision, thiếu bằng chứng và phân quyền. Xác nhận fixture đổi quyền loại đúng tài liệu khỏi kết quả ở cả ba chế độ.
- [x] 3.2 Bổ sung đo P95 cold/warm và peak working set theo process, kèm số mẫu và cấu hình môi trường. Kiểm thử nearest-rank, không có mẫu, lượt lỗi, và xác nhận cold dùng process mới với snapshot model có sẵn trong cache còn warm chạy sau warm-up.
- [x] 3.3 Bổ sung lệnh đo sync lần đầu và lần lặp trên kho thử riêng. Kiểm thử lệnh từ chối đường dẫn trùng kho đang cấu hình và ghi thời gian, RAM, trạng thái, số đếm của hai lần. Kiểm tra lượt lặp chỉ được ghi no-op khi `up_to_date` và `embedded_chunks=0`. Ghi hướng dẫn PowerShell cho phép đo sync và benchmark truy xuất.
- [x] 3.4 Chạy Framework Eval trên Windows với BGE-M3 và reranker đã pin trên CPU. Đối chiếu cả ba chế độ cùng snapshot, tập câu hỏi, quyền, K và thiết lập đo. Ghi báo cáo tham chiếu, đo sync đầu/no-op và ghi lựa chọn baseline kèm metric, ca phân quyền và thời gian đủ để kiểm tra lại.

## 4. Project Eval và nghiệm thu VRB

- [x] 4.1 Thêm đối chiếu ngưỡng và bằng chứng nghiệm thu vào báo cáo. Dùng fixture để kiểm thử kết luận đạt, không đạt và chưa đủ điều kiện khi thiếu tập đã duyệt, ngưỡng, kết quả phân quyền/idempotency/recovery hoặc tác vụ coding. Ghi cách chuẩn bị xác nhận nghiệm thu trong hướng dẫn.
- [x] 4.2 Chuẩn bị Golden Dataset VRB cục bộ, tách tuning và nghiệm thu. Xác nhận người duyệt nghiệp vụ đã kiểm tra câu hỏi, nhãn và nguồn của cả hai tập. Ghi phiên bản đã duyệt, độ bao phủ tình huống và ngưỡng đã thống nhất về chất lượng, P95 và thời gian sync.
- [x] 4.3 Chạy Project Eval trên snapshot VRB đã đồng bộ. Ghi fingerprint, cấu hình, số đo và nguyên nhân của ca rớt khi xác định được. Nếu cần tuning, dùng tập tuning và dựng kho tương thích khi fingerprint pipeline đổi. Chạy lại cấu hình đã chốt trên tập nghiệm thu và đối chiếu với ngưỡng đã duyệt.
- [x] 4.4 Đối chiếu kết quả kiểm thử phân quyền, idempotency và recovery. Thực hiện tác vụ coding nghiệm thu trên client đã duyệt, áp dụng Q4 trước khi đưa trích đoạn VRB vào Codex, rồi kiểm tra dẫn chứng và business acceptance test. Lưu báo cáo và kết luận trong phạm vi dự án.

## 5. Kiểm chứng tích hợp Windows

- [x] 5.1 Chạy bộ Pytest Windows từ lockfile, gồm kiểm thử Eval, các fixture tích hợp và hồi quy MCP stdio. Chạy `openspec validate evaluation-and-acceptance --type change --strict` và ghi kết quả thực tế, ca bỏ qua và điều kiện nghiệm thu còn chờ vào trạng thái dự án.

## Workflow follow-up

- Chạy OpenSpec Verify, xử lý các phát hiện nghiêm trọng và xác minh lại trước khi lưu trữ.
- Khi đồng bộ delta vào spec chính, đối chiếu nội dung đã đồng bộ và chạy kiểm tra strict trước khi lưu trữ change. Kiểm tra kết quả lưu trữ và cập nhật trạng thái dự án.
