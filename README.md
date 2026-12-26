# Photo Master

Mã nguồn hiện tại nằm trong [Dual_PS_Sync/PhotoMaster](Dual_PS_Sync/PhotoMaster/). Các tệp nằm trực tiếp trong `Dual_PS_Sync` thuộc bản cũ.

## Chạy trên Windows

1. Mở repo trong GitHub Desktop, chọn nhánh `main` rồi chọn **Fetch origin** và **Pull origin** nếu có thay đổi.
2. Chọn **Show in Explorer**, mở `Dual_PS_Sync\PhotoMaster` và chạy `Setup.cmd`.
3. Chọn **Độc lập** hoặc **Kết nối Photoshop**. Khi mã Bridge thay đổi, đóng Photoshop và cập nhật Bridge bằng Setup trước khi mở lại.

Hai tệp khởi động trong thư mục ứng dụng là `PhotoMaster_Standalone.pyw` và `PhotoMaster_Photoshop.pyw`. Nếu Bridge còn trỏ đến bản cũ, dùng **Chọn Photo Master** để trỏ đến `PhotoMaster_Photoshop.pyw` trong bản vừa tải.

## Phát triển

Chạy các lệnh sau từ thư mục ứng dụng trong môi trường phát triển có đủ thư viện Python và Node.js.

```sh
python -I build/release.py check
python -m unittest discover -s tests
node tests/test_tabs.cjs
node tests/test_photoshop.cjs
```

Kiểm tra thêm trên Windows với Photoshop thật khi sửa Bridge. Thử mở ảnh, xem bằng PS, xuất F2, hủy tác vụ và mở lại Photo Master trong khi Photoshop vẫn chạy.

Xem [hướng dẫn sử dụng](Dual_PS_Sync/PhotoMaster/README.md) và [hướng dẫn đóng gói](Dual_PS_Sync/PhotoMaster/docs/BUILD.md).

## Lịch sử phiên bản

Từ **2.0.0** đến **4.3.5**, Photo Master chuyển từ hai cách xử lý ảnh riêng biệt sang dùng chung phần phân tích chân dung. Bản độc lập xử lý tại máy. Bản Photoshop dùng Bridge để dựng ảnh và giữ các lớp chỉnh sửa.

Các mốc dưới đây dựa trên mã nguồn và hướng dẫn đi kèm từng phiên bản. Một số bản được đưa lên GitHub cùng đợt nên không có commit riêng.

### 4.3.x · Bù vùng thiếu và kết nối Photoshop

| Phiên bản | Thay đổi |
|---|---|
| [4.3.5](https://github.com/HxTruongVn/PhotoMaster/commit/d43fa96c99020447f4ee82992c94b2122eeab2ac) | Bridge thử kết nối lại khi mở lại Photo Master trong cùng phiên Photoshop. App nhả khóa khởi động trên Windows cả khi tác vụ cũ chưa dọn dẹp xong. |
| 4.3.4 | **Xem bằng PS** tiếp tục dựng sau khi nạp ảnh. Giới hạn chờ dựng ở 45 giây, giữ ảnh đang xem khi gặp lỗi và ghi nhật ký. |
| 4.3.3 | Bỏ cửa sổ CAF riêng. Chọn bộ xử lý, Overlap và Feather ngay trên giao diện chính. Photoshop thực hiện Content-Aware Fill trong lượt dựng cuối và tạo lớp `PM · CAF`. |
| 4.3.2 | Giới hạn thời gian chờ khi dừng hoặc đóng cửa sổ. Bỏ qua kết quả đến muộn của tác vụ đã hủy. |
| 4.3.1 | Cho phép bật CAF cùng Tách nền. Xem nhanh dùng màu ở mép ảnh để ước lượng vùng cần nối. F2 dùng bộ xử lý đã chọn. |
| 4.3.0 | Thêm công cụ bù vùng thiếu (CAF) với Telea, PatchMatch và Big-LaMa. Có thể chỉnh độ lấn vào ảnh gốc (Overlap) và độ mềm đường ghép (Feather). |

### 4.0–4.2 · Chỉnh chân dung, cài đặt và xuất ảnh

| Phiên bản | Thay đổi |
|---|---|
| 4.2.0 | Bản độc lập có chế độ phối hợp mô hình tách nền. Cải thiện viền áo, giảm ám màu phông và hiển thị số đo dùng để chỉnh chân dung. |
| 4.1.8 | Hai chế độ dùng chung thư mục lưu. Ví dụ Photoshop xuất `26-9h5m8.jpg`, bản độc lập xuất `26-9h5m8T.jpg`. Cho phép đăng ký ứng dụng ngoài dạng `.py`, `.pyw` hoặc `.exe`. |
| 4.1.7 | Tách xếp giấy và in khỏi Photo Master, chuyển công việc này sang Crop_print. |
| 4.1.6 | Cho phép kéo đổi kích thước và ghép cửa sổ vào cạnh màn hình. Thêm căn đỉnh tóc, MODNet, kích thước in theo mm và giới hạn dung lượng JPEG. |
| 4.1.5 | Đưa quy tắc đo sáng da, màu da và sáng tóc vào JSON. Python tính mức chỉnh, từng chế độ thực hiện trên vùng tương ứng. |
| 4.1.4 | Đưa các mục chỉnh chân dung lên thanh trượt. Người dùng có thể giữ tự động cho từng mục và chỉnh tay các mục còn lại. |
| 4.1.2–4.1.3 | Setup tìm vị trí Bridge, sao lưu và kiểm tra tệp sau khi chép. Hiển thị bước đang chạy và thời gian chờ. |
| 4.1.1 | Thu gọn Mini còn 240 × 36 với logo, Xuất ảnh F2 và Đóng. Thêm chế độ ghim cửa sổ thông minh. |
| 4.1.0 | Setup hỗ trợ kiểm tra tệp, sửa môi trường, cập nhật từ ZIP, quay lại bản trước và gỡ cài đặt. Bỏ hai lối tắt cũ `PhotoMaster.pyw` và `chinh_anh.pyw`. |
| 4.0.1 | Ước lượng độ lệch vai từ đường viền áo hai bên và trục mắt. Dùng điểm khớp vai khi viền áo không rõ. |
| 4.0.0 | Dùng chung các vùng đã phân tích cho ba nhóm công cụ gồm cân vai, màu và ánh sáng, trang phục. Có thể lưu preset cho ảnh đơn hoặc cả thư mục. |

### 3.x · Tổ chức mã nguồn và chỉnh theo vùng

| Phiên bản | Thay đổi |
|---|---|
| 3.9.0 | Tự phân vùng chủ thể và lọc ảnh trong thư mục để giảm thao tác vẽ mask từng ảnh. |
| 3.8.0 | Nhận vùng chọn từ Photoshop. Chỉ đồng bộ tài liệu khi cửa sổ Photo Master đang hoạt động. |
| 3.7.0 | Chỉnh từng vùng trên lớp riêng. Có thể tô vùng bảo vệ mặt, tóc hoặc cổ trước khi áp dụng hiệu ứng. |
| [3.6.0](https://github.com/HxTruongVn/PhotoMaster/commit/1baf9152d3f1fb362208a4f19a0853ddbd7a3a9e) | Bỏ kiểm tra tab Photoshop định kỳ. Nhấp khung xem trước để kiểm tra tài liệu hoặc dùng **Lấy từ PS** để nạp lại. |
| 3.5.0 | Chuẩn bị quy trình đóng gói Windows, đồng thời giữ khả năng chạy trực tiếp từ mã nguồn. |
| 3.4.0 | Cho phép chọn nơi cài Bridge riêng với thư mục ứng dụng. |
| 3.3.0 | Lưu cấu hình cá nhân bằng JSON, gồm thư mục đầu ra và trạng thái cửa sổ. |
| 3.2.0 | Thêm cửa sổ Setup hướng dẫn cài ứng dụng và Bridge. |
| 3.1.0 | Kiểm tra Python, tạo môi trường `.venv` dùng chung và cài thư viện còn thiếu. |
| 3.0.1 | Xử lý trường hợp Photoshop đang chờ xác nhận Crop khi ứng dụng lấy ảnh xem trước. |
| 3.0.0 | Tách mã theo chức năng và đặt tên rõ cho hai tệp chạy `PhotoMaster_Standalone.pyw` và `PhotoMaster_Photoshop.pyw`. |

### 2.x · Xem trước và sửa mặt nạ

| Phiên bản | Thay đổi |
|---|---|
| 2.2.0 | Bản Photoshop có thêm xem nhanh tại máy khi thay đổi thông số. Người dùng vẫn có thể yêu cầu Photoshop dựng bản kiểm tra trước khi xuất. |
| 2.1.0 | Thêm cọ giữ lại hoặc loại bỏ vùng tách nền trong cả hai chế độ, giúp sửa tóc, tai và vai trước khi xuất. |
| 2.0.0 | Bản độc lập dùng MediaPipe để tách nền. Bản Photoshop dùng Select Subject, có MediaPipe dự phòng, xem trước bằng Photoshop và tùy chọn lưu PSD có lớp. |
