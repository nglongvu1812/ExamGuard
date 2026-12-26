import { fireEvent, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, examApi, monitoringApi, roomApi } from "../../../api/client";
import { openExam, tick } from "../../../test/openExam";
import { exam, snapshot, student } from "../../../test/teacherFixtures";

const button = (name: string) => screen.queryByRole("button", { name });
const absent = (n: number) =>
  student({ student_id: `x${n}`, full_name: `Em Vắng ${n}`, attempt_id: null, attempt_state: "NOT_JOINED", device_bound: false });

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("phòng chờ", () => {
  it("phòng chờ hiện QR, địa chỉ ngắn và mã phòng, không còn bảng mã mời", async () => {
    await openExam("WAITING", snapshot());
    expect(screen.getByRole("heading", { name: "Kiểm tra giả lập, lớp 12A9" })).toBeInTheDocument();
    expect(screen.getByText("http://192.168.1.5:8000")).toBeInTheDocument();
    expect(screen.getByLabelText("Mã QR vào phòng PHONG1")).toBeInTheDocument();
    expect(screen.queryByText(/mã tham gia/i)).toBeNull();
    expect(screen.queryByText(/mã mời/i)).toBeNull();
  });

  it("đổi Wi-Fi thì địa chỉ trong phòng cũng đổi, theo card mạng thầy/cô đã chọn", async () => {
    await openExam("WAITING", snapshot(), "10.0.0.7");
    expect(roomApi.joinLink).toHaveBeenLastCalledWith("ex", "10.0.0.7");
    vi.mocked(roomApi.joinLink).mockResolvedValue({
      room_code: "PHONG1",
      url: "http://192.168.1.9:8000/join?room=PHONG1",
      short_url: "http://192.168.1.9:8000",
      own_wifi: null,
      qr_svg: "<svg></svg>",
    });
    await tick(10_000);
    expect(screen.getByText("http://192.168.1.9:8000")).toBeInTheDocument();
  });

  it("đếm em đã vào, em đang chờ và nêu tên em chưa vào", async () => {
    await openExam(
      "WAITING",
      snapshot({
        roster: [
          student({ attempt_state: "READY" }),
          student({ student_id: "s2", full_name: "Em Chờ", attempt_id: "att-2", attempt_state: "PENDING_APPROVAL" }),
          absent(1),
          absent(2),
        ],
      })
    );
    expect(screen.getByTestId("joined")).toHaveTextContent("1 trên 4 em, 1 em đang chờ");
    const missing = screen.getByRole("region", { name: "Chưa vào" });
    expect(within(missing).getByText("Em Vắng 1")).toBeInTheDocument();
    expect(within(missing).getByRole("heading")).toHaveTextContent("Chưa vào: 2 em");
  });

  it("start asks when some students are not in yet", async () => {
    const start = vi.spyOn(examApi, "startExam").mockResolvedValue(exam({ status: "RUNNING" }));
    await openExam("WAITING", snapshot({ roster: [student({ attempt_state: "READY" }), ...[1, 2, 3, 4].map(absent)] }));
    fireEvent.click(screen.getByRole("button", { name: "Bắt đầu làm bài" }));
    await tick();
    const dialog = screen.getByRole("alertdialog");
    expect(within(dialog).getByText(/Còn 4 em chưa vào\. Bắt đầu luôn\?/)).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: "Quay lại" }));
    await tick();
    expect(start).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Bắt đầu làm bài" }));
    await tick();
    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Bắt đầu" }));
    await tick();
    expect(start).toHaveBeenCalledWith("ex");
  });

  it("sao lưu lúc bắt đầu bị hỏng thì cảnh báo", async () => {
    const warning = "Chưa sao lưu được: ổ đĩa đầy. Buổi thi vẫn diễn ra bình thường.";
    vi.spyOn(examApi, "startExam").mockResolvedValue(exam({ status: "RUNNING", backup_warning: warning }));
    await openExam("WAITING", snapshot({ roster: [student({ attempt_state: "READY" })] }));
    fireEvent.click(screen.getByRole("button", { name: "Bắt đầu làm bài" }));
    await tick();
    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Bắt đầu" }));
    await tick();
    expect(screen.getByText(warning)).toBeInTheDocument();
  });

  it("em có dấu nằm trong mục Cần xem với câu giải thích", async () => {
    const approve = vi.spyOn(roomApi, "approveAttempt").mockResolvedValue({ attempt_id: "att-2", state: "READY" });
    const dismiss = vi.spyOn(roomApi, "dismissReview").mockResolvedValue({ attempt_id: "att-3", join_flags: [] });
    await openExam(
      "WAITING",
      snapshot({
        roster: [
          student({ student_id: "s2", full_name: "Em Hai", attempt_id: "att-2", attempt_state: "PENDING_APPROVAL", join_flags: ["SECOND_NAME"] }),
          student({ student_id: "s3", full_name: "Em Ba", attempt_id: "att-3", attempt_state: "READY", join_flags: ["NAME_CONTESTED"] }),
        ],
      })
    );
    const review = screen.getByRole("region", { name: "Cần xem" });
    expect(within(review).getByText("Máy này đã chọn một tên khác")).toBeInTheDocument();
    expect(within(review).getByText("Có máy khác chọn tên này")).toBeInTheDocument();
    fireEvent.click(within(review).getByRole("button", { name: "Cho vào Em Hai" }));
    fireEvent.click(within(review).getByRole("button", { name: "Đã xem Em Ba" }));
    await tick();
    expect(approve).toHaveBeenCalledWith("ex", "att-2");
    expect(dismiss).toHaveBeenCalledWith("ex", "att-3");
    expect(within(review).queryByRole("button", { name: "Cho vào Em Ba" })).toBeNull();
    expect(within(review).getByRole("button", { name: "Gỡ tên Em Hai" })).toBeInTheDocument();
  });

  it("Cho cả lớp vào báo số em phải duyệt riêng", async () => {
    vi.spyOn(roomApi, "approveAll").mockResolvedValue({ approved_count: 30, skipped_count: 2 });
    await openExam("WAITING", snapshot({ roster: [student({ attempt_state: "PENDING_APPROVAL" })] }));
    fireEvent.click(screen.getByRole("button", { name: "Cho cả lớp vào" }));
    await tick();
    expect(screen.getByText("Đã cho 30 em vào. 2 em trong mục Cần xem cần duyệt riêng.")).toBeInTheDocument();
  });

  it("em chọn nhầm tên thì gỡ được, có lý do", async () => {
    const reset = vi.spyOn(roomApi, "resetDevice").mockResolvedValue({ attempt_id: "att-1" });
    await openExam("WAITING", snapshot({ roster: [student({ attempt_state: "READY" })] }));
    fireEvent.click(screen.getByRole("button", { name: "Gỡ tên Em Giả" }));
    await tick();
    const dialog = screen.getByRole("alertdialog");
    fireEvent.change(within(dialog).getByLabelText("Lý do"), { target: { value: "Chọn nhầm tên" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Gỡ tên" }));
    await tick();
    expect(reset).toHaveBeenCalledWith("ex", "att-1", "Chọn nhầm tên");
  });

  it("phòng chờ đã có học sinh thì phải hủy trước", async () => {
    const cancel = vi.spyOn(examApi, "cancelExam").mockResolvedValue(exam({ status: "CANCELLED" }));
    await openExam("WAITING", snapshot());
    expect(button("Xóa buổi thi")).toBeNull();
    expect(button("Ẩn buổi thi")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Hủy phòng chờ" }));
    await tick();
    const dialog = screen.getByRole("alertdialog");
    expect(within(dialog).getByText(/không mở lại được/)).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: "Hủy phòng chờ" }));
    await tick();
    expect(cancel).toHaveBeenCalledWith("ex", expect.any(String));
  });

  it("poster shows the code big and closes with Escape", async () => {
    await openExam("WAITING", snapshot({ roster: [student({ attempt_state: "READY" }), absent(1)] }));
    fireEvent.click(screen.getByRole("button", { name: "Phóng to cho cả lớp xem" }));
    const poster = screen.getByRole("dialog", { name: "Mã vào phòng" });
    expect(within(poster).getByText("PHONG1")).toBeInTheDocument();
    expect(within(poster).getByText("http://192.168.1.5:8000")).toBeInTheDocument();
    expect(within(poster).getByText("1 trên 2 em đã vào")).toBeInTheDocument();
    expect(within(poster).queryByText(/Em Giả|Em Vắng/)).toBeNull();
    fireEvent.keyDown(document.activeElement!, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.getByRole("button", { name: "Phóng to cho cả lớp xem" })).toHaveFocus();
  });
});

describe("khung buổi thi", () => {
  it("keeps the last numbers while the server is away", async () => {
    await openExam("WAITING", snapshot({ roster: [student({ attempt_state: "READY" }), absent(1)] }));
    vi.mocked(monitoringApi.getSnapshot).mockRejectedValueOnce(new TypeError("Failed to fetch"));
    await tick(3000);
    expect(screen.getByText(/Chưa kết nối được với máy chủ/)).toBeInTheDocument();
    expect(screen.queryByText(/Failed to fetch/)).toBeNull();
    expect(screen.getByTestId("joined")).toHaveTextContent("1 trên 2 em");
    expect(screen.getByTestId("where")).toHaveTextContent("/exams/ex");
    await tick(3000);
    expect(screen.queryByText(/Chưa kết nối được với máy chủ/)).toBeNull();
  });

  it("tin cũ đến sau không đè tin mới", async () => {
    await openExam("WAITING", snapshot({ server_time_utc: "2026-12-20T00:00:10Z", roster: [student({ attempt_state: "READY" })] }));
    vi.mocked(monitoringApi.getSnapshot).mockResolvedValue(
      snapshot({ status: "WAITING", server_time_utc: "2026-12-20T00:00:05Z", roster: [absent(1)] })
    );
    await tick(3000);
    expect(screen.getByTestId("joined")).toHaveTextContent("1 trên 1 em");
  });

  it("hỏi máy chủ theo nhịp 3 giây, không hỏi liên tục", async () => {
    await openExam("WAITING", snapshot());
    for (let i = 0; i < 20; i += 1) await tick(10);
    expect(vi.mocked(monitoringApi.getSnapshot).mock.calls.length).toBeLessThanOrEqual(2);
    await tick(3000);
    expect(vi.mocked(monitoringApi.getSnapshot).mock.calls.length).toBeLessThanOrEqual(3);
  });

  it("không có buổi thi này thì nói rõ và chỉ về Tổng quan", async () => {
    await openExam("WAITING", snapshot());
    vi.mocked(examApi.getExam).mockRejectedValue(new ApiError("Không tìm thấy kỳ thi.", 404, null));
    await tick(3000);
    expect(screen.getByText("Không tìm thấy buổi thi này.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Về Tổng quan" })).toHaveAttribute("href", "/");
  });

  it("buổi đã hủy chưa có học sinh thì xóa được, rồi về lịch sử", async () => {
    const remove = vi.spyOn(examApi, "deleteExam").mockResolvedValue({ deleted: true, exam_id: "ex", room_code: "PHONG1" });
    await openExam("CANCELLED", snapshot({ roster: [absent(1)] }));
    expect(button("Ẩn buổi thi")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Xóa buổi thi" }));
    await tick();
    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Xóa buổi thi" }));
    await tick();
    expect(remove).toHaveBeenCalledWith("ex");
    expect(screen.getByTestId("where")).toHaveTextContent(/^\/results$/);
  });

  it.each(["CANCELLED", "CLOSED"])("buổi %s mà có học sinh thì chỉ ẩn được, không xóa được", async (status) => {
    const archive = vi.spyOn(examApi, "archiveExam").mockResolvedValue(exam());
    await openExam(status, snapshot());
    expect(button("Xóa buổi thi")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Ẩn buổi thi" }));
    await tick();
    expect(archive).toHaveBeenCalledWith("ex");
  });

  it("buổi chưa mở phòng thì có nút mở phòng", async () => {
    const open = vi.spyOn(examApi, "openWaiting").mockResolvedValue({});
    await openExam("READY", snapshot({ roster: [absent(1)] }));
    fireEvent.click(screen.getByRole("button", { name: "Mở phòng chờ" }));
    await tick();
    expect(open).toHaveBeenCalledWith("ex");
  });
});
