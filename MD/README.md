# Photo Master · Hướng dẫn sử dụng

Photo Master căn ảnh chân dung theo mắt, chỉnh vùng, thay nền và xuất ảnh đơn hoặc cả thư mục. Chạy [Setup.cmd](../Setup.cmd) từ thư mục gốc của repo.

| Muốn tìm | Mở |
|---|---|
| Cách dữ liệu đi từ ảnh nguồn đến ảnh xuất | [ARCHITECTURE.md](ARCHITECTURE.md) |
| Cách AI đọc mã, sửa, kiểm thử và cập nhật tài liệu | [AGENTS.md](AGENTS.md) |
| Lỗi đang theo dõi, việc cần xác nhận trên Windows | [TODO.md](TODO.md) |
| Thay đổi theo phiên bản từ 2.0.0 | [CHANGELOG.md](CHANGELOG.md) |
| Vì sao dự án thay đổi hướng phát triển | [history.md](history.md) |

## Chọn chế độ

| | Độc lập | Kết nối Photoshop |
|---|---|---|
| Tệp chạy | `PhotoMaster_Standalone.pyw` | `PhotoMaster_Photoshop.pyw` |
| Ảnh nguồn | Mở tệp trong ứng dụng | Lấy tài liệu đang mở hoặc mở tệp qua Photoshop |
| Tách nền | MediaPipe và các mô hình tùy chọn | Select Subject, có MediaPipe dự phòng |
| Kiểm tra trước khi lưu | Dựng thử tại máy, giữ So sánh để xem gốc | Xem nhanh tại máy, bấm **Dựng thử** để kiểm tra bản dựng |
| Đầu ra chính | JPEG có hậu tố T | JPEG, có thể lưu thêm PSD có lớp |

## Cài lần đầu và cập nhật

1. Trên Windows 10/11 x64, dùng GitHub Desktop lấy nhánh `main`. Chọn **Show in Explorer** để mở thư mục chứa `Setup.cmd`.
2. Chạy `Setup.cmd` trong thư mục có quyền ghi. Hai chế độ dùng chung môi trường Python. Cần Internet khi thiếu thư viện hoặc mô hình. Xem [requirements.txt](../requirements.txt) để kiểm tra phiên bản.
3. Nếu dùng Photoshop, đóng Photoshop trước khi cài Bridge. Trong Setup chọn **Dùng với Photoshop**, kiểm tra nơi cài trong **Cài đặt và trợ giúp** và bấm **Cài Bridge**. Nếu cần nạp bản phát triển, dùng UXP Developer Tool với [manifest.json](../PhotoMasterBridge/manifest.json). Chỉ nạp một bản Bridge.
4. Mở Photoshop và chọn đúng `PhotoMaster_Photoshop.pyw` trong Bridge. Chọn lại nếu đã di chuyển thư mục. Nút **Mở Photo Master** chỉ mở hoặc hiện cửa sổ.
5. Khi cập nhật bản làm việc, đóng app và dùng **Fetch origin → Pull origin**. Nếu mã Bridge thay đổi, cập nhật cả plugin đã cài. Nếu dùng bản cài riêng, xem [hướng dẫn bảo trì](../docs/USAGE.md).

## Biểu tượng công cụ

Trong **Chỉnh vùng**, rê chuột lên nút để xem tên, phím tắt và hướng dẫn. Bấm **H** để kéo ảnh hoặc **Z** để phóng, giữ Alt rồi bấm để thu nhỏ. **Sửa mask nền** dùng cùng bộ biểu tượng. Chỉ các tùy chọn liên quan đến công cụ đang dùng mới hiện ở hàng thuộc tính.

Vào **Cài đặt → Thư mục Icon** để đổi tệp SVG hoặc chỉnh [icons.json](../Icon/icons.json), rồi mở lại app. Xem [hướng dẫn tùy biến](../docs/USAGE.md#biểu-tượng).

## Chọn trực tiếp trên ảnh

Trong **Chỉnh sửa vùng → Chỉnh vùng**, bấm **A** rồi bấm vào áo hoặc tóc. Dùng **Alt** để bớt vùng, **B** để tô và **E** để tẩy. Bật **Xem thử hiệu ứng**, sau đó bấm **+ Tạo lớp và xem trước** để giữ kết quả. **Sửa mask nền** dùng chung cọ, Lasso và chọn theo màu. Xem [phím tắt và cách chỉnh biên](../docs/USAGE.md#công-cụ-chọn-vùng).

## Bridge 4.3.5 · R3

Nút chính chuyển giữa **Mở** và **Hiện Photo Master**. Trong **Cài đặt và hỗ trợ**, đổi đường dẫn, kết nối lại hoặc chọn đồng bộ thủ công. Khi dùng chế độ thông minh, trở lại cửa sổ đầy đủ để cập nhật ảnh. Chế độ thủ công dùng **Lấy từ PS**.

Để sửa vùng, chọn **Sửa mask trong PS…**, tô trên Layer Mask của bản **PM Mask**, trở về app và chọn **Nhận và đóng bản tạm**. Xem [phạm vi và lưu ý](../docs/USAGE.md#sửa-mask-trong-photoshop).

## Bảng chỉnh ảnh

Kéo vạch phân cách để đổi độ rộng bảng. Nhấn tên nhóm để thu gọn hoặc mở. Khi cửa sổ hẹp dưới 850 px, bảng chuyển xuống dưới ảnh. Bật **Nhớ thiết lập lần dùng cuối** để giữ độ rộng và các nhóm đang mở.

| Nhóm | Công cụ |
|---|---|
| Quy cách ảnh | Khổ ảnh, DPI, in đúng mm và ảnh số |
| Căn chỉnh | Căn đỉnh tóc, góc xoay, tỉ lệ và vị trí mặt, cân vai |
| Nền và mở rộng | Tách nền, màu, sửa mask nền và bù mép CAF |
| Màu sắc và ánh sáng | Độ sáng, tương phản, sáng da, màu da và sáng tóc |
| Chỉnh sửa vùng | Trang phục, chỉnh lớp và nhập vùng chọn khi dùng Photoshop |

Tích ô cạnh Cân vai, Sáng da, Màu da hoặc Sáng tóc để tính tự động. Kéo thanh hoặc nhập số để chỉnh tay từng mục. Nhấp đúp thanh trượt để về mặc định. Nút đặt lại ở Căn chỉnh và Màu sắc chỉ tác động đến nhóm tương ứng. Các lệnh So sánh, thu phóng, vừa khung và Dựng thử nằm dưới ảnh.

## Thanh công cụ và phím tắt

Trên cùng là ảnh nguồn và menu **⋯**. Dưới ảnh là hoàn tác, làm lại và các nút xem trước. Dưới cùng là thư mục lưu, xử lý hàng loạt, ứng dụng ngoài và xuất ảnh. **Ứng dụng ngoài** mở trình quản lý chương trình, chưa tự chuyển ảnh sang chương trình đó.

Rê chuột lên nút để đọc gợi ý ở thanh trạng thái. Rời nút để xem lại thông báo. Thông báo mới được ưu tiên. Dùng các phím sau khi cửa sổ chính Photo Master đang hoạt động.

| Phím | Thao tác |
|---|---|
| Ctrl+O | Mở ảnh |
| Ctrl+Shift+O | Lấy từ PS trong chế độ Photoshop |
| Ctrl+P | Dựng thử trong cả hai chế độ |
| Ctrl+S / Ctrl+L | Lưu / khôi phục phiên .pmproj trên đúng ảnh gốc, tắt Hàng loạt trước |
| Ctrl+I | Thông tin ảnh nguồn |
| Ctrl+Z / Ctrl+Y hoặc Ctrl+Shift+Z | Hoàn tác / làm lại |
| Giữ F3 | Xem ảnh gốc, thả để xem bản chỉnh |
| Ctrl và phím +, =, − hoặc 0 | Phóng to (+ hoặc =), thu nhỏ (−), vừa khung (0) |
| Ctrl+M | Sửa mask khi đã bật tách nền |
| Ctrl+D / Ctrl+B | Chọn nơi lưu / bật hoặc tắt Hàng loạt |
| Ctrl+Shift+E | Quản lý ứng dụng ngoài |
| Ctrl+, | Mở cài đặt |
| Shift+F2 | Gọi Photo Master từ Photoshop trên Windows. Khi app đang mở, đưa cửa sổ ra trước. |
| F2 / Ctrl+R | Xuất ảnh. Ctrl+R cũng bấm nút Dừng khi nút này đang hoạt động. |

Trong chế độ Photoshop trên Windows, mở Photo Master một lần qua Bridge. Khi đóng app mà Photoshop vẫn chạy, một tiến trình nhỏ chờ Shift+F2 trong Photoshop. Tiến trình tự thoát khi Photo Master mở lại hoặc Photoshop đóng. Giữ **Shift khi đóng Photo Master** để thoát hẳn. Khi đó dùng nút **Mở Photo Master** trên panel để bắt đầu lại. Nếu Photoshop đã gán Shift+F2 cho một Action, hãy bỏ phím tắt đó để tránh chạy cả hai lệnh.

## Xuất thử một ảnh

1. Chọn ảnh có một khuôn mặt. Đặt khổ, DPI và **In đúng mm** nếu cần quy đổi kích thước vật lý. Ví dụ 4 × 6 cm ở 300 DPI cho khoảng 472 × 709 px.
2. Căn mắt và đỉnh tóc. Tích từng mục chân dung để tính tự động, kéo thanh để chỉnh tay. Dùng **Sửa vùng chọn** khi tóc, tai hoặc áo bị mất.
3. Bật **Tự bù mép CAF** nếu khung vượt ảnh. Overlap 1% trên cạnh ngắn 1.200 px cho phép lấn 12 px. Feather 0% giới hạn phần ghép ở vùng thiếu trước khi nén JPEG. Tăng Feather nếu đường ghép lộ rõ.
4. Kiểm tra hai vai và họa tiết áo. Màu cam chỉ vùng cần bù và không được in. Nhấn **Ctrl+P** để dựng thử hoặc **F2** để xuất thẳng. Khi đầu vào còn khớp, bản độc lập dùng lại ảnh đủ độ phân giải. Bản Photoshop dùng lại phần CAF và vẫn dựng các lớp. Hãy cập nhật Bridge để dùng lại phần bù do Photoshop tạo.
5. Chọn **Lưu vào** và bấm **F2**. Cả hai chế độ dùng chung thư mục theo năm và tháng. Ví dụ `2026/thang 12/26-9h5m8.jpg` và `26-9h5m8T.jpg`. Khi trùng tên, app nối `_1`, `_2`… Giữ ảnh gốc khi lưu dự án `.pmproj`.

Trước khi chạy hàng loạt, thử vài ảnh có nền, tóc và trang phục khác nhau. Mục tự động được tính theo từng ảnh. Mức chỉnh tay dùng chung cho lô. **Ứng dụng ngoài** mở công cụ đã đăng ký, không tự gửi ảnh sang công cụ đó.

## Khi gặp sự cố

| Hiện tượng | Kiểm tra |
|---|---|
| Mở lại app nhưng vẫn báo Chờ Photoshop | Bấm **Cài đặt và hỗ trợ → Kết nối lại**. Trên panel **4.3.5 · R3**, khi chưa kết nối, nút gọi tệp đã lưu ngay và không gửi F2. Nếu có lỗi, đọc dòng thông báo bên dưới trạng thái. Dùng **Chọn Photo Master…** khi thiết lập lần đầu hoặc đổi vị trí tệp chạy. |
| Dựng thử không trả ảnh | Hoàn tất hoặc hủy Crop, Transform và hộp thoại đang mở. Kiểm tra tab nguồn, bấm **Lấy từ PS**, thử lại và ghi dòng trạng thái. |
| Đang dừng kéo dài | Kiểm tra thư mục xuất trước khi chạy lại. Nếu cửa sổ vẫn bị khóa, ghi thời điểm và tác vụ cuối. Tránh đóng toàn bộ tiến trình Python. |
| Setup không hoàn tất | Kiểm tra hộp thoại cấp quyền Windows và `setup.log`. Đóng Photoshop trước khi thay tệp Bridge. |

Nhật ký xử lý nằm tại `%LOCALAPPDATA%\\PhotoMaster\\logs\\photomaster_errors.log`. Khi báo lỗi, ghi phiên bản app và Bridge, chế độ, định dạng ảnh, CAF, tách nền, thao tác và kết quả. Che tên khách hàng, đường dẫn cá nhân và dữ liệu ảnh trước khi chia sẻ công khai.

[Hướng dẫn chi tiết](../docs/USAGE.md) · [Đóng gói](../docs/BUILD.md)
