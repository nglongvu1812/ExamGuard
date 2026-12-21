# Known Issues / Assumptions

## v0.2 đợt 1 (2026-12-21)

- Chưa thử iPhone thật, rút nguồn laptop thật, Windows. Kiểm thử mới giết tiến trình, chưa mô phỏng mất điện.
- Trên Windows chưa kiểm tra việc mở lại đúng cổng sau khi tắt ngang.
- Khi 45 máy gửi liên tục không nghỉ, p95 có lượt vượt 1 giây trên ổ SSD SATA của máy đo, vì ổ đĩa có lúc ghi chậm 70–360 ms. Không mất đáp án.
- Bộ chống dò mã đếm theo địa chỉ IP (10 lần/60 giây). Từ đợt 3, vào phòng thành công thì xóa bộ đếm, nên chỉ lượt hỏng (403, 409) bị đếm. Còn lại: nếu router làm mọi điện thoại chung một IP và hơn 10 em bấm vào trong cùng một khoảnh khắc, vài em có thể nhận "Thử sai quá nhiều lần" và phải bấm lại.
- Chờ người dùng chốt: em nào điện thoại đã tự nộp lúc hết giờ thì giáo viên không cộng giờ được nữa. Ở v0.1 bài còn mở đến khi đóng phòng.
- Giáo viên đóng phòng đúng lúc một em đang tải đề lần đầu: bài của em có thể kẹt ở trạng thái đang làm và đáp án sau đó bị từ chối. Khoảng hở rất nhỏ.
- Phòng đã đóng mà em tắt hẳn tab khi còn câu chờ gửi thì không vào lại được để gửi. Đợt 3 chưa xử lý: danh sách tên trả 404 khi phòng đã đóng.
- Đợt 3: trên điện thoại dùng chung, em sau quét QR cùng phòng sẽ được mời "Tiếp tục làm bài" của em trước (lưu trong localStorage, cùng khóa trình duyệt nên máy chủ trả lại bài đó). Lời mời ghi họ tên em trước để em nhận ra và bấm "Chọn tên khác".
- Đợt 3: QR ở phòng chờ dùng địa chỉ mạng máy chủ tự chọn. Laptop nối nhiều mạng thì có thể chọn sai; trang tổng quan vẫn có ô chọn card mạng.
- Đợt 3: ai có mã phòng và ở trong Wi-Fi lớp xem được họ tên cả lớp của phòng đang mở (đổi lại đã chấp nhận ở ADR-018).
- Đợt 3: em đổi máy giữa giờ phải chờ giáo viên bấm "Cho vào" lần nữa (dấu `REBOUND`); đồng hồ vẫn chạy trong lúc chờ.
- Đợt 3, để sau (soát cuối): gỡ tên không chạy trong khóa ghi chung, nên máy đang vào đúng lúc đó có thể nhận 401 và phải quét lại; bấm "Chọn tên khác" mà bị từ chối thì quay về màn hình "Tiếp tục"; chưa có test tranh chấp thật giữa trả tên và duyệt, chưa có test em rời lớp giữa chừng; đường `/join` vẫn để dò mã phòng (đếm theo IP và mã, có từ trước).
- Bản sao lưu tự động chưa có giới hạn số lượng: mỗi buổi thi thêm hai bản.
- Màn hình "đã nộp" của học sinh còn hiện giờ dạng UTC thô; sửa ở đợt 4.

## Giới hạn kỹ thuật & Ràng buộc hiện tại (Cập nhật sau P6)

- Chưa có dữ liệu chạy thực nghiệm ngoài lớp học trên nhiều điện thoại vật lý (`EG-008`, `EG-407`, `EG-711` giữ trạng thái `REVIEW`) và chưa quét thử ảnh chụp camera điện thoại ngoài đời thực với phiếu OMR in giấy (mới kiểm thử trên phiếu sinh trực tiếp kết hợp biến dạng nghiêng -6°/+5.5°, giảm sáng, tô đúp, nét nhạt và cắt mất góc).
- `Ubuntu-R.ttf` / `Ubuntu-B.ttf` gặp lỗi ReportLab ToUnicode `\x00` với một số chữ tiếng Việt ghép dấu; đã đổi `_ensure_pdf_fonts()` sang ưu tiên `DejaVuSans.ttf` giải quyết triệt để lỗi tìm/chọn text tiếng Việt trong mọi PDF xuất ra.
- Không nhúng sẵn `tesseract`/`pdftoppm` trong bản Portable (`v0.1.0-beta.1`) để giữ dung lượng nhỏ gọn, cấp phép sạch BSD/MIT/Apache và tránh nhận diện sai công thức; PDF scan toàn ảnh hiển thị cảnh báo `PDF_LOW_TEXT_DENSITY_OCR_NEEDED` và trích ảnh trang gốc cho giáo viên đối chiếu.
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
