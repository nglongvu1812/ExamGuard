import { fireEvent, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, resultsApi, type StudentPhucKhaoTraceDTO, type TeacherResultsOverviewDTO } from "../../../api/client";
import { openExam, tick } from "../../../test/openExam";
import { resultsOverview, snapshot } from "../../../test/teacherFixtures";

const button = (name: string | RegExp) => screen.queryByRole("button", { name });
const press = async (name: string | RegExp, inside: HTMLElement = document.body) => {
  fireEvent.click(within(inside).getByRole("button", { name }));
  await tick();
};

/** The results screen over a fake server that holds ``state.now``. */
async function openResults(first: TeacherResultsOverviewDTO) {
  const state = { now: first };
  const load = vi.spyOn(resultsApi, "getExamResults").mockImplementation(async () => structuredClone(state.now));
  await openExam(first.exam.status, snapshot());
  return { state, load };
}

const graded = { run_number: 2, grade_run_id: "g2", scored_count: 1, receipts_updated: 0, reason: "" };

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("kết quả", () => {
  it("shows one next step at a time", async () => {
    const { state } = await openResults(resultsOverview(false, {}, { grade_runs: [] }));
    const grade = vi.spyOn(resultsApi, "gradeOrRegrade").mockImplementation(async () => {
      state.now = resultsOverview(false);
      return graded;
    });
    const review = vi.spyOn(resultsApi, "reviewExam").mockImplementation(async () => {
      state.now = resultsOverview(false, { status: "REVIEWED" });
      return { exam_id: "ex", status: "REVIEWED", reviewed_at: null };
    });
    const publish = vi.spyOn(resultsApi, "publishExam").mockImplementation(async () => {
      state.now = resultsOverview(false, { status: "PUBLISHED", published_at: "2026-12-20T01:00:00Z" });
      return { exam_id: "ex", status: "PUBLISHED", published_at: null, receipts_issued: 1 };
    });
    const steps = () => ["Chấm điểm", "Duyệt điểm", "Công bố"].filter((name) => button(name));

    expect(steps()).toEqual(["Chấm điểm"]);
    expect(button("Tải Excel")).toBeDisabled();
    await press("Chấm điểm");
    expect(grade).toHaveBeenCalledWith("ex", { reason: "Chấm điểm toàn bộ bài nộp" });

    expect(steps()).toEqual(["Duyệt điểm"]);
    await press("Duyệt điểm");
    await press("Duyệt điểm", screen.getByRole("alertdialog"));
    expect(review).toHaveBeenCalledTimes(1);

    expect(steps()).toEqual(["Công bố"]);
    await press("Công bố");
    await press("Công bố", screen.getByRole("alertdialog"));
    expect(publish).toHaveBeenCalledWith("ex");

    expect(steps()).toEqual([]);
    expect(screen.getByText(/^Đã công bố lúc/)).toBeInTheDocument();
  });

  it("publish says students will see scores and answers", async () => {
    const publish = vi.spyOn(resultsApi, "publishExam");
    await openResults(resultsOverview(false, { status: "REVIEWED" }));
    await press("Công bố");
    const dialog = screen.getByRole("alertdialog");
    expect(dialog).toHaveTextContent(/học sinh xem được điểm và đáp án đúng/i);
    expect(dialog).toHaveTextContent("Không thu hồi được");
    await press("Quay lại", dialog);
    expect(publish).not.toHaveBeenCalled();
  });

  it("late answers must be settled before review", async () => {
    const { state } = await openResults(resultsOverview(true));
    const decide = vi.spyOn(resultsApi, "decideLateAnswers").mockImplementation(async () => {
      state.now = resultsOverview(false);
      return { decided_count: 1 };
    });
    expect(button("Duyệt điểm")).toBeDisabled();
    expect(screen.getByText(/Còn đáp án đến muộn của 1 em chưa xử lý/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Lý do"), { target: { value: "Mất Wi-Fi" } });
    await press("Nhận đáp án");
    expect(decide).toHaveBeenCalledWith("ex", "att-1", true, "Mất Wi-Fi", ["late-1"]);
    expect(screen.getByText("Đã nhận: Mất Wi-Fi")).toBeInTheDocument();
    expect(button("Duyệt điểm")).toBeEnabled();
  });

  it("có đáp án mới đến lúc đang xét thì tải lại và nói rõ", async () => {
    const message = "Em này vừa có thêm đáp án đến muộn.";
    vi.spyOn(resultsApi, "decideLateAnswers").mockRejectedValue(new ApiError(message, 409, null));
    const { load } = await openResults(resultsOverview(true));
    const before = load.mock.calls.length;
    fireEvent.change(screen.getByLabelText("Lý do"), { target: { value: "Mất Wi-Fi" } });
    await press("Nhận đáp án");
    expect(screen.getByText(message)).toBeInTheDocument();
    expect(load.mock.calls.length).toBe(before + 1);
  });

  it("đáp án đến muộn sau khi đã mở trang vẫn hiện ra", async () => {
    const { state } = await openResults(resultsOverview(false, {}, { late_answers: [] }));
    expect(screen.queryByText("Đáp án đến muộn")).toBeNull();
    state.now = resultsOverview(true);
    await tick(10_000);
    expect(screen.getByText("Đáp án đến muộn")).toBeInTheDocument();
  });

  it("không tải được thì nói rõ và tải lại được", async () => {
    const load = vi.spyOn(resultsApi, "getExamResults").mockRejectedValueOnce(new TypeError("Failed to fetch"));
    load.mockResolvedValue(resultsOverview(false));
    await openExam("PUBLISHED", snapshot());
    expect(screen.getByRole("alert")).toHaveTextContent("Chưa kết nối được với máy chủ");
    await press("Tải lại");
    expect(screen.getByRole("table", { name: "Bảng điểm" })).toBeInTheDocument();
  });

  it("bảng điểm tìm được theo tên không dấu, ghi rõ em đã chấm lại", async () => {
    const base = resultsOverview(false, {}, { late_answers: [] });
    const first = base.students[0]!;
    base.students = [
      { ...first, full_name: "Nguyễn Văn Đạt", regrade_count: 1 },
      { ...first, student_id: "s2", full_name: "Trần Bình", score_10: null, raw_correct: null, status_label: "Chưa vào" },
    ];
    await openResults(base);
    const table = screen.getByRole("table", { name: "Bảng điểm" });
    expect(within(table).getByText("7,50")).toBeInTheDocument();
    expect(within(table).getByText("Chấm lại 1 lần")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Tìm học sinh"), { target: { value: "dat" } });
    expect(within(table).getByText("Nguyễn Văn Đạt")).toBeInTheDocument();
    expect(within(table).queryByText("Trần Bình")).toBeNull();
  });

  it("phổ điểm và số liệu của lớp chỉ hiện khi đã chấm", async () => {
    const { state } = await openResults(resultsOverview(false));
    const stats = within(screen.getByRole("region", { name: "Số liệu của lớp" }));
    expect(stats.getByText("1/2")).toBeInTheDocument();
    expect(stats.getByText("1 em chưa có điểm")).toBeInTheDocument();
    expect(stats.getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "Từ 80", "6,5 đến dưới 81", "5 đến dưới 6,50", "Dưới 50",
    ]);
    state.now = resultsOverview(false);
    state.now.stats.graded_count = 0;
    await tick(10_000);
    expect(screen.queryByRole("region", { name: "Số liệu của lớp" })).toBeNull();
  });

  it("có đường tới phiếu giấy của buổi này", async () => {
    await openResults(resultsOverview(false));
    expect(screen.getByRole("link", { name: "Phiếu giấy" })).toHaveAttribute("href", "/exams/ex/paper");
  });
});

describe("sửa đáp án và chấm lại", () => {
  it("chỉ gửi câu đã đổi, và phải có lý do", async () => {
    const regrade = vi.spyOn(resultsApi, "gradeOrRegrade").mockResolvedValue({ ...graded, receipts_updated: 1 });
    await openResults(resultsOverview(false, { status: "PUBLISHED" }));
    await press("Sửa đáp án và chấm lại");
    expect(screen.getByRole("radio", { name: "B. hai" })).toBeChecked();
    fireEvent.click(screen.getByRole("radio", { name: "A. một" }));
    expect(button("Chấm lại")).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Lý do chấm lại"), { target: { value: "Đáp án in sai" } });
    await press("Chấm lại");
    const dialog = screen.getByRole("alertdialog");
    expect(dialog).toHaveTextContent("Đổi đáp án của 1 câu");
    expect(dialog).toHaveTextContent(/học sinh sẽ thấy điểm mới/i);
    await press("Chấm lại", dialog);
    expect(regrade).toHaveBeenCalledWith("ex", { reason: "Đáp án in sai", updated_keys: { q1: ["a"] } });
    expect(screen.queryByLabelText("Lý do chấm lại")).toBeNull();
  });

  it("chấm lại hỏng thì giữ nguyên những gì đã sửa", async () => {
    vi.spyOn(resultsApi, "gradeOrRegrade").mockRejectedValue(new ApiError("Chưa chấm được.", 409, null));
    await openResults(resultsOverview(false));
    await press("Sửa đáp án và chấm lại");
    fireEvent.click(screen.getByRole("radio", { name: "A. một" }));
    fireEvent.change(screen.getByLabelText("Lý do chấm lại"), { target: { value: "Đáp án in sai" } });
    await press("Chấm lại");
    await press("Chấm lại", screen.getByRole("alertdialog"));
    expect(screen.getByText("Chưa chấm được.")).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "A. một" })).toBeChecked();
    expect(screen.getByLabelText("Lý do chấm lại")).toHaveValue("Đáp án in sai");
  });
});

it("xem bài của một em: thứ tự em đã thấy, các lần chấm, các lần lưu", async () => {
  const block = (text: string) => [{ type: "text", text }];
  const trace: StudentPhucKhaoTraceDTO = {
    exam: { exam_id: "ex", room_code: "PHONG1", title: "Kiểm tra giả lập", status: "CLOSED", seed: 1 },
    student: { student_id: "s1", roster_code: "HS1", full_name: "Em Giả" },
    attempt: null,
    submission: {
      submission_id: "sub-1",
      submission_mode: "student_submit",
      snapshot_hash: "abcdef1234567890",
      submitted_at: "2026-12-20T00:14:00Z",
      answer_snapshot: {},
    },
    permutation_seed: 5,
    questions: [
      {
        seen_position: 1,
        question_version_id: "q1",
        question_type: "single_choice",
        earned_points: 0,
        weight: 1,
        blocks: block("1 + 1 bằng?"),
        options: [
          { option_id: "b", seen_label: "A", original_label: "B", blocks: block("hai"), selected: false, is_correct_option: true },
          { option_id: "a", seen_label: "B", original_label: "A", blocks: block("một"), selected: true, is_correct_option: false },
        ],
        selected_option_ids: ["a"],
        correct_option_ids: ["b"],
        key_version_number: 1,
        is_correct: false,
      },
    ],
    answer_revisions: [
      { revision: 1, question_version_id: "q1", selected_option_ids: ["a"], idempotency_key: "k", committed_at: "2026-12-20T00:05:00Z" },
    ],
    score_versions: [
      {
        id: "v1",
        version: 1,
        score_10: 7.5,
        raw_correct: 3,
        total_questions: 4,
        earned_points: 3,
        max_points: 4,
        reason: "Chấm lần đầu",
        supersedes_id: null,
        is_current: true,
        created_at: "2026-12-20T00:20:00Z",
      },
    ],
    receipt_versions: [],
    presence_events: [],
    incidents: [],
    audit_events: [],
  };
  vi.spyOn(resultsApi, "getStudentTrace").mockResolvedValue(trace);
  await openResults(resultsOverview(false));
  await press("Xem bài Em Giả");
  const drawer = screen.getByRole("dialog", { name: "Bài của Em Giả" });
  expect(within(drawer).getByText(/Lần 1: 7,50 điểm, đúng 3 trên 4 câu/)).toBeInTheDocument();
  expect(within(drawer).getByText("Em chọn")).toBeInTheDocument();
  expect(within(drawer).getByText("Đáp án đúng")).toBeInTheDocument();
  expect(within(drawer).getByText(/Câu 1: chọn B/)).toBeInTheDocument();
  expect(drawer.textContent).not.toMatch(/Rev #|SHA|snapshot|seed|Version/i);
  fireEvent.keyDown(document.activeElement!, { key: "Escape" });
  expect(screen.queryByRole("dialog")).toBeNull();
});
