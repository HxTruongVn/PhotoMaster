# Photo Master

Ứng dụng xử lý ảnh chân dung trên Windows, chạy độc lập hoặc kết nối Photoshop qua UXP. Chạy [Setup.cmd](Setup.cmd) ngay tại thư mục gốc.

## Tài liệu dự án

- [Hướng dẫn sử dụng và xử lý sự cố](https://github.com/HxTruongVn/PhotoMaster/blob/main/MD/README.md)
- [Kiến trúc và luồng dữ liệu](https://github.com/HxTruongVn/PhotoMaster/blob/main/MD/ARCHITECTURE.md)
- [Hướng dẫn làm việc cho AI](https://github.com/HxTruongVn/PhotoMaster/blob/main/MD/AGENTS.md)
- [Việc cần làm và tiêu chí kiểm tra](https://github.com/HxTruongVn/PhotoMaster/blob/main/MD/TODO.md)
- [Lịch sử phiên bản](https://github.com/HxTruongVn/PhotoMaster/blob/main/MD/CHANGELOG.md)
- [Lịch sử quyết định phát triển](https://github.com/HxTruongVn/PhotoMaster/blob/main/MD/history.md)

Khi làm việc với AI, đọc [MD/AGENTS.md](https://github.com/HxTruongVn/PhotoMaster/blob/main/MD/AGENTS.md) trước khi sửa mã.

## Chạy trên Windows

1. Mở repo trong GitHub Desktop, chọn nhánh `main` rồi chọn **Fetch origin** và **Pull origin** nếu có thay đổi.
2. Chọn **Show in Explorer**, chạy `Setup.cmd`.
3. Chọn **Độc lập** hoặc **Kết nối Photoshop**. Khi mã Bridge thay đổi, đóng Photoshop và cập nhật Bridge bằng Setup trước khi mở lại.

Hai tệp khởi động trong thư mục ứng dụng là `PhotoMaster_Standalone.pyw` và `PhotoMaster_Photoshop.pyw`. Nếu Bridge còn trỏ đến bản cũ, dùng **Chọn Photo Master** để trỏ đến `PhotoMaster_Photoshop.pyw` trong bản vừa tải.

### Khi chuyển từ cây thư mục cũ

Đóng Photo Master trước khi kéo bản mới. Chạy Setup tại gốc để tạo môi trường ở vị trí mới. Giữ lại dữ liệu cá nhân nếu còn thư mục cũ trên máy, tránh chép lại môi trường ảo cũ. Cập nhật lối tắt nếu có.

Nếu dùng UXP Developer Tool nạp trực tiếp từ mã nguồn, bỏ nạp đường dẫn cũ và chọn [manifest.json](PhotoMasterBridge/manifest.json) ở vị trí mới. Nếu đã cài Bridge 4.3.5 ở thư mục Adobe riêng, chỉ cần chọn lại tệp chạy trong panel. Nếu còn Bridge 2.1.0, cập nhật qua Setup và mở lại Photoshop. Chỉ nạp một Bridge.

## Phát triển

Chạy các lệnh sau từ thư mục ứng dụng trong môi trường phát triển có đủ thư viện Python và Node.js.

```sh
python -I build/release.py check
python -m unittest discover -s tests
python tests/check_display.py
python tests/check_preferences.py
python tests/check_edits.py
python tests/check_regions.py
python tests/check_modal_preview.py
node tests/test_tabs.cjs
node tests/test_photoshop.cjs
```

Kiểm tra thêm trên Windows với Photoshop thật khi sửa Bridge. Thử mở ảnh, xem bằng PS, xuất F2, hủy tác vụ và mở lại Photo Master trong khi Photoshop vẫn chạy.

Xem [hướng dẫn sử dụng](docs/USAGE.md) và [hướng dẫn đóng gói](docs/BUILD.md).

## Lịch sử phiên bản

[Lịch sử từ 2.0.0 đến bản hiện tại](https://github.com/HxTruongVn/PhotoMaster/blob/main/MD/CHANGELOG.md) được duy trì tại một nơi để tránh sai lệch giữa các bản sao.
