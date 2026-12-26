# Active Context — Agent cập nhật sau mọi phiên

## Current focus (2026-12-27)

- Bản 1.1.0, app Windows có cửa sổ Tauri (V11-101..104 `REVIEW`, ADR-028): mã, kiểm tra và thử trên máy bàn Windows 11 xong. Chưa phát hành. Bước tiếp theo: xem GitHub dựng lại cả bản Mac có đạt không, rồi mới phát hành khi người dùng đồng ý.

- Bản 1.0.0 (V10-101..110 `REVIEW`) đã kiểm tra, dựng và chạy thử trên máy bàn Windows 11 thật ngày 26/12; sửa hai lỗi chỉ có trên Windows (xem `progress.md`). Đã phát hành công khai `v1.0.0` ngày 26/12 từ commit `398cfb2`. Bước tiếp theo: thử bằng điện thoại thật, thử phát Wi-Fi trên laptop có card Wi-Fi.

- Đợt 7 "Phát Wi-Fi" (nhánh `feat/v07-phat-wifi`, dựng trên nhánh đợt 6, chưa gộp, chưa push): V7-702..705 `REVIEW`; V7-701 và V7-706 `BLOCKED` vì chưa có laptop Windows (ADR-024 `Proposed`). Bước tiếp theo: trên laptop Windows cài `requirements.lock.txt`, chạy `tools/wifi_probe.py` theo bảng thử trong plan, rồi dựng `ExamGuard.exe`. Hỏi trước khi tải `winrt-*` (0,36 MB) và `tesserocr` cho Windows (khoảng 23 MB).

- Đợt 6 "AI đọc đề" (nhánh `feat/v06-ai-doc-de`, dựng trên nhánh đợt 5, chưa gộp, chưa push): V6-601..606 trạng thái `REVIEW` (ADR-022, ADR-023). Chờ người dùng thử với đề thật và bản quét thật. Bản Windows cần tải thêm wheel `tesserocr` cho Windows (hỏi trước) và thử trên laptop Windows.

- Đợt 5 "Công thức chuẩn" (nhánh `feat/v05-cong-thuc`, chưa gộp, chưa push): V5-501..507 trạng thái `REVIEW` (ADR-021). Chờ người dùng thử với đề Word thật.
- Thiết kế ba phần người dùng đã duyệt 2026-12-26: `docs/superpowers/specs/2026-12-26-cong-thuc-ai-wifi-design.md`. Phần 1 công thức xong. Phần 2 xong ở mức `REVIEW` (đợt 6). Phần 3 (phát Wi-Fi, đợt 7, nhánh `feat/v07-phat-wifi`) xem dòng đầu. Phần 2 phải hỏi trước mỗi lần tải; phần 3 cần laptop Windows để thử.

## Trước đó (2026-12-22)

- Đang làm v0.2 theo spec `docs/superpowers/specs/2026-12-20-examguard-remaster-design.md`. Đợt 1 "Không mất bài" đã code xong, trạng thái `REVIEW`, đã gộp vào `master` trên máy, chưa push.
- Đợt 2 "App Mac" (nhánh `feat/v02-app-mac`): code, ADR-017, tài liệu và soát độc lập xong, trạng thái `REVIEW`. Còn thử với iPhone thật (V2-209).
- Đợt 3 "Vào phòng bằng tên" (đã gộp vào `feat/v02-app-mac` trên máy): code và tài liệu xong, trạng thái `REVIEW` (ADR-018). Học sinh quét QR, chạm tên, xác nhận; không còn mã tham gia cá nhân. Chưa thử trên iPhone thật.
- Soát độc lập nhánh đợt 3 xong: đã sửa chặn dò mã khi tải danh sách tên, lời mời "Tiếp tục" ghi họ tên, và máy nhận lại tên sau khi giáo viên gỡ phải chờ duyệt lại (dấu `REBOUND`, người dùng chọn 2026-12-21).
- Đợt 4 "Giao diện giáo viên" (đã gộp vào `feat/v02-app-mac` trên máy): code và tài liệu xong, trạng thái `REVIEW` (ADR-019). Bốn mục, Đề có thứ tự, một địa chỉ cho cả đời một buổi thi. Chưa push.
- Làm lại phần nhìn của đợt 4 theo kiểu bản cũ (V4-411, ADR-020, đã gộp vào `feat/v02-app-mac` trên máy): năm mục, trang Tổng quan, trang Lịch sử & Kết quả. Trạng thái `REVIEW`, chưa push.
- Tiếp theo: thử thật cùng người dùng trên iPhone; đợt 5 (đề ba phần) chưa có plan.
- Đã chốt: không tự khóa bài (ADR-014), đáp án đến muộn do giáo viên xét (ADR-015), gián đoạn thì hỏi bù giờ (ADR-016), học sinh chọn tên để vào phòng (ADR-018), giữ máy chủ Python, thử trên Mac Intel và iPhone trước.

## Trước đó: v0.1

- Phase: Toàn bộ Phase P0–P7 đã hoàn thành triển khai và nghiệm thu (`v0.1.0-beta.1`).
- Objective: Duy trì trạng thái ổn định của toàn bộ 33 bài kiểm thử tự động, gói phát hành Portable Windows `ExamGuard-v0.1.0-beta.1-win64-portable.zip` (47.55 MB, SHA-256 xác thực), kết quả đo tải dồn dập 45 học sinh ảo (3 lượt lặp, p95=727.9ms, 0 mất ACK), và trọn bộ tài liệu vận hành ngoại tuyến. Sẵn sàng cho giai đoạn thử nghiệm thực địa (`Field Pilot`).

## Last completed work

- 2026-11-08: Khắc phục triệt để lỗ hổng truy cập Admin từ điện thoại/mạng LAN:
  - Vấn đề: Điện thoại truy cập root URL `/` hoặc mở qua cổng chuyển tiếp (adb reverse / proxy) trước đây bị render nhầm giao diện Admin hoặc cấp token tự động do chưa có mã PIN bảo vệ.
  - Backend:
    - Bổ sung xác thực mã PIN giáo viên (`POST /api/v1/auth/teacher/login` và `POST /api/v1/auth/teacher/change-pin`) với mã băm HMAC-SHA256, so sánh thời gian không đổi, và giới hạn tần suất nhập sai (`SlidingWindowRateLimiter`). Mã PIN ban đầu mặc định: `123456`.
    - Cách ly mạng LAN (`serve_spa`): Mọi thiết bị kết nối từ mạng LAN (không phải loopback) truy cập vào `/` hoặc các đường dẫn giáo viên (`/classes`, `/exams`, v.v.) sẽ tự động bị chuyển hướng HTTP 307 trực tiếp sang `/join` (màn hình thi của học sinh).
    - Endpoint `POST /api/v1/auth/teacher/login` và `local-session` từ mạng LAN bị từ chối 403 Forbidden nếu chưa bật cờ `allow_lan_teacher_console`.
  - Frontend:
    - Tạo trang `TeacherLoginPage` yêu cầu nhập mã PIN quản trị giáo viên mới được vào bàn làm việc.
    - Điều hướng thông minh: Thiết bị di động mạng LAN mở root `/` tự động chuyển sang `/join`. Máy chủ PC mở `/` hiển thị form đăng nhập PIN.
    - Bổ sung chức năng "Đổi mã PIN Giáo viên" trực tiếp tại trang `SettingsBackupPage`.
    - Bổ sung nút "Đăng xuất Quản trị" trên thanh điều hướng sidebar và header.
  - Kiểm thử & Phát hành:
    - Bổ sung bài kiểm thử `test_teacher_pin_authentication_and_lan_boundary` (35/35 Pytest pass, 11/11 Vitest pass).
    - Đóng gói bản Portable v0.1.1 `ExamGuard-v0.1.1-win64-portable.zip` (SHA-256: `ecb9655f2c3f30ea5074aa0e5db582973913936c62c7e94388890f6529cba07d`).

- 2026-11-08: Tinh chỉnh phòng chờ, xóa phòng thi, bảo toàn mã học sinh và cấu hình favicon:
  - Backend:
    - Bổ sung Alembic migration `0008_student_invite_plaintext_code.py` và cột `invite_code` trên bảng `student_invites`.
    - Cập nhật `create_waiting_room_session` và `_transition_to_waiting_and_issue_invites` lưu mã dự thi dạng bản rõ để giáo viên có thể tra cứu và hiển thị lại bất cứ khi nào cần.
    - Bổ sung endpoint `GET /api/v1/rooms/{exam_id}/invites` trả về danh sách mã tham gia còn hiệu lực cho phòng thi.
    - Bổ sung `delete_exam_session` và endpoint `DELETE /api/v1/exams/{exam_id}` xóa cascade toàn bộ dữ liệu phụ thuộc (bài làm, thiết bị, sự cố, bản ghi phúc khảo, điểm số, bài nộp) kèm ghi nhật ký audit.
    - Cung cấp định tuyến `/favicon.ico` và `/favicon.svg` tường minh trên FastAPI backend.
  - Frontend:
    - Loại bỏ hoàn toàn thanh "Phòng thi gần đây" trên giao diện phòng chờ để loại trừ xung đột giao diện và tránh kẹt phòng cũ.
    - Sửa thuật toán chọn phòng tự động (`loadBase`): ưu tiên phòng đang mở (`WAITING`/`RUNNING`), không giữ phòng đã hủy (`CANCELLED`).
    - Tự động nạp mã dự thi (`roomApi.getRoomInvites`) khi phòng ở trạng thái `WAITING`, hiển thị bảng mã cấp cho học sinh ngay khi mở phòng.
    - Bổ sung nút màu đỏ "Xóa phòng thi" (có hộp thoại xác nhận an toàn) cho mọi phòng chờ, phòng đã hủy hoặc phòng đã kết thúc.
    - Cập nhật `index.html` với cache-busting query `?v=2` cho icon/favicon.
  - Đóng gói & Phát hành:
    - Toàn bộ pipeline `verify.ps1` (ruff, mypy, 34 bài pytest, eslint, tsc, 11 bài vitest, vite build) PASS 100%.
    - Đóng gói lại thành công `ExamGuard.exe` và `dist/release/ExamGuard-v0.1.0-beta.1-win64-portable.zip`.


- 2026-11-08: Sửa lỗi xung đột phòng chờ và hỗ trợ giáo viên vào lại phòng chờ:
  - Backend:
    - Bổ sung `cancel_exam_session` và endpoint `POST /api/v1/exams/{exam_id}/cancel`.
    - Triển khai chính sách một phòng chờ hoạt động (`Single Active Room Policy`): tự động hủy phòng chờ cũ ở trạng thái `WAITING` của lớp khi giáo viên mở phòng chờ mới (ghi nhật ký audit rõ ràng).
    - Thêm endpoint `GET /api/v1/exams/active` trả về phiên thi đang hoạt động (`WAITING` hoặc `RUNNING`).
  - Frontend:
    - `WaitingRoomPage`: Hỗ trợ route `/exams/:examId/waiting`, tự động phục hồi phòng thi đang hoạt động từ `getActiveExam()`, bổ sung nút "Hủy phòng chờ này" (có xác nhận) giúp giáo viên chủ động xóa phòng chờ cũ.
    - `DashboardPage`: Bổ sung banner nổi bật hiển thị phòng thi/phòng chờ đang hoạt động kèm mã phòng và nút 1-click "Vào lại phòng thi" giúp giáo viên quay lại ngay lập tức khi vô tình rời trang.
    - `TeacherLayout`: Cập nhật menu trực quan và linh hoạt.
  - Kiểm thử & Chất lượng:
    - Bổ sung bài kiểm thử `test_waiting_room_cancellation_and_active_exam_endpoint` trong `test_p1_roster_and_rooms.py`.
    - Chạy toàn bộ pipeline xác minh `tools/verify.ps1` (ruff, mypy, 34 bài pytest, eslint, tsc, 11 bài vitest, vite build): tất cả PASS.


- 2026-11-08: Hoàn thành Phase P7 (`EG-701`..`EG-712`).
  - Đóng gói PyInstaller onedir `ExamGuard.exe` (17.01 MB), bộ khởi chạy `ExamGuard.bat`, các tệp mẫu sẵn có (`samples/`), và nén bản phát hành portable `dist/release/ExamGuard-v0.1.0-beta.1-win64-portable.zip` (47.66 MB, SHA-256: `82c0803b96feb0cdcd3e5e8aef7419bf207f46139db70bade8f9ab5a7fb1edec`).
  - Khởi chạy lạnh thành công trên Microsoft Windows 11 Pro Build 28000; kiểm toán mạng xác nhận **0 kết nối WAN ra ngoài Internet** và 0 CDN ngoài.
  - Đo tải 45 học sinh ảo đồng thời qua `tools/load_test.py`: 3 lượt chạy đều đạt 100% nộp bài (45/45), 0 mất ACK, p95 thời gian lưu đáp án đạt 727.9 ms (< 1s), tiêu thụ RAM máy chủ 5.21 MB.
  - Bổ sung `test_p7_resilience_and_recovery.py`: vượt qua kiểm thử sập máy chủ khởi động lại qua WAL, xử lý an toàn khi hết đĩa sao lưu (`HTTP 507`), và khôi phục CSDL + assets sang máy tính thứ hai.
  - Biên soạn `CHANGELOG.md`, `LAN_AP_GUIDE.md`, `TEACHER_QUICKSTART.md`, `STUDENT_QUICKSTART.md`, `RELEASE_CHECKLIST.md` và `docs/phase-reports/PHASE_P7_REPORT.md`.
