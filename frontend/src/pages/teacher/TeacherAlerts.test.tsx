import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  auditApi,
  examApi,
  resultsApi,
  type RoomMonitoringSnapshotDTO,
  type TeacherResultsOverviewDTO,
} from "../../api/client";
import { ConfirmProvider } from "../../components/ConfirmDialog";
import { exam, snapshot } from "../../test/teacherFixtures";
import { LateAnswersPanel } from "./LateAnswersPanel";
import { ResultsAuditPage } from "./ResultsAuditPage";
import { RoomAlerts } from "./RoomAlerts";

const interrupted = {
  is_paused: true,
  interruption: { from: "2026-12-20T00:00:00Z", detected_at: "2026-12-20T00:04:00Z", gap_s: 240 },
};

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

  it("không có gì cần báo thì không hiện gì", () => {
    expect(show(snapshot()).container).toBeEmptyDOMElement();
  });
});

const button = (name: string) => screen.queryByRole("button", { name });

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
