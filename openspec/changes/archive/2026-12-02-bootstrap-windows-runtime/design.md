# Design

## Context

Repository có tài liệu và OpenSpec. Máy kiểm chứng là Windows x64, RAM 15,4 GiB, có Python 3.12.12 do `uv` quản lý và Python 3.13.14. Dung lượng trống trên ổ dự án E: thay đổi giữa các lần đo. Kiến trúc v6 dùng một process MCP cho mỗi clone, một kho Qdrant Local riêng theo dự án và CPU làm cấu hình ban đầu. Xem [proposal](proposal.md) và [spec project-runtime](specs/project-runtime/spec.md).

## Goals / Non-Goals

**Goals**

- Tách cấu hình, model, storage và MCP để kiểm chứng từng phần trên Windows và tái sử dụng trong các giai đoạn tiếp theo.
- Có thể tái lập môi trường và chạy kiểm tra với kho tạm, fixture cùng revision model đã khóa.

**Non-Goals**

- OAuth và dữ liệu Drive thật, quy tắc chunking, manifest đồng bộ, kiểm tra quyền Drive trong retrieval và Project Eval thuộc các giai đoạn sau.

## Decisions

### Môi trường và dependency

Dùng `uv`, `pyproject.toml` và `uv.lock` để quản lý một môi trường ảo theo clone. Thử resolve cho Python 3.12.12 và 3.13.14, bắt đầu cài và smoke test với bản 3.12.12. Dùng kết quả resolve, import và smoke test để chốt phiên bản. Ưu tiên bản đã có trên máy khi đáp ứng toàn bộ tiêu chí. Chọn bản PyTorch CPU cho baseline. Tách nhóm `dev` và `eval` để kiểm tra được cả profile runtime lẫn môi trường đầy đủ. Cài lại trong môi trường ảo sạch bằng `uv sync --locked` với các nhóm tương ứng. So với danh sách package cài thủ công, lockfile giữ được cả dependency gián tiếp.

Đo dung lượng ổ chứa môi trường ảo, cache `uv` và `HF_HOME` trước khi cài hoặc tải model. Ưu tiên `.venv` theo clone và cache theo người dùng. Nếu ổ dự án thiếu chỗ, đặt môi trường ảo trên ổ còn dung lượng và dùng đường dẫn tuyệt đối tới Python khi chạy MCP. Đặt `HF_HOME` ngoài dữ liệu dự án trước khi import thư viện model.

### Startup và vòng đời kho

Đọc YAML thành cấu hình có kiểu và validate toàn bộ trước khi mở kho hoặc tải model. Giải đường dẫn theo tệp config. Cấu hình mẫu chứa giá trị minh họa cho từng trường và tham chiếu tới credentials local. Xác minh quy tắc Git ignore cho `.venv`, `.env`, config riêng, credentials, dữ liệu local và vị trí Eval nhạy cảm.

Chọn lệnh CLI riêng để khởi tạo Qdrant Local và collection. Việc khởi động MCP chỉ mở kho đã được tạo và kiểm tra schema collection. Báo lỗi riêng cho kho thiếu, schema không tương thích hoặc kho đang được process khác giữ. Việc tự tạo khi mở có thể che khuất sai đường dẫn cấu hình. Dùng một client cho vòng đời server, đóng khi thoát hoặc khi startup thất bại sau lúc mở. Phần JSON manifest và recovery thuộc mục 4 của kế hoạch.

### Smoke test model trên CPU

Khóa model bằng commit revision. Kiểm tra cả hai trên fixture văn bản, ghi nhận kích thước dense, tính hợp lệ của sparse và điểm rerank. Tải từng model theo nhu cầu, tái sử dụng instance đã tải và có thể kiểm tra hai model tuần tự nếu cần giảm RAM đỉnh trên máy pilot. Tách thời gian tải snapshot qua mạng khỏi phép đo cold trên process mới và warm trên process đã load model. Ghi cache, phiên bản và cấu hình máy cùng số đo.

### Qdrant Local và hybrid

Tạo collection có `dense` 1024 chiều dùng Cosine và `sparse`. Fixture dùng vector xác định để kiểm tra xác nhận ghi, persistence sau reopen, filter payload và thứ hạng hybrid. Fixture cần một point bị filter loại và point xuất hiện ở cả hai nhánh để quan sát fusion. Thử API hybrid của phiên bản Qdrant Local đã khóa. Nếu API không đáp ứng hành vi đã spec, truy vấn dense và sparse riêng với cùng filter rồi hợp nhất bằng RRF. Kiểm tra tranh chấp bằng process thứ hai, sau đó thử mở lại khi process giữ kho đã đóng.

### MCP stdio

Dùng entrypoint `python -m business_rag.mcp_server --config <path>` theo kiến trúc v6. Smoke test dùng MCP client khởi chạy subprocess với command và args riêng. Từ PowerShell, kiểm tra Python tuyệt đối của môi trường ảo, config trong đường dẫn có khoảng trắng và dấu tiếng Việt, handshake và một phản hồi sau khởi tạo. Có thể dùng lời gọi liệt kê tool để xác nhận transport ngay cả khi bộ tool nghiệp vụ chưa được triển khai. Ghi log có cấu trúc vào stderr hoặc tệp theo cấu hình từ lúc startup. Fixture MCP dùng kho test riêng để lỗi transport có thể được chẩn đoán độc lập với model và mạng.

## Risks / Trade-offs

- Dependency có thể resolve nhưng lỗi import hoặc chạy trên Windows → Xác nhận cả hai lớp trước khi khóa và chạy lại từ môi trường ảo sạch.
- Cache nằm khác ổ với môi trường hoặc không đủ chỗ để giữ cả hai model → Ghi số đo theo từng ổ, tính cả dung lượng cài và tải tạm, chọn đường dẫn trước khi bắt đầu.
- Smoke test CPU có thể chậm trên máy pilot → Ghi cold/warm và RAM thực tế, dùng số đo này làm đầu vào cho benchmark ở giai đoạn Eval.
- Qdrant Local có thể khác kỳ vọng khi filter hoặc fusion → So sánh kết quả fixture với thứ hạng mong đợi và xác nhận đường fallback nếu cần.

## Migration Plan

Thiết lập trên clone Windows từ lockfile, sao chép config mẫu, khởi tạo kho fixture riêng rồi chạy kiểm tra môi trường, model, storage và MCP. Dự án chưa có kho ứng dụng cần migrate. Khi retry, dùng môi trường ảo hoặc kho fixture mới để giữ lại kết quả chẩn đoán của lần chạy trước.
