# Thiết kế: Remaster ExamGuard (v0.2)

- Ngày: 2026-12-20
- Trạng thái: **Người dùng đã duyệt ngày 2026-12-20**. Chưa có code nào được viết theo tài liệu này.
- Nền: `v0.1.1`, commit `29857fe`.

Ký hiệu: **[Bạn chốt]** là điều người dùng đã quyết trong buổi trao đổi. **[Đề xuất]** là lựa chọn của người viết, cần được xem lại khi duyệt.

## 1. Mục đích

Người dùng chưa yên tâm dùng ExamGuard để tổ chức kiểm tra thật. Đây là cảm giác chung, không xuất phát từ một lỗi cụ thể. Ngoài ra có hai điều bất tiện rõ ràng: trang quản trị chạy trong trình duyệt và phải nhập PIN; mỗi học sinh phải được phát một mã riêng.

Remaster thành công khi:

1. Giáo viên mở một app trên Mac Intel, dùng ngay, không PIN, không trình duyệt, không cửa sổ dòng lệnh.
2. Học sinh dùng iPhone quét QR, chạm tên mình và vào được phòng mà không gõ gì.
3. Đáp án đã báo "Đã lưu" luôn có trong bài nộp, kể cả khi tắt máy đột ngột, rớt Wi-Fi hoặc giáo viên đóng phòng đúng lúc đó.
4. Giáo viên nhìn màn hình đang thi là biết em nào cần giúp.
5. Tổ chức được đề ba phần theo cấu trúc tốt nghiệp THPT từ 2025 trên điện thoại.

### Không làm trong v0.2

- Chấm phần II và III trên phiếu giấy. **[Bạn chốt]**
- Nhiều phòng thi cùng lúc, nhiều máy chủ, tài khoản cloud, Internet trong giờ thi.
- Mua chứng chỉ ký app của Apple hoặc Microsoft.
- Bản cho Windows, Mac chip Apple và thử trên Android. Các bản này thuộc đợt sau, nhưng v0.2 không được chọn cách làm nào chặn đường chúng. **[Bạn chốt: Mac Intel và iPhone trước]**

### Coi là thất bại nếu

- Có trường hợp báo "Đã lưu" nhưng đáp án không có trong bài nộp.
- Đáp án đúng hoặc điểm lọt ra cổng học sinh trước khi công bố.
- App nói hoặc ngụ ý học sinh gian lận chỉ vì mất kết nối.
- Mất dữ liệu `v0.1.1` khi nâng cấp.

## 2. Hiện trạng đã kiểm tra

Chạy ngày 2026-12-20 trên Mac Intel, macOS 15.8, Python 3.12, Node 26:

| Kiểm tra | Kết quả |
|---|---|
| pytest | 35/35 đạt |
| ruff, mypy, eslint, tsc, vite build | đạt |
| vitest | **10/11**, lỗi "Cannot read properties of undefined (reading 'getItem')" ở màn hình vào phòng |

Lỗi vitest nhiều khả năng do `localStorage` trong môi trường test với Node 26. Chưa xác nhận trên bản Node khác.

### Lỗi làm mất đáp án

Các lỗi dưới đây tìm ra bằng cách đọc code. Khi lập plan đợt 1, L4, L6 và L7 đã **tái hiện được** bằng test tạm; các lỗi còn lại chưa. Việc đầu tiên khi sửa mỗi lỗi là viết test cho thấy nó hỏng.

| # | Chuyện xảy ra | Ở đâu |
|---|---|---|
| L1 | Mất mạng, chọn A (nằm trong hàng đợi). Có mạng lại, đổi sang B (gửi thẳng). Sau đó hàng đợi gửi A, và A đè lên B. | `StudentExamPage.tsx`, `handleSelectOption` |
| L2 | Đáp án được thêm vào hàng đợi trong lúc hàng đợi đang gửi có thể bị ghi đè và biến mất. | `StudentExamPage.tsx`, `flushPendingQueue` |
| L3 | Bấm nộp khi đáp án chưa gửi xong: gửi lỗi vẫn nộp, rồi xóa luôn hàng đợi. | `StudentExamPage.tsx`, `handleConfirmSubmit` |
| L4 | Giáo viên đóng phòng đúng lúc một đáp án đang ghi: đáp án được báo đã lưu nhưng không vào bài nộp. | `exam_service.py`, `close_exam_session` không lấy `EXAM_WRITE_LOCK` |
| L5 | Mất điện làm mất vài lần ghi cuối dù đã báo "Đã lưu". | `db/session.py`, `synchronous=NORMAL` |
| L6 | Xóa phòng thi xóa luôn bài làm, điểm và bản quét, kể cả khi đã công bố. | `exam_service.py`, `delete_exam_session` |
| L7 | Hai thao tác ghi nhật ký chồng nhau làm chuỗi băm rẽ nhánh, app báo nhật ký hỏng dù không ai sửa. Thêm khi lập plan. | `audit_service.py`, khóa nhả trước khi commit |
| L8 | Phòng đóng khi điện thoại còn đáp án chờ: màn hình thi bị gỡ và đáp án không bao giờ được gửi. Thêm khi lập plan. | `StudentJoinShell.tsx` |

Đo chi phí ghi trên máy này (200 lần commit nhỏ, SQLite 3.49.1):

| Chế độ | p50 | p95 |
|---|---|---|
| `NORMAL` (hiện tại) | 0,02 ms | 0,02 ms |
| `FULL` | 0,16 ms | 0,21 ms |
| `FULL` + `fullfsync` | 2,42 ms | 2,58 ms |

### Vấn đề khác

- Cùng một cổng mạng phục vụ cả quản trị và học sinh. Trang tài liệu API tự sinh (`/docs`) cũng mở ra Wi-Fi.
- QR chỉ chứa địa chỉ, không chứa mã phòng.
- Giới hạn số lần nhập sai PIN không hoạt động, vì mỗi lần gọi lại tạo một bộ đếm mới. Lỗi này tự hết khi bỏ PIN.
- Khi một học sinh im lặng 30 giây, bài bị khóa tới khi giáo viên mở. iPhone tự tắt màn hình cũng gây ra việc này. Trang chạy qua HTTP nên không thể yêu cầu iPhone giữ màn hình sáng.
- README ghi máy chủ dùng 5,21 MB RAM. Con số này không hợp lý với Python và FastAPI, cần đo lại.
- Cơ sở dữ liệu trên máy Mac này đang trống, nên không có dữ liệu thật cần chuyển. Máy Windows cũ có thể có.

## 3. Cách xây

| Cách | Được | Mất |
|---|---|---|
| **1. Tauri làm vỏ, giữ máy chủ Python** | Giữ phần đọc đề, chấm điểm, đề giấy và 35 test | App nặng hơn; phải quản lý tiến trình con |
| 2. Viết lại toàn bộ bằng Rust | Nhẹ, một chương trình | Bỏ phần lõi đã có test; lâu nhất |
| 3. Phần thi bằng Rust, phần còn lại Python | Phần trong giờ thi gọn | Hai chương trình cùng ghi một cơ sở dữ liệu |

**[Bạn chốt] Cách 1.** Gia cố phần lõi đang chạy ít rủi ro hơn viết lại.

## 4. App và hai cổng

```text
┌─ ExamGuard.app ───────────────────────────────┐
│ Cửa sổ Tauri ──► 127.0.0.1:<ngẫu nhiên>  quản trị
│      │ khởi chạy, theo dõi                     │
│      ▼                                         │
│ Máy chủ Python ──► 0.0.0.0:8000  chỉ học sinh ─┼──► Wi-Fi ──► iPhone
│      │                                         │
│      ▼  ExamGuardData (SQLite, ảnh, sao lưu)   │
└───────────────────────────────────────────────┘
```

### Hai ứng dụng web trong một tiến trình

- `create_app` được tách thành ứng dụng quản trị và ứng dụng học sinh. Cả hai dùng chung cơ sở dữ liệu, khóa ghi và bộ quản lý WebSocket.
- Ứng dụng học sinh **chỉ đăng ký** đường dẫn dành cho học sinh: trang học sinh, danh sách tên, vào phòng, lấy đề, lưu, đồng bộ, nộp, tín hiệu, kết quả của mình, ảnh trong đề. Yêu cầu quản trị gửi tới cổng này nhận 404 vì đường dẫn không tồn tại.
- Frontend build thành hai gói riêng. Gói học sinh không chứa mã trang quản trị.
- Tắt `/docs`, `/redoc` và `/openapi.json` ở cả hai cổng.
- WebSocket cũng tách: cổng học sinh từ chối vai trò giáo viên.

### Bỏ PIN **[Bạn chốt]**

- Mỗi lần mở app, Tauri sinh một khóa ngẫu nhiên và đưa cho máy chủ qua đầu vào chuẩn của tiến trình con, không qua tham số dòng lệnh. Cửa sổ app dùng khóa này để vào cổng quản trị.
- Trình duyệt trên cùng laptop mở cổng quản trị mà không có khóa chỉ thấy dòng "Hãy mở bằng app ExamGuard".
- Cổng quản trị kiểm tra tiêu đề `Host`, để trang web lạ không mượn trình duyệt gọi vào.
- Gỡ trang đăng nhập, đổi PIN, các API tương ứng và `allow_lan_teacher_console`.
- Hệ quả đã nói với người dùng: ai ngồi vào laptop đang mở khóa đều dùng được app. Tài liệu hướng dẫn nhắc khóa màn hình khi rời bàn.

### Vòng đời tiến trình

- Máy chủ đóng gói bằng PyInstaller dạng thư mục (`onedir`), không dùng dạng một tệp, vì dạng một tệp tạo thêm một tiến trình trung gian dễ bị bỏ sót khi tắt.
- Máy chủ báo sẵn sàng bằng một dòng JSON chứa số cổng. Quá 30 giây không thấy thì app hiện lỗi dễ hiểu và nút mở thư mục nhật ký.
- Máy chủ tự tắt an toàn khi đầu vào chuẩn đóng lại. Nhờ vậy app bị buộc tắt thì máy chủ cũng tắt.
- Máy chủ chết giữa chừng thì app tự chạy lại, tối đa 3 lần trong 5 phút, cùng cổng học sinh.
- Chỉ cho một bản app chạy trên một thư mục dữ liệu. Mở lần hai thì cửa sổ đang có được đưa lên trước.
- Đóng cửa sổ khi đang thi phải xác nhận, kèm lời giải thích rằng học sinh sẽ mất kết nối.
- Khi phòng đang chờ hoặc đang thi, app giữ cho laptop không tự ngủ.

### Cổng học sinh phải ổn định

Trình duyệt gắn dữ liệu lưu tạm với địa chỉ và cổng. Đổi cổng thì điện thoại không còn thấy đáp án đang chờ gửi. Vì vậy:

- Cổng học sinh được nhớ lại và dùng lại ở lần sau.
- Nếu cổng đang bận trong khi có buổi thi dở, app báo lỗi và chờ, không tự đổi cổng.
- Nếu địa chỉ Wi-Fi của laptop đổi, app hiện cảnh báo và QR mới.

### Thư mục dữ liệu **[Đề xuất]**

- `ExamGuardData` nằm cạnh app, đúng nghĩa portable: chép cả thư mục là chép cả dữ liệu.
- macOS có thể chạy app vừa tải từ một thư mục tạm chỉ đọc. App phát hiện việc này trước khi chạy máy chủ và hướng dẫn kéo app sang thư mục khác rồi mở lại.
- Không ghi được thì báo lỗi rõ ràng. App không âm thầm chuyển dữ liệu sang chỗ khác.

### Việc phải kiểm riêng trong cửa sổ Tauri

Cửa sổ Tauri không phải trình duyệt đầy đủ. Cần kiểm và nối lại: tải Excel, PDF và ảnh; chọn tệp để nhập; hộp thoại xác nhận (hiện dùng `window.confirm`); xem trước PDF. Trang nội dung không được cấp quyền gọi lệnh hệ thống của Tauri.

## 5. Học sinh vào phòng

**[Bạn chốt]** Quét QR, chạm tên, xác nhận. Không gõ mã.

```text
 12A1 · Kiểm tra 15 phút        Em là Nguyễn Văn An?
 ┌───────────────────────┐      ┌───────────────────────┐
 │ Tìm tên…              │      │  Đúng, vào phòng      │
 ├───────────────────────┤      └───────────────────────┘
 │ Nguyễn Văn An         │       Không phải, chọn lại
 │ Trần Thị Bình  Đã vào │
 └───────────────────────┘      → Chờ giáo viên cho vào lớp
```

### Quy tắc

1. QR chứa địa chỉ và mã phòng. Màn hình giáo viên cũng hiện địa chỉ ngắn cho máy không quét được; người gõ địa chỉ chỉ cần nhập thêm mã phòng.
2. Danh sách tên chỉ có khi phòng đang chờ hoặc đang thi, và chỉ trả về tên cùng trạng thái đã có người nhận. Hai em trùng tên thì hiện thêm mã học sinh.
3. Một tên chỉ có một máy giữ. Máy thứ hai chọn tên đó bị từ chối, và trường hợp này hiện trong mục "Cần xem" của giáo viên.
4. Một máy nhận tên thứ hai trong cùng buổi cũng hiện trong mục "Cần xem".
5. Khi chưa được cho vào, học sinh tự trả lại tên đã chọn nhầm. Sau khi được cho vào, chỉ giáo viên gỡ được, có ghi nhật ký.
6. "Cho cả lớp vào" chỉ duyệt những em không có vấn đề. Em trong mục "Cần xem" phải được duyệt riêng.
7. Em vào trễ khi đang thi nằm trong mục "Cần xem" và được duyệt riêng.
8. Cùng máy quét lại QR thì được mời tiếp tục bài đang làm. iPhone thường mở mỗi lần quét thành một tab mới, nên trường hợp này sẽ xảy ra nhiều.

### Đổi lại

Ai ở trong Wi-Fi lớp và có mã phòng đều xem được tên học sinh của lớp. Một em có thể cố ý nhận tên bạn. Bảo vệ ở đây là giáo viên có mặt, tên bị giữ ngay khi nhận và mục "Cần xem". App không khẳng định đã xác minh danh tính.

Thay đổi này **sửa một quy tắc bắt buộc** trong `AGENTS.md` ("mã tham gia cá nhân") và thay ADR-004. Khi triển khai phải cập nhật `AGENTS.md`, `SECURITY_AND_FAIRNESS.md`, `PRODUCT_REQUIREMENTS.md` (FR-07) và thêm ADR mới ghi rõ người dùng đã quyết.

Không phát mã mới nữa. Bảng mã cũ được giữ; các mã cũ dạng đọc được bị xóa trắng sau khi sao lưu, vì chúng không còn tác dụng.

## 6. Độ tin cậy

### Trên điện thoại (L1, L2, L3)

- Mọi đáp án đi qua **một hàng đợi duy nhất**, không có đường gửi thẳng. Mỗi câu chỉ giữ lựa chọn mới nhất chưa gửi.
- Hàng đợi được ghi vào bộ nhớ trình duyệt trước khi gửi. Một mục chỉ bị xóa khi máy chủ xác nhận đúng mục đó.
- Không nộp được khi hàng đợi còn đáp án. Màn hình ghi rõ "Còn 2 câu chưa gửi được" và tự thử lại.
- Trạng thái theo từng câu: đang gửi, đã lưu, chờ mạng. "Đã lưu" chỉ xuất hiện sau xác nhận của máy chủ.
- Lỗi mạng thì thử lại. Lỗi do quy tắc, ví dụ phòng đã đóng, thì dừng thử và giải thích, không lặp mãi.
- Nếu trình duyệt không cho lưu tạm (chế độ riêng tư), học sinh vẫn thi được và được báo không nên tải lại trang khi mất mạng.

### Trên máy chủ (L4, L5)

- Đóng phòng, mở bài, tạm dừng, tiếp tục và hủy đều lấy cùng khóa ghi với lưu đáp án. Lưu đáp án kiểm tra lại trạng thái phòng và giờ **bên trong** khóa.
- Dùng `synchronous=FULL`, thêm `fullfsync` trên macOS.
- Tín hiệu "còn kết nối" của 45 máy được giữ trong bộ nhớ và ghi gộp theo chu kỳ, vì nếu mỗi tín hiệu là một lần ghi chắc xuống đĩa thì chúng sẽ tranh chỗ với đáp án. Thay đổi trạng thái vẫn ghi ngay.
- Tự sao lưu trước khi bắt đầu và sau khi đóng phòng. Sao lưu lỗi thì cảnh báo, không chặn buổi thi.

### Sau khi app hoặc máy bị tắt ngang

Mở lại app thì buổi thi dở hiện ngay. App ước lượng thời gian gián đoạn từ tín hiệu cuối cùng và hỏi: "Bị gián đoạn khoảng 4 phút. Bù giờ cho cả lớp?" Giáo viên quyết định; việc bù giờ được ghi nhật ký. Học sinh không cần vào phòng lại.

### Xóa buổi thi (L6)

- Chưa có học sinh nào vào: xóa được.
- Đã có học sinh vào: chỉ ẩn khỏi danh sách, khôi phục được. Máy chủ từ chối xóa, không chỉ giấu nút.

### Mất kết nối lâu **[Bạn chốt]** (C1)

**Không tự khóa bài.** Em mất kết nối hiện trong mục "Cần chú ý" kèm thời gian. Có mạng lại thì làm tiếp ngay và đáp án chờ được gửi lên. Giáo viên vẫn khóa tay được. Tự khóa trở thành tùy chọn trong Cài đặt, mặc định tắt.

### Khi hết giờ **[Đề xuất]**

Hiện không có gì tự xảy ra khi đồng hồ về 0: máy chủ ngừng nhận đáp án, còn bài chỉ được thu khi giáo viên đóng phòng. v0.2 giữ quyền đóng phòng cho giáo viên, nhưng điện thoại khóa ô trả lời, gửi nốt hàng đợi rồi tự nộp. Màn hình giáo viên báo "Đã hết giờ, còn 2 em chưa nộp được" và đưa nút đóng phòng lên đầu. Em được cộng giờ riêng có mốc hết giờ riêng.

### Đáp án đến sau khi hết giờ **[Bạn chốt]** (C2)

Đáp án nằm chờ trên điện thoại khi hết giờ vẫn được gửi lên và lưu **riêng**, đánh dấu "đến muộn", không tự tính điểm. Giáo viên xem từng em và chọn nhận hoặc không trước khi duyệt điểm. Giờ ghi trên điện thoại chỉ để tham khảo, vì học sinh chỉnh được. Bài nộp gốc không đổi; nếu giáo viên nhận, hệ thống tạo phiên bản chấm mới có lý do.

## 7. Giao diện giáo viên

**[Bạn chốt]** Bốn mục, xoay quanh buổi thi.

| Mục | Có gì |
|---|---|
| **Buổi thi** | Danh sách buổi thi, nút tạo mới, và trong từng buổi: phòng chờ, đang thi, kết quả |
| **Lớp** | Lớp, học sinh, nhập từ Excel hoặc CSV |
| **Đề** | Nhập đề, sửa, duyệt; in đề giấy và quét phiếu |
| **Cài đặt** | Sao lưu, khôi phục, mạng và trợ giúp Wi-Fi, ngưỡng mất kết nối, nhật ký, phiên bản |

### Một buổi thi đi qua các màn hình

1. **Tạo:** chọn lớp, chọn đề, đặt thời gian, mở phòng. Chọn theo **đề** đã duyệt, không tích từng câu. Vẫn bỏ bớt câu được ở bước xem lại.
2. **Phòng chờ:** QR lớn chiếu được lên màn hình lớp, số em đã vào, mục "Cần xem", nút "Cho cả lớp vào" và "Bắt đầu".
3. **Đang thi:** thời gian còn lại, số em đang làm, đã nộp, mất mạng. Em cần chú ý luôn ở trên cùng. Có cộng giờ, tạm dừng, đóng phòng.
4. **Kết quả:** duyệt điểm, công bố, xuất Excel, phúc khảo. Có đường dẫn tới phiếu giấy của buổi thi.

Mở app khi có buổi thi dở thì vào thẳng buổi đó.

### Nguyên tắc

- Không hiện từ kỹ thuật như heartbeat, WebSocket, SQLite hay tên trạng thái tiếng Anh.
- Hành động khó đảo ngược phải xác nhận trong app và nói rõ hậu quả.
- Giữ bảng màu, phông chữ và quy tắc trợ năng trong `DESIGN.md`. Đây là sắp xếp lại, không phải đổi nhận diện.
- Tách các trang lớn và `client.ts` theo mục. Chỉ làm ở nơi phải sửa, không dọn chỗ không liên quan.

Trước khi viết các màn hình này, người dùng xem bản mẫu của phòng chờ và màn hình đang thi.

### Khái niệm "Đề"

Hiện ngân hàng chỉ là một danh sách câu có tên nhóm. v0.2 thêm **Đề**: một danh sách câu đã duyệt, có thứ tự, phần và điểm. Duyệt một tệp nhập tạo ra một Đề. Khi mở phòng, buổi thi giữ bản chụp riêng, nên sửa Đề sau đó không đổi buổi thi cũ. Nhóm câu hiện có được chuyển thành Đề tương ứng.

## 8. Ba phần của đề

**[Bạn chốt]** Đủ ba phần khi thi trên điện thoại. Phiếu giấy giữ nguyên phần I.

| Phần | Trên điện thoại | Đáp án lưu | Điểm mặc định |
|---|---|---|---|
| I. Chọn một | A, B, C, D như hiện nay | danh sách một phương án, giữ nguyên dạng cũ | 0,25 |
| II. Đúng/Sai | 4 ý a–d, mỗi ý có nút Đúng và Sai | mỗi ý: đúng, sai hoặc chưa chọn | đúng 1, 2, 3, 4 ý: 0,1; 0,25; 0,5; 1 |
| III. Trả lời ngắn | ô nhập với bàn phím số, có dấu trừ và dấu phẩy | chuỗi học sinh gõ, giữ nguyên | 0,5 |

Đề Toán 12 + 4 + 6 câu theo mức trên cho tổng 12 × 0,25 + 4 × 1 + 6 × 0,5 = 10. Mức điểm phần I và III khác nhau theo môn, nên giáo viên **sửa được điểm từng phần** khi tạo đề. Trước khi phát hành phải đối chiếu lại với văn bản gốc của Bộ (Quyết định 764/QĐ-BGDĐT); các nguồn thứ cấp tìm được không thống nhất ở phần III. Điểm thang 10 vẫn tính bằng điểm đạt chia điểm tối đa, nên đề chỉ có phần I cho kết quả như cũ.

### Quy tắc

- **Phần III chỉ nhận số** trong v0.2. **[Đề xuất]** So sánh theo giá trị: `12,5`, `12.5` và `12,50` là một. Không làm tròn. Giáo viên khai được nhiều đáp án chấp nhận. Luôn giữ và cho xem đúng những gì học sinh đã gõ.
- Ô nhập gửi khi học sinh dừng gõ hoặc rời ô, không gửi từng phím.
- Trộn câu chỉ trong cùng một phần. Trộn ý a–d theo lựa chọn trộn phương án. Thứ tự phần không đổi.
- Chấm vẫn là hàm thuần trên bài nộp gốc và phiên bản đáp án. Cách chấm mới có số phiên bản mới. Buổi thi cũ chấm lại phải ra đúng điểm cũ.
- Kết quả của học sinh hiện từng ý ở phần II.

### Nhập đề

- Nhận ra tiêu đề "PHẦN I", "PHẦN II", "PHẦN III". Số câu **bắt đầu lại từ 1 ở mỗi phần**, nên bảng đáp án phải khớp theo cả phần và số câu. Bộ đọc hiện tại chỉ khớp theo số câu, và sẽ gán nhầm đáp án nếu dùng cho đề ba phần.
- Đọc đáp án phần II dạng `a) Đ b) S…` hoặc `ĐSĐS`, và phần III dạng số.
- Không chắc thì để trống và đánh dấu cần xem. Không đoán.
- Tệp Excel mẫu có thêm cột dạng câu hỏi. Tệp cũ không có cột này vẫn nhập được như phần I.

### Phiếu giấy **[Đề xuất]**

Buổi thi có câu phần II hoặc III thì không tạo được đề giấy và phiếu tô, kèm lời giải thích. In một phần của đề sẽ cho ra điểm không so sánh được với các bạn thi trên điện thoại. Cần thi giấy thì tạo đề chỉ có phần I.

## 9. Dữ liệu và nâng cấp

- Chỉ thêm bảng và cột, không xóa. Mỗi bước nâng cấp đều sao lưu trước và có đường lùi đã thử.
- Cần thêm: dạng câu hỏi và phần trên phiên bản câu hỏi; đáp án tổng quát trên bản ghi trả lời và phiên bản đáp án; bảng Đề; thời điểm ẩn của buổi thi; đáp án đến muộn; dấu hiệu "Cần xem" lúc vào phòng.
- Bản ghi cũ không bị viết lại. Mã băm bài nộp và chuỗi nhật ký cũ phải còn kiểm được sau nâng cấp.
- Chỉ dùng một cách tạo bảng là Alembic. Bỏ lệnh tự tạo bảng khi khởi động, vì nó có thể che một bước nâng cấp bị thiếu.
- Bản sao lưu `v0.1.1` khôi phục được vào v0.2.

## 10. Kiểm chứng

- Một lệnh chạy toàn bộ kiểm tra trên macOS, tương đương `tools/verify.ps1`. Build frontend trước pytest. Sửa vitest cho Node đang dùng.
- L1 đến L6: mỗi lỗi có test hỏng trước khi sửa.
- Test quét cổng học sinh: không đường dẫn quản trị nào tồn tại; trước công bố, không phản hồi hay WebSocket nào chứa đáp án, điểm hoặc trường chỉ ra đúng sai. Gói web học sinh không chứa mã quản trị.
- Test tiến trình: buộc tắt app thì máy chủ tắt; buộc tắt máy chủ khi đang thi thì mở lại đủ đáp án.
- Đo tải 45 máy ảo với cấu hình ghi đĩa mới, đối chiếu từng xác nhận với dữ liệu. Mục tiêu p95 lưu đáp án dưới 1 giây. Báo số đo thật; thay số RAM sai trong README.

### Thử thật trước khi gọi là xong

Trên Mac Intel và iPhone thật, router không có Internet:

1. Vào phòng bằng QR; chọn nhầm tên rồi sửa; hai máy cùng chọn một tên. Nếu chỉ có một iPhone, máy thứ hai là trình duyệt trên máy khác.
2. Tắt Wi-Fi giữa bài, làm tiếp vài câu, đổi đáp án, bật lại; đối chiếu từng câu.
3. Để iPhone tự tắt màn hình, chuyển app, tải lại trang, quét QR lần nữa.
4. Buộc tắt app và rút nguồn laptop giữa bài, rồi mở lại. Việc rút nguồn do người dùng làm, với dữ liệu giả.
5. Đóng phòng khi iPhone đang mất mạng.
6. Đề ba phần từ tệp Word tới khi học sinh xem kết quả.
7. Chép app sang thư mục khác và mở lại, dữ liệu còn nguyên.

Phần nào chưa thử được thì ghi là chưa thử.

## 11. Thứ tự làm

Mỗi đợt có kế hoạch riêng, chạy được và thử được trước khi sang đợt sau.

| Đợt | Nội dung | Xong khi |
|---|---|---|
| 1. Không mất bài | Lệnh kiểm tra trên macOS, L1–L6, C1, C2, bù giờ, tự sao lưu | Test lỗi đều đạt; đo tải lại |
| 2. App Mac | Hai cổng, hai gói web, vỏ Tauri, bỏ PIN, vòng đời tiến trình | App mở trên Mac Intel; iPhone vào được trang học sinh |
| 3. Vào phòng bằng tên | Mục 5 | Thử thật bước 1 đến 5 |
| 4. Giao diện giáo viên | Mục 7, gồm khái niệm Đề | Người dùng tự đi trọn một buổi thi |
| 5. Đề ba phần | Mục 8 | Thử thật bước 6 |
| Sau v0.2 | Windows, Mac chip Apple, Android, phiếu giấy ba phần | Chưa lên lịch |

Đợt 1 đi trước vì đó là lý do của cả việc remaster, và không phụ thuộc vỏ app. Việc cài Rust và thư viện Tauri cần Internet, chỉ lúc phát triển.

## 12. Phần để người làm tự quyết

Tên bảng, cột và đường dẫn; cách chia tệp; thư viện Tauri cụ thể; chi tiết bố cục trong khuôn khổ mục 7; chu kỳ ghi gộp tín hiệu kết nối. Các lựa chọn này phải giữ đúng những quy tắc ở trên.
