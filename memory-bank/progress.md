# Progress Log — không được tự bịa trạng thái

2026-12-27 — v1.1.0, app Windows có cửa sổ riêng (V11-101..104): REVIEW, chưa phát hành
- Vỏ Tauri chạy trên Windows (ADR-028). `ExamGuard.exe` là cửa sổ, máy chủ chạy ẩn trong `examguard-server`.
- Bản 1.0.0 đã phát hành, mở như giáo viên dùng, tự lên 1.1.0 trong 9,9 giây; dữ liệu còn nguyên, `_internal` cũ được dọn. `check_update.py`: 1.0.0 lên 1.1.0 mất 7,6 giây, 1.1.0 lên bản giả 9.9.9 mất 8,0 giây.
- Chạy từ thư mục có dấu tiếng Việt: mở 4,5 giây; nhập ba đề mẫu và một trang quét tự tạo; 45 máy ảo qua địa chỉ LAN, lưu đáp án p95 75 ms. Tắt ngang máy chủ sau lượt thi: tự chạy lại sau 2,8 giây, đúng cổng cũ, 225/225 đáp án còn đủ.
- Đóng khi có phòng chờ: app hỏi; dấu X và "Ở lại" giữ app chạy, chỉ nút "Đóng ExamGuard" mới đóng. Cửa sổ bị tắt ngang thì máy chủ tự dừng sau 1,6 giây. Tải Excel, PDF, ảnh được. Thiếu WebView2 (giả lập) thì mở bằng trình duyệt.
- Lỗi tìm thấy và đã sửa: `tauri-plugin-dialog` trên Windows báo Esc và dấu X như nút thứ hai, tức là sẽ đóng app giữa buổi thi.
- Kiểm tra: 504 pytest qua, 5 bỏ qua (chỉ dành cho macOS/Linux); 295 vitest, 7 cargo test, clippy, ruff, mypy, eslint, tsc đều qua. Mã vỏ cho Mac mới soát kiểu bằng biên dịch chéo.
- Phần lái trang tự động dùng một bản vỏ dựng riêng có cổng soi lỗi; cập nhật từ 1.0.0 dùng đúng gói phát hành.
- Chưa thử: điện thoại thật, laptop, Windows 10, tường lửa từ máy khác; vỏ Mac chưa biên dịch lại sau khi sửa.

2026-12-26 — v1.0.0 trên máy Windows 11 thật (V10-109, V10-110): REVIEW
- Máy bàn, mạng dây, không có card Wi-Fi. 485 pytest qua, 20 bỏ qua (chỉ dành cho macOS/Linux); 295 vitest, ruff, mypy, eslint, tsc, build qua.
- Dựng được `ExamGuard.exe` 1.0.0. Cập nhật thật lên bản giả 9.9.9: qua `check_update.py` 8,7 giây, qua cửa sổ đen như giáo viên dùng 12,8 giây; dữ liệu còn nguyên, không để lại tệp thừa.
- Chạy từ thư mục có dấu tiếng Việt: nhập ba đề mẫu và một trang quét tự tạo, 45 máy ảo qua địa chỉ LAN, tắt ngang chương trình: 270/270 đáp án còn đủ, mở lại đúng cổng cũ. Lưu đáp án p95 51 ms (nghỉ trung bình 1 giây giữa các câu).
- Hai lỗi tìm thấy và đã sửa, mỗi lỗi có test hỏng trước: (1) bản mới được gọi với stdin của máy chủ nên treo khi chạy dưới `--app` trên Windows, làm hỏng bước cập nhật của workflow; (2) Tesseract không mở được đường dẫn có dấu nên đề quét ra 0 câu.
- `wifi_probe.py` báo `refused` sau 0,4 giây vì máy không có card Wi-Fi. V7-701, V7-706 vẫn `BLOCKED`.
- Chưa thử: điện thoại thật, tường lửa từ máy khác, bốn đề thật trên Windows.

2026-12-26 — v1.0.0 (V10-101..110): REVIEW
- Bốn đề thật (Toán bản quét, Lý, Hóa, Anh) đọc đủ câu. Thi thử với 40 máy ảo, giữa giờ `kill -9` máy chủ: 0 đáp án mất, 0 điểm lệch, xem điểm sớm bị chặn 403. Đề thật không đưa vào kho mã.
- Tự cập nhật thử bằng app Mac thật: 1.0.0 lên bản giả 9.9.9 mất 37,5 giây, dữ liệu còn nguyên.
- Kiểm tra 1.0.0: 503 pytest, 295 vitest, ruff, mypy, eslint, tsc, build, cargo clippy, cargo test 7/7 đều qua trên Mac; trên Windows của GitHub pytest hỏng 2 test, đã sửa ở `3a20dda`, chưa có kết quả chạy lại.
- Chưa thử: điện thoại thật, laptop Windows thật, rút nguồn thật, phát Wi-Fi thật.

2026-12-26 — Đợt 7, phát Wi-Fi từ laptop (V7-702..705 REVIEW; V7-701, V7-706 BLOCKED)
- Nút bật/tắt Wi-Fi trên Windows, mã QR, số máy đang nối, màn chiếu hai mã, lời báo khi Wi-Fi tự tắt giữa buổi thi, hướng dẫn bật tay trên Mac, giữ laptop Windows không ngủ.
- Soát độc lập cả nhánh: 0 lỗi nghiêm trọng, 5 lỗi quan trọng, 6 lỗi nhỏ. Đã sửa 5 lỗi quan trọng, mỗi lỗi có test hỏng trước; lỗi nhỏ ghi ở `knownIssues.md`.
- Kiểm tra: 393 pytest, 274 vitest, ruff, mypy (cả chế độ Windows), eslint, tsc, build đều qua; 7 cargo test qua trước lượt sửa cuối, phần vỏ Mac không đổi. Xem trên trình duyệt với Windows giả ở 1280 và 768 px trước lượt sửa cuối.
- Chưa làm: Windows thật, điện thoại thật, bật Chia sẻ internet trên Mac thật, dựng `ExamGuard.exe`.

2026-12-26 — v0.2 đợt 5 "Công thức chuẩn" (V5-501..V5-507): REVIEW
- `tools/verify.sh` đạt mọi mục: 309 pytest, 256 vitest, ruff, mypy, eslint, tsc, build, cargo clippy, cargo test 7/7.
- Xem tận mắt với đề Word tự tạo 7 câu (Toán, Hóa, biểu đồ), thư mục dữ liệu riêng: phần duyệt đề, trang học sinh ở bề rộng 375 px, tệp PDF đề giấy. Đo cả 7 câu trên trang học sinh: không thanh cuộn thừa, không lỗi vẽ công thức.
- Lỗi tìm thấy lúc xem và soát, đã sửa: thanh cuộn thừa dưới công thức ngắn; chữ trong biểu đồ quá nhỏ trên điện thoại và trên giấy; phông ảnh thiếu chữ có dấu; gạch chân một phần phương án bị coi là đáp án (có 8 test).
- Chưa thử: đề Word thật, iPhone thật, trang kết quả sau công bố (dùng chung thành phần hiển thị), app Mac đóng gói, Windows. Chưa có người khác soát độc lập.

2026-12-22 — V4-411 "Giao diện theo kiểu bản cũ, bớt thừa": REVIEW
- Người dùng chê giao diện đợt 4 quá đơn giản và duyệt mẫu mới. Đã đưa mẫu vào mọi trang giáo viên; máy chủ, API, cơ sở dữ liệu không đổi (ADR-020).
- Kiểm tra tự động (mọi mục của `tools/verify.sh`, chạy song song): 209 pytest, 242 vitest, ruff, mypy, eslint, tsc, build, cargo clippy, cargo test 7/7 đều đạt. Sau lượt đó chỉ đổi ngưỡng bề rộng của ba màn hình (px sang rem), đã chạy lại vitest, eslint, tsc và dựng lại app.
- Soát mắt với lớp giả 45 em, 43 máy giả lập, ở 1280×820 và 900×600: đủ các trang, không cuộn ngang. Đo tương phản năm trang trong menu: chữ đạt từ 4,5:1.
- Thử trong app Mac thật (bản chép riêng, dữ liệu giả): mở lại buổi dở, Tổng quan, Sao chép địa chỉ, Lịch sử & Kết quả, Lớp học, màn kết quả.
- Chưa thử: chọn giữa nhiều mạng (máy này chỉ có một), Excel và phiếu giấy sau khi đổi giao diện trong app thật, iPhone thật, Windows.

2026-12-22 — v0.2 đợt 4 "Giao diện giáo viên" (V4-401..V4-410): REVIEW
- Đi thử trong app Mac thật (Mac Intel, macOS 15.8.3), thư mục riêng, lớp giả 45 em tên dài, 43 máy học sinh giả lập bằng HTTP. Hai buổi thi trọn vẹn, cửa sổ 1280×820 và 900×600:
  - Mở app lần đầu, nhập đề `.docx` và Excel, chọn đáp án, duyệt câu, nhập danh sách lớp CSV, tạo buổi thi: đạt.
  - Phòng chờ, chiếu QR, cho cả lớp vào, bắt đầu khi còn 2 em chưa vào: đạt.
  - Đang thi: bốn con số và "Cần chú ý" đúng với 6 máy mất mạng, 10 máy đã nộp; cộng 5 phút cho 33 em chưa nộp; ngăn chi tiết một em; mã vào phòng; tạm dừng, tiếp tục; bấm sang mục Lớp rồi quay lại không bị kéo về: đạt. Ở 900×600 không cuộn ngang, "Cần chú ý" ở ngay dưới đồng hồ.
  - `kill -9` máy chủ khi đang xem: trang giữ số liệu cũ kèm dòng báo, máy chủ tự chạy lại, hỏi bù giờ. Đối chiếu 43 máy với CSDL: không thiếu đáp án nào.
  - Đóng phòng, đáp án đến muộn chặn nút duyệt cho tới khi xử lý, chấm, duyệt, công bố (điện thoại chỉ xem được sau khi công bố), tải Excel về thư mục Tải về, Cài đặt: đạt.
- Lỗi tìm thấy lúc đi thử, đã sửa và xem lại trên bản dựng mới: màn chiếu QR hở mép dưới lộ tên học sinh; cột mục cuộn mất; ô chọn bị dẹt; chữ "Dry-run"; bảng điểm Excel ghi giờ quốc tế và "PUBLISHED"; mạng trên Mac tên "LAN Interface".
- Chưa thử trong app: đổi ngưỡng của một buổi đang thi, sửa đáp án rồi chấm lại, phiếu giấy, nhập đề PDF, khóa tạm và gỡ tên (đều có test tự động); iPhone thật; Windows.
- Kiểm tra tự động (mọi mục của `tools/verify.sh`, chạy song song): 209 pytest, 227 vitest, ruff, mypy, eslint, tsc, build, cargo clippy, cargo test 7/7 đều đạt.
- Soát độc lập cả nhánh: 0 lỗi nghiêm trọng, 5 lỗi quan trọng, 9 lỗi nhỏ. Đã sửa 5 lỗi quan trọng và 2 lỗi nhỏ được nâng mức, mỗi lỗi mã có test hỏng trước:
  - chấm lại buổi cũ không còn lấy đáp án vừa sửa ở buổi khác dùng chung đề;
  - bấm đúp không duyệt lây câu kế tiếp hay cho vào em kế tiếp (đã thử lại trong app);
  - tệp không có câu nào thì báo rõ; tạo phòng mới khi lớp đang có phòng chờ thì hỏi trước (đã thử lại trong app);
  - lỗi và kết quả thao tác hiện ngay trong ngăn chi tiết của em; hết chữ trạng thái tiếng Anh trong lời báo; sửa hướng dẫn chỉ sai chỗ bấm.
- Các lỗi nhỏ hoãn lại nằm trong knownIssues.

2026-12-22 — v0.2 đợt 2 "App Mac" (V2-201..V2-208): REVIEW; V2-209 (iPhone thật): BLOCKED
- Thử trên app thật (Mac Intel, Core i3-12100F, macOS 15.8.3) với lớp giả 2 em, app chép sang thư mục riêng:
  - Mở app vào thẳng trang giáo viên, không PIN, không Terminal. Mở lần hai vẫn một app và một máy chủ.
  - Cổng quản trị: không có khóa thì 401, Host lạ thì 400, từ địa chỉ LAN không nối được. Nhật ký không chứa khóa.
  - `kill -9` máy chủ ba lần: tự chạy lại sau 1,6–2,7 giây, giữ cổng 8000. Lần thứ tư không chạy lại, app còn mở (chưa chụp được hộp báo). `kill -9` app: máy chủ thoát sau 0,6 giây.
  - Đang thi: máy không tự ngủ (`caffeinate`); Cmd+Q/Thoát, nút đỏ và Close Window đều hỏi, hộp gắn vào cửa sổ; "Ở lại" giữ app, "Đóng ExamGuard" thoát sạch.
  - Tiến trình web chết giữa chừng: trang tự nạp lại.
  - Chép app cùng `ExamGuardData` sang thư mục khác có dấu cách trong tên: buổi thi dở còn nguyên.
  - Nhập danh sách lớp `.xlsx` bằng hộp chọn tệp, tải ảnh phiếu tô lên và xem trước, tải phiếu tô PDF về thư mục Tải về: chạy.
- Soát độc lập cả nhánh: 0 lỗi nghiêm trọng, 2 lỗi quan trọng, 9 lỗi nhỏ; đã sửa mọi lỗi đúng, còn một mục hoãn (xem knownIssues). Lúc thử tay tìm thêm một lỗi: bấm nút đỏ qua đường trợ năng thì hộp hỏi tự trả lời "Đóng ExamGuard"; đã sửa và thử lại.
- Chưa thử: iPhone thật, máy Mac khác, máy sạch chưa có ngoại lệ tường lửa, macOS 10.15–11.2, tải Excel bảng điểm và nhập đề `.docx` trong cửa sổ app, Windows.
- Kiểm tra tự động (mọi mục của `tools/verify.sh`, chạy song song): 173 pytest, 102 vitest, ruff, mypy, eslint, tsc, build, cargo clippy, cargo test 7/7 đều đạt.

2026-12-21 — v0.2 đợt 3 "Vào phòng bằng tên" (V3-301..V3-306): REVIEW
- Kiểm tra tự động: `tools/verify.sh` đạt (154 pytest, 93 vitest, ruff, mypy, eslint, tsc, build, cargo clippy, cargo test 7/7).
- Đo tải 45 máy vào bằng tên (Core i3-12100F, macOS): theo nhịp lớp (nghỉ 2 giây) vào phòng p95 188 ms, lưu p95 19 ms, 0/45 xác nhận mất; gửi liên tục 3 lượt vào phòng p95 246 ms, lưu p95 490 ms, 0/135 xác nhận mất. RAM máy chủ đỉnh 130 MB.
- Đi thử bằng trình duyệt trong app (khung điện thoại) với máy chủ thật và lớp giả 4 em: danh sách tên (hai em trùng tên hiện mã), tìm "duc" ra "Đỗ Minh Đức", xác nhận, chờ duyệt; máy thứ hai giả bằng curl chọn cùng tên nhận 409 đúng lời nhắn; một máy chọn hai tên bị đánh dấu; trang giáo viên hiện QR, địa chỉ ngắn, mã phòng, mục "Cần xem (2)"; "Cho cả lớp vào" báo "Đã cho 1 em vào. 2 em trong mục Cần xem cần duyệt riêng."; mở tab mới hiện "Tiếp tục làm bài"; "Em chọn nhầm tên" trả tên; giáo viên duyệt thì điện thoại tự chuyển; trả tên sau khi duyệt nhận 409. API danh sách tên không có `join_flags`.
- Chưa thử: iPhone thật và máy thứ hai thật (bước 1), chế độ riêng tư của Safari, rút nguồn laptop (bước 4), Windows.

2026-12-21 — v0.2 đợt 1 "Không mất bài" (V2-101..V2-113): REVIEW
- Kiểm tra tự động: `tools/verify.sh` đạt (111 pytest, 73 vitest, ruff, mypy, eslint, tsc, build).
- Đo tải 45 máy (Core i3-12100F, SSD SATA, macOS 15.8.3), đối chiếu từng xác nhận với CSDL: 0 mất trong 7.020 lần lưu. p95 theo nhịp lớp học 23–34 ms; gửi liên tục không nghỉ 617, 1.020, 909 ms.
- Đi thử trên trình duyệt với hai học sinh giả: lưu, tắt ngang máy chủ, mở lại, bù giờ, hết giờ, đóng phòng khi một máy mất mạng, xét đáp án muộn, duyệt, ẩn, khôi phục.
- Một người soát độc lập đã xem cả nhánh: 0 lỗi nghiêm trọng, 7 lỗi quan trọng. Đã sửa 6 và một lỗi nâng cấp dở dang, mỗi lỗi có test hỏng trước. Lỗi còn lại (không cộng giờ được sau khi điện thoại tự nộp) chờ người dùng chốt, xem knownIssues.
- Sau khi sửa, mô phỏng 45 máy có WebSocket, đồng bộ và màn hình giáo viên với giới hạn 256 tệp: 0 lỗi, 0 đáp án mất trong 402 lần lưu, p95 87 ms.
- Chưa thử: iPhone thật, rút nguồn thật, Windows.

## Snapshot 2026-11-08

| Phase | State | Note |
| --- | --- | --- |
| P0 Foundation | PASS (EG-008 REVIEW) | Code + tests + offline build pass; hardware 2-phone AP pending pilot |
| P1 Roster | PASS | EG-101..EG-107 DONE, 11/11 pytest + 4/4 vitest pass |
| P2 Converter | PASS | EG-201..EG-209 DONE, 16/16 pytest + 4/4 vitest pass |
| P3 Exam Engine | PASS | EG-301..EG-310 DONE, 20/20 pytest + 6/6 vitest pass |
| P4 Monitoring | PASS (EG-407 REVIEW) | EG-401..406, 408 DONE; 22/22 pytest + 8/8 vitest pass; physical 3-phone matrix pending pilot |
| P5 Scores/Receipts | PASS | EG-501..EG-510 DONE, 26/26 pytest + 10/10 vitest pass |
| P6 Paper/OMR | PASS | EG-601..EG-609 DONE, 29/29 pytest + 11/11 vitest pass; benchmark measured |
| P7 Release/Pilot | PASS (EG-701, EG-711 REVIEW) | EG-702..EG-710, EG-712 DONE; 33/33 pytest + 11/11 vitest pass; Portable build & load test measured |

2026-12-26 — Đợt 6, đọc bản quét (V6-605, V6-606, REVIEW)
- PDF là ảnh quét được đọc bằng Tesseract tiếng Việt chạy trong app, không cần mạng. Công thức và chỗ không rõ giữ thành ảnh. Mọi câu có cảnh báo; màn duyệt hiện phần trang gốc, cho sửa và thêm phương án.
- Sửa lỗi của V6-604: lời giải cuối đề có thể thành câu hỏi khi luật cũ được chọn thay model.
- Nhập đề không còn chạy trên vòng lặp chính của máy chủ.
- Kiểm tra: 349 pytest, 259 vitest, ruff, mypy, eslint, tsc, build, clippy, cargo test đều qua. Đóng gói thử trên Mac chạy được. Số đo ở `docs/superpowers/plans/2026-12-26-ai-doc-de.md`.
- Chưa làm: thử với bản quét thật, bản Windows.

2026-12-26 — Đợt 6, AI đọc đề (V6-601..604, REVIEW)
- Model gán nhãn từng mẩu chữ (numpy, 473 KB), đọc đánh số tự động của Word, bảng đáp án nhiều kiểu, thứ tự chữ PDF hai cột, bỏ lời giải và đầu/chân trang khỏi câu hỏi, cảnh báo khi không chắc. Không thêm thư viện.
- Số đo: `docs/superpowers/plans/2026-12-26-ai-doc-de.md`. Kiểm tra: 337 pytest, 256 vitest, ruff, mypy, eslint, tsc, build, clippy, 7 cargo test đều qua.
- Chưa làm: đóng gói lại app để phát hành, thử với đề thật.

2026-11-08 — Security Fix: Chặn điện thoại/LAN vào Admin & Bảo vệ mã PIN Giáo viên
- Triển khai bảo mật mã PIN Giáo viên: default PIN 123456, hash HMAC-SHA256, POST /api/v1/auth/teacher/login và change-pin, rate limiting chống brute-force.
- Chặn tuyệt đối điện thoại trên mạng LAN vào Admin: Backend serve_spa tự động chuyển hướng HTTP 307 mọi request từ LAN vào / hoặc các route giáo viên sang /join (màn hình thi của học sinh).
- Frontend TeacherLoginPage bảo vệ toàn bộ Bàn làm việc Giáo viên, thêm form đổi mã PIN và nút đăng xuất.
- Verification: 35/35 pytest (+ test_teacher_pin_authentication_and_lan_boundary), 11/11 vitest, ruff, mypy, eslint, tsc, vite build PASS. Đóng gói lại ExamGuard.exe và release ZIP v0.1.1.

2026-11-08 — Hotfix & UX Hardening (Room management & Favicon)
- Fix phòng chờ kẹt trạng thái: loại bỏ danh sách "Phòng thi gần đây", ưu tiên chọn phòng thi đang hoạt động (WAITING/RUNNING), thêm nút "Hủy phòng chờ" và "Xóa phòng thi" (cascade sạch CSDL, endpoint DELETE /api/v1/exams/{exam_id}).
- Lưu trữ và tự động nạp lại mã tham gia học sinh: migration 0008, GET /api/v1/rooms/{exam_id}/invites, UI tự động hiển thị bảng mã cấp cho học sinh ngay khi mở phòng chờ.
- Cấu hình favicon định tuyến tường minh và cache-busting (?v=2).
- Verification: 34/34 pytest, 11/11 vitest, ruff, mypy, eslint, tsc, vite build PASS. Đóng gói lại thành công file portable EXE và release ZIP.

2026-11-08 — P7 (`EG-701`..`EG-712`)
Implemented: PyInstaller onedir spec & `build_portable.ps1`, launcher dynamic bundle paths + UTF-8 console stream, atomic staging backup with `HTTP 507` on disk full, `load_test.py` 45-client concurrent benchmark tool, `test_p7_resilience_and_recovery.py` (zero-CDN audit, crash WAL recovery, cross-PC full restore, permission/ENOSPC safety), runbooks (`LAN_AP_GUIDE.md`, `TEACHER_QUICKSTART.md`, `STUDENT_QUICKSTART.md`), `RELEASE_CHECKLIST.md` (59 Python libs audit, 0 AGPL), and `CHANGELOG.md`.
Verification: `tools/verify.ps1` (33/33 pytest, 11/11 vitest, ruff, mypy 41 files + desktop/tools, eslint, tsc, vite build PASS) + live cold-boot smoke test on Windows 11 (0 WAN sockets) + 45-client load benchmark (3 replicates, p95 save 727.9ms, 0 lost ACK, 45/45 submitted).
Evidence paths: `docs/phase-reports/PHASE_P7_REPORT.md`, `dist/release/ExamGuard-v0.1.0-beta.1-win64-portable.zip`, `docs/RELEASE_CHECKLIST.md`.
Status: All core engineering phases P0–P7 COMPLETE. Ready for field trials.
