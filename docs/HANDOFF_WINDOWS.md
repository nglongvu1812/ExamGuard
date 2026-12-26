# Bàn giao: làm tiếp bản 1.0.0 trên máy Windows

Viết ngày 26/12/2026. Phiên trước chạy trên Mac Intel. Phiên mới trên Windows đọc file này sau `AGENTS.md` và `memory-bank/activeContext.md`, rồi làm tiếp từ mục 3.

> **Cập nhật cuối ngày 26/12:** mục 3 đã làm trên máy bàn Windows 11, trừ điện thoại thật, phát Wi-Fi (máy không có card) và bốn đề thật. Kết quả ở `memory-bank/progress.md`. Mục 4 cũng đã xong: `v1.0.0` đã phát hành.

> **Từ 1.1.0 (ADR-028):** dựng bản Windows cần thêm Rust và phần C++ của Visual Studio Build Tools. Các chỗ nói về cửa sổ đen bên dưới chỉ đúng với 1.0.0.

## 1. Mục tiêu người dùng đặt ra

Cài GitHub CLI, làm hết những gì tự làm được để đạt bản cuối, thử với bốn đề thật và sửa lỗi, viết phần tự cập nhật, nâng version lên 1.0, gộp và push `master`, phát hành bản dựng, viết lại README theo cấu trúc cũ. Ngày 26/12 người dùng đổi cách dựng bản Windows: clone về và dựng ngay trên máy Windows thật.

Cách trả lời người dùng muốn: tiếng Việt, ngắn, trả lời đúng câu hỏi. Việc chậm thì chia phần độc lập ra chạy song song.

## 2. Đã xong và chưa xong

| Việc | Tình trạng |
| --- | --- |
| Bốn đề thật (Toán bản quét, Lý, Hóa, Anh) | Xong trên Mac: đọc đủ câu, 40 máy ảo, 0 đáp án mất, 0 điểm lệch |
| Tự cập nhật (ADR-027) | Xong. Trên Mac đã cập nhật thật lên bản giả 9.9.9, cả ở máy phát triển và trên GitHub |
| Version 1.0.0, README, CHANGELOG, ADR-025 đến 027 | Xong, đã push `master` |
| Kiểm tra trên macOS | Qua hết: 503 pytest, 295 vitest, ruff, mypy, eslint, tsc, cargo |
| Kiểm tra trên Windows (máy của GitHub) | Cài thư viện, eslint, tsc, vitest, ruff, mypy qua. pytest hỏng 2 test; đã sửa ở commit `3a20dda`, **chưa thấy kết quả chạy lại** |
| Dựng `ExamGuard.exe` 1.0.0 | **Chưa chạy lần nào** |
| Cập nhật thật trên Windows | **Chưa chạy lần nào** |
| Phát Wi-Fi từ laptop Windows (V7-701, V7-706) | **Chưa thử**, ADR-024 còn `Proposed` |
| Phát hành 1.0.0 | **Chưa**. Trang Releases vẫn là v0.1.1 nên tên tệp 1.0.0 trong README chưa tải được |

Hai lỗi đã sửa ở `3a20dda`:

- `desktop/launcher.py`, `bind_port`: Windows cho hai chương trình dùng chung một cổng khi một bên chỉ giữ `127.0.0.1`. Nay app hỏi trước xem cổng có ai nghe không, trên mọi hệ máy.
- `test_v02_two_ports.py`: test so chữ sau khi đổi CRLF, nay so từng byte.

## 3. Các bước trên Windows

Cần Git, Python 3.12 (64-bit) và Node.js 22. Chạy trong PowerShell, không cần quyền quản trị. Clone vào đường dẫn ngắn, ví dụ `D:\ExamGuard`.

```powershell
git clone https://github.com/nglongvu1812/ExamGuard.git
cd ExamGuard
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.lock.txt
npm --prefix frontend ci
```

1. **Kiểm tra:** `powershell -ExecutionPolicy Bypass -File tools\verify.ps1`. Trên GitHub phần pytest mất khoảng 11 phút; có thể chia các tệp `backend\tests\test_*.py` ra nhiều tiến trình.
2. **Dựng:** `powershell -ExecutionPolicy Bypass -File tools\build_portable.ps1`. Kết quả ở `dist\ExamGuard` và `dist\release\ExamGuard-v1.0.0-win64-portable.zip`.
3. **Mở thử `ExamGuard.exe`:** nhập đề mẫu, mở phòng, vào bằng điện thoại thật cùng Wi-Fi. Xem tường lửa, tiếng Việt trong cửa sổ đen, đọc đề bản quét (thử cả khi thư mục có dấu tiếng Việt).
4. **Thử cập nhật thật:** dựng một bản giả 9.9.9 rồi chạy `tools\check_update.py`. Các lệnh nằm ở job `windows` trong `.github/workflows/release.yml`. Đổi version tạm thì nhớ trả lại, không commit.
5. **Thử phát Wi-Fi:** `backend\.venv\Scripts\python.exe tools\wifi_probe.py`. Bảng thử ở `docs/superpowers/plans/2026-12-26-phat-wifi.md`.
6. **Bốn đề thật:** người dùng tự chép sang máy Windows nếu muốn thử lại. Không đưa vào git.

## 4. Phát hành

`gh auth login` do người dùng tự làm. Trên Mac chưa đăng nhập `gh`.

Vào tab Actions của kho mã, chọn **Build and release**, bấm **Run workflow** trên `master`. Workflow kiểm tra, dựng cả hai bản, thử cập nhật, rồi tạo thẻ và bản phát hành `v1.0.0` từ `docs/releases/v1.0.0.md` khi mọi phần đều đạt. Push thường chỉ kiểm tra và dựng, không phát hành.

Muốn dùng đúng tệp dựng trên laptop Windows thì lấy bản Mac từ mục Artifacts của lượt chạy, rồi dùng `gh release create v1.0.0` với đủ bốn tệp (hai `.zip`, hai `.sha256`). Đừng công bố khi còn thiếu tệp: app đọc `releases/latest` để tự cập nhật.

Phát hành xong thì cập nhật README mục 5, `docs/releases/v1.0.0.md`, `memory-bank/knownIssues.md` và các dòng V7 trong `TASKS.md` theo kết quả thật trên Windows. Hiện các tài liệu đó ghi "chưa thử trên laptop Windows thật".

## 5. Giới hạn phải giữ

- Không commit, không tải lên mạng đề thật, đoạn trích từ đề thật hay dữ liệu học sinh. Test chỉ dùng mẫu tự tạo.
- Không force push, không `git reset --hard`, không xóa dữ liệu người dùng.
- Không ghi "đã thử" cho thứ chưa thử trên máy thật.
- Thang điểm đúng/sai và trả lời ngắn mới dựa vào nguồn thứ cấp; người dùng nên đối chiếu với quy chế của Bộ.
