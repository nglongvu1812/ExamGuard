<div align="center">

<img src="frontend/public/icon-512.png" alt="Biểu tượng ExamGuard" width="112" />

# ExamGuard

**Kiểm tra trắc nghiệm trong lớp học bằng laptop của giáo viên và điện thoại của học sinh, không cần Internet.**

[![Bản phát hành](https://img.shields.io/github/v/release/nglongvu1812/ExamGuard?style=flat-square&label=release&color=1E3A5F)](https://github.com/nglongvu1812/ExamGuard/releases/latest)
[![Build and release](https://img.shields.io/github/actions/workflow/status/nglongvu1812/ExamGuard/release.yml?branch=master&style=flat-square&label=build)](https://github.com/nglongvu1812/ExamGuard/actions/workflows/release.yml)
[![Lượt tải](https://img.shields.io/github/downloads/nglongvu1812/ExamGuard/total?style=flat-square&label=downloads&color=0F766E)](https://github.com/nglongvu1812/ExamGuard/releases)
[![Nền tảng](https://img.shields.io/badge/platform-Windows%20x64%20%7C%20macOS%20Intel-475569?style=flat-square)](#bắt-đầu-nhanh)
[![Giấy phép MIT](https://img.shields.io/badge/license-MIT-475569?style=flat-square)](LICENSE)

![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-WAL-003B57?style=for-the-badge&logo=sqlite&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2-D71F00?style=for-the-badge&logo=sqlalchemy&logoColor=white)
![Pydantic](https://img.shields.io/badge/Pydantic-2-E92063?style=for-the-badge&logo=pydantic&logoColor=white)
<br />
![React](https://img.shields.io/badge/React-18-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-5-3178C6?style=for-the-badge&logo=typescript&logoColor=white)
![Vite](https://img.shields.io/badge/Vite-6-646CFF?style=for-the-badge&logo=vite&logoColor=white)
![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-4-06B6D4?style=for-the-badge&logo=tailwindcss&logoColor=white)
![Tauri](https://img.shields.io/badge/Tauri-2-24C8DB?style=for-the-badge&logo=tauri&logoColor=white)
![Rust](https://img.shields.io/badge/Rust-000000?style=for-the-badge&logo=rust&logoColor=white)

[**Tải về**](https://github.com/nglongvu1812/ExamGuard/releases/latest) ·
[Cẩm nang giáo viên](docs/TEACHER_QUICKSTART.md) ·
[Hướng dẫn học sinh](docs/STUDENT_QUICKSTART.md) ·
[Nhật ký thay đổi](CHANGELOG.md) ·
[Báo lỗi](https://github.com/nglongvu1812/ExamGuard/issues)

</div>

---

**Mục lục:** [Giới thiệu](#giới-thiệu) ·
[Tính năng](#tính-năng) ·
[Bắt đầu nhanh](#bắt-đầu-nhanh) ·
[Kiến trúc](#kiến-trúc) ·
[Công nghệ](#công-nghệ) ·
[Phát triển](#phát-triển) ·
[Kết quả đo](#kết-quả-đo) ·
[Giới hạn hiện tại](#giới-hạn-hiện-tại) ·
[Tài liệu](#tài-liệu) ·
[Giấy phép](#giấy-phép)

## Giới thiệu

ExamGuard dành cho giáo viên THPT cần tổ chức kiểm tra 15 phút, 45 phút, định kỳ hoặc thi thử trong phòng học không có Internet hay Wi-Fi chập chờn.

Laptop của giáo viên là máy chủ cho một lớp. Học sinh nối vào Wi-Fi của lớp, quét mã QR, chạm tên mình và làm bài ngay trên trình duyệt. Các em không phải cài ứng dụng, tạo tài khoản hay nhớ mã riêng. Em nào không có điện thoại thì làm cùng đề trên giấy, điểm vào chung một bảng.

Ba nguyên tắc của dự án:

- **Không lẳng lặng mất bài.** Điện thoại chỉ báo "Đã lưu" sau khi đáp án đã ghi xong vào cơ sở dữ liệu.
- **Không kết luận thay giáo viên.** Mất mạng hay rời trang chỉ là tín hiệu để giáo viên hỏi thăm, không phải bằng chứng gian lận.
- **Không lộ đáp án sớm.** Học sinh chỉ xem được điểm và đáp án sau khi giáo viên duyệt và công bố.

## Tính năng

| Nhóm | Mô tả |
| :--- | :--- |
| **Đọc đề có sẵn** | Nhập Word, PDF và Excel. Đọc được công thức Word, MathType 4 trở lên, đề hai cột, bảng đáp án cuối đề và PDF là bản quét. App không đoán đáp án: chỗ chưa chắc thì để giáo viên chọn. |
| **Đề ba phần của Bộ** | Chọn một phương án, đúng/sai bốn ý và trả lời ngắn, mỗi loại có thang điểm riêng. |
| **Vào phòng bằng tên** | Quét QR, chạm tên trong danh sách lớp, giáo viên đối chiếu rồi cho vào. Mỗi tên gắn với một máy. |
| **Chịu được sự cố** | Mất mạng vẫn làm tiếp, có mạng lại thì tự gửi. Máy chủ tắt ngang thì mở lại, tiếp tục và bù giờ nếu cần. |
| **Theo dõi trực tiếp** | Thấy ngay ai đang làm, đã nộp, mất mạng hoặc chưa vào. Cộng giờ cho cả lớp hoặc từng em, luôn kèm lý do. |
| **Chấm và công bố** | Chấm tự động, sửa đáp án thì chấm lại thành phiên bản điểm mới, giữ nguyên bản cũ và bài gốc. Xuất bảng điểm Excel. |
| **Đề giấy và phiếu tô** | In đề A4 nhiều mã, chấm phiếu tô từ ảnh chụp. Ô tô đúp hoặc mờ được đánh dấu để giáo viên xem lại. |
| **Tự cập nhật** | App báo khi có bản mới, kiểm tra SHA-256 rồi thay bằng một nút. Không bao giờ chạy khi có phòng chờ hoặc đang thi. |

## Bắt đầu nhanh

Tải bản mới nhất ở trang [**Releases**](https://github.com/nglongvu1812/ExamGuard/releases/latest) rồi giải nén vào một thư mục riêng có quyền ghi. App không cần cài đặt.

| Máy | Tệp cần tải | Cách mở |
| :--- | :--- | :--- |
| Windows 10/11 64-bit | `ExamGuard-v…-win64-portable.zip` | Giải nén, rồi nhấp đúp `ExamGuard.exe` |
| Mac chip Intel | `ExamGuard-v…-macos-intel.zip` | Mở `ExamGuard.app` |

> [!NOTE]
> App chưa ký số nên hệ điều hành cảnh báo ở lần mở đầu.
> **Windows:** bấm **More info → Run anyway**.
> **macOS:** vào **Cài đặt hệ thống → Quyền riêng tư & Bảo mật**, bấm **Vẫn mở**.

> [!IMPORTANT]
> Khi tường lửa Windows hỏi, hãy cho phép ExamGuard trên **Private networks**. Nếu Windows đang xếp mạng của lớp là Public thì cho phép cả **Public networks**, nếu không điện thoại sẽ không mở được trang thi.

**Buổi thi đầu tiên**

1. **Lớp học:** nhập danh sách từ `samples/sample_roster_40.xlsx`.
2. **Ngân hàng đề:** nhập `samples/sample_exam_math_physics_20q.docx`, xem lại rồi duyệt câu.
3. **Tổng quan:** tạo bài kiểm tra, mở phòng chờ và cho học sinh quét mã QR.

Bản Windows có sẵn thư mục `samples`; với bản Mac, tải từ [kho mã này](samples). Lớp, đề và bài làm nằm trong thư mục `ExamGuardData` cạnh app: muốn chuyển máy thì đóng app rồi chép cả hai.

<details>
<summary><b>Nâng cấp từ v0.1</b></summary>

<br />

Bản v0.1 chưa tự cập nhật được nên phải thay tay một lần:

1. Đóng app và sao lưu thư mục `ExamGuardData`.
2. Giải nén bản mới, chép `ExamGuardData` sang cạnh app mới.
3. Mở app. App tự sao lưu dữ liệu trước khi nâng cấp cấu trúc.

</details>

## Kiến trúc

```mermaid
flowchart LR
    subgraph laptop["Laptop giáo viên"]
        console["Trang giáo viên<br/>chỉ mở trên máy này"]
        server["Máy chủ FastAPI"]
        db[("SQLite WAL")]
        console <--> server
        server <--> db
    end
    wifi(["Wi-Fi của lớp<br/>không cần Internet"])
    phones["Điện thoại học sinh<br/>trình duyệt"]
    paper["Đề giấy và phiếu tô"]
    server <-->|"HTTP + WebSocket"| wifi
    wifi <--> phones
    server -.->|"in đề, chấm ảnh chụp"| paper
```

- **Hai cổng tách biệt.** Trang giáo viên chỉ nghe ở `127.0.0.1`. Cổng cho điện thoại chỉ có các đường dẫn của học sinh.
- **Máy chủ quyết định.** Đồng hồ, trạng thái buổi thi, điểm và quyền công bố đều do máy chủ giữ; đổi giờ trên điện thoại không có tác dụng.
- **Lưu một lần, đúng một lần.** Mỗi đáp án có khóa chống trùng và số phiên bản, nên gửi lại sau khi mất mạng không tạo bản thừa.
- **Lưu vết.** Mọi thao tác của giáo viên vào nhật ký có chuỗi băm SHA-256, phát hiện được nếu bị sửa bên ngoài app.
- **Ngoại tuyến hoàn toàn khi thi.** Phông chữ, công thức và bộ đọc bản quét nằm sẵn trong app, không dùng CDN hay dịch vụ đám mây.

Chi tiết ở [ARCHITECTURE.md](ARCHITECTURE.md), [SECURITY_AND_FAIRNESS.md](SECURITY_AND_FAIRNESS.md) và [DECISIONS.md](DECISIONS.md).

## Công nghệ

| Lớp | Thành phần |
| :--- | :--- |
| **Máy chủ** | Python 3.12, FastAPI, Uvicorn, Pydantic 2, SQLAlchemy 2, Alembic, SQLite (WAL) |
| **Giao diện** | React 18, TypeScript 5 (strict), Vite 6, Tailwind CSS 4, KaTeX, Be Vietnam Pro |
| **Đọc đề** | python-docx, lxml, pypdf, openpyxl, Tesseract (tiếng Việt), bộ đọc MathType và mô hình nhận bố cục tự viết |
| **Đề giấy** | ReportLab, NumPy, Pillow |
| **Đóng gói** | Tauri 2 và Rust (cửa sổ app), PyInstaller (máy chủ bên trong) |
| **Chất lượng** | pytest, Vitest, Ruff, mypy, ESLint, Clippy, GitHub Actions trên Windows và macOS |

## Phát triển

**Cần có:** Git, Python 3.12 và Node.js 20 trở lên (GitHub Actions dùng bản 22). Dựng bản phát hành cần thêm [Rust](https://rustup.rs); trên Windows cần cả phần C++ của [Visual Studio Build Tools](https://visualstudio.microsoft.com/visual-cpp-build-tools/).

### Chạy từ mã nguồn

**Windows (PowerShell)**

```powershell
git clone https://github.com/nglongvu1812/ExamGuard.git
cd ExamGuard
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.lock.txt
npm --prefix frontend ci
npm --prefix frontend run build
backend\.venv\Scripts\python.exe desktop\launcher.py
```

**macOS và Linux**

```bash
git clone https://github.com/nglongvu1812/ExamGuard.git
cd ExamGuard
./ExamGuard.command
```

Lần đầu, script tự tạo môi trường, cài thư viện và dựng giao diện nên cần Internet. Các lần sau chạy ngoại tuyến.

### Kiểm tra và đóng gói

| Việc | Windows | macOS |
| :--- | :--- | :--- |
| Chạy mọi kiểm tra | `powershell -ExecutionPolicy Bypass -File tools\verify.ps1` | `tools/verify.sh` |
| Dựng bản phát hành | `powershell -ExecutionPolicy Bypass -File tools\build_portable.ps1` | `tools/build_mac_app.sh all` |

`tools/load_test.py` đo tải với học sinh ảo. `tools/check_update.py` thử một lần cập nhật thật giữa hai bản dựng.

### Cấu trúc thư mục

```text
ExamGuard/
├── backend/
│   ├── app/
│   │   ├── api/            REST và WebSocket
│   │   ├── converters/     Đọc Word, MathType, PDF, bản quét, Excel
│   │   ├── services/       Buổi thi, chấm điểm, giám sát, phiếu tô, sao lưu, cập nhật
│   │   ├── launcher/       Mạng, phát Wi-Fi, thay bản mới
│   │   ├── security/       Phiên đăng nhập và phân quyền
│   │   └── db/             Mô hình dữ liệu
│   ├── alembic/            Các bước nâng cấp cơ sở dữ liệu
│   └── tests/
├── frontend/src/           Trang giáo viên và trang học sinh, dựng thành hai gói riêng
├── desktop/                Trình khởi chạy, cấu hình PyInstaller, cửa sổ app (Tauri)
├── tools/                  Kiểm tra, đóng gói, đo tải
├── samples/                Danh sách lớp và đề mẫu, toàn dữ liệu giả
└── docs/                   Cẩm nang và ghi chú phát hành
```

<details>
<summary><b>Phát hành một phiên bản mới</b></summary>

<br />

1. Đổi số phiên bản ở mọi nơi; test `test_every_file_names_the_same_version` báo chỗ còn sót.
2. Viết `docs/releases/vX.Y.Z.md` và đẩy lên `master`.
3. Vào tab **Actions**, chọn **Build and release**, bấm **Run workflow**.

Workflow chạy mọi kiểm tra, dựng cả hai bản và thử cập nhật thật với từng bản. Phiên bản chỉ được công bố khi tất cả đều đạt.

</details>

## Kết quả đo

Đo tháng 12/2026 với học sinh ảo, chưa phải điện thoại thật.

| Phép thử | Kết quả |
| :--- | :--- |
| Bốn đề thật (Toán bản quét, Lý, Hóa, Anh), 40 máy, tắt ngang máy chủ giữa giờ ¹ | 0 đáp án mất, 0 điểm lệch |
| 45 máy, trung bình 3 giây một câu, 3 lượt ¹ | Lưu đáp án p95: 23–34 ms; đủ 1.620/1.620 đáp án |
| 45 máy, gửi liên tục không nghỉ, 3 lượt ¹ | Lưu đáp án p95: 617–1.020 ms; đủ 5.400/5.400 đáp án |
| 45 máy trên bản Windows đóng gói, rồi tắt ngang app ² | Lưu đáp án p95: 51 ms; đủ 270/270 đáp án |
| Đọc 60 đề tự tạo ¹ | Tách câu đúng: Word 97–100%, PDF 91–99%; không câu nào báo "rõ" mà sai |
| Tự cập nhật, dữ liệu giữ nguyên | Windows 12,8 giây ², Mac 37,5 giây ¹ |
| RAM cao nhất của máy chủ ¹ | 133–135 MB |

<sub>¹ Intel Core i3-12100F, 16 GB RAM, SSD SATA, macOS 15.8.3. &nbsp; ² Máy bàn Windows 11 Pro.</sub>

## Giới hạn hiện tại

- **Chưa thử với điện thoại iPhone và Android thật.** Hãy thi thử một buổi không lấy điểm trước khi dùng cho bài kiểm tra thật.
- **Phát Wi-Fi từ laptop Windows** đã có trong app nhưng chưa thử trên máy thật. Nên mang theo bộ phát Wi-Fi riêng.
- **Thang điểm** câu đúng/sai và trả lời ngắn chưa đối chiếu với văn bản gốc của Bộ. Giáo viên cần so với quy chế đang áp dụng.
- **Đề quét** luôn phải so lại từng câu. Trên Mac, chức năng này cần macOS 15 trở lên.
- **Đề giấy và phiếu tô** mới dùng được cho câu chọn một phương án A–D.
- **App không chống gian lận tuyệt đối** và không tự xác minh danh tính. Giáo viên vẫn là người coi thi.
- **Kết nối trong lớp dùng HTTP, không mã hóa.** Chỉ dùng trên Wi-Fi của lớp, không dùng Wi-Fi công cộng.

Danh sách đầy đủ ở [knownIssues.md](memory-bank/knownIssues.md).

## Tài liệu

| Dành cho | Tài liệu |
| :--- | :--- |
| Giáo viên | [Cẩm nang sử dụng](docs/TEACHER_QUICKSTART.md) · [Mạng và bộ phát Wi-Fi](docs/LAN_AP_GUIDE.md) |
| Học sinh | [Vào phòng và làm bài](docs/STUDENT_QUICKSTART.md) |
| Người vận hành | [Sổ tay vận hành](OPERATIONS_RUNBOOK.md) · [Bảng kiểm phát hành](docs/RELEASE_CHECKLIST.md) |
| Lập trình viên | [Kiến trúc](ARCHITECTURE.md) · [Mô hình dữ liệu](DATA_MODEL.md) · [Bộ đọc đề](CONVERTER_SPEC.md) · [Chiến lược kiểm thử](TEST_STRATEGY.md) · [Quyết định kiến trúc](DECISIONS.md) |

Khi báo lỗi, **đừng đính kèm đề thật, danh sách lớp hay bài làm của học sinh**. Hãy dùng dữ liệu giả để mô tả lại lỗi.

## Giấy phép

ExamGuard phát hành theo [giấy phép MIT](LICENSE). Giấy phép của các thư viện và phông chữ đi kèm nằm trong tệp `THIRD_PARTY_LICENSES.txt` của mỗi bản dựng.
