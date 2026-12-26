# Changelog — ExamGuard

## v1.1.0 (chưa phát hành)

- Bản Windows có cửa sổ riêng như bản Mac: không còn cửa sổ đen, không mở tab trình duyệt. Đóng app là máy chủ dừng; đang có phòng chờ hoặc đang thi thì app hỏi trước.
- Máy chủ gặp sự cố giữa giờ thì app tự chạy lại, học sinh vẫn dùng địa chỉ cũ.
- Bản 1.0.0 tự cập nhật lên được. Sau lần đó Windows hỏi tường lửa lại một lần.

Chưa thử được: điện thoại thật, laptop Windows, Windows 10.

## v1.0.0 (2026-12-26)

Gồm mọi thay đổi của v0.2 (đợt 1 đến 7) và những việc dưới đây.

- Đọc và chấm được đề ba phần của Bộ: chọn một phương án, đúng/sai bốn ý, trả lời ngắn. Bảng đáp án cuối đề được đọc cho cả ba phần.
- Một tệp Word có nhiều đề thì tách thành từng đề.
- Đọc được công thức MathType 4 trở lên, chữ gạch chân trong đề ngữ âm và đoạn văn dùng chung cho nhiều câu.
- App tự tìm bản mới khi có mạng và cập nhật bằng một nút. Không kiểm tra, không cập nhật khi có phòng chờ hoặc đang thi. Tắt được trong Cài đặt.
- Bỏ được câu nháp không dùng. App nhớ mạng đã chọn cho mã QR. Bật Wi-Fi khi đã có em vào phòng thì app hỏi trước.
- Cả lớp vào phòng cùng lúc qua một địa chỉ mạng không còn bị báo "Thử sai quá nhiều lần".
- Mỗi bản dựng kèm nguyên văn giấy phép của các thư viện.
- Sửa lỗi trên Windows: đề quét không đọc được khi app nằm trong thư mục có dấu tiếng Việt; bước cập nhật có thể treo khi chạy thử bản mới.

Chưa thử được: điện thoại thật, phát Wi-Fi từ laptop Windows thật, rút nguồn thật. App chưa ký số. Bản Mac chỉ cho máy Intel.

## v0.2, đợt 7: Phát Wi-Fi từ laptop (phát hành trong 1.0.0, chưa thử trên Windows thật)

- Trên Windows, nút "Phát Wi-Fi từ máy này" ở phòng chờ và Cài đặt tạo một Wi-Fi riêng cho lớp nhỏ, không cần Internet. Có mã QR, tên, mật khẩu và số máy đang nối.
- Màn phóng to cho cả lớp hiện hai mã: vào Wi-Fi rồi vào phòng thi.
- Lớp hơn 8 em thì app khuyên dùng bộ phát Wi-Fi riêng trước khi bật.
- Wi-Fi tự tắt khi đang thi thì app báo ngay là do máy này, có nút phát lại với tên và mật khẩu cũ.
- Trên Mac app hướng dẫn các bước bật tay.
- Laptop Windows không tự ngủ khi có phòng chờ hoặc đang thi.
- Sửa lỗi trên Windows: mạng do máy tự phát bị nhận nhầm là Wi-Fi thường, nên mã QR có thể trỏ sai địa chỉ.

## v0.2, đợt 6: Tự đọc nhiều kiểu đề (phát hành trong 1.0.0)

- Nhập Word và PDF nhận ra nhiều cách trình bày hơn: số câu do Word tự đánh, phương án xếp ngang, đề hai cột, bảng đáp án ngang, dọc hoặc "1.A 2.B". Chạy trên máy, không cần mạng, không có màn hình riêng.
- Đọc được đề PDF là bản quét. Công thức và chỗ không rõ giữ thành ảnh. Mọi câu từ bản quét đều nhắc thầy/cô so lại và hiện phần trang gốc ngay bên dưới. Trên Mac cần macOS 15 trở lên.
- Lời giải, đầu trang và chân trang không còn lọt vào câu hỏi như trước. Riêng bản quét vẫn có thể sót một ít.
- Màn duyệt sửa được chữ của phương án và thêm được phương án máy đọc sót.
- Máy không đoán đáp án: chỗ không rõ thì để thầy/cô chọn.

## v0.2, đợt 5: Công thức chuẩn (phát hành trong 1.0.0)

- Công thức trong tệp Word hiện đúng ở phần duyệt đề, bài thi, kết quả và đề giấy: tích phân, hệ phương trình, ma trận, giới hạn, vectơ, mũi tên phản ứng. Chỗ nào máy không chắc thì câu đó có cảnh báo.
- Chỉ số trên và dưới gõ trong chữ Word không còn bị mất: H₂SO₄, SO₄²⁻, x², ²³⁸₉₂U. Đọc được chữ Hy Lạp gõ bằng phông Symbol.
- Công thức gõ kiểu LaTeX giữa hai dấu `$`, cả công thức hóa học `\ce{...}`, được vẽ thành công thức. "$5 và $10" vẫn là tiền.
- Biểu đồ cột, đường, tròn, tọa độ trong Word được vẽ lại thành ảnh và luôn nhắc thầy/cô so với bản gốc. Biểu đồ khác và hình vẽ bằng công cụ của Word thì báo chưa lấy được, không lẳng lặng bỏ qua.
- Đề giấy in được chỉ số, phân số, căn, vectơ; ảnh đủ nét được in to hơn.
- Phương án chỉ gạch chân một phần (đề ngữ âm tiếng Anh) không còn bị coi là đáp án đúng.
- Thẻ kết quả và phiếu tô dạng ảnh không còn ô vuông thay cho chữ có dấu.

## v0.2, đợt 4: Giao diện giáo viên (phát hành trong 1.0.0)

- Còn bốn mục: Buổi thi, Lớp, Đề, Cài đặt. Một buổi thi có một địa chỉ duy nhất từ phòng chờ tới công bố điểm.
- Đề là một danh sách câu có thứ tự. Nhập một tệp là có một đề, dùng lại được cho nhiều buổi. Câu hỏi cũ được gom thành đề theo tên ngân hàng cũ.
- Màn hình đang thi có bốn con số và mục "Cần chú ý" ghi rõ em nào cần giúp, vì sao. Cộng giờ được cho cả lớp.
- Chấm, duyệt, công bố nằm ngay trong buổi thi, mỗi lúc một nút chính.
- Chữ trên màn hình không còn từ kỹ thuật và tên trạng thái tiếng Anh. Giờ nộp hiện theo giờ của máy.
- Sửa chữ trong câu hỏi không còn làm mất phần chữ nằm sau công thức.
- "Duyệt các câu đã rõ" không duyệt câu mà app đọc chưa chắc.
- Hướng dẫn tường lửa đúng theo máy Mac hoặc Windows.
- Sửa đáp án ở một buổi thi không còn làm đổi điểm của buổi khác dùng chung câu hỏi khi chấm lại.
- Tạo buổi thi mới khi lớp đang có phòng chờ thì app hỏi trước khi hủy phòng cũ.
- Bấm đúp một nút chỉ tính một lần.
- Trên Mac, mục Mạng Wi-Fi gọi đúng tên từng mạng (Wi-Fi, Ethernet, Hotspot) và bỏ đường hầm VPN khỏi danh sách.
- Bảng điểm Excel ghi giờ nộp theo giờ của máy và trạng thái phòng bằng tiếng Việt.

## v0.2, đợt 3: Vào phòng bằng tên (phát hành trong 1.0.0)

- Học sinh quét QR, chạm tên mình, xác nhận rồi chờ thầy/cô cho vào. Không còn mã tham gia cá nhân; mã cũ trong dữ liệu được xóa trắng sau khi sao lưu.
- Một tên chỉ một điện thoại giữ. Trường hợp lạ (máy khác chọn cùng tên, một máy chọn hai tên, vào khi đang thi) nằm trong mục "Cần xem"; "Cho cả lớp vào" bỏ qua các em này.
- Học sinh tự trả tên khi chọn nhầm, lúc còn chờ. Quét lại QR trên cùng máy thì tiếp tục bài đang làm.
- Giáo viên gỡ tên khỏi máy của em đang làm bài thì máy mới chạm tên đó phải chờ thầy/cô cho vào lại; trước đó máy ấy không xem, không sửa được bài.
- Vào phòng thành công thì không còn bị đếm là "thử sai", nên nhiều điện thoại chung một địa chỉ IP vẫn vào được.

## v0.2, đợt 2: App Mac (phát hành trong 1.0.0)

- ExamGuard chạy trong cửa sổ riêng trên máy Mac (Intel), không cần Terminal hay trình duyệt, không cần mã PIN.
- Trang giáo viên chỉ mở được trên chính laptop đó. Điện thoại trong lớp chỉ tới được trang học sinh.
- Máy chủ dừng đột ngột thì app tự chạy lại, giữ đúng địa chỉ cũ cho điện thoại.
- Đang có phòng chờ hoặc đang thi: máy không tự ngủ, và app hỏi lại khi đóng cửa sổ hoặc bấm Command + Q.
- Chạy từ dòng lệnh: địa chỉ trang giáo viên kèm khóa được in trong Terminal, nên lỡ đóng tab vẫn mở lại được.
- Mọi hộp hỏi hiện trong app, gồm cả ô nhập lý do khi gỡ tên, khóa tạm và tạm dừng.
- Báo khi địa chỉ Wi-Fi của máy đổi.

## v0.2, đợt 1: Không mất bài (phát hành trong 1.0.0)

- Câu đã báo "Đã lưu" được ghi chắc xuống đĩa. Điện thoại giữ mọi câu chưa gửi và tự gửi lại, kể cả sau khi tải lại trang.
- Không nộp bài khi còn câu chưa gửi. Hết giờ thì tự gửi nốt rồi nộp.
- Đáp án tới sau khi hết giờ không bị bỏ; giáo viên xem và quyết định.
- Laptop tắt hoặc ngủ giữa giờ: buổi thi tự dừng, giáo viên chọn có bù giờ hay không.
- Không tự khóa bài khi mất kết nối, trừ khi giáo viên bật.
- Buổi thi đã có học sinh chỉ ẩn được, không xóa được. Tự sao lưu trước khi bắt đầu và sau khi đóng phòng.
- Mở cùng bài ở hai tab: không tab nào gửi đè lựa chọn mới hơn, và nộp bài thì gửi cả câu đang chờ ở tab kia.
- Bấm mở ứng dụng lần hai không còn chạy thêm một máy chủ trên cùng dữ liệu.
- Sửa lỗi có từ v0.1: cả lớp tải đề cùng lúc làm máy chủ đứng đến 30 giây; mở lại sau khi tắt ngang thì đổi cổng (macOS/Linux); rớt mạng một nhịp là học sinh bị đẩy về màn hình nhập mã; đồng hồ trên điện thoại sai sau khi tắt màn hình.

## `v0.1.0-beta.1` (2026-11-08)

Bản phát hành thử nghiệm đầu tiên (Beta) đầy đủ chu trình từ P0 đến P7 theo mô hình **Classroom Mode Offline-First LAN**:

### Tính năng chính
- **P0 — Nền tảng Windows Portable & Offline SPA:** FastAPI + SQLite WAL + Alembic migrations an toàn sao lưu trước khi nâng cấp; khám phá card mạng LAN + QR SVG không dùng CDN ngoài; font `Be Vietnam Pro`, `JetBrains Mono` và `KaTeX` nhúng cục bộ 100%.
- **P1 — Quản lý Lớp học & Phòng chờ Định danh không tài khoản:** CRUD lớp/học sinh bảo toàn UUID khi lưu trữ; import Excel/CSV có dry-run xem trước và xử lý trùng; mã mời cá nhân ngẫu nhiên giới hạn TTL & rate-limit; cơ chế giáo viên duyệt vào phòng và cấp lại quyền thiết bị (`rebind`) có audit.
- **P2 — Converter `.docx` bảo toàn nguồn & Ngân hàng đề:** Trích xuất OOXML giữ văn bản, bảng, ảnh inline/floating SHA-256, công thức OMML sang LaTeX/KaTeX; chế độ xem song song (Split-View) gốc vs hiển thị; tuyệt đối không tự đoán đáp án khi thiếu hoặc đánh dấu trùng.
- **P3 — Động cơ Thi trực tuyến đáng tin cậy:** Xáo trộn câu hỏi/phương án xác định bằng seed; đồng hồ máy chủ (`Server Authoritative`); lưu đáp án có `idempotency_key` trả `ACK` sau khi COMMIT SQLite; đồng bộ khôi phục sau ngắt mạng/sập tiến trình; sao lưu toàn bộ và khôi phục dry-run.
- **P4 — Giám sát thời gian thực công bằng:** WebSocket xác thực + heartbeat fallback; phân ngưỡng cấu hình mềm `SUSPECTED -> DISCONNECTED -> LOCKED_PENDING_REVIEW`; ngăn sự cố minh bạch cho giáo viên mở khóa / cộng giờ / kết thúc có lý do; giao diện thông báo kỹ thuật rõ ràng cho học sinh.
- **P5 — Chấm điểm, Công bố muộn & Biên nhận:** Động cơ chấm thuần túy trên `option_id`; quy trình `CLOSED -> REVIEWED -> PUBLISHED`; hỗ trợ sửa đáp án/chấm lại tạo `GradeRun` / `ScoreVersion` / `ReceiptVersion` mới và chuỗi `AuditEvent` SHA-256; xuất Excel chống formula injection (`CWE-1236`), biên nhận PDF offline và thẻ chia sẻ PNG che PII.
- **P6 — Cầu nối Đề giấy OMR & Converter PDF/XLSX:** Sinh nhiều mã đề in ánh xạ ngược về `option_id` gốc; xuất PDF A4 (`DejaVuSans.ttf` chuẩn tiếng Việt) + phiếu OMR chuẩn 4 góc; xử lý chỉnh nghiêng phối cảnh Pillow+NumPy gắn cờ tô đúp/nét nhạt/mất góc đưa về giáo viên xác nhận và đồng bộ vào bảng điểm chung; converter `.pdf` 2 cột/ảnh/vector/cảnh báo OCR và `.xlsx` nhiều profile.
- **P7 — Đóng gói Portable & Bảo toàn dữ liệu:** Gói `PyInstaller onedir` (`ExamGuard.exe`) di động cạnh thư mục `ExamGuardData`; chống hỏng DB khi đầy đĩa sao lưu (`507`); benchmark đồng thời 45 học sinh ảo không mất ACK; trọn bộ tài liệu hướng dẫn Giáo viên / Học sinh / AP LAN & Release Checklist.

### Hạn chế đã ghi nhận (`Beta`)
- Đang chờ thử nghiệm thực địa ngoài lớp học trên nhiều điện thoại vật lý với router AP riêng (`EG-008`, `EG-407`), máy Windows 10 x64 cài sạch độc lập (`EG-701`), và 1–2 giáo viên pilot kèm ảnh chụp camera phiếu OMR in giấy (`EG-711`).
