# Task Board — ExamGuard

Các task ban đầu đều `TODO`, trừ khi agent đã thực sự code/test và ghi evidence. Trạng thái hợp lệ: `TODO`, `IN_PROGRESS`, `BLOCKED`, `REVIEW`, `DONE`. Chỉ `DONE` khi acceptance gate có minh chứng.

## P0 — Foundations

| ID | Status | Definition of Done |
| --- | --- | --- |
| EG-001 | DONE | Khởi tạo monorepo, Python/Node versions, lockfile, no secrets committed |
| EG-002 | DONE | FastAPI `/health`, Pydantic settings, structured local logging + tests |
| EG-003 | DONE | SQLite WAL, SQLAlchemy, Alembic base migration, DB consistency test |
| EG-004 | DONE | React teacher/student shells, local font/assets, no CDN request |
| EG-005 | DONE | Windows launcher local process lifecycle, graceful shutdown |
| EG-006 | DONE | LAN interface discovery, QR/status, firewall diagnostic guide, no hardcoded IP |
| EG-007 | DONE | CI/local lint/typecheck/tests and test fixture framework |
| EG-008 | REVIEW | Automated offline SPA + LAN API verified; physical 2-phone AP test pending hardware pilot |

## P1 — Roster

| ID | Status | Definition of Done |
| --- | --- | --- |
| EG-101 | DONE | Classroom/student CRUD service/API/database + tests |
| EG-102 | DONE | Import CSV/XLSX preview, dry-run duplicate resolution, test malformed sheets |
| EG-103 | DONE | Teacher roster UI with search/edit/archive and history preservation |
| EG-104 | DONE | Random invite codes hashed, expiry and rate limiting |
| EG-105 | DONE | Student join pending + teacher approval UI + race test |
| EG-106 | DONE | One active attempt/student + browser binding/revoke/rebind audit |
| EG-107 | DONE | Unauthorized cross-student API access negative test |

## P2 — Converter

| ID | Status | Definition of Done |
| --- | --- | --- |
| EG-201 | DONE | Validated file ingest, checksum and source immutable storage |
| EG-202 | DONE | DOCX OOXML text/runs/table/content ordering extraction |
| EG-203 | DONE | DOCX images/relationships and floating/inline anchors handling |
| EG-204 | DONE | OMML extraction/MathML local render + snapshot fallback |
| EG-205 | DONE | Question/option segmentation rule engine & provenance |
| EG-206 | DONE | Draft schema/validation/warnings/confidence per field |
| EG-207 | DONE | Split-view original/preview and manual correction UI |
| EG-208 | DONE | Teacher confirmation/key approval, immutable question bank versions |
| EG-209 | DONE | Fixture benchmark report, malformed document security tests |

## P3 — Exam Engine

| ID | Status | Definition of Done |
| --- | --- | --- |
| EG-301 | DONE | Exam configure UI/API + invalid state transitions tests |
| EG-302 | DONE | Seeded question/option permutation, score mapping preserved |
| EG-303 | DONE | Room WAITING/RUNNING/CLOSED lifecycle, server timer/pause/resume |
| EG-304 | DONE | Student responsive exam UI, navigation, saved state badges |
| EG-305 | DONE | Transactional answer revisions/idempotency and ACK after commit |
| EG-306 | DONE | HTTP sync canonical answer state after reconnect |
| EG-307 | DONE | Submit snapshot atomic and idempotent |
| EG-308 | DONE | SQLite backup and app restart recovery |
| EG-309 | DONE | Concurrent race tests: start/close/save/submit |
| EG-310 | DONE | E2E 5 fake students, offline, capture logs |

## P4 — Monitoring

| ID | Status | Definition of Done |
| --- | --- | --- |
| EG-401 | DONE | Authenticated WS lifecycle/heartbeat/reconnect state |
| EG-402 | DONE | Presence model, server transitions, dashboard status |
| EG-403 | DONE | Visibility/pagehide events collected with server timestamp |
| EG-404 | DONE | Configurable grace period + non-punitive incident model |
| EG-405 | DONE | Teacher lock/unlock/rebind, reason audit |
| EG-406 | DONE | Student technical incident screen and retry handling |
| EG-407 | REVIEW | Cross-browser matrix & false-positive guide (`docs/MONITORING_MATRIX.md`); physical 3-phone test pending hardware pilot |
| EG-408 | DONE | Threat tests, role checks, no cheating guarantees claimed |

## P5 — Results

| ID | Status | Definition of Done |
| --- | --- | --- |
| EG-501 | DONE | Pure scoring implementation and unit tests |
| EG-502 | DONE | Key/rubric versioning and regrade run records |
| EG-503 | DONE | Append-only audit events + chain validation |
| EG-504 | DONE | Closed/reviewed/published gate and negative API tests |
| EG-505 | DONE | Student result review UI with own answer vs correct key after publication |
| EG-506 | DONE | Personal PDF receipt + PNG share card with masked PII |
| EG-507 | DONE | Receipt version/supersession after score changes |
| EG-508 | DONE | Excel export with formula injection protection and statistical accuracy |
| EG-509 | DONE | Phúc khảo trace report: exam/answers/key/score/events |
| EG-510 | DONE | E2E publish/regrade/cross-student security tests |

## P6 — Paper/extended converter

| ID | Status | Definition of Done |
| --- | --- | --- |
| EG-601 | DONE | Multiple print versions using deterministic mapping |
| EG-602 | DONE | PDF A4 booklet generated offline with math/image fallback |
| EG-603 | DONE | OMR sheet with student and exam code markers |
| EG-604 | DONE | OMR image processing crop/deskew/bubbles with confidence |
| EG-605 | DONE | Teacher review ambiguous OMR and original scan stored |
| EG-606 | DONE | Paper result maps into shared grade history |
| EG-607 | DONE | PDF text/multi-column/vector diagram converter |
| EG-608 | DONE | XLSX import variants/teacher parsing profiles |
| EG-609 | DONE | Benchmark report and optional local OCR feasibility |

## P7 — Release/Pilot

| ID | Status | Definition of Done |
| --- | --- | --- |
| EG-701 | REVIEW | Portable onedir EXE built & cold-boot verified on Windows 11; separate clean Win10 x64 PC test pending field pilot |
| EG-702 | DONE | Windows 11 x64 tested + non-admin runtime verified without elevation |
| EG-703 | DONE | Zero Internet network traffic / zero external CDN requests verified statically & dynamically |
| EG-704 | DONE | LAN AP/router guide documented (`docs/LAN_AP_GUIDE.md`) + Hotspot caveats & firewall |
| EG-705 | DONE | 45-client concurrent load benchmark measured (`tools/load_test.py`, 3 runs, p95=727.9ms, 0 lost ACK) |
| EG-706 | DONE | Simulated disk-full (HTTP 507) & permission denied tests preserve live DB (`test_p7_resilience_and_recovery.py`) |
| EG-707 | DONE | Mid-exam crash restart WAL recovery & cross-PC full restore test verified |
| EG-708 | DONE | SHA-256 hashed release archive `ExamGuard-v0.1.0-beta.1-win64-portable.zip` (47.55 MB) + CHANGELOG |
| EG-709 | DONE | Teacher quickstart manual with 5-step workflow & troubleshooting (`docs/TEACHER_QUICKSTART.md`) |
| EG-710 | DONE | Student quickstart guide with QR, offline Wi-Fi & paper alternative (`docs/STUDENT_QUICKSTART.md`) |
| EG-711 | REVIEW | Pilot protocol with 1–2 teachers prepared in runbook; real classroom feedback pending field trial |
| EG-712 | DONE | Release checklist license audit (59 libs, 0 AGPL), privacy review & Beta status established (`docs/RELEASE_CHECKLIST.md`) |

## v0.2, đợt 1 — Không mất bài

Plan: `docs/superpowers/plans/2026-12-20-dot-1-khong-mat-bai.md`. Gộp luôn EG-801, EG-802, EG-807.

| ID | Status | Definition of Done |
| --- | --- | --- |
| V2-101 | REVIEW | Bộ nhớ trình duyệt bị chặn hoặc đầy không làm hỏng trang |
| V2-102 | REVIEW | Chỉ dùng Alembic; migration 0009 thêm cột/bảng, có sao lưu và hạ cấp được |
| V2-103 | REVIEW | Ghi chắc xuống đĩa; heartbeat trong bộ nhớ; chuỗi audit không rẽ nhánh |
| V2-104 | REVIEW | Đóng, tạm dừng và lưu không chồng lên nhau |
| V2-105 | REVIEW | Đáp án đến muộn được lưu riêng |
| V2-106 | REVIEW | Giáo viên nhận hoặc không nhận đáp án đến muộn; chấm lại riêng em đó |
| V2-107 | REVIEW | Ẩn thay vì xóa bài làm; tự sao lưu trước và sau buổi thi |
| V2-108 | REVIEW | Phát hiện gián đoạn, hỏi bù giờ |
| V2-109 | REVIEW | Mặc định không tự khóa bài |
| V2-110 | REVIEW | Một hàng đợi duy nhất cho mọi đáp án trên điện thoại |
| V2-111 | REVIEW | Không nộp khi còn câu chưa gửi; tự nộp khi hết giờ; mất mạng không bị đẩy ra ngoài |
| V2-112 | REVIEW | Màn hình giáo viên cho gián đoạn, hết giờ, mất kết nối, đáp án đến muộn |
| V2-113 | REVIEW | Đo tải đối chiếu từng xác nhận; sửa máy chủ đứng khi cả lớp tải đề cùng lúc |
| V2-114 | BLOCKED | Thử iPhone thật, rút nguồn laptop thật, Windows: cần thiết bị |

## v0.2, đợt 2 — App Mac

Plan: `docs/superpowers/plans/2026-12-21-dot-2-app-mac.md`. Nhánh `feat/v02-app-mac`.

| ID | Status | Definition of Done |
| --- | --- | --- |
| V2-201 | REVIEW | Hai gói web riêng cho giáo viên và học sinh |
| V2-202 | REVIEW | Hai cổng; cổng học sinh chỉ có đường dẫn trong danh sách cho phép |
| V2-203 | REVIEW | Bỏ PIN, dùng khóa phiên của app |
| V2-204 | REVIEW | Máy chủ chạy dưới app: sự kiện JSON, nhớ cổng, giữ máy không ngủ, dừng khi app tắt |
| V2-205 | REVIEW | Mọi hộp hỏi hiện trong app; báo khi địa chỉ Wi-Fi đổi |
| V2-206 | REVIEW | Đóng gói máy chủ cho macOS Intel |
| V2-207 | REVIEW | Vỏ Tauri: chạy lại máy chủ khi chết, hỏi trước khi đóng giữa buổi thi |
| V2-208 | REVIEW | ADR-017 và tài liệu; thử app trên máy Mac (kết quả từng mục trong `memory-bank/progress.md`) |
| V2-209 | BLOCKED | Thử với iPhone thật: cần người dùng cầm máy |

## v0.2, đợt 3 — Vào phòng bằng tên

Plan: `docs/superpowers/plans/2026-12-21-dot-3-vao-phong-bang-ten.md`. Nhánh `feat/v03-join-by-name`, tách từ `feat/v02-app-mac`.

| ID | Status | Definition of Done |
| --- | --- | --- |
| V3-301 | REVIEW | Migration 0010: cột `attempts.join_flags`, xóa trắng mã mời cũ, hạ cấp được |
| V3-302 | REVIEW | Cổng học sinh trả danh sách tên của phòng đang mở, chỉ 4 trường; dò mã bị giới hạn |
| V3-303 | REVIEW | Vào phòng bằng `student_id` + khóa trình duyệt; một tên một máy; đánh dấu ca lạ |
| V3-304 | REVIEW | Trả tên khi còn chờ; "Đã xem"; "Cho cả lớp vào" bỏ qua ca lạ; liên kết QR của phòng |
| V3-305 | REVIEW | Màn hình học sinh chọn tên, tìm không dấu, xác nhận, tiếp tục bài |
| V3-306 | REVIEW | Phòng chờ giáo viên: QR, mục "Cần xem", bỏ bảng mã mời |
| V3-307 | BLOCKED | Thử thật trên iPhone và máy thứ hai, rút nguồn laptop: cần người dùng và thiết bị |

## v0.2, đợt 4 — Giao diện giáo viên

Plan: `docs/superpowers/plans/2026-12-22-dot-4-giao-dien-giao-vien.md`. Đã gộp vào `feat/v02-app-mac` trên máy.

| ID | Status | Definition of Done |
| --- | --- | --- |
| V4-401 | REVIEW | Migration 0011: Đề có thứ tự, gom câu cũ, hạ cấp được |
| V4-402 | REVIEW | API Đề; nhập một tệp tạo một Đề; mở phòng từ Đề |
| V4-403 | REVIEW | Cộng giờ cả lớp, bấm hai lần chỉ cộng một lần |
| V4-404 | REVIEW | Bốn mục; vào thẳng buổi thi dở một lần |
| V4-405 | REVIEW | Danh sách buổi thi, tạo buổi thi một trang |
| V4-406 | REVIEW | Phòng chờ, chiếu QR |
| V4-407 | REVIEW | Màn hình đang thi: bốn con số, "Cần chú ý", xử lý từng em |
| V4-408 | REVIEW | Kết quả nằm trong buổi thi |
| V4-409 | REVIEW | Mục Đề và Cài đặt |
| V4-410 | REVIEW | Không còn từ kỹ thuật trong chữ hiển thị (có test); ADR-019; đi thử trong app |
| V4-411 | REVIEW | Giao diện theo kiểu bản cũ, bớt thừa: năm mục, Tổng quan, Lịch sử & Kết quả (ADR-020) |

## v0.2, đợt 5 — Công thức chuẩn

Plan: `docs/superpowers/plans/2026-12-26-cong-thuc.md`. Nhánh `feat/v05-cong-thuc`.

| ID | Status | Definition of Done |
| --- | --- | --- |
| V5-501 | REVIEW | Công thức Word chuyển đúng hoặc có cảnh báo |
| V5-502 | REVIEW | Giữ chỉ số trên/dưới gõ trong chữ Word |
| V5-503 | REVIEW | Biểu đồ vẽ lại thành ảnh; hình vẽ không đọc được thì báo |
| V5-504 | REVIEW | LaTeX gõ trong `$...$` thành công thức |
| V5-505 | REVIEW | Một cách hiển thị cho duyệt đề, bài thi, kết quả |
| V5-506 | REVIEW | Đề giấy có chỉ số trên/dưới, không lộ mã LaTeX |
| V5-507 | REVIEW | Kiểm tra toàn bộ, tài liệu |

## v0.2, đợt 6 — AI đọc đề

Plan: `docs/superpowers/plans/2026-12-26-ai-doc-de.md`. Nhánh `feat/v06-ai-doc-de`. ADR-022.

| ID | Status | Definition of Done |
| --- | --- | --- |
| V6-601 | REVIEW | Bộ đề giả nhiều kiểu và công cụ đo; có số của luật cũ |
| V6-602 | REVIEW | Đọc được đánh số tự động của Word |
| V6-603 | REVIEW | Model gán nhãn, huấn luyện lại được, dưới 1 MB |
| V6-604 | REVIEW | Tự chạy khi nhập Word, PDF; đọc bảng đáp án; không chắc thì cảnh báo |
| V6-605 | REVIEW | Đọc chữ tiếng Việt từ bản quét; mọi câu có cảnh báo và ảnh gốc để so |
| V6-606 | REVIEW | Đo độ đúng, RAM, tốc độ; kiểm tra toàn bộ; tài liệu |

## v0.2, đợt 7 — Phát Wi-Fi từ laptop

Plan: `docs/superpowers/plans/2026-12-26-phat-wifi.md`, người dùng bảo làm cả Mac và Windows, thử Windows sau. Nhánh `feat/v07-phat-wifi`. ADR-024.

| ID | Status | Definition of Done |
| --- | --- | --- |
| V7-701 | BLOCKED | Cửa chặn: laptop Windows thật phát được Wi-Fi không Internet, iPhone và Android mở được trang; ADR-024. Mã và công cụ thử đã xong; máy bàn Windows đã thử không có card Wi-Fi, chờ laptop Windows |
| V7-702 | REVIEW | Bật, tắt, báo khi Windows tự tắt; giữ tên và mật khẩu khi đang có buổi thi |
| V7-703 | REVIEW | Chỉ giáo viên bật được; QR vào phòng dùng đúng địa chỉ của Wi-Fi vừa phát |
| V7-704 | REVIEW | Nút bật/tắt, QR Wi-Fi, số máy, lời báo khi lớp đông hơn 8 em |
| V7-705 | REVIEW | Các bước bật tay trên Mac. Máy phát triển không có card Wi-Fi nên chưa bật thử; chữ lấy từ cài đặt của macOS 15 |
| V7-706 | BLOCKED | Bản Windows; thử cả buổi thi trên máy thật; tài liệu. Bản Windows, giữ máy thức và tài liệu đã xong, buổi thi với máy ảo đã đạt; chờ laptop có Wi-Fi và điện thoại thật |

## v1.0 — Bản phát hành đầu tiên

Theo mục tiêu người dùng đặt ngày 2026-12-26. Nhánh `feat/v10-final`. ADR-025, ADR-026, ADR-027.

| ID | Status | Definition of Done |
| --- | --- | --- |
| V10-101 | REVIEW | Đọc công thức MathType 4 trở lên |
| V10-102 | REVIEW | Chữ tiếng Việt trong PDF không bị tách rời hoặc dính |
| V10-103 | REVIEW | Đọc đề ba phần, bảng đáp án cuối đề, nhiều đề trong một tệp |
| V10-104 | REVIEW | Lưu, giao và chấm câu đúng/sai, trả lời ngắn |
| V10-105 | REVIEW | Màn duyệt đề, làm bài và xem kết quả cho hai loại câu mới |
| V10-106 | REVIEW | Bỏ câu nháp, nhớ mạng đã chọn, hỏi trước khi bật Wi-Fi |
| V10-107 | REVIEW | Cả lớp chung một địa chỉ mạng vào phòng cùng lúc không bị chặn |
| V10-108 | REVIEW | Thử bốn đề thật, giữ gạch chân và đoạn văn chung; 0 đáp án mất, 0 điểm lệch |
| V10-109 | REVIEW | Tự tìm bản mới, cập nhật bằng một nút, không chạy trong giờ thi |
| V10-110 | REVIEW | Phiên bản 1.0.0, quy trình dựng và phát hành, tài liệu |

## v1.1 — App Windows có cửa sổ riêng

Người dùng duyệt ngày 2026-12-26. ADR-028.

| ID | Status | Definition of Done |
| --- | --- | --- |
| V11-101 | REVIEW | Mở `ExamGuard.exe` ra một cửa sổ, không có cửa sổ đen; đóng app thì máy chủ dừng; đang thi thì hỏi trước |
| V11-102 | REVIEW | Máy chủ chết thì tự chạy lại, đúng cổng cũ, không mất đáp án |
| V11-103 | REVIEW | Bản 1.0.0 đã phát hành tự lên được 1.1.0, dữ liệu còn nguyên |
| V11-104 | REVIEW | Script dựng, GitHub Actions và tài liệu |

Vẫn chờ thiết bị: V2-114, V2-209, V3-307, V7-701, V7-706.

## Quy tắc cập nhật

Agent bắt đầu một task -> `IN_PROGRESS` + ghi `activeContext`; hoàn tất test và báo cáo -> `REVIEW`; người dùng chấp thuận/gate pass -> `DONE`. Nếu không chạy được test (thiếu Windows/AP/điện thoại), ghi `BLOCKED`, không tự đánh dấu DONE.
