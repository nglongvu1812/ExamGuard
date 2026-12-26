# Thiết kế: công thức chuẩn, AI đọc đề, phát Wi-Fi

- Ngày: 2026-12-26. Trạng thái: **người dùng đã duyệt ngày 2026-12-26**.
- Ba phần độc lập, làm theo thứ tự 1, 2, 3. Mỗi phần có plan, test và nhánh riêng.

## Mục đích

Giáo viên mang laptop vào lớp, không cần Internet hay router. Đề nào thả vào app cũng tự đọc. Công thức hiện đúng cho cả giáo viên lẫn học sinh.

## Cách đã cân nhắc

| Phần | Chọn | Không chọn, vì sao |
|---|---|---|
| Công thức | Sửa bộ chuyển OMML sang LaTeX, vẽ bằng KaTeX có sẵn | Vẽ mọi công thức thành ảnh: mờ khi phóng to, máy đọc màn hình không đọc được |
| AI đọc đề | Tự huấn luyện model nhỏ bằng đề giả, chạy CPU | Model có sẵn: các bản PP-OCR đã xem thiếu nhiều chữ tiếng Việt có dấu; TeXlet theo giấy phép AGPL; model ngôn ngữ lớn quá nặng |
| Wi-Fi | Tính năng có sẵn của Windows; Mac hướng dẫn bật tay | Driver hoặc mẹo cần quyền quản trị: trái ARCHITECTURE mục 10 |

## Phần 1. Công thức (ADR-021)

- Mọi cấu trúc OMML hoặc chuyển đúng, hoặc có cảnh báo. Không có trường hợp sai mà im lặng.
- Chỉ số trên/dưới gõ bằng định dạng chữ trong Word (H₂SO₄, x²) không bị mất.
- Biểu đồ Word được vẽ lại thành ảnh từ số liệu trong tệp, luôn kèm cảnh báo để giáo viên so. Loại biểu đồ không vẽ được và hình vẽ bằng Shape thì cảnh báo, không bỏ qua im lặng.
- LaTeX gõ giữa hai dấu `$`, kể cả `\ce{...}` cho hóa học, hiện thành công thức.
- Cùng một cách hiện ở phần duyệt đề, bài thi, kết quả. Đề giấy dùng chỉ số trên/dưới thật.
- Không tự biến "H2SO4" gõ thường thành công thức: "BC2" trong đề hình học là BC², đoán sẽ đổi nghĩa.

## Phần 2. AI đọc đề (thay ADR-011 khi bắt đầu)

- Model nhỏ nhận ra câu hỏi, phương án, bảng đáp án; thêm phần đọc chữ tiếng Việt cho bản scan. Công thức trong bản scan giữ thành ảnh cắt.
- Tự chạy khi nhập tệp, không có màn hình riêng. Không tự đoán đáp án; giáo viên vẫn duyệt.
- Đo độ đúng, RAM, tốc độ trước khi đưa vào app. Xin phép trước mỗi lần tải.

## Phần 3. Phát Wi-Fi

- Windows: nút bật/tắt, QR vào Wi-Fi, số máy đang nối. Mac: hướng dẫn bật tay.
- Laptop thường chỉ nhận khoảng 8 máy (chưa đo). Lớp đông hơn thì app báo trước và hướng dẫn dùng router rời.
- Cần bản Windows của app và một laptop Windows để thử.
