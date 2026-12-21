# Đợt 3 "Vào phòng bằng tên" Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Học sinh quét QR, chạm tên mình, xác nhận và vào phòng chờ mà không gõ gì; giáo viên thấy ngay những trường hợp cần xem.

**Architecture:** Bỏ mã mời cá nhân. Cổng học sinh có thêm một đường dẫn trả danh sách tên của phòng đang mở và một đường dẫn trả lại tên. Vào phòng chỉ cần `student_id` và khóa trình duyệt. Một tên chỉ có một máy giữ (bản ghi `device_bindings` đang hiệu lực). Những trường hợp bất thường được đánh dấu vào cột mới `attempts.join_flags`; "Cho cả lớp vào" bỏ qua các em có dấu. QR của từng phòng chứa địa chỉ và mã phòng.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, Alembic (thêm migration `0010`), React 18 + Vite, vitest, pytest. Không thêm thư viện.

**Spec:** `docs/superpowers/specs/2026-12-20-examguard-remaster-design.md`, mục 5 (Học sinh vào phòng), mục 9 (Dữ liệu và nâng cấp), dòng "3. Vào phòng bằng tên" ở mục 11.

**Nhánh:** `feat/v03-join-by-name`, tách từ `feat/v02-app-mac` (`38f4320`), vì đợt 3 dựa vào cổng học sinh và gói web học sinh của đợt 2. Đợt 2 còn Task 9 và bước soát độc lập; nếu đợt 2 đổi thêm, nhánh này được rebase lên.

## Global Constraints

- Trong giờ thi không cần Internet. Không thêm thư viện Python hay npm.
- Giữ mọi bảo đảm của đợt 1 và 2: ACK sau commit, `EXAM_WRITE_LOCK` cho mọi thao tác ghi liên quan tới bài làm, cổng học sinh chỉ có đường dẫn trong `STUDENT_ROUTES`, không lộ đáp án hay điểm trước khi công bố.
- Danh sách tên chỉ trả về khi phòng ở `WAITING` hoặc `RUNNING`, và chỉ gồm: `student_id`, `full_name`, `roster_code` (chỉ khi có em khác cùng họ tên trong lớp, ngược lại `null`), `taken` (đã có máy giữ). Không trả ngày sinh, ghi chú hay trường nào khác.
- Một tên chỉ có một máy giữ. Máy giữ là bản ghi `DeviceBinding` có `revoked_at IS NULL` của bài làm đó.
- `join_flags` là danh sách chuỗi, chỉ gồm `NAME_CONTESTED`, `SECOND_NAME`, `LATE_JOIN`, không trùng lặp. Không bao giờ trả `join_flags` qua cổng học sinh.
- Schema: chỉ thêm cột `attempts.join_flags` (JSON, `server_default '[]'`, không null). Migration `0010` cũng xóa trắng `student_invites.invite_code` (bản mã dạng đọc được); `code_hash` và các dòng cũ giữ nguyên. `upgrade_to_head` đã sao lưu trước khi nâng cấp; migration có `downgrade` bỏ cột và đã được thử.
- Không phát mã mời mới. Bảng `student_invites` giữ nguyên, không còn được ghi.
- App không khẳng định đã xác minh danh tính. Không lời nhắn nào nói hay ngụ ý học sinh gian lận.
- Giao diện giáo viên chỉ sửa đúng phần phòng chờ cần cho đợt này; sắp xếp lại toàn bộ để đợt 4.
- Chữ giao diện tiếng Việt, tên trong code tiếng Anh.

### Lời nhắn cố định

| Chỗ | Nội dung |
|---|---|
| Ô mã phòng (khi mở bằng địa chỉ ngắn) | Nhãn "Mã phòng", gợi ý "6 ký tự trên màn hình của thầy/cô" |
| Không thấy phòng | "Không tìm thấy phòng thi đang mở với mã này." |
| Ô tìm tên | "Tìm tên…" |
| Không thấy tên | "Không thấy tên em? Hãy báo thầy/cô." |
| Tên đã có máy giữ (trong danh sách) | nhãn "Đã vào", không chạm được |
| Xác nhận | "Em là {họ tên}?", nút "Đúng, vào phòng", liên kết "Không phải, chọn lại" |
| Máy khác chọn cùng tên (409) | "Tên này đã có máy khác chọn. Hãy báo thầy/cô để được kiểm tra." |
| Chờ duyệt | "Chờ thầy/cô cho vào lớp", liên kết "Em chọn nhầm tên" |
| Trả lại tên sau khi đã được cho vào (409) | "Thầy/cô đã cho em vào phòng, nên chỉ thầy/cô đổi được tên." |
| Quét lại QR trên cùng máy | "Em đang làm bài {tên bài}.", nút "Tiếp tục làm bài" |
| Mục của giáo viên | Tiêu đề "Cần xem". `NAME_CONTESTED` → "Có máy khác chọn tên này"; `SECOND_NAME` → "Máy này đã chọn một tên khác"; `LATE_JOIN` → "Vào khi đang thi". Nút "Cho vào" và "Đã xem" |
| Sau "Cho cả lớp vào" | "Đã cho {n} em vào. {k} em trong mục Cần xem cần duyệt riêng." (bỏ câu sau khi k = 0) |
| Gỡ tên sau khi đã cho vào | nút "Gỡ tên khỏi máy này", vẫn bắt nhập lý do như "đặt lại thiết bị" hiện tại |

## Review Focus

1. Hai máy chạm cùng một tên gần như cùng lúc, kể cả khi tên đó vừa được trả lại: đúng một máy giữ tên, máy kia nhận 409 và bài làm được đánh `NAME_CONTESTED`. Test ở Task 3 (`test_two_phones_same_name_race`).
2. Học sinh trả lại tên đúng lúc giáo viên bấm duyệt: hoặc trả lại thành công và bài vẫn chờ, hoặc nhận 409; không bao giờ bài đã duyệt mà không còn máy giữ do học sinh tự gỡ. Test ở Task 4 (`test_release_after_approval_refused`).
3. Dò mã phòng để lấy danh sách tên: bị giới hạn bởi `join_rate_limiter` theo IP; phòng đã đóng, hủy hay lưu trữ trả 404. Test ở Task 2.
4. iPhone chế độ riêng tư hoặc bị xóa dữ liệu trang: khóa trình duyệt mất, quét lại thì bị coi là máy khác. Kết quả mong đợi: lời nhắn 409 ở trên và mục "Cần xem" của giáo viên, giáo viên gỡ tên khỏi máy cũ. Test ở Task 3 (`test_lost_browser_key_is_flagged_not_locked`).
5. Học sinh bị lưu trữ hoặc rời lớp sau khi phòng đã mở: không có trong danh sách tên và vào bằng `student_id` cũ thì nhận 403. Test ở Task 2 và Task 3.

---

### Task 1: Cột `join_flags` và xóa trắng mã mời cũ

**Files:**
- Create: `backend/alembic/versions/0010_join_by_name.py`
- Modify: `backend/app/db/models.py` (`Attempt.join_flags`)
- Test: `backend/tests/test_v03_join_by_name.py`

**Interfaces:**
- Produces: `Attempt.join_flags: Mapped[list[str]]` (SQLAlchemy `JSON`, mặc định `[]`). Ghi bằng cách gán danh sách mới, không sửa tại chỗ.

- [ ] **Step 1: Viết test hỏng**
  - `test_migration_0010_wipes_plaintext_invites`: tạo DB ở revision `0009`, chèn một `student_invites` có `invite_code="ABC123"` và một `attempts`; chạy `upgrade_to_head`; kiểm `invite_code IS NULL`, `code_hash` không đổi, `attempts.join_flags == []`, và tệp sao lưu `pre_migrate` có chứa dòng mời cũ với `invite_code="ABC123"`.
  - `test_migration_0010_downgrade`: từ head hạ về `0009` thì bảng `attempts` không còn cột `join_flags` và dữ liệu khác còn nguyên.
- [ ] **Step 2: Chạy** `backend/.venv/bin/python -m pytest backend/tests/test_v03_join_by_name.py -q`. Expected: FAIL (không có revision `0010`).
- [ ] **Step 3: Viết migration và cột model.** `down_revision` là revision của `0009_no_lost_answers.py`. Dùng `batch_alter_table` như các migration trước.
- [ ] **Step 4: Chạy lại.** Expected: PASS. Chạy cả `backend/tests` để chắc migration không làm hỏng test cũ.
- [ ] **Step 5: Commit** `feat(db): cot join_flags, xoa trang ma moi cu`.

### Task 2: Danh sách tên của phòng

**Files:**
- Modify: `backend/app/services/room_service.py`, `backend/app/api/rooms.py`, `backend/app/student_app.py` (thêm vào `STUDENT_ROUTES`)
- Test: `backend/tests/test_v03_join_by_name.py`

**Interfaces:**
- Produces: `list_room_names(db: Session, *, room_code: str) -> RoomNamesDTO`; `GET /api/v1/room/{room_code}/names` → `{"room_code", "exam_title", "class_name", "exam_status", "names": [{"student_id", "full_name", "roster_code": str | None, "taken": bool}]}`, xếp theo tên rồi `roster_code`.

- [ ] **Step 1: Viết test hỏng** (gọi qua `room.phone`, tức cổng học sinh):
  - `test_names_only_for_open_room`: phòng `WAITING` và `RUNNING` trả 200; `CLOSED`, `CANCELLED`, mã sai trả 404 với lời nhắn "Không tìm thấy phòng thi đang mở với mã này.".
  - `test_names_fields_are_minimal`: mỗi mục có đúng bốn khóa trên; `roster_code` là `null` trừ hai em cùng họ tên; không có chuỗi `join_flags`, `answer`, `score` trong thân phản hồi.
  - `test_names_mark_taken`: sau khi một em vào phòng thì `taken` của em đó là `true`; sau khi giáo viên gỡ máy thì `false`.
  - `test_names_skip_archived_and_left_students`.
  - `test_names_rate_limited`: dò liên tiếp quá ngưỡng của `join_rate_limiter` từ một IP thì nhận 429.
  - Bổ sung `("GET", "/api/v1/room/{room_code}/names")` vào danh sách mong đợi của `test_student_port_only_has_student_routes`.
- [ ] **Step 2: Chạy.** Expected: FAIL 404 (chưa có đường dẫn).
- [ ] **Step 3: Cài đặt.** Dùng `join_rate_limiter` với khóa `"{ip}:names"`, chỉ ghi lượt khi mã phòng không tìm thấy (404). Như vậy dò mã bị chặn, còn học sinh tải lại danh sách của phòng đúng thì không bị chặn.
- [ ] **Step 4: Chạy lại.** Expected: PASS.
- [ ] **Step 5: Commit** `feat(join): danh sach ten cua phong dang mo`.

### Task 3: Vào phòng bằng tên

**Files:**
- Modify: `backend/app/services/room_service.py` (`join_exam_room`, `create_waiting_room_session`), `backend/app/api/rooms.py` (`JoinRoomRequest`, bỏ `GET /rooms/{exam_id}/invites`), `backend/app/api/exams.py` (phản hồi mở phòng chờ không còn `invites`), `backend/tests/conftest.py` (helper vào phòng), các test p0–p7 đang dùng `invite_code`, `tools/load_test.py`
- Test: `backend/tests/test_v03_join_by_name.py`

**Interfaces:**
- Consumes: `Attempt.join_flags` (Task 1).
- Produces: `POST /api/v1/room/{room_code}/join` thân `{"student_id": str, "browser_key": str}`; `join_exam_room(db, *, room_code, student_id, browser_key, user_agent, server_secret) -> JoinRoomResult`; hằng `JOIN_FLAG_NAME_CONTESTED`, `JOIN_FLAG_SECOND_NAME`, `JOIN_FLAG_LATE_JOIN` trong `room_service`; `create_waiting_room_session(...) -> Exam` (không còn danh sách mã). Helper test `room.join(student, browser_key=None)`.

- [ ] **Step 1: Viết test hỏng:**
  - `test_join_by_name_without_code`: vào bằng `student_id` + khóa trình duyệt thì bài ở `PENDING_APPROVAL`, `join_flags == []`.
  - `test_same_device_rejoins`: cùng khóa vào lại (quét QR lần nữa) nhận token mới cho cùng bài, không thêm dấu.
  - `test_second_device_refused_and_flagged`: máy khác chọn cùng tên nhận 409 đúng lời nhắn; bài đang giữ có `NAME_CONTESTED`; có nhật ký `DUPLICATE_ATTEMPT_BLOCKED`.
  - `test_two_phones_same_name_race`: hai luồng cùng vào một tên bằng hai khóa khác nhau; đúng một 200, một 409; chỉ có một `DeviceBinding` hiệu lực. Lặp lại sau khi tên vừa được trả lại.
  - `test_device_claiming_second_name_is_flagged`: một khóa vào tên A rồi tên B thì cả hai vào được, bài B có `SECOND_NAME`.
  - `test_late_join_flagged`: vào khi phòng `RUNNING` thì có `LATE_JOIN`.
  - `test_lost_browser_key_is_flagged_not_locked`: em đã được duyệt, vào lại bằng khóa mới thì nhận 409, bài vẫn ở trạng thái cũ, có `NAME_CONTESTED`; giáo viên gỡ máy rồi khóa mới vào được.
  - `test_student_left_class_refused`: 403.
  - `test_open_waiting_issues_no_codes`: mở phòng chờ không tạo dòng `student_invites` nào.
- [ ] **Step 2: Chạy.** Expected: FAIL (thân yêu cầu cũ đòi `roster_code` và `invite_code`).
- [ ] **Step 3: Cài đặt.** Toàn bộ `join_exam_room` chạy trong `EXAM_WRITE_LOCK`. Bỏ phần sinh mã trong `create_waiting_room_session` và kiểm mã trong `join_exam_room`; giữ nguyên ba nhánh hiện có (cùng máy, máy khác, gắn lại sau khi bị gỡ) và thêm dấu theo quy tắc. Ghi nhật ký `JOIN_FLAGGED` mỗi lần thêm dấu. Sửa helper trong `conftest.py`, các test cũ và `tools/load_test.py` sang thân yêu cầu mới; test nào chỉ kiểm mã mời (sai mã, mã hết hạn) thì xóa và ghi tên vào ledger.
- [ ] **Step 4: Chạy** `backend/.venv/bin/python -m pytest backend/tests -q`. Expected: PASS toàn bộ.
- [ ] **Step 5: Commit** `feat(join): vao phong bang ten, mot ten mot may`.

### Task 4: Trả lại tên, "Đã xem", "Cho cả lớp vào", liên kết QR

**Files:**
- Modify: `backend/app/services/room_service.py`, `backend/app/api/rooms.py`, `backend/app/services/monitoring_service.py` (snapshot), `backend/app/student_app.py`
- Test: `backend/tests/test_v03_join_by_name.py`

**Interfaces:**
- Produces:
  - `POST /api/v1/attempts/{attempt_id}/release` (token học sinh) → 200 `{"status": "released"}`; `release_attempt_name(db, *, attempt_id: str, session_id: str) -> None`. Thêm vào `STUDENT_ROUTES`.
  - `POST /api/v1/rooms/{exam_id}/attempts/{attempt_id}/dismiss-review` (giáo viên) → xóa `join_flags`, ghi nhật ký `JOIN_REVIEW_DISMISSED`.
  - `approve_attempt` xóa `join_flags`; `approve_all_pending(...) -> tuple[int, int]` (đã cho vào, bỏ qua vì có dấu); `POST /rooms/{exam_id}/approve-all` → `{"approved_count", "skipped_count"}`.
  - `GET /api/v1/rooms/{exam_id}/join-link` (giáo viên) → `{"room_code", "url": "http://<ip>:<cổng học sinh>/join?room=<mã>", "short_url": "http://<ip>:<cổng học sinh>", "qr_svg"}`; IP chọn đúng như `/system/network`.
  - Mỗi mục `entries` trong snapshot giám sát có thêm `join_flags: list[str]`; `summary` có thêm `review_count`.

- [ ] **Step 1: Viết test hỏng:**
  - `test_release_before_approval`: trả lại tên thì `DeviceBinding` bị thu hồi, bài vẫn `PENDING_APPROVAL`, danh sách tên báo `taken=false`, token cũ bị từ chối; máy khác vào được tên đó.
  - `test_release_after_approval_refused`: sau khi giáo viên cho vào thì 409 đúng lời nhắn, máy vẫn giữ tên.
  - `test_approve_all_skips_flagged`: ba em chờ, một em có dấu thì kết quả `(2, 1)`; cho vào riêng em có dấu thì dấu được xóa.
  - `test_dismiss_review_clears_flags` và có nhật ký.
  - `test_join_link_contains_room_code`: `url` kết thúc bằng `/join?room=<mã>`, cổng là cổng học sinh; gọi từ cổng học sinh thì 404.
  - `test_snapshot_has_join_flags`.
  - `test_nothing_leaks_on_student_port_before_publishing` vẫn đạt với hai đường dẫn mới.
- [ ] **Step 2: Chạy.** Expected: FAIL.
- [ ] **Step 3: Cài đặt.** Trả lại tên và duyệt cùng chạy trong `EXAM_WRITE_LOCK`. Sau khi trả lại tên, đóng WebSocket của bài đó như `reset-device` đang làm và đẩy snapshot mới cho giáo viên.
- [ ] **Step 4: Chạy** toàn bộ `backend/tests`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(join): tra lai ten, can xem, lien ket QR cua phong`.

### Task 5: Màn hình học sinh

**Files:**
- Modify: `frontend/src/pages/student/StudentJoinShell.tsx`, `frontend/src/api/client.ts`
- Test: `frontend/src/App.test.tsx` (các test học sinh hiện có), test mới `frontend/src/pages/student/StudentJoin.test.tsx`

**Interfaces:**
- Consumes: các đường dẫn ở Task 2–4.
- Produces: `roomApi.names(roomCode)`, `roomApi.join(roomCode, studentId, browserKey)`, `roomApi.releaseName(attemptId)`; bỏ `roomApi.join` cũ và kiểu `IssuedInviteResponse`.

- [ ] **Step 1: Viết test hỏng** (mock `fetch` như các test hiện có):
  - mở `/join?room=ABC123` thì hiện danh sách tên, không có ô mã phòng;
  - mở `/join` thì hiện ô "Mã phòng"; nhập mã rồi hiện danh sách;
  - gõ vào "Tìm tên…" lọc theo tên không dấu (gõ "an" thấy "Nguyễn Văn An");
  - tên `taken` hiện "Đã vào" và nút bị vô hiệu;
  - chạm tên → "Em là Nguyễn Văn An?" → "Đúng, vào phòng" gửi `{student_id, browser_key}`; "Không phải, chọn lại" quay về danh sách;
  - 409 hiện đúng lời nhắn "Tên này đã có máy khác chọn…";
  - màn hình chờ có "Em chọn nhầm tên"; bấm thì gọi release và quay lại danh sách;
  - đã có bài trong máy cho cùng mã phòng thì hiện "Tiếp tục làm bài".
- [ ] **Step 2: Chạy** `cd frontend && npx vitest run src/pages/student`. Expected: FAIL.
- [ ] **Step 3: Cài đặt.** Dùng lại `getOrCreateBrowserKey`, `readItem`/`writeItem` và logic tiếp tục bài hiện có. Tìm tên không dấu bằng `normalize("NFD")` bỏ dấu và đổi "đ" thành "d". Mỗi nút có nhãn đọc được bằng trình đọc màn hình; danh sách dùng `<ul>` và `<button>`.
- [ ] **Step 4: Chạy** `npm test` và `npm run typecheck`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(student): chon ten de vao phong`.

### Task 6: Phòng chờ của giáo viên

**Files:**
- Modify: `frontend/src/pages/teacher/WaitingRoomPage.tsx`, `frontend/src/api/client.ts`
- Test: `frontend/src/pages/teacher/TeacherAlerts.test.tsx` hoặc test mới `WaitingRoomJoin.test.tsx`

**Interfaces:**
- Consumes: `join-link`, `dismiss-review`, `approve-all` mới, `join_flags` trong snapshot.
- Produces: `roomApi.joinLink(examId)`, `roomApi.dismissReview(examId, attemptId)`.

- [ ] **Step 1: Viết test hỏng:**
  - phòng `WAITING` hiện mã QR, địa chỉ ngắn và mã phòng; không còn bảng mã mời;
  - em có dấu nằm trong mục "Cần xem" với đúng câu giải thích, có nút "Cho vào" và "Đã xem";
  - "Cho cả lớp vào" hiện đúng câu thông báo với `skipped_count`;
  - em đã được cho vào có nút "Gỡ tên khỏi máy này" (dùng `reset-device` hiện có, vẫn hỏi lý do).
- [ ] **Step 2: Chạy.** Expected: FAIL.
- [ ] **Step 3: Cài đặt.** Xóa phần bảng mã mời và nút in mã. Không sắp xếp lại các phần khác của trang.
- [ ] **Step 4: Chạy** `./tools/verify.sh`. Expected: `ALL CHECKS PASSED!`.
- [ ] **Step 5: Commit** `feat(teacher): QR cua phong va muc Can xem`.

### Task 7: Tài liệu và thử thật

**Files:**
- Modify: `AGENTS.md` (điều "IDENTITY WITHOUT ACCOUNT"), `SECURITY_AND_FAIRNESS.md`, `PRODUCT_REQUIREMENTS.md` (FR-07), `DECISIONS.md` (ADR-018 thay ADR-004; ADR-017 để dành cho đợt 2), `TEACHER_QUICKSTART.md`, `README.md`, `TASKS.md`, `CHANGELOG.md`, `memory-bank/{activeContext,progress,knownIssues}.md`

- [ ] **Step 1: Sửa tài liệu.** Câu mới trong `AGENTS.md`: "**IDENTITY WITHOUT ACCOUNT:** roster identity + học sinh tự chọn tên trong phòng đang mở + một tên một máy + xác nhận của giáo viên; app không khẳng định đã xác minh danh tính; không dùng IP/MAC/fingerprint như định danh đáng tin cậy." ADR-018 ghi rõ: người dùng quyết ngày 2026-12-20; đổi lại (ai có mã phòng trong Wi-Fi lớp xem được tên); bảo vệ còn lại (giáo viên có mặt, một tên một máy, mục "Cần xem"); mã cũ bị xóa trắng sau khi sao lưu.
- [ ] **Step 2: Đo tải** `tools/load_test.py --app` với 45 máy ảo vào bằng tên. Expected: p95 vào phòng dưới 1 giây, 0 ACK mất. Ghi số thật.
- [ ] **Step 3: Thử thật** theo mục 10 của spec, bước 1 đến 5, trên Mac Intel và iPhone. Bước 1 cần hai máy: iPhone và trình duyệt trên máy khác. Bước 4 (rút nguồn laptop) do người dùng làm. Bước nào chưa thử thì ghi là chưa thử trong `memory-bank/progress.md`.
- [ ] **Step 4: Chạy** `./tools/verify.sh`. Expected: `ALL CHECKS PASSED!`.
- [ ] **Step 5: Commit** `docs: vao phong bang ten (ADR-018)`.
