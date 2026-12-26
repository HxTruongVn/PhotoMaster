# Photo Master 4.3.5 · Windows 10/11 x64

## KẾT NỐI LẠI 4.3.5

Cập nhật cả ứng dụng và PhotoMaster Bridge qua Setup. Khởi động lại Photoshop một lần để nạp Bridge mới. Đóng Photo Master sẽ giữ Photoshop mở. Mở lại PhotoMaster_Photoshop.pyw hoặc dùng nút Mở Photo Master khi Bridge đã báo ngắt. Khi đã kết nối, nút này đưa cửa sổ ra trước. Bridge kiểm tra đường truyền mỗi 5 giây khi rảnh, không đọc tài liệu Photoshop. Khi mất kết nối, Bridge thử lại tự động. Trên panel 4.3.5 · R3, vào Cài đặt và hỗ trợ. Kết nối lại kiểm tra phiên đang mở hoặc gọi trực tiếp tệp đã lưu khi chưa kết nối. Nếu Windows nhận lệnh nhưng app chưa kết nối sau 10 giây, Bridge báo chậm và tiếp tục thử nối. Nút này không xuất ảnh. Chọn Photo Master… dùng cho lần đầu hoặc khi thay đổi tệp chạy.

### Sửa mask trong Photoshop

1. Mở ảnh đơn và bấm **Sửa mask trong PS…**. Nút này bật Tách nền. Chọn chủ thể hoặc lớp chỉnh vùng đủ điều kiện. Các lớp có biến dạng hoặc mở rộng chưa hỗ trợ trao đổi mask.
2. Trong Photoshop, giữ nguyên tab nguồn. Trên bản **PM Mask**, chỉ tô Layer Mask đã chọn. Trắng giữ, đen bỏ. Với lớp cục bộ, chỉ tô trong hình chữ nhật có dữ liệu. Đừng cắt, xoay hoặc đổi kích thước bản tạm.
3. Trở lại hộp thoại Photo Master để xem mask nhỏ. Chế độ thủ công cần bấm **Cập nhật**. Nếu sai tab, chọn lại bản PM Mask. Nếu ảnh gốc vừa đổi, hủy và lấy lại ảnh.
4. **Nhận và đóng bản tạm** chỉ lấy mask. Mọi thay đổi khác trên bản sao sẽ mất. **Hủy** giữ bản tạm đã sửa trong PS để tự kiểm tra. Khi mất kết nối, kiểm tra tab tạm còn mở trước khi thử lại.
5. Dùng Ctrl+P kiểm tra trước F2. **Dừng tác vụ** trên Bridge gửi yêu cầu dừng ở bước Photoshop cho phép. Kiểm tra tệp đã ghi trước khi xuất lại.


## DỰNG THỬ TRONG PHOTOSHOP

Khi cần nạp tài liệu đang mở, nút Dựng thử tiếp tục dựng sau khi nạp thành công. Nếu Photoshop báo lỗi dựng, xem thông báo dưới cửa sổ và di chuột lên đó để đọc chi tiết. Nhật ký tại %LOCALAPPDATA%\PhotoMaster\logs\photomaster_errors.log. Thời gian chờ dựng bản xem PS được giới hạn ở 45 giây sau khi nạp nguồn. Nút Dừng vẫn dùng được. F2 giữ thời gian chờ cũ. Bridge 4.3.3 và 4.3.4 dùng chung giao thức 8.

## SỬA LỖI DỪNG VÀ ĐÓNG CỬA SỔ 4.3.2

Khi mất kết nối trong lúc xuất hoặc dựng thử, ứng dụng hủy yêu cầu và mở lại các điều khiển. Sau khi bấm Dừng, nếu tác vụ chưa kết thúc sau 1,5 giây thì có thể chỉnh giao diện hoặc đóng app. Chờ tác vụ cũ kết thúc trước khi xuất hoặc dựng thử tiếp. Lệnh đóng cửa sổ tự hoàn tất sau khoảng chờ, không cần bấm nhiều lần. Hãy kiểm tra thư mục đầu ra trước khi xuất lại vì Photoshop có thể đã kịp lưu ảnh. Cập nhật cả Bridge để lệnh hủy chỉ áp dụng cho đúng yêu cầu.

## EXTRACT CAF 4.3.3

Bật Tự bù mép CAF rồi chỉnh khung như thường. Khi chỉnh khung, màu cam đánh dấu vùng thiếu. Nhấn Ctrl+P để dựng thử hoặc F2 để xuất ngay. Với ảnh đơn chưa thay đổi, F2 dùng lại ảnh đủ độ phân giải ở bản độc lập hoặc phần CAF ở bản Photoshop. Cập nhật Bridge để dùng lại phần bù do Photoshop tạo. Màu cam không xuất hiện trên ảnh xuất. F2 và Dựng thử dùng bộ xử lý đã chọn. Khi thay nền, chỉ nối phần chủ thể có mask từ 50% trở lên ngay sát mép bị cắt. Phần còn lại giữ màu nền. Đây là ước lượng theo biên, không xác định được hình dáng thật ngoài ảnh. Nếu ảnh không thiếu hoặc chỉ thiếu nền đã thay, bỏ qua bước sinh.

- Khi dùng Photoshop, cập nhật PhotoMaster Bridge lên 4.3.5 (giao thức 8) và bật sRGB. Đóng Photoshop trước khi cập nhật.
- Chọn bộ xử lý ngay cạnh Tự bù mép CAF. Telea chạy nhanh trên CPU, nên thử trước với mép nhỏ. PatchMatch là bản xấp xỉ để thử với hoa văn lặp. Big-LaMa dùng ONNX 512 × 512, có thể chậm và mất chi tiết nhỏ. Với Photoshop có thêm Content-Aware Fill trên bản sao tài liệu.
- Chỉ bấm Tải LaMa nếu cần. Dùng môi trường .venv của Setup, cần Internet để cài ONNX Runtime nếu thiếu và tải khoảng 209 MB. Ảnh xử lý tại máy. Nguồn https://huggingface.co/Carve/LaMa-ONNX, tệp lama_fp32.onnx, SHA-256 1faef5301d78db7dda502fe59966957ec4b79dd64e16f03ed96913c7a4eb68d6.
- Với Photoshop Content-Aware Fill, Python gửi vùng cần bù và mask ghép cùng lệnh dựng cuối. Bridge tạo lớp PM · CAF trên bản sao sau khi chỉnh ảnh. Khi dùng mô hình Python trong chế độ Photoshop, ứng dụng lấy thêm một bản xem đã chỉnh nếu có vùng thiếu. Bản độc lập ghép lớp RGBA trước khi lưu.
- Overlap từ 0 đến 10% tính theo cạnh ngắn đầu ra. Ví dụ cạnh 1.200 px, 1% lấn 12 px để xử lý. Feather 0% chỉ ghép vào vùng thiếu. Muốn làm mềm đường nối, đặt Feather đến 5%, tối đa bằng Overlap. JPEG có thể làm thay đổi pixel khi nén. Khung đủ ảnh sẽ bỏ qua bước bù.
- F2 và hàng loạt dùng chung khung đã căn. Chỉnh Overlap và Feather ngay bên dưới Tự bù mép CAF. Không cần mở lại ảnh hoặc lưu thông số riêng. Cửa sổ CAF tự do và chức năng xuất PNG riêng đã được bỏ.

## CẢI TIẾN TỪ 4.2.0

- Bản độc lập → Mô hình → Tự động · Phối hợp. Tải MODNet nếu cần. Vùng áo chỉ được bù khi có vùng người đủ tin cậy ở cả hai mask. Giữ MediaPipe trên máy yếu. Không thay đổi mô hình đã chọn khi nâng cấp.
- Tinh chỉnh viền giúp giảm ám màu khi phông hai bên tương đối đồng nhất. Không sửa mask vẽ tay. Khi Căn đỉnh tóc bật, bỏ qua vệt mảnh nối với tóc. Nếu ảnh có mũ hoặc che mặt, kiểm tra lại bằng mắt.
- Di chuột lên dòng gợi ý dưới nhóm Chân dung để xem số đo sau một lần chỉnh tự động trên ảnh đơn. Mức 0% có thể do ảnh nằm trong khoảng mục tiêu. Kiểm tra bản dựng thử trước khi in.
- Thử CPU trên hai ảnh cắt từ màn hình có áo xanh và áo xám. Mỗi mô hình chạy hai lượt, đo lượt hai. MediaPipe 34/51 ms, MODNet 308/275 ms, phối hợp 342/282 ms, IS-Net 1679/1578 ms. Số đo chỉ dành cho bước tách nền trên hai khung nhỏ. Không có mask chuẩn để kết luận độ chính xác tổng quát.

## CỬA SỔ VÀ XUẤT ẢNH 4.3.4

- Kéo viền hoặc góc cửa sổ mở rộng. Dùng thanh tiêu đề Windows để kéo sang cạnh màn hình hoặc nhấn Win + ← / → khi Snap được bật. Dưới 850 điểm giao diện, ảnh ở trên và bảng chỉnh ở dưới. Bấm logo để đổi giữa cửa sổ thường và Mini 240 × 36.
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

Bản độc lập và xem nhanh dùng ảnh RGB cục bộ. Photoshop cần Bridge 4.3.5 (giao thức 8), bật sRGB. Với các lớp mới, UXP nhận mục tiêu và mask, dùng Curves cho sáng, Hue/Saturation cho bão hòa. Làm mịn vùng dùng Gaussian Blur. UXP lấy pixel từ bản sao Photoshop và dùng lưới dịch chuyển Python để cân vai. Lớp áo PNG đã căn, vùng sao chép và lớp pixel cũ không có thông số vẫn chuyển RGB kèm mask. Khi lưu PSD có lớp, mở Smart Object PM · Chân dung để chỉnh các lớp bên trong. Bấm Dựng thử trước khi xuất. Kết quả có thể khác xem nhanh, nhất là bão hòa và viền tóc.

## CÀI VÀ CẬP NHẬT BRIDGE 4.3.5

1. Nếu đang dùng 4.1.1 đến 4.3.4, đóng Photo Master và Photoshop. Mở Setup.cmd → Quản lý cài đặt → Cập nhật từ ZIP, chọn ZIP 4.3.5. Nếu có câu hỏi “Đồng bộ cả Bridge”, chọn Hủy ở câu hỏi này để chỉ cập nhật app. Mở lại Setup.cmd của bản mới. Nếu Setup cũ bị đơ, kiểm tra hộp thoại cấp quyền bằng Alt+Tab. Khi phiên cũ đã kết thúc, có thể giải nén bản mới vào thư mục riêng và chạy Setup.cmd từ đó. Không cần xóa .venv cũ.
2. Chọn Kết nối Photoshop. Setup tìm thư mục Bridge theo mã plugin tại một số vị trí Adobe và vị trí đã lưu. Nếu có nhiều bản, chọn đúng bản đã hoạt động. Nếu Photoshop ở ổ khác, dùng Chọn PS… hoặc chọn trực tiếp nơi cài.
3. Bấm Cài / cập nhật. Nếu chưa có đúng đường dẫn trong danh sách, dùng Chọn nơi cài… để chọn thư mục cha mà anh vẫn chép plugin vào, hoặc chính thư mục PhotoMasterBridge. Kiểm tra vị trí trước khi đồng ý. Không dùng thư mục nguồn PhotoMasterBridge làm đích chép.
4. Setup so sánh năm tệp, sao lưu bản cũ vào %LOCALAPPDATA%\PhotoMaster\backups\Bridge, chép và kiểm tra lại. Có thể sửa bản thiếu tệp nếu manifest.json còn đúng ID. Windows có thể hỏi quyền ghi khi cài vào Program Files. Chỉ cấp quyền cho gói tin cậy. Thư mục lưu trong %LOCALAPPDATA%\PhotoMaster\bridge.json.
5. Mở lại Photoshop, kiểm tra Plugins → PhotoMaster Bridge. Lần đầu hoặc sau khi đổi vị trí app, chọn PhotoMaster_Photoshop.pyw trong panel nếu cần. Nếu Photoshop không tự nhận thư mục plugin, dùng UXP Developer Tool để Add Plugin → chọn manifest.json tại nơi cài → Load. Không nạp cùng một plugin từ hai nơi. Bản nguồn không kèm .ccx.
6. Bản 4.3.4 hiển thị bước đang chạy và số giây chờ. Nếu có lỗi, mở Nhật ký để xem bước cuối trong setup.log. Nếu hết 120 giây chờ tiến trình chép có quyền quản trị, hãy kiểm tra tiến trình đã kết thúc trước khi thử lại.
7. Trạng thái tệp khớp chỉ xác nhận dữ liệu trên đĩa. Kiểm tra panel và trạng thái kết nối trong ứng dụng để xác nhận Photoshop đã nạp Bridge.



## Mini và cửa sổ thông minh

- Mini có kích thước 240 × 36 theo tỉ lệ hiển thị Windows. Thanh gồm logo, Xuất ảnh F2 và Đóng. Bấm logo để đổi giữa Mini và cửa sổ đầy đủ. Kéo khoảng trống để di chuyển tạm thời.
- Mini nằm sát mép trên vùng làm việc, lùi 160 px từ bên phải. Dùng Ctrl+, để chỉnh khoảng lùi. Mở rộng sẽ trả lại vị trí và kích thước cửa sổ đầy đủ.
- Bản độc lập mặc định dùng cửa sổ thông thường. Bản Photoshop mặc định chỉ nổi khi Photoshop ở phía trước, tự thu về Mini khi trở lại Photoshop. Có thể tắt tự thu trong Cài đặt. Chế độ thông minh theo dõi cửa sổ Windows, không dùng bước này để đọc ảnh.
- Khi chuyển sang ứng dụng khác, chế độ thông minh bỏ ghim. Khi thu nhỏ Photoshop, Photo Master thu nhỏ theo nếu không bận. Chỉ tự hiện lại khi chính app đã tự thu xuống thanh tác vụ. Không tự đổi kích thước trong khi đang chỉnh mask, mở hộp thoại hoặc xuất ảnh.
- Bấm Ghim trên thanh tiêu đề đầy đủ để luôn nổi, bấm lại để trở về chế độ trước. Trong Cài đặt của bản liên kết có thể bỏ chọn Đóng Photo Master khi thoát Photoshop.
- Từ bản 4.1.0 có thể chạy Setup.cmd → Quản lý cài đặt → Cập nhật từ ZIP và chọn gói 4.3.5. Mở lại Setup.cmd sau khi cập nhật. Bản Photoshop phải cập nhật cả Bridge 4.3.5.

## QUẢN LÝ CÀI ĐẶT

Mở Setup.cmd → Quản lý cài đặt…. Hãy đóng Photo Master trước khi bảo trì và Unload plugin trước khi thay đổi Bridge.

- Cài vào thư mục riêng chép bộ nguồn sạch vào thư mục con PhotoMaster trong vị trí đã chọn. Dùng cửa sổ Setup mới để cài thư viện, chọn nơi cài Bridge và mở app. Mở Setup.cmd tại chính bản cài đó khi muốn quản lý. Chạy trực tiếp từ ZIP đã giải nén vẫn được hỗ trợ.
- Kiểm tra tệp và Bridge so sánh tệp với danh sách phát hành. Sửa môi trường Python tạo lại .venv và thử nạp thư viện. Nếu gặp lỗi, Setup cố gắng trả lại môi trường cũ. Cần Internet để cài gói.
- Cập nhật từ ZIP nhận gói nguồn phiên bản cao hơn có release.json do build/source_zip.py tạo. Chỉ dùng gói tin cậy. Từ 4.0.1 hãy giải nén 4.3.4 riêng. Cập nhật dừng khi gặp tệp phát hành đã sửa. Khi phát triển, giữ bản cài thử và thư mục viết mã tách riêng.
- Quay lại phiên bản trước đổi bộ mã hiện tại với .pm-previous.zip. Sau cập nhật hoặc quay lại, chạy lại Setup.cmd để kiểm tra thư viện và cập nhật Bridge riêng theo nhu cầu. Chỉ giữ một phiên bản trước. Môi trường và cấu hình cá nhân được giữ riêng. Khi đổi phiên bản từ Setup 4.3.4, có thể chọn đồng bộ cả Bridge ở vị trí đã lưu.
- Gỡ Bridge chỉ gỡ năm tệp trùng bản đi kèm tại vị trí đã đăng ký riêng. Bản sao nằm trong %LOCALAPPDATA%\PhotoMaster\backups\Bridge. Nếu dùng chung Bridge với bản khác, hãy giữ lại. Cần tự Unload và bỏ mục plugin trong UXP Developer Tool.
- Gỡ bản cài riêng chỉ áp dụng với bản do Setup cài và có biên nhận. Giữ nguyên tệp riêng, tệp đã sửa, cấu hình, ảnh, dự án và bản sao. Không gỡ Python hệ thống. Bản chạy trực tiếp cho phép tách môi trường mà vẫn giữ mã nguồn. Nếu muốn giải phóng dung lượng, chọn chuyển .venv vào Thùng rác và kiểm tra hộp thoại Windows. Nếu không chọn, môi trường được đổi tên .venv-old-… và vẫn chiếm dung lượng.

## ĐIỂM MỚI
- Bật Vai, Sáng da, Màu da hoặc Tóc để tính riêng trên từng ảnh. Dấu * là
  mức đặt tay. Vào Chỉnh sửa vùng → Tinh chỉnh và trang phục để đổi Auto hoặc mức tay.
- Nới biên áo từ 0 đến 15% chiều rộng ảnh. Chỉ mở rộng lên vùng được nhận là
  nền, giữ vùng bảo vệ. Chỉnh vùng nằm trong Chỉnh sửa vùng. Sửa mask nền nằm trong Nền và mở rộng.
- Ctrl+Z và Ctrl+Y cho khung, nền, lớp và mask đã áp dụng. Chuyển ảnh giữ
  tối đa ba nháp gần nhất, một nháp trên máy ít tài nguyên. Nháp mất khi thoát.
- ⋯ → Lưu phiên chỉnh sửa ghi .pmproj gồm khung, DPI, màu nền, lớp và mask.
  Mở đúng ảnh rồi chọn ⋯ → Khôi phục phiên chỉnh sửa. Không dùng ảnh đã
  xuất làm gốc. Kiểm tra nội dung RGB trước khi nhận lớp. Dự án giới hạn 1 GiB
  dữ liệu chưa nén. Giữ mẫu áo PNG để tiếp tục thay đổi thông số ghép.
- Lọc nghiêm ngặt áp dụng mọi cảnh báo phân vùng. Nếu tắt, chỉ các lỗi liên
  quan đến công cụ đã chọn và kiểm tra đầu vào mới cản xuất.
- IS-Net chỉ hiện khi đã có ONNX Runtime và tệp mô hình.

## CHỈNH TỰ ĐỘNG - DÙNG CHUNG CÁC VÙNG
1. Mở ảnh → Chỉnh sửa vùng → Tinh chỉnh và trang phục. Hoặc bật Hàng loạt → Nguồn… → Chỉnh sửa vùng → Tinh chỉnh và trang phục.
   App tìm ảnh mẫu trong tối đa 5 tệp đầu, bỏ qua PSD/PSB khi xem nhanh
   trong thư mục. Có thể lấy trước ảnh mẫu từ PS. Nếu không có ảnh mẫu,
   vẫn thiết lập được thông số cho thư mục.
2. Bấm Mở preset → Presets/Chan_dung_nhe.json để thử. Mặc định các hiệu
   ứng đều tắt. Giữ xem gốc để so sánh. Bản xem trong cửa sổ này hiển thị
   ảnh nguồn trước khi crop, thay nền và trước khi ghép các lớp thủ công.
3. Vai - Cân đường vai dùng viền áo ở hai bên và tham chiếu trục mắt.
   Nếu viền không rõ, app dùng khớp vai. 100% yêu cầu cân
   hết phần lệch nhưng có giới hạn dịch chuyển để giảm méo. Độ rộng vai
   thay đổi hình dáng hai bên. App dịch cả mặt nạ chủ thể khi tách nền.
   Nâng thêm dùng số dương để nâng bên phải ảnh, số âm để nâng bên trái.
   Đặt 0 khi chạy thư mục để tránh áp cùng một độ lệch cho mọi người.
   Số px hiển thị là ước lượng trên ảnh mẫu, trước khi crop.
   Nền sát vai có thể biến dạng, nhất là nền họa tiết. Kiểm tra trước khi in.
4. Màu - Độ sáng và bão hòa da tác động lên mặt và cổ. Sáng tóc và bão hòa
   áo dùng mask riêng. Các thao tác vai, áo loại vùng bảo vệ đầu và cổ.
5. Trang phục - Chọn Thư mục PNG… của bạn. Dùng mẫu áo nhìn thẳng, cổ ở
   giữa, không có mặt người, nền trong suốt. Chọn mẫu một lần. App ước lượng
   vị trí cổ, vai và ghép theo vùng áo mỗi người. Mẫu có thể không che hết
   áo cũ nếu khác kiểu cổ hoặc dáng. Có thể chỉnh rộng và hạ cổ mẫu.
   Gói không kèm mẫu áo. Không sử dụng Firefly hoặc sinh thêm vải bằng AI.
6. Bấm Áp dụng cho ảnh đang mở hoặc Dùng cho thư mục rồi F2. Khi xử lý
   thư mục, giữ Tự phân vùng bật. Đổi ảnh đơn cần bấm Áp dụng
   lại nếu muốn dùng bộ thông số cũ. Dùng Đặt lại → Áp dụng để gỡ hiệu ứng.
   Mở lại Chỉnh sửa vùng → Tinh chỉnh và trang phục để chỉnh cả bộ, không cộng dồn hiệu ứng.
7. Lưu preset ghi JSON và đường dẫn tương đối tới PNG nếu cùng ổ đĩa.
   Khi di chuyển hãy giữ cấu trúc tương đối hoặc chọn lại thư mục PNG.
   Chỉnh vùng là công cụ thủ công bổ sung sau lớp tự động. Lớp thủ công
   được tính lại khi thay đổi lớp dưới. Mẫu PNG giữ nguyên nội dung.
8. Trên Photoshop bật sRGB để xuất các lớp. Dùng Bridge 4.3.5. Khi đổi vị trí app, chọn lại PhotoMaster_Photoshop.pyw.
   Dùng Lưu thêm PSD để giữ các lớp trong Smart Object PM · Chân dung.

## PHÂN VÙNG TỰ ĐỘNG - ĐỘC LẬP VÀ PHOTOSHOP
1. Bật Hàng loạt → Nguồn… → chọn thư mục. Chọn Lưu vào và bật Tự phân vùng
   (mặc định bật). Chỉ đọc các ảnh ở cấp đầu của thư mục.
2. Trong Chỉnh sửa vùng → Tinh chỉnh và trang phục, Bão hòa áo 0% giữ nguyên màu. Giá trị âm giảm màu, dương tăng màu.
   Tự động loại vùng đầu, tóc và cổ ước lượng khỏi thao tác này. Các điều
   chỉnh chung như độ sáng toàn ảnh, xoay và crop vẫn áp dụng như cũ.
   Chế độ Photoshop cần bật sRGB khi chỉnh màu áo. Nên thử vài ảnh trước.
3. Lần đầu bấm F2 hoặc Tự chọn, app tải mô hình Selfie Multiclass của
   MediaPipe (~16 MB) và kiểm tra SHA-256. Mô hình nằm trong thư mục
   PhotoMaster/models ở vùng dữ liệu người dùng. Ảnh được phân tích tại máy.
   Nếu không tải được, tắt Tự phân vùng để chạy quy trình thư mục cũ.
4. Mỗi lần bật phân vùng, app tạo thư mục PM_ngày_giờ_mã trong nơi lưu.
   Ket_qua.csv ghi từng tệp đã xử lý, lý do cần kiểm tra và đường dẫn JPEG.
   Điểm áo là trung bình xác suất lớp áo trong vùng ước lượng, không phải
   tỉ lệ chính xác của hệ thống. CSV có đường dẫn gốc, hãy giữ riêng tư.
5. Ảnh không có mặt, nhiều mặt hoặc thiếu mốc cần cho hiệu ứng đã chọn
   sẽ không xuất JPEG tự động. Nút Kiểm tra (n) mở danh sách lần chạy gần
   nhất có báo cáo. Nhấp đúp để mở riêng ảnh gốc. Tệp nguồn không bị di chuyển.
   Khi đóng app, dùng CSV để tra cứu. Ảnh nhóm vẫn cần cắt riêng từng người.
6. Cài đặt → Lưu mask PNG là tùy chọn. Mỗi thư mục số tương ứng STT trong CSV.
   face, hair, neck, clothes, left, right, background và protect dùng tọa độ
   ảnh nguồn chuẩn hóa. Left và right theo bên nhìn trên ảnh, chỉ gồm áo ở vai.
   missing_output là vùng khung xuất vượt ảnh gốc, màu trắng chỉ phần thiếu.
   Mask có thể trống hoặc thiếu nếu ảnh phân tích thất bại. Vùng cổ và vai
   là ước lượng hình học. Mặt nạ phân vùng tính từ ảnh thu nhỏ rồi phóng lên.
7. Với ảnh đơn, vào Chỉnh vùng → chọn tên vùng → Tự chọn. Kiểm tra lớp phủ
   đỏ rồi dùng cọ để sửa nếu cần. Chọn Bảo vệ đầu và cổ nếu muốn tạo vùng
   bảo vệ riêng. Các thao tác chỉnh vùng thủ công không tự lặp sang ảnh khác.
8. Vùng thiếu sau crop chỉ có mask đánh dấu trong bước phân vùng.
   Nếu chuyển vị trí app, trỏ lại đường dẫn
   PhotoMaster_Photoshop.pyw trong Bridge. Gói này kèm Bridge 4.3.5.

## Biểu tượng

- **H** chọn Bàn tay, **Z** chọn Thu phóng. Bấm chuột trái để phóng, Alt + bấm để thu. Space và con lăn vẫn hoạt động. Rê chuột lên công cụ để đọc hướng dẫn và phím tắt.
- Mở Cài đặt → Thư mục Icon. Các nhóm tools, regions, layers, actions lần lượt chứa công cụ, bộ phận, lớp và thao tác. Giữ các tệp gốc nếu muốn quay lại giao diện mặc định.
- Thêm SVG nền trong suốt trong thư mục Icon, ưu tiên viewBox 0 0 24 24. Ví dụ đổi giá trị brush trong icons.json thành tools/co_rieng.svg. Chỉ dùng đường dẫn tương đối bên trong Icon. Khởi động lại app sau khi đổi. Biểu tượng công cụ được tô theo màu giao diện, logo giữ màu gốc. Khi thiếu biểu tượng, nút công cụ sẽ hiện tên.
- Với bản nguồn, dùng Pull origin để lấy đủ thư mục. Nếu trình cập nhật cũ từ chối hai tệp JSON mới, dùng Setup.cmd trong bộ nguồn mới. Khi dùng bản đóng gói, các tệp cá nhân nằm ở thư mục Icon trong dữ liệu người dùng.

## Công cụ chọn vùng

Chỉnh vùng và Sửa mask nền dùng cùng công cụ trong cả hai chế độ. Trong Chỉnh vùng, chọn Vùng chỉnh (đỏ) hoặc Bảo vệ (xanh). Mỗi lần chỉ hiện lớp phủ đang thao tác. Vùng bảo vệ bị loại khi tạo lớp. Bấm Q để ẩn hoặc hiện lớp phủ. Trong Sửa mask nền, Q chuyển giữa nền đã chọn và lớp phủ vùng xóa.

| Thao tác | Cách dùng |
| --- | --- |
| A · Bộ phận | Riêng Chỉnh vùng. Bấm vào tóc, mặt, cổ, vai, áo hoặc nền. App lấy vùng có điểm nhận diện cao nhất tại vị trí bấm. Lần đầu có thể cần tải mô hình phân vùng hiện có. |
| B / E | Tô hoặc tẩy. Chuột phải đảo cọ. Phím [ và ] đổi cỡ cọ. |
| L / Shift+L | Kéo Lasso tự do hoặc bấm từng đỉnh đa giác. Enter hoặc bấm đúp để khép. Backspace bỏ đỉnh cuối. Esc hủy nét đang vẽ. |
| W / Shift+W | Bấm chọn mảng màu liền nhau hoặc kéo quét qua nhiều màu. Giảm Dung sai khi áo và nền gần màu. Quét nhanh lấy mẫu trên ảnh tối đa 1280 px cạnh dài, nên dùng cọ sửa chi tiết nhỏ. |
| Shift / Alt / Shift+Alt | Cộng, trừ hoặc giao với vùng hiện tại. Giữ phím từ đầu nét. Có thể chọn Chọn mới cho Lasso, Đũa thần, Quét nhanh và Bộ phận. |
| Ctrl+D / Ctrl+Shift+I | Xóa hoặc đảo mask đang chỉnh. Ctrl+Z hoàn tác, Ctrl+Y làm lại. |
| Space + kéo / con lăn | Di chuyển và phóng tại con trỏ. Ctrl+0 vừa khung. |

Chọn Mờ biên, Nới vùng, Thu vùng hoặc Làm mượt, đặt bán kính theo pixel ảnh nguồn rồi bấm Chỉnh biên. Đường viền đứt trên vùng tô dùng ngưỡng 50%, lớp vẫn giữ độ mềm của mask.

## CHỈNH VÙNG TRÊN LỚP RIÊNG
1. Mở ảnh hoặc Lấy từ PS. Chọn Chỉnh sửa vùng → Chỉnh vùng. Chọn trực tiếp trên ảnh, không cần mở thêm hộp thoại.
2. Tô vùng chỉnh bằng chuột trái, dùng chuột phải để bớt. Lăn chuột để phóng to.
   Tô Bảo vệ lên mặt, tóc hoặc cổ trước khi tạo lớp. Mọi điểm có nét bảo vệ
   được loại khỏi lớp mới. Cọ này không thay đổi các lớp đã tạo trước đó.
3. Chọn Độ sáng, Độ bão hòa, Làm mịn hoặc Mẫu PNG. Với áo, dùng mẫu đã
   tách nền trong suốt. App co giãn mẫu vào khung bao vùng tô còn lại.
   Để tự căn theo vai, hãy dùng Chỉnh sửa vùng → Tinh chỉnh và trang phục ở cửa sổ chính.
4. Bật Xem thử hiệu ứng để kiểm tra trên ảnh nhỏ. Nhấn Tạo lớp và xem trước để giữ hiệu ứng. Có thể tạo tiếp lớp khác từ hình đang thấy.
   Lớp điều chỉnh được tính lại khi lớp dưới thay đổi. Dùng Hiện, Độ đục,
   Xóa, Hoàn tác hoặc Làm lại. Giữ xem gốc để so sánh. Hủy bỏ các thay đổi
   trong lần mở này. Áp dụng các lớp để về cửa sổ chính, F2 để xuất.
5. Chỉ lớp chỉnh vùng bị giới hạn bởi cọ. Căn khung, chỉnh sáng toàn ảnh,
   thay nền, nén JPEG vẫn theo thiết lập xuất. Khi tách nền, phần áo ngoài
   mặt nạ chủ thể sẽ bị ẩn. Dùng Sửa mask nền để giữ lại vùng đó.
6. Dùng ⋯ → Lưu phiên chỉnh sửa để lưu lớp trước khi đóng app hoặc đổi ảnh. Nếu mở nhiều
   tệp, chỉ ảnh đầu có lớp. Xuất theo thư mục bỏ qua lớp chỉnh tay.
7. Với Photoshop hãy cập nhật Bridge 4.3.5 và bật sRGB. Để giữ các lớp sau khi
   xuất, bật lưu PSD và mở Smart Object PM · Chân dung trong bản PSD.
   Bản độc lập xuất ảnh đã ghép. Không ghi đè tệp nguồn.

## BẢN PHOTOSHOP - ĐỒNG BỘ VÀ NHẬP MASK
- Chuyển sang cửa sổ chính Photo Master để đồng bộ. App kiểm tra mã tài liệu
  và lịch sử mỗi 750 ms. Chỉ nạp ảnh khi cần. Lấy từ PS buộc nạp lại.
  Khi dùng Photoshop hoặc ứng dụng khác, thu nhỏ, ở Mini, đang chỉnh vùng,
  xuất ảnh hoặc bật Hàng loạt, app tạm dừng kiểm tra tự động. Lệnh đã gửi
  có thể hoàn tất trong PS, kết quả đồng bộ tự động đã hủy sẽ bị bỏ qua.
- Dùng Lasso, Quick Selection hoặc công cụ khác để chọn vùng trong PS.
  Giữ vùng chọn, chuyển sang app rồi bấm Chỉnh sửa vùng → Tạo lớp từ vùng chọn PS. Không cần bật
  Tách nền. Nếu đã ở Quick Mask, hãy thoát Quick Mask trước khi nhập.
  App đọc vùng chọn hiện hành, không tự chọn chủ thể và không xóa vùng trong PS.
- Cửa sổ Chỉnh vùng tạo sẵn lớp Sao chép vùng. Tắt Xem vùng chọn màu đỏ
  để kiểm tra. Có thể sửa bằng cọ, chọn hiệu ứng rồi bấm Tạo lớp và xem trước.
  Bấm Áp dụng các lớp để giữ hoặc Hủy để bỏ lần nhập. Vùng bảo vệ có từ trước
  vẫn được loại khỏi lớp mới. Màu đỏ chỉ là chỉ báo vùng tô, không xuất ra ảnh.
- Nếu chỉ đổi vùng chọn và các điểm ảnh của cùng tài liệu giữ nguyên,
  app giữ các lớp cũ. Chuyển tài liệu hoặc thay đổi nội dung có thể xóa
  lớp trong phiên. Hãy xuất PSD trước nếu cần giữ chúng.
- Khi đang Crop hoặc Transform, hoàn tất hoặc hủy thao tác trong PS.
  Nếu F2 phát hiện tài liệu đã đổi, kiểm tra lại khung rồi bấm F2 lần nữa.
- Nâng cấp từ 3.7 hoặc cũ hơn · Unload Bridge cũ, chạy Setup.cmd → Kết nối Photoshop →
  Chọn nơi cài… → chọn thư mục Bridge đang dùng, đồng ý cập nhật rồi Load lại.
  Trỏ Chọn Photo Master… tới PhotoMaster_Photoshop.pyw trong gói mới.

## CÀI VÀ CHẠY
1. Giải nén cả thư mục vào nơi có quyền ghi. Không chép .venv từ máy khác.
2. Mở Setup.cmd để xem trình hướng dẫn bất cứ lúc nào. Hai tệp tools/Start_Standalone.cmd
   và tools/Start_Photoshop.cmd tự mở hướng dẫn khi cần. Khi đã sẵn sàng, chúng mở thẳng app.
   Nếu máy chưa có Python 3.10–3.12 x64 kèm Tcl/Tk, bấm OK để tải Python 3.12.10
   từ python.org. Chương trình kiểm tra chữ ký và cài cho tài khoản hiện tại.
   Bấm Cancel để dừng trước khi tải. Không đóng cửa sổ lệnh khi đang cài.
3. Chọn Độc lập hoặc Kết nối Photoshop. Bấm Cài đặt / sửa lỗi nếu được yêu cầu.
   Cần Internet khi tải thư viện. Hai chế độ dùng chung .venv trong thư mục ứng dụng.
   IS-Net là phần tùy chọn. Sau khi kiểm tra xong hãy bấm Mở Photo Master hoặc Mở cùng Photoshop.
4. Xem mục CÀI VÀ CẬP NHẬT BRIDGE ở đầu tài liệu. Nếu panel đã hoạt động, bỏ qua bước 5.
5. Bấm Cài UXP để xem hướng dẫn Adobe nếu chưa có UXP Developer Tool.
   Bật Developer Mode khi được hỏi. Mở Photoshop và bấm Tìm manifest.json trong Setup.
   Trong UXP Developer Tool, chọn Add Plugin, dán đường dẫn bằng Ctrl+V rồi bấm Load.
   Chỉ cần nạp lại nếu vị trí plugin thay đổi hoặc plugin chưa được nạp.
   Trên panel PhotoMaster Bridge, bấm Chọn Photo Master… và trỏ tới PhotoMaster_Photoshop.pyw.
   Nút Tìm ứng dụng trong Setup sao chép đường dẫn ứng dụng hiện tại.
   Nếu cần, bấm Chọn PS… để trỏ đến Photoshop.exe. Dùng tools/Start_Photoshop.cmd
   nếu Windows chưa liên kết .pyw. Trạng thái từng kết nối không xác nhận vị trí
   plugin đang nạp. Kiểm tra đường dẫn trong UXP Developer Tool khi có nhiều bản.

## DI CHUYỂN
Đóng ứng dụng và Photoshop, chuyển cả thư mục. Giữ cấu trúc bên trong. Khi đổi vị trí
một bản đã cài bằng 3.2, Setup đề nghị tạo lại .venv và đổi tên môi trường cũ thành
.venv-old-… để dự phòng. Khi sang máy khác, giải nén ZIP gốc thay vì chép .venv cũ.
Nếu Bridge đã cài riêng và không đổi chỗ, chỉ cập nhật đường dẫn PhotoMaster_Photoshop.pyw
trong panel Bridge. Nếu di chuyển cả plugin, chọn lại thư mục Bridge trong Setup,
Unload plugin cũ và nạp lại manifest.json từ vị trí mới trong UXP Developer Tool.
Có thể đặt biến PHOTOMASTER_PYTHON trỏ đến python.exe tùy chọn cho Setup.

## CÀI ĐẶT VÀ THƯ MỤC XUẤT
- Dùng Bridge 4.3.5 để chọn .pyw hoặc .exe. Xem [hướng dẫn đóng gói](BUILD.md) trước khi đóng gói.
- Lần đầu không có thư mục xuất định sẵn. Chọn Lưu vào hoặc đợi đến khi xuất.
  Nếu hủy chọn, app dừng xuất. Nếu thư mục không còn, chọn lại khi xuất.
- Ở Mini, bấm logo để mở rộng rồi dùng bánh răng hoặc Ctrl+, để mở Cài đặt.
  Nhớ thiết lập lần dùng cuối được bật sẵn. Khi đóng app bình thường, ứng dụng
  lưu vị trí, kích thước, chế độ cửa sổ, nơi lưu, khổ, DPI, màu nền, các thanh
  điều chỉnh và tùy chọn xử lý. Góc do tự cân bằng được tính lại theo từng ảnh.
- Lưu làm mặc định ghi lại bộ thiết lập hiện tại và tắt chế độ nhớ lần cuối.
  Sau đó thay đổi tạm thời sẽ không ghi đè mặc định. Bấm lại để thay mặc định.
  Bật lại Nhớ thiết lập lần dùng cuối để tiếp tục lưu tự động.
- Cửa sổ khi mở có thể theo cấu hình hoặc luôn là Tiêu chuẩn, Mini, Phóng to.
  Lựa chọn này ưu tiên hơn trạng thái trong cấu hình đã lưu.
- Thư mục JSON mở thư mục cấu hình riêng của tài khoản Windows. Hai chế độ dùng
  standalone.json và photoshop.json. Để chỉnh tay hoặc khôi phục ban đầu, mở thư mục,
  đóng app rồi sửa hoặc đổi tên tệp tương ứng. Tệp JSON hỏng được đổi tên .bad-…json.
  Không lưu ảnh, vùng chọn, danh sách khách hay chế độ chạy hàng loạt vào cấu hình.

## ẢNH ĐỆM
- Ảnh độc lập được xoay theo EXIF, chuyển về RGB 8 bit, dùng ICC nếu có.
  Ảnh RGB không gắn ICC được xem là sRGB. Phần trong suốt được ghép trên trắng.
  Với CMYK thiếu ICC, dùng Photoshop nếu cần kiểm soát màu in.
- PSD và PSB mở qua Photoshop. Bridge tạo bản sao gộp lớp đang hiện, gồm cả
  chỉnh sửa chưa lưu đã xác nhận. Ảnh đệm không giữ lớp. F2 dựng trên bản sao
  từ tài liệu Photoshop. Nút sRGB vẫn quyết định chuyển màu khi xuất bằng PS.
- Mỗi phiên giữ tối đa ba nguồn gần nhất trong thư mục tạm, mỗi nguồn có
  source.png nguyên kích thước, preview.png cạnh dài tối đa 640 px. Bản sao khôi phục
  sau xuất được giữ riêng. Tệp tạm được dọn khi thoát bình thường.
- Ảnh lớn có thể tốn thời gian và dung lượng ổ tạm khi lấy ảnh lần đầu.
  Khi Photoshop bận, nếu đã có ảnh trên cùng tab, app giữ bản xem cũ và chặn xuất.
  Không có ảnh đệm ở lần mở đầu thì phải chờ Photoshop.
Khi Photoshop đang chờ thao tác Crop, chuyển sang Photoshop. Nhấn Enter để
áp dụng hoặc Esc để hủy. Sau đó bấm Lấy từ PS. Không có lệnh thử lại tự động.
Nếu một lệnh mở tệp hoặc xuất ảnh bị chặn, hãy chạy lại thủ công sau khi kiểm tra.
Với lô ảnh bị dừng, kiểm tra các ảnh đã lưu trước khi tiếp tục.

## KHỞI ĐỘNG
- PhotoMaster_Standalone.pyw mở chế độ độc lập.
- PhotoMaster_Photoshop.pyw chạy cùng Photoshop. Chọn tệp này trong Bridge.
- Đổi lối tắt PhotoMaster.pyw và chinh_anh.pyw cũ sang tệp .pyw tương ứng.
- Các tệp .py trong photomaster là thành phần nội bộ. Mở bằng tệp .pyw ở ngoài.

## CẬP NHẬT BRIDGE
1. Đóng Photo Master cũ. Trong UXP Developer Tool, Unload Bridge cũ.
2. Nạp manifest.json từ vị trí mà Setup đã lưu. Nếu cùng ID đã có trong danh sách
   phát triển, bỏ mục cũ khỏi danh sách rồi thêm bản mới. Giữ đầy đủ cả 5 tệp Bridge.
3. Mở panel PhotoMaster Bridge trong Photoshop 25.0 trở lên. Nếu đường dẫn đã lưu
   mở app cũ, đóng app cũ. Nhấn Chọn Photo Master và chọn PhotoMaster_Photoshop.pyw.
4. Đợi báo kết nối. Khi PS trống, dùng Mở ảnh hoặc F2. Kiểm tra lại khung rồi F2 để xuất.
Dùng Bridge 4.3.5 để nhập vùng chọn từ PS. Không chạy đồng thời hai Bridge trên cổng 8765.

## XEM NHANH TRONG PHOTOSHOP
- Mở ảnh hoặc chọn Lấy từ PS. Khi Tách nền được bật và có một khuôn mặt,
  app tự dùng MediaPipe của bản độc lập trên ảnh thu nhỏ. Nhãn phía trên ảnh
  cho biết đang xem nhanh hay đang xem kết quả do Photoshop dựng.
- Đổi màu, dịch khung, xoay và chỉnh sáng dùng lại mặt nạ. Khi có mặt nạ đã
  sửa bằng cọ hoặc mặt nạ từ bản PS phù hợp, xem nhanh ưu tiên mặt nạ đó.
- Bấm Dựng thử để kiểm tra viền, màu và hiệu ứng trước khi in.
  Khi đổi thông số, app quay về xem nhanh. F2 luôn dùng quy trình xuất Photoshop.
  Mặt nạ xem nhanh không được ghi vào tài liệu hoặc chuyển thẳng sang bước xuất.
- Bản xem nhanh không mô phỏng ICC, nét mắt hay lấp mép Content-Aware.
  Nhấn Lấy từ PS nếu cần lấy lại ảnh ngay, kể cả khi lịch sử không đổi.

## SỬA VÙNG CHỌN
Chọn Nền và mở rộng → Sửa mask nền. Cả hai chế độ đều tô trên ảnh nguồn trước khi căn khung.
- Cọ (B) phục hồi tóc, tai hoặc vai bị thiếu. Tẩy (E) loại phần nền còn sót. Bỏ chọn trong cửa sổ này xóa toàn bộ mask giữ. Dùng Ctrl+Z hoặc Về mask AI để phục hồi.
- Nhấn giữ chuột trái và tô. Chuột phải tạm đảo chức năng cọ. Chọn cỡ và độ mềm.
- Lăn chuột để phóng ngay vị trí con trỏ. Giữ nút giữa để di chuyển ảnh.
- Phủ đỏ vùng xóa giúp kiểm tra viền. Mặt nạ trắng đen hiện vùng giữ bằng màu trắng.
  Ảnh gốc chỉ để xem. Chọn lại Nền đã chọn để xem kết quả khi tô.
- Ctrl+Z hoàn tác, Ctrl+Y làm lại, Ctrl+0 vừa khung. Về mask AI bỏ các nét sửa.
  Hủy giữ kết quả trước khi mở cửa sổ. Áp dụng cập nhật bản xem trước, F2 xuất ảnh.
- Nét sửa được giữ trong phiên cho ảnh hiện tại. Khi chọn nhiều ảnh, chỉ ảnh đầu
  nhận nét sửa. Chế độ thư mục dùng mặt nạ tự động cho từng tệp.
- Đổi màu nền, chỉnh sáng, xoay và đổi khung vẫn giữ nét tô trên cùng nguồn.
  Nếu đã sửa tay, bấm Về mask AI rồi Áp dụng để lấy lại kết quả của bộ tách hiện tại.
  Nếu thay nội dung trong Photoshop, nhấn Lấy từ PS. Nếu thay tệp gốc trên ổ đĩa,
  hãy mở lại tệp. Thay nguồn sẽ làm mất nét sửa chưa xuất.
- Muốn lưu mặt nạ, bật Lưu thêm mặt nạ PNG ở bản độc lập hoặc Lưu thêm PSD ở bản PS.

## CHẾ ĐỘ ĐỘC LẬP
Mở ảnh → xem khung → Lưu vào → Xuất ảnh.
F2 chỉ dùng khi cửa sổ app độc lập đang được chọn. Có thể chọn nhiều ảnh
hoặc chọn xử lý hàng loạt theo thư mục (không quét thư mục con).
Bấm Lưu vào để chọn thư mục xuất ảnh.
JPEG độc lập có chữ T sau thời gian. Thư mục nguồn không nên chọn trùng thư mục tháng đã xuất.
Chỉ xử lý ảnh phát hiện đúng một mặt. Vùng ngoài ảnh được đệm màu nền
(trắng nếu tắt tách nền). Tách nền dùng MediaPipe. Không xuất layer PSD.
Khi tắt In đúng mm, preset giữ số pixel như bản cũ, DPI ghi vào metadata JPEG. Khi nhập kích thước
mới theo cm, số pixel được tính theo DPI. Giới hạn đầu ra 24 MP, tối đa 16.000 px mỗi cạnh.
Kiểm tra kích thước in và viền tóc trước khi dùng cho cả lô.

## CHẾ ĐỘ PHOTOSHOP
Dùng WebSocket 127.0.0.1 cổng 8765. Đổi thư mục xuất bằng nút Lưu vào.
1. Mở ảnh trong PS rồi bấm vào khung xem trước của Photo Master hoặc nhấn Mở ảnh trong app.
2. Chỉnh nền, tỉ lệ mặt và vị trí. Nhấn Dựng thử ở dưới khung.
   Kiểm tra viền tóc, tai, hai vai. Giữ So sánh để xem ảnh đầu vào.
   Đổi thông số sẽ trở về khung tạm. Nhấn xem trước lại để thấy kết quả PS.
3. F2 xuất JPEG chất lượng 12 kèm hồ sơ màu nếu tài liệu có hồ sơ. Nơi lưu là
   thư mục đã chọn / năm / thang MM. Chỉ thêm số khi trùng tên.
   Xem trước dùng PNG trước nén JPEG, hiển thị tối đa 1800 px cạnh dài.
   Lưu tạm tối đa một bộ dữ liệu xem trước tới 96 MiB để dùng lại mặt nạ.
   Nhấn Lấy từ PS để buộc lấy lại ảnh và bỏ bộ nhớ tạm.
4. Chế độ ảnh đơn, bỏ Mở lại bản lưu để giữ bản làm việc có lớp đang mở.
   Nếu bật Mở lại bản lưu, bản làm việc được đóng và PS mở JPEG đã xuất.
   Bản gốc vẫn mở. Bật Lưu thêm PSD để giữ các lớp mới trên đĩa.
   Bản sao dùng nội dung hiển thị đã gộp, RGB 8 bit. Các lớp cũ thuộc tài liệu gốc.
   Làm lại ảnh gốc dùng PNG tạm đã gộp trong phiên hiện tại.

## BÁNH RĂNG
- Tinh chỉnh viền và sRGB bật sẵn. Select Subject chạy trước khi thu nhỏ ảnh.
  Nếu vùng chọn trống, bất thường hoặc bỏ mắt, app thử MediaPipe và ghi nhật ký.
  Lọc sáng cục bộ cho viền tóc, giảm ám phông ở pixel bán trong suốt trên phông trơn.
  Tắt sRGB sẽ bỏ tinh chỉnh và chuyển đổi sang sRGB khi xuất. Ảnh nguồn ngoài RGB
  vẫn đổi sang RGB. Không tự chọn ICC máy in. Khung tạm chỉ mang tính tham khảo.
- Nét mắt, lấp mép và lưu PSD mặc định tắt. Nét mắt dùng Unsharp Mask trên lớp riêng.
  CAF hoạt động với cả hai chế độ nền. Vùng thiếu có thể được tổng hợp
  không đúng. Luôn kiểm tra trước khi in. Không dùng để tái tạo vùng mặt bị thiếu.
- Khi xử lý theo thư mục, app mở và đóng các tệp do app tự mở ở mỗi bước. Bỏ qua tệp
  đã mở sẵn nếu PS trả về tab cũ. Nhật ký photomaster_errors.log ghi lỗi từng ảnh.
  Hủy không xóa tệp đã lưu. Tài liệu lớn có thể chậm và tốn RAM, PSD có giới hạn định dạng.

## KIỂM TRA LẦN ĐẦU
Dùng một ảnh thử có nhiều lớp và thay đổi chưa lưu. Bật PSD, thử trắng và xanh.
So ảnh xem trước với JPEG ở 100% trong PS, kiểm tra nền, vị trí mắt, kích thước,
DPI, lớp ảnh gốc và mask trong PSD. Sau đó thử tắt tách nền, xoay vài độ và bật lấp mép.
Bản này đã thử giao diện và mô phỏng Bridge, chưa chạy trực tiếp trên Photoshop Windows.


Nếu không mở được, chạy lại tệp .cmd và kiểm tra thông báo hoặc setup.log.
Nhật ký ứng dụng ở %LOCALAPPDATA%\PhotoMaster\logs. Nhật ký Setup nguồn vẫn ở cạnh Setup.cmd.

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

## GIAO DIỆN STUDIO

Kéo vạch chia để đổi độ rộng bảng chỉnh. Nhấn tiêu đề để thu gọn từng nhóm. Mở **Nền và mở rộng** để sửa mask và **Chỉnh sửa vùng** để dùng các lớp hoặc trang phục.

- Nhấn tên Photo Master hoặc nhấp đúp nền thanh tiêu đề để đổi giữa Standard và Mini.
- Kéo trên ảnh để dịch ngang/dọc. Lăn chuột để đổi tỉ lệ mặt. Các nút –/+ chỉ phóng ảnh xem trước.
- 100% ở đây là vừa khung xem. Giữ So sánh để xem ảnh gốc. Ctrl+0 để vừa khung.
- Nhấn bánh răng để đổi giao diện, độ hiển thị, mở lại bản lưu và chọn bản gốc trong chế độ PS.
- Vào Cài đặt → Thư mục Icon để mở bộ SVG. Thay file cùng tên, giữ định dạng SVG, khởi động lại app.

## TÁCH NỀN ĐỘC LẬP
Trong Cài đặt (bánh răng), chọn phương pháp tách rồi đóng hộp thoại.
Bật Tách nền, mở ảnh, chọn Trắng, Xanh hoặc Tùy chỉnh. Chờ dòng Đã xem trước nền trước khi kiểm tra.
- Chân dung dùng MediaPipe có sẵn. Mỗi ảnh được phân tích theo hai chiều, tốn thêm CPU.
- IS-Net chạy trực tiếp bằng ONNX Runtime. Tùy chọn tải bằng Python của ứng dụng và tools/download_isnet.py. Tệp isnet-general-use.onnx lưu ở .u2net trong thư mục người dùng hoặc U2NET_HOME. Cần cài ONNX Runtime để sử dụng. Khởi động lại sau khi tải.
- Bật Lưu thêm mặt nạ PNG nếu muốn xem vùng chọn. Trong thư mục lưu JPEG, mở Masks.
  Trắng là phần giữ lại, đen là nền, xám là mép bán trong suốt. Đây là ảnh xám riêng.
- Chế độ và tùy chọn lưu mask áp dụng trong phiên hiện tại. Với ảnh nhiều tóc mảnh,
  kiểm tra thành phẩm ở 100% trước khi chạy hàng loạt. Giới hạn cạnh dài khi lọc là 2800 px.

## XEM TRƯỚC NỀN - CHẾ ĐỘ ĐỘC LẬP
Khi chọn nhiều ảnh, khung hiển thị ảnh đầu tiên. Khi chạy theo thư mục, từng ảnh được xử lý riêng.
Sau khi thay đổi khung, ảnh chưa tách nền hiển thị tạm trong khi đang tính. Chờ dòng trạng thái
xác nhận cập nhật. Đổi màu nền dùng lại mask. JPEG có thể khác nhẹ do nén và kích thước hiển thị.
Giữ So sánh để xem ảnh gốc. Bỏ tích Tách nền để xem ảnh đã căn chỉnh với nền gốc.
Tùy chọn Tinh chỉnh viền trên phông trơn bật sẵn trong bánh răng, dùng khi hai bên ảnh có màu
nền ổn định. Nếu mất chi tiết áo cùng màu phông, thử tắt tùy chọn để so sánh trước khi xuất.
Với máy yếu hoặc ảnh lớn, cập nhật đầu tiên có thể lâu hơn vì dùng độ phân giải đầu ra.


## ĐỒNG BỘ TÀI LIỆU PS
- Khi kết nối, app lấy ảnh hiện hành. Mở ảnh trong app sẽ mở bằng Photoshop trước.
- Khi Photoshop trống, nhấn F2 để chọn ảnh. Kiểm tra preview rồi bấm F2 để xuất.
- Chuyển tab hoặc đóng ảnh trong PS sẽ cập nhật preview khi app rảnh. Nếu sửa nội dung
  trên cùng tab, nhấn Lấy từ PS để làm mới. Đổi tab sẽ bỏ danh sách nhiều ảnh đang chờ.
- Khi chọn nhiều ảnh, ảnh đầu mở ngay, các ảnh tiếp theo mở lần lượt khi xuất.
- Không đổi tab khi đang xuất. Nếu có lỗi, lưu lại các tài liệu cần giữ trước khi đóng.
