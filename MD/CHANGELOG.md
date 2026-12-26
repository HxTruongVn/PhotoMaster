# Lịch sử phiên bản

[Trang tài liệu](README.md) · [Việc cần kiểm tra](TODO.md)

## Chưa phát hành

- Dùng bộ SVG theo chủ đề trên thanh công cụ 36 px, hiển thị phím tắt khi rê chuột và đổi thuộc tính theo công cụ. Bổ sung Bàn tay (H), Thu phóng (Z), ánh xạ trong Icon/icons.json và ảnh dự phòng cho Setup.

- Chỉnh vùng trực tiếp trên ảnh, chọn bộ phận bằng một cú bấm, tách vùng bảo vệ và xem thử trước khi tạo lớp. Chỉnh vùng và Sửa mask nền dùng chung Lasso, đa giác, chọn màu, quét nhanh, chỉnh biên và phím tắt.

- Bridge 4.3.5 · R3 gom thao tác mở và hiện app, đưa tùy chọn vào Cài đặt và hỗ trợ, thêm tiến trình và nút dừng. Cập nhật theo sự kiện khi trở về app, hỗ trợ chế độ thủ công, xem nhanh RGB và sửa mask hai chiều trên bản sao.

- `fix(bridge)` Panel 4.3.5 · R2 gọi ứng dụng ngay khi bấm Kết nối lại lúc chưa kết nối. Giữ lỗi mở tệp trên panel và báo khi ứng dụng chưa phản hồi sau 10 giây.

- `fix(keys)` Shift+F2 gọi Photo Master trong Photoshop trên Windows. F2 giữ lệnh xuất. Nút Mở Photo Master trên Bridge chỉ gọi cửa sổ. Giữ Shift khi đóng để tắt cả tiến trình chờ phím.

- `fix(bridge)` Kết nối lại có thể mở lại ứng dụng đã chọn khi Photoshop vẫn chạy. Kiểm tra phản hồi trước khi gửi F2 và bỏ lệnh xuất nếu phải mở lại ứng dụng.

- `feat(caf)` Đánh dấu vùng thiếu bằng màu cam khi căn khung. Thêm Dựng thử (Ctrl+P) cho cả hai chế độ. F2 dùng lại kết quả phù hợp trên ảnh đơn. Cập nhật Bridge để giữ được phần bù từ Photoshop.

- `feat(ui)` Gộp thanh ảnh nguồn và thương hiệu, đưa phiên chỉnh sửa vào menu ⋯, thêm thông tin ảnh, phím tắt và gợi ý khi rê chuột. Đưa hoàn tác xuống dưới ảnh và ứng dụng ngoài về cạnh Xuất ảnh.

- `refactor(repo)` Đưa Setup, hai tệp chạy và Bridge 4.3.5 lên gốc, loại bản 2.2.0 khỏi cây hiện hành. Xem [hướng dẫn chuyển thư mục](../README.md) và [tài liệu ngoại tuyến](../docs/USAGE.md).

- `feat(ui)` Gom công cụ vào năm nhóm có thể thu gọn, nhớ độ rộng bảng và thay menu Nâng cao bằng nút trong từng nhóm. Cho nhập mức chỉnh chân dung, nhấp đúp để đặt lại từng thanh và đặt lại khung riêng với màu.

- [`3aba372`](https://github.com/HxTruongVn/PhotoMaster/commit/3aba3724929aa5323f4372f14b1311dde523821a) `docs(md)` Tập trung năm tài liệu trong `MD/` và liên kết từ trang chủ.
- [`c179720`](https://github.com/HxTruongVn/PhotoMaster/commit/c17972050332a37b32857c69e4cbc612003c7e0b) `docs(readme)` Ghi lại lịch sử từ 2.0.0 đến 4.3.5.

## Nhật ký phát triển

Các tiêu đề dưới đây được viết lại từ trao đổi phát triển và tài liệu từng bản, mới nhất ở trên. Một phiên bản có thể gồm nhiều thay đổi được đưa lên GitHub cùng đợt. Chỉ mã SHA có liên kết mới đại diện cho commit Git đã đối chiếu. Cột cuối ghi lý do và hành vi cần chú ý. Những tình huống còn cần thử trên máy thật được theo dõi trong [TODO](TODO.md).

### 4.3.x · Bù vùng thiếu và kết nối Photoshop

| Bản | Thay đổi | Bối cảnh và tác động |
|---|---|---|
| 4.3.5 [`d43fa96`](https://github.com/HxTruongVn/PhotoMaster/commit/d43fa96c99020447f4ee82992c94b2122eeab2ac) | `fix(bridge)` Kết nối lại khi mở lại Photo Master | Trước đây có lúc phải khởi động lại Photoshop. Bridge thử nối lại và app nhả khóa khởi động Windows ngay cả khi tác vụ cũ còn dọn dẹp. [PM001](TODO.md) |
| 4.3.4 | `fix(preview)` Tiếp tục dựng sau khi nạp ảnh từ PS | Nút **Xem bằng PS** có thể dừng ở bước lấy ảnh. Giới hạn chờ dựng 45 giây sau khi nạp, giữ ảnh cũ và ghi lỗi. Giới hạn này không áp dụng cho F2. |
| 4.3.3 | `refactor(caf)` Đưa tùy chọn CAF lên giao diện chính | Bỏ cửa sổ riêng. Chọn bộ xử lý, Overlap và Feather ngay khi căn khung. Photoshop thực hiện Content-Aware Fill trong lượt dựng cuối và tạo lớp `PM · CAF`. |
| 4.3.2 | `fix(cancel)` Giới hạn thời gian chờ khi dừng hoặc đóng | Cửa sổ từng kẹt ở “Đang dừng” sau khi mất kết nối. Bỏ qua kết quả đến muộn của tác vụ đã hủy. Cần thử cả trường hợp đóng PS giữa chừng. |
| 4.3.1 | `fix(caf)` Bù mép theo khung hiện tại cả khi tách nền | Xem nhanh dùng màu mép để ước lượng vùng thiếu khi kéo thanh trượt. F2 dùng bộ xử lý đã chọn. Kiểm tra viền vai trên ảnh xuất. |
| 4.3.0 | `feat(caf)` Bù phần khung vượt ngoài ảnh gốc | Dùng mặt nạ vùng thiếu. Thêm Telea, PatchMatch và Big-LaMa, độ lấn vào ảnh gốc (Overlap) và độ mềm đường ghép (Feather). |

### 4.0–4.2 · Chỉnh chân dung, cài đặt và xuất ảnh

| Bản | Thay đổi | Bối cảnh và tác động |
|---|---|---|
| 4.2.0 | `feat(matting)` Phối hợp mô hình tách nền ở bản độc lập | Cải thiện viền áo và giảm ám màu phông. Hiển thị số đo dùng để chỉnh chân dung. |
| 4.1.8 | `feat(delivery)` Dùng chung nơi lưu và mở rộng ứng dụng ngoài | Photoshop xuất `26-9h5m8.jpg`, bản độc lập thêm `T` thành `26-9h5m8T.jpg`. Có thể đăng ký ứng dụng bất kỳ dạng `.py`, `.pyw` hoặc `.exe`. |
| 4.1.7 | `refactor(print)` Tách xếp giấy và in khỏi Photo Master | Tách công đoạn dự kiến giao cho Crop_print. Bản 4.1.8 mở rộng cách chuyển ảnh cho ứng dụng khác. |
| 4.1.6 | `feat(window)` Cho phép kéo đổi kích thước và ghép cửa sổ vào cạnh màn hình | Khắc phục hạn chế khi làm việc cạnh Photoshop. Bổ sung căn đỉnh tóc, MODNet, kích thước in theo mm và giới hạn dung lượng JPEG. |
| 4.1.5 | `refactor(rules)` Tách quy tắc phân tích khỏi bước thực thi | Đưa quy tắc đo sáng da, màu da và sáng tóc vào JSON. Python tính mức chỉnh, từng chế độ thực hiện trên vùng tương ứng. |
| 4.1.4 | `feat(portrait)` Hiển thị mức chỉnh tự động trên thanh trượt | Người dùng khó thấy hiệu ứng ngoài cân vai. Cho phép tinh chỉnh từng mục và giữ tự động ở các mục còn lại. |
| 4.1.3 | `fix(setup)` Hiển thị bước cài Bridge và thời gian chờ | Sau phản ánh cửa sổ Setup mất phản hồi, bổ sung thông tin tiến độ và nhật ký. Nếu hết 120 giây chờ sao chép với quyền quản trị, kiểm tra tiến trình trước khi thử lại. |
| 4.1.2 | `feat(bridge)` Tìm và cập nhật Bridge đã cài | Giảm thao tác chép thủ công. Tìm plugin theo ID, cho chọn nơi cài, sao lưu và kiểm tra lại năm tệp. Vẫn cần xác nhận Photoshop nạp đúng panel. |
| 4.1.1 | `feat(mini)` Thu gọn cửa sổ xuống 240 × 36 | Giữ logo, Xuất ảnh F2 và Đóng. Thêm chế độ ghim thông minh để giảm che khuất ứng dụng khác. |
| 4.1.0 | `feat(setup)` Quản lý vòng đời cài đặt | Kiểm tra tệp, sửa môi trường, cập nhật từ ZIP, quay lại bản trước và gỡ cài đặt. Bỏ hai lối tắt cũ `PhotoMaster.pyw` và `chinh_anh.pyw`. |
| 4.0.1 | `fix(shoulders)` Ước lượng độ lệch vai từ viền áo và trục mắt | Có ảnh tăng lên 100% vẫn khó thấy thay đổi. Đo hai bên viền áo và dùng điểm khớp vai khi viền không rõ. |
| 4.0.0 | `feat(portrait)` Dùng chung vùng phân tích cho ba nhóm công cụ | Cân vai, màu và ánh sáng, trang phục dùng lại kết quả phân vùng. Lưu preset cho ảnh đơn hoặc cả thư mục. |

### 3.x · Kiến trúc, cài đặt và chỉnh theo vùng

| Bản | Thay đổi | Bối cảnh và tác động |
|---|---|---|
| 3.9.0 | `feat(batch)` Tự phân vùng chủ thể và lọc ảnh trong thư mục | Giảm thao tác vẽ mặt nạ lặp lại khi xử lý hàng loạt. |
| 3.8.0 | `feat(selection)` Nhận vùng chọn từ Photoshop | Dùng vùng đã chọn trong PS để tạo mặt nạ. Chỉ tự đồng bộ tài liệu khi cửa sổ Photo Master đang hoạt động. |
| 3.7.0 | `feat(layers)` Chỉnh từng vùng trên lớp riêng | Cho phép tô vùng bảo vệ mặt, tóc hoặc cổ trước khi áp dụng hiệu ứng. |
| 3.6.0 [`1baf915`](https://github.com/HxTruongVn/PhotoMaster/commit/1baf9152d3f1fb362208a4f19a0853ddbd7a3a9e) | `fix(sync)` Ngừng kiểm tra tab Photoshop định kỳ | Tránh gián đoạn khi đang chỉnh trong PS. Nhấp khung xem trước để kiểm tra tài liệu hoặc dùng **Lấy từ PS** để nạp lại. |
| 3.5.0 | `build(windows)` Chuẩn bị đóng gói bản phát hành | Giữ khả năng chạy trực tiếp từ mã nguồn trong quá trình phát triển. |
| 3.4.0 | `feat(setup)` Cho chọn nơi cài Bridge riêng | Thư mục plugin Adobe có thể khác thư mục ứng dụng. |
| 3.3.0 | `feat(config)` Lưu tùy chọn cá nhân bằng JSON | Ghi nhớ thư mục đầu ra và trạng thái cửa sổ giữa các lần mở. |
| 3.2.0 | `feat(setup)` Thêm cửa sổ hướng dẫn cài đặt | Hướng dẫn thiết lập ứng dụng và Bridge cho hai chế độ. |
| 3.1.0 | `build(bootstrap)` Kiểm tra môi trường Python khi cài | Tạo `.venv` dùng chung và cài các thư viện còn thiếu. |
| 3.0.1 | `fix(preview)` Xử lý trạng thái chờ xác nhận Crop | Photoshop có thể báo `host is in a modal state` khi lấy ảnh xem trước. Riêng thông báo này chưa đủ để kết luận lỗi đọc PSD. |
| 3.0.0 | `refactor(app)` Tách mã theo chức năng và đặt tên hai tệp chạy | Dùng `PhotoMaster_Standalone.pyw` cho bản độc lập và `PhotoMaster_Photoshop.pyw` cho bản kết nối PS. |

### 2.x · Hai chế độ, xem trước và sửa mặt nạ

| Bản | Thay đổi | Bối cảnh và tác động |
|---|---|---|
| 2.2.0 | `feat(preview)` Dùng xem nhanh tại máy trong bản Photoshop | Phản hồi ngay khi thay đổi thông số và giữ tùy chọn yêu cầu Photoshop dựng bản kiểm tra trước khi xuất. |
| 2.1.0 | `feat(mask)` Thêm cọ giữ hoặc bỏ vùng trong cả hai chế độ | Sửa tóc, tai và vai trước khi xuất nếu mặt nạ tự động chưa chính xác. |
| 2.0.0 | `feat(render)` Phân chia cách tách nền theo chế độ | Bản độc lập dùng MediaPipe. Bản Photoshop dùng Select Subject, có MediaPipe dự phòng, xem trước bằng Photoshop và tùy chọn lưu PSD có lớp. |
