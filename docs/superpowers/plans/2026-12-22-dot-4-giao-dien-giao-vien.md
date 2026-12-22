# Đợt 4 "Giao diện giáo viên" Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Giáo viên đi trọn một buổi thi, từ chọn đề tới công bố điểm, trong bốn mục Buổi thi, Lớp, Đề, Cài đặt, và nhìn màn hình đang thi là biết em nào cần giúp.

**Architecture:** Thêm khái niệm Đề (`question_sets`) ở máy chủ: một danh sách câu đã duyệt có thứ tự. Trang `WaitingRoomPage` 1.350 dòng được tách thành: danh sách buổi thi, tạo buổi thi, và một khung buổi thi chọn màn hình theo trạng thái phòng. Các luồng ghi bài, chấm điểm và công bố không đổi.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, Alembic (migration `0011`), React 18 + Vite, vitest, pytest. Không thêm thư viện.

**Spec:** `docs/superpowers/specs/2026-12-20-examguard-remaster-design.md`, mục 7, mục 9, dòng "4. Giao diện giáo viên" ở mục 11.

**Bản mẫu:** `docs/superpowers/mockups/dot-4-giao-dien-giao-vien.html` (phòng chờ, đang thi, danh sách). Spec yêu cầu người dùng xem bản mẫu trước khi viết các màn hình này.

**Nhánh:** `feat/v04-teacher-ui`, tách từ nhánh đang chứa đợt 2 và 3.

## Global Constraints

- Trong giờ thi không cần Internet. Không thêm thư viện Python hay npm.
- Giữ mọi bảo đảm của đợt 1–3: ACK sau commit, `EXAM_WRITE_LOCK` cho mọi thao tác ghi liên quan tới bài làm, cổng học sinh chỉ có đường dẫn trong `STUDENT_ROUTES`, không lộ đáp án hay điểm trước khi công bố. Không đường dẫn mới nào của đợt này có trên cổng học sinh.
- Chỉ thêm bảng và cột, không xóa. Bản ghi cũ, mã băm bài nộp và chuỗi nhật ký cũ không bị viết lại. Migration có `downgrade` đã thử.
- Khi mở phòng, buổi thi giữ bản chụp riêng trong `exam_questions` như hiện nay. Sửa Đề sau đó không đổi buổi thi cũ.
- Giữ bảng màu, phông chữ và quy tắc trợ năng trong `DESIGN.md`. Đây là sắp xếp lại, không đổi nhận diện.
- Không hiện từ kỹ thuật hay tên trạng thái tiếng Anh. Danh sách cấm trong chữ hiển thị: `WebSocket`, `heartbeat`, `SQLite`, `WAL`, `Rev #`, `Classroom Mode`, `snapshot`, `ScoreVersion`, `ReceiptVersion`, `localhost`, `CANCELLED`, `CLOSED`, `REVIEWED`, `PUBLISHED`, `WAITING`, `RUNNING`, `PENDING_APPROVAL`. "Phiếu tô" thay cho "OMR".
- Mọi hộp hỏi dùng `useConfirm` hoặc `useAskReason`. Hành động khó đảo ngược phải nói rõ hậu quả.
- Không lời nhắn nào nói hay ngụ ý học sinh gian lận.
- Chỉ tách tệp ở nơi phải sửa.

### Chữ cố định

| Chỗ | Nội dung |
|---|---|
| Bốn mục | "Buổi thi", "Lớp", "Đề", "Cài đặt" |
| Trạng thái buổi thi | `DRAFT`/`READY` "Chưa mở phòng"; `WAITING` "Phòng chờ"; `RUNNING` "Đang thi"; đang dừng "Đang tạm dừng"; `CLOSED` "Đã thu bài"; `REVIEWED` "Đã duyệt điểm"; `PUBLISHED` "Đã công bố"; `CANCELLED` "Đã hủy" |
| Bốn con số khi đang thi | "đang làm", "đã nộp", "mất mạng", "chưa vào" |
| Mất mạng | "Mất mạng {thời gian}, đã lưu {n} trên {m} câu." |
| Cộng giờ cả lớp | tiêu đề "Cộng giờ cả lớp", chọn 1–60 phút, nút "Cộng {n} phút", lý do tối thiểu 3 ký tự |
| Không có đề nào | "Chưa có đề. Hãy nhập đề ở mục Đề." kèm liên kết |

## Quyết định đã chọn sẵn (sửa khi duyệt nếu không đồng ý)

1. **Nhóm câu cũ thành Đề:** mỗi `bank_name` khác nhau thành một Đề, câu xếp theo lúc duyệt.
2. **Nhập một tệp tạo một Đề**, tên mặc định là tên tệp bỏ phần mở rộng. Câu còn thiếu đáp án không vào Đề tới khi được duyệt.
3. **Sửa Đề** gồm: đổi tên, đổi thứ tự, bỏ câu, thêm câu từ đề khác, ẩn. Không xóa câu khỏi cơ sở dữ liệu.
4. **Khôi phục từ tệp `.zip` trong app không nằm trong đợt này.** Hiện app chỉ có "Kiểm tra thử". Khôi phục phải dừng máy chủ và thay cơ sở dữ liệu, nên cần thiết kế riêng cho an toàn. Tới lúc đó, chuyển máy bằng cách chép cả thư mục. Đây là chỗ plan làm ít hơn spec mục 7.
5. **`client.ts` không tách trong đợt này.** Các trang mới chỉ thêm vài hàm vào đó; tách tệp không đổi gì cho giáo viên.

## Review Focus

1. Mở app khi có buổi thi dở (`WAITING` hoặc `RUNNING`): vào thẳng buổi đó, nhưng giáo viên vẫn bấm sang mục khác được, không bị kéo về. Test ở Task 5 (`opens the unfinished exam once`).
2. Cộng giờ cả lớp đúng lúc hết giờ hoặc khi em đã nộp: em đã nộp không được mở lại bài; em đang làm được cộng đúng một lần kể cả khi bấm hai lần liền. Test ở Task 3.
3. Đề có câu trùng, đề rỗng sau khi bỏ hết câu, đề đã ẩn: không mở được phòng với đề rỗng, lời báo rõ. Test ở Task 2 và Task 6.
4. Lớp 45 em, tên dài, cửa sổ 900×600: màn hình đang thi không cuộn ngang, "Cần chú ý" vẫn ở trên cùng. Kiểm bằng tay ở Task 11, có ảnh chụp.
5. Máy chủ chạy lại giữa lúc đang xem buổi thi: trang giữ số liệu cũ kèm dòng báo, không về trang trống và không quay về danh sách. Test ở Task 7 (`keeps the last numbers while the server is away`).

---

### Task 1: Bảng Đề và chuyển nhóm câu cũ

**Files:**
- Create: `backend/alembic/versions/0011_question_sets.py`
- Modify: `backend/app/db/models.py`
- Test: `backend/tests/test_v04_question_sets.py`

**Interfaces:**
- Produces: `QuestionSet(id, title String(200), import_job_id nullable, archived_at nullable, created_at)`; `QuestionSetItem(id, question_set_id, question_version_id, position, part String(8) default "I", points Float default 1.0)`, duy nhất theo `(question_set_id, question_version_id)`; cột `Exam.question_set_id` nullable. `part` và `points` để sẵn cho đợt 5, đợt này không hiện.

- [ ] **Step 1: Viết test hỏng** `test_old_groups_become_sets`: tạo cơ sở dữ liệu ở `0010` với hai `bank_name` ("Toán 12" 3 câu, "Lý" 2 câu), nâng lên `0011`; mong đợi 2 Đề, đúng tên, `position` 1..n theo `created_at` rồi `id`. `test_downgrade_keeps_questions`: hạ về `0010`, số dòng `questions`, `question_versions`, `exams` không đổi. `test_old_audit_chain_still_verifies` sau khi nâng.
- [ ] **Step 2:** `backend/.venv/bin/python -m pytest -q backend/tests/test_v04_question_sets.py` — Expected: FAIL, không có bảng `question_sets`.
- [ ] **Step 3: Viết migration và model.** Chuyển dữ liệu bằng câu lệnh SQL trong migration, không nhập model của app.
- [ ] **Step 4:** chạy lại cùng `test_v02_schema.py` — Expected: PASS.
- [ ] **Step 5: Commit** `feat(sets): bang De va chuyen nhom cau cu`.

### Task 2: API Đề

**Files:**
- Create: `backend/app/services/question_set_service.py`, `backend/app/api/question_sets.py`
- Modify: `backend/app/main.py` (`API_ROUTERS`), `backend/app/api/questions.py`, `backend/app/api/exams.py`, `backend/app/services/exam_service.py`
- Test: `backend/tests/test_v04_question_sets.py`, `backend/tests/test_v02_two_ports.py`

**Interfaces:**
- Produces:
  - `GET /api/v1/question-sets?archived=false` → `[{id, title, question_count, waiting_count, archived_at, created_at}]`; `waiting_count` là số câu của lần nhập đó chưa duyệt.
  - `GET /api/v1/question-sets/{id}` → thêm `questions: [ApprovedQuestionDTO + position]`.
  - `PATCH /api/v1/question-sets/{id}` nhận `{title?, version_ids?, archived?}`; `version_ids` là danh sách đầy đủ theo thứ tự mới.
  - `approve_question_draft` và `approve-ready` nhận `set_title: str | None`; câu được duyệt vào Đề của `import_job_id` đó, xếp theo `QuestionDraft.position`.
  - `CreateExamRequest` nhận thêm `question_set_id: str | None`. Có `question_set_id` thì `question_version_ids` phải là tập con của Đề; thứ tự lấy theo Đề.

- [ ] **Step 1: Viết test hỏng:** `test_approving_an_import_builds_one_set` (duyệt lẻ câu 3 rồi duyệt hết: một Đề, thứ tự 1,2,3…); `test_reorder_and_remove`; `test_duplicate_or_unknown_question_refused` (400); `test_empty_set_cannot_open_room` (400, "Đề chưa có câu nào đã duyệt."); `test_archived_set_cannot_open_room` (409); `test_editing_a_set_does_not_change_an_old_exam` (so `exam_questions` trước và sau); `test_exam_question_outside_the_set_refused` (400); trong `test_v02_two_ports.py` thêm `/api/v1/question-sets` vào danh sách phải trả 404 ở cổng học sinh.
- [ ] **Step 2:** chạy hai tệp test — Expected: FAIL với 404 ở cổng quản trị.
- [ ] **Step 3: Viết service và API.** Mỗi thay đổi ghi `record_audit_event` (`UPDATE_QUESTION_SET`, `ARCHIVE_QUESTION_SET`).
- [ ] **Step 4:** chạy lại — Expected: PASS; cổng học sinh vẫn 404.
- [ ] **Step 5: Commit** `feat(sets): API De, duyet tep nhap tao mot De`.

### Task 3: Cộng giờ cả lớp và ngưỡng mặc định

**Files:**
- Modify: `backend/app/services/exam_service.py`, `backend/app/api/exams.py`, `backend/app/api/monitoring.py`
- Test: `backend/tests/test_v04_room_controls.py`

**Interfaces:**
- Produces: `extend_exam_for_all(db, *, exam_id, minutes, reason, request_id, teacher_id) -> int` (số em được cộng), trang trí bằng `_exclusive` như `pause_exam_session`; `POST /api/v1/exams/{id}/extend` nhận `{minutes: 1..60, reason: ≥3 ký tự, request_id}` trả `{extended_count}`; `GET/PUT /api/v1/system/monitoring-defaults` lưu trong `TeacherProfile.settings_json`, dùng khi tạo buổi thi không gửi `policy`.

- [ ] **Step 1: Viết test hỏng:** `test_extend_adds_time_to_running_attempts_only` (em đã nộp giữ nguyên `extra_time_s` và bài nộp); `test_same_request_id_extends_once`; `test_extend_when_not_running_refused` (409); `test_extend_racing_close` (chạy song song với đóng phòng: sau khi đóng không em nào còn `ACTIVE`); `test_defaults_apply_to_new_exam_only`.
- [ ] **Step 2:** chạy — Expected: FAIL.
- [ ] **Step 3: Viết hàm.** Cộng vào `Attempt.extra_time_s` của các em chưa nộp, kể cả em chưa vào phòng nhưng đã có bài làm. `request_id` nằm trong `details_json` của sự kiện `EXTEND_EXAM_FOR_ALL`; gặp lại thì trả kết quả cũ. Phát trạng thái phòng như `post_resume_exam`.
- [ ] **Step 4:** chạy lại cùng `test_v02_state_lock.py` — Expected: PASS.
- [ ] **Step 5: Commit** `feat(room): cong gio ca lop, nguong mac dinh trong cai dat`.

### Task 4: Khung bốn mục và chữ hiển thị

**Files:**
- Modify: `frontend/src/layouts/TeacherLayout.tsx`, `frontend/src/App.tsx`
- Create: `frontend/src/lib/examStatus.ts`, `frontend/src/lib/wording.test.ts`
- Test: `frontend/src/App.test.tsx`, `frontend/src/lib/wording.test.ts`

**Interfaces:**
- Produces: `examStatusLabel(status: string, isPaused?: boolean): string` theo bảng chữ cố định; `formatWhen(iso: string): string` ra giờ địa phương dạng `14:05, 22/12/2026`.
- Đường dẫn: `/` danh sách buổi thi; `/exams/new`; `/exams/:examId`; `/classes`; `/sets`, `/sets/:setId`; `/settings`. Đường dẫn cũ `/dashboard`, `/questions`, `/results`, `/paper`, `/lan-help`, `/exams/:examId/waiting` chuyển hướng tới chỗ mới.

- [ ] **Step 1: Viết test hỏng:** `shows exactly four sections`; `redirects old addresses`; `examStatusLabel` cho mọi trạng thái; `wording.test.ts` đọc các tệp `.tsx` trong `pages/teacher` và `layouts`, tách chữ JSX và chuỗi trong thuộc tính `label|title|placeholder|aria-label`, và báo lỗi khi gặp từ trong danh sách cấm. Trong Task 4 test này chạy trên `layouts/`; mỗi task sau thêm tệp mình viết; Task 11 mở ra toàn bộ `pages/teacher`.
- [ ] **Step 2:** `cd frontend && npx vitest run src/App.test.tsx src/lib` — Expected: FAIL.
- [ ] **Step 3: Sửa khung.** Đầu trang chỉ hiện khi có chuyện: mất kết nối máy chủ, địa chỉ Wi-Fi đổi. Bỏ các nhãn "Máy chủ sẵn sàng", "SQLite", "Classroom Mode".
- [ ] **Step 4:** chạy lại, `npm run lint`, `npm run typecheck` — Expected: PASS.
- [ ] **Step 5: Commit** `feat(ui): bon muc chinh, bo tu ky thuat o khung`.

### Task 5: Danh sách buổi thi

**Files:**
- Create: `frontend/src/pages/teacher/exams/ExamListPage.tsx`, `ExamListPage.test.tsx`
- Modify: `frontend/src/App.tsx`
- Delete: `frontend/src/pages/teacher/DashboardPage.tsx`

**Interfaces:**
- Consumes: `examApi.listExams`, `examApi.getActiveExam`, `examStatusLabel`.

- [ ] **Step 1: Viết test hỏng:** `lists the open exam first`; `hides archived exams until asked` và khôi phục được; `opens the unfinished exam once` (lần đầu vào app thì chuyển tới `/exams/{id}`; bấm "Buổi thi" sau đó thì ở lại danh sách); `first run shows the three things to do` (chưa có lớp, chưa có đề: hai liên kết, chưa có nút tạo).
- [ ] **Step 2:** chạy — Expected: FAIL.
- [ ] **Step 3: Viết trang** theo bản mẫu "Danh sách buổi thi". Dấu "đã chuyển một lần" giữ trong biến của module, không trong bộ nhớ trình duyệt.
- [ ] **Step 4:** chạy lại — Expected: PASS.
- [ ] **Step 5: Commit** `feat(ui): danh sach buoi thi`.

### Task 6: Tạo buổi thi từ một Đề

**Files:**
- Create: `frontend/src/pages/teacher/exams/NewExamPage.tsx`, `NewExamPage.test.tsx`
- Modify: `frontend/src/api/client.ts` (`questionSetApi`, `examApi.createExam` nhận `question_set_id`)

**Interfaces:**
- Consumes: API Đề ở Task 2.
- Produces: `questionSetApi.{list,get,update}`; tạo xong chuyển tới `/exams/{id}`.

- [ ] **Step 1: Viết test hỏng:** `creates from class, set and minutes` (gửi đúng `question_set_id` và mọi câu của Đề); `drops unticked questions` (gửi tập con, giữ thứ tự); `cannot open a room with no question`; `points to the set page when there is none`.
- [ ] **Step 2:** chạy — Expected: FAIL.
- [ ] **Step 3: Viết trang:** lớp, đề, số phút, tên bài; phần "Xem lại câu hỏi" gập lại; trộn câu và trộn phương án trong "Tùy chọn", mặc định bật. Không có ô ngưỡng mất kết nối ở đây.
- [ ] **Step 4:** chạy lại — Expected: PASS.
- [ ] **Step 5: Commit** `feat(ui): tao buoi thi tu mot De`.

### Task 7: Khung một buổi thi và phòng chờ

**Files:**
- Create: `frontend/src/pages/teacher/exams/useRoom.ts`, `ExamPage.tsx`, `WaitingRoomView.tsx`, `JoinPoster.tsx`, `ExamPage.test.tsx`
- Modify: `frontend/src/pages/teacher/RoomJoinPanel.tsx` (phần "Cần xem" dùng lại)

**Interfaces:**
- Produces: `useRoom(examId): { exam, snapshot, stale: boolean, refresh, run(action: () => Promise<unknown>, done?: string): Promise<void>, notice, error }`, chuyển nguyên vòng cập nhật 3 giây và kênh trực tiếp từ `WaitingRoomPage`. `ExamPage` chọn: `WAITING` → `WaitingRoomView`; `RUNNING` → `RunningView` (Task 8); còn lại → `ResultsView` (Task 9).

- [ ] **Step 1: Viết test hỏng:** chuyển các test phòng chờ hiện có trong `TeacherAlerts.test.tsx` sang trang mới, giữ nguyên điều chúng kiểm; thêm `keeps the last numbers while the server is away`; `start asks when some students are not in yet` ("Còn 4 em chưa vào. Bắt đầu luôn?"); `poster shows the code big and closes with Escape`.
- [ ] **Step 2:** chạy — Expected: FAIL.
- [ ] **Step 3: Viết khung và phòng chờ** theo bản mẫu "Phòng chờ". `JoinPoster` phủ kín cửa sổ: QR, địa chỉ, mã phòng, "{n} trên {m} em đã vào"; không hiện tên học sinh.
- [ ] **Step 4:** chạy lại — Expected: PASS.
- [ ] **Step 5: Commit** `feat(ui): khung buoi thi va phong cho`.

### Task 8: Màn hình đang thi

**Files:**
- Create: `frontend/src/pages/teacher/exams/RunningView.tsx`, `AttemptDrawer.tsx`, `ExtendDialog.tsx`, `RunningView.test.tsx`
- Modify: `frontend/src/pages/teacher/RoomAlerts.tsx`
- Delete: `frontend/src/pages/teacher/WaitingRoomPage.tsx`

**Interfaces:**
- Consumes: `useRoom`, `POST /exams/{id}/extend`.
- Produces: `needsAttention(roster, questionCount): AttentionItem[]`, hàm thuần, thứ tự: có sự cố mở, chờ cho vào hoặc có dấu "Cần xem", mất mạng lâu nhất trước. Mất mạng dưới ngưỡng "Tín hiệu yếu" không vào danh sách.

- [ ] **Step 1: Viết test hỏng:** `needsAttention` cho từng loại và thứ tự; `extend sends one request id for one dialog` (bấm hai lần nhanh chỉ một `request_id`); chuyển các test gián đoạn, hết giờ, khóa, mở khóa, gỡ tên hiện có sang màn hình mới.
- [ ] **Step 2:** chạy — Expected: FAIL.
- [ ] **Step 3: Viết màn hình** theo bản mẫu "Đang thi". Ngăn của từng em gồm lịch sử, cộng giờ, khóa tạm, mở khóa, gỡ tên, kết thúc bài. Khi hết giờ, nút đóng phòng và số em chưa nộp lên đầu, như `RoomAlerts` hiện nay.
- [ ] **Step 4:** chạy cả bộ vitest — Expected: PASS, không test nào của đợt 1–3 bị bỏ mà không có bản tương ứng.
- [ ] **Step 5: Commit** `feat(ui): man hinh dang thi`.

### Task 9: Kết quả trong buổi thi

**Files:**
- Create: `frontend/src/pages/teacher/exams/ResultsView.tsx`, `StudentTraceDrawer.tsx`, `ResultsView.test.tsx`
- Modify: `frontend/src/pages/teacher/LateAnswersPanel.tsx`, `PaperBridgePage.tsx` (nhận `examId`)
- Delete: `frontend/src/pages/teacher/ResultsAuditPage.tsx`

- [ ] **Step 1: Viết test hỏng:** chuyển các test hiện có của trang kết quả; thêm `shows one next step at a time` ("Chấm điểm", rồi "Duyệt điểm", rồi "Công bố"); `publish says students will see scores and answers`; `late answers must be settled before review`; liên kết "Phiếu giấy của buổi này". Phía máy chủ: `test_download_names_keep_vietnamese` (tên tệp tải về giữ dấu hoặc bỏ dấu thành chữ, không thành `Ki_m_tra`).
- [ ] **Step 2:** chạy — Expected: FAIL.
- [ ] **Step 3: Viết màn hình.** Phần sửa đáp án và chấm lại giữ nguyên lời gọi API và bắt buộc lý do. Kiểm tra chuỗi nhật ký chuyển sang Cài đặt.
- [ ] **Step 4:** chạy lại cùng `backend/tests/test_p5_results_and_security.py` — Expected: PASS.
- [ ] **Step 5: Commit** `feat(ui): ket qua nam trong buoi thi`.

### Task 10: Mục Đề và Cài đặt

**Files:**
- Create: `frontend/src/pages/teacher/sets/SetListPage.tsx`, `SetPage.tsx`, `ImportReview.tsx`, `sets.test.tsx`; `frontend/src/pages/teacher/settings/SettingsPage.tsx`, `settings.test.tsx`
- Delete: `QuestionBankPage.tsx`, `SettingsBackupPage.tsx`, `LanHelpPage.tsx` (nội dung chuyển vào các trang trên)

- [ ] **Step 1: Viết test hỏng:** `import then approve gives one set with the file name`; `questions without a key stay in the review list`; `rename, reorder, remove, hide`; Cài đặt có năm phần: Sao lưu, Mạng Wi-Fi, Ngưỡng mất kết nối, Nhật ký, Phiên bản; `picking another network address updates the QR address`.
- [ ] **Step 2:** chạy — Expected: FAIL.
- [ ] **Step 3: Viết trang.** Đổi thứ tự bằng nút lên/xuống, dùng được bằng bàn phím. Trợ giúp tường lửa hiện theo hệ điều hành đang chạy (`get_firewall_guide` hiện chỉ nói về Windows).
- [ ] **Step 4:** chạy lại — Expected: PASS.
- [ ] **Step 5: Commit** `feat(ui): muc De va Cai dat`.

### Task 11: Dọn chữ, tài liệu, đi thử

**Files:**
- Modify: `frontend/src/lib/wording.test.ts` (quét toàn bộ), `frontend/src/pages/student/StudentJoinShell.tsx`, `StudentExamPage.tsx` (giờ nộp dùng `formatWhen`), `docs/TEACHER_QUICKSTART.md`, `UI_SPEC.md`, `DECISIONS.md` (ADR-019 "Đề là danh sách câu có thứ tự; bốn mục"), `TASKS.md`, `CHANGELOG.md`, `memory-bank/*`

- [ ] **Step 1: Viết test hỏng** `shows the submit time in local form` cho hai trang học sinh; mở `wording.test.ts` ra toàn bộ `pages/teacher`.
- [ ] **Step 2:** chạy — Expected: FAIL, liệt kê chữ còn sót.
- [ ] **Step 3: Sửa** tới khi xanh.
- [ ] **Step 4:** `tools/verify.sh` — Expected: `ALL CHECKS PASSED`.
- [ ] **Step 5: Đi thử trong app Mac** với lớp giả 45 em, cửa sổ 1280×820 và 900×600: nhập đề, tạo buổi thi, phòng chờ, chiếu QR, thi, cộng giờ, đóng phòng, chấm, công bố. Ghi từng bước đạt hay không vào `memory-bank/progress.md`.
- [ ] **Step 6: Commit** `docs: giao dien giao vien (ADR-019)`.

**Xong khi:** người dùng tự đi trọn một buổi thi trong app mà không cần hỏi.
