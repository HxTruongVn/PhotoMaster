# Photo Master 3.6 • phát triển và phát hành Windows x64

Gói này chỉ chứa mã nguồn và cấu hình build. Không có EXE, bộ cài đã biên dịch hoặc CCX. Có thể tiếp tục dùng các tệp .cmd và .pyw cũ.

## Làm việc hằng ngày

Giải nén vào thư mục có quyền ghi. Chạy Setup.cmd lần đầu. Sau khi có .venv, có thể chạy trực tiếp từ thư mục gốc bằng PowerShell.

~~~powershell
.\.venv\Scripts\python.exe main.py --standalone
.\.venv\Scripts\python.exe main.py --photoshop
.\.venv\Scripts\python.exe main.py --setup
.\.venv\Scripts\python.exe main.py --self-test
.\build.cmd check
~~~

- Sửa mã rồi khởi động lại. Không cần build lại khi đang chạy mã nguồn.
- main.py không có tham số mở Độc lập. --self-test thử nạp hai giao diện, SVG, cấu trúc Bridge và chạy Face Mesh cùng phân đoạn trên dữ liệu giả, không mở Photoshop. Cần Windows, thư viện và môi trường giao diện.
- build.cmd không có tham số tương đương check. Chỉ kiểm tra tĩnh mã, tệp cần thiết và phiên bản, không cài gói, không tạo EXE.
- Khi đổi phiên bản, đồng bộ photomaster/__init__.py, PhotoMasterBridge/manifest.json và các nhãn phiên bản. Giữ nguyên ID plugin khi cập nhật cùng sản phẩm.

## Khi cần phát hành

Dùng Windows x64 và Python 3.10–3.12 x64 có Tcl/Tk. Khuyến nghị chạy Setup.cmd trước. Có thể đặt PHOTOMASTER_PYTHON trỏ tới python.exe. Nếu chưa có .venv, lệnh thử py -3.12 rồi python khi không có py. Máy build cần Internet lần đầu. Inno Setup 6.3 trở lên chỉ cần cho installer. Nếu cài ở nơi riêng, đặt biến ISCC tới tệp ISCC.exe.

| Lệnh trong PowerShell | Kết quả |
|---|---|
| .\build.cmd onedir | dist\onedir\PhotoMaster\PhotoMaster.exe và toàn bộ thư mục kèm theo |
| .\build.cmd onefile | dist\onefile\PhotoMaster.exe chạy trực tiếp |
| .\build.cmd installer | dist\PhotoMaster_Setup.exe cài cho tài khoản hiện tại, có lối tắt và gỡ cài đặt |

Nên thử onedir trước. Chọn installer nếu cần gửi một tệp cho máy khách và ưu tiên thời gian mở ứng dụng. Chọn onefile nếu cần một tệp chạy trực tiếp, chấp nhận giải nén tạm khi chạy. Bộ cài hiện đóng gói sẵn thư viện bắt buộc. Cơ chế cài trực tuyến bằng pip vẫn dùng cho bản mã nguồn. IS-Net, rembg và onnxruntime nằm ngoài bản build cơ sở. Khi phát hành cho khách, kiểm thử thực tế trên máy sạch và kiểm tra giấy phép của các thư viện, model trước khi phân phối.

Build dùng .build-venv riêng, không cài PyInstaller vào .venv chạy app. Nếu đổi vị trí dự án hay Python nền, đổi tên .build-venv cũ để tạo lại. Mỗi lần build có thể thay thế đầu ra cùng tên trong dist. Không để ảnh khách hoặc tài liệu riêng trong dist. Sau khi cài phụ thuộc, quy trình chạy --self-test trước và sau đóng gói. Chỉ gọi Inno Setup khi bản onedir qua kiểm tra. Nếu lỗi, đọc thông báo tại Terminal và nhật ký trong %LOCALAPPDATA%\PhotoMaster\logs. Bộ cài chưa ký số.

## Bridge và các chế độ mở

1. Nếu dùng Bridge cũ, chọn Unload trong UXP Developer Tool. Mở Setup.cmd → Kết nối Photoshop → Chọn nơi cài… và chọn thư mục Bridge đang dùng. Đồng ý cập nhật lên 3.6 rồi Load lại. Nếu cài mới, chọn thư mục cha ổn định bên ngoài ứng dụng, Add Plugin bằng manifest.json tại nơi đã chép, sau đó Load.
2. Chọn Photo Master… trong panel và chỉ tới PhotoMaster_Photoshop.pyw khi phát triển. Khi chuyển sang bản phát hành, chọn PhotoMaster.exe trong thư mục ứng dụng đã cài hoặc bản onefile. Không chọn PhotoMaster_Setup.exe, python.exe hay main.py.
3. Nếu đổi vị trí ứng dụng, chọn lại đường dẫn trong panel. Khi vị trí plugin không đổi, không cần chép lại Bridge. Nút đồng bộ chỉ hiển thị đường dẫn, không tự thay tệp đã được người dùng xác nhận.
4. EXE mở không tham số chọn Photoshop khi phát hiện tiến trình Photoshop.exe, còn lại mở Độc lập. Điều này áp dụng cả khi nhấp đúp bằng tay. Dùng --standalone hoặc --photoshop để ép chế độ. --setup mở hướng dẫn Bridge cho bản đóng gói và không cài Python. Bản phát hành này dùng Bridge dạng nguồn, chưa triển khai cài plugin qua CCX.

## Tệp và dữ liệu

- main.py điều phối chế độ. photomaster/paths.py phân biệt nơi chứa ứng dụng, tài nguyên và dữ liệu người dùng.
- Icon và PhotoMasterBridge được đóng kèm. Khi chạy EXE, icon chỉnh sửa được chép vào %LOCALAPPDATA%\PhotoMaster\Icon, giữ các tệp tùy chỉnh đã có.
- Cấu hình ảnh theo tài khoản giữ nguyên như 3.4. Dùng Cài đặt → Thư mục JSON. Không ghi vào thư mục giải nén tạm của EXE.
- Không đóng kèm .venv, .build-venv, thiết lập cá nhân, nhật ký hoặc ảnh đã xử lý.

## Kiểm tra trước khi gửi khách

Thử trên Windows chưa cài Python. Kiểm tra khởi động từ đường dẫn có dấu, mở Độc lập khi Photoshop đang chạy, lưu và mở lại thiết lập, tách nền, chỉnh mặt nạ và xuất ảnh. Với Photoshop thật, thử mở từ panel, chuyển tài liệu, Crop đang chờ, xem trước và F2. Xác minh tệp xuất, khả năng đóng mở lại và gỡ bộ cài. Kiểm thử tự động không thay thế các bước này.
