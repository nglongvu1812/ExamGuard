import { fireEvent, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, examApi, monitoringApi, roomApi, type AttemptTimelineResponse } from "../../../api/client";
import { openExam, tick } from "../../../test/openExam";
import { exam, snapshot, student } from "../../../test/teacherFixtures";

const button = (name: string) => screen.queryByRole("button", { name });
const press = async (name: string, inside: HTMLElement = document.body) => {
  fireEvent.click(within(inside).getByRole("button", { name }));
  await tick();
};
const interrupted = {
  is_paused: true,
  interruption: { from: "2026-12-20T00:00:00Z", detected_at: "2026-12-20T00:04:00Z", gap_s: 240 },
};

const timeline = (extra: Partial<AttemptTimelineResponse> = {}): AttemptTimelineResponse => ({
  attempt_id: "att-1",
  exam_id: "ex",
  roster_code: "HS1",
  full_name: "Em Giả",
  attempt_state: "ACTIVE",
  presence_state: "ACTIVE",
  extra_time_s: 0,
  reconnect_count: 1,
  hidden_event_count: 0,
  events: [
    { id: "e1", event_type: "HEARTBEAT_TIMEOUT", server_time: "2026-12-20T00:00:00Z", details: {} },
    { id: "e2", event_type: "LOAI_LA", server_time: "2026-12-20T00:01:00Z", details: {} },
  ],
  incidents: [],
  ...extra,
});

/** Answer the open question with a reason and confirm. */
const say = async (reason: string, ok: string) => {
  const dialog = screen.getByRole("alertdialog");
  fireEvent.change(within(dialog).getByLabelText("Lý do"), { target: { value: reason } });
  await press(ok, dialog);
};

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("đang thi", () => {
  it("đồng hồ chạy từng giây giữa hai lần hỏi máy chủ, đứng khi tạm dừng", async () => {
    await openExam("RUNNING", snapshot({ remaining_s: 522 }));
    expect(screen.getByTestId("clock")).toHaveTextContent("08:42");
    await tick(2000);
    expect(screen.getByTestId("clock")).toHaveTextContent("08:40");
  });

  it("tạm dừng thì đồng hồ đứng và có nút Tiếp tục thi", async () => {
    await openExam("RUNNING", snapshot({ is_paused: true, remaining_s: 522 }));
    await tick(2000);
    expect(screen.getByTestId("clock")).toHaveTextContent("08:42");
    expect(screen.getByText("Đang tạm dừng")).toBeInTheDocument();
    expect(button("Tiếp tục thi")).toBeInTheDocument();
    expect(button("Tạm dừng")).toBeNull();
  });

  it("bốn con số và danh sách cả lớp", async () => {
    await openExam(
      "RUNNING",
      snapshot({
        roster: [
          student({ answered_count: 2 }),
          student({ student_id: "s2", full_name: "Em Nộp", attempt_id: "a2", attempt_state: "SUBMITTED", answered_count: 3 }),
          student({ student_id: "s3", full_name: "Em Vắng", attempt_id: null, attempt_state: "NOT_JOINED" }),
        ],
      })
    );
    const counts = screen.getByRole("list", { name: "Tình hình cả lớp" });
    expect(within(counts).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "Đang làm1",
      "Đã nộp1",
      "Mất mạng0",
      "Chưa vào1",
    ]);
    const table = screen.getByRole("table");
    expect(within(table).getByText("2/3")).toBeInTheDocument();
    expect(within(table).queryByRole("button", { name: "Xem Em Vắng" })).toBeNull();
    expect(screen.queryByRole("region", { name: "Cần chú ý" })).toBeNull();
  });

  it("chỉ em mất mạng mới có nhãn, ghi mất bao lâu", async () => {
    await openExam(
      "RUNNING",
      snapshot({
        roster: [
          student(),
          student({ student_id: "s2", roster_code: "HS2", full_name: "Em Mất", attempt_id: "a2", presence_state: "DISCONNECTED", heartbeat_age_s: 42 }),
          student({ student_id: "s3", roster_code: "HS3", full_name: "Em Nộp", attempt_id: "a3", attempt_state: "SUBMITTED", presence_state: "DISCONNECTED" }),
        ],
      })
    );
    const cells = (code: string) =>
      within(within(screen.getByRole("table")).getByText(code).closest("tr")!).getAllByRole("cell").map((c) => c.textContent);
    expect(cells("HS1").slice(2, 4)).toEqual(["Đang làm", "Ổn định"]);
    expect(cells("HS2").slice(2, 4)).toEqual(["Đang làm", "Mất 42 giây"]);
    expect(cells("HS3").slice(2, 4)).toEqual(["Đã nộp", ""]);
  });

  it("em cần chú ý đứng trước danh sách lớp, có nút đúng việc", async () => {
    const approve = vi.spyOn(roomApi, "approveAttempt").mockResolvedValue({ attempt_id: "att-4", state: "ACTIVE" });
    const dismiss = vi.spyOn(roomApi, "dismissReview").mockResolvedValue({ attempt_id: "att-5", join_flags: [] });
    await openExam(
      "RUNNING",
      snapshot({
        roster: [
          student({ student_id: "s4", full_name: "Em Bốn", attempt_id: "att-4", join_flags: ["REBOUND"] }),
          student({ student_id: "s5", full_name: "Em Năm", attempt_id: "att-5", join_flags: ["LATE_JOIN"] }),
        ],
      })
    );
    const need = screen.getByRole("region", { name: "Cần chú ý" });
    expect(within(need).getByRole("heading")).toHaveTextContent("Cần chú ý: 2 em");
    expect(need.compareDocumentPosition(screen.getByRole("table"))).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(within(need).getByText("Máy mới nhận lại tên này, chờ thầy/cô cho vào")).toBeInTheDocument();
    expect(within(need).queryByRole("button", { name: "Đã xem Em Bốn" })).toBeNull();
    await press("Cho vào Em Bốn", need);
    await press("Đã xem Em Năm", need);
    expect(approve).toHaveBeenCalledWith("ex", "att-4");
    expect(dismiss).toHaveBeenCalledWith("ex", "att-5");
  });

  it("khi bị gián đoạn, nút Tiếp tục thi thường được thay bằng câu hỏi bù giờ", async () => {
    const resume = vi.spyOn(examApi, "resumeExam").mockResolvedValue(exam({ status: "RUNNING" }));
    await openExam("RUNNING", snapshot(interrupted));
    expect(button("Tiếp tục thi")).toBeNull();
    await press("Tiếp tục, không bù giờ");
    expect(resume).toHaveBeenCalledWith("ex", false);
  });

  it("chỉ có một nút đóng phòng khi đã hết giờ", async () => {
    await openExam("RUNNING", snapshot({ remaining_s: 0 }, { time_up_unsubmitted_count: 1 }));
    expect(screen.getAllByRole("button", { name: "Đóng phòng thu bài" })).toHaveLength(1);
  });

  it("đóng phòng nói rõ còn mấy em chưa nộp; sao lưu hỏng thì cảnh báo", async () => {
    const warning = "Chưa sao lưu được: ổ đĩa đầy. Buổi thi vẫn diễn ra bình thường.";
    const close = vi.spyOn(examApi, "closeExam").mockResolvedValue(exam({ backup_warning: warning }));
    await openExam("RUNNING", snapshot());
    await press("Đóng phòng thu bài");
    const dialog = screen.getByRole("alertdialog", { name: "Đóng phòng thu bài" });
    expect(within(dialog).getByText(/Còn 1 em chưa nộp/)).toBeInTheDocument();
    expect(within(dialog).getByText(/Không mở lại được/)).toBeInTheDocument();
    await press("Đóng phòng", dialog);
    expect(close).toHaveBeenCalledWith("ex", expect.any(String));
    expect(screen.getByText(warning)).toBeInTheDocument();
  });

  it("đổi được ngưỡng mất kết nối của riêng buổi này", async () => {
    const save = vi.spyOn(monitoringApi, "updatePolicy").mockImplementation(async (_id, policy) => policy);
    await openExam("RUNNING", snapshot());
    fireEvent.change(screen.getByLabelText("Báo mất mạng sau (giây)"), { target: { value: "30" } });
    await press("Lưu ngưỡng");
    expect(save).toHaveBeenCalledWith("ex", { ...snapshot().policy, disconnect_s: 30 });
  });

  it("mã vào phòng vẫn xem được khi đang thi", async () => {
    await openExam("RUNNING", snapshot());
    await press("Mã vào phòng");
    expect(screen.getByRole("dialog", { name: "Mã vào phòng" })).toBeInTheDocument();
  });
});

describe("cộng giờ cả lớp", () => {
  const openDialog = async () => {
    await openExam("RUNNING", snapshot());
    await press("Cộng giờ cả lớp");
    return screen.getByRole("dialog", { name: "Cộng giờ cả lớp" });
  };

  it("extend sends one request id for one dialog", async () => {
    let answer: (r: { extended_count: number }) => void = () => {};
    const extend = vi
      .spyOn(examApi, "extendForAll")
      .mockImplementation(() => new Promise((resolve) => (answer = resolve)));
    const dialog = await openDialog();
    fireEvent.change(within(dialog).getByLabelText("Số phút"), { target: { value: "7" } });
    fireEvent.change(within(dialog).getByLabelText("Lý do"), { target: { value: "Mất điện" } });
    const ok = within(dialog).getByRole("button", { name: "Cộng 7 phút" });
    fireEvent.click(ok);
    fireEvent.click(ok);
    await tick();
    expect(extend).toHaveBeenCalledTimes(1);
    expect(extend).toHaveBeenCalledWith("ex", { minutes: 7, reason: "Mất điện", request_id: expect.any(String) });
    answer({ extended_count: 38 });
    await tick();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.getByText("Đã cộng 7 phút cho 38 em.")).toBeInTheDocument();
  });

  it("gửi lại sau khi rớt mạng vẫn là cùng một lần bấm; mở hộp mới là lần khác", async () => {
    const extend = vi.spyOn(examApi, "extendForAll").mockRejectedValueOnce(new TypeError("Failed to fetch"));
    extend.mockResolvedValue({ extended_count: 1 });
    const dialog = await openDialog();
    fireEvent.change(within(dialog).getByLabelText("Lý do"), { target: { value: "Mất điện" } });
    await press("Cộng 5 phút", dialog);
    expect(within(dialog).getByRole("alert")).toHaveTextContent("Chưa kết nối được với máy chủ");
    await press("Cộng 5 phút", dialog);
    await press("Cộng giờ cả lớp");
    const again = screen.getByRole("dialog", { name: "Cộng giờ cả lớp" });
    fireEvent.change(within(again).getByLabelText("Lý do"), { target: { value: "Mất điện" } });
    await press("Cộng 5 phút", again);
    const ids = extend.mock.calls.map(([, body]) => body.request_id);
    expect(ids[0]).toBe(ids[1]);
    expect(ids[2]).not.toBe(ids[0]);
  });

  it("máy chủ từ chối thì hộp vẫn mở và ghi lý do", async () => {
    vi.spyOn(examApi, "extendForAll").mockRejectedValue(new ApiError("Đã quá giờ. Hãy cộng ít nhất 3 phút.", 409, null));
    const dialog = await openDialog();
    fireEvent.change(within(dialog).getByLabelText("Lý do"), { target: { value: "Mất điện" } });
    await press("Cộng 5 phút", dialog);
    expect(within(dialog).getByRole("alert")).toHaveTextContent("Đã quá giờ. Hãy cộng ít nhất 3 phút.");
  });

  it.each([
    ["0", "Mất điện"],
    ["61", "Mất điện"],
    ["2.5", "Mất điện"],
    ["5", "ab"],
  ])("không gửi khi số phút là %s và lý do là %s", async (minutes, reason) => {
    const dialog = await openDialog();
    fireEvent.change(within(dialog).getByLabelText("Số phút"), { target: { value: minutes } });
    fireEvent.change(within(dialog).getByLabelText("Lý do"), { target: { value: reason } });
    expect(within(dialog).getByRole("button", { name: /^Cộng/ })).toBeDisabled();
  });
});

describe("ngăn của từng em", () => {
  const openDrawer = async (who = student(), extra: Partial<AttemptTimelineResponse> = {}) => {
    vi.spyOn(monitoringApi, "getTimeline").mockResolvedValue(timeline(extra));
    await openExam("RUNNING", snapshot({ roster: [who] }));
    await press("Xem Em Giả", screen.getByRole("table"));
    return screen.getByRole("dialog", { name: "Em Giả" });
  };

  it("lịch sử ghi bằng tiếng Việt, không có tên sự kiện của máy", async () => {
    const drawer = await openDrawer();
    expect(within(drawer).getByText("Mất mạng")).toBeInTheDocument();
    expect(within(drawer).getByText("Sự kiện khác")).toBeInTheDocument();
    expect(drawer.textContent).not.toMatch(/HEARTBEAT|LOAI_LA|ACTIVE|gian lận/i);
    expect(within(drawer).getByText(/không phải kết luận về học sinh/)).toBeInTheDocument();
  });

  it("gỡ tên, tạm khóa và tạm dừng hỏi lý do trong app, không dùng hộp của trình duyệt", async () => {
    const native = vi.fn(() => null);
    vi.stubGlobal("prompt", native); // the ExamGuard window never shows it
    const reset = vi.spyOn(roomApi, "resetDevice").mockResolvedValue({ attempt_id: "att-1" });
    const lock = vi.spyOn(monitoringApi, "lockAttempt").mockResolvedValue({} as never);
    const pause = vi.spyOn(examApi, "pauseExam").mockResolvedValue({} as never);
    const drawer = await openDrawer();
    await press("Gỡ tên khỏi máy này", drawer);
    await say("Máy hết pin", "Gỡ tên");
    await press("Khóa tạm", drawer);
    await say("Kiểm tra máy", "Khóa tạm");
    await press("Đóng", drawer);
    await press("Tạm dừng");
    await say("Mất điện", "Tạm dừng");
    expect(reset).toHaveBeenCalledWith("ex", "att-1", "Máy hết pin");
    expect(lock).toHaveBeenCalledWith("ex", "att-1", "Kiểm tra máy");
    expect(pause).toHaveBeenCalledWith("ex", "Mất điện");
    expect(native).not.toHaveBeenCalled();
  });

  it("em đang tạm khóa: mở khóa, cộng giờ riêng, kết thúc bài đều gửi lý do", async () => {
    const resolve = vi
      .spyOn(monitoringApi, "resolveIncident")
      .mockResolvedValue({ attempt_id: "att-1", attempt_state: "ACTIVE", extra_time_s: 0 });
    const drawer = await openDrawer(student({ attempt_state: "LOCKED_PENDING_REVIEW", open_incident_id: "i" }), {
      attempt_state: "LOCKED_PENDING_REVIEW",
      incidents: [
        {
          id: "i",
          state: "OPEN",
          trigger_type: "TEACHER_MANUAL_LOCK",
          summary: "Kiểm tra máy",
          opened_at: "2026-12-20T00:00:00Z",
          resolved_at: null,
          resolution_reason: null,
        },
      ],
    });
    expect(button("Khóa tạm")).toBeNull();
    await press("Mở khóa cho làm tiếp", drawer);
    await say("Máy đã ổn", "Mở khóa");
    fireEvent.change(within(drawer).getByLabelText("Số phút cộng riêng"), { target: { value: "8" } });
    await press("Cộng giờ cho em", drawer);
    await say("Bù lúc khóa", "Cộng 8 phút");
    await press("Kết thúc bài của em", drawer);
    expect(within(screen.getByRole("alertdialog")).getByText(/không hoàn tác được/)).toBeInTheDocument();
    await say("Em xin về", "Kết thúc bài");
    expect(resolve.mock.calls.map(([, id, body]) => [id, body])).toEqual([
      ["att-1", { action: "unlock", reason: "Máy đã ổn", extend_minutes: 0 }],
      ["att-1", { action: "extend_time", reason: "Bù lúc khóa", extend_minutes: 8 }],
      ["att-1", { action: "terminate", reason: "Em xin về", extend_minutes: 0 }],
    ]);
  });

  it("làm xong hay bị từ chối đều báo ngay trong ngăn, không báo lại chuyện cũ", async () => {
    vi.spyOn(examApi, "pauseExam").mockResolvedValue({} as never);
    vi.spyOn(monitoringApi, "getTimeline").mockResolvedValue(timeline());
    const lock = vi.spyOn(monitoringApi, "lockAttempt").mockRejectedValueOnce(new ApiError("Em này đã nộp bài.", 409, null));
    await openExam("RUNNING", snapshot({ roster: [student()] }));
    await press("Tạm dừng");
    await say("Mất điện", "Tạm dừng");
    expect(screen.getByText("Đã tạm dừng cả lớp.")).toBeInTheDocument();
    await press("Xem Em Giả", screen.getByRole("table"));
    const drawer = screen.getByRole("dialog", { name: "Em Giả" });
    expect(screen.queryByText("Đã tạm dừng cả lớp.")).toBeNull();

    await press("Khóa tạm", drawer);
    await say("Kiểm tra máy", "Khóa tạm");
    expect(within(drawer).getByRole("alert")).toHaveTextContent("Em này đã nộp bài.");
    lock.mockResolvedValue({} as never);
    await press("Khóa tạm", drawer);
    await say("Kiểm tra máy", "Khóa tạm");
    expect(within(drawer).getByRole("status")).toHaveTextContent("Đã khóa tạm bài của Em Giả.");
    expect(within(drawer).queryByRole("alert")).toBeNull();
  });

  it("em đã nộp thì chỉ xem lịch sử", async () => {
    const drawer = await openDrawer(student({ attempt_state: "SUBMITTED" }), { attempt_state: "SUBMITTED" });
    expect(within(drawer).queryByRole("button", { name: "Kết thúc bài của em" })).toBeNull();
    expect(within(drawer).queryByRole("button", { name: "Cộng giờ cho em" })).toBeNull();
    fireEvent.keyDown(document.activeElement!, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});
