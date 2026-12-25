# Photo Master 3.6.0

Bridge 3.6 bỏ kiểm tra tab định kỳ. Nhấp khung xem trước để kiểm tra tài liệu sau khi quay lại từ Photoshop, hoặc nhấn Lấy từ PS để buộc làm mới. Xem HUONG_DAN.txt để cập nhật plugin.

Bản mã nguồn. Đọc **BUILD.md** để chạy main.py, kiểm tra tài nguyên hoặc tạo bản phát hành sau này. Lệnh build.cmd mặc định chỉ kiểm tra, không tạo EXE.

| Mục đích | Tệp mở |
|---|---|
| Hướng dẫn cài app và UXP | Setup.cmd |
| Làm việc độc lập | Start_Standalone.cmd |
| Kết nối Photoshop | Start_Photoshop.cmd |
| Chọn thư mục Bridge khi cài | Setup.cmd → Kết nối Photoshop → Chọn nơi cài… |

Giải nén cả thư mục. Đọc **HUONG_DAN.txt** để cập nhật Bridge, dùng cọ, xem nhanh và xuất ảnh. Các tệp PhotoMaster.pyw và chinh_anh.pyw chỉ giữ tương thích với lối tắt cũ. Nếu giải nén sang chỗ khác, cập nhật đường dẫn mà Bridge đã lưu.

## Cài Bridge riêng

Chọn thư mục cha để chép 5 tệp vào PhotoMasterBridge, hoặc chọn chính thư mục plugin đã có. Vị trí lưu trong `%LOCALAPPDATA%\PhotoMaster\bridge.json`. Bấm **Tìm manifest.json** để lấy đúng đường dẫn khi thêm plugin trong UXP Developer Tool. Khi chỉ di chuyển ứng dụng, chọn lại .pyw trong Bridge. Không cần di chuyển plugin. Bản Độc lập không yêu cầu cài Bridge.

## Thiết lập cá nhân

Mở bánh răng hoặc Ctrl+, để chọn chế độ khởi động. Thư mục JSON mở nơi lưu cấu hình của tài khoản Windows. Độc lập dùng standalone.json, Photoshop dùng photoshop.json. Khi đóng ứng dụng, last ghi nhận trạng thái mới nhất. Nút Lưu làm mặc định ghi vào pinned và chuyển remember về false. startup cho phép chọn remember, standard, mini hoặc maximized. Đóng ứng dụng trước khi sửa JSON thủ công. Để chọn EXE hãy cập nhật Bridge lên 3.6.

## Môi trường

Mở Setup.cmd để xem hướng dẫn. Các tệp Start_*.cmd tự bật hướng dẫn khi cần. Bộ khởi động tìm Python x64 3.10–3.12, hỏi trước khi cài Python 3.12.10 kèm Tcl/Tk nếu thiếu, tạo .venv và cài phần còn thiếu trong requirements.txt. Cần mạng khi tải. Chi tiết trong HUONG_DAN.txt.

Bridge 3.6 có thể gọi PhotoMaster.exe hoặc PhotoMaster_Photoshop.pyw. Tệp này chuyển đến cùng bộ khởi động. Không mang .venv sang máy mới. Để tạo lại môi trường lỗi, đóng ứng dụng, đổi tên .venv và chạy .cmd.

Các mô-đun core/image_source.py, core/image_normalizer.py, core/image_cache.py quản lý nguồn và bộ đệm riêng mỗi phiên. Không dùng PNG xem trước 640 px để xuất ảnh. PSD và PSB cần Photoshop.

## Cấu trúc và tên cũ

Các đường dẫn Python dưới đây nằm trong thư mục **photomaster/**. Mỗi cửa sổ có một EditSession riêng. Hai chế độ dùng chung quy tắc hình học và kiểm tra đầu ra. Mỗi bộ xử lý nhận dữ liệu từ cửa sổ và trả lại kết quả. Bản độc lập không khởi động máy chủ WebSocket.

| Thành phần cũ | Vị trí hiện tại | Trách nhiệm |
|---|---|---|
| Khởi động trong chinh_anh.pyw | bootstrap.py, runtime.py, diagnostics.py | Chọn chế độ, khóa phiên trên Windows, quản lý thư mục tạm và lỗi |
| Biến trạng thái rải trong PhotoApp | core/session.py | Ảnh hiện tại, lịch sử, nhận diện nguồn, mặt nạ đã sửa và bộ nhớ xem trước |
| SPEC_DEFAULT | core/presets.py | Kích thước mẫu, đọc khổ nhập theo cm |
| local_render.py | core/framing.py, core/image_io.py | Căn khung, chuyển đổi tọa độ, màu nền, đọc tệp và lưu JPEG |
| Nhận diện và kiểm tra trong chinh_anh.pyw | core/face_analysis.py, core/quality.py, core/validation.py | Mốc mắt, ước tính chất lượng, giới hạn đầu ra |
| portrait_mask.py | core/segmentation.py | Tách nền bằng MediaPipe hoặc IS-Net và tinh chỉnh viền |
| studio_ui.py và phần chung của PhotoApp | ui/window.py, ui/layout.py, ui/theme.py, ui/controls.py | Cửa sổ, bố cục, giao diện và điều khiển |
| mask_editor.py | ui/mask_editor.py | Cọ, phóng ảnh, hoàn tác và làm lại |
| LocalPhotoApp | standalone/window.py, standalone/renderer.py | Xem trước và xuất trên máy |
| Phần Photoshop trong PhotoApp | photoshop/window.py, photoshop/renderer.py | Điều phối tác vụ Photoshop và dựng lệnh UXP |
| ps_edges.py | photoshop/selection.py | Kiểm tra vùng chọn, tinh chỉnh viền và giảm ám màu |
| Đồng bộ Photoshop | photoshop/windows_host.py, photoshop/document_sync.py, photoshop/quick_preview.py | Kiểm tra tài liệu khi người dùng tương tác và tạo bản xem nhanh |
| PhotoshopBridge và _UxpWsServer | photoshop/bridge.py, photoshop/websocket_server.py | Lệnh tài liệu và kết nối WebSocket |

Ở cấp ngoài, **PhotoMasterBridge/index.js** cũ được tách thành **bridge_panel.js** cho panel và kết nối, **file_access.js** cho đường dẫn, **portrait_pipeline.js** cho thao tác ảnh. Giữ nguyên ID plugin và giao thức bản 2.1. Công cụ prepare_isnet.py chuyển thành tools/download_isnet.py. Bộ SVG nằm trong Icon/.

## Nguyên tắc khi sửa

- Thêm khổ ảnh tại core/presets.py. Preset cũ giữ số pixel cố định, thay DPI sẽ đổi kích thước in. Khổ nhập thủ công không trùng tên preset sẽ tính pixel từ cm và DPI.
- Mặt nạ gắn với tệp nguồn hoặc ID tài liệu và trạng thái lịch sử PS. Ở bản độc lập, ảnh và mặt nạ đi qua cùng phép biến đổi. Việc phân tích ảnh gốc trước khi cắt có thể cho viền khác bản 2.2.
- Nét sửa được giữ trong phiên, không tự lưu thành dự án. Bridge chỉ đọc tài liệu theo yêu cầu. Kiểm tra kích thước in thật và vùng tóc trước khi xuất hàng loạt.
- Thêm xử lý ảnh vào bộ xử lý tương ứng. Tránh truy cập widget từ luồng nền. Nếu đổi giao thức UXP, cập nhật cả hai phía.

## Kiểm tra

Chạy tại thư mục chứa README.md. Hai bài kiểm tra JavaScript cần Node.js, ứng dụng không cần Node.js khi chạy.

```powershell
python -m unittest discover -s tests -v
node tests/test_tabs.cjs
node tests/test_photoshop.cjs
```

Các bài kiểm tra JavaScript mô phỏng Photoshop. Dùng mục Kiểm tra lần đầu trong HUONG_DAN.txt để kiểm tra trên Windows với Photoshop thật.
