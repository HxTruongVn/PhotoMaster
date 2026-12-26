# Photo Master 4.3.5

KẾT NỐI LẠI 4.3.5

Cập nhật cả ứng dụng và PhotoMaster Bridge qua Setup. Khởi động lại Photoshop một lần để nạp Bridge mới. Đóng Photo Master sẽ giữ Photoshop mở. Mở lại PhotoMaster_Photoshop.pyw hoặc dùng nút Mở Photo Master khi Bridge đã báo ngắt. Khi đã kết nối, nút này chạy F2. Bridge kiểm tra đường truyền mỗi 5 giây khi rảnh, không đọc tài liệu Photoshop. Khi mất kết nối, Bridge thử lại tự động. Nếu cần, bấm Kết nối lại trên bảng Bridge.

XEM BẰNG PS 4.3.4

Khi cần nạp tài liệu đang mở, nút Xem bằng PS tiếp tục dựng sau khi nạp thành công. Nếu Photoshop báo lỗi dựng, xem thông báo dưới cửa sổ và di chuột lên đó để đọc chi tiết. Nhật ký tại %LOCALAPPDATA%\PhotoMaster\logs\photomaster_errors.log. Thời gian chờ dựng bản xem PS được giới hạn ở 45 giây sau khi nạp nguồn. Nút Dừng vẫn dùng được. F2 giữ thời gian chờ cũ. Bridge 4.3.3 và 4.3.4 dùng chung giao thức 8.

SỬA LỖI DỪNG VÀ ĐÓNG CỬA SỔ 4.3.2

Khi mất kết nối trong lúc xuất hoặc xem bằng PS, ứng dụng hủy yêu cầu và mở lại các điều khiển. Sau khi bấm Dừng, nếu tác vụ chưa kết thúc sau 1,5 giây thì có thể chỉnh giao diện hoặc đóng app. Chờ tác vụ cũ kết thúc trước khi xuất hoặc xem bằng PS tiếp. Lệnh đóng cửa sổ tự hoàn tất sau khoảng chờ, không cần bấm nhiều lần. Hãy kiểm tra thư mục đầu ra trước khi xuất lại vì Photoshop có thể đã kịp lưu ảnh. Cập nhật cả Bridge để lệnh hủy chỉ áp dụng cho đúng yêu cầu.

EXTRACT CAF 4.3.3

Bật Tự bù mép CAF rồi chỉnh khung như thường. Bản xem nhanh dùng màu pixel gần nhất ở biên ảnh, không chạy mô hình bù. F2 và Xem bằng Photoshop dùng bộ xử lý đã chọn. Khi thay nền, chỉ nối phần chủ thể có mask từ 50% trở lên ngay sát mép bị cắt. Phần còn lại giữ màu nền. Đây là ước lượng theo biên, không xác định được hình dáng thật ngoài ảnh. Nếu ảnh không thiếu hoặc chỉ thiếu nền đã thay, bỏ qua bước sinh.

- Khi dùng Photoshop, cập nhật PhotoMaster Bridge lên 4.3.5 (giao thức 8) và bật sRGB. Đóng Photoshop trước khi cập nhật.
- Chọn bộ xử lý ngay cạnh Tự bù mép CAF. Telea chạy nhanh trên CPU, nên thử trước với mép nhỏ. PatchMatch là bản xấp xỉ để thử với hoa văn lặp. Big-LaMa dùng ONNX 512 × 512, có thể chậm và mất chi tiết nhỏ. Với Photoshop có thêm Content-Aware Fill trên bản sao tài liệu.
- Chỉ bấm Tải LaMa nếu cần. Dùng môi trường .venv của Setup, cần Internet để cài ONNX Runtime nếu thiếu và tải khoảng 209 MB. Ảnh xử lý tại máy. Nguồn https://huggingface.co/Carve/LaMa-ONNX, tệp lama_fp32.onnx, SHA-256 1faef5301d78db7dda502fe59966957ec4b79dd64e16f03ed96913c7a4eb68d6.
- Với Photoshop Content-Aware Fill, Python gửi vùng cần bù và mask ghép cùng lệnh dựng cuối. Bridge tạo lớp PM · CAF trên bản sao sau khi chỉnh ảnh. Khi dùng mô hình Python trong chế độ Photoshop, ứng dụng lấy thêm một bản xem đã chỉnh nếu có vùng thiếu. Bản độc lập ghép lớp RGBA trước khi lưu.
- Overlap từ 0 đến 10% tính theo cạnh ngắn đầu ra. Ví dụ cạnh 1.200 px, 1% lấn 12 px để xử lý. Feather 0% chỉ ghép vào vùng thiếu. Muốn làm mềm đường nối, đặt Feather đến 5%, tối đa bằng Overlap. JPEG có thể làm thay đổi pixel khi nén. Khung đủ ảnh sẽ bỏ qua bước bù.
- F2 và hàng loạt dùng chung khung đã căn. Chỉnh Overlap và Feather ngay bên dưới Tự bù mép CAF. Không cần mở lại ảnh hoặc lưu thông số riêng. Cửa sổ CAF tự do và chức năng xuất PNG riêng đã được bỏ.

CẢI TIẾN TỪ 4.2.0

- Bản độc lập → Mô hình → Tự động · Phối hợp. Tải MODNet nếu cần. Vùng áo chỉ được bù khi có vùng người đủ tin cậy ở cả hai mask. Giữ MediaPipe trên máy yếu. Không thay đổi mô hình đã chọn khi nâng cấp.
- Tinh chỉnh viền giúp giảm ám màu khi phông hai bên tương đối đồng nhất. Không sửa mask vẽ tay. Khi Căn đỉnh tóc bật, bỏ qua vệt mảnh nối với tóc. Nếu ảnh có mũ hoặc che mặt, kiểm tra lại bằng mắt.
- Di chuột lên dòng gợi ý dưới nhóm Chân dung để xem số đo sau một lần chỉnh tự động trên ảnh đơn. Mức 0% có thể do ảnh nằm trong khoảng mục tiêu. Kiểm tra bản xem bằng PS trước khi in.
- Thử CPU trên hai ảnh cắt từ màn hình có áo xanh và áo xám. Mỗi mô hình chạy hai lượt, đo lượt hai. MediaPipe 34/51 ms, MODNet 308/275 ms, phối hợp 342/282 ms, IS-Net 1679/1578 ms. Số đo chỉ dành cho bước tách nền trên hai khung nhỏ. Không có mask chuẩn để kết luận độ chính xác tổng quát.

## CỬA SỔ VÀ XUẤT ẢNH 4.3.4

- Kéo viền hoặc góc cửa sổ mở rộng. Dùng thanh tiêu đề Windows để kéo sang cạnh màn hình hoặc nhấn Win + ← / → khi Snap được bật. Dưới 810 điểm giao diện, ảnh ở trên và bảng chỉnh ở dưới. Bấm logo để đổi giữa cửa sổ thường và Mini 240 × 36.
- Căn đỉnh tóc dùng vùng người MediaPipe, khoảng cách hai mắt và cằm. Nếu đủ tin cậy, app chừa khoảng 10% trên đầu, có thể giảm tỉ lệ mặt. Nếu không, app giữ thông số tay. Kiểm tra lại với mũ, tóc cao, đầu bị cắt hoặc nghiêng. Tắt ô này để nhập độ cao mặt.
- Cài đặt → Vá lỗ nhỏ trong vùng người. Mặc định bật. Chỉ bù vùng kín nhỏ bên trong mặt và các vùng đã phân tích như cổ, áo. Không áp dụng lên mask chỉnh tay.
- Bản độc lập → Mô hình → Tải MODNet… để cài ONNX Runtime nếu thiếu và tải trọng số về %LOCALAPPDATA%/PhotoMaster/models. Nguồn https://huggingface.co/Xenova/modnet, kiểm tra SHA-256 trước khi dùng. Sau khi tải, Tự động · Phối hợp dùng MODNet và đối chiếu phần thân dưới với MediaPipe. Khi thiếu MODNet, app dùng MediaPipe. Photoshop giữ Select Subject và bản xem nhanh cục bộ.
- In đúng mm đổi kích thước ảnh chính theo DPI, ví dụ 4 × 6 cm ở 300 DPI là 472 × 709 px. Mặc định tắt để giữ cỡ số của preset. Tránh bật khi nơi nhận yêu cầu số pixel cố định.
- Lưu vào dùng chung cho hai chế độ. Lần nâng cấp đầu ưu tiên thư mục Photoshop, sau đó đến bản độc lập. Thay đổi ở một bên được cập nhật khi chuyển cửa sổ hoặc trước lần xuất sau. Tệp output.json nằm cạnh cấu hình riêng của từng chế độ.
- Ví dụ trong 2026/thang 12, bản Photoshop lưu 26-9h5m8.jpg và bản độc lập lưu 26-9h5m8T.jpg. Chỉ nối _1, _2 khi trùng. PSD, Digital và Masks theo cùng tên cơ sở. Thư mục báo cáo phân vùng là dữ liệu riêng.
- Ứng dụng ngoài → Chọn… → đặt tên → Thêm. Chọn một dòng để sửa, gỡ hoặc mở ứng dụng tin cậy. Hỗ trợ .exe, .py, .pyw. Nếu cần, chọn Python riêng. Gỡ chỉ xóa lối tắt trong external_apps.json. Hai chế độ dùng chung danh sách. Hãy đăng ký lại lối tắt cũ nếu cần. App không tự chạy chương trình khác khi xuất, không gửi ảnh hay tham số.
- Ảnh số… → Giới hạn JPEG (KB) tạo thêm tệp trong Digital. Giữ số pixel, báo lỗi nếu không đạt giới hạn với chất lượng tối thiểu. Bản Photoshop dùng JPEG đã xuất làm nguồn cho các bản phụ. Không gửi lệnh đến máy in.
- Lưu cài đặt từng chế độ qua JSON. Các dự án cũ vẫn đọc được. Hãy giữ bản gốc nếu cần mở dự án bằng 4.1.5.

## CHÂN DUNG 4.3.4

Tích ô cạnh thanh trượt để tự tính. Mức 0% giữ nguyên ảnh. Màu da chỉnh độ bão hòa, không đổi tông màu. Sáng tóc chỉ nâng tóc tối. Vai 100% là mức bù theo độ lệch đo được.
Kéo thanh rồi thả để áp dụng riêng mục đó. Dấu * đánh dấu mức tay khác 0. Tích lại để tính lại. Đặt lại trong nhóm Chân dung chỉ xóa bốn mức ở nhóm này.
Chỉnh sửa vùng → Tinh chỉnh và trang phục cho phép xem trước khi kéo và nhập số chính xác. Hủy để bỏ thay đổi trong cửa sổ này.
Hàng loạt hiển thị Auto thay cho số cố định. Khi kéo sang mức tay, mức đó áp dụng cho cả thư mục. Những mục còn tích vẫn tính riêng từng ảnh.

## QUY TẮC CHÂN DUNG · PHIÊN BẢN 1

Cài đặt → Mở quy tắc chân dung (JSON)… tạo và mở PortraitRules.local.json cạnh mã nguồn, hoặc trong %LOCALAPPDATA%/PhotoMaster khi chạy bản đóng gói. Chỉ sửa tệp local. Nếu chuyển cả thư mục, giữ cả tệp này. Đổi tên tệp local để quay về Presets/PortraitRules.json. Bản local là toàn bộ quy tắc, sẽ giữ nguyên khi cập nhật từ ZIP. So sánh với bản mặc định mới trước khi dùng các tham số mới.

Lưu JSON dạng UTF-8, dùng dấu chấm cho số thập phân. Không thêm chú thích, trường lạ hoặc khóa trùng. Lỗi quy tắc sẽ báo tên tệp và dừng lần chỉnh đó. Mở lại Tinh chỉnh hoặc bật lại Auto để tính lại. Lớp đã lưu giữ kết quả cũ đến khi tính lại. Mỗi lượt xuất thư mục chốt một bộ quy tắc, ghi bản sao và mã nhận diện cạnh Ket_qua.csv. Xem cột Mục tiêu để biết vì sao từng ảnh được chỉnh.

- light đo trung vị độ sáng L của mặt và chỉnh mặt cùng cổ. Khoảng giữ nguyên 158–177, giới hạn ±16%. Ví dụ L = 140 cho kết quả +13%. Thay max_change_pct thành 8 để giới hạn còn +8% trong ví dụ này.
- saturation đo trung vị kênh S của HSV trên mặt, chỉnh mặt cùng cổ. Giữ nguyên 54–78 hoặc dưới 12 để tránh tăng màu ảnh gần trung tính. Giới hạn ±16%.
- hair đo trung vị L của tóc. Giữ nguyên 60–255 và mức 0. Nâng tối đa 24% theo mặc định. Có thể đổi target_max nếu cần hạ sáng.
- Ba mục trên dùng thang 0–255. Chỉ đo điểm có mask ≥ mask_min (mặc định 151), cần tối thiểu min_pixels (20) trên ảnh phân tích. Thiếu điểm thì yêu cầu kiểm tra. Các ngưỡng này chỉ dùng để đo, viền khi áp dụng vẫn theo mask mềm. Dưới skip_below thì giữ nguyên. Ngoài khoảng target_min đến target_max, tính phần trăm đến biên gần nhất, làm tròn rồi giới hạn bởi max_change_pct. Đây là mức đề xuất, màu sau ghép mask có thể khác mục tiêu. Mức tay thay thế Auto từng mục.
- balance đo độ lệch viền áo hai bên theo trục mắt, dự phòng bằng khớp vai. strength_pct là tỉ lệ bù, ignore_below_px bỏ qua độ lệch nhỏ trên ảnh phân tích. Nếu vượt reject_above_span_pct phần trăm khoảng cách hai vai thì dừng để xem lại. Mỗi bên dịch tối đa max_move_per_side_pct phần trăm khoảng vai, sau khi cộng độ nâng tay. Hai giới hạn an toàn tối đa là 25 và 7.5.
- shirt và garment kiểm tra min_confidence của vùng áo. garment kiểm tra thêm max_margin_pct, tối đa 15% chiều rộng. Giữ vùng bảo vệ đầu, tóc, cổ. Chọn mẫu áo và bão hòa áo vẫn do người dùng quyết định. Cảnh báo phân vùng, thiếu mốc và giới hạn của thanh trượt vẫn có hiệu lực.
- Định dạng schema 1 chỉ hỗ trợ các khóa đã liệt kê. Tách nền, lấp mép, DPI, căn khung và làm nét mắt vẫn theo tùy chọn của từng bản.

## THỰC THI

Bản độc lập và xem nhanh dùng ảnh RGB cục bộ. Photoshop cần Bridge 4.3.5 (giao thức 8), bật sRGB. Với các lớp mới, UXP nhận mục tiêu và mask, dùng Curves cho sáng, Hue/Saturation cho bão hòa. Làm mịn vùng dùng Gaussian Blur. UXP lấy pixel từ bản sao Photoshop và dùng lưới dịch chuyển Python để cân vai. Lớp áo PNG đã căn, vùng sao chép và lớp pixel cũ không có thông số vẫn chuyển RGB kèm mask. Khi lưu PSD có lớp, mở Smart Object PM · Chân dung để chỉnh các lớp bên trong. Kiểm tra bằng Xem bằng PS trước khi xuất. Kết quả có thể khác xem nhanh, nhất là bão hòa và viền tóc.

## CÀI VÀ CẬP NHẬT BRIDGE 4.3.5

1. Nếu đang dùng 4.1.1 đến 4.3.4, đóng Photo Master và Photoshop. Mở Setup.cmd → Quản lý cài đặt → Cập nhật từ ZIP, chọn ZIP 4.3.5. Nếu có câu hỏi “Đồng bộ cả Bridge”, chọn Hủy ở câu hỏi này để chỉ cập nhật app. Mở lại Setup.cmd của bản mới. Nếu Setup cũ bị đơ, kiểm tra hộp thoại cấp quyền bằng Alt+Tab. Khi phiên cũ đã kết thúc, có thể giải nén bản mới vào thư mục riêng và chạy Setup.cmd từ đó. Không cần xóa .venv cũ.
2. Chọn Kết nối Photoshop. Setup tìm thư mục Bridge theo mã plugin tại một số vị trí Adobe và vị trí đã lưu. Nếu có nhiều bản, chọn đúng bản đã hoạt động. Nếu Photoshop ở ổ khác, dùng Chọn PS… hoặc chọn trực tiếp nơi cài.
3. Bấm Cài / cập nhật. Nếu chưa có đúng đường dẫn trong danh sách, dùng Chọn nơi cài… để chọn thư mục cha mà anh vẫn chép plugin vào, hoặc chính thư mục PhotoMasterBridge. Kiểm tra vị trí trước khi đồng ý. Không dùng thư mục nguồn PhotoMasterBridge làm đích chép.
4. Setup so sánh năm tệp, sao lưu bản cũ vào %LOCALAPPDATA%\PhotoMaster\backups\Bridge, chép và kiểm tra lại. Có thể sửa bản thiếu tệp nếu manifest.json còn đúng ID. Windows có thể hỏi quyền ghi khi cài vào Program Files. Chỉ cấp quyền cho gói tin cậy. Thư mục lưu trong %LOCALAPPDATA%\PhotoMaster\bridge.json.
5. Mở lại Photoshop, kiểm tra Plugins → PhotoMaster Bridge. Lần đầu hoặc sau khi đổi vị trí app, chọn PhotoMaster_Photoshop.pyw trong panel nếu cần. Nếu Photoshop không tự nhận thư mục plugin, dùng UXP Developer Tool để Add Plugin → chọn manifest.json tại nơi cài → Load. Không nạp cùng một plugin từ hai nơi. Bản nguồn không kèm .ccx.
6. Bản 4.3.4 hiển thị bước đang chạy và số giây chờ. Nếu có lỗi, mở Nhật ký để xem bước cuối trong setup.log. Nếu hết 120 giây chờ tiến trình chép có quyền quản trị, hãy kiểm tra tiến trình đã kết thúc trước khi thử lại.
7. Trạng thái tệp khớp chỉ xác nhận dữ liệu trên đĩa. Kiểm tra panel và trạng thái kết nối trong ứng dụng để xác nhận Photoshop đã nạp Bridge.


Giải nén vào thư mục mới có quyền ghi trên Windows x64. Mở **Setup.cmd** để chuẩn bị môi trường và chọn nơi cài PhotoMaster Bridge. Giữ bản cũ riêng đến khi thử xuất thành công.

| Nhu cầu | Tệp |
|---|---|
| Độc lập | PhotoMaster_Standalone.pyw |
| Photoshop và đường dẫn chọn trong UXP | PhotoMaster_Photoshop.pyw |
| Khởi động khi Windows chưa liên kết .pyw | tools/Start_Standalone.cmd hoặc tools/Start_Photoshop.cmd |
| Hướng dẫn thao tác | HUONG_DAN.txt |
| Chuẩn bị phát hành sau này | docs/BUILD.md |

Đã bỏ hai tên cũ PhotoMaster.pyw và chinh_anh.pyw. Hãy đổi lối tắt. Bridge chỉ mở Photo Master và thực hiện các lệnh liên quan đến Photoshop. Danh sách mở công cụ Python khác đã được gỡ khỏi panel. Các tệp Python riêng của người dùng vẫn giữ nguyên.


## Mini và cửa sổ thông minh

- Mini có kích thước 240 × 36 theo tỉ lệ hiển thị Windows. Thanh gồm logo, Xuất ảnh F2 và Đóng. Bấm logo để đổi giữa Mini và cửa sổ đầy đủ. Kéo khoảng trống để di chuyển tạm thời.
- Mini nằm sát mép trên vùng làm việc, lùi 160 px từ bên phải. Dùng Ctrl+, để chỉnh khoảng lùi. Mở rộng sẽ trả lại vị trí và kích thước cửa sổ đầy đủ.
- Bản độc lập mặc định dùng cửa sổ thông thường. Bản Photoshop mặc định chỉ nổi khi Photoshop ở phía trước, tự thu về Mini khi trở lại Photoshop. Có thể tắt tự thu trong Cài đặt. Chế độ thông minh theo dõi cửa sổ Windows, không dùng bước này để đọc ảnh.
- Khi chuyển sang ứng dụng khác, chế độ thông minh bỏ ghim. Khi thu nhỏ Photoshop, Photo Master thu nhỏ theo nếu không bận. Chỉ tự hiện lại khi chính app đã tự thu xuống thanh tác vụ. Không tự đổi kích thước trong khi đang chỉnh mask, mở hộp thoại hoặc xuất ảnh.
- Bấm Ghim trên thanh tiêu đề đầy đủ để luôn nổi, bấm lại để trở về chế độ trước. Trong Cài đặt của bản liên kết có thể bỏ chọn Đóng Photo Master khi thoát Photoshop.
- Từ bản 4.1.0 có thể chạy Setup.cmd → Quản lý cài đặt → Cập nhật từ ZIP và chọn gói 4.3.5. Mở lại Setup.cmd sau khi cập nhật. Bản Photoshop phải cập nhật cả Bridge 4.3.4.

## Quản lý cài đặt

Mở **Setup.cmd → Quản lý cài đặt…**. Hãy đóng Photo Master trước khi bảo trì và Unload plugin trước khi thay đổi Bridge.

- **Cài vào thư mục riêng** chép bộ nguồn sạch vào thư mục con PhotoMaster trong vị trí đã chọn. Dùng cửa sổ Setup mới để cài thư viện, chọn nơi cài Bridge và mở app. Mở Setup.cmd tại chính bản cài đó khi muốn quản lý. Chạy trực tiếp từ ZIP đã giải nén vẫn được hỗ trợ.
- **Kiểm tra tệp và Bridge** so sánh tệp với danh sách phát hành. **Sửa môi trường Python** tạo lại .venv và thử nạp thư viện. Nếu gặp lỗi, Setup cố gắng trả lại môi trường cũ. Cần Internet để cài gói.
- **Cập nhật từ ZIP** nhận gói nguồn phiên bản cao hơn có release.json do build/source_zip.py tạo. Chỉ dùng gói tin cậy. Từ 4.0.1 hãy giải nén 4.3.4 riêng. Cập nhật dừng khi gặp tệp phát hành đã sửa. Khi phát triển, giữ bản cài thử và thư mục viết mã tách riêng.
- **Quay lại phiên bản trước** đổi bộ mã hiện tại với .pm-previous.zip. Sau cập nhật hoặc quay lại, chạy lại Setup.cmd để kiểm tra thư viện và cập nhật Bridge riêng theo nhu cầu. Chỉ giữ một phiên bản trước. Môi trường và cấu hình cá nhân được giữ riêng. Khi đổi phiên bản từ Setup 4.3.4, có thể chọn đồng bộ cả Bridge ở vị trí đã lưu.
- **Gỡ Bridge** chỉ gỡ năm tệp trùng bản đi kèm tại vị trí đã đăng ký riêng. Bản sao nằm trong %LOCALAPPDATA%\PhotoMaster\backups\Bridge. Nếu dùng chung Bridge với bản khác, hãy giữ lại. Cần tự Unload và bỏ mục plugin trong UXP Developer Tool.
- **Gỡ bản cài riêng** chỉ áp dụng với bản do Setup cài và có biên nhận. Giữ nguyên tệp riêng, tệp đã sửa, cấu hình, ảnh, dự án và bản sao. Không gỡ Python hệ thống. Bản chạy trực tiếp cho phép tách môi trường mà vẫn giữ mã nguồn. Nếu muốn giải phóng dung lượng, chọn chuyển .venv vào Thùng rác và kiểm tra hộp thoại Windows. Nếu không chọn, môi trường được đổi tên .venv-old-… và vẫn chiếm dung lượng.

## Thử nhanh

1. Mở một ảnh chân dung. Bật từng ô Vai, Sáng da, Màu da, Tóc. Lần đầu phân vùng cần Internet để tải khoảng 16 MB. Nếu kết quả đã nằm trong khoảng mục tiêu, hiệu ứng có thể bằng 0.
2. Chọn **Chỉnh sửa vùng** để tinh chỉnh, ghép mẫu áo PNG, chỉnh lớp hoặc nhập vùng chọn Photoshop. Mở **Nền và mở rộng** để sửa mask nền. Giữ Auto cho các trường cần tính lại trên từng ảnh. Nới biên áo có giá trị mặc định 4% chiều rộng ảnh.
3. Chọn **Dự án** để lưu .pmproj. Khi mở lại, nạp đúng ảnh gốc trước. Tệp dự án chứa các phần ảnh đã chỉnh và mask, cần giữ riêng tư. Để chỉnh lại mẫu trang phục, giữ cả PNG gốc.
4. Với thư mục, bật Hàng loạt, chọn Nguồn và bật Tự phân vùng. Chọn hiệu ứng rồi nhấn F2. Lọc nghiêm ngặt chuyển mọi ảnh có cảnh báo sang danh sách kiểm tra. Cài đặt chứa tùy chọn lưu mask phân vùng và thư mục Icon.

## Bảo trì

- main.py chọn chế độ. tools/launch_app.py gọi môi trường của bản nguồn. build/build.cmd check chỉ kiểm tra cấu trúc.
- photomaster/core quản lý ảnh, phân vùng, phép chỉnh và dự án. photomaster/ui/edits.py quản lý lịch sử và nháp. Hai thư mục standalone và photoshop chứa quy trình riêng của từng chế độ.
- Máy ít tài nguyên giảm số luồng OpenCV và số phiên chỉnh trong RAM. Đây là xử lý CPU và ghép mẫu có sẵn. Gói không kèm mô hình sinh áo, dịch vụ từ xa hoặc EXE.

## Cài Bridge riêng

Chọn thư mục cha để chép 5 tệp vào PhotoMasterBridge, hoặc chọn chính thư mục plugin đã có. Vị trí lưu trong `%LOCALAPPDATA%\PhotoMaster\bridge.json`. Bấm **Tìm manifest.json** để lấy đúng đường dẫn khi thêm plugin trong UXP Developer Tool. Khi chỉ di chuyển ứng dụng, chọn lại .pyw trong Bridge. Không cần di chuyển plugin. Bản Độc lập không yêu cầu cài Bridge.

## Kiểm tra

Chạy tại thư mục chứa README.md. Hai bài kiểm tra JavaScript cần Node.js, ứng dụng không cần Node.js khi chạy.

```powershell
python -m unittest discover -s tests -v
python tests/check_edits.py
python tests/check_regions.py
python tests/check_preferences.py
python tests/check_display.py
python tests/check_modal_preview.py
node tests/test_tabs.cjs
node tests/test_photoshop.cjs
```

Các bài kiểm tra JavaScript mô phỏng Photoshop. Dùng mục Kiểm tra lần đầu trong HUONG_DAN.txt để kiểm tra trên Windows với Photoshop thật.
