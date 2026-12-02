# Design

## Context

Xem [proposal mục 8](proposal.md). Qdrant Local lưu collection trên đĩa, còn JSON manifest lưu trạng thái sync theo phạm vi. Khi mở kho, runtime đối chiếu định danh index, project, thư mục nguồn, collection và fingerprint pipeline giữa cấu hình, manifest và metadata Qdrant. Mỗi đường dẫn Qdrant chỉ có một tiến trình sở hữu tại một thời điểm. Cấu hình giải đường dẫn tương đối từ thư mục chứa tệp YAML.

## Goals / Non-Goals

**Mục tiêu**

- Có quy trình PowerShell có thể lặp lại trên clone sạch, với kết quả kiểm tra cụ thể sau từng bước.
- Kiểm chứng cặp kho đã sao lưu có thể phục hồi, kho mới có thể dựng riêng và cấu hình cũ vẫn có thể mở lại.
- Đối chiếu cách ly dự án qua cả MCP stdio và báo cáo Project Eval.

**Ngoài phạm vi**

- Dịch vụ sao lưu định kỳ, đồng bộ giữa máy và thay đổi giao diện runtime.

## Decisions

### Sao lưu và phục hồi theo cặp

1. Chọn cấu hình nguồn và ghi lại project ID, collection, đường dẫn tuyệt đối của kho và manifest. Lấy trạng thái sync đã chốt và một mẫu dẫn chứng có document ID, section ID, revision, URL và vị trí để đối chiếu. Nếu scope còn pending, chạy sync để phục hồi rồi kiểm tra lại trạng thái trước khi sao lưu.
2. Thoát MCP client và chờ tiến trình giữ kho kết thúc. Đóng Eval hoặc tiến trình khác đang dùng cùng kho. Sao chép toàn bộ thư mục Qdrant và tệp manifest tương ứng bằng PowerShell vào một thư mục sao lưu mới. Ghi nguồn gốc cặp và commit của ứng dụng, kiểm tra danh sách tệp và SHA-256 của dữ liệu trước khi xác nhận bản sao hoàn chỉnh. Bản sao chỉ chứa cặp dữ liệu và ghi nhận vận hành cần thiết. OAuth client và token dùng đường dẫn riêng đã cấp quyền.
3. Phục hồi cả hai thành phần vào đường dẫn mới và dùng một bản cấu hình trỏ tới hai đường dẫn đó. Giữ project, nguồn, collection và pipeline tương thích với bản sao. Dùng launcher thông thường để kiểm tra trạng thái và đọc lại dẫn chứng trước lần sync đầu trên bản phục hồi. Với nguồn mẫu bất biến, xác nhận `up_to_date` và `embedded_chunks=0`. Sau đó mở một cặp ghép từ hai index khác nhau trong kho thử và xác nhận runtime báo bất nhất, chặn evidence.

Hai bản sao ở đường dẫn mới cho phép kiểm chứng phục hồi và kiểm tra cặp ghép trước khi chuyển cấu hình vận hành. Lời gọi sync sau khi restore dùng quyền Drive hiện hành và có thể phát hiện thay đổi phát sinh sau thời điểm backup.

### Rebuild và chuyển cấu hình

Tạo cấu hình mới với cả hai đường dẫn chưa được sử dụng và thay đổi phạm vi hoặc pipeline cần áp dụng. Dùng `init_storage`, sync rồi kiểm tra số đếm, trạng thái, dẫn chứng và Project Eval phù hợp. Diễn tập thay đổi phạm vi trên fixture để tái lập kiểm tra binding với cấu hình cũ và chứng minh kho mới được tạo từ nguồn. Khi đạt tiêu chí, đổi đường dẫn cấu hình trong MCP client. Khi cần quay lại, đóng tiến trình rồi trỏ client về cấu hình và cặp kho cũ.

### Diễn tập hai clone

- Tạo hai clone ở thư mục tách biệt, cài môi trường ảo riêng từ lockfile. Mỗi clone dùng project ID, root nguồn mẫu, tài liệu và dấu hiệu truy vấn riêng. Tạo cấu hình với đường dẫn credentials, token, Qdrant, manifest, dataset và báo cáo riêng. Có thể dùng chung cache model.
- Qua MCP stdio, xác nhận sync đầu và sync no-op của từng clone, mở đồng thời hai process giữ hai kho, truy vấn dấu hiệu riêng, thử gọi sai project và thử đọc section của clone kia. Đối chiếu document ID, URL, point ID và binding. Tách dữ liệu mẫu theo nguồn trước khi sync để phép kiểm tra phát hiện được cấu hình trỏ nhầm.
- Tái sử dụng transport và model fixture khi chạy kiểm tra cách ly. Với Project Eval, dùng runner hiện có trên kho đã sync sau khi đóng MCP tương ứng, truyền các phụ thuộc fixture qua điểm tiêm của runner. Tạo dataset riêng với nhãn theo section, xác nhận project ID, phiên bản dataset, fingerprint nguồn/index và dẫn chứng kỳ vọng của từng báo cáo. Các tệp credentials fixture chỉ minh họa cấu hình đường dẫn. Kiểm chứng OAuth thật cho VRB lấy từ đợt nghiệm thu mục 7. Khi nhân bản dự án thật, chạy `drive_auth` và xác nhận quyền của tài khoản trên nguồn mới, duyệt Golden Dataset riêng rồi chạy Project Eval trước khi chốt cấu hình.

### Tài liệu và kết quả bàn giao

Mở rộng [hướng dẫn Windows](../../../../docs/windows-runtime.md) với luồng từ clone sạch đến kết quả MCP và Eval, ví dụ PowerShell cho backup/restore và rebuild, cùng bảng tra trạng thái và cách xử lý theo tín hiệu quan sát được. Liên kết [hướng dẫn Drive](../../../../docs/drive-ingestion.md) cho OAuth và parser, sửa mục mapping cũ để phản ánh luồng hiện hành. Giữ ví dụ VRB ở phạm vi pilot, ghi rõ chế độ retrieval và ngưỡng thuộc từng dự án. Ghi lệnh đã chạy, kết quả kiểm tra và giới hạn của fixture trong hồ sơ bàn giao. Lưu dữ liệu và báo cáo nghiệp vụ ngoài Git.

## Risks / Trade-offs

- **Sao chép lúc tiến trình còn ghi** → Dừng các tiến trình sở hữu kho, xác nhận trạng thái đã chốt và kiểm tra cặp được phục hồi trước khi sử dụng.
- **Nhầm scope hoặc ghép sai dữ liệu khi restore** → Giữ thông tin nhận dạng của cặp, dùng đích riêng và kiểm tra binding trước sync.
- **Nguồn thay đổi hoặc mất quyền sau thời điểm sao lưu** → Đọc lại trạng thái và dẫn chứng qua runtime áp dụng quyền hiện hành. Kiểm chứng no-op bằng nguồn mẫu bất biến.
- **Fixture dùng chung định danh ở hai clone** → Dùng tài liệu, URL, câu truy vấn và nhãn riêng để nhận ra truy vấn nhầm nguồn, đối chiếu báo cáo theo từng project.
- **Ổ đĩa thiếu chỗ cho hai môi trường, cache và kho thử** → Kiểm tra dung lượng trước khi tạo clone, dùng chung cache model và chọn vị trí kho thử đủ chỗ.
