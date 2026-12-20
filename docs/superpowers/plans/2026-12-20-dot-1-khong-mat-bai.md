# Đợt 1 "Không mất bài" Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Đáp án đã báo "Đã lưu" luôn có trong bài nộp, kể cả khi rớt Wi-Fi, tắt máy đột ngột hoặc giáo viên đóng phòng đúng lúc đó.

**Architecture:** Giữ FastAPI + SQLite + React. Trên máy chủ, mọi thay đổi trạng thái buổi thi và mọi lần lưu đáp án đi qua `EXAM_WRITE_LOCK`, kiểm tra điều kiện bên trong khóa. Trên điện thoại, một hàng đợi duy nhất (module thuần, không phụ thuộc React) sở hữu mọi đáp án chưa được xác nhận. Đáp án đến muộn nằm ở bảng riêng và chỉ vào điểm khi giáo viên nhận.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2, SQLite WAL, Alembic, pytest; React 18, TypeScript strict, vitest 2.

**Spec:** `docs/superpowers/specs/2026-12-20-examguard-remaster-design.md` (mục 2, 6, 9, 10, 11)

## Global Constraints

- Không thêm dependency nào, cả Python lẫn npm.
- Chạy hoàn toàn offline; không gọi ra ngoài LAN.
- Chỉ trả ACK sau khi đã commit. Máy chủ quyết định giờ, trạng thái và điểm.
- Migration chỉ thêm bảng và cột; sao lưu trước khi nâng; có downgrade đã thử. Không viết lại bản ghi, mã băm hay nhật ký cũ.
- Không phản hồi nào cho học sinh được chứa đáp án đúng, điểm, hoặc trạng thái nhận/không nhận của đáp án đến muộn trước khi công bố.
- Không câu chữ nào ngụ ý học sinh gian lận vì mất kết nối.
- Chữ hiện cho người dùng bằng tiếng Việt tự nhiên; tên code bằng tiếng Anh.
- Chỉ dùng dữ liệu giả trong test. Không đụng `ExamGuardData/` của người dùng.
- Mục tiêu p95 lưu đáp án với 45 máy ảo: dưới 1 giây.
- Giữ PIN, mã mời và cách chia trang hiện tại; chúng đổi ở các đợt sau.
- Nhánh làm việc: `feat/v02-khong-mat-bai`, tách từ `feat/macos-launcher`. Không push. Các bước commit chỉ chạy khi người dùng đã đồng ý cho commit.

## Đã kiểm tra trước khi viết plan (2026-12-20, test tạm ngoài repo)

| Điều | Kết quả |
|---|---|
| L4 | **Tái hiện được**: máy chủ trả ACK, bài nộp là `{}` |
| L6 | **Tái hiện được**: xóa phòng đã đóng trả 200, bài nộp còn 0 |
| **L7 (mới)** | Hai thao tác ghi nhật ký chồng nhau làm chuỗi băm rẽ nhánh; `verify_audit_chain` báo hỏng dù không ai sửa gì. Khóa hiện tại nhả trước khi commit |
| **L8 (mới, đọc code)** | Khi phòng đóng, `StudentExamPage` bị gỡ khỏi màn hình, nên đáp án còn trong hàng đợi không bao giờ được gửi |
| Vitest | Node 26 có sẵn `localStorage` rỗng che mất bản của jsdom. Thêm shim trong file setup: 11/11 |
| Alembic so với model | Không lệch; nâng từ rỗng mất 0,2 giây, chạy lại mất 4 ms |

L1, L2, L3, L5 vẫn chỉ mới đọc code; test hỏng được viết trong từng task.

## Quyết định của plan mà spec chưa nói

1. **Mở lại app khi đang thi thì buổi thi tự tạm dừng** tới khi giáo viên trả lời câu hỏi bù giờ. Nếu không, điện thoại thấy đồng hồ đã về 0 sẽ tự nộp trước khi giáo viên kịp bù giờ. Laptop ngủ quá 30 giây cũng xử lý như vậy.
2. Nếu giáo viên chọn không bù, thời gian từ lúc mở lại app tới lúc bấm nút vẫn được cộng, vì trong lúc đó bài đang bị dừng.
3. Một lựa chọn **đã thử gửi** không bị lựa chọn mới thay thế; nó được gửi lại với cùng khóa tới khi có trả lời, rồi mới gửi lựa chọn mới. Nhờ vậy gói tin cũ đến chậm không thể đè lên lựa chọn mới.
4. Sau khi điểm đã duyệt, đáp án đến muộn bị từ chối kèm lời giải thích.
5. Nhận hay không nhận là cho toàn bộ đáp án đến muộn của một em, không chọn từng câu.

## Review Focus

1. iPhone mở hai tab cùng một bài: hai tab không xóa đáp án đang chờ của nhau. (Task 10)
2. Học sinh tải lại trang sau khi phòng đã đóng mà máy còn đáp án chờ: đáp án vẫn được gửi và ghi là đến muộn. (Task 11)
3. Laptop gập lại giữa giờ rồi mở ra: được xử lý như bị gián đoạn, không âm thầm ăn mất giờ của lớp. (Task 8)
4. Giáo viên bấm đúp "Đóng phòng": một lần thành công, một lần 409, mỗi em đúng một bài nộp. (Task 4)
5. Nâng cơ sở dữ liệu `v0.1.1` có bài nộp thật: mã băm bài nộp và chuỗi nhật ký vẫn kiểm được. (Task 2)

## Cấu trúc tệp

| Tệp | Trách nhiệm |
|---|---|
| `tools/verify.sh` (mới) | Chạy toàn bộ kiểm tra trên macOS/Linux |
| `backend/tests/conftest.py` (mới) | Fixture `room`: buổi thi giả đang chạy |
| `backend/app/db/migrate.py` (mới) | Nơi duy nhất nâng schema |
| `backend/alembic/versions/0009_no_lost_answers.py` (mới) | Cột và bảng của đợt 1 |
| `backend/app/services/presence_memory.py` (mới) | Tín hiệu kết nối trong bộ nhớ |
| `backend/app/services/late_answer_service.py` (mới) | Lưu, liệt kê, quyết định đáp án đến muộn |
| `backend/app/services/interruption_service.py` (mới) | Phát hiện gián đoạn và đánh dấu "còn sống" |
| `frontend/src/lib/safeStorage.ts` (mới) | Bộ nhớ trình duyệt không ném lỗi |
| `frontend/src/lib/answerQueue.ts` (mới) | Hàng đợi đáp án, không phụ thuộc React |
| `frontend/src/pages/teacher/RoomAlerts.tsx`, `LateAnswersPanel.tsx` (mới) | Khối giao diện mới, để hai trang lớn không phình thêm |

---

### Task 1: Lệnh kiểm tra trên macOS và bộ nhớ trình duyệt an toàn

**Files:**
- Create: `tools/verify.sh`, `frontend/src/lib/safeStorage.ts`, `frontend/src/lib/safeStorage.test.ts`
- Modify: `frontend/src/test/setup.ts`, `frontend/src/pages/student/StudentJoinShell.tsx`

**Interfaces:**
- Produces: `safeStorage.ts` xuất `readItem(key: string): string | null`, `writeItem(key: string, value: string): boolean` (false khi không lưu được), `removeItem(key: string): void`, `listKeys(prefix: string): string[]`. Tất cả dùng `localStorage` và không bao giờ ném lỗi.

- [ ] **Step 1: Viết test hỏng** trong `safeStorage.test.ts`

```ts
it("không ném lỗi khi trình duyệt chặn bộ nhớ", () => {
  vi.stubGlobal("localStorage", undefined);
  expect(readItem("k")).toBeNull();
  expect(writeItem("k", "v")).toBe(false);
  expect(listKeys("k")).toEqual([]);
});
it("báo false khi bộ nhớ đầy", () => {
  vi.spyOn(localStorage, "setItem").mockImplementation(() => { throw new DOMException("full", "QuotaExceededError"); });
  expect(writeItem("k", "v")).toBe(false);
});
```

- [ ] **Step 2: Chạy** `cd frontend && npx vitest run`. Kỳ vọng: test mới lỗi vì chưa có module; `App.test.tsx` lỗi `getItem` như hiện trạng.
- [ ] **Step 3: Thêm shim vào `setup.ts`**: chỉ khi `globalThis.localStorage` là undefined, dùng `Object.defineProperty` gắn một `Storage` dựa trên `Map`, có đủ `length`, `key`, `getItem`, `setItem`, `removeItem`, `clear`. Thêm `afterEach` xóa `localStorage` và gọi `vi.unstubAllGlobals()`.
- [ ] **Step 4: Viết `safeStorage.ts`**; đổi `getOrCreateBrowserKey` sang dùng nó. Không lưu được thì giữ khóa trong biến module, để cùng một lần mở trang luôn dùng một khóa.
- [ ] **Step 5: Viết `tools/verify.sh`** với `set -euo pipefail`, tự tìm gốc repo từ vị trí script, dừng ở lỗi đầu tiên và in tên bước. Thứ tự: frontend lint, typecheck, test, build; rồi ruff (`app tests`), mypy, pytest. Build đứng trước pytest vì pytest đọc `frontend/dist`. `chmod +x`.
- [ ] **Step 6: Chạy** `./tools/verify.sh`. Kỳ vọng: pytest 35/35, vitest 13/13, dòng cuối `ALL CHECKS PASSED!`.
- [ ] **Step 7: Commit** `test: them verify.sh cho macOS va bo nho trinh duyet an toan`

---

### Task 2: Schema chỉ do Alembic quản lý, migration 0009

**Files:**
- Create: `backend/app/db/migrate.py`, `backend/alembic/versions/0009_no_lost_answers.py`, `backend/tests/conftest.py`, `backend/tests/test_v02_schema.py`
- Modify: `backend/app/db/models.py`, `backend/app/main.py` (bỏ `Base.metadata.create_all`), `desktop/launcher.py` (`run_safe_migrations` gọi hàm mới), `backend/app/services/backup_service.py`

**Interfaces:**
- Produces:
  - `upgrade_to_head(settings: Settings) -> Path | None` trong `migrate.py`: trả đường dẫn bản sao lưu nếu đã nâng một DB có sẵn, ngược lại `None`.
  - Cột mới trên `Exam`, đều `DateTime(timezone=True)` và nullable: `archived_at`, `last_alive_at`, `interrupted_from`, `interrupted_at`.
  - Model `LateAnswer`, bảng `late_answers`: `id` (String 36), `exam_id`, `attempt_id`, `question_version_id` (khóa ngoại, có index), `selected_option_ids_json`, `idempotency_key` (String 100), `client_timestamp` (String 64, nullable), `received_at`, `reason` (String 32: `AFTER_DEADLINE` | `EXAM_CLOSED`), `decision` (String 16, mặc định `PENDING`; `ACCEPTED` | `REJECTED`), `decided_by`, `decided_at`, `decision_reason` (String 300), ba cột cuối nullable. Unique `(attempt_id, idempotency_key)` tên `uq_late_attempt_idempotency`.
  - Fixture pytest `room` trả `Room`: `app`, `client`, `headers` (giáo viên), `exam_id`, `students: list[StudentSession]` (2 em). `StudentSession`: `attempt_id`, `headers`, `principal: StudentPrincipal`, `questions` (từ `/attempts/me/paper`). Buổi thi 3 câu, 900 giây, `RUNNING`.
  - Hàm của `Room`: `save(s, q=0, opt=0, key=None) -> Response`; `set_deadline(seconds_from_now: float) -> None` (ghi thẳng DB); `reopen() -> None` (đóng `TestClient`, mở app mới trên cùng thư mục, thay `app` và `client`).

- [ ] **Step 1: Viết `conftest.py`**, theo cách dựng dữ liệu trong `test_p4_monitoring.py::_setup_running_exam_with_two_students`. Không đổi các file test cũ sang fixture này.
- [ ] **Step 2: Viết test hỏng** trong `test_v02_schema.py`
  - `test_models_match_migrations`: sau `upgrade_to_head`, `alembic.autogenerate.compare_metadata(...) == []`.
  - `test_app_startup_uses_alembic`: chỉ khởi động `create_app`; bảng `alembic_version` chứa `0009_no_lost_answers`.
  - `test_upgrade_v011_keeps_hashes`: nâng DB tới `0008_student_invite_plaintext_code`, chèn bằng SQL một bài nộp có `snapshot_hash` đúng và hai dòng nhật ký nối chuỗi hợp lệ, gọi `upgrade_to_head`. Kiểm: hàm trả về file sao lưu tồn tại; sha256 của `answer_snapshot_json` vẫn bằng `snapshot_hash`; `verify_audit_chain(db) == (True, 2)`; hạ về `0008` rồi nâng lại vẫn đúng như trên.
  - `test_no_backup_when_current`: gọi lần hai trả `None`, thư mục `backups` không có thêm file.
  - `test_restore_v011_backup`: tạo bản sao lưu từ DB ở `0008`, khôi phục, mở app, `GET /api/v1/exams` trả 200.
  - `test_unversioned_db_is_refused`: DB có bảng `exams` nhưng không có `alembic_version` thì ném `RuntimeError`, file DB không đổi một byte.
- [ ] **Step 3: Chạy** `cd backend && .venv/bin/python -m pytest tests/test_v02_schema.py -v`. Kỳ vọng: FAIL vì chưa có `app.db.migrate`.
- [ ] **Step 4: Thêm model và migration.** `downgrade` xóa bảng và các cột bằng `batch_alter_table`.
- [ ] **Step 5: Viết `upgrade_to_head`.** Thư mục `alembic` lấy từ `sys._MEIPASS` khi đóng gói, ngược lại là `backend/alembic`. Tạo `Config()` không kèm file ini, để Alembic không ghi đè cấu hình log của app. So phiên bản hiện tại với head; chỉ gọi `backup_sqlite_file` khi DB đã có và khác head. Lỗi DB không có dấu phiên bản: "Cơ sở dữ liệu không có thông tin phiên bản nên không thể nâng cấp an toàn. Dữ liệu chưa bị thay đổi."
- [ ] **Step 6: Nối vào app:** gọi trong `lifespan` trước khi tạo engine; `restore_backup_archive` gọi sau khi chép DB. Thêm `late_answers` vào `_collect_record_counts`.
- [ ] **Step 7: Chạy** toàn bộ pytest. Kỳ vọng: đạt hết.
- [ ] **Step 8: Commit** `feat(db): chi dung Alembic, them migration 0009`

---

### Task 3: Nhật ký không rẽ nhánh (L7) và ghi chắc xuống đĩa (L5)

**Files:**
- Create: `backend/app/services/presence_memory.py`, `backend/tests/test_v02_durability.py`
- Modify: `backend/app/services/audit_service.py`, `backend/app/db/locks.py`, `backend/app/db/session.py`, `backend/app/services/monitoring_service.py`, `backend/app/main.py`, `backend/tests/test_p4_monitoring.py`

**Interfaces:**
- Produces: đối tượng `PRESENCE` trong `presence_memory.py`, tự có khóa riêng: `record(attempt_id: str, ts: datetime) -> None`, `last(attempt_id: str) -> datetime | None`, `drain() -> dict[str, datetime]` (lấy những tín hiệu mới từ lần drain trước; `last` vẫn trả giá trị cũ), `clear() -> None`.
- Produces: `flush_presence(db: Session) -> int` trong `monitoring_service.py`.

- [ ] **Step 1: Viết test hỏng**
  - `test_concurrent_audit_events_keep_one_chain`: phiên 1 gọi `record_audit_event`, chưa commit; luồng 2 ghi sự kiện rồi commit; phiên 1 ghi thêm một sự kiện nữa rồi commit. Cả hai không lỗi, `verify_audit_chain(db) == (True, 3)`.
  - `test_pragmas`: `PRAGMA synchronous` bằng 2; trên macOS `PRAGMA fullfsync` bằng 1.
  - `test_steady_heartbeat_does_not_write`: đếm sự kiện `commit` của engine; 10 heartbeat liên tiếp khi `presence_state` đã là `ACTIVE` tạo 0 commit.
  - `test_flush_presence_persists`: sau `flush_presence`, `Attempt.last_heartbeat_at` trong DB khớp lần heartbeat cuối.
  - `test_reconnect_is_written_immediately`: em đang `DISCONNECTED` gửi heartbeat thì DB có `ACTIVE`, `reconnect_count` tăng 1, không cần flush.
- [ ] **Step 2: Chạy** file test. Kỳ vọng: cả năm FAIL.
- [ ] **Step 3: Sửa `record_audit_event`.** Trước khi đọc sự kiện cuối, nếu kết nối chưa ở trong giao dịch (`dbapi_connection.in_transaction` là False) thì chạy `BEGIN IMMEDIATE` qua `db.connection().exec_driver_sql(...)`. Khóa ghi của SQLite được giữ tới lúc commit, nên không ai đọc được đuôi chuỗi cũ. Xóa `AUDIT_WRITE_LOCK`: giữ lại nó sẽ gây kẹt khi một phiên ghi hai sự kiện. Ghi trong `locks.py`: phải lấy `EXAM_WRITE_LOCK` trước lệnh ghi đầu tiên của giao dịch.
- [ ] **Step 4: Sửa PRAGMA:** `synchronous=FULL`; khi `sys.platform == "darwin"` thêm `fullfsync=ON`.
- [ ] **Step 5: Đưa heartbeat vào bộ nhớ.** `record_student_heartbeat` luôn gọi `PRESENCE.record`, và chỉ lấy khóa, ghi DB khi trạng thái thay đổi. `evaluate_room_presence` và `get_room_monitoring_snapshot` dùng mốc mới hơn giữa DB và `PRESENCE`. Vòng lặp trong `main.py` flush mỗi 10 giây và một lần khi tắt; gọi `PRESENCE.clear()` lúc khởi động.
- [ ] **Step 6: Sửa `test_p4_monitoring.py`**: test ngưỡng kết nối đẩy `now=` về tương lai, thay cho lùi `last_heartbeat_at` trong DB. Giữ nguyên mọi assert.
- [ ] **Step 7: Chạy** toàn bộ pytest. Kỳ vọng: đạt hết.
- [ ] **Step 8: Commit** `fix(db): nhat ky khong re nhanh, ghi chac xuong dia, heartbeat trong bo nho`

---

### Task 4: Lưu đáp án và đổi trạng thái không chồng nhau (L4)

**Files:**
- Create: `backend/app/core/errors.py`, `backend/tests/test_v02_state_lock.py`
- Modify: `backend/app/services/exam_service.py`, `backend/app/services/answer_service.py`

**Interfaces:**
- Produces: `student_error(status_code: int, code: str, detail: str) -> HTTPException`. Mã nằm ở header `X-ExamGuard-Code`; `detail` vẫn là chuỗi như cũ.
- Produces các mã: `EXAM_PAUSED` 409, `EXAM_NOT_RUNNING` 409, `EXAM_REVIEWED` 409, `ATTEMPT_SUBMITTED` 409, `ATTEMPT_LOCKED` 403, `ATTEMPT_ENDED` 403, `NOT_APPROVED` 403.

- [ ] **Step 1: Viết test hỏng**

```python
def test_ack_during_close_is_never_lost(room, monkeypatch):
    s = room.students[0]
    qv = s.questions[0]["question_version_id"]
    original = exam_service._build_canonical_answers_for_attempt
    responses = []
    saver = threading.Thread(target=lambda: responses.append(room.save(s)))

    def save_in_the_gap(db, attempt_id):
        answers = original(db, attempt_id)
        if attempt_id == s.attempt_id:
            saver.start()
            saver.join(timeout=1.0)
        return answers

    monkeypatch.setattr(exam_service, "_build_canonical_answers_for_attempt", save_in_the_gap)
    with room.app.state.session_factory() as db:
        exam_service.close_exam_session(db, exam_id=room.exam_id, reason="hết giờ", teacher_id=1)
    saver.join(timeout=10)
    snapshot = load_snapshot(room, s)  # helper trong file test: đọc answer_snapshot_json
    assert responses[0].json().get("status") != "saved" or qv in snapshot
```

  - `test_double_close_gives_one_submission_each`: hai luồng cùng gọi `/close`, tập mã trả về là `{200, 409}`, mỗi em đúng một `Submission`.
  - `test_pause_between_check_and_write`: một luồng giữ `EXAM_WRITE_LOCK` và đặt tạm dừng trong lúc `save` đang chờ khóa; `save` trả 409, header `EXAM_PAUSED`, không có `AnswerRevision` mới.
  - `test_error_codes`: tạm dừng, bị khóa, đã tự nộp, đã hủy phòng lần lượt trả đúng mã ở trên.
- [ ] **Step 2: Chạy** file test. Kỳ vọng: FAIL.
- [ ] **Step 3: Bọc** toàn bộ thân `start_`, `pause_`, `resume_`, `close_`, `cancel_exam_session` trong `with EXAM_WRITE_LOCK:`; dòng đầu trong khóa là `db.expire_all()`, rồi đọc lại `Exam`.
- [ ] **Step 4: Chuyển mọi kiểm tra trạng thái, tạm dừng và hạn giờ của `save_answer_revision` và `submit_student_attempt` vào trong khóa**, sau khi đọc lại `Attempt` và `Exam`. Kiểm tra câu hỏi và phương án hợp lệ để ngoài khóa. Thứ tự trong khóa: khóa trùng, trạng thái bài, trạng thái phòng, tạm dừng, hạn giờ.
- [ ] **Step 5: Chạy** toàn bộ pytest. Kỳ vọng: đạt hết.
- [ ] **Step 6: Commit** `fix(exam): dong phong va luu dap an dung chung khoa ghi`

---

### Task 5: Nhận và giữ riêng đáp án đến muộn (C2, phần máy chủ)

**Files:**
- Create: `backend/app/services/late_answer_service.py`, `backend/tests/test_v02_late_answers.py`
- Modify: `backend/app/services/answer_service.py`, `backend/app/api/exams.py`, `backend/app/services/grading_service.py` (`_status_label_vi`), `backend/tests/test_p3_exam_engine.py`

**Interfaces:**
- Consumes: `student_error` (Task 4), `LateAnswer` và fixture `room` (Task 2).
- Produces:
  - `store_late_answer(db, *, attempt: Attempt, exam: Exam, question_version_id: str, selected_option_ids: list[str], idempotency_key: str, client_timestamp: str | None, reason: str, now: datetime) -> LateAnswer`: gọi khi đang giữ khóa, tự commit, gửi lại cùng khóa thì trả bản đã có.
  - `AnswerAckResult.late: bool = False`. API trả `status: "late"` thay cho `"saved"`; với đáp án muộn, `server_revision` là `attempt.latest_revision`, không tăng.
  - `POST /attempts/{id}/submit` nhận body tùy chọn `{"trigger": "student" | "deadline"}`, mặc định `student`. `deadline` tạo `submission_mode="deadline_auto"`, và trả 409 mã `TIME_REMAINING` nếu em đó còn giờ hoặc phòng đang tạm dừng.

Đáp án là **đến muộn** khi đã qua hạn riêng của em (gồm `extra_time_s` và 5 giây dung sai hiện có) hoặc phòng đã `CLOSED`, và bài chưa nộp hoặc có `submission_mode` là `teacher_close_auto` hay `deadline_auto`. Em tự bấm nộp thì nhận `ATTEMPT_SUBMITTED`. Phòng `REVIEWED` hoặc `PUBLISHED` thì nhận `EXAM_REVIEWED`: "Kết quả đã được duyệt nên máy chủ không nhận thêm đáp án. Em hãy báo giáo viên."

- [ ] **Step 1: Viết test hỏng**
  - `test_after_deadline_is_stored_apart`: `set_deadline(-60)`, lưu trả 200 `status == "late"`; `AnswerRevision` không thêm; một `LateAnswer` với `AFTER_DEADLINE`, `PENDING`.
  - `test_after_close_is_stored_apart`: lý do `EXAM_CLOSED`; `answer_snapshot_json` và `snapshot_hash` của bài nộp không đổi.
  - `test_replay_of_acked_answer_after_close_is_saved`: khóa đã ACK trước khi đóng, gửi lại sau khi đóng trả `saved`, `duplicate == True`, không tạo `LateAnswer`.
  - `test_late_replay_is_idempotent`: gửi hai lần cùng khóa, một dòng.
  - `test_extra_time_is_respected`: hạn chung đã qua, em có `extra_time_s=300` vẫn nhận `saved`; em kia nhận `late`.
  - `test_self_submitted_cannot_add_late`, `test_reviewed_exam_refuses_late`: đúng mã lỗi.
  - `test_deadline_submit_refused_while_time_remains`: 409 `TIME_REMAINING`, không có bài nộp; sau `set_deadline(-1)` trả 200, `deadline_auto`.
- [ ] **Step 2: Chạy** file test. Kỳ vọng: FAIL.
- [ ] **Step 3: Viết service, nối vào `save_answer_revision` và API.** Thêm nhãn "Tự nộp khi hết giờ" cho `deadline_auto`.
- [ ] **Step 4: Sửa `test_p3_exam_engine.py` dòng 311–329**: đáp án quá hạn nay trả 200 `late`; thêm assert rằng số `AnswerRevision` không đổi.
- [ ] **Step 5: Chạy** toàn bộ pytest. Kỳ vọng: đạt hết.
- [ ] **Step 6: Commit** `feat(exam): giu rieng dap an den muon`

---

### Task 6: Giáo viên nhận hoặc không nhận đáp án đến muộn

**Files:**
- Modify: `backend/app/services/late_answer_service.py`, `backend/app/services/grading_service.py`, `backend/app/api/results.py`
- Test: `backend/tests/test_v02_late_answers.py`

**Interfaces:**
- Produces:
  - `accepted_late_answers(db, attempt_id: str) -> dict[str, list[str]]`: mỗi câu lấy bản `ACCEPTED` có `received_at` mới nhất.
  - `decide_late_answers(db, *, exam_id: str, attempt_id: str, accept: bool, reason: str, teacher_id: int, settings: Settings) -> int` trong `grading_service.py`: trả số đáp án đã quyết.
  - `POST /api/v1/results/exams/{exam_id}/attempts/{attempt_id}/late-answers/decision`, body `{"accept": bool, "reason": str}` với lý do 3–300 ký tự; trả `{"decided_count": int}`.
  - Kết quả tổng hợp có thêm `late_answers`: mỗi phần tử gồm `attempt_id`, `roster_code`, `full_name`, `decision`, `decision_reason`, `items: [{question_version_id, position, previous_option_ids, selected_option_ids, client_timestamp, received_at}]`. `exam` có thêm `pending_late_count` (số em).

- [ ] **Step 1: Viết test hỏng**
  - `test_accept_creates_new_score_version`: em trả lời sai trước khi đóng, đáp án muộn đúng. Trước khi quyết định, chấm ra điểm cũ. Nhận: có `ScoreVersion` mới điểm cao hơn, `version == 2`, `reason` chứa lý do giáo viên; phiên bản 1 còn nguyên; `answer_snapshot_json`, `snapshot_hash` không đổi; nhật ký có `ACCEPT_LATE_ANSWERS`.
  - `test_reject_keeps_score`: điểm và số `ScoreVersion` không đổi; nhật ký có `REJECT_LATE_ANSWERS`.
  - `test_review_blocked_while_pending`: duyệt trả 409 "Còn đáp án đến muộn của 1 em chưa xử lý."; quyết xong thì duyệt được.
  - `test_decision_only_while_closed`: 409 khi `RUNNING` và khi `REVIEWED`.
  - `test_regrade_keeps_accepted_late_answers`: chấm lại với đáp án chuẩn mới vẫn tính đáp án muộn đã nhận.
  - `test_student_api_hides_late_decision`: sau khi nhận và trước công bố, `/sync` và `/attempts/me/result` không chứa các chuỗi `ACCEPTED`, `score`, `decision`.
- [ ] **Step 2: Chạy** file test. Kỳ vọng: FAIL.
- [ ] **Step 3: Cài đặt.** `_execute_grade_run_locked` chấm trên `{**snapshot, **accepted_late_answers(...)}`. `decide_late_answers` chạy trong khóa và một giao dịch: nếu chưa có lần chấm nào thì chấm bài gốc trước với lý do "Chấm bài nộp gốc trước khi xét đáp án đến muộn", sau đó mới đổi quyết định và, khi nhận, chấm lại với lý do của giáo viên.
- [ ] **Step 4: Chạy** toàn bộ pytest. Kỳ vọng: đạt hết.
- [ ] **Step 5: Commit** `feat(results): giao vien xet dap an den muon truoc khi duyet`

---

### Task 7: Không xóa bài làm (L6) và tự sao lưu

**Files:**
- Create: `backend/tests/test_v02_archive_backup.py`
- Modify: `backend/app/services/exam_service.py`, `backend/app/services/backup_service.py`, `backend/app/api/exams.py`, `backend/app/api/rooms.py`

**Interfaces:**
- Produces:
  - `DELETE /exams/{id}`: 409 nếu có `Attempt`, `Submission` hoặc `OmrScanSubmission`: "Buổi thi đã có học sinh vào nên không thể xóa. Thầy/cô có thể ẩn buổi thi khỏi danh sách."
  - `POST /exams/{id}/archive` và `/restore`, trả `ExamDetailDTO`. Ẩn bị từ chối 409 khi `WAITING` hoặc `RUNNING`. Dùng cột `archived_at`, không đổi `status`.
  - `GET /exams` và `GET /rooms` bỏ buổi thi đã ẩn, trừ khi `?include_archived=true`.
  - `ExamDetailDTO` có thêm `archived_at: str | None` và `backup_warning: str | None`.
  - `try_auto_backup(db, *, settings: Settings, teacher_id: int, label: str) -> str | None`: trả lời cảnh báo hoặc `None`, không ném lỗi.

- [ ] **Step 1: Viết test hỏng**
  - `test_delete_refused_when_students_joined`: đóng phòng rồi xóa trả 409; số bài nộp, đáp án và điểm không đổi.
  - `test_delete_allowed_for_empty_room`.
  - `test_archive_and_restore`: ẩn thì biến mất khỏi cả hai danh sách, hiện với `include_archived=true`, xem kết quả theo id vẫn được; khôi phục thì hiện lại; nhật ký có `ARCHIVE_EXAM`, `RESTORE_EXAM`.
  - `test_archive_refused_while_running`.
  - `test_backup_before_start_and_after_close`: sau mở bài và đóng phòng có hai bản nhãn `before_start`, `after_close`; bản sau chứa đủ bài nộp.
  - `test_backup_failure_does_not_block_exam`: giả lập `OSError(ENOSPC)`; mở bài vẫn 200, `RUNNING`, `backup_warning` không rỗng.
- [ ] **Step 2: Chạy** file test. Kỳ vọng: FAIL.
- [ ] **Step 3: Cài đặt.** Sao lưu chạy **ngoài** `EXAM_WRITE_LOCK`: trước khi mở bài (chỉ khi phòng đang `WAITING`) và sau khi đóng. Hai route này chạy phần đồng bộ trong `run_in_threadpool`, để việc nén tệp không chặn WebSocket. Lời cảnh báo: "Chưa sao lưu được: {detail} Buổi thi vẫn diễn ra bình thường."
- [ ] **Step 4: Chạy** toàn bộ pytest. Kỳ vọng: đạt hết.
- [ ] **Step 5: Commit** `feat(exam): an thay vi xoa bai lam, tu sao luu truoc va sau buoi thi`

---

### Task 8: Gián đoạn và bù giờ

**Files:**
- Create: `backend/app/services/interruption_service.py`, `backend/tests/test_v02_interruption.py`
- Modify: `backend/app/main.py`, `backend/app/services/exam_service.py`, `backend/app/services/monitoring_service.py`, `backend/app/api/exams.py`, `backend/tests/test_p3_exam_engine.py`, `backend/tests/test_p7_resilience_and_recovery.py`

**Interfaces:**
- Consumes: `flush_presence` và vòng lặp 10 giây (Task 3).
- Produces:
  - `mark_alive_or_interrupted(db, *, now: datetime, startup: bool) -> list[str]`: trả id các buổi thi vừa bị đánh dấu gián đoạn. Chỉ xét buổi `RUNNING` và chưa tạm dừng.
  - `resume_exam_session(db, *, exam_id, teacher_id, compensate_interruption: bool = True) -> Exam`; `POST /exams/{id}/resume` nhận body tùy chọn `{"compensate_interruption": bool}`.
  - `interruption: {"from": str, "detected_at": str, "gap_s": int} | None` trong `ExamDetailDTO` và bảng theo dõi của giáo viên.

Quy tắc: mốc cuối là `last_alive_at`; nếu trống (DB vừa nâng từ `v0.1.1`) thì lấy `last_heartbeat_at` lớn nhất của phòng, rồi tới `start_at`. Khi `startup=True` hoặc mốc cuối cách hiện tại hơn 30 giây: đặt `interrupted_from = paused_at = mốc cuối`, `interrupted_at = now`, ghi nhật ký `EXAM_INTERRUPTED` với `actor_type="system"`. Ngược lại chỉ cập nhật `last_alive_at`. `start_exam_session` và `resume_exam_session` cũng đặt `last_alive_at = now`.

Khi tiếp tục: có bù thì cộng `now - interrupted_from`; không bù thì cộng `now - interrupted_at`. Sau đó xóa hai cột gián đoạn và ghi lựa chọn vào nhật ký `RESUME_EXAM` (`interruption_s`, `compensated`).

- [ ] **Step 1: Viết test hỏng**
  - `test_restart_pauses_and_reports_gap`: đặt `last_alive_at` lùi 240 giây rồi `reopen()`; phòng tạm dừng, `gap_s` trong khoảng 240–250, `remaining_s` bằng giá trị tại mốc cuối (sai số 2 giây).
  - `test_resume_with_compensation`: hạn mới bằng hạn cũ cộng toàn bộ khoảng gián đoạn. `test_resume_without_compensation`: hạn chỉ cộng thời gian chờ quyết định.
  - `test_deadline_passed_while_down`: hạn rơi vào lúc máy tắt; sau khi mở lại, nộp kiểu `deadline` bị từ chối `TIME_REMAINING`; bù giờ xong, học sinh lưu được với token cũ và nhận `saved`.
  - `test_manual_pause_survives_restart`: đang tạm dừng tay thì khởi động lại không ghi `interrupted_from`.
  - `test_sleep_is_treated_as_interruption`: gọi với `startup=False`, `now` cách mốc cuối 120 giây thì đánh dấu; cách 12 giây thì không.
  - `test_kill_server_keeps_every_ack`: chạy `desktop/launcher.py` bằng `subprocess` trên thư mục tạm, hai luồng lưu đáp án liên tục, `proc.kill()` sau ít nhất 50 ACK, mở lại trên cùng thư mục. Mọi `idempotency_key` đã ACK đều có trong `answer_revisions` với đúng phương án; `PRAGMA quick_check` là `ok`.
- [ ] **Step 2: Chạy** file test. Kỳ vọng: FAIL, trừ `test_kill_server_keeps_every_ack` có thể đã đạt. Test đó bảo vệ trường hợp tiến trình bị giết; nó **không** chứng minh được trường hợp mất điện.
- [ ] **Step 3: Cài đặt** và gọi từ `lifespan` (`startup=True`) cùng vòng lặp 10 giây (`startup=False`). Phòng bị đánh dấu trong vòng lặp thì phát trạng thái mới qua WebSocket.
- [ ] **Step 4: Sửa hai test cũ có khởi động lại giữa giờ**: gọi `/resume` sau khi mở lại. Giữ nguyên các assert về dữ liệu.
- [ ] **Step 5: Chạy** toàn bộ pytest. Kỳ vọng: đạt hết.
- [ ] **Step 6: Commit** `feat(exam): phat hien gian doan va bu gio cho ca lop`

---

### Task 9: Không tự khóa bài (C1) và số liệu khi hết giờ

**Files:**
- Modify: `backend/app/services/exam_service.py`, `backend/app/services/monitoring_service.py`, `backend/app/db/models.py`, `backend/app/api/monitoring.py`
- Test: `backend/tests/test_v02_presence_policy.py`

**Interfaces:**
- Produces: `DEFAULT_MONITORING_POLICY` chuyển sang `exam_service.py`, `lock_after_s` bằng `0`; `monitoring_service`, `models.Exam.policy_json` và `UpdatePolicyRequest` dùng cùng giá trị.
- Produces: `summary` của bảng theo dõi có thêm `time_up_unsubmitted_count` (đã hết giờ riêng mà chưa nộp) và `extra_time_running_count` (giờ chung đã hết nhưng em còn giờ riêng). Cả hai bằng 0 khi phòng tạm dừng hoặc không `RUNNING`.

- [ ] **Step 1: Viết test hỏng**
  - `test_default_never_locks`: im lặng 10 phút thì `presence_state == "DISCONNECTED"`, `state == "ACTIVE"`, không có `Incident`; lưu đáp án ngay sau đó trả `saved`.
  - `test_auto_lock_still_works_when_enabled`: `lock_after_s=60` vẫn khóa.
  - `test_manual_lock_still_works`.
  - `test_time_up_counts`: hết giờ chung, một em có thêm 300 giây, một em không; hai số đều bằng 1.
- [ ] **Step 2: Chạy** file test. Kỳ vọng: FAIL ở test một và bốn.
- [ ] **Step 3: Cài đặt.** Giữ nguyên chính sách đã lưu của buổi thi cũ.
- [ ] **Step 4: Chạy** toàn bộ pytest. Kỳ vọng: đạt hết.
- [ ] **Step 5: Commit** `feat(monitoring): mac dinh khong tu khoa bai khi mat ket noi`

---

### Task 10: Hàng đợi đáp án trên điện thoại (L1, L2)

**Files:**
- Create: `frontend/src/lib/answerQueue.ts`, `frontend/src/lib/answerQueue.test.ts`
- Modify: `frontend/src/api/client.ts`

**Interfaces:**
- Consumes: `safeStorage` (Task 1), mã lỗi (Task 4), `status: "late"` (Task 5).
- Produces trong `client.ts`: `class ApiError extends Error { status: number; code: string | null }`, do `fetchJson` ném ra; `SaveAnswerAckResponse.status: "saved" | "late"`; `saveAnswer` tự hủy sau 8 giây bằng `AbortController`.
- Produces trong `answerQueue.ts`:

```ts
export interface QueuedAnswer {
  question_version_id: string;
  selected_option_ids: string[];
  idempotency_key: string;
  client_timestamp: string;
  seq: number;
  attempted: boolean;
}
export type QuestionSaveStatus = "sending" | "saved" | "waiting" | "late" | "refused";
export interface QueueSnapshot {
  items: readonly QueuedAnswer[];              // chưa có trả lời cuối cùng từ máy chủ
  status: Readonly<Record<string, QuestionSaveStatus>>;
  holdReason: string | null;                   // đang chờ vì tạm dừng hoặc bị khóa
  refusedReason: string | null;
  storageOk: boolean;
}
export interface AnswerQueue {
  enqueue(questionVersionId: string, optionIds: string[]): void;
  flush(): Promise<void>;
  getSnapshot(): QueueSnapshot;                // cùng tham chiếu khi chưa đổi
  subscribe(listener: () => void): () => void;
}
export function createAnswerQueue(opts: {
  attemptId: string;
  send: (item: QueuedAnswer) => Promise<SaveAnswerAckResponse>;
}): AnswerQueue;
```

Quy tắc:
- Mỗi mục nằm ở một khóa riêng, `eg_answer_<attemptId>:<idempotency_key>`. Hai tab vì thế không ghi đè nhau. Ghi xong mới gửi; chỉ xóa đúng khóa vừa được trả lời.
- Gửi tuần tự theo `seq`, mỗi lúc một yêu cầu. Đặt và lưu `attempted = true` trước khi gửi. `enqueue` thay thế mục cùng câu **chưa** `attempted`, không đụng mục đã `attempted`.
- Lỗi mạng, quá giờ, 5xx, 408, 429: giữ mục, `waiting`, dừng vòng gửi này. `EXAM_PAUSED`, `ATTEMPT_LOCKED`, 401: giữ mục, `waiting`, đặt `holdReason`. Lỗi 4xx khác: bỏ mục khỏi `items`, `refused`, đặt `refusedReason`.
- `status` của một câu phản ánh lựa chọn mới nhất: ACK của mục cũ không đổi câu sang `saved` khi còn mục mới hơn.

- [ ] **Step 1: Viết test hỏng**
  - `"L1: đổi A sang B sau khi mất mạng, máy chủ nhận A rồi B, B là cuối"`.
  - `"L1: A hết giờ chờ, chọn B; A được gửi lại cùng khóa trước B"`.
  - `"L2: thêm câu 2 trong lúc đang gửi câu 1, câu 2 vẫn được gửi"`.
  - `"chỉ giữ lựa chọn mới nhất chưa gửi của một câu"`.
  - `"ghi bộ nhớ trước khi gọi send"`.
  - `"tải lại trang: hàng đợi mới đọc lại đủ mục và giữ nguyên khóa"`.
  - `"hai hàng đợi cùng attemptId không xóa mục của nhau"`.
  - `"tạm dừng thì giữ và thử lại; 400 thì dừng và nêu lý do"`.
  - `"status late khi máy chủ trả late"`.
  - `"không có bộ nhớ: vẫn gửi được, storageOk là false"`.
- [ ] **Step 2: Chạy** `npx vitest run src/lib/answerQueue.test.ts`. Kỳ vọng: FAIL vì chưa có module.
- [ ] **Step 3: Cài đặt** `ApiError`, rồi `answerQueue.ts`.
- [ ] **Step 4: Chạy** `npm run lint && npm run typecheck && npx vitest run`. Kỳ vọng: đạt hết.
- [ ] **Step 5: Commit** `fix(student): mot hang doi duy nhat cho moi dap an`

---

### Task 11: Màn hình học sinh dùng hàng đợi (L3, L8) và tự nộp khi hết giờ

**Files:**
- Create: `frontend/src/pages/student/StudentExam.test.tsx`
- Modify: `frontend/src/pages/student/StudentJoinShell.tsx`, `frontend/src/pages/student/StudentExamPage.tsx`, `frontend/src/api/client.ts`

**Interfaces:**
- Consumes: `createAnswerQueue`, `QueueSnapshot` (Task 10).
- Produces: `StudentExamPage` nhận thêm prop `queue: AnswerQueue`; `submitAttempt(token, attemptId, trigger: "student" | "deadline" = "student")`.

Hành vi:
- `StudentJoinShell` tạo và giữ hàng đợi theo `attempt_id`, gọi `flush()` mỗi 4 giây và khi có sự kiện `online`. Hàng đợi vì thế sống qua lúc phòng đóng. `StudentExamPage` bỏ `pendingQueue`, `persistPending`, `flushPendingQueue` và đường gửi thẳng; đọc bằng `useSyncExternalStore`.
- Nộp: `submitIntent: null | "student" | "deadline"`. Chỉ gọi `submitAttempt` khi `items` rỗng. Còn mục thì hiện "Còn {n} câu chưa gửi được. Máy đang tự thử lại." và tự nộp khi gửi hết. Nút "Quay lại làm tiếp" hủy ý định nộp của học sinh.
- Hết giờ: khi `remainingS` về 0 và không tạm dừng, khóa các ô trả lời, hiện "Đã hết giờ. Máy đang nộp bài cho em.", gửi hết hàng đợi rồi nộp với `trigger="deadline"`. Nhận `TIME_REMAINING` thì đồng bộ lại giờ và mở ô trả lời.
- Từng câu có nhãn chữ: "Đang gửi", "Đã lưu", "Chờ mạng", "Gửi muộn, chờ giáo viên xem", "Máy chủ không nhận". Không chỉ phân biệt bằng màu.
- Không có bộ nhớ: "Trình duyệt này không lưu tạm được. Khi mất mạng, em đừng tải lại hay đóng trang."
- Màn hình đã nộp, kể cả sau tải lại: khi còn mục thì hiện số câu đang chờ gửi và ẩn nút thoát; khi có câu muộn thì hiện "{n} câu đến sau khi hết giờ. Giáo viên sẽ xem và quyết định."

- [ ] **Step 1: Viết test hỏng** (giả lập `studentExamApi`, dùng `vi.useFakeTimers`)
  - `"L3: không nộp khi còn câu chưa gửi, tự nộp khi có mạng lại"`: `submitAttempt` chưa được gọi khi `saveAnswer` lỗi mạng; hiện "Còn 1 câu chưa gửi được"; mạng lại thì được gọi đúng một lần.
  - `"quay lại làm tiếp thì không tự nộp"`.
  - `"hết giờ: khóa ô trả lời, gửi hàng đợi trước, nộp sau"`: kiểm thứ tự gọi.
  - `"được cộng giờ đúng lúc hết giờ: mở lại ô trả lời"`.
  - `"không tự nộp khi đang tạm dừng"`.
  - `"L8: phòng đã đóng, tải lại trang, đáp án chờ vẫn được gửi và hiện là gửi muộn"`.
- [ ] **Step 2: Chạy** file test. Kỳ vọng: FAIL.
- [ ] **Step 3: Cài đặt.** Cập nhật `App.test.tsx`: "Đã lưu #1" đổi thành "Đã lưu".
- [ ] **Step 4: Chạy** lint, typecheck, vitest, build. Kỳ vọng: đạt hết.
- [ ] **Step 5: Commit** `fix(student): khong nop khi con dap an chua gui, tu nop khi het gio`

---

### Task 12: Màn hình giáo viên cho các tình huống mới

**Files:**
- Create: `frontend/src/pages/teacher/RoomAlerts.tsx`, `frontend/src/pages/teacher/LateAnswersPanel.tsx`, `frontend/src/pages/teacher/TeacherAlerts.test.tsx`
- Modify: `frontend/src/pages/teacher/WaitingRoomPage.tsx`, `frontend/src/pages/teacher/ResultsAuditPage.tsx`, `frontend/src/api/client.ts`

**Interfaces:**
- Consumes: các trường và đường dẫn từ Task 6, 7, 8, 9.
- Produces: `RoomAlerts({ snapshot, onResume(compensate: boolean), onClose })`; `LateAnswersPanel({ overview, onDecide(attemptId: string, accept: boolean, reason: string) })`.

Không sắp xếp lại trang; việc đó thuộc đợt 4.

- [ ] **Step 1: Viết test hỏng**
  - Gián đoạn 240 giây: hiện "Bị gián đoạn khoảng 4 phút. Bù giờ cho cả lớp?" với nút "Bù giờ và tiếp tục", "Tiếp tục, không bù giờ"; mỗi nút gọi `onResume` đúng giá trị; nút "Tiếp tục thi" thường bị ẩn.
  - Hết giờ: "Đã hết giờ, còn 2 em chưa nộp được" và nút "Đóng phòng thu bài" nằm trong khối này; khi có em còn giờ riêng thì thêm "1 em còn giờ riêng".
  - Mất kết nối: mục "Cần chú ý" ghi tên và "mất kết nối 3 phút"; không chứa chữ "gian lận".
  - Phòng đã có học sinh: nút là "Ẩn buổi thi", không có nút xóa. Phòng trống: "Xóa phòng thi".
  - Có `backup_warning` thì hiện cảnh báo.
  - Đáp án đến muộn: hiện từng em, đáp án trong bài nộp so với đáp án muộn, giờ máy chủ nhận, và "Giờ trên điện thoại chỉ để tham khảo vì học sinh chỉnh được". Nút duyệt bị tắt khi `pending_late_count > 0`.
- [ ] **Step 2: Chạy** file test. Kỳ vọng: FAIL.
- [ ] **Step 3: Cài đặt.** Trang kết quả có ô "Hiện buổi thi đã ẩn" và nút "Khôi phục". Giá trị ban đầu của `policyDraft.lock_after_s` là `0`, nhãn "Tự khóa khi mất kết nối (0 là tắt)". Bỏ câu "Xóa vĩnh viễn" ở nơi không còn xóa.
- [ ] **Step 4: Chạy** lint, typecheck, vitest, build. Kỳ vọng: đạt hết.
- [ ] **Step 5: Đi thử trên trình duyệt** với dữ liệu giả trong thư mục tạm: tạo buổi thi, vào bằng hai cửa sổ, lưu, buộc tắt máy chủ, mở lại, bù giờ, để hết giờ, đóng phòng khi một cửa sổ đang offline, xét đáp án muộn, duyệt, ẩn, khôi phục. Ghi lại bước nào không đúng.
- [ ] **Step 6: Commit** `feat(teacher): canh bao gian doan, het gio, dap an den muon`

---

### Task 13: Đo tải, tài liệu, nghiệm thu

**Files:**
- Modify: `tools/load_test.py`, `README.md` (dòng 206), `DECISIONS.md`, `TASKS.md`, `CHANGELOG.md`, `docs/TEACHER_QUICKSTART.md`, `docs/STUDENT_QUICKSTART.md`, `SECURITY_AND_FAIRNESS.md`, `memory-bank/activeContext.md`, `memory-bank/progress.md`, `memory-bank/knownIssues.md`

- [ ] **Step 1: Sửa `load_test.py`.** Ghi lại mọi ACK. Sau khi máy chủ dừng, mở file SQLite chỉ đọc và đối chiếu từng ACK với `answer_revisions` (khóa, câu, phương án, số thứ tự) và lựa chọn cuối với `answer_snapshot_json`; in `acks_checked`, `acks_missing`. Trên macOS và Linux lấy RAM đỉnh bằng `resource.getrusage(RUSAGE_CHILDREN).ru_maxrss` sau `proc.wait()`: macOS tính bằng byte, Linux bằng KB. Thoát mã 1 khi `acks_missing > 0`.
- [ ] **Step 2: Chạy 3 lần**, không chạy việc khác cùng lúc: `backend/.venv/bin/python tools/load_test.py --clients 45 --questions 40 --rounds 40`. Kỳ vọng: `acks_missing == 0`, `lost_or_mismatched_acks == 0`, `save_p95_ms < 1000`. Không đạt p95 thì dừng, báo số đo và tìm nguyên nhân; không hạ `synchronous`.
- [ ] **Step 3: Cập nhật README** bằng số vừa đo, kèm tên máy và ngày. Bỏ số 5.21 MB.
- [ ] **Step 4: Viết ADR-013 đến ADR-016** theo mẫu trong `DECISIONS.md`: ghi chắc xuống đĩa và heartbeat trong bộ nhớ; không tự khóa bài (người dùng chốt); đáp án đến muộn (người dùng chốt); gián đoạn thì tự tạm dừng và hỏi bù giờ.
- [ ] **Step 5: Cập nhật** `TASKS.md` (mục "v0.2, đợt 1", một dòng mỗi task, trạng thái `REVIEW`; EG-801, EG-802, EG-807 ghi là đã gộp vào đây), `memory-bank`, hai tài liệu hướng dẫn. Ghi rõ chưa thử: iPhone thật, rút nguồn thật, Windows.
- [ ] **Step 6: Chạy** `./tools/verify.sh`. Kỳ vọng: `ALL CHECKS PASSED!`.
- [ ] **Step 7: Commit** `docs: nghiem thu dot 1 khong mat bai`

## Ngoài phạm vi đợt 1

- Thử trên iPhone thật và rút nguồn laptop: spec xếp vào bước thử thật trước phát hành. Test ở đây chỉ chứng minh trường hợp tiến trình bị giết; phần mất điện dựa vào `synchronous=FULL` và `fullfsync`.
- Tự dọn bản sao lưu cũ: mỗi buổi thi thêm hai bản, chưa có giới hạn số lượng.
- Cổng học sinh cố định, giữ laptop không ngủ, vào phòng bằng tên, sắp xếp lại giao diện: đợt 2 đến 4.
