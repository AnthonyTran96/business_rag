# Tasks

## 1. Môi trường Windows và cấu trúc dự án

- [x] 1.1 Kiểm kê Python, RAM, dung lượng từng ổ và GPU/CUDA nếu có. Ghi vị trí dự kiến của môi trường ảo, cache `uv` và `HF_HOME` cùng dung lượng khả dụng trước khi cài dependency hoặc tải model.
- [x] 1.2 Tạo `pyproject.toml`, package `src/business_rag/`, `tests/`, `evaluation/` và `.gitignore`. Xác nhận package import được sau khi cài và dùng `git check-ignore` để kiểm tra môi trường ảo, cấu hình riêng, `.env`, credentials, dữ liệu cục bộ và dữ liệu Eval nhạy cảm. Xác nhận cấu hình mẫu và fixture vẫn có thể được theo dõi.
- [x] 1.3 Thử resolve Python 3.12.12 và 3.13.14. Kiểm tra cài và chạy tối thiểu Docling, PyTorch CPU, FlagEmbedding, `qdrant-client`, Drive/Docs API client, MCP SDK, `filelock`, Pytest và ranx. Ghi kết quả tương thích, phiên bản Python chọn dùng và tách nhóm runtime, dev, eval trong `uv.lock`.

## 2. Cấu hình và khởi tạo kho

- [x] 2.1 Tạo `config.example.yaml` và bộ đọc cấu hình có kiểu cho project, nguồn, storage, ACL, model, batch size, timeout, Top K và log. Chạy test để xác nhận cấu hình thiếu hoặc sai báo đúng trường trước khi mở kho hay tải model và đường dẫn tương đối được tính từ thư mục config khi working directory thay đổi.
- [x] 2.2 Triển khai lệnh khởi tạo kho riêng và luồng mở kho đã tạo. Kiểm tra named vectors `dense` 1024 chiều Cosine và `sparse`, từ chối mở khi kho thiếu hoặc schema sai, và xác nhận client được đóng khi thoát hoặc startup thất bại. Ghi lệnh PowerShell để tái hiện thao tác với kho fixture.
- [x] 2.3 Chạy fixture Qdrant Local để xác nhận ghi, persistence khi mở lại, lọc payload trước fusion và thứ hạng RRF. Nếu API hybrid local không đạt kết quả mong đợi, triển khai truy vấn hai nhánh với cùng filter và xác minh RRF trên cùng fixture.
- [x] 2.4 Kiểm thử bằng hai process dùng cùng đường dẫn Qdrant. Xác nhận process thứ hai nhận lỗi kho đang được sử dụng và mở được sau khi process đầu đóng client.

## 3. Kiểm chứng model trên CPU

- [x] 3.1 Khóa commit revision của BGE-M3 và BGE reranker trong cấu hình mẫu. Cấu hình `HF_HOME` ngoài dữ liệu dự án trước khi import thư viện model, tải model theo nhu cầu và kiểm tra snapshot được dùng khớp revision.
- [x] 3.2 Chạy smoke test trên fixture văn bản. Xác nhận embedding có 1024 giá trị dense hữu hạn và các cặp token ID, trọng số sparse hợp lệ, reranker trả điểm hữu hạn và model đã load được tái sử dụng. Ghi CPU, RAM, phiên bản, trạng thái cache, thời gian tải qua mạng, cold start và warm run cùng lệnh có thể chạy lại.

## 4. MCP stdio trên Windows

- [x] 4.1 Kết nối cấu hình và vòng đời kho với entrypoint `python -m business_rag.mcp_server --config <path>`. Kiểm tra lỗi startup và xác nhận log có cấu trúc xuất sang stderr hoặc tệp theo cấu hình.
- [x] 4.2 Chạy MCP client từ PowerShell với đường dẫn Python tuyệt đối của môi trường ảo và config fixture ở đường dẫn có khoảng trắng và dấu tiếng Việt. Xác nhận handshake, một phản hồi hợp lệ sau khởi tạo và stdout chỉ chứa giao thức. Ghi lệnh chạy cùng kết quả.

## 5. Kiểm chứng tích hợp

- [x] 5.1 Tạo môi trường ảo sạch trên Windows, cài runtime từ `uv.lock` bằng `uv sync --locked` rồi cài các nhóm dev/eval từ cùng lockfile. Chạy lại bộ kiểm tra model, Qdrant Local và MCP bằng fixture, xác nhận lockfile giữ nguyên và ghi kết quả thực tế vào `docs/PROJECT_STATUS.md`.

## Workflow follow-up

- Chạy OpenSpec verify sau apply. Xử lý phát hiện nghiêm trọng và xác minh lại trước khi archive.
- Nếu chọn đồng bộ spec, hoàn tất và kiểm tra đồng bộ trước khi archive.
