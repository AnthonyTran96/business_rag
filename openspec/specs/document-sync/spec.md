# document-sync Specification

## Purpose

Đồng bộ tài liệu Drive theo yêu cầu vào index cục bộ của dự án. Đối chiếu thay đổi theo từng tệp, phục hồi sau gián đoạn và báo mức độ hoàn tất của lần chạy.

## Requirements

### Requirement: Đồng bộ theo yêu cầu trong phạm vi cố định

Dịch vụ SHALL chỉ thực hiện sync khi được gọi và dùng phạm vi nguồn trong cấu hình dự án. Dịch vụ SHALL kiểm tra tính nhất quán của manifest và collection trước khi áp dụng thay đổi mới.

#### Scenario: Đồng bộ lần đầu
- **WHEN** lần sync đầu chạy trên kho đã khởi tạo và nguồn quét thành công
- **THEN** dịch vụ lập chỉ mục tài liệu thuộc phạm vi và định dạng được cấu hình
- **AND** tài liệu ngoài phạm vi không được lập chỉ mục

#### Scenario: Lần chạy lại không có thay đổi
- **WHEN** nguồn, metadata và pipeline giữ nguyên sau một lần sync thành công
- **THEN** dịch vụ trả `up_to_date` và `embedded_chunks=0`
- **AND** không gọi chuẩn hóa, embedding, reranking hoặc ghi point

### Requirement: Áp dụng thay đổi theo từng tệp

Dịch vụ SHALL xử lý embedding theo batch cho tài liệu mới hoặc nội dung thay đổi. Khi nội dung embedding và tập chunk giữ nguyên, dịch vụ SHALL chỉ cập nhật payload cho thay đổi metadata hoặc ACL. Thao tác với point SHALL cho phép chạy lại an toàn.

#### Scenario: Tệp thay đổi nội dung
- **WHEN** nội dung một tệp thay đổi còn các tệp khác giữ nguyên
- **THEN** dịch vụ ghi point mới hoặc đã thay đổi của tệp đó và giữ nguyên các tệp còn lại
- **AND** dịch vụ có thể embed lại các chunk của riêng tệp thay đổi

#### Scenario: Chỉ metadata hoặc ACL thay đổi
- **WHEN** tên, URL, phiên bản nghiệp vụ hoặc ACL thay đổi nhưng nội dung embedding và tập chunk giữ nguyên
- **THEN** payload phản ánh thay đổi và các vector đã lưu được giữ nguyên
- **AND** dịch vụ không gọi embedding cho tệp đó

#### Scenario: Tệp rút ngắn hoặc thay đổi cách chia đoạn
- **WHEN** lần xử lý mới tạo tập point ID khác cho một tệp
- **THEN** sau khi chốt tệp, index chứa đúng tập point đích và không còn point dư của tệp đó

### Requirement: Xác minh trước khi loại tệp

Dịch vụ SHALL chỉ loại point sau khi quét đầy đủ và có bằng chứng xác nhận tệp đã ra khỏi phạm vi, bị xóa hoặc bị thu hồi quyền đọc. Khi dữ liệu nguồn chưa đủ để kết luận, dịch vụ SHALL giữ trạng thái bất định và báo nguyên nhân.

#### Scenario: Tệp được xác nhận đã rời phạm vi
- **WHEN** lần quét đầy đủ và kết quả kiểm tra nguồn xác nhận tệp đã chuyển ra ngoài, bị xóa hoặc quyền đọc đã bị thu hồi
- **THEN** các point tương ứng bị xóa hoặc vô hiệu hóa và manifest ghi nhận việc loại tệp

#### Scenario: Quét thiếu hoặc lỗi quyền chưa rõ
- **WHEN** Drive lỗi giữa các trang, phạm vi gốc chưa xác minh được hoặc tệp vắng mặt chỉ trả lỗi truy cập chưa đủ để kết luận
- **THEN** dịch vụ không loại point của tệp dựa trên kết quả đó
- **AND** báo lần sync chưa hoàn tất và giữ trạng thái đã chốt của tệp

### Requirement: Phục hồi trước khi chốt kết quả sync

Dịch vụ SHALL xử lý pending trước khi áp dụng thay đổi mới hoặc báo `up_to_date`. Phục hồi SHALL đối chiếu point thực tế theo dự án và tệp với trạng thái pending để chốt một phiên bản nhất quán hoặc báo lỗi có thể hành động.

#### Scenario: Gián đoạn trước khi ghi Qdrant
- **WHEN** lần sync trước đã ghi pending và dừng trước khi sửa point
- **THEN** lần chạy lại xác minh trạng thái thực tế rồi hoàn tất hoặc phục hồi tệp mà không nhân đôi point

#### Scenario: Gián đoạn sau khi ghi một phần hoặc toàn bộ point
- **WHEN** lần sync trước dừng sau khi sửa một phần hoặc toàn bộ point và chưa chốt manifest
- **THEN** lần chạy lại đối chiếu các point, hoàn tất hoặc phục hồi dữ liệu nhất quán và chốt manifest
- **AND** nếu chưa thể phục hồi, pending vẫn còn và dịch vụ báo lỗi thay vì báo `up_to_date`

### Requirement: Báo kết quả và dấu thời gian đồng bộ

Dịch vụ SHALL trả `updated`, `up_to_date`, `partial_failure`, `failed` hoặc `in_progress` kèm số đếm, mốc thời gian và lỗi có thể hành động khi có. Dịch vụ SHALL ghi `last_checked_at` cho lần kiểm tra và chỉ cập nhật `last_success_at` khi toàn bộ lần sync thành công.

#### Scenario: Có tệp thành công và có tệp lỗi
- **WHEN** lần sync hoàn tất được thay đổi của một số tệp nhưng gặp lỗi với tệp khác
- **THEN** kết quả là `partial_failure`, các tệp thành công được chốt riêng và từng tệp lỗi có nguyên nhân
- **AND** trạng thái thành công trước đó của các tệp lỗi và `last_success_at` cấp phạm vi được giữ lại

#### Scenario: Lần chạy thành công sau lỗi
- **WHEN** lần chạy lại xử lý xong các thay đổi đã xác minh và không còn lỗi hoặc pending
- **THEN** kết quả là `updated` nếu có thay đổi hoặc `up_to_date` nếu không có thay đổi
- **AND** trạng thái phản ánh lần kiểm tra vừa hoàn tất và `last_success_at` tiến tới lần sync thành công này

### Requirement: Đồng bộ lại tệp khi pipeline định dạng thay đổi

Nếu binding toàn kho còn hợp lệ, dịch vụ SHALL xử lý lại từng tệp có fingerprint định dạng thay đổi ngay cả khi phiên bản Drive giữ nguyên. Dịch vụ SHALL giữ cơ chế phục hồi và chỉ chốt fingerprint mới sau khi xác minh kết quả.

#### Scenario: Nâng cấp Word với nội dung giữ nguyên
- **WHEN** phiên bản Word thay đổi, .doc cho cùng đoạn và payload, các tệp còn lại không đổi
- **THEN** chỉ tệp .doc được tải và xử lý lại, manifest ghi fingerprint mới mà không ghi point hoặc tạo embedding
- **AND** lần sync kế tiếp báo up_to_date

#### Scenario: Nội dung mới hoặc xử lý thất bại
- **WHEN** bộ xử lý mới thay đổi nội dung một tệp và không đọc được tệp khác
- **THEN** dịch vụ cập nhật point của tệp thành công và giữ trạng thái cũ của tệp lỗi để thử lại
- **AND** dịch vụ báo partial_failure và giữ mốc thành công trước đó
