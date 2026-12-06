# Prompt — Phase P8: Hardening trước Field Pilot

> Viết ngày 2026-12-05 sau khi rà soát `v0.1.1` (commit `c983005`). Gửi **từng task một** (EG-801 → EG-810), không giao cả phase trong một lượt. Mỗi task kết thúc ở `REVIEW`; chỉ người dùng chuyển sang `DONE`.

---

## Prompt dùng chung (dán trước mỗi task)

Tiếp tục dự án ExamGuard. Bối cảnh: P0–P7 đã có code, bản portable `v0.1.1`, nhưng rà soát độc lập ngày 2026-12-05 phát hiện một số điểm **mâu thuẫn trực tiếp với `AGENTS.md`** và tài liệu báo cáo trạng thái lạc quan hơn bằng chứng. Phase hiện tại là **P8 — Hardening trước pilot**: không thêm tính năng mới, chỉ sửa invariant, test và độ trung thực của tài liệu.

Hãy thực hiện **task [EG-8NN]** dưới đây.

Trước khi code:

1. Đọc `AGENTS.md`, `DECISIONS.md`, `SECURITY_AND_FAIRNESS.md`, `memory-bank/activeContext.md`, `memory-bank/knownIssues.md`, file code/test liên quan; chạy `git status`.
2. Viết lại bằng lời của bạn: invariant nào đang bị vi phạm, file nào, bằng chứng (dòng code). Nếu bạn thấy kết luận rà soát sai, nói rõ và dừng hỏi — không sửa “cho có”.
3. Nêu plan 5–10 dòng: file thay đổi, migration (nếu có, kèm backup + downgrade), API contract, **test âm tính viết trước** (phải FAIL trên code hiện tại).
4. Nếu task chạm dữ liệu học sinh/điểm/xóa dữ liệu mà còn thiếu quyết định → hỏi, không tự chọn.

Trong lúc code: vertical slice nhỏ; không refactor ngoài scope; không xóa dữ liệu người dùng; migration không phá hủy.

Sau code:

- Chạy lệnh kiểm chứng **chạy được trên cả macOS/Linux lẫn Windows** (xem EG-801); ghi lệnh + output thật, kể cả test fail.
- Cập nhật `TASKS.md` (thêm bảng P8), `activeContext`, `progress`, `knownIssues`, ADR nếu đổi quyết định.
- Báo cáo theo 6 mục của `AGENTS.md`. Không chạy sang task kế tiếp.

---

## Danh sách task P8 (ưu tiên từ cao xuống)

### EG-801 — Verify đa nền tảng + CI local trung thực
- Hiện `tools/verify.ps1` chỉ chạy trên Windows (`.venv\Scripts\*.exe`). Thêm `tools/verify.sh` (hoặc `Makefile`/`noxfile`) tương đương: ruff, mypy, pytest, eslint, tsc, vitest, vite build.
- `test_offline_zero_cdn_and_static_bundle_audit` fail khi chưa build frontend (thực đo: 34/35 pass trên clone sạch). Hoặc verify build frontend trước pytest, hoặc test `skip` có lý do rõ khi thiếu `dist/` — nhưng verify script **bắt buộc** build trước để test không bị skip trong gate.
- Đề xuất (hỏi trước) GitHub Actions matrix Windows + Ubuntu chỉ chạy test, không upload dữ liệu.
- Done: clone sạch → một lệnh → toàn bộ xanh trên macOS và Windows.

### EG-802 — Xóa kỳ thi vi phạm IMMUTABLE EVIDENCE
- `delete_exam_session` (`backend/app/services/exam_service.py`) hard-delete `AnswerRevision`, `Submission`, `ScoreVersion`, `ReceiptVersion`, `OmrScanSubmission`, `Incident`… kể cả khi kỳ thi đã `CLOSED`/`PUBLISHED`.
- **Hỏi người dùng trước** chọn chính sách, gợi ý:
  - (a) Chỉ cho hard-delete khi kỳ thi chưa từng có `Attempt` (DRAFT/WAITING/CANCELLED rỗng);
  - (b) Kỳ thi đã có bài làm → chỉ **archive logic** (cờ `archived_at`, ẩn khỏi UI), giữ nguyên bằng chứng; xóa vĩnh viễn chỉ qua quy trình riêng có backup bắt buộc + xác nhận gõ lại mã phòng + audit.
- Test âm tính: xóa kỳ thi đã `PUBLISHED` → 409; chuỗi audit vẫn verify được sau archive; ảnh OMR gốc vẫn còn trên đĩa.
- Ghi ADR.

### EG-803 — Mã tham gia lưu bản rõ (migration 0008) mâu thuẫn EG-104
- EG-104 cam kết “invite codes hashed”, nhưng `student_invites.invite_code` giờ lưu plaintext để hiển thị lại.
- Đánh giá rủi ro (DB file bị copy → lộ mã của mọi học sinh còn hiệu lực). Đề xuất phương án, hỏi chọn:
  - mã hóa đối xứng bằng `server_secret` (không phải hash) + chỉ trả qua API giáo viên;
  - hoặc chỉ lưu plaintext khi phòng `WAITING`, tự xóa/null khi `RUNNING`/`CLOSED`/hết hạn;
  - cập nhật DoD EG-104 + ADR cho khớp thực tế.
- Test: response API học sinh/WS/log không bao giờ chứa `invite_code` của người khác; sau `CLOSED` cột rỗng.

### EG-804 — PIN giáo viên mặc định `123456`
- `DEFAULT_TEACHER_PIN = "123456"` và `local-session` tự dùng PIN mặc định khi body rỗng → mọi tiến trình trên máy (hoặc reverse proxy/adb reverse trỏ về loopback) lấy token giáo viên không cần PIN.
- Yêu cầu: lần chạy đầu bắt buộc đặt PIN mới (≥6 số, không trùng mẫu dễ đoán), cờ `must_change_pin`; mọi API giáo viên trả 403 `PIN_CHANGE_REQUIRED` cho tới khi đổi; bỏ fallback PIN mặc định trong `local-session`.
- Ghi rõ trong `knownIssues`: `is_loopback_client` dựa vào `request.client.host` — không an toàn nếu có proxy cục bộ; tài liệu cảnh báo không chạy `adb reverse`/proxy khi thi.
- Có quy trình quên PIN offline (ví dụ file reset đặt cạnh app, chỉ có tác dụng một lần, ghi audit).
- Test: token không thể lấy bằng body rỗng; brute-force bị rate limit; đổi PIN vô hiệu token cũ (cân nhắc `pin_version` trong token).

### EG-805 — Rà soát NO EARLY ANSWER DISCLOSURE bằng test hệ thống
- Viết test quét tự động: mọi route mà token học sinh gọi được (REST + WS message + file tĩnh `frontend/dist` + log) trước `PUBLISHED` **không** chứa field đáp án (`correct*`, `key`, `answer_key`, `is_correct`, điểm). Dùng snapshot payload thực, không chỉ kiểm tra một endpoint.
- Kiểm tra gói câu hỏi gửi xuống điện thoại có chứa key gốc/thứ tự gốc có thể suy ra đáp án không.

### EG-806 — Tách test “mega” thành test nhỏ có tên rõ
- Hiện chỉ 35 hàm pytest dài 300–600 dòng/file cho ~70 task; một lỗi giữa chừng che các kiểm tra sau.
- Tách theo hành vi (`test_save_answer_is_idempotent_on_duplicate_key`, `test_submit_after_close_rejected`…), thêm `pytest-cov`, ghi coverage thực của `domain/` và `services/` vào progress. Không đặt mục tiêu % giả; báo con số thật.
- Bổ sung property test (hypothesis, nếu chấp nhận dependency nhỏ) cho permutation ↔ chấm điểm: mọi seed, map ngược luôn ra đáp án gốc.

### EG-807 — Kiểm chứng lại số liệu benchmark
- README ghi RSS máy chủ **5.21 MB** — không khả dĩ cho tiến trình Python + FastAPI + SQLAlchemy (thường 60–150 MB). Nhiều khả năng đo nhầm PID bootloader PyInstaller.
- Sửa `tools/load_test.py` đo RSS cả cây tiến trình (psutil children), chạy lại 3 lượt, cập nhật README/TASKS/progress bằng số mới. Nếu không chạy được trên máy hiện tại → ghi `BLOCKED`, gỡ số cũ khỏi README.
- Thêm kịch bản: 45 client + server bị kill giữa chừng + restart → đối chiếu từng ACK với DB.

### EG-808 — Trạng thái tài liệu trung thực
- `TASKS.md` đánh dấu hàng loạt `DONE` nhưng quy tắc yêu cầu người dùng chấp thuận gate. Chuyển các task chưa được người dùng duyệt sang `REVIEW` hoặc ghi rõ “đã được duyệt ngày …”.
- README: badge còn `v0.1.0-beta.1` / `33/33` trong khi đã `v0.1.1` / 35 test; link `file:///d:/...` hỏng ngoài máy tác giả → đổi sang đường dẫn tương đối.
- Hợp nhất memory-bank trùng lặp (`CURRENT_STATE.md`/`ACTIVE_TASK.md`/`NEXT_ACTIONS.md`/`KNOWN_ISSUES.md` ↔ `activeContext.md`/`progress.md`/`knownIssues.md`): giữ một nguồn, file còn lại chỉ trỏ tới.
- Ghi ADR cho các thay đổi đã làm mà chưa có ADR: chính sách một phòng chờ, PIN giáo viên, lưu mã bản rõ, xóa kỳ thi.

### EG-809 — Frontend: tách file lớn, test theo trang
- `WaitingRoomPage.tsx` (1312 dòng), `api/client.ts` (1342), `ResultsAuditPage.tsx` (912), `StudentExamPage.tsx` (865); toàn bộ vitest dồn trong `App.test.tsx`.
- Tách hook/logic khỏi UI (không nhúng nghiệp vụ trong component), test riêng cho `StudentExamPage`: mất mạng → hàng đợi lưu → reconnect → badge “Đã lưu” chỉ sau ACK.
- Kiểm tra a11y cơ bản (label, focus, aria-live cho trạng thái lưu) trên màn hình học sinh.

### EG-810 — Gói Pilot dry-run (chuẩn bị cho EG-008/407/701/711)
- Checklist in được 1 trang cho buổi pilot: chuẩn bị router, đổi PIN, backup trước giờ, tiêu chí dừng thi, cách thu log/bằng chứng sự cố, phiếu phản hồi giáo viên/học sinh (ẩn danh).
- Script thu thập log + DB snapshot sau buổi thử (chỉ lưu cục bộ, không upload).
- Không đánh dấu EG-008/407/701/711 `DONE` cho tới khi có kết quả pilot thật.

---

## Gate P8

- Clone sạch → một lệnh verify xanh trên macOS + Windows.
- Không còn đường code nào hard-delete bài làm/điểm/OMR của kỳ thi đã có attempt.
- Không lấy được token giáo viên bằng PIN mặc định.
- Test quét chống lộ đáp án pass cho toàn bộ route học sinh + WS + bundle tĩnh.
- README/TASKS/progress khớp số đo thật; mọi số không đo lại được đã gỡ.
- Người dùng duyệt từng ADR mới.
