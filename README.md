# Photo Master

Mã nguồn hiện tại nằm trong [Dual_PS_Sync/PhotoMaster](Dual_PS_Sync/PhotoMaster/). Các tệp nằm trực tiếp trong `Dual_PS_Sync` thuộc bản cũ.

## Tài liệu dự án

- [Hướng dẫn sử dụng và xử lý sự cố](MD/README.md)
- [Kiến trúc và luồng dữ liệu](MD/ARCHITECTURE.md)
- [Hướng dẫn làm việc cho AI](MD/AGENTS.md)
- [Việc cần làm và tiêu chí kiểm tra](MD/TODO.md)
- [Lịch sử phiên bản](MD/CHANGELOG.md)
- [Lịch sử quyết định phát triển](MD/history.md)

Khi làm việc với AI, đọc [MD/AGENTS.md](MD/AGENTS.md) trước khi sửa mã.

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

[Lịch sử từ 2.0.0 đến bản hiện tại](MD/CHANGELOG.md) được duy trì tại một nơi để tránh sai lệch giữa các bản sao.
