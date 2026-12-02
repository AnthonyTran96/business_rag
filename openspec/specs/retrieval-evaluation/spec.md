# retrieval-evaluation Specification

## Purpose

Cung cấp cách đánh giá lặp lại được cho chất lượng truy xuất, hiệu năng và nghiệm thu trên bộ tài liệu tham chiếu của template và dữ liệu riêng của từng dự án.

## Requirements

### Requirement: Chạy Evaluation thủ công trên kho tương thích

Framework Eval và Project Eval SHALL dùng chung hợp đồng đầu vào và cách đo. Eval SHALL chạy theo yêu cầu riêng. Các phép đo truy xuất SHALL dùng kho đã đồng bộ, tương thích và nhất quán. Phép đo đồng bộ lần đầu SHALL dùng kho thử riêng.

#### Scenario: Đánh giá trên kho dự án đã đồng bộ
- **WHEN** người vận hành yêu cầu Project Eval trên kho có manifest và index tương thích
- **THEN** runner đo trên dữ liệu đã chốt mà không tự đồng bộ hoặc ghi vào kho trong lúc đánh giá truy xuất
- **AND** luồng sync và tra cứu thường ngày không tự kích hoạt Eval

#### Scenario: Kho bận, bất nhất hoặc không tương thích
- **WHEN** process khác đang giữ kho, còn thao tác pending hoặc fingerprint kho không khớp cấu hình cần đo
- **THEN** runner báo lý do không thể đánh giá và không ghi đè, phục hồi hay dựng lại kho hiện có

### Requirement: Định nghĩa Golden Dataset theo dẫn chứng ổn định

Dataset SHALL có phiên bản, case ID duy nhất, câu hỏi và điều kiện mong đợi. Case có nhãn xếp hạng SHALL chỉ rõ mức độ liên quan theo cặp document ID với section ID hoặc rule ID. Golden Dataset của dự án SHALL có tập tuning và tập nghiệm thu tách biệt, với câu hỏi, nhãn và nguồn mong đợi được người hiểu nghiệp vụ duyệt trước nghiệm thu.

#### Scenario: Nhiều chunk dẫn đến cùng bằng chứng
- **WHEN** kết quả chứa nhiều chunk cùng khớp một cặp định danh đã gắn nhãn
- **THEN** chỉ lần xuất hiện đầu tiên của dẫn chứng đó được tính cho xếp hạng ở mức định danh đã gắn nhãn
- **AND** việc đổi chunk ID không làm thay đổi khóa đối chiếu nếu định danh tài liệu và section hoặc rule vẫn giữ nguyên

#### Scenario: Golden Dataset có cả ca xếp hạng và ca kiểm tra điều kiện
- **WHEN** bộ câu hỏi pilot được chuẩn bị để nghiệm thu
- **THEN** dataset bao phủ câu hỏi ngữ nghĩa, mã nghiệp vụ/API, ngoại lệ, nhiều tài liệu, revision, thiếu bằng chứng và phân quyền
- **AND** các ca kiểm tra điều kiện chỉ rõ dẫn chứng mong đợi, dẫn chứng bị cấm hoặc trạng thái phù hợp tùy mục đích của ca

#### Scenario: Đầu vào dataset không hợp lệ
- **WHEN** dataset thiếu trường bắt buộc, trùng case ID hoặc một case được khai báo trong cả hai tập tuning và nghiệm thu
- **THEN** runner báo lỗi đầu vào trước khi chạy truy vấn đánh giá

### Requirement: So sánh các chế độ truy xuất trên cùng điều kiện

Framework Eval SHALL so sánh dense, hybrid và hybrid có rerank trên cùng bộ câu hỏi, index, điều kiện truy cập và mức cắt đánh giá. Mọi chế độ SHALL áp dụng quyền và phạm vi theo hợp đồng truy xuất của dự án. Kết quả SHALL thể hiện cấu hình nào được chọn làm baseline và cơ sở lựa chọn.

#### Scenario: So sánh ba chế độ trên bộ tham chiếu
- **WHEN** Framework Eval chạy ba chế độ trên cùng snapshot và tập câu hỏi
- **THEN** báo cáo ghi riêng số đo và cấu hình hiệu lực của từng chế độ để có thể đối chiếu kết quả

#### Scenario: Quyền hoặc phạm vi không còn hợp lệ
- **WHEN** tài liệu khớp truy vấn nhưng bị ACL loại, mất quyền đọc hoặc nằm ngoài phạm vi hiện hành
- **THEN** tài liệu không được dùng để rerank, chấm điểm như một kết quả truy xuất hoặc xuất dưới dạng dẫn chứng trong báo cáo

### Requirement: Chấm chất lượng và phân tích ca thất bại

Runner SHALL tính Recall@K, Hit Rate@K, MRR và nDCG cho các ca xếp hạng có nhãn, đồng thời báo kết quả riêng cho các ca điều kiện. Kết quả SHALL cho phép khoanh vùng lỗi parsing, chunking, truy xuất, rerank, bộ lọc, ACL hoặc lỗi vận hành, với nguyên nhân chưa xác định được ghi rõ.

#### Scenario: Truy vấn có nhiều dẫn chứng liên quan
- **WHEN** một ca có nhiều dẫn chứng được gắn nhãn và chỉ một phần xuất hiện trong Top K
- **THEN** báo cáo tính chất lượng theo các dẫn chứng thực sự xuất hiện và liệt kê các kỳ vọng chưa đạt

#### Scenario: Thiếu bằng chứng và lỗi phụ thuộc
- **WHEN** một ca yêu cầu tín hiệu thiếu bằng chứng hoặc gặp lỗi Drive, model hay kho
- **THEN** báo cáo phân biệt thiếu bằng chứng hợp lệ với lỗi vận hành và ghi kết quả kiểm tra riêng
- **AND** ca không có nhãn xếp hạng không được đưa vào mẫu số của các metric xếp hạng

#### Scenario: Dẫn chứng mong đợi mất trước khi truy xuất
- **WHEN** kiểm tra cho thấy tài liệu mẫu thiếu nội dung hoặc định vị sau parsing hay chunking
- **THEN** phát hiện được ghi nhận cùng công đoạn và ca bị ảnh hưởng để phân biệt với lỗi xếp hạng

### Requirement: Đo hiệu năng trong môi trường có thể đối chiếu

Eval SHALL ghi môi trường chạy, thông số đo, RAM đỉnh và P95 truy xuất với cold và warm được phân biệt. Eval SHALL ghi thời gian sync lần đầu và lần lặp no-op cùng trạng thái và số đếm từ dịch vụ sync.

#### Scenario: Đo truy xuất cold và warm
- **WHEN** đo truy vấn từ trạng thái chưa nạp model và sau khi đã nạp model
- **THEN** báo cáo ghi P95, số mẫu và điều kiện đo cho từng nhóm
- **AND** nhóm không có số đo được ghi là chưa đo

#### Scenario: Đo lần đồng bộ đầu và lần lặp trên nguồn không đổi
- **WHEN** người vận hành yêu cầu đo sync trên kho thử riêng
- **THEN** báo cáo ghi thời gian và kết quả của từng lần
- **AND** lần lặp chỉ được xác nhận no-op khi dịch vụ trả `up_to_date` với `embedded_chunks=0`

### Requirement: Ghi báo cáo dự án có thể kiểm tra lại

Báo cáo SHALL ghi project ID, phiên bản dataset, tập được đánh giá, fingerprint nguồn và index, phiên bản pipeline và model, cấu hình truy xuất, số đo và các ca thất bại. Golden Dataset và báo cáo nghiệp vụ SHALL lưu trong phạm vi dự án có phân quyền phù hợp.

#### Scenario: Chạy lại với cấu hình điều chỉnh
- **WHEN** dự án thử chỉ thay đổi tham số truy xuất
- **THEN** runner có thể đo trên cùng kho tương thích và báo cáo ghi cấu hình mới

#### Scenario: Thay đổi pipeline ảnh hưởng fingerprint
- **WHEN** dự án đổi parser, chunker hoặc embedding khiến index hiện tại không tương thích
- **THEN** Project Eval mới chỉ dùng số liệu từ kho được dựng theo pipeline tương thích

### Requirement: Chốt nghiệm thu theo tiêu chí đã thống nhất

Nghiệm thu dự án SHALL dựa trên tập đã duyệt, ngưỡng chất lượng và hiệu năng đã thống nhất, kết quả kiểm thử phân quyền, idempotency và recovery, cùng một tác vụ coding kiểm tra được dẫn chứng và business acceptance test trên client đã duyệt.

#### Scenario: Đủ bằng chứng nghiệm thu
- **WHEN** kết quả trên tập nghiệm thu đạt ngưỡng đã thống nhất và các kiểm tra bắt buộc đều đạt
- **THEN** báo cáo ghi kết luận đạt, ngưỡng đã áp dụng và kết quả đối chiếu

#### Scenario: Thiếu điều kiện hoặc có tiêu chí không đạt
- **WHEN** chưa có tập đã duyệt, chưa chốt ngưỡng, còn kiểm tra chưa chạy hoặc có tiêu chí không đạt
- **THEN** báo cáo ghi trạng thái tương ứng và nêu điều kiện còn thiếu hoặc tiêu chí không đạt

#### Scenario: Tác vụ coding dùng trích đoạn VRB trong Codex
- **WHEN** tác vụ nghiệm thu dự kiến đưa trích đoạn VRB vào Codex
- **THEN** quyền sử dụng phải được xác nhận trước khi đưa nội dung vào ngữ cảnh
