# Architecture Decision Records (ADR)

Mọi ADR mới theo mẫu: `ID — Status — Context — Decision — Alternatives — Consequences — Migration/Test impacts — Approved by`. Không thay đổi ADR đã accepted mà không bổ sung superseding ADR.

## ADR-001 — Single Classroom Mode — Accepted (08/11/2026)

- Context: giáo viên chủ yếu tổ chức 15/45/60 phút cho một lớp; School Mode nhiều phòng đòi hạ tầng/điều phối cao, người dùng xác định khó khả thi local.
- Decision: một host/laptop, một active exam, LAN local; không build multi-host School Mode v1.
- Consequence: đơn giản hóa, giới hạn dùng trong kỳ thi tập trung; hỗ trợ xuất PDF/OMR thay vì điều phối multi-room.

## ADR-002 — Windows Portable + Browser Client — Accepted

- Decision: ứng dụng quản lý Windows Portable và student responsive browser không cần cài app; backend embedded FastAPI; media/static local.
- Tradeoff: browser không khóa hệ điều hành, không đọc MAC, không tự tải file về máy tùy ý.

## ADR-003 — Offline mandatory during exam — Accepted

- Decision: network WAN không cần; local AP/router không WAN là phương án đề nghị; Mobile Hotspot Windows chỉ option sau compatibility check.
- Tradeoff: không cloud push, remote auth, serverless DB, CDN; cần hướng dẫn LAN/firewall.

## ADR-004 — No-account roster-based identity — Superseded by ADR-018

- Decision: roster ID, per-exam one-time invite, teacher approval, attempt token và optional browser binding key.
- Tradeoff: không thể xác minh danh tính thật tuyệt đối bằng phần mềm; cần giám sát tại lớp; browser reset có thể thay binding.

## ADR-005 — Monitoring non-punitive — Accepted

- Decision: heartbeat/visibility best-effort, grace threshold, teacher review. Loss of connectivity is not proof of cheating.
- Tradeoff: người cố tình chuyển mạng có thể phát hiện nhưng không thể ngăn tài liệu offline/4G/thiết bị khác tuyệt đối.

## ADR-006 — Source-preserving Converter — Accepted

- Decision: intermediate rich blocks, source+hash retained, math/diagram fallback image, teacher approval mandatory; deterministic parser before optional AI.
- Tradeoff: một số đề có thể phải sửa tay, không cam kết 100% auto parse.

## ADR-007 — Server-authoritative data — Accepted

- Decision: deadline, score, state, submit, publication phía server; save ACK after transaction commit and idempotency.
- Tradeoff: SQLite writes cần thiết kế cẩn thận; browser UI phải hiển thị pending khi offline.

## ADR-008 — Immutable evidence and late publication — Accepted

- Decision: source answers retained, versioned scoring, audit chain, receipt after entire exam CLOSED + REVIEWED + teacher PUBLISHED.
- Tradeoff: receipt không tự xuất ngay khi một học sinh nộp; sửa điểm sau publish tạo bản mới.

## ADR-009 — Paper alternative — Accepted

- Decision: xuất in giấy, OMR tiếp sau release online core. Không ép học sinh phải có smartphone để có điểm.
- Tradeoff: scope v1 phân kỳ; không xây School Mode.

## ADR-010 — Technology stack — Proposed, confirm at P0

- Choice: FastAPI/Pydantic/SQLAlchemy/SQLite, React/TS/Vite, onedir PyInstaller, pywebview hoặc browser-based teacher UI.
- Before accept: prototype app startup, package size, Windows compatibility, dependency licensing. Keep alternatives in P0 report.

## ADR-011 — AI Converter deployment — Superseded by ADR-022

- Default safe: **không cần model AI lớn ở runtime; parser deterministic + media fallback offline**. Optional local AI module P2; external AI opt-in future outside exam process.
- Must get confirmation before uploading question files to third parties or introducing paid remote dependency.

## ADR-012 — Local transport security — Pending technical validation

- Baseline prototype: isolated trusted Wi-Fi + HTTP LAN, short-lived tokens and scope; explicitly document sniffing risk.
- Explore practical local HTTPS provisioning/certificate onboarding before official release; no self-signed warning bypass presented as secure.

## ADR-013 — Ghi chắc xuống đĩa, không chờ trên vòng lặp chính — Accepted

- Date / owner: 2026-12-21, nhóm phát triển; nằm trong plan đợt 1 người dùng đã duyệt.
- Context: `synchronous=NORMAL` cho phép mất các lần ghi cuối khi mất điện dù học sinh đã thấy "Đã lưu". Heartbeat của 45 máy ghi đĩa liên tục và tranh chỗ với đáp án. Đo tải còn cho thấy 45 máy tải đề cùng lúc làm máy chủ đứng đến 30 giây: kho kết nối CSDL hết, trong khi có lệnh chờ kết nối ngay trên vòng lặp chính.
- Decision: `synchronous=FULL`, thêm `fullfsync` trên macOS. Heartbeat giữ trong bộ nhớ, ghi gộp khoảng 10 giây một lần; thay đổi trạng thái vẫn ghi ngay. Kho kết nối không giới hạn. Việc ghi CSDL và chờ khóa chạy ở luồng phụ. Bảng giám sát được dựng lại một lần cho cả đợt, sau khi đã trả lời học sinh.
- Alternatives considered: giữ `NORMAL` (nhanh hơn nhưng có thể mất đáp án đã xác nhận); gộp nhiều đáp án vào một lần ghi đĩa (nhanh hơn khi quá tải, phức tạp hơn, chưa cần ở nhịp lớp học).
- Mỗi thư mục dữ liệu chỉ có một máy chủ, vì khóa ghi nằm trong tiến trình. Mở ứng dụng lần hai chỉ mở lại địa chỉ đang chạy. Ứng dụng tự nâng giới hạn tệp mở lên 4096, vì mức 256 mặc định của macOS không đủ khi cả lớp mở trang cùng lúc.
- Consequences: mỗi lần lưu chờ đĩa thật, nên ổ đĩa chậm làm lưu chậm chứ không làm mất. Nếu máy chủ bị tắt ngang, thời điểm "còn kết nối" cuối có thể cũ khoảng 10 giây.
- Migration and test plan: `test_v02_durability.py`, `test_v02_state_lock.py`, `tools/load_test.py` (đối chiếu từng xác nhận với CSDL).
- Approval/evidence: số đo ở README mục 5. Chưa thử rút nguồn thật.

## ADR-014 — Không tự khóa bài khi mất kết nối — Accepted

- Date / owner: 2026-12-20, người dùng chốt.
- Decision: buổi thi mới có `lock_after_s = 0`. Giáo viên vẫn thấy ai mất kết nối và bao lâu, vẫn khóa tay được, vẫn bật lại được ngưỡng tự khóa.
- Alternatives considered: giữ tự khóa sau 30 giây; điện thoại tắt màn hình đã đủ để bị khóa oan.
- Consequences: giáo viên cần nhìn mục "Cần chú ý". Buổi thi cũ giữ nguyên ngưỡng đã lưu.
- Security/privacy/fairness impact: giảm khóa oan; mất kết nối vẫn chỉ là tín hiệu kỹ thuật.

## ADR-015 — Đáp án đến muộn do giáo viên quyết định — Accepted

- Date / owner: 2026-12-20, người dùng chốt.
- Context: đáp án chọn trong giờ nhưng chỉ tới máy chủ sau khi hết giờ hoặc đóng phòng từng bị từ chối và mất.
- Decision: lưu riêng trong `late_answers`, không chạm vào bài nộp gốc. Giáo viên nhận hoặc không nhận theo từng học sinh, đúng những đáp án đang hiện trên màn hình (có đáp án mới đến thì phải xem lại), kèm lý do, trước khi duyệt kết quả. Nhận thì chấm lại riêng em đó bằng phiên bản điểm mới. Sau khi duyệt, máy chủ không nhận thêm.
- Alternatives considered: tự nhận trong một khoảng ân hạn; không an toàn vì giờ trên điện thoại chỉnh được.
- Consequences: chưa xét hết thì chưa duyệt được kết quả.
- Security/privacy/fairness impact: học sinh chỉ biết có mấy câu đến muộn, không biết quyết định trước khi công bố.

## ADR-016 — Gián đoạn thì tự tạm dừng và hỏi bù giờ — Accepted

- Date / owner: 2026-12-20, người dùng duyệt trong plan đợt 1.
- Decision: mở lại ứng dụng giữa giờ thi, hoặc máy chủ im lặng quá 30 giây (laptop ngủ), thì buổi thi tạm dừng từ lúc gián đoạn. Giáo viên chọn bù hay không bù giờ cho cả lớp; lựa chọn được ghi audit.
- Alternatives considered: tự bù giờ không hỏi; đồng hồ chạy tiếp.
- Consequences: lớp phải chờ giáo viên trả lời. Từ lúc laptop thức dậy đến khi tạm dừng (tối đa khoảng 2 giây), máy chủ chưa nhận đáp án hay bài tự nộp; điện thoại giữ lại và gửi sau.
- Để điện thoại nối lại được, trên macOS/Linux ứng dụng mở lại đúng cổng cũ dù còn kết nối thừa.

## ADR-017 — App Tauri, hai cổng, khóa phiên thay PIN — Accepted

- Date / owner: 2026-12-20, người dùng quyết khi duyệt spec remaster; plan đợt 2 duyệt 2026-12-21.
- Context: giáo viên phải mở cửa sổ dòng lệnh và trình duyệt, nhập PIN mặc định; trang quản trị và trang học sinh dùng chung một cổng mở ra Wi-Fi lớp.
- Decision:
  - Trang giáo viên chạy trong cửa sổ app Tauri 2. App khởi động, theo dõi và dừng máy chủ Python; máy chủ chết thì chạy lại, tối đa 3 lần trong 5 phút.
  - Hai cổng: cổng quản trị chỉ nghe `127.0.0.1`; cổng học sinh nghe trên Wi-Fi và chỉ có các đường dẫn trong danh sách cho phép `STUDENT_ROUTES`.
  - Bỏ PIN. Mỗi lần mở, app sinh khóa phiên 32 byte và đưa cho máy chủ qua stdin; trang giáo viên đổi khóa lấy token. Khóa không nằm trong tham số dòng lệnh, tệp hay nhật ký. Mở lại app thì khóa và token cũ hết hiệu lực.
  - `ExamGuardData` nằm cạnh `ExamGuard.app`, nên chép cả thư mục là chuyển được sang máy khác.
- Alternatives considered: giữ PIN; PyWebView; Electron; viết lại máy chủ bằng Rust.
- Consequences (đổi lại): ai ngồi vào laptop đang mở app đều dùng được trang giáo viên, nên giáo viên phải khóa màn hình khi rời máy. Trang giáo viên không mở được từ máy khác. `alert`, `confirm`, `prompt` không hiện trong cửa sổ app; mọi hộp hỏi dùng `components/ConfirmDialog` và lint chặn ba hàm này. Bản Mac chưa ký và chưa công chứng. Bản Windows chưa dựng.
- Test: `backend/tests/test_v02_app_key.py`, `test_v02_two_ports.py`, `test_v02_app_process.py`; `cargo test` trong `desktop/tauri`.

## ADR-018 — Học sinh chọn tên để vào phòng — Accepted

- Date / owner: 2026-12-20, người dùng quyết khi duyệt spec remaster; plan đợt 3 duyệt 2026-12-21. Thay ADR-004. ADR-017 là của đợt 2 (app Mac).
- Context: phát cho mỗi học sinh một mã tham gia riêng rất bất tiện; giáo viên phải in hoặc đọc từng mã, học sinh gõ sai.
- Decision: bỏ mã mời cá nhân. Học sinh quét QR của phòng (chứa địa chỉ và mã phòng), chạm tên mình trong danh sách lớp, xác nhận, rồi chờ giáo viên cho vào. Một tên chỉ có một máy giữ. Trường hợp bất thường (máy khác chọn cùng tên, một máy chọn hai tên, vào khi đang thi) được đánh dấu và đưa vào mục "Cần xem"; "Cho cả lớp vào" bỏ qua các em này.
- Alternatives considered: giữ mã mời cá nhân; mã chung cho cả lớp; tài khoản học sinh.
- Consequences (đổi lại): ai có mã phòng và ở trong Wi-Fi lớp đều xem được họ tên học sinh của phòng đang mở. Danh sách chỉ có họ tên, mã học sinh khi trùng họ tên, và cờ "đã vào"; phòng đóng thì trả 404; dò mã phòng bị giới hạn theo IP.
- Bảo vệ còn lại: giáo viên có mặt trong lớp và duyệt từng em; một tên một máy; mục "Cần xem"; học sinh tự trả tên được khi còn chờ, sau khi được duyệt thì chỉ giáo viên gỡ (kèm lý do, có audit). Sau khi giáo viên gỡ tên của em đã được cho vào, máy tiếp theo chạm tên đó mang dấu `REBOUND` ("Máy mới nhận lại tên này"): bài giữ nguyên trạng thái và đồng hồ vẫn chạy, nhưng máy đó không lấy được đề, không lưu được đáp án, không mở được WebSocket cho tới khi giáo viên bấm "Cho vào" (audit `APPROVE_REBOUND_DEVICE`). Đổi lại, em đổi máy thật phải chờ giáo viên một lần nữa. Lý do: nếu không có bước này, sau khi gỡ tên thì ai có mã phòng cũng có thể chạm tên trước và đọc, sửa bài của em (lỗi #1 lúc soát cuối đợt 3). App không khẳng định đã xác minh danh tính và không lời nhắn nào ngụ ý gian lận.
- Migration: `0010_join_by_name` thêm cột `attempts.join_flags`, xóa trắng `student_invites.invite_code` (bản mã đọc được) sau khi `upgrade_to_head` đã sao lưu; `code_hash` và các dòng cũ giữ nguyên. Có `downgrade` bỏ cột.
- Test: `backend/tests/test_v03_join_by_name.py`, `frontend/src/pages/student/StudentJoin.test.tsx`, các test phòng chờ trong `TeacherAlerts.test.tsx`.

## ADR-019 — Đề là danh sách câu có thứ tự; bốn mục cho giáo viên — Accepted

- Date / owner: 2026-12-22, người dùng duyệt plan đợt 4 (`docs/superpowers/plans/2026-12-22-dot-4-giao-dien-giao-vien.md`).
- Context: giáo viên phải đi qua bảy mục, một trang phòng thi 1.350 dòng và ô nhập "tên ngân hàng" cho từng câu. Muốn mở lại một đề cũ thì phải tích lại từng câu.
- Decision:
  - Thêm **Đề** (`question_sets`, `question_set_items`): một danh sách câu đã duyệt, có thứ tự. Nhập một tệp tạo một Đề mang tên tệp. Câu chưa duyệt không nằm trong Đề. Sửa Đề gồm đổi tên, đổi thứ tự, bỏ câu, thêm câu từ đề khác, ẩn; không xóa câu khỏi cơ sở dữ liệu.
  - Buổi thi giữ bản chụp riêng trong `exam_questions` như trước. Sửa hay ẩn Đề không đổi buổi thi đã tạo.
  - Bốn mục: Buổi thi, Lớp, Đề, Cài đặt. Một địa chỉ `/exams/:examId` cho cả đời một buổi thi; màn hình đi theo trạng thái (phòng chờ, đang thi, kết quả). Địa chỉ cũ được chuyển hướng.
  - "Duyệt các câu đã rõ" bỏ qua câu mà bộ đọc tệp có cảnh báo; giáo viên so với tệp gốc rồi duyệt từng câu.
- Alternatives considered: giữ `bank_name` làm nhãn (không có thứ tự, trùng tên thì lẫn câu); bản chụp Đề có phiên bản (thừa, vì buổi thi đã có bản chụp).
- Consequences (đổi lại): bỏ một câu khỏi Đề thì câu đó không còn hiện ở đâu, trừ khi còn trong đề khác; muốn dùng lại phải nhập lại tệp. Tệp PDF nhiều cảnh báo phải duyệt từng câu. `bank_name` còn trong cơ sở dữ liệu nhưng giao diện không dùng.
- Security/privacy/fairness impact: không đường dẫn mới nào có trên cổng học sinh. Trang Đề có đáp án đúng, chỉ mở được trên máy giáo viên.
- Migration: `0011_question_sets` thêm hai bảng, gom câu cũ theo `bank_name` thành Đề theo thứ tự duyệt; có `downgrade`, có sao lưu trước khi nâng cấp.
- Test: `backend/tests/test_v04_question_sets.py`, `test_v04_teacher_wording.py`, `frontend/src/pages/teacher/exams/*.test.tsx`, `sets/sets.test.tsx`, `settings/settings.test.tsx`, `src/lib/wording.test.ts`.

## ADR-020 — Năm mục và trang Tổng quan theo kiểu bản cũ — Accepted

- Date / owner: 2026-12-22, người dùng duyệt mẫu `docs/superpowers/mockups/dot-4-kieu-cu-bot-thua.html`.
- Context: giao diện của ADR-019 bỏ bớt quá tay. Người dùng thấy bản cũ (v0.1.1) đẹp hơn, chỉ hơi thừa.
- Decision: thay phần "bốn mục" của ADR-019 bằng năm mục: Tổng quan, Lớp học, Ngân hàng đề, Lịch sử & Kết quả, Cài đặt. Trang Tổng quan có buổi đang mở, quy trình 3 bước, địa chỉ và mã QR cho học sinh. Trang Lịch sử & Kết quả liệt kê buổi đã xong. Lấy lại thẻ, bảng, nhãn trạng thái có màu và biểu tượng của bản cũ; nút, thẻ, bảng dùng chung lớp trong `frontend/src/index.css`.
- Giữ nguyên từ ADR-019: Đề là danh sách câu có thứ tự, một địa chỉ `/exams/:examId` cho cả đời một buổi thi, chữ hiển thị không có từ kỹ thuật.
- Alternatives considered: khôi phục nguyên giao diện v0.1.1 (mất các sửa về an toàn và lời văn, lặp thông tin ở nhiều trang).
- Consequences: chỉ đổi giao diện giáo viên, không đổi máy chủ, API hay cơ sở dữ liệu.
- Security/privacy/fairness impact: không có. Không thêm đường dẫn cho học sinh, không tải gì từ Internet.
- Test: `HomePage.test.tsx`, `HistoryPage.test.tsx`, `ClassesPage.test.tsx`, `App.test.tsx` và các test màn hình buổi thi.

## ADR-021 — Mọi công thức quy về LaTeX, không chắc thì cảnh báo — Accepted

- Date / owner: 2026-12-26, người dùng duyệt thiết kế `docs/superpowers/specs/2026-12-26-cong-thuc-ai-wifi-design.md`.
- Context: bộ đọc Word làm sai công thức mà không báo: tích phân thành tổng, hệ phương trình dính một dòng, mất chỉ số trên/dưới (H₂SO₄ thành H2SO4), phần sau dấu `%` biến mất.
- Decision: công thức Word và cụm chữ có chỉ số trên/dưới đều thành khối `math` chứa LaTeX, vẽ bằng KaTeX đi kèm app. Cấu trúc chưa biết luôn có cảnh báo. Biểu đồ Word được vẽ lại thành ảnh từ số liệu và luôn có cảnh báo. LaTeX gõ trong `$...$` cũng thành công thức.
- Alternatives considered: vẽ công thức thành ảnh (mờ khi phóng to, máy đọc màn hình không đọc được); tự nhận "H2SO4" gõ thường (dễ đổi nghĩa, ví dụ BC2 là BC²).
- Consequences: nhiều câu có cảnh báo hơn nên giáo viên phải xem từng câu đó. Câu đã duyệt trước đây không tự đổi; muốn sửa phải nhập lại tệp. MathType kiểu cũ vẫn chưa đọc được.
- Migration: không đổi cơ sở dữ liệu.
- Test: `backend/tests/test_v05_formulas.py`, `frontend/src/components/RichContentBlocks.test.tsx`.

## ADR-022 — Model nhỏ tự huấn luyện để đọc bố cục đề — Accepted

- Date / owner: 2026-12-26, người dùng duyệt thiết kế và yêu cầu làm phần AI. Thay ADR-011.
- Context: luật cũ chỉ hiểu vài kiểu trình bày. Bảng đáp án có tiêu đề "BẢNG ĐÁP ÁN" không được đọc, chân trang PDF dính vào câu, lời giải lọt vào câu hỏi, đánh số tự động của Word bị mất.
- Decision: model gán nhãn từng mẩu chữ (mạng một lớp ẩn + CRF), huấn luyện bằng đề giả, chạy bằng numpy đã có trong app. Không thêm thư viện, không cần card đồ họa, không gọi mạng. Mã thường ghép câu, đọc bảng đáp án và kiểm tra cấu trúc. Model không chọn đáp án.
- Alternatives considered: thêm luật mãi (các luật giẫm lên nhau); model ngôn ngữ lớn chạy trên máy (nhiều GB, chậm trên máy yếu); API trên mạng (trái LAN offline).
- Consequences: có thêm công cụ huấn luyện trong `tools/layout_model/`. Độ đúng đo trên đề giả, có thể cao hơn thực tế; câu xác suất thấp hoặc cấu trúc lạ phải có cảnh báo.
- Fallback: model thiếu, hỏng, hoặc cho ít câu trọn vẹn hơn thì dùng luật cũ.
- Migration: không đổi cơ sở dữ liệu.

## ADR-023 — Đọc bản quét bằng Tesseract nhúng trong app — Accepted

- Date / owner: 2026-12-26, người dùng cho phép tải và nhúng.
- Context: nhiều đề chỉ còn bản quét. Trước đây app báo không đọc được.
- Decision: nhúng `tesserocr` (MIT, kèm Tesseract 5.5 Apache-2.0) và dữ liệu tiếng Việt `tessdata_fast` (Apache-2.0). Chỉ chạy khi trang PDF là ảnh, mỗi lần một tệp, một nhân CPU, không gọi mạng. Đọc xong mới ghi cơ sở dữ liệu.
- Không đoán: chữ hoặc công thức không chắc thì giữ ảnh cắt từ trang; ô đáp án không rõ thì để trống. Mọi câu từ bản quét đều bị nhắc so lại và không vào nhóm "đã rõ".
- Alternatives considered: tự huấn luyện model đọc chữ (thiếu dữ liệu chữ quét thật); model lớn hơn của Tesseract (chậm hơn nhiều); giữ nguyên trang thành ảnh (giáo viên phải gõ lại hết).
- Consequences: app nặng thêm 9,7 MB trên Mac. RAM tăng khoảng 110 MB trong lúc đọc. Bản nhúng cho Mac cần macOS 15; máy cũ hơn giữ hành vi trước đây.
- Security/privacy/fairness impact: tệp đề không rời máy. Ảnh trang gốc, có thể chứa đáp án, chỉ được nhắc tới trong dữ liệu dành cho giáo viên; địa chỉ ảnh là mã SHA-256 nên không đoán được, nhưng đường dẫn ảnh không đòi đăng nhập như mọi ảnh khác của app.
- Migration and test plan: không đổi cơ sở dữ liệu. `test_v06_scanned_exams.py`, `tools/layout_model/scan.py`.
- Approval/evidence: số đo trong `docs/superpowers/plans/2026-12-26-ai-doc-de.md`.

## ADR-024 — Laptop Windows tự phát Wi-Fi bằng Wi-Fi Direct — Proposed

- Date / owner: 2026-12-26, người dùng duyệt plan và bảo làm trước, thử Windows sau.
- Context: giáo viên cần một mạng cho lớp nhỏ khi không có Internet và không mang bộ phát riêng. ARCHITECTURE mục 10 cấm mẹo cần quyền quản trị và cấm sửa cấu hình mạng của giáo viên.
- Decision: máy chủ Python gọi Wi-Fi Direct có sẵn trong Windows 10/11, chế độ cho máy thường, qua PyWinRT (MIT, tổng khoảng 0,36 MB, chỉ cài trên Windows). Chỉ phát khi giáo viên bấm. Trên Mac app chỉ hướng dẫn bật tay.
- Tên và mật khẩu Wi-Fi do app sinh ngẫu nhiên. Trong cùng một buổi thi thì giữ nguyên để điện thoại tự nối lại; sang buổi khác thì đổi mới để máy của lớp trước không chiếm chỗ.
- Alternatives considered: Điểm truy cập di động của Windows (hàm tạo đòi một mạng đang nối để chia sẻ; giữ làm dự phòng); `netsh wlan hostednetwork` (cần quyền quản trị, Microsoft đã ngừng); driver riêng (trái mục 10).
- Consequences: laptop thường chỉ nhận khoảng 8 máy, chưa đo; app báo trước và khuyên dùng bộ phát riêng cho lớp đông. Khi có buổi thi, app giữ cả màn hình laptop Windows sáng, vì chạy pin mà màn hình tắt thì Windows vẫn có thể cho máy ngủ. Một số card có thể từ chối phát.
- Security/privacy/fairness impact: mật khẩu hiện cho cả lớp xem, lưu trong cơ sở dữ liệu nên có trong bản sao lưu, không vào nhật ký. Địa chỉ MAC của điện thoại không rời khỏi phần gọi Windows; app chỉ dùng số đếm. Wi-Fi tự tắt thì giáo viên được báo rõ là do máy này, không phải do học sinh.
- Migration and test plan: không đổi cấu trúc cơ sở dữ liệu. `test_v07_windows_wifi.py`, `test_v07_classroom_wifi.py` chạy với Windows giả. Thử máy thật bằng `tools/wifi_probe.py`.
- Approval/evidence: **chưa chạy trên Windows thật.** Chuyển `Accepted` khi bảng thử của V7-701 đạt.

## ADR-025 — Đọc MathType bằng bộ đọc tự viết — Accepted

- Date / owner: 2026-12-26, theo mục tiêu "đạt final" của người dùng. Thay phần "MathType kiểu cũ chưa đọc được" của ADR-021.
- Context: đề Lý và Hóa thật dùng nhiều công thức MathType nằm trong đối tượng OLE. Trước đây app chỉ báo là không đọc được.
- Decision: tự đọc định dạng MTEF của MathType 4 trở lên trong `converters` rồi đổi sang LaTeX. Ký hiệu nào không biết thì câu đó có cảnh báo, không bỏ qua im lặng.
- Alternatives considered: vẽ ảnh xem trước WMF có trong tệp (không sửa được, cần thêm thư viện vẽ); gọi MathType hoặc LibreOffice (giáo viên phải cài thêm).
- Consequences: không thêm thư viện. MathType trước bản 4 vẫn chỉ được báo.
- Security/privacy/fairness impact: dữ liệu trong tệp là dữ liệu lạ nên bộ đọc giới hạn độ dài và độ sâu.
- Migration and test plan: không đổi cơ sở dữ liệu. `test_v10_mathtype.py`.
- Approval/evidence: đã so với đề Lý và Hóa thật trên máy, không đưa đề vào kho mã.

## ADR-026 — Đề ba phần và thang điểm từng loại câu — Accepted

- Date / owner: 2026-12-26, theo mục tiêu "đạt final" của người dùng.
- Context: đề tốt nghiệp từ 2025 có ba phần. App trước đây chỉ chấm được câu chọn một phương án.
- Decision: thêm hai loại câu `TRUE_FALSE` và `SHORT`. Câu đúng/sai bốn ý được 0,1 – 0,25 – 0,5 – 1 phần điểm cho 1 – 2 – 3 – 4 ý đúng; số ý khác bốn thì tính theo tỉ lệ. Câu trả lời ngắn so theo giá trị số, dấu phẩy và dấu chấm như nhau. Quy tắc chấm mang tên `scoring-v1.1`, ghi cùng mỗi lần chấm.
- Alternatives considered: tách mỗi ý đúng/sai thành một câu (mất thang điểm lũy tiến); để giáo viên chấm tay hai phần này (không đáp ứng mục tiêu).
- Consequences: đề giấy và phiếu tô vẫn chỉ dùng cho câu A–D.
- Security/privacy/fairness impact: **thang điểm lấy từ một bài báo, chưa đối chiếu với văn bản gốc của Bộ.** Tài liệu nhắc giáo viên đối chiếu với quy chế.
- Migration and test plan: `0012_question_types.py` chỉ thêm cột; app sao lưu trước khi nâng cấp. `test_v10_question_types.py`.
- Approval/evidence: thi thử bốn đề thật với 40 máy ảo, 0 điểm lệch so với cách tính độc lập.

## ADR-027 — Tự cập nhật từ GitHub Releases — Accepted

- Date / owner: 2026-12-26, người dùng yêu cầu "viết module tự động cập nhật cho client".
- Context: giáo viên khó tự thay tệp. AGENTS.md cấm phụ thuộc Internet trong đường chạy thi.
- Decision: khi mở app, hỏi địa chỉ `releases/latest` của kho mã một lần. Có bản mới thì báo; chỉ tải và thay khi giáo viên bấm. Tệp tải về phải khớp SHA-256 mà GitHub công bố và chạy thử được trước khi thay. Thay không trọn vẹn thì trả lại bản cũ. Không đụng tới `ExamGuardData`. Có phòng chờ hoặc đang thi thì không kiểm tra và không cài. Không có mạng thì im lặng.
- Alternatives considered: `tauri-plugin-updater` (chỉ dùng được cho vỏ Mac, bản Windows không có vỏ này); tự cài không hỏi (có thể đổi app ngay trước giờ thi).
- Consequences: bản v0.1 phải cập nhật tay một lần. Tải dở thì tải lại từ đầu.
- Security/privacy/fairness impact: chỉ gửi tên chương trình "ExamGuard", không gửi thông tin máy hay học sinh. **Chưa có khóa ký riêng: ai chiếm được tài khoản GitHub thì phát hành được bản giả.** Chủ kho mã phải bật xác thực hai lớp. Nâng cấp khi có chứng thư ký số.
- Migration and test plan: không đổi cấu trúc cơ sở dữ liệu. `test_v10_update.py`; `tools/check_update.py` chạy một lần cập nhật thật giữa hai bản dựng, cả trên Windows và macOS, trước mỗi lần phát hành.
- Approval/evidence: từ 1.0.0 lên bản giả 9.9.9 mất 37,5 giây trên Mac, 12,8 giây trên Windows 11 thật; dữ liệu còn nguyên.

## ADR-028 — Bản Windows dùng cửa sổ Tauri như bản Mac — Accepted

- Date / owner: 2026-12-26, người dùng yêu cầu "dùng tauri build thành app desktop" và duyệt việc cài công cụ dựng.
- Context: bản Windows 1.0.0 mở một cửa sổ đen và một tab trình duyệt. Tắt nhầm cửa sổ đen là cả lớp mất kết nối. ADR-017 đã chọn Tauri nhưng mới dựng cho Mac.
- Decision: dùng chung vỏ `desktop/tauri` cho hai hệ điều hành. `ExamGuard.exe` là cửa sổ; máy chủ PyInstaller nằm trong thư mục `examguard-server` cạnh nó và chạy ẩn. Vẫn là tệp `.zip` giải nén ra dùng, `ExamGuardData` nằm cạnh `ExamGuard.exe`. `ExamGuard.exe` chuyển `--version` và `--finish-update` cho máy chủ, vì bản 1.0.0 đã phát hành gọi đúng tên tệp đó khi tự cập nhật. Khi đổi bản, thư mục `_internal` của 1.0.0 được dọn. Máy không có WebView2 thì mở theo kiểu cũ: cửa sổ đen và trình duyệt.
- Alternatives considered: bộ cài NSIS/MSI (cần thêm bước cài, đổi chỗ để dữ liệu, 1.0.0 không tự lên được); gói WebView2 vào tệp tải (thêm khoảng 150 MB trong khi Windows 11 có sẵn); giữ trình duyệt và chỉ ẩn cửa sổ đen (không còn chỗ để tắt máy chủ và hỏi trước khi đóng).
- Consequences: dựng bản Windows cần Rust và Visual Studio Build Tools. Đường dẫn chương trình mở cổng đổi nên Windows hỏi tường lửa lại một lần sau khi cập nhật. WebView2 giữ bộ nhớ đệm ở `%LOCALAPPDATA%\vn.examguard.app`, ngoài thư mục app.
- Security/privacy/fairness impact: như ADR-017: khóa ngẫu nhiên truyền qua stdin, trang quản trị chỉ mở trong app. Khi phải mở bằng trình duyệt thì dùng lại PIN. Chưa có chữ ký số nên SmartScreen vẫn cảnh báo.
- Migration and test plan: không đổi cơ sở dữ liệu. `cargo test` và `test_v02_app_process.py` chạy cả trên Windows; `tools/check_update.py` thử cập nhật từ bản 1.0.0 đã phát hành.
- Approval/evidence: trên máy bàn Windows 11 thật, bản 1.0.0 đã phát hành tự lên 1.1.0 trong 9,9 giây, dữ liệu còn nguyên; số đo khác ở `memory-bank/progress.md`.

## New ADR template

```text
### ADR-NNN — Title — Proposed/Accepted/Superseded
Date / owner:
Context:
Decision:
Alternatives considered:
Consequences:
Security/privacy/fairness impact:
Migration and test plan:
Approval/evidence:
```
