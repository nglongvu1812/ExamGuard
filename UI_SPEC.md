# UI/UX Specification — Teacher Desktop + Student Mobile

## 1. Nguyên tắc

- Giáo viên không cần biết API, IP, Python, DB; app giải thích bằng ngôn ngữ đời thường.
- Sử dụng cùng thiết kế với teacher shell (desktop 1280px+) và student responsive phone (360–430px).
- Không thay status bằng màu thuần; mỗi trạng thái có icon, chữ, thời điểm, giải pháp.
- Lưu thao tác chỉ báo `Đang lưu...` → `Đã lưu` **sau server ACK**, không hiển thị giả.
- Không prefetch đáp án/điểm học sinh trước công bố dưới bất kỳ hình thức nào.

## 2. Teacher navigation

Năm mục: **Tổng quan**, **Lớp học**, **Ngân hàng đề**, **Lịch sử & Kết quả**, **Cài đặt** (ADR-020). Thanh trên cùng ghi tình trạng máy chủ và mạng đang dùng. Buổi thi đang mở thuộc Tổng quan, buổi đã xong thuộc Lịch sử & Kết quả. Chữ hiển thị không có tên trạng thái tiếng Anh hay từ kỹ thuật; `frontend/src/lib/wording.test.ts` giữ quy tắc này.

### T1 — Tổng quan (`/`) và Lịch sử & Kết quả (`/results`)

Tổng quan: buổi đang mở ở trên cùng với tình trạng và nút "Vào lại phòng thi", quy trình 3 bước (lớp, đề, mở phòng) kèm số liệu thật, địa chỉ cho học sinh (chọn mạng, sao chép) và mã QR. Lịch sử & Kết quả: bảng buổi đã xong, mới nhất trước, có bật "Hiện buổi thi đã ẩn". Mở app khi có buổi dở thì vào thẳng buổi đó một lần, sau đó giáo viên đi đâu tùy ý. Máy mới: bước nào chưa làm được thì nói rõ cần gì trước.

### T2 — Lớp học (`/classes`)

Danh sách lớp (năm học, sĩ số). Bảng học sinh (mã, tên, tình trạng). Nhập Excel/CSV có xem trước, báo trùng. Lưu trữ không làm mất lịch sử.

### T3 — Ngân hàng đề (`/sets`, `/sets/:setId`)

Nhập một tệp Word, PDF hoặc Excel tạo một đề. Trang đề có danh sách câu theo thứ tự (nút lên, xuống dùng được bằng bàn phím; bỏ câu; thêm câu từ đề khác; đổi tên; ẩn). Câu chưa duyệt nằm trong khung "Câu chờ xem": bản học sinh sẽ thấy, chữ trong tệp gốc, cảnh báo, chọn đáp án, sửa chữ, duyệt từng câu hoặc duyệt các câu đã rõ. Câu có cảnh báo không được duyệt hàng loạt.

### T4 — Tạo bài kiểm tra (`/exams/new`)

Một trang: lớp, đề, số phút, tên bài. Tùy chọn (trộn câu, trộn đáp án, bỏ bớt câu) mở ra khi cần. Đề chưa có câu nào thì không mở được phòng và nói rõ lý do.

### T5 — Phòng chờ (`/exams/:examId`)

QR, địa chỉ ngắn, mã phòng, nút chiếu lên màn hình lớn. Số em đã vào, mục "Cần xem", "Cho cả lớp vào", gỡ tên khỏi máy kèm lý do.

### T6 — Đang thi (cùng địa chỉ)

Đồng hồ, bốn con số (đang làm, đã nộp, mất mạng, chưa vào), "Cần chú ý" ở trên cùng, rồi bảng cả lớp (bài làm, kết nối, số câu đã lưu). Cộng giờ cả lớp, tạm dừng, đóng phòng. Bấm Xem cạnh tên một em để xem chi tiết và xử lý riêng.

### T7 — Kết quả (cùng địa chỉ)

Chấm, xét đáp án đến muộn, duyệt, công bố; mỗi lúc chỉ một nút chính cho bước tiếp theo. Số liệu của lớp (đã chấm, trung bình, cao nhất, phổ điểm), bảng điểm, tìm theo tên không dấu, tải Excel, lịch sử bài của từng em, sửa đáp án đúng kèm lý do. Phiếu giấy ở `/exams/:examId/paper`.

### T8 — Cài đặt (`/settings`)

Sao lưu và kiểm tra bản sao lưu, chọn địa chỉ mạng cho mã QR và cách xử lý khi điện thoại không vào được, ngưỡng mất kết nối, nhật ký, phiên bản.

## 3. Student screens

**S1 Connect:** hướng dẫn kết nối SSID qua màn teacher, QR/server URL (không tự dò SSID từ browser), báo nếu mất mạng LAN.

**S2 Join:** input mã học sinh/mã phòng/mã mời, tên hiển thị xác nhận; nếu trùng mã -> thông báo không lộ dữ liệu học sinh khác; status chờ duyệt.

**S3 Waiting:** hiển thị đã duyệt, đồng hồ server nếu cần, không chứa đề hay key. Teacher start broadcast triggers fetch exam.

**S4 Exam:** sticky timer/status, question progress, navigation, single-choice options, equations rendered local, image zoom, `Đang lưu/Đã lưu`, submit confirm. Không có nút link ra ngoài. Nếu nghi vấn page hidden, hiển thị cảnh báo sau khi return.

**S5 Incident/Offline:** rõ `Mất kết nối. Những đáp án có dấu đã lưu đã được ghi nhận; câu chưa đồng bộ cần chờ giáo viên xác nhận.` Nút retry không tự reset attempt/time. Lock state hiển thị lý do kỹ thuật và yêu cầu gọi giáo viên.

**S6 Submitted Waiting:** đã nộp, timestamp server, trạng thái chờ **toàn phiên + teacher review**, không score/key.

**S7 Published Result:** score/10, đúng/sai, question review chọn vs key, PDF download, PNG share (ẩn dữ liệu cá nhân nhạy cảm), receipt version and verify code. Nếu superseded, banner `Có kết quả cập nhật`.

## 4. Interaction + test expectations

- Modals confirm destructive/high impact operations: Start, End, Cancel, Publish, Force submit, Unlock, Regrade, Backup restore.
- Keyboard access and focus management; contrast. No audio required. Loading skeleton can be used but must not hide error.
- Mobile: no horizontal scrolling for single-choice except math/table content horizontally scrollable within content area; image preview pinch/zoom in modal.
- All teacher actions show success only after server confirms; double click idempotent.
- Error catalogue: invalid code, expired invite, access denied, server restarting, exam closed, locked, not published, unsupported file, parse ambiguity, DB unavailable, backup missing.

## 5. Visual design suggestion

Clean academic SaaS-like desktop: neutral slate, primary navy/teal, success green, warning amber, danger red. Avoid clone of specific commercial product. Teacher mode dense but readable, student mode distraction-free. Local bundled font supporting Vietnamese and math; consistent icon library offline.
