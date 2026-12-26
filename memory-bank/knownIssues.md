# Known Issues / Assumptions

## v0.2 đợt 1 (2026-12-21)

- Chưa thử iPhone thật, rút nguồn laptop thật, Windows. Kiểm thử mới giết tiến trình, chưa mô phỏng mất điện.
- Trên Windows chưa kiểm tra việc mở lại đúng cổng sau khi tắt ngang.
- Khi 45 máy gửi liên tục không nghỉ, p95 có lượt vượt 1 giây trên ổ SSD SATA của máy đo, vì ổ đĩa có lúc ghi chậm 70–360 ms. Không mất đáp án.
- Bộ chống dò mã đếm theo địa chỉ IP (10 lần/60 giây). Từ đợt 3, vào phòng thành công thì xóa bộ đếm, nên chỉ lượt hỏng (403, 409) bị đếm. Còn lại: nếu router làm mọi điện thoại chung một IP và hơn 10 em bấm vào trong cùng một khoảnh khắc, vài em có thể nhận "Thử sai quá nhiều lần" và phải bấm lại.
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
- Đợt 4: câu nháp mà giáo viên không muốn dùng vẫn được đếm "chờ xem"; chưa có nút bỏ hẳn.
- Đợt 4: tệp PDF thường có cảnh báo ở nhiều câu nên phải duyệt từng câu.
- Đợt 4: bảng đáp án ở cuối tệp `.docx` ("BẢNG ĐÁP ÁN THAM CHIẾU") không được đọc; câu không đánh dấu đáp án ngay trong câu sẽ nằm ở mục chờ xem và giáo viên chọn đáp án bằng tay. Có từ trước, để đợt 5.
- Đợt 4: máy chủ chạy lại giữa giờ thì cửa sổ app mở lại từ đầu. Buổi đang chờ hoặc đang thi tự mở lại; nếu đang xem kết quả thì về Tổng quan và mất chữ đang gõ dở.
- Đợt 4: mạng đã chọn cho mã QR (ở Tổng quan hoặc Cài đặt) không được nhớ sau khi tắt app.
- Đợt 4: cộng giờ cả lớp mà mất phản hồi rồi gửi lại với số phút khác thì máy chủ giữ lần đầu, nhưng màn hình ghi số phút mới. Đồng hồ luôn đúng theo máy chủ.
- Đợt 4: đóng hộp cộng giờ cả lớp trong lúc đang gửi thì giờ vẫn được cộng.
- Đợt 4: xếp lại câu trong Đề đúng lúc một câu vừa được duyệt có thể làm rơi câu đó khỏi đề. Khoảng hở rất nhỏ.
- Đợt 4: một câu trả lời cũ của máy chủ đến trễ có thể làm màn hình buổi thi lùi lại trong tối đa 3 giây.
- Đợt 4: dòng thông báo xanh hiện ở đầu trang nên đẩy các nút xuống một đoạn khi hiện và khi tắt.
- Đợt 5: câu đã duyệt trước đây không tự đổi. Muốn có công thức đúng thì nhập lại tệp.
- Đợt 5: công thức MathType kiểu cũ chưa đọc được, chỉ báo cho giáo viên. Chưa có tệp mẫu thật để làm.
- Đợt 5: "H2SO4" gõ thường, không hạ chỉ số, vẫn hiện như gõ. Máy không đoán, vì "BC2" có thể là BC².
- Đợt 5: trong phần duyệt đề chưa sửa được công thức, chỉ sửa được chữ quanh nó.
- Đợt 5: đề giấy viết phân số và ma trận trên một dòng: "(x+1)/2", "[1 2; 3 4]". Ảnh nằm trong phương án chưa được in lên đề giấy (có từ trước).
- Công thức trong tệp PDF chưa được đọc thành công thức.
- Đợt 6: độ đúng mới đo trên đề giả, chưa thử với đề thật của giáo viên. Đề thật có thể thấp hơn.
- Đợt 6: PDF chưa đọc được đáp án đánh dấu bằng gạch chân hoặc màu; câu đó báo chưa thấy đáp án.
- Đợt 6: bảng số liệu trong câu hỏi được ghi thành dòng chữ và có cảnh báo; app chưa có kiểu nội dung bảng.
- Đợt 6: câu đúng/sai và trả lời ngắn được tách riêng nhưng chưa duyệt được, vì app mới chấm loại chọn một phương án.
- Đợt 6, bản quét: chỉ đo trên bản quét giả. Khoảng 1/5 số câu tách chưa đúng với bản quét văn phòng, hơn 1/3 với bản quét mờ. Giáo viên phải so từng câu.
- Đợt 6, bản quét: máy hay sai dấu mà không biết mình sai ("thể" thành "thẻ"), nên mọi câu đều bị nhắc so lại.
- Đợt 6, bản quét: công thức thành ảnh cắt. Ảnh có thể dính nét bút khoanh đáp án; có cảnh báo riêng, giáo viên phải nhìn.
- Đợt 6, bản quét: đáp án đánh dấu bằng gạch chân, in đậm hoặc khoanh tay không đọc được; câu đó báo chưa có đáp án.
- Đợt 6, bản quét: một ít đoạn lời giải (3/109 với bản quét rõ) vẫn có thể dính vào câu. Giáo viên phải xem trước khi duyệt.
- Đợt 6, bản quét: cần macOS 15 trở lên. Máy cũ hơn thì app vẫn chạy nhưng báo không đọc được trang quét như trước.
- Đợt 6, bản quét: chưa thử trên Windows. Rủi ro cần thử: thư mục cài đặt có dấu tiếng Việt (tên người dùng Windows) có thể làm Tesseract không mở được dữ liệu; khi đó app báo như máy không đọc được.
- Đợt 6, bản quét: mỗi tệp đọc tối đa 60 trang quét. Trang nén JBIG2 hoặc ghép từ nhiều dải ảnh chưa được thử.
- Đợt 5: chưa thử với đề Word thật của giáo viên; mới thử bằng đề tự tạo. Chưa thử trên iPhone thật.

## Giới hạn kỹ thuật & Ràng buộc hiện tại (Cập nhật sau P6)

- Chưa có dữ liệu chạy thực nghiệm ngoài lớp học trên nhiều điện thoại vật lý (`EG-008`, `EG-407`, `EG-711` giữ trạng thái `REVIEW`) và chưa quét thử ảnh chụp camera điện thoại ngoài đời thực với phiếu OMR in giấy (mới kiểm thử trên phiếu sinh trực tiếp kết hợp biến dạng nghiêng -6°/+5.5°, giảm sáng, tô đúp, nét nhạt và cắt mất góc).
- `Ubuntu-R.ttf` / `Ubuntu-B.ttf` gặp lỗi ReportLab ToUnicode `\x00` với một số chữ tiếng Việt ghép dấu; đã đổi `_ensure_pdf_fonts()` sang ưu tiên `DejaVuSans.ttf` giải quyết triệt để lỗi tìm/chọn text tiếng Việt trong mọi PDF xuất ra.
- (Đã đổi ở đợt 6, ADR-023) Không nhúng sẵn `tesseract`/`pdftoppm` trong bản Portable (`v0.1.0-beta.1`) để giữ dung lượng nhỏ gọn, cấp phép sạch BSD/MIT/Apache và tránh nhận diện sai công thức; PDF scan toàn ảnh hiển thị cảnh báo `PDF_LOW_TEXT_DENSITY_OCR_NEEDED` và trích ảnh trang gốc cho giáo viên đối chiếu.
- Đợt 7, phát Wi-Fi: chưa chạy trên Windows thật, mới chạy với Windows giả. Cần thử bằng `tools/wifi_probe.py`: có phát được không, điện thoại có nhận địa chỉ và mở được trang không, tường lửa, giữ 45 phút, chạy pin, số máy tối đa.
- Đợt 7, phát Wi-Fi: con số 8 máy là số thường gặp, chưa đo. Một dự án khác dùng cùng cách ghi nhận card Intel AX201 có lúc từ chối phát và rớt khi chạy pin.
- Đợt 7, phát Wi-Fi: hướng dẫn trên Mac chưa bật thử vì máy phát triển không có card Wi-Fi.
- Đợt 7, phát Wi-Fi, lỗi nhỏ chưa sửa: (1) Wi-Fi tự tắt mà laptop còn mạng khác thì lời "địa chỉ đổi" hiện cạnh lời báo mất Wi-Fi, hai lời khuyên khác nhau; (2) bật Wi-Fi khi đã có em vào phòng thì không hỏi trước, các em đó có thể phải vào lại và cần gỡ tên; (3) cơ sở dữ liệu ghi lỗi thì nút tắt Wi-Fi không tắt được; (4) Windows trả lời đúng lúc hết 15 giây chờ thì có thể sót một bộ nghe; (5) chưa có test nhật ký cho riêng `windows_wifi.py`; (6) hướng dẫn tường lửa chỉ có ở Cài đặt.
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
