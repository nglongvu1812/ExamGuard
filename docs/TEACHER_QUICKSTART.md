# Hướng dẫn sử dụng nhanh cho Giáo viên — ExamGuard (`v0.1.0-beta.1`)

Tài liệu tóm tắt quy trình tổ chức kiểm tra 1 lớp trên Windows Portable **không cần cài đặt và không cần Internet** (`EG-709`).

---

## 0. Trên máy Mac (v0.2, bản thử)

1. Chép **ExamGuard.app** vào một thư mục riêng ghi được, ví dụ tạo thư mục `ExamGuard` trong thư mục nhà (Finder > Đi > Nhà). Đừng để trong **Tài liệu** hay **Màn hình nền** nếu máy bật iCloud Drive cho hai chỗ đó, vì iCloud sẽ tải bài làm của học sinh lên mạng. Đừng chạy thẳng từ thư mục Tải về hoặc từ tệp nén.
2. Lần mở đầu tiên: app chưa ký nên macOS chặn. Bấm chuột phải vào app, chọn **Mở**, rồi **Mở** lần nữa. Nếu vẫn bị chặn (macOS 15 trở lên), vào **Cài đặt hệ thống > Quyền riêng tư & Bảo mật**, kéo xuống và bấm **Vẫn mở**. Các lần sau chỉ cần nhấp đúp.
3. Nếu macOS hỏi về kết nối mạng, chọn **Cho phép**. Không cho phép thì điện thoại học sinh không vào được.
4. Trang giáo viên hiện ngay trong cửa sổ app, không cần mã PIN, không mở trình duyệt. Ai dùng được máy đang mở app thì dùng được trang giáo viên, nên hãy **khóa màn hình** (Control + Command + Q) khi rời máy.
5. Dữ liệu nằm trong thư mục **`ExamGuardData`** ngay cạnh app. Muốn chuyển máy, đóng app rồi chép cả app và thư mục này. Chỉ chép mình app thì app mở ra trống, vì dữ liệu còn ở chỗ cũ.
6. Đang có phòng chờ hoặc đang thi mà đóng cửa sổ, app sẽ hỏi lại. Trong lúc đó máy không tự ngủ, nhưng **gập màn hình thì máy vẫn ngủ**: hãy để mở và cắm sạc.

Các bước 1–4 ở mục 1 dưới đây là cho bản Windows v0.1. Từ mục 2 trở đi dùng chung.

## 1. Khởi chạy lần đầu (Windows, v0.1)

1. Giải nén tệp `ExamGuard-v0.1.0-beta.1-win64-portable.zip` vào một thư mục có quyền ghi (ví dụ `D:\ExamGuard\`).
   > Không giải nén vào `C:\Program Files\` để tránh thiếu quyền ghi dữ liệu.
2. Chạy tệp **`ExamGuard.exe`**.
   - Nếu Windows SmartScreen hiện cảnh báo ứng dụng chưa ký số chứng thư thương mại (`beta`), bấm **More info -> Run anyway**.
   - Nếu Windows Firewall hỏi quyền mở mạng nội bộ, tick **Private networks -> Allow access**.
3. Trình duyệt tự mở giao diện quản trị tại `http://127.0.0.1:8000/` (cửa sổ đen nhỏ là máy chủ nền — **không tắt cửa sổ này khi đang coi thi**, chỉ đóng khi đã kết thúc hoặc nhấn `Ctrl+C` để dừng an toàn).
4. Toàn bộ CSDL SQLite, ảnh đề, phiếu OMR, biên nhận và bản sao lưu nằm gọn trong thư mục **`ExamGuardData`** cạnh `ExamGuard.exe`.

---

## 2. Quy trình 5 bước tổ chức một buổi kiểm tra

### Bước 1 — Nhập danh sách lớp (`/classes`)
- Tạo lớp mới (ví dụ `12A1 · 2026-2027`).
- Nhập học sinh thủ công hoặc bấm **Import Excel/CSV** (`dry-run` xem trước, kiểm tra trùng mã/sai định dạng trước khi lưu).
- Có thể **Lưu trữ (Archive)** học sinh chuyển lớp mà vẫn bảo toàn lịch sử điểm cũ.

### Bước 2 — Nhập đề & duyệt ngân hàng câu hỏi (`/questions`)
- Tải lên đề gốc định dạng **`.docx`**, **`.pdf`** hoặc **`.xlsx`** (chọn mẫu Excel tương ứng).
- Kiểm tra màn hình đối chiếu song song **Nội dung thô ↔ Bản hiển thị toán KaTeX/hình ảnh**.
- Câu hỏi nào thiếu đáp án chuẩn hoặc tệp PDF scan ít chữ (`ANSWER_NOT_FOUND`, `MULTIPLE_KEYS_DETECTED`, `PDF_LOW_TEXT_DENSITY_OCR_NEEDED`) hệ thống sẽ giữ ở trạng thái **chờ xác minh** (tuyệt đối không tự đoán). Giáo viên chỉnh tay/chọn đáp án đúng rồi bấm **Duyệt vào ngân hàng**.

### Bước 3 — Tạo kỳ thi & Mở phòng chờ (`/exams/new`)
- Chọn Lớp, chọn các câu đã duyệt, cấu hình thời gian làm bài, chế độ trộn đề/đáp án, và ngưỡng cảnh báo mất kết nối. Ô **Tự khóa khi mất kết nối** mặc định là 0, tức là tắt.
- Chọn **Mở phòng chờ**:
  - Màn hình hiện **mã QR**, **địa chỉ ngắn** và **mã phòng**. Học sinh quét QR, chạm tên mình, bấm **Đúng, vào phòng**. Không cần phát mã riêng cho từng em.
  - Học sinh mở bằng địa chỉ ngắn thì gõ mã phòng 6 ký tự trước.
  - Mục **Cần xem** liệt kê em cần thầy/cô nhìn lại: *Có máy khác chọn tên này*, *Máy này đã chọn một tên khác*, *Vào khi đang thi*, *Máy mới nhận lại tên này, chờ thầy/cô cho vào*. Bấm **Cho vào** hoặc **Đã xem**.
  - Bấm **Cho cả lớp vào** sau khi đối chiếu sĩ số thật. Em trong mục Cần xem không được cho vào theo cách này, phải duyệt riêng.
  - Em chọn nhầm tên khi còn chờ thì tự bấm **Em chọn nhầm tên**. Đã được cho vào rồi thì thầy/cô bấm **Gỡ tên khỏi máy này** kèm lý do (tối thiểu 3 ký tự); cũng dùng nút này khi em đổi điện thoại. Sau khi gỡ, máy mới chạm tên em sẽ hiện trong **Cần xem**; nhìn đúng em đang cầm máy rồi mới bấm **Cho vào**. Bài làm và đồng hồ của em giữ nguyên.

### Bước 4 — Bắt đầu thi & Giám sát (`/exams/new`)
- Bấm **Bắt đầu làm bài** — đồng hồ đếm ngược chạy chuẩn xác phía máy chủ.
- Trong bảng giám sát:
  - Dữ liệu chuyển tab (`APP_HIDDEN`), mất kết nối tạm thời (`SUSPECTED` / `DISCONNECTED`) chỉ là **tín hiệu cần kiểm tra** — **không kết luận gian lận tự động**.
  - Nếu thầy/cô đã khóa một em hoặc bật tự khóa (`LOCKED_PENDING_REVIEW`), mở **Ngăn sự cố** xem lịch sử lưu bài cuối cùng rồi chọn **Mở khóa cho làm tiếp**, **Cộng thêm giờ**, hoặc **Kết thúc bài** kèm lý do.
  - Có thể **Tạm dừng cả phòng** hoặc **Đóng phòng thu bài** bất kỳ lúc nào.

### Bước 5 — Đề giấy dự phòng & Chấm phiếu OMR (`/paper`) — Tùy chọn công bằng
- Với học sinh không có điện thoại hoặc khu vực rớt Wi-Fi:
  1. Bấm **Sinh mã đề giấy** (ví dụ 4 mã `101..104`) — thứ tự tráo xác định ánh xạ ngược về cùng ngân hàng câu/đáp án.
  2. Bấm **Tải PDF Đề in (A4)** và **Tải Phiếu tô OMR (A4)** để in cho học sinh.
  3. Sau khi thu bài giấy, tải ảnh chụp/scan phiếu tô lên màn hình `/paper`. Các ô tô đúp, nét mờ hoặc thiếu góc định vị đều được gắn cờ để giáo viên kiểm tra trực quan rồi xác nhận đưa vào **cùng bảng điểm chung** (hệ thống chặn ghi đè bài thi online của học sinh đã nộp trực tuyến).

---

### Khi có sự cố trong giờ thi
- **Laptop tắt hoặc ngủ:** mở lại ExamGuard trên cùng thư mục dữ liệu. Buổi thi đang tạm dừng và hiện câu hỏi "Bù giờ cho cả lớp?". Chọn **Bù giờ và tiếp tục** hoặc **Tiếp tục, không bù giờ**. Trên máy Mac, điện thoại tự nối lại. Trên Windows chưa thử; nếu địa chỉ phòng đổi, cho các em mở lại địa chỉ mới.
- **Cần chú ý:** danh sách em đang mất kết nối và bao lâu. Đây là tín hiệu kỹ thuật, thầy/cô chỉ cần hỏi thăm em đó.
- **Muốn cộng giờ cho một em:** cộng trước khi đồng hồ của em về 0. Hết giờ, điện thoại tự nộp bài và không cộng thêm được nữa. Em mất mạng vẫn làm bài tiếp được trên điện thoại.
- **Đã hết giờ, còn em chưa nộp được:** chờ các em có mạng lại, hoặc bấm **Đóng phòng thu bài**. Đáp án tới sau đó vẫn được giữ để thầy/cô xét.

---

## 3. Chấm điểm, Sửa đáp án, Công bố & Phúc khảo (`/results`)

1. Sau khi đóng phòng (`CLOSED`), bấm **Chấm điểm tự động**.
2. Kiểm tra phổ điểm và rà soát bài chưa nộp hoàn tất. Nếu phát hiện câu sai đề cần chỉnh đáp án chuẩn, cập nhật đáp án kèm **lý do** — hệ thống tạo **phiên bản chấm mới (`ScoreVersion v2`)** và lưu vết đầy đủ, **không sửa đè dữ liệu nộp gốc**.
   - Nếu có mục **Đáp án đến muộn**, xem từng em, ghi lý do rồi chọn **Nhận đáp án** hoặc **Không nhận**. Xét hết mới duyệt được kết quả. Sau khi duyệt, máy chủ không nhận thêm đáp án. Giờ trên điện thoại chỉ để tham khảo vì học sinh chỉnh được.
3. Chỉ khi bấm **Duyệt kết quả (`REVIEWED`)** rồi **Công bố (`PUBLISHED`)**, học sinh mới được phép xem điểm, đáp án đúng và tải **Biên nhận PDF / Thẻ chia sẻ PNG đã che PII**.
4. Khi học sinh cần đối chiếu, mở **Hồ sơ Phúc khảo** của từng em để kiểm tra mã đề đảo, lịch sử từng lần lưu bài, biến đổi đáp án/điểm và chuỗi chữ ký kiểm toán `AuditEvent`.

---

## 4. Sao lưu & Khôi phục thảm họa (`/settings`)

- ExamGuard tự sao lưu trước khi bắt đầu và sau khi đóng phòng. Nếu không sao lưu được, trang giám sát hiện cảnh báo và buổi thi vẫn chạy. Các bản sao lưu không tự xóa, thỉnh thoảng thầy/cô nên dọn bớt.
- Buổi thi đã có học sinh chỉ **Ẩn** được. Xem lại ở trang kết quả: đánh dấu **Hiện buổi thi đã ẩn**, rồi bấm **Khôi phục**.
- Muốn tự tạo thêm, bấm **Tạo bản sao lưu đầy đủ (.zip)** — chứa SQLite DB chuẩn + đề gốc + ảnh + biên nhận + đề/scan OMR có kiểm tra toàn vẹn `SHA-256`.
- Nút **Kiểm tra thử** cho biết một bản sao lưu còn nguyên vẹn không. Trong app **chưa có** nút khôi phục từ tệp `.zip`.
- Khi cần chuyển sang laptop mới: đóng ExamGuard, rồi chép cả app và thư mục `ExamGuardData` sang máy mới.

---

## 5. Xử lý nhanh sự cố hay gặp

- **Mất điện hoặc tắt đột ngột:** mở lại ExamGuard trên cùng thư mục dữ liệu. Các câu đã báo "Đã lưu" được ghi xuống đĩa trước khi báo. Buổi thi sẽ tạm dừng và hỏi có bù giờ không. Nhóm phát triển mới thử bằng cách tắt ngang ứng dụng, chưa thử rút điện thật.
- **Ổ đĩa báo đầy (`507` / không ghi được):** Giải phóng dung lượng ổ đĩa trước khi sao lưu tiếp; CSDL thi đang mở không bị hỏng.
- **Phát hành thử nghiệm (`Beta`):** Mọi kết quả sử dụng điểm chính thức cần tuân thủ quy chế kiểm tra hiện hành của nhà trường và Bộ GD&ĐT.
