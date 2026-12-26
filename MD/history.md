# Photo Master · Lịch sử quyết định phát triển

[Hướng dẫn](README.md) · [Thay đổi theo phiên bản](CHANGELOG.md) · [Kiến trúc hiện hành](ARCHITECTURE.md) · [Việc cần xác minh](TODO.md)

Nhật ký này giải thích vì sao Photo Master thay đổi cách hoạt động. Các mốc đến 4.3.5 được tổng hợp hồi cứu từ trao đổi phát triển và [32 mốc phiên bản](https://github.com/HxTruongVn/PhotoMaster/commit/ce404fe3fd6dd42640db0db07c791e1194022986). Một số phiên bản được đưa lên GitHub cùng đợt. Liên kết Git chỉ trỏ tới commit có thật.

## 2.0.0–2.2.0 · Giữ hai chế độ và hai mức xem trước

Người dùng muốn làm ảnh trên máy không có Photoshop, đồng thời giữ khả năng chỉnh tiếp trên lớp khi mở từ UXP. Bản độc lập xử lý tại máy. Bản kết nối có thể dùng Select Subject và lưu PSD có lớp.

Khi thay nền, người dùng cần thấy ngay phần tóc, tai và vai để sửa mặt nạ. Từ 2.2.0, bản kết nối cũng dùng xem nhanh tại máy. Nút **Xem bằng PS** vẫn cần thiết để kiểm tra kết quả do Photoshop dựng.

## 3.0.0–3.5.0 · Tách cách khởi chạy khỏi nơi cài đặt

Việc di chuyển thư mục ứng dụng và cài Bridge vào thư mục Adobe là hai thao tác riêng. Dự án tách hai tệp khởi chạy, dùng chung môi trường Python, lưu tùy chọn cá nhân trong JSON và cho phép chọn riêng nơi cài Bridge. Khi chuyển thư mục, cần kiểm tra lại tệp chạy mà panel đã ghi nhớ.

Quy trình đóng gói Windows được chuẩn bị riêng để vẫn có thể chạy trực tiếp mã nguồn trong quá trình phát triển.

## 3.6.0–3.8.0 · Để người dùng chỉnh ảnh trong Photoshop mà không bị gián đoạn

Việc liên tục lấy lại tài liệu làm gián đoạn thao tác trong Photoshop. [Bản 3.6.0](https://github.com/HxTruongVn/PhotoMaster/commit/1baf9152d3f1fb362208a4f19a0853ddbd7a3a9e) bỏ kiểm tra tab định kỳ và cho phép chủ động lấy ảnh. Đến 3.8.0, ứng dụng tự đồng bộ khi người dùng quay lại Photo Master. Kiểm tra kết nối và đọc nội dung tài liệu là hai hoạt động riêng.

## 3.7.0–4.0.1 · Dùng lại vùng đã phân tích

Vẽ mặt nạ trong ứng dụng khó chính xác và mất thời gian khi xử lý cả thư mục. Dự án lần lượt bổ sung lớp bảo vệ, nhận vùng chọn từ Photoshop và tự phân vùng từng ảnh. Ba nhóm công cụ cân vai, màu và ánh sáng, trang phục dùng chung kết quả phân tích của từng ảnh.

Có trường hợp tăng cân vai lên 100% vẫn khó nhận thấy thay đổi. Bản 4.0.1 bổ sung cách đo theo viền áo và trục mắt, dùng điểm khớp vai khi viền áo không rõ.

## 4.1.0–4.1.3 · Làm rõ trạng thái cài đặt

Người dùng từng phải chép Bridge thủ công và gặp cửa sổ Setup mất phản hồi khi cập nhật. Setup bổ sung tìm nơi cài, sao lưu, kiểm tra tệp, hiển thị bước chạy và thời gian chờ. Tệp đã chép đúng vẫn cần được Photoshop nạp. Xem tiêu chí kiểm tra PM005 trong [TODO](TODO.md).

## 4.1.4–4.2.0 · Cho phép kiểm tra và tinh chỉnh quyết định tự động

Người dùng khó nhận biết mức chỉnh sáng da, màu da và tóc. Thanh trượt hiển thị mức chỉnh và cho phép can thiệp riêng từng mục. Quy tắc đo được đưa vào JSON để có thể điều chỉnh độc lập với cách dựng ảnh. Python phân tích và đề xuất mức chỉnh. Mỗi chế độ thực thi bằng công cụ phù hợp.

Trong cùng giai đoạn, việc xếp in được tách khỏi ứng dụng. Từ 4.1.8, người dùng có thể chuyển ảnh cho ứng dụng ngoài tùy chọn. Hai chế độ dùng chung nơi lưu và bản độc lập thêm hậu tố `T` để nhận biết nguồn xuất.

## 4.3.0–4.3.5 · Tách bù mép, xem thử và quản lý kết nối

Vùng cần bù phụ thuộc khung sau khi căn chỉnh. Dùng mặt nạ vùng thiếu giúp giới hạn xử lý dù có bật tách nền hay không. Xem nhanh ước lượng màu mép để phản hồi khi kéo thanh trượt. Khi xuất, bộ xử lý được chọn mới dựng kết quả đầy đủ.

Sau phản ánh cửa sổ kẹt ở “Đang dừng” và không kết nối lại khi mở app trong cùng phiên Photoshop, dự án tách xử lý hủy, giới hạn chờ dựng thử và kết nối lại Bridge. [Mã nguồn 4.3.5](https://github.com/HxTruongVn/PhotoMaster/commit/d43fa96c99020447f4ee82992c94b2122eeab2ac) đã có các thay đổi này. Các tình huống cần kiểm chứng trên máy thật nằm ở PM001–PM004 trong [TODO](TODO.md).

## 2026-12-26 · Duy trì lịch sử trên GitHub

Git lưu thay đổi từng dòng. [CHANGELOG](CHANGELOG.md) ghi chức năng và lỗi đã xử lý theo phiên bản. Tệp này giữ bối cảnh để người tiếp quản hiểu tại sao một phương án được chọn hoặc thay thế.

Khi có quyết định quan trọng, thêm mục mới ở cuối với ngày hoặc phiên bản, vấn đề thực tế, phương án đã chọn, hệ quả và bằng chứng nếu có. Nếu đổi hướng, dẫn lại mục cũ và ghi lý do. Giữ ý tưởng chưa triển khai tách khỏi hành vi đã có trong mã.

## 2026-12-26 · Gom công cụ theo thao tác

Trước đây người dùng bật tách nền ở bên phải rồi phải tìm cọ sửa mặt nạ trong menu dưới ảnh. Cửa sổ lớn còn kéo dài các thanh trượt đến gần nửa màn hình. Hai chế độ nay dùng chung năm nhóm thu gọn được, cho phép kéo vạch chia để ưu tiên ảnh. Các thao tác xem nằm dưới ảnh. Căn khung và chỉnh màu có nút đặt lại riêng để giữ phần việc đã hoàn tất. Mini giữ kích thước 240 × 36.

## 2026-12-26 · Đưa ứng dụng lên gốc kho mã

[Cây thư mục trước khi chuyển](https://github.com/HxTruongVn/PhotoMaster/tree/b544032864b923a362e489e0ff7804db36758a97) đặt ứng dụng mới bên trong bản 2.2.0. Hai Bridge 2.1.0 và 4.3.5 cùng ID khiến người dùng dễ chọn nhầm plugin. Bản 4.3.5 nay chạy tại gốc, dùng một bộ biểu tượng và một Bridge. Bản cũ vẫn tra được trong Git. Đường dẫn tệp chạy trong panel cần trỏ đến vị trí mới khi chạy trực tiếp từ repo.

## 2026-12-26 · Phân thanh công cụ theo công việc

Người dùng khó hiểu tên Dự án và phải tìm lệnh xem ảnh giữa các nút nhập, xuất. Thanh trên nay dành cho ảnh nguồn và menu phiên chỉnh sửa. Các thao tác xem và hoàn tác nằm dưới ảnh, ứng dụng ngoài ở cạnh nút xuất. Gợi ý phím tắt chỉ hiện tạm thời để người dùng vẫn đọc được kết quả xử lý. Giữ nguyên cách nhận F2 riêng của từng chế độ để tránh chạy lặp.


## 2026-12-26 · Tách vùng cần bù khỏi kết quả CAF

Kéo màu mép tạo vệt dài ở vai áo và khiến người dùng khó đánh giá ảnh sẽ xuất. Khi chỉnh khung, Photo Master chỉ tô vùng thiếu bằng màu cam. Ctrl+P dựng thử theo bộ xử lý đã chọn. F2 có thể dùng lại ảnh độc lập hoặc phần bù của Photoshop khi đầu vào còn khớp. Giữ thao tác dựng thử tùy chọn để người làm hàng loạt vẫn xuất thẳng.

## 2026-12-26 · Mở lại ứng dụng từ Bridge

Sau khi đóng Photo Master, người dùng phải chọn lại tệp chạy vì nút Kết nối lại chỉ mở WebSocket. Bridge nay thử kết nối trước và có thể gọi lại tệp người dùng đã chọn. Lệnh xuất chỉ có hiệu lực trên phiên đã phản hồi. Thử nghiệm mô phỏng đã qua, còn cần xác nhận trên Photoshop thật.

## 2026-12-26 · Tách gọi cửa sổ và xuất ảnh

Nút mở trên panel từng gửi lệnh xuất khi app đã kết nối. Người dùng muốn gọi app bằng Shift+F2 mà không xuất nhầm. Panel chỉ gọi cửa sổ, F2 riêng vẫn xuất ảnh. Để Shift+F2 hoạt động sau khi đóng app, bản Windows giữ một tiến trình chờ phím trong phiên Photoshop. Giữ Shift khi đóng để bỏ qua bước này.

## 2026-12-26 · Gọi trực tiếp từ nút Kết nối lại

Sau [lần sửa đầu](https://github.com/HxTruongVn/PhotoMaster/commit/f78fd74a9d438883a2bb21d674b374faf935d1f1), người dùng vẫn gặp tình trạng bấm Kết nối lại mà app không mở. Trước đây yêu cầu mở khi chưa kết nối phải chờ sự kiện lỗi hoặc hết hạn WebSocket. Panel R2 gọi tệp đã chọn ngay trong lần bấm và giữ thông báo lỗi khi thử nối nền. Chưa xác nhận nguyên nhân trên máy người dùng.

## 2026-12-27 · Bridge R3 trên nhánh phát triển 4.3.5

Việc đọc tài liệu liên tục dễ cản trở thao tác trong Photoshop. Bridge báo thay đổi, ứng dụng quyết định thời điểm lấy ảnh và chỉ lưu nguồn đủ kích thước vào bộ nhớ đệm. Để tận dụng cọ Photoshop, R3 mở bản tạm có Layer Mask và chỉ nhận lại mask sau xác nhận. Cần kiểm tra trên Windows với Photoshop thực trước khi đánh dấu hoàn tất các mục P0.

## 2026-12-27 · Chọn vùng trực tiếp sau Bridge R3

Việc mở thêm cửa sổ để tô vùng làm gián đoạn quá trình chỉnh ảnh. Cả hai chế độ dùng chung công cụ chọn trên ảnh và lịch sử hoàn tác cho nét, vùng bảo vệ và lớp trong Chỉnh vùng. Quét nhanh dùng màu liên thông, chọn bộ phận dùng lại phân tích chân dung. Giữ nguyên đường truyền mask với Bridge của [mốc R3](https://github.com/HxTruongVn/PhotoMaster/commit/f5c032a6baacd8761ce0df107f831d89e47ef1da).

## 2026-12-27 · Dùng chung thư mục Icon

Sau [bản chọn vùng](https://github.com/HxTruongVn/PhotoMaster/commit/fbfb4cfe1d0366c774bf6c4e1355e3b74da39b7f), các nút chứa cả tên và phím tắt chiếm nhiều chiều ngang của ảnh. Dùng nút vuông, đưa hướng dẫn xuống dưới và hiển thị thông số theo công cụ. Giữ chữ trên các nút xác nhận và giữ Setup độc lập với môi trường xử lý ảnh.
