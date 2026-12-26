# Photo Master • phát triển và phát hành Windows x64

Gói này chỉ chứa mã nguồn và cấu hình build. Không có EXE, bộ cài đã biên dịch hoặc CCX. Dùng Setup.cmd hoặc hai tệp .pyw tại thư mục gốc.

## Làm việc hằng ngày

Giải nén vào thư mục có quyền ghi. Chạy Setup.cmd lần đầu. Sau khi có .venv, có thể chạy trực tiếp từ thư mục gốc bằng PowerShell.

~~~powershell
.\.venv\Scripts\python.exe main.py --standalone
.\.venv\Scripts\python.exe main.py --photoshop
.\.venv\Scripts\python.exe main.py --setup
.\.venv\Scripts\python.exe main.py --self-test
.\build\build.cmd check
~~~

- Sửa mã rồi khởi động lại. Không cần build lại khi đang chạy mã nguồn.
- main.py không có tham số mở Độc lập. --self-test thử nạp hai giao diện, SVG, cấu trúc Bridge và chạy Face Mesh cùng phân đoạn trên dữ liệu giả, không mở Photoshop. Cần Windows, thư viện và môi trường giao diện.
- build\build.cmd không có tham số tương đương check. Chỉ kiểm tra tĩnh mã, tệp cần thiết và phiên bản, không cài gói, không tạo EXE.
- Khi đổi phiên bản, đồng bộ photomaster/__init__.py, PhotoMasterBridge/manifest.json và các nhãn phiên bản. Giữ nguyên ID plugin khi cập nhật cùng sản phẩm.

## Khi cần phát hành

Dùng Windows x64 và Python 3.10–3.12 x64 có Tcl/Tk. Khuyến nghị chạy Setup.cmd trước. Có thể đặt PHOTOMASTER_PYTHON trỏ tới python.exe. Nếu chưa có .venv, lệnh thử py -3.12 rồi python khi không có py. Máy build cần Internet lần đầu. Inno Setup 6.3 trở lên chỉ cần cho installer. Nếu cài ở nơi riêng, đặt biến ISCC tới tệp ISCC.exe.

| Lệnh trong PowerShell | Kết quả |
|---|---|
| .\build\build.cmd onedir | dist\onedir\PhotoMaster\PhotoMaster.exe và toàn bộ thư mục kèm theo |
| .\build\build.cmd onefile | dist\onefile\PhotoMaster.exe chạy trực tiếp |
| .\build\build.cmd installer | dist\PhotoMaster_Setup.exe cài cho tài khoản hiện tại, có lối tắt và gỡ cài đặt |

Nên thử onedir trước. Chọn installer nếu cần gửi một tệp cho máy khách và ưu tiên thời gian mở ứng dụng. Chọn onefile nếu cần một tệp chạy trực tiếp, chấp nhận giải nén tạm khi chạy. Bộ cài hiện đóng gói sẵn thư viện bắt buộc. Cơ chế cài trực tuyến bằng pip vẫn dùng cho bản mã nguồn. IS-Net, rembg và onnxruntime nằm ngoài bản build cơ sở. Khi phát hành cho khách, kiểm thử thực tế trên máy sạch và kiểm tra giấy phép của các thư viện, model trước khi phân phối.

Build dùng .build-venv riêng, không cài PyInstaller vào .venv chạy app. Nếu đổi vị trí dự án hay Python nền, đổi tên .build-venv cũ để tạo lại. Mỗi lần build có thể thay thế đầu ra cùng tên trong dist. Không để ảnh khách hoặc tài liệu riêng trong dist. Sau khi cài phụ thuộc, quy trình chạy --self-test trước và sau đóng gói. Chỉ gọi Inno Setup khi bản onedir qua kiểm tra. Nếu lỗi, đọc thông báo tại Terminal và nhật ký trong %LOCALAPPDATA%\PhotoMaster\logs. Bộ cài chưa ký số.

## Bridge và các chế độ mở

1. Nếu dùng Bridge cũ, chọn Unload trong UXP Developer Tool. Mở Setup.cmd → Kết nối Photoshop → Chọn nơi cài… và chọn thư mục Bridge đang dùng. Đồng ý cập nhật lên 4.1 rồi Load lại. Nếu cài mới, chọn thư mục cha ổn định bên ngoài ứng dụng, Add Plugin bằng manifest.json tại nơi đã chép, sau đó Load.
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

## Tạo ZIP nguồn cho Setup

Chạy `python -I build/source_zip.py` tại thư mục gốc. Lệnh đọc danh sách tệp trong build/source_files.txt, kiểm tra phiên bản app và Bridge, ghi release.json cùng ZIP trong dist. Khi thêm hoặc đổi tên tệp hãy cập nhật danh sách này. Kiểm tra danh sách để tránh phân phối dữ liệu cá nhân. Không nén cả thư mục làm việc. Để Update nhận gói mới, tăng phiên bản ba thành phần đồng thời ở app và plugin.

Setup kiểm tra SHA-256 với release.json để phát hiện tệp thiếu hoặc bị thay đổi. Danh sách nằm trong cùng ZIP nên không xác nhận danh tính nhà phát hành. Chỉ mở ZIP từ nguồn tin cậy. Bản EXE sau này dùng trình cài Windows riêng, không dùng trình cập nhật mã nguồn.

## Icon resources

After changing Setup artwork, run `python -I build/setup_icons.py` from the development environment with PySide6 installed. This regenerates Icon/setup.json for Tk versions without SVG support and the white primary-button icons. Add new SVG paths to build/source_files.txt and regenerate release.json. Keep mappings relative to Icon. Setup itself requires neither Qt nor Pillow.
