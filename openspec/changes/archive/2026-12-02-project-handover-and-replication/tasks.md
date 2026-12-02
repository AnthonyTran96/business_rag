# Tasks

## 1. Môi trường và hướng dẫn vận hành Windows

- [x] 1.1 Tạo hai clone thử độc lập trên Windows với Python và môi trường ảo riêng cài từ `uv.lock`. Viết các bước clone, cài đặt và tạo cấu hình trong `docs/windows-runtime.md`. Kiểm tra cả hai môi trường chạy được các điểm vào đã khóa và lệnh cài đặt giữ nguyên lockfile.
- [x] 1.2 Hoàn thiện hướng dẫn OAuth, parser, model cache, cấu hình Codex MCP, sync và tra cứu. Đối chiếu các lệnh với CLI hiện hành, bỏ hướng dẫn mapping đã lỗi thời trong `docs/drive-ingestion.md` và kiểm chứng luồng fixture gọi đủ năm tool. Đối chiếu bảng chẩn đoán với phản hồi thực tế hoặc kiểm thử hiện có cho lỗi Drive, model download, parser, storage lock và pending. Ghi cách đọc số file/chunk, latency và trạng thái sync.

## 2. Sao lưu, phục hồi và dựng lại

- [x] 2.1 Ghi quy trình PowerShell dừng tiến trình, sao lưu thư mục Qdrant và JSON manifest của cùng một kho, lưu thông tin nhận dạng và kiểm tra danh sách tệp cùng SHA-256. Chạy các bước trên kho fixture đã sync và đóng. Đối chiếu bằng chứng xác nhận bản sao đầy đủ.
- [x] 2.2 Ghi và chạy các bước phục hồi sang đường dẫn mới với cấu hình tương thích. Đối chiếu document ID, section ID, revision, URL và vị trí dẫn chứng trước sync. Xác nhận nguồn mẫu bất biến cho `up_to_date` với `embedded_chunks=0`. Thử cặp ghép từ hai index trên kho thử và kiểm tra runtime báo bất nhất, chặn evidence.
- [x] 2.3 Ghi và diễn tập rebuild khi đổi phạm vi. Xác nhận cấu hình mới bị từ chối khi trỏ vào cặp cũ do binding không tương thích, sau đó khởi tạo và sync thành công ở hai đường dẫn mới. Đối chiếu số đếm, dẫn chứng và Project Eval trên kho dựng lại. Trỏ client về cấu hình cũ và kiểm tra vẫn đọc được dẫn chứng ban đầu.

## 3. Nhân bản và Project Eval

- [x] 3.1 Chuẩn bị dữ liệu mẫu với project ID, root nguồn, tài liệu, dấu hiệu truy vấn và đường dẫn thông tin xác thực riêng cho hai clone. Ghi hướng dẫn đặt riêng config, credentials, token, Qdrant, manifest, dataset và report. Đối chiếu đường dẫn đã resolve từ từng YAML và dùng `git check-ignore` để kiểm tra các tệp cục bộ nhạy cảm.
- [x] 3.2 Mở đồng thời hai MCP server bằng Python của từng clone. Kiểm chứng sync đầu và sync no-op, truy vấn dấu hiệu riêng, từ chối project sai và chặn đọc section của clone kia. Đối chiếu document ID, URL, point ID và binding của từng kho với fixture tương ứng.
- [x] 3.3 Chạy Project Eval trên kho đã sync của từng clone với dataset riêng sau khi đóng MCP. Đối chiếu project ID, phiên bản dataset, fingerprint nguồn/index và các dẫn chứng được gắn nhãn trong báo cáo. Ghi hướng dẫn cho dự án thật về cấp lại OAuth, duyệt Golden Dataset, chạy Eval theo baseline của template và chốt cấu hình theo ngưỡng của dự án. Ghi rõ phạm vi kiểm chứng của fixture.

## 4. Kiểm chứng bàn giao

- [x] 4.1 Rà soát hướng dẫn như người vận hành từ clone sạch và đối chiếu toàn bộ mục 8 trong `docs/PLAN.md` với kết quả diễn tập. Ghi lệnh, kết quả và giới hạn kiểm chứng vào hồ sơ bàn giao. Đánh dấu từng tiêu chí trong kế hoạch khi có bằng chứng tương ứng và cập nhật `docs/PROJECT_STATUS.md`.
- [x] 4.2 Chạy hồi quy Windows cho các điểm vào dùng trong bàn giao gồm cấu hình, lưu trữ, sync, MCP và Eval. Ghi số test qua, bỏ qua hoặc lỗi. Xác nhận change và các spec chính qua kiểm tra OpenSpec strict.

## Workflow follow-up

- Verify change theo Exploratory workflow, xử lý phát hiện nghiêm trọng và kiểm tra lại nếu có.
- Lưu trữ sau khi Verify đạt và kiểm tra trạng thái change sau khi lưu trữ.
