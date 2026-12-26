# Known Issues / Assumptions

## v1.0 (2026-12-26)

- Chưa thử: iPhone và Android thật, rút nguồn thật, phát Wi-Fi thật. Bản Windows đã chạy thử trên một máy bàn Windows 11 thật (không có card Wi-Fi); máy học sinh là máy ảo chạy ngay trên máy đó, nên tường lửa chưa được thử từ máy khác.
- Windows có thể xếp mạng của lớp là Public. Khi đó phải cho phép ExamGuard trên Public networks thì điện thoại mới vào được.
- Từ 1.1.0, bản Windows dùng WebView2: bộ nhớ đệm nằm ở `%LOCALAPPDATA%\vn.examguard.app`, ngoài thư mục app. Sau khi lên từ 1.0.0, Windows hỏi tường lửa lại một lần vì tên chương trình máy chủ đổi. Chưa thử trên Windows 10.
- App chưa ký số nên Windows SmartScreen và macOS cảnh báo ở lần mở đầu. Bản Mac chỉ cho máy Intel.
- Tự cập nhật: chỉ kiểm tra SHA-256 do GitHub công bố, chưa có khóa ký riêng (ADR-027). Tải dở phải tải lại từ đầu. Chỉ kiểm tra một lần mỗi khi mở app.
- Tự cập nhật: mất điện đúng lúc đang đổi tên tệp (dưới một giây) thì app có thể thiếu tệp. Dữ liệu không bị đụng tới; bản cũ còn trong thư mục `.examguard-old` cạnh app, hoặc tải lại app.
- Thang điểm đúng/sai và trả lời ngắn chưa đối chiếu với văn bản gốc của Bộ (ADR-026).
- Đề giấy và phiếu tô chưa có câu đúng/sai và trả lời ngắn.
- MathType trước bản 4 chưa đọc được, chỉ báo cho giáo viên.
- Đề ngữ âm mà người soạn quên gạch chân ở một phương án thì app báo để giáo viên xem; trong đề Anh thật có 11 câu như vậy.
- Đoạn văn chung ghi "Câu 14 và Câu 15" theo số trong tệp gốc; khi trộn câu, số trên màn hình học sinh có thể khác.
- Đề Toán là bản quét: 0/22 câu duyệt được ngay, câu nào cũng phải so lại.

## v0.2 đợt 1 (2026-12-21)

- Chưa thử iPhone thật, rút nguồn laptop thật, Windows. Kiểm thử mới giết tiến trình, chưa mô phỏng mất điện.
- Trên Windows chưa kiểm tra việc mở lại đúng cổng sau khi tắt ngang.
- Khi 45 máy gửi liên tục không nghỉ, p95 có lượt vượt 1 giây trên ổ SSD SATA của máy đo, vì ổ đĩa có lúc ghi chậm 70–360 ms. Không mất đáp án.
- Chờ người dùng chốt: em nào điện thoại đã tự nộp lúc hết giờ thì giáo viên không cộng giờ được nữa. Ở v0.1 bài còn mở đến khi đóng phòng.
- Giáo viên đóng phòng đúng lúc một em đang tải đề lần đầu: bài của em có thể kẹt ở trạng thái đang làm và đáp án sau đó bị từ chối. Khoảng hở rất nhỏ.
- Phòng đã đóng mà em tắt hẳn tab khi còn câu chờ gửi thì không vào lại được để gửi. Đợt 3 chưa xử lý: danh sách tên trả 404 khi phòng đã đóng.
- Đợt 2: chọn Thoát từ biểu tượng app trên Dock, hoặc đăng xuất/tắt máy, vẫn đóng app mà không hỏi khi đang thi. Đáp án đã lưu còn nguyên; mở lại thì app hỏi bù giờ. Cmd+Q, mục Thoát và nút đỏ thì có hỏi.
- Đợt 2: app chưa ký Developer ID, chưa công chứng, chỉ chạy trên Mac Intel; chưa thử trên máy Mac khác. Trên macOS 10.15–11.2 việc tải tệp có thể không chạy (thư viện webview cần 11.3 trở lên); chưa có máy để thử.
- Đợt 2: chép riêng `ExamGuard.app` mà quên `ExamGuardData` thì app mở ra trống, không báo gì.
- Trong app chưa có nút khôi phục từ tệp sao lưu `.zip`, mới có nút "Kiểm tra" trong Cài đặt.
- Đợt 3: trên điện thoại dùng chung, em sau quét QR cùng phòng sẽ được mời "Tiếp tục làm bài" của em trước (lưu trong localStorage, cùng khóa trình duyệt nên máy chủ trả lại bài đó). Lời mời ghi họ tên em trước để em nhận ra và bấm "Chọn tên khác".
- Đợt 3: QR ở phòng chờ dùng địa chỉ mạng máy chủ tự chọn. Laptop nối nhiều mạng thì có thể chọn sai; đổi ở Tổng quan hoặc Cài đặt.
- Đợt 3: ai có mã phòng và ở trong Wi-Fi lớp xem được họ tên cả lớp của phòng đang mở (đổi lại đã chấp nhận ở ADR-018).
- Đợt 3: em đổi máy giữa giờ phải chờ giáo viên bấm "Cho vào" lần nữa (dấu `REBOUND`); đồng hồ vẫn chạy trong lúc chờ.
- Bản sao lưu tự động chưa có giới hạn số lượng: mỗi buổi thi thêm hai bản.
- Đợt 4: bỏ một câu khỏi Đề thì câu đó không còn hiện ở đâu, trừ khi còn trong đề khác; muốn dùng lại phải nhập lại tệp.
- Đợt 4: tệp PDF thường có cảnh báo ở nhiều câu nên phải duyệt từng câu.
- Đợt 4: máy chủ chạy lại giữa giờ thì cửa sổ app mở lại từ đầu. Buổi đang chờ hoặc đang thi tự mở lại; nếu đang xem kết quả thì về Tổng quan và mất chữ đang gõ dở.
- Đợt 4: cộng giờ cả lớp mà mất phản hồi rồi gửi lại với số phút khác thì máy chủ giữ lần đầu, nhưng màn hình ghi số phút mới. Đồng hồ luôn đúng theo máy chủ.
- Đợt 4: đóng hộp cộng giờ cả lớp trong lúc đang gửi thì giờ vẫn được cộng.
- Đợt 4: xếp lại câu trong Đề đúng lúc một câu vừa được duyệt có thể làm rơi câu đó khỏi đề. Khoảng hở rất nhỏ.
- Đợt 4: một câu trả lời cũ của máy chủ đến trễ có thể làm màn hình buổi thi lùi lại trong tối đa 3 giây.
- Đợt 4: dòng thông báo xanh hiện ở đầu trang nên đẩy các nút xuống một đoạn khi hiện và khi tắt.
- Đợt 5: câu đã duyệt trước đây không tự đổi. Muốn có công thức đúng thì nhập lại tệp.
- Đợt 5: "H2SO4" gõ thường, không hạ chỉ số, vẫn hiện như gõ. Máy không đoán, vì "BC2" có thể là BC².
- Đợt 5: trong phần duyệt đề chưa sửa được công thức, chỉ sửa được chữ quanh nó.
- Đợt 5: đề giấy viết phân số và ma trận trên một dòng: "(x+1)/2", "[1 2; 3 4]". Ảnh nằm trong phương án chưa được in lên đề giấy (có từ trước).
- Công thức trong tệp PDF chưa được đọc thành công thức.
- Đợt 6: đã thử bốn đề thật (v1.0); kiểu đề khác có thể đọc kém hơn.
- Đợt 6: PDF chưa đọc được đáp án đánh dấu bằng gạch chân hoặc màu; câu đó báo chưa thấy đáp án.
- Đợt 6: bảng số liệu trong câu hỏi được ghi thành dòng chữ và có cảnh báo; app chưa có kiểu nội dung bảng.
- Đợt 6, bản quét: chỉ đo trên bản quét giả. Khoảng 1/5 số câu tách chưa đúng với bản quét văn phòng, hơn 1/3 với bản quét mờ. Giáo viên phải so từng câu.
- Đợt 6, bản quét: máy hay sai dấu mà không biết mình sai ("thể" thành "thẻ"), nên mọi câu đều bị nhắc so lại.
- Đợt 6, bản quét: công thức thành ảnh cắt. Ảnh có thể dính nét bút khoanh đáp án; có cảnh báo riêng, giáo viên phải nhìn.
- Đợt 6, bản quét: đáp án đánh dấu bằng gạch chân, in đậm hoặc khoanh tay không đọc được; câu đó báo chưa có đáp án.
- Đợt 6, bản quét: một ít đoạn lời giải (3/109 với bản quét rõ) vẫn có thể dính vào câu. Giáo viên phải xem trước khi duyệt.
- Đợt 6, bản quét: cần macOS 15 trở lên. Máy cũ hơn thì app vẫn chạy nhưng báo không đọc được trang quét như trước.
- Đợt 6, bản quét: trên Windows đã đọc đúng một trang quét tự tạo, cả khi thư mục có dấu tiếng Việt (lỗi Tesseract không mở được dữ liệu đã sửa ngày 26/12). Chưa thử đề quét thật trên Windows.
- Đợt 6, bản quét: mỗi tệp đọc tối đa 60 trang quét. Trang nén JBIG2 hoặc ghép từ nhiều dải ảnh chưa được thử.

## Giới hạn kỹ thuật & Ràng buộc hiện tại (Cập nhật sau P6)

- Chưa có dữ liệu chạy thực nghiệm ngoài lớp học trên nhiều điện thoại vật lý (`EG-008`, `EG-407`, `EG-711` giữ trạng thái `REVIEW`) và chưa quét thử ảnh chụp camera điện thoại ngoài đời thực với phiếu OMR in giấy (mới kiểm thử trên phiếu sinh trực tiếp kết hợp biến dạng nghiêng -6°/+5.5°, giảm sáng, tô đúp, nét nhạt và cắt mất góc).
- `Ubuntu-R.ttf` / `Ubuntu-B.ttf` gặp lỗi ReportLab ToUnicode `\x00` với một số chữ tiếng Việt ghép dấu; đã đổi `_ensure_pdf_fonts()` sang ưu tiên `DejaVuSans.ttf` giải quyết triệt để lỗi tìm/chọn text tiếng Việt trong mọi PDF xuất ra.
- (Đã đổi ở đợt 6, ADR-023) Không nhúng sẵn `tesseract`/`pdftoppm` trong bản Portable (`v0.1.0-beta.1`) để giữ dung lượng nhỏ gọn, cấp phép sạch BSD/MIT/Apache và tránh nhận diện sai công thức; PDF scan toàn ảnh hiển thị cảnh báo `PDF_LOW_TEXT_DENSITY_OCR_NEEDED` và trích ảnh trang gốc cho giáo viên đối chiếu.
- Đợt 7, phát Wi-Fi: chưa chạy trên Windows thật, mới chạy với Windows giả. Cần thử bằng `tools/wifi_probe.py`: có phát được không, điện thoại có nhận địa chỉ và mở được trang không, tường lửa, giữ 45 phút, chạy pin, số máy tối đa.
- Đợt 7, phát Wi-Fi: con số 8 máy là số thường gặp, chưa đo. Một dự án khác dùng cùng cách ghi nhận card Intel AX201 có lúc từ chối phát và rớt khi chạy pin.
- Đợt 7, phát Wi-Fi: hướng dẫn trên Mac chưa bật thử vì máy phát triển không có card Wi-Fi.
- Đợt 7, phát Wi-Fi, lỗi nhỏ chưa sửa: (1) Wi-Fi tự tắt mà laptop còn mạng khác thì lời "địa chỉ đổi" hiện cạnh lời báo mất Wi-Fi, hai lời khuyên khác nhau; (4) Windows trả lời đúng lúc hết 15 giây chờ thì có thể sót một bộ nghe; (5) chưa có test nhật ký cho riêng `windows_wifi.py`; (6) hướng dẫn tường lửa chỉ có ở Cài đặt.
- Đợt 7, phát Wi-Fi: mật khẩu Wi-Fi nằm trong cơ sở dữ liệu và bản sao lưu (ADR-024).
- Windows Hotspot có thể không chạy khi không có Internet hoặc không hỗ trợ số clients mong muốn; router/AP offline đề nghị.
- Browser API không nhận MAC/IMEI; device binding bypass được nếu đổi browser/xóa dữ liệu; anti-cheat là răn đe/cảnh báo.
- HTTP LAN không mã hóa; không thể khẳng định an toàn khi dùng Wi-Fi công cộng không tin cậy.
- Quy định thi chính thức phụ thuộc chính sách cơ sở giáo dục và pháp luật đang có hiệu lực khi deploy.

## Issue log template

```text
ID / severity / introduced:
Symptoms:
Reproduction:
Expected vs actual:
Logs/screenshots:
Root cause (or unconfirmed):
Workaround:
Fix task and test:
```
