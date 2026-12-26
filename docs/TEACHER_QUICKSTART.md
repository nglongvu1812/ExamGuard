# Hướng dẫn sử dụng nhanh cho Giáo viên — ExamGuard 1.1

Tổ chức kiểm tra một lớp bằng laptop của thầy/cô và điện thoại học sinh, **không cần cài đặt và không cần Internet**.

---

## 0. Trên máy Mac (chip Intel)

1. Chép **ExamGuard.app** vào một thư mục riêng ghi được, ví dụ tạo thư mục `ExamGuard` trong thư mục nhà (Finder > Đi > Nhà). Đừng để trong **Tài liệu** hay **Màn hình nền** nếu máy bật iCloud Drive cho hai chỗ đó, vì iCloud sẽ tải bài làm của học sinh lên mạng. Đừng chạy thẳng từ thư mục Tải về hoặc từ tệp nén.
2. Lần mở đầu tiên: app chưa ký nên macOS chặn. Bấm chuột phải vào app, chọn **Mở**, rồi **Mở** lần nữa. Nếu vẫn bị chặn (macOS 15 trở lên), vào **Cài đặt hệ thống > Quyền riêng tư & Bảo mật**, kéo xuống và bấm **Vẫn mở**. Các lần sau chỉ cần nhấp đúp.
3. Nếu macOS hỏi về kết nối mạng, chọn **Cho phép**. Không cho phép thì điện thoại học sinh không vào được.
4. Trang giáo viên hiện ngay trong cửa sổ app, không cần mã PIN, không mở trình duyệt. Ai dùng được máy đang mở app thì dùng được trang giáo viên, nên hãy **khóa màn hình** (Control + Command + Q) khi rời máy.
5. Dữ liệu nằm trong thư mục **`ExamGuardData`** ngay cạnh app. Muốn chuyển máy, đóng app rồi chép cả app và thư mục này. Chỉ chép mình app thì app mở ra trống, vì dữ liệu còn ở chỗ cũ.
6. Đang có phòng chờ hoặc đang thi mà đóng cửa sổ, app sẽ hỏi lại. Trong lúc đó máy không tự ngủ, nhưng **gập màn hình thì máy vẫn ngủ**: hãy để mở và cắm sạc.

## 1. Trên máy Windows

1. Giải nén tệp `ExamGuard-v1.1.0-win64-portable.zip` vào một thư mục có quyền ghi (ví dụ `D:\ExamGuard\`).
   > Không giải nén vào `C:\Program Files\` để tránh thiếu quyền ghi dữ liệu.
2. Chạy tệp **`ExamGuard.exe`**.
   - Nếu Windows SmartScreen hiện cảnh báo ứng dụng chưa ký số, bấm **More info -> Run anyway**.
   - Nếu Windows Firewall hỏi quyền mở mạng nội bộ, tick **Private networks**, tick cả **Public networks** nếu Windows đang xếp mạng của lớp là Public, rồi bấm **Allow access**. Sau khi lên từ bản 1.0, Windows hỏi lại một lần nữa.
3. Trang giáo viên hiện ngay trong cửa sổ app, không cần mã PIN. Ai dùng được máy đang mở app thì dùng được trang giáo viên, nên hãy **khóa màn hình** (Windows + L) khi rời máy.
   - Đang có phòng chờ hoặc đang thi mà đóng cửa sổ, app sẽ hỏi lại. Đóng app là máy chủ dừng.
   - Máy thiếu WebView2 (hiếm, thường là Windows 10 cũ) thì app mở bằng trình duyệt kèm một cửa sổ đen. Khi đó **đừng tắt cửa sổ đen lúc đang thi**.
4. Toàn bộ CSDL SQLite, ảnh đề, phiếu OMR, biên nhận và bản sao lưu nằm gọn trong thư mục **`ExamGuardData`** cạnh `ExamGuard.exe`.

---

## 2. Tổ chức một buổi kiểm tra

App có năm mục: **Tổng quan**, **Lớp học**, **Ngân hàng đề**, **Lịch sử & Kết quả**, **Cài đặt**. Trang Tổng quan có buổi đang mở, quy trình 3 bước, địa chỉ và mã QR cho học sinh. Mở app khi còn một buổi thi dở thì app vào thẳng buổi đó.

### Bước 1. Lớp học

- Bấm **Thêm lớp**, ví dụ `12A1`, năm học `2026-2027`.
- Bấm **Thêm học sinh** để thêm từng em, hoặc **Nhập Excel, CSV** để nhập cả danh sách. App cho xem trước và báo mã trùng, sai định dạng trước khi lưu.
- Em chuyển lớp thì **lưu trữ**; điểm cũ còn nguyên.

### Bước 2. Ngân hàng đề

- Bấm **Nhập đề từ tệp**, chọn tệp Word (`.docx`), PDF hoặc Excel (`.xlsx`). Mỗi tệp thành một đề mang tên tệp.
- Khung **câu chờ xem** hiện bản học sinh sẽ thấy và chữ trong tệp gốc. Bấm **Duyệt n câu đã rõ** cho các câu app đọc chắc chắn.
- Câu thiếu đáp án, hoặc có chỗ app đọc chưa chắc, ở lại trong khung. App không đoán đáp án. Câu đúng/sai thì chọn Đúng hoặc Sai cho từng ý; câu trả lời ngắn thì gõ đáp số. Thầy/cô so với tệp gốc, chọn đáp án, sửa chữ nếu cần, rồi bấm **Duyệt câu này**.
- Đề sửa được bất kỳ lúc nào: đổi tên, đưa câu lên xuống, bỏ câu, thêm câu từ đề khác, ẩn. Buổi thi đã tạo không đổi theo.

### Bước 3. Tạo bài kiểm tra và mở phòng

- Ở mục **Tổng quan**, bấm **Tạo bài kiểm tra**, chọn lớp, đề, số phút rồi mở phòng. Trộn câu, trộn đáp án và bỏ bớt câu nằm trong phần tùy chọn.
- Màn hình phòng chờ hiện **mã QR**, **địa chỉ ngắn** và **mã phòng**, chiếu được lên màn hình lớn. Học sinh quét QR, chạm tên mình, bấm **Đúng, vào phòng**. Em mở bằng địa chỉ ngắn thì gõ mã phòng 6 ký tự trước.
- Mục **Cần xem** liệt kê em cần thầy/cô nhìn lại: *Có máy khác chọn tên này*, *Máy này đã chọn một tên khác*, *Vào khi đang thi*, *Máy mới nhận lại tên này, chờ thầy/cô cho vào*. Bấm **Cho vào** hoặc **Đã xem**.
- Bấm **Cho cả lớp vào** sau khi đối chiếu sĩ số thật. Em trong mục Cần xem phải được duyệt riêng.
- Em chọn nhầm tên khi còn chờ thì tự bấm **Em chọn nhầm tên**. Đã được cho vào rồi, hoặc khi em đổi điện thoại, thầy/cô bấm **Gỡ tên khỏi máy này** kèm lý do. Máy mới chạm tên em sẽ hiện trong **Cần xem**; nhìn đúng em đang cầm máy rồi mới bấm **Cho vào**. Bài làm và đồng hồ của em giữ nguyên.

### Bước 4. Đang thi

- Bấm **Bắt đầu làm bài**. Đồng hồ do laptop giữ.
- Bốn con số cho biết bao nhiêu em đang làm, đã nộp, mất mạng, chưa vào. **Cần chú ý** ở trên cùng ghi tên em cần giúp và lý do. Đây là tín hiệu kỹ thuật, thầy/cô chỉ cần hỏi thăm em đó.
- **Cộng giờ cả lớp**: chọn số phút và ghi lý do. Em đã nộp thì không được mở lại bài.
- Bấm **Xem** cạnh tên một em để cộng giờ riêng, tạm khóa, mở khóa hoặc kết thúc bài của em đó, đều kèm lý do.
- **Tạm dừng** và **Đóng phòng thu bài** dùng được bất kỳ lúc nào.

### Phiếu giấy cho em không có điện thoại (tùy chọn)

- Trong buổi thi, mở **Phiếu giấy của buổi này** (ở màn kết quả là nút **Phiếu giấy**), tạo mã đề giấy rồi in đề và phiếu tô.
- Thu bài xong, đưa ảnh chụp phiếu tô vào cùng trang. Ô tô đúp, nét mờ hoặc thiếu góc được đánh dấu để thầy/cô nhìn lại rồi mới xác nhận vào bảng điểm chung. Bài em đã nộp trên điện thoại không bị ghi đè.

---

### Khi có sự cố trong giờ thi
- **Laptop tắt hoặc ngủ:** mở lại ExamGuard trên cùng thư mục dữ liệu. Buổi thi đang tạm dừng và hiện câu hỏi "Bù giờ cho cả lớp?". Chọn **Bù giờ và tiếp tục** hoặc **Tiếp tục, không bù giờ**. Trên máy Mac, điện thoại tự nối lại. Trên Windows chưa thử; nếu địa chỉ phòng đổi, cho các em mở lại địa chỉ mới.
- **Cần chú ý:** danh sách em đang mất kết nối và bao lâu. Đây là tín hiệu kỹ thuật, thầy/cô chỉ cần hỏi thăm em đó.
- **Muốn cộng giờ cho một em:** cộng trước khi đồng hồ của em về 0. Hết giờ, điện thoại tự nộp bài và không cộng thêm được nữa. Em mất mạng vẫn làm bài tiếp được trên điện thoại.
- **Đã hết giờ, còn em chưa nộp được:** chờ các em có mạng lại, hoặc bấm **Đóng phòng thu bài**. Đáp án tới sau đó vẫn được giữ để thầy/cô xét.

---

## 3. Chấm điểm và công bố

Sau khi đóng phòng, cùng trang buổi thi chuyển sang kết quả. Mỗi lúc chỉ có một nút chính cho bước tiếp theo.

1. **Chấm điểm.**
2. Nếu có mục **Đáp án đến muộn**, xem từng em, ghi lý do rồi chọn **Nhận đáp án** hoặc **Không nhận**. Xét hết mới duyệt được. Giờ trên điện thoại chỉ để tham khảo vì học sinh chỉnh được.
3. Câu nào sai đáp án thì sửa đáp án đúng kèm lý do. App chấm lại và giữ cả lần chấm cũ; bài học sinh đã nộp không bị sửa.
4. **Duyệt điểm.** Từ lúc này app không nhận thêm đáp án đến muộn.
5. **Công bố.** Lúc này học sinh mới xem được điểm và đáp án đúng. Công bố rồi không thu lại được.

Bấm **Tải Excel** ngay trên trang này để lấy bảng điểm. Buổi đã xong nằm trong mục **Lịch sử & Kết quả**. Bấm **Xem bài** cạnh tên một em để xem lịch sử bài của em khi cần đối chiếu.

---

## 4. Cài đặt

- **Sao lưu:** app tự sao lưu trước khi bắt đầu làm bài và sau khi đóng phòng. Nếu không sao lưu được, màn hình đang thi báo và buổi thi vẫn chạy. Muốn có thêm một bản thì bấm **Sao lưu ngay**. Bản sao lưu không tự xóa, thỉnh thoảng thầy/cô nên dọn bớt. Bản sao lưu có tên và bài làm của học sinh, hãy cất ở nơi chỉ mình mở được.
- **Kiểm tra** cho biết một bản sao lưu còn dùng được không. App **chưa có** nút khôi phục từ bản sao lưu.
- **Mạng Wi-Fi:** laptop nối nhiều mạng thì chọn mạng học sinh đang dùng; mã QR đổi theo. Phần này cũng có các bước kiểm tra khi điện thoại không mở được trang thi.
- **Wi-Fi của máy này:** lớp nhỏ, khoảng 8 em, có thể dùng Wi-Fi do laptop Windows tự phát, không cần Internet. Bấm **Phát Wi-Fi từ máy này** ở phòng chờ hoặc ở đây; học sinh quét mã Wi-Fi trước, mã phòng sau. Chức năng này chưa thử trên máy Windows thật. Trên Mac, app hiện các bước bật tay.
- **Ngưỡng mất kết nối:** bao lâu không có tín hiệu thì báo. **Tự tạm khóa bài khi mất mạng lâu** mặc định tắt.
- **Phiên bản:** khi mở app và máy có mạng, app xem có bản mới không. Có thì trang Tổng quan hiện một dòng báo; bấm vào rồi bấm nút cập nhật, chờ app tự đóng và mở lại. Lớp, đề và bài làm giữ nguyên. Đang có phòng chờ hoặc đang thi thì app không kiểm tra và không cập nhật. Có thể tắt việc tự kiểm tra. Bản v0.1 chưa có chức năng này nên phải thay tay một lần: đóng app, giữ một bản sao của `ExamGuardData`, rồi chép thư mục đó sang cạnh app mới.
- **Nhật ký** ghi mọi việc đã làm và tự kiểm tra xem có bị sửa bên ngoài app không.
- Buổi thi đã có học sinh chỉ **ẩn** được. Xem lại ở mục Lịch sử & Kết quả: đánh dấu **Hiện buổi thi đã ẩn**, rồi bấm **Khôi phục**.
- Chuyển sang laptop mới: đóng app, chép cả app và thư mục `ExamGuardData` sang máy mới.

---

## 5. Xử lý nhanh sự cố hay gặp

- **Mất điện hoặc tắt đột ngột:** mở lại ExamGuard trên cùng thư mục dữ liệu. Câu đã báo "Đã lưu" được ghi xuống đĩa trước khi báo. Buổi thi sẽ tạm dừng và hỏi có bù giờ không. Nhóm phát triển mới thử bằng cách tắt ngang ứng dụng, chưa thử rút điện thật.
- **Báo ổ đĩa đầy hoặc không ghi được:** giải phóng dung lượng rồi sao lưu lại. Dữ liệu buổi thi đang mở không bị hỏng.
- **Dùng cho điểm chính thức:** Mọi kết quả sử dụng điểm chính thức cần tuân thủ quy chế kiểm tra hiện hành của nhà trường và Bộ GD&ĐT.
