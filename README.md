# ExamGuard — Hệ Thống Kiểm Tra Trắc Nghiệm LAN Ngoại Tuyến Cho Trường THPT

<p align="center">
  <a href="https://github.com/nglongvu1812/ExamGuard/releases/latest"><img src="https://img.shields.io/github/v/release/nglongvu1812/ExamGuard?style=for-the-badge&label=Release&color=blue" alt="Bản phát hành mới nhất" /></a>
  <img src="https://img.shields.io/badge/Platform-Windows%2010%2F11%20x64%20%7C%20macOS%20Intel-success?style=for-the-badge" alt="Windows 10/11 x64 và macOS Intel" />
  <img src="https://img.shields.io/badge/Architecture-LAN%20Offline--First-orange?style=for-the-badge&logo=wi-fi" alt="Offline-First" />
  <a href="https://github.com/nglongvu1812/ExamGuard/actions/workflows/release.yml"><img src="https://img.shields.io/github/actions/workflow/status/nglongvu1812/ExamGuard/release.yml?branch=master&style=for-the-badge&label=Tests" alt="Kết quả kiểm tra tự động" /></a>
  <img src="https://img.shields.io/badge/License-MIT-purple?style=for-the-badge" alt="License" />
</p>

---

## 1. Giới thiệu tổng quan

**ExamGuard** là phần mềm tổ chức kiểm tra trắc nghiệm ngoại tuyến được thiết kế chuyên biệt cho giáo viên các trường Trung học Phổ thông (THPT) tại Việt Nam.

Phần mềm giải quyết bài toán cốt lõi: **Tổ chức các bài kiểm tra 15 phút, 45 phút, định kỳ và thi thử trong điều kiện phòng học không có Internet hoặc mạng Wi-Fi trường học chập chờn**, đồng thời hỗ trợ phương án in đề và chấm phiếu trắc nghiệm (OMR) song song cho các học sinh không sử dụng điện thoại.

### Mô hình hoạt động — Classroom Mode (1 Lớp · 1 Máy chủ Cục bộ · 0 Internet)

```mermaid
flowchart LR
    subgraph TeacherSide["💻 Laptop Giáo viên (Windows hoặc Mac Intel)"]
        Launcher["ExamGuard.exe / ExamGuard.app"]
        Server["FastAPI + SQLite WAL Engine"]
        Launcher --> Server
    end

    subgraph Network["📶 Mạng Wi-Fi Nội bộ (Router / Access Point Độc Lập)"]
        AP["Router Wi-Fi Không Cần Cắm Dây Internet\n(hoặc Wi-Fi do laptop Windows tự phát, lớp nhỏ)"]
    end

    subgraph StudentSide["📱 Thiết bị Học sinh (Trình duyệt Web)"]
        S1["Điện thoại 1\n(Chrome / Safari)"]
        S2["Điện thoại 2\n(Chrome / Safari)"]
        S3["Điện thoại 45...\n(Chrome / Safari)"]
    end

    subgraph PaperAlternative["📝 Phương án Dự phòng Công bằng (Phiếu Giấy OMR)"]
        P1["Đề in A4\n(Đảo mã đề xác định)"]
        P2["Phiếu tô OMR\n(Chấm tự động qua camera)"]
    end

    Server <-->|"HTTP REST + WebSocket (LAN)"| AP
    AP <--> S1
    AP <--> S2
    AP <--> S3
    Server -.->|"In đề & Quét chấm phiếu"| PaperAlternative
```

- **Giáo viên:** Giải nén rồi mở app trên laptop Windows hoặc Mac Intel, không cần cài đặt. Laptop giáo viên là máy chủ của cả buổi thi.
- **Học sinh:** Dùng điện thoại thông minh kết nối vào Wi-Fi lớp học, quét mã QR, chạm tên mình trong danh sách lớp rồi chờ giáo viên cho vào, làm bài trên trình duyệt (Chrome, Safari, Firefox, Edge) — **không cần tải hoặc cài đặt thêm bất kỳ ứng dụng nào, không cần mã riêng cho từng em** (ADR-018).
- **Không có điện thoại:** Được phát cùng đề thi in giấy A4 và phiếu tô OMR, kết quả được quét và đồng bộ chung vào cùng một bảng điểm của lớp.

---

## 2. Các tính năng cốt lõi

### 🚀 2.1. Chạy ngay, không cần Internet, tự cập nhật
- **Không cần cài đặt:** Trên Windows, nhấp đúp `ExamGuard.exe`; trên Mac, mở `ExamGuard.app`. Dữ liệu nằm trong thư mục `ExamGuardData` cạnh app.
- **Thi không cần Internet:** Phông chữ, công thức, biểu tượng và phần đọc đề đều nằm sẵn trong app. Trong buổi thi app không gọi ra Internet.
- **Tự tìm bản mới:** Khi mở app và máy có mạng, app hỏi GitHub xem có bản mới không. Thầy/cô bấm một nút là app tải về, kiểm tra SHA-256, thay bản cũ rồi mở lại; dữ liệu giữ nguyên. Thay không được thì app quay về bản cũ. App không kiểm tra và không cập nhật khi có phòng chờ hoặc đang thi. Tắt được trong Cài đặt.
- **Phát Wi-Fi từ laptop Windows:** Lớp nhỏ, khoảng 8 em, có thể dùng Wi-Fi do laptop tự phát, không cần bộ phát riêng. *Chức năng này chưa thử trên laptop Windows thật.*

### 📄 2.2. Tự đọc nhiều kiểu đề, giữ nguyên nội dung gốc
- **Đề ba phần của Bộ:** Đọc và chấm được trắc nghiệm một đáp án, đúng/sai bốn ý và trả lời ngắn. Một tệp có nhiều đề thì tách thành từng đề.
- **Word (`.docx`):** Đọc chữ, ảnh, chỉ số trên và dưới, công thức Word (OMML) và công thức MathType 4 trở lên; hiển thị bằng KaTeX.
- **PDF (`.pdf`):** Đọc đề một hoặc hai cột. Bản quét được đọc ngay trên máy bằng Tesseract (trên Mac cần macOS 15). Công thức trong PDF được giữ thành ảnh.
- **Excel (`.xlsx`):** Nhập ngân hàng câu hỏi theo các mẫu có trong `samples/`.
- **Không đoán đáp án:** App đọc đáp án đánh dấu trong câu và bảng đáp án cuối đề. Chỗ nào chưa chắc thì câu đó có cảnh báo, hiện cạnh chữ gốc để thầy/cô chọn. Câu chưa duyệt không vào đề thi.

### 🔒 2.3. Động cơ Thi Đáng tin cậy & Chống mất dữ liệu (No Silent Data Loss)
- **Cam kết giao dịch an toàn:** Mỗi câu trả lời của học sinh được lưu với `idempotency_key` và chỉ trả về trạng thái `Đã lưu` (ACK) sau khi CSDL SQLite đã thực thi COMMIT hoàn tất.
- **Khả năng tự phục hồi thảm họa:** Nếu máy chủ bị cúp điện hoặc tắt đột ngột, toàn bộ bài làm đã thấy dấu `Đã lưu` được bảo toàn nguyên vẹn nhờ cơ chế SQLite WAL và tự động đồng bộ khi học sinh tải lại trang.
- **Xáo trộn đề bài xác định:** Trộn thứ tự câu hỏi và phương án ngẫu nhiên theo `seed`, bảo toàn chính xác ánh xạ đáp án gốc.

### ⏱️ 2.4. Giám sát Thời gian thực & Công bằng (Fair Monitoring)
- **Đồng hồ máy chủ chuẩn mực (Server-Authoritative):** Thời gian làm bài do máy chủ quyết định; việc học sinh đổi giờ trên điện thoại không làm sai lệch đồng hồ thi.
- **Giám sát nhịp tim (Heartbeat):** Theo dõi kết nối học sinh theo các ngưỡng cấu hình mềm (`SUSPECTED -> DISCONNECTED -> LOCKED_PENDING_REVIEW`).
- **Không suy diễn gian lận tự động:** Sự kiện chuyển tab, ẩn trang hoặc rớt mạng chỉ được ghi nhận như tín hiệu kỹ thuật để giáo viên xem xét và hỗ trợ mở khóa / cộng thêm giờ trong ngăn sự cố minh bạch.

### 📊 2.5. Chấm điểm tự động, sửa điểm có Lưu vết & Bảo mật Điểm số
- **Chấm ba loại câu:** Mỗi loại có thang điểm riêng; câu đúng/sai mặc định tính 0,1 – 0,25 – 0,5 – 1 điểm cho 1 – 2 – 3 – 4 ý đúng. Thầy/cô nên đối chiếu thang điểm với quy chế đang áp dụng.
- **Chống lộ đề sớm (No Early Disclosure):** Học sinh không thể xem đáp án đúng hay điểm số trước khi giáo viên duyệt (`REVIEWED`) và bấm phát hành (`PUBLISHED`).
- **Lưu vết phúc khảo minh bạch:** Khi giáo viên điều chỉnh đáp án chuẩn sau buổi thi, hệ thống tự động chấm lại toàn bộ lớp và sinh phiên bản điểm mới (`ScoreVersion v2`), lưu vết lý do và chuỗi kiểm toán `AuditEvent` băm SHA-256 không thể sửa ngầm.
- **Biên nhận cá nhân:** Học sinh được tải biên nhận điện tử PDF và thẻ chia sẻ ảnh PNG có che thông tin nhạy cảm (PII).
- **Xuất bảng điểm Excel an toàn:** Tự động khử độc các ký tự nguy hiểm (`=`, `+`, `-`, `@`) để chống tấn công chèn mã độc vào bảng tính (Formula Injection — `CWE-1236`).

### 🖨️ 2.6. Cầu nối Đề Giấy A4 & Chấm Phiếu OMR Bằng Thị Giác Máy Tính
- **Sinh đề in giấy đa mã đề:** Tạo các bản in đề thi A4 chuẩn phông tiếng Việt (`DejaVuSans.ttf`) từ cùng ngân hàng câu hỏi.
- **Phiếu trả lời trắc nghiệm chuẩn:** Sinh phiếu tô A4 40–50 câu có 4 điểm định vị góc (corner markers) và khối nhận diện mã học sinh, mã đề.
- **Bộ xử lý OMR thông minh:** Sử dụng thuật toán nắn góc phối cảnh (homography rectification) từ ảnh chụp camera điện thoại, tự động đo độ tương phản ô tô, gắn cờ cảnh báo các ô tô đúp hoặc nét mờ đưa về giáo viên xác nhận trước khi đưa vào bảng điểm chung.
- **Giới hạn:** Đề giấy và phiếu tô mới dùng được cho câu chọn một phương án A–D.

---

## 3. Cấu trúc thư mục dự án

```text
ExamGuard/
├── backend/                     # Máy chủ FastAPI, SQLite WAL, Alembic và Pytest
│   ├── app/
│   │   ├── api/                 # REST và WebSocket (lớp, đề, buổi thi, kết quả, phiếu giấy, cập nhật)
│   │   ├── converters/          # Đọc đề: Word, OMML, MathType, PDF, bản quét, Excel
│   │   ├── launcher/            # Tìm cổng, khóa thư mục dữ liệu, thay bản mới
│   │   ├── services/            # Buổi thi, chấm điểm, giám sát, OMR, sao lưu, tìm bản mới
│   │   └── db/models.py         # Mô hình dữ liệu SQLAlchemy 2.0
│   ├── alembic/                 # Các bước nâng cấp cơ sở dữ liệu
│   └── tests/                   # Kiểm thử tự động của máy chủ
│
├── frontend/                    # Giao diện React 18, TypeScript Strict, Tailwind CSS
│   └── src/
│       ├── pages/teacher/       # Lớp, đề, phòng chờ, giám sát, kết quả, cài đặt
│       ├── pages/student/       # Vào phòng, làm bài, xem kết quả
│       └── components/          # Công thức KaTeX, ô trả lời, huy hiệu trạng thái
│
├── desktop/                     # Bộ khởi chạy máy chủ và vỏ app Mac
│   ├── tauri/                   # Vỏ app Mac (Rust): cửa sổ, theo dõi và chạy lại máy chủ
│   ├── launcher.py              # Vòng đời tiến trình, cổng, nâng cấp dữ liệu
│   └── examguard.spec           # Cấu hình đóng gói PyInstaller
│
├── tools/                       # Dựng bản phát hành và kiểm tra
│   ├── build_portable.ps1       # Dựng bản Windows
│   ├── build_mac_app.sh         # Dựng app Mac
│   ├── verify.ps1, verify.sh    # Chạy mọi kiểm tra (Windows; macOS và Linux)
│   ├── check_update.py          # Thử một lần cập nhật thật giữa hai bản dựng
│   ├── wifi_probe.py            # Thử phát Wi-Fi trên laptop Windows
│   └── load_test.py             # Đo tải 45 học sinh ảo
│
├── samples/                     # Danh sách lớp và đề mẫu, toàn dữ liệu giả
├── docs/                        # Hướng dẫn, bảng kiểm phát hành, ghi chú từng bản
├── .github/workflows/           # Kiểm tra trên Windows và macOS, dựng và phát hành
└── CHANGELOG.md                 # Nhật ký thay đổi
```

---

## 4. Hướng dẫn sử dụng nhanh

### 4.1. Dành cho Giáo viên (dùng bản dựng sẵn)

Tải bản mới nhất ở trang [**Releases**](https://github.com/nglongvu1812/ExamGuard/releases/latest).

**Windows 10/11 (64-bit)**

1. Tải `ExamGuard-v1.0.0-win64-portable.zip` và giải nén vào một thư mục riêng, ví dụ `D:\ExamGuard\`.
2. Nhấp đúp **`ExamGuard.exe`**.
   - *App chưa ký chứng thư nên Windows SmartScreen có thể cảnh báo: bấm **More info → Run anyway**.*
   - *Windows Firewall hỏi quyền mạng thì bấm **Allow access**. Nếu có ô chọn, tick **Private networks**, và tick cả **Public networks** khi Windows đang xếp mạng của lớp là Public; nếu không điện thoại sẽ không vào được.*
3. Trang giáo viên tự mở trong trình duyệt. Đừng tắt cửa sổ đen khi đang thi.

**Mac chip Intel**

1. Tải `ExamGuard-v1.0.0-macos-intel.zip`, giải nén và để `ExamGuard.app` trong một thư mục riêng.
2. Mở app. Lần đầu macOS sẽ chặn vì app chưa ký: vào **Cài đặt hệ thống → Quyền riêng tư & Bảo mật**, bấm **Vẫn mở**.

**Tạo buổi thi đầu tiên**

1. **Lớp học:** nhập danh sách từ `samples/sample_roster_40.xlsx`. (Bản Mac không kèm thư mục `samples`; tải từ kho mã này.)
2. **Ngân hàng đề:** nhập `samples/sample_exam_math_physics_20q.docx`, xem lại rồi duyệt câu.
3. **Tổng quan:** tạo bài kiểm tra, mở phòng chờ và cho học sinh quét mã QR.

Đang dùng bản v0.1 thì cập nhật tay một lần: đóng app, sao lưu thư mục `ExamGuardData`, rồi chép thư mục đó sang cạnh app mới. Từ bản 1.0 app tự báo khi có bản mới. Hướng dẫn đầy đủ ở [cẩm nang giáo viên](docs/TEACHER_QUICKSTART.md).

### 4.2. Dành cho Lập trình viên (Chạy từ mã nguồn)

#### Yêu cầu môi trường
- Hệ điều hành: Windows 10/11 x64, macOS hoặc Linux.
- Python: Phiên bản 3.12 trở lên.
- Node.js: Phiên bản 20 trở lên.

#### Các bước cài đặt và khởi chạy:

```powershell
# 1. Clone mã nguồn
git clone https://github.com/nglongvu1812/ExamGuard.git
cd ExamGuard

# 2. Cài đặt môi trường Backend
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.lock.txt
cd ..

# 3. Cài đặt môi trường Frontend
cd frontend
npm ci
npm run build
cd ..

# 4. Khởi chạy máy chủ phát triển
.\backend\.venv\Scripts\python.exe desktop\launcher.py
```

#### Khởi chạy trên macOS / Linux (từ mã nguồn)

Nhấp đúp `ExamGuard.command` trong Finder, hoặc chạy `./ExamGuard.command` trong Terminal (hỗ trợ `--port`, `--no-browser`, `--data-dir`). Script tự tạo `backend/.venv`, cài thư viện (cần Internet ở lần đầu), build `frontend/dist` nếu thiếu (cần Node.js 20+), rồi chạy `desktop/launcher.py`. Sau lần thiết lập đầu, chạy hoàn toàn offline.

#### Dựng app cho macOS (Intel)

Cần thêm Rust (https://rustup.rs). `tools/build_mac_app.sh` dựng hai gói web, đóng gói máy chủ bằng PyInstaller, rồi tạo `build/ExamGuard.app` và tệp `.zip` để phát hành. App chưa ký Developer ID; xem cách mở lần đầu trong `docs/TEACHER_QUICKSTART.md`. Kiểm tra tự động trên macOS/Linux: `tools/verify.sh`.

#### Chạy toàn bộ bộ kiểm thử nghiệm thu tự động (Gate Verification):

```powershell
powershell -ExecutionPolicy Bypass -File tools\verify.ps1
```

#### Phát hành một bản mới

Đổi số phiên bản ở mọi nơi (test `test_every_file_names_the_same_version` báo chỗ còn sót), viết `docs/releases/vX.Y.Z.md`, rồi đẩy lên `master`. GitHub Actions chạy mọi kiểm tra, dựng hai bản và thử một lần cập nhật thật với mỗi bản. Muốn phát hành thì vào tab Actions, chọn **Build and release** và bấm **Run workflow**; bản mới chỉ được công bố khi tất cả đều đạt.

---

## 5. Kết quả đo kiểm & Benchmark thực tế

Số đo lấy tháng 12/2026 trên máy Intel Core i3-12100F, 16 GB RAM, SSD SATA, macOS 15.8.3. Dòng ghi *v0.1* đo trên Windows 11 Pro ở bản cũ và chưa đo lại. Học sinh trong các phép đo là máy ảo; **chưa thử với điện thoại thật ở bản này**. Bản Windows đã dựng và chạy thử trên một máy bàn Windows 11 thật.

| Hạng mục kiểm thử | Công cụ / Kịch bản | Kết quả thực tế đạt được |
| :--- | :--- | :--- |
| **Thi thử trọn buổi với bốn đề thật** (Toán bản quét, Lý, Hóa, Anh) | 40 máy ảo; giữa giờ máy chủ bị tắt ngang bằng `kill -9` | **0 đáp án mất, 0 điểm lệch**<br>Lưu đáp án p95: 336–474 ms |
| **Đọc bốn đề thật đó** | Đếm câu và so với bản gốc | Tách đủ câu: Toán 22, Lý 28, Hóa 28, Anh 20 đề × 40<br>Không cần sửa trước khi duyệt: Lý 26/28, Hóa 19/28, Toán 0/22 (bản quét luôn phải so lại), Anh 29/40 (đề 1) |
| **Đọc đề tự tạo** | 60 đề, `tools/layout_model` | Word 97–100% câu tách đúng, PDF 91–99%; 0 câu báo "rõ" mà sai |
| **Tự cập nhật trên Mac** | `tools/check_update.py`, từ 1.0.0 lên bản giả 9.9.9 | Chạy bản mới sau **37,5 giây**, dữ liệu giữ nguyên |
| **45 máy, trung bình 3 giây một câu** (chỉ vào phòng, tải đề, lưu và nộp; không mở WebSocket hay màn hình giáo viên) | `tools/load_test.py --clients 45 --questions 40 --rounds 12 --think-s 3`, 3 lượt | Lưu đáp án p95: **33, 34, 23 ms**<br>1.620/1.620 xác nhận có trong CSDL sau khi tắt máy chủ |
| **45 máy, gửi liên tục không nghỉ** | `tools/load_test.py --clients 45 --questions 40 --rounds 40`, 3 lượt | Lưu đáp án p95: **617, 1.020, 909 ms** (một lượt vượt mục tiêu 1 giây vì ổ đĩa của máy đo có lúc ghi chậm 70–360 ms)<br>5.400/5.400 xác nhận có trong CSDL |
| **RAM đỉnh của máy chủ** | `getrusage` sau khi tiến trình dừng | **133–135 MB** |
| **App Mac Intel** | Kích thước `build/ExamGuard.app`; RAM lúc rảnh (đo ở v0.2 đợt 2) | **100 MB**, tệp tải về 54 MB<br>RAM vỏ 50 MB + máy chủ 119 MB, chưa tính tiến trình web của macOS |
| **Kiểm toán mạng ngoại tuyến** *(v0.1)* | Phân tích socket tiến trình qua `Get-NetTCPConnection` | **0 socket WAN kết nối ra ngoài Internet** |
| **Kiểm toán tài nguyên CDN** | Quét tĩnh mã nguồn HTML/CSS/JS gói `dist/` | **100% tài nguyên nội bộ, 0 thẻ CDN ngoài** |
| **Khả năng phục hồi sự cố** | Sập tiến trình máy chủ đột ngột giữa giờ thi | **100% câu trả lời đã ACK phục hồi nguyên vẹn qua WAL** |
| **Xử lý an toàn khi đầy đĩa** *(v0.1)* | Giả lập lỗi hết dung lượng ổ đĩa khi sao lưu | **Trả về HTTP 507, dọn sạch tệp tạm, CSDL thi gốc không hỏng** |
| **Di trú dữ liệu đa máy tính** *(v0.1)* | Khôi phục bản backup sang máy tính sạch thứ hai | **Bảo toàn 100% CSDL, ảnh đề, scan OMR và chuỗi AuditEvent** |
| **Tốc độ xử lý OMR** *(v0.1)* | Nắn góc ảnh nghiêng -6°, giảm sáng, nhận dạng 40 câu | **Nhận dạng chính xác 40/40 câu trong 161.8 ms** |

---

## 6. Danh mục tài liệu kỹ thuật đi kèm

- 📘 [**Cẩm nang sử dụng cho Giáo viên (TEACHER_QUICKSTART.md)**](docs/TEACHER_QUICKSTART.md): Hướng dẫn chi tiết 5 bước từ lúc mở app đến khi xuất điểm và lưu trữ.
- 📱 [**Cẩm nang dành cho Học sinh (STUDENT_QUICKSTART.md)**](docs/STUDENT_QUICKSTART.md): Hướng dẫn kết nối Wi-Fi, quét mã QR và quy định làm bài.
- 📶 [**Hướng dẫn Mạng LAN & Router Wi-Fi (LAN_AP_GUIDE.md)**](docs/LAN_AP_GUIDE.md): Kiến trúc mạng đề nghị, lưu ý tắt AP Isolation và cảnh báo về Hotspot.
- 📋 [**Bảng kiểm duyệt Phát hành & Bản quyền (RELEASE_CHECKLIST.md)**](docs/RELEASE_CHECKLIST.md): Kiểm kê giấy phép, bảo mật và những việc chưa thử được.
- 📝 [**Nhật ký phát hành (CHANGELOG.md)**](CHANGELOG.md): Thay đổi của từng bản.
- 🧭 [**Quyết định kiến trúc (DECISIONS.md)**](DECISIONS.md) và [**vấn đề đã biết (knownIssues.md)**](memory-bank/knownIssues.md): Lý do của các lựa chọn lớn và những giới hạn hiện tại.
- 📊 [**Báo cáo Nghiệm thu Kỹ thuật P7 (PHASE_P7_REPORT.md)**](docs/phase-reports/PHASE_P7_REPORT.md): Báo cáo tổng kết đầy đủ 6 phần theo quy chuẩn.

---

## 7. Giấy phép bản quyền (License)

Dự án được phân phối dưới giấy phép [**MIT License**](LICENSE). Thư viện và phông chữ đi kèm đều là mã nguồn mở; nguyên văn từng giấy phép nằm trong tệp `THIRD_PARTY_LICENSES.txt` của mỗi bản dựng.
