# project-runtime Specification

## Purpose

Cho phép người vận hành cài lại Business RAG trên Windows và kiểm chứng model, kho vector cục bộ và kết nối MCP bằng dữ liệu mẫu.

## Requirements

### Requirement: Cài đặt tái lập trên Windows
Bộ cài dự án SHALL tái lập được môi trường Windows x64 từ lockfile với phiên bản Python đã kiểm chứng và cung cấp revision cố định của hai model.

#### Scenario: Cài từ môi trường sạch
- **WHEN** người vận hành cài dự án trong môi trường ảo mới từ lockfile
- **THEN** bộ kiểm tra khởi tạo xác nhận được các dependency runtime và dev/eval đã khai báo
- **AND** bộ kiểm tra model có thể tải và dùng đúng hai revision đã khóa

#### Scenario: Kiểm tra tệp cục bộ trước khi commit
- **WHEN** người vận hành tạo môi trường ảo, cấu hình riêng, credentials, tệp môi trường hoặc dữ liệu cục bộ theo quy ước của dự án
- **THEN** Git bỏ qua các tệp đó, bao gồm dữ liệu Eval nhạy cảm ở vị trí dành riêng
- **AND** cấu hình mẫu và fixture vẫn có thể được quản lý trong Git

### Requirement: Xác thực cấu hình khi khởi động
Runtime SHALL yêu cầu cấu hình hợp lệ cho project, root folder, kho vector và trạng thái, collection, chính sách ACL, device, revision model, batch size, timeout và Top K. Mọi đường dẫn tương đối trong cấu hình SHALL được giải từ thư mục chứa tệp cấu hình.

#### Scenario: Chạy từ thư mục làm việc khác
- **WHEN** cấu hình hợp lệ chứa đường dẫn lưu trữ tương đối và launcher chạy từ một thư mục khác
- **THEN** runtime vẫn dùng đường dẫn tính từ thư mục chứa cấu hình

#### Scenario: Cấu hình thiếu hoặc không hợp lệ
- **WHEN** trường bắt buộc bị thiếu hoặc tham số cấu hình nằm ngoài miền giá trị hợp lệ
- **THEN** khởi động thất bại với thông báo chỉ rõ trường lỗi trước khi tạo kho hoặc tải model

### Requirement: Khởi tạo kho có chủ đích
Runtime SHALL chỉ tạo kho mới qua thao tác khởi tạo rõ ràng. Cache tải model SHALL nằm ngoài thư mục dữ liệu dự án.

#### Scenario: Mở một kho chưa được khởi tạo
- **WHEN** người vận hành khởi động runtime với cấu hình hợp lệ trỏ đến kho chưa tồn tại
- **THEN** runtime báo kho cần khởi tạo và không tự tạo kho

#### Scenario: Khởi tạo kho và dùng cache model
- **WHEN** người vận hành khởi tạo kho bằng thao tác dành riêng và chạy kiểm tra model với cache đã cấu hình
- **THEN** kho được tạo tại vị trí lưu trữ trong cấu hình và model được tải vào cache ngoài thư mục dữ liệu dự án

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

### Requirement: Lưu và truy vấn vector cục bộ
Kho vector cục bộ SHALL hỗ trợ named vectors `dense` dùng Cosine và `sparse`, xác nhận ghi, mở lại dữ liệu đã lưu, lọc theo payload và hợp nhất thứ hạng dense/sparse bằng RRF.

#### Scenario: Ghi và tìm lại fixture sau khi mở lại kho
- **WHEN** bộ kiểm tra ghi các point mẫu vào collection, nhận xác nhận ghi rồi đóng và mở lại kho
- **THEN** truy vấn hybrid trả kết quả đã hợp nhất theo RRF và chỉ chứa point phù hợp filter

### Requirement: Sở hữu độc quyền đường dẫn kho
Runtime SHALL chỉ cho phép một process mở cùng một đường dẫn kho tại một thời điểm và báo rõ khi đường dẫn đang được sử dụng.

#### Scenario: Hai process mở cùng một kho
- **WHEN** process thứ hai cố mở kho đang do process thứ nhất giữ
- **THEN** process thứ hai nhận lỗi kho đang được sử dụng và có thể mở lại sau khi process thứ nhất đóng kho

### Requirement: Giao tiếp MCP stdio trên Windows
Runtime SHALL thiết lập được phiên MCP stdio từ PowerShell bằng đường dẫn tuyệt đối tới Python của môi trường ảo. Stdout SHALL dành riêng cho giao thức MCP và log có cấu trúc SHALL đi tới stderr hoặc tệp log đã cấu hình.

#### Scenario: Khởi động từ đường dẫn có khoảng trắng và dấu tiếng Việt
- **WHEN** client MCP khởi chạy entrypoint với đường dẫn Python tuyệt đối và đường dẫn cấu hình có khoảng trắng và dấu tiếng Việt bằng fixture
- **THEN** client hoàn tất khởi tạo phiên MCP và nhận ít nhất một phản hồi giao thức hợp lệ sau khởi tạo
- **AND** client không nhận dòng log trong stdout
