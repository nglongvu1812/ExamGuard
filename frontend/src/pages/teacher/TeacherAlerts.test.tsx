import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  auditApi,
  examApi,
  monitoringApi,
  questionApi,
  resultsApi,
  roomApi,
  rosterApi,
  type ExamDetailDTO,
  type RoomMonitoringSnapshotDTO,
  type TeacherResultsOverviewDTO,
} from "../../api/client";
import { ConfirmProvider } from "../../components/ConfirmDialog";
import { LateAnswersPanel } from "./LateAnswersPanel";
import { ResultsAuditPage } from "./ResultsAuditPage";
import { RoomAlerts } from "./RoomAlerts";
import { WaitingRoomPage } from "./WaitingRoomPage";

type Roster = RoomMonitoringSnapshotDTO["roster"][number];

const student = (extra: Partial<Roster> = {}): Roster => ({
  student_id: "s1",
  roster_code: "HS1",
  full_name: "Em Giả",
  attempt_id: "att-1",
  attempt_state: "ACTIVE",
  presence_state: "ACTIVE",
  device_bound: true,
  latest_revision: 0,
  answered_count: 0,
  last_heartbeat_at: null,
  heartbeat_age_s: 1,
  reconnect_count: 0,
  hidden_event_count: 0,
  extra_time_s: 0,
  open_incident_id: null,
  open_incident_summary: null,
  submitted_at: null,
  join_flags: [],
  ...extra,
});

function snapshot(
  extra: Partial<Omit<RoomMonitoringSnapshotDTO, "summary">> = {},
  summary: Partial<RoomMonitoringSnapshotDTO["summary"]> = {}
): RoomMonitoringSnapshotDTO {
  return {
    exam_id: "ex",
    room_code: "PHONG1",
    title: "Kiểm tra giả lập",
    status: "RUNNING",
    is_paused: false,
    interruption: null,
    remaining_s: 600,
    question_count: 3,
    server_time_utc: "2026-12-20T00:00:00Z",
    policy: { heartbeat_s: 3, suspected_s: 5, disconnect_s: 15, lock_after_s: 0, grace_submit_s: 30 },
    open_incidents: [],
    roster: [student()],
    ...extra,
    summary: {
      total_students: 1,
      active_count: 1,
      submitted_count: 0,
      pending_count: 0,
      suspected_count: 0,
      disconnected_count: 0,
      locked_count: 0,
      review_count: 0,
      open_incidents_count: 0,
      time_up_unsubmitted_count: 0,
      extra_time_running_count: 0,
      ...summary,
    },
  };
}

const interrupted = {
  is_paused: true,
  interruption: { from: "2026-12-20T00:00:00Z", detected_at: "2026-12-20T00:04:00Z", gap_s: 240 },
};

const exam = (extra: Partial<ExamDetailDTO> = {}): ExamDetailDTO => ({
  exam_id: "ex",
  classroom_id: "c1",
  room_code: "PHONG1",
  title: "Kiểm tra giả lập",
  duration_s: 900,
  status: "CLOSED",
  question_count: 3,
  shuffle_questions: true,
  shuffle_options: true,
  remaining_s: 0,
  is_paused: false,
  start_at: null,
  deadline_at: null,
  closed_at: null,
  archived_at: null,
  interruption: null,
  backup_warning: null,
  policy: {},
  ...extra,
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("RoomAlerts", () => {
  const show = (snap: RoomMonitoringSnapshotDTO) => {
    const onResume = vi.fn();
    const onClose = vi.fn();
    const view = render(<RoomAlerts snapshot={snap} onResume={onResume} onClose={onClose} />);
    return { onResume, onClose, ...view };
  };

  it("hỏi bù giờ sau khi bị gián đoạn", () => {
    const { onResume } = show(snapshot(interrupted));
    expect(
      screen.getByText("Bị gián đoạn khoảng 4 phút. Bù giờ cho cả lớp?")
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Bù giờ và tiếp tục" }));
    fireEvent.click(screen.getByRole("button", { name: "Tiếp tục, không bù giờ" }));
    expect(onResume.mock.calls).toEqual([[true], [false]]);
  });

  it("gián đoạn dưới một phút thì ghi theo giây", () => {
    show(snapshot({ is_paused: true, interruption: { ...interrupted.interruption, gap_s: 12 } }));
    expect(
      screen.getByText("Bị gián đoạn khoảng 12 giây. Bù giờ cho cả lớp?")
    ).toBeInTheDocument();
  });

  it("hết giờ thì nói còn mấy em chưa nộp và đưa nút đóng phòng", () => {
    const { onClose } = show(
      snapshot({ remaining_s: 0 }, { time_up_unsubmitted_count: 2, extra_time_running_count: 1 })
    );
    expect(screen.getByText(/Đã hết giờ, còn 2 em chưa nộp được/)).toBeInTheDocument();
    expect(screen.getByText(/1 em còn giờ riêng/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Đóng phòng thu bài" }));
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("hết giờ và mọi em đã nộp", () => {
    show(snapshot({ remaining_s: 0 }));
    expect(screen.getByText(/Đã hết giờ, các em đã nộp hết/)).toBeInTheDocument();
  });

  it("ghi tên em mất kết nối và thời gian, không kết luận gì thêm", () => {
    const { container } = show(
      snapshot({
        roster: [
          student({ presence_state: "DISCONNECTED", heartbeat_age_s: 185 }),
          student({ student_id: "s2", full_name: "Em Khác", attempt_state: "SUBMITTED", presence_state: "DISCONNECTED" }),
        ],
      })
    );
    expect(screen.getByText("Cần chú ý")).toBeInTheDocument();
    expect(screen.getByText(/Em Giả/)).toHaveTextContent("mất kết nối 3 phút");
    expect(screen.queryByText(/Em Khác/)).not.toBeInTheDocument();
    expect(container.textContent).not.toMatch(/gian lận/i);
  });

  it("không có gì cần báo thì không hiện gì", () => {
    expect(show(snapshot()).container).toBeEmptyDOMElement();
  });
});

async function openRoom(status: string, snap: RoomMonitoringSnapshotDTO) {
  vi.useFakeTimers();
  vi.spyOn(rosterApi, "listClasses").mockResolvedValue([]);
  vi.spyOn(questionApi, "listBank").mockResolvedValue([]);
  vi.spyOn(examApi, "getActiveExam").mockResolvedValue(null);
  vi.spyOn(roomApi, "joinLink").mockResolvedValue({
    room_code: "PHONG1",
    url: "http://192.168.1.5:8000/join?room=PHONG1",
    short_url: "http://192.168.1.5:8000",
    qr_svg: "<svg></svg>",
  });
  // A new object every time, as the real API returns
  vi.spyOn(roomApi, "listRooms").mockImplementation(async () => [
    {
      exam_id: "ex",
      classroom_id: "c1",
      room_code: "PHONG1",
      title: "Kiểm tra giả lập",
      duration_s: 900,
      status,
      remaining_s: snap.remaining_s,
      is_paused: snap.is_paused,
      question_count: 3,
    },
  ]);
  vi.spyOn(monitoringApi, "getSnapshot").mockImplementation(async () => ({ ...snap, status }));
  render(
    <ConfirmProvider>
      <MemoryRouter initialEntries={["/exams/ex"]}>
        <Routes>
          <Route path="/exams/:examId" element={<WaitingRoomPage />} />
        </Routes>
      </MemoryRouter>
    </ConfirmProvider>
  );
  await act(async () => void (await vi.advanceTimersByTimeAsync(50)));
}

const button = (name: string) => screen.queryByRole("button", { name });

describe("WaitingRoomPage", () => {
  it("phòng đóng mà đã có học sinh thì chỉ ẩn được, không xóa được", async () => {
    const archive = vi.spyOn(examApi, "archiveExam").mockResolvedValue(exam());
    await openRoom("CLOSED", snapshot());
    expect(button("Xóa phòng thi")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Ẩn buổi thi" }));
    expect(archive).toHaveBeenCalledWith("ex");
  });

  it("phòng chưa có học sinh thì xóa được", async () => {
    await openRoom("CLOSED", snapshot({ roster: [student({ attempt_id: null, attempt_state: "NOT_JOINED" })] }));
    expect(button("Xóa phòng thi")).toBeInTheDocument();
    expect(button("Ẩn buổi thi")).toBeNull();
  });

  it("phòng chờ đã có học sinh thì phải hủy trước", async () => {
    await openRoom("WAITING", snapshot());
    expect(button("Hủy phòng chờ")).toBeInTheDocument();
    expect(button("Xóa phòng thi")).toBeNull();
    expect(button("Ẩn buổi thi")).toBeNull();
  });

  it("khi bị gián đoạn, nút Tiếp tục thi thường được thay bằng câu hỏi bù giờ", async () => {
    const resume = vi.spyOn(examApi, "resumeExam").mockResolvedValue(exam({ status: "RUNNING" }));
    await openRoom("RUNNING", snapshot(interrupted));
    expect(button("Tiếp tục thi")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Tiếp tục, không bù giờ" }));
    expect(resume).toHaveBeenCalledWith("ex", false);
  });

  it("tạm dừng bằng tay thì vẫn có nút Tiếp tục thi", async () => {
    await openRoom("RUNNING", snapshot({ is_paused: true }));
    expect(button("Tiếp tục thi")).toBeInTheDocument();
  });

  it("chỉ có một nút đóng phòng khi đã hết giờ", async () => {
    await openRoom("RUNNING", snapshot({ remaining_s: 0 }, { time_up_unsubmitted_count: 1 }));
    expect(screen.getAllByRole("button", { name: "Đóng phòng thu bài" })).toHaveLength(1);
  });

  it("sao lưu hỏng thì cảnh báo, buổi thi vẫn chạy", async () => {
    const warning = "Chưa sao lưu được: ổ đĩa đầy. Buổi thi vẫn diễn ra bình thường.";
    vi.spyOn(examApi, "closeExam").mockResolvedValue(exam({ backup_warning: warning }));
    await openRoom("RUNNING", snapshot());
    fireEvent.click(screen.getByRole("button", { name: "Đóng phòng thu bài" }));
    await act(async () => void (await vi.advanceTimersByTimeAsync(0)));
    const dialog = screen.getByRole("alertdialog", { name: "Đóng phòng" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Đóng phòng" }));
    await act(async () => void (await vi.advanceTimersByTimeAsync(0)));
    expect(screen.getByText(warning)).toBeInTheDocument();
  });

  it("mất kết nối với máy chủ thì báo, có lại thì thôi báo", async () => {
    await openRoom("RUNNING", snapshot());
    vi.mocked(monitoringApi.getSnapshot).mockRejectedValueOnce(new TypeError("Failed to fetch"));
    await act(async () => void (await vi.advanceTimersByTimeAsync(3000)));
    expect(screen.getByText(/Chưa kết nối được với máy chủ/)).toBeInTheDocument();
    expect(screen.queryByText(/Failed to fetch/)).not.toBeInTheDocument();
    await act(async () => void (await vi.advanceTimersByTimeAsync(3000)));
    expect(screen.queryByText(/Chưa kết nối được với máy chủ/)).not.toBeInTheDocument();
  });

  it("hỏi máy chủ theo nhịp 3 giây, không hỏi liên tục", async () => {
    await openRoom("RUNNING", snapshot());
    // Many short steps: React only re-renders between them
    for (let i = 0; i < 20; i += 1) {
      await act(async () => void (await vi.advanceTimersByTimeAsync(10)));
    }
    expect(vi.mocked(monitoringApi.getSnapshot).mock.calls.length).toBeLessThanOrEqual(2);
    await act(async () => void (await vi.advanceTimersByTimeAsync(3000)));
    expect(vi.mocked(monitoringApi.getSnapshot).mock.calls.length).toBeLessThanOrEqual(3);
  });
});

function overview(pending: boolean): TeacherResultsOverviewDTO {
  const text = (value: string) => [{ type: "text" as const, text: value }];
  return {
    exam: {
      exam_id: "ex",
      classroom_id: "c1",
      classroom_name: "12A9",
      room_code: "PHONG1",
      title: "Kiểm tra giả lập",
      status: "CLOSED",
      closed_at: null,
      reviewed_at: null,
      published_at: null,
      unresolved_attempts: 0,
      pending_late_count: pending ? 1 : 0,
      question_count: 1,
    },
    stats: {
      total_students: 1,
      graded_count: 0,
      unsubmitted_count: 0,
      mean_score: 0,
      median_score: 0,
      max_score: 0,
      min_score: 0,
      bins: { excellent: 0, good: 0, average: 0, below_average: 0 },
    },
    students: [],
    grade_runs: [],
    questions: [
      {
        position: 1,
        question_version_id: "q1",
        weight: 1,
        blocks: text("1 + 1 bằng?"),
        options: [
          { option_id: "a", label: "A", blocks: text("một") },
          { option_id: "b", label: "B", blocks: text("hai") },
        ],
        correct_option_ids: ["b"],
        key_version_number: 1,
        key_history: [],
      },
    ],
    late_answers: [
      {
        attempt_id: "att-1",
        roster_code: "HS1",
        full_name: "Em Giả",
        decision: pending ? "PENDING" : "ACCEPTED",
        decision_reason: pending ? null : "Mất Wi-Fi",
        items: [
          {
            late_answer_id: "late-1",
            question_version_id: "q1",
            position: 1,
            previous_option_ids: ["a"],
            selected_option_ids: ["b"],
            client_timestamp: "2026-12-20T00:14:00Z",
            received_at: "2026-12-20T00:16:30+00:00",
          },
        ],
      },
    ],
  };
}

describe("LateAnswersPanel", () => {
  it("so đáp án trong bài nộp với đáp án đến muộn và cần lý do", () => {
    const onDecide = vi.fn();
    render(<LateAnswersPanel overview={overview(true)} onDecide={onDecide} />);
    const group = within(screen.getByRole("group", { name: "HS1 Em Giả" }));
    expect(group.getByText("một")).toBeInTheDocument();
    expect(group.getByText("hai")).toBeInTheDocument();
    const received = new Date("2026-12-20T00:16:30Z").toLocaleTimeString("vi-VN", { hour12: false });
    expect(group.getByText(new RegExp(received))).toBeInTheDocument();
    expect(
      screen.getByText("Giờ trên điện thoại chỉ để tham khảo vì học sinh chỉnh được.")
    ).toBeInTheDocument();

    expect(group.getByRole("button", { name: "Nhận đáp án" })).toBeDisabled();
    fireEvent.change(group.getByLabelText("Lý do"), { target: { value: "Mất Wi-Fi" } });
    fireEvent.click(group.getByRole("button", { name: "Nhận đáp án" }));
    fireEvent.click(group.getByRole("button", { name: "Không nhận" }));
    expect(onDecide.mock.calls).toEqual([
      ["att-1", true, "Mất Wi-Fi"],
      ["att-1", false, "Mất Wi-Fi"],
    ]);
  });

  it("đã quyết thì chỉ ghi lại quyết định", () => {
    render(<LateAnswersPanel overview={overview(false)} onDecide={vi.fn()} />);
    expect(screen.getByText("Đã nhận: Mất Wi-Fi")).toBeInTheDocument();
    expect(button("Nhận đáp án")).toBeNull();
  });

  it("không có đáp án đến muộn thì không hiện gì", () => {
    const { container } = render(
      <LateAnswersPanel overview={{ ...overview(false), late_answers: [] }} onDecide={vi.fn()} />
    );
    expect(container).toBeEmptyDOMElement();
  });
});

describe("ResultsAuditPage", () => {
  async function openResults(pending: boolean, archived_at: string | null = null) {
    vi.spyOn(examApi, "listExams").mockImplementation(async (includeArchived) =>
      archived_at && !includeArchived ? [] : [exam({ archived_at })]
    );
    vi.spyOn(resultsApi, "getExamResults").mockResolvedValue(overview(pending));
    vi.spyOn(auditApi, "verifyChain").mockResolvedValue({
      valid: true,
      event_count: 0,
      broken_event_id: null,
      limitation_note: "",
      recent_events: [],
    });
    render(
      <ConfirmProvider>
        <MemoryRouter initialEntries={["/results"]}>
          <ResultsAuditPage />
        </MemoryRouter>
      </ConfirmProvider>
    );
  }

  it("còn đáp án đến muộn chưa xử lý thì chưa duyệt được", async () => {
    const decide = vi.spyOn(resultsApi, "decideLateAnswers").mockResolvedValue({ decided_count: 1 });
    await openResults(true);
    expect(await screen.findByRole("button", { name: /Duyệt kết quả/ })).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Lý do"), { target: { value: "Mất Wi-Fi" } });
    vi.mocked(resultsApi.getExamResults).mockResolvedValue(overview(false));
    fireEvent.click(screen.getByRole("button", { name: "Nhận đáp án" }));
    expect(await screen.findByText("Đã nhận: Mất Wi-Fi")).toBeInTheDocument();
    expect(decide).toHaveBeenCalledWith("ex", "att-1", true, "Mất Wi-Fi", ["late-1"]);
    expect(screen.getByRole("button", { name: /Duyệt kết quả/ })).toBeEnabled();
  });

  it("có đáp án mới đến lúc đang xét thì tải lại và nói rõ", async () => {
    const message = "Vừa có thêm đáp án đến muộn.";
    vi.spyOn(resultsApi, "decideLateAnswers").mockRejectedValue(new ApiError(message, 409, null));
    await openResults(true);
    fireEvent.change(await screen.findByLabelText("Lý do"), { target: { value: "Mất Wi-Fi" } });
    const loads = vi.mocked(resultsApi.getExamResults).mock.calls.length;
    fireEvent.click(screen.getByRole("button", { name: "Nhận đáp án" }));
    expect(await screen.findByText(message)).toBeInTheDocument();
    expect(vi.mocked(resultsApi.getExamResults).mock.calls.length).toBe(loads + 1);
  });

  it("hiện buổi thi đã ẩn và khôi phục", async () => {
    const restore = vi.spyOn(examApi, "restoreExam").mockResolvedValue(exam());
    await openResults(false, "2026-12-20T00:00:00Z");
    expect(await screen.findByText("Chưa có kỳ thi nào")).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("Hiện buổi thi đã ẩn"));
    fireEvent.click(await screen.findByRole("button", { name: "Khôi phục" }));
    expect(restore).toHaveBeenCalledWith("ex");
  });
});

describe("WaitingRoomPage vào phòng bằng tên", () => {
  it("phòng chờ hiện QR, địa chỉ ngắn và mã phòng, không còn bảng mã mời", async () => {
    await openRoom("WAITING", snapshot());
    expect(screen.getByText("http://192.168.1.5:8000")).toBeInTheDocument();
    expect(screen.getByLabelText("Mã QR vào phòng PHONG1")).toBeInTheDocument();
    expect(screen.queryByText(/mã tham gia/i)).toBeNull();
    expect(screen.queryByText(/mã mời/i)).toBeNull();
  });

  it("em có dấu nằm trong mục Cần xem với câu giải thích", async () => {
    const approve = vi.spyOn(roomApi, "approveAttempt").mockResolvedValue({ attempt_id: "att-2", state: "READY" });
    const dismiss = vi.spyOn(roomApi, "dismissReview").mockResolvedValue({ attempt_id: "att-3", join_flags: [] });
    await openRoom(
      "WAITING",
      snapshot(
        {
          roster: [
            student({ student_id: "s2", full_name: "Em Hai", attempt_id: "att-2", attempt_state: "PENDING_APPROVAL", join_flags: ["SECOND_NAME"] }),
            student({ student_id: "s3", full_name: "Em Ba", attempt_id: "att-3", attempt_state: "READY", join_flags: ["NAME_CONTESTED", "LATE_JOIN"] }),
          ],
        },
        { review_count: 2 }
      )
    );
    const review = screen.getByRole("region", { name: "Cần xem" });
    expect(within(review).getByText("Máy này đã chọn một tên khác")).toBeInTheDocument();
    expect(within(review).getByText("Có máy khác chọn tên này")).toBeInTheDocument();
    expect(within(review).getByText("Vào khi đang thi")).toBeInTheDocument();
    fireEvent.click(within(review).getByRole("button", { name: "Cho vào Em Hai" }));
    fireEvent.click(within(review).getByRole("button", { name: "Đã xem Em Ba" }));
    await act(async () => void (await vi.advanceTimersByTimeAsync(0)));
    expect(approve).toHaveBeenCalledWith("ex", "att-2");
    expect(dismiss).toHaveBeenCalledWith("ex", "att-3");
    expect(within(review).queryByRole("button", { name: "Cho vào Em Ba" })).toBeNull();
  });

  it("máy mới nhận lại tên đang làm bài chỉ có nút Cho vào", async () => {
    const approve = vi.spyOn(roomApi, "approveAttempt").mockResolvedValue({ attempt_id: "att-4", state: "ACTIVE" });
    await openRoom(
      "RUNNING",
      snapshot(
        {
          roster: [
            student({ student_id: "s4", full_name: "Em Bốn", attempt_id: "att-4", attempt_state: "ACTIVE", join_flags: ["REBOUND"] }),
          ],
        },
        { review_count: 1 }
      )
    );
    const review = screen.getByRole("region", { name: "Cần xem" });
    expect(within(review).getByText("Máy mới nhận lại tên này, chờ thầy/cô cho vào")).toBeInTheDocument();
    expect(within(review).queryByRole("button", { name: "Đã xem Em Bốn" })).toBeNull();
    fireEvent.click(within(review).getByRole("button", { name: "Cho vào Em Bốn" }));
    await act(async () => void (await vi.advanceTimersByTimeAsync(0)));
    expect(approve).toHaveBeenCalledWith("ex", "att-4");
  });

  it("Cho cả lớp vào báo số em phải duyệt riêng", async () => {
    vi.spyOn(roomApi, "approveAll").mockResolvedValue({ approved_count: 30, skipped_count: 2 });
    await openRoom("WAITING", snapshot({ roster: [student({ attempt_state: "PENDING_APPROVAL" })] }));
    fireEvent.click(screen.getByRole("button", { name: "Cho cả lớp vào" }));
    await act(async () => void (await vi.advanceTimersByTimeAsync(0)));
    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Cho cả lớp vào" }));
    await act(async () => void (await vi.advanceTimersByTimeAsync(0)));
    expect(screen.getByText("Đã cho 30 em vào. 2 em trong mục Cần xem cần duyệt riêng.")).toBeInTheDocument();
  });

  it("gỡ tên, tạm khóa và tạm dừng hỏi lý do trong app, không dùng hộp của trình duyệt", async () => {
    const native = vi.fn(() => null);
    vi.stubGlobal("prompt", native); // the ExamGuard window never shows it
    const reset = vi.spyOn(roomApi, "resetDevice").mockResolvedValue({ attempt_id: "att-1" });
    const lock = vi.spyOn(monitoringApi, "lockAttempt").mockResolvedValue({} as never);
    const pause = vi.spyOn(examApi, "pauseExam").mockResolvedValue({} as never);
    await openRoom("RUNNING", snapshot());
    const say = async (button: string, reason: string, ok: string) => {
      fireEvent.click(screen.getByRole("button", { name: button }));
      await act(async () => void (await vi.advanceTimersByTimeAsync(0)));
      const dialog = screen.getByRole("alertdialog");
      fireEvent.change(within(dialog).getByLabelText("Lý do"), { target: { value: reason } });
      fireEvent.click(within(dialog).getByRole("button", { name: ok }));
      await act(async () => void (await vi.advanceTimersByTimeAsync(0)));
    };
    await say("Gỡ tên khỏi máy này", "Máy hết pin", "Gỡ tên");
    await say("Khóa tạm", "Kiểm tra máy", "Khóa tạm");
    await say("Tạm dừng", "Mất điện", "Tạm dừng");
    expect(reset).toHaveBeenCalledWith("ex", expect.any(String), "Máy hết pin");
    expect(lock).toHaveBeenCalledWith("ex", expect.any(String), "Kiểm tra máy");
    expect(pause).toHaveBeenCalledWith("ex", "Mất điện");
    expect(native).not.toHaveBeenCalled();
    vi.unstubAllGlobals();
  });

  it("em đã được cho vào có nút Gỡ tên khỏi máy này", async () => {
    await openRoom("RUNNING", snapshot());
    expect(screen.getByRole("button", { name: "Gỡ tên khỏi máy này" })).toBeInTheDocument();
  });
});
