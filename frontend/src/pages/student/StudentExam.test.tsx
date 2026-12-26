import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  roomApi,
  studentExamApi,
  type AttemptStatusResponse,
  type CanonicalSyncResponse,
  type SaveAnswerAckResponse,
} from "../../api/client";
import { createAnswerQueue } from "../../lib/answerQueue";
import { formatWhen } from "../../lib/examStatus";
import { StudentExamPage } from "./StudentExamPage";
import { StudentJoinShell } from "./StudentJoinShell";

const health = null;
let calls: string[];
let room: { exam_status: string; attempt_state: string; remaining_s: number; is_paused: boolean };
let save: (option: string) => "saved" | "late" | Error;
let submit: () => "ok" | Error;

const offline = () => new TypeError("Failed to fetch");

function question(n: number) {
  return {
    position: n,
    question_version_id: `q${n}`,
    question_type: "single_choice" as "single_choice" | "true_false" | "short_answer",
    blocks: [{ type: "text" as const, text: `Nội dung câu ${n}` }],
    options: ["a", "b"].map((letter) => ({
      option_id: `q${n}-${letter}`,
      display_label: letter.toUpperCase(),
      blocks: [{ type: "text" as const, text: `Phương án ${letter}${n}` }],
    })),
  };
}

const state = () => ({
  attempt_id: "att",
  exam_id: "ex",
  exam_status: room.exam_status,
  attempt_state: room.attempt_state,
  is_paused: room.is_paused,
  remaining_s: room.remaining_s,
  server_time_utc: "2026-12-20T00:00:00Z",
  latest_revision: 0,
  saved_answers: {},
});

/** Let time pass: polls, retries and the countdown all run on timers. */
const pass = (ms: number) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)));
const option = (text: string) => screen.getByRole("button", { name: new RegExp(text) });

async function openExam() {
  const view = render(<StudentJoinShell health={health} healthError={null} />);
  await pass(0);
  await pass(0);
  return view;
}

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal("WebSocket", undefined);
  window.sessionStorage.setItem("eg_student_token", "token");
  calls = [];
  room = { exam_status: "RUNNING", attempt_state: "ACTIVE", remaining_s: 600, is_paused: false };
  save = () => "saved";
  submit = () => "ok";

  vi.spyOn(roomApi, "getMyAttempt").mockImplementation(async () => ({
    ...state(),
    room_code: "PHONG1",
    exam_title: "Kiểm tra giả lập",
    student_id: "s1",
    student_name: "Em Giả",
    roster_code: "HS1",
    state: room.attempt_state,
  }) as AttemptStatusResponse);
  vi.spyOn(studentExamApi, "getPaper").mockImplementation(async () => ({
    ...state(),
    exam_title: "Kiểm tra giả lập",
    room_code: "PHONG1",
    deadline_at: null,
    questions: [question(1), question(2)],
  }));
  vi.spyOn(studentExamApi, "syncAttempt").mockImplementation(async () => ({
    ...state(),
    submitted_at: room.attempt_state === "SUBMITTED" ? "2026-12-20T00:10:00Z" : null,
    snapshot_hash: null,
  }) as CanonicalSyncResponse);
  vi.spyOn(studentExamApi, "sendHeartbeat").mockResolvedValue({});
  vi.spyOn(studentExamApi, "saveAnswer").mockImplementation(async (_token, _id, item) => {
    const chosen = item.selected_option_ids[0] ?? "";
    calls.push(`save ${chosen}`);
    const reply = save(chosen);
    if (reply instanceof Error) throw reply;
    return { status: reply, ...item, server_revision: 1 } as unknown as SaveAnswerAckResponse;
  });
  vi.spyOn(studentExamApi, "submitAttempt").mockImplementation(async (_token, _id, trigger) => {
    calls.push(`submit ${trigger}`);
    const reply = submit();
    if (reply instanceof Error) throw reply;
    room.attempt_state = "SUBMITTED";
    return {
      submission_id: "sub",
      attempt_id: "att",
      snapshot_hash: "hash",
      submitted_at: "2026-12-20T00:10:00Z",
      submission_mode: "student_submit",
      already_submitted: false,
    };
  });
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  window.sessionStorage.clear();
});

const submits = () => calls.filter((c) => c.startsWith("submit"));

describe("màn hình làm bài", () => {
  it("mỗi câu ghi rõ đã lưu hay đang chờ mạng", async () => {
    await openExam();
    fireEvent.click(option("Phương án a1"));
    await pass(0);
    expect(screen.getByText("Đã lưu")).toBeInTheDocument();
    save = offline;
    fireEvent.click(option("Phương án b1"));
    await pass(0);
    expect(screen.getByText("Chờ mạng")).toBeInTheDocument();
    expect(screen.queryByText("Đã lưu")).not.toBeInTheDocument();
  });

  it("L3: không nộp khi còn câu chưa gửi, tự nộp khi có mạng lại", async () => {
    save = offline;
    await openExam();
    fireEvent.click(option("Phương án a1"));
    await pass(0);
    fireEvent.click(screen.getByRole("button", { name: /Hoàn thành & Nộp bài/ }));
    fireEvent.click(screen.getByRole("button", { name: "Xác nhận nộp" }));
    await pass(9000);
    expect(submits()).toEqual([]);
    expect(
      screen.getByText("Còn 1 câu chưa gửi được. Máy đang tự thử lại.")
    ).toBeInTheDocument();

    save = () => "saved";
    await pass(9000);
    expect(submits()).toEqual(["submit student"]);
    expect(screen.getByText("Bài làm đã được nộp lên máy chủ")).toBeInTheDocument();
  });

  it("nộp bài thì gửi cả đáp án đang chờ ở tab khác trước", async () => {
    await openExam();
    const other = {
      question_version_id: "q2",
      selected_option_ids: ["q2-a"],
      idempotency_key: "other-tab",
      client_timestamp: "2026-12-20T00:00:00Z",
      seq: 1,
      attempted: true,
    };
    localStorage.setItem("eg_answer_att:other-tab", JSON.stringify(other));
    fireEvent.click(screen.getByRole("button", { name: /Hoàn thành & Nộp bài/ }));
    fireEvent.click(screen.getByRole("button", { name: "Xác nhận nộp" }));
    await pass(0);
    expect(calls).toEqual(["save q2-a", "submit student"]);
  });

  it("tab khác đổi đáp án thì màn hình hiện đúng lựa chọn máy chủ đang giữ", async () => {
    await openExam();
    fireEvent.click(option("Phương án a1"));
    await pass(0);
    expect(option("Phương án a1")).toHaveAttribute("aria-pressed", "true");
    vi.mocked(studentExamApi.syncAttempt).mockImplementation(async () => ({
      ...state(),
      saved_answers: { q1: { selected_option_ids: ["q1-b"] } },
      submitted_at: null,
      snapshot_hash: null,
    }) as unknown as CanonicalSyncResponse);
    await pass(4100);
    expect(option("Phương án b1")).toHaveAttribute("aria-pressed", "true");
    expect(option("Phương án a1")).toHaveAttribute("aria-pressed", "false");
  });

  it("shows the submit time in local form", async () => {
    const at = "2026-12-20T00:10:00Z";
    room = { ...room, attempt_state: "SUBMITTED" };
    const mine = await roomApi.getMyAttempt("token");
    vi.mocked(roomApi.getMyAttempt).mockResolvedValue({ ...mine, submitted_at: at });
    const home = await openExam();
    expect(home.container.textContent).toContain(`Thời gian ghi nhận: ${formatWhen(at)}`);
    home.unmount();

    const queue = createAnswerQueue({ attemptId: "att", send: vi.fn() });
    const paper = render(
      <StudentExamPage
        queue={queue}
        studentToken="token"
        attemptId="att"
        studentName="Em Giả"
        rosterCode="HS1"
        onSubmitted={() => undefined}
      />
    );
    await pass(4100); // the first check with the server
    expect(paper.container.textContent).toContain(`Thời gian máy chủ ghi nhận: ${formatWhen(at)}`);
  });

  it("quay lại làm tiếp thì không tự nộp", async () => {
    save = offline;
    await openExam();
    fireEvent.click(option("Phương án a1"));
    fireEvent.click(screen.getByRole("button", { name: /Hoàn thành & Nộp bài/ }));
    fireEvent.click(screen.getByRole("button", { name: "Xác nhận nộp" }));
    await pass(4000);
    fireEvent.click(screen.getByRole("button", { name: "Quay lại làm tiếp" }));
    save = () => "saved";
    await pass(9000);
    expect(submits()).toEqual([]);
    expect(option("Phương án b1")).toBeEnabled();
  });

  it("câu đúng/sai và trả lời ngắn: lưu từng ý, chỉ tính là xong khi đủ ý", async () => {
    vi.mocked(studentExamApi.getPaper).mockImplementation(async () => ({
      ...state(),
      exam_title: "Kiểm tra giả lập",
      room_code: "PHONG1",
      deadline_at: null,
      questions: [
        { ...question(1), question_type: "true_false" },
        { ...question(2), question_type: "short_answer", options: [] },
      ],
    }));
    await openExam();
    const pick = (group: string, value: string) =>
      fireEvent.click(within(screen.getByRole("group", { name: group })).getByRole("button", { name: value }));
    pick("Ý A", "Đúng");
    await pass(0);
    expect(screen.getByRole("button", { name: /^Câu 1, còn ý chưa chọn/ })).toBeInTheDocument();
    expect(screen.getByText(/HS1 · 0\/2 câu/)).toBeInTheDocument();
    pick("Ý B", "Sai");
    await pass(0);
    expect(screen.getByText(/HS1 · 1\/2 câu/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /^Câu 2/ }));
    fireEvent.change(screen.getByLabelText("Câu trả lời"), { target: { value: "-1,5" } });
    await pass(0);
    expect(calls).toContain("save -1,5");
    expect(vi.mocked(studentExamApi.saveAnswer).mock.calls[1]![2].selected_option_ids).toEqual([
      "q1-a:true",
      "q1-b:false",
    ]);
    expect(screen.getByText(/HS1 · 2\/2 câu/)).toBeInTheDocument();
  });

  it("mất mạng đúng lúc nộp thì tự nộp lại", async () => {
    submit = offline;
    await openExam();
    fireEvent.click(screen.getByRole("button", { name: /Hoàn thành & Nộp bài/ }));
    fireEvent.click(screen.getByRole("button", { name: "Xác nhận nộp" }));
    await pass(1000);
    submit = () => "ok";
    await pass(9000);
    expect(screen.getByText("Bài làm đã được nộp lên máy chủ")).toBeInTheDocument();
  });

  it("hết giờ: khóa ô trả lời, gửi hàng đợi trước, nộp sau", async () => {
    save = offline;
    room.remaining_s = 3;
    await openExam();
    fireEvent.click(option("Phương án a1"));
    await pass(1000);
    room.remaining_s = 0;
    await pass(3000);
    expect(option("Phương án b1")).toBeDisabled();
    expect(screen.getByText("Đã hết giờ. Máy đang nộp bài cho em.")).toBeInTheDocument();
    expect(submits()).toEqual([]);

    save = () => "saved";
    await pass(9000);
    expect(calls.at(-2)).toBe("save q1-a");
    expect(submits()).toEqual(["submit deadline"]);
  });

  it("được cộng giờ đúng lúc hết giờ: mở lại ô trả lời", async () => {
    submit = () => new ApiError("Em vẫn còn thời gian làm bài.", 409, "TIME_REMAINING");
    room.remaining_s = 2;
    await openExam();
    room.remaining_s = 300;
    await pass(3000);
    expect(submits()).toEqual(["submit deadline"]);
    expect(option("Phương án a1")).toBeEnabled();
    expect(screen.queryByText("Đã hết giờ. Máy đang nộp bài cho em.")).not.toBeInTheDocument();
    await pass(9000);
    expect(submits()).toHaveLength(1);
  });

  it("không tự nộp khi đang tạm dừng", async () => {
    room.remaining_s = 0;
    room.is_paused = true;
    await openExam();
    await pass(9000);
    expect(submits()).toEqual([]);
    expect(screen.getByText("Phòng thi đang tạm dừng")).toBeInTheDocument();
  });

  it("L8: phòng đã đóng, tải lại trang, đáp án chờ vẫn được gửi và hiện là gửi muộn", async () => {
    save = offline;
    const first = await openExam();
    fireEvent.click(option("Phương án a1"));
    await pass(0);
    first.unmount();

    room = { ...room, exam_status: "CLOSED", attempt_state: "SUBMITTED", remaining_s: 0 };
    await openExam();
    expect(
      screen.getByText("Còn 1 câu chưa gửi được. Máy đang tự thử lại.")
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Thoát/ })).not.toBeInTheDocument();

    save = () => "late";
    await pass(5000);
    expect(calls.at(-1)).toBe("save q1-a");
    expect(
      screen.getByText("1 câu đến sau khi hết giờ. Giáo viên sẽ xem và quyết định.")
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Thoát/ })).toBeInTheDocument();
  });

  it("máy chủ không nhận đáp án sau khi đóng phòng thì nói rõ lý do", async () => {
    save = offline;
    await openExam();
    fireEvent.click(option("Phương án a1"));
    await pass(0);
    room = { ...room, exam_status: "REVIEWED", attempt_state: "SUBMITTED" };
    save = () => new ApiError("Kết quả đã được duyệt. Em hãy báo giáo viên.", 409, "EXAM_REVIEWED");
    await pass(9000);
    expect(screen.getByText(/Kết quả đã được duyệt\. Em hãy báo giáo viên\./)).toBeInTheDocument();
  });

  it("mất mạng không đẩy học sinh về màn hình nhập mã", async () => {
    await openExam();
    vi.mocked(roomApi.getMyAttempt).mockRejectedValue(offline());
    vi.mocked(studentExamApi.syncAttempt).mockRejectedValue(offline());
    await pass(9000);
    expect(screen.getByText("Nội dung câu 1")).toBeInTheDocument();
    expect(window.sessionStorage.getItem("eg_student_token")).toBe("token");
    expect(screen.queryByText(/Failed to fetch/)).not.toBeInTheDocument();
  });

  it("đồng hồ vẫn đúng sau khi điện thoại ngủ lúc mất mạng", async () => {
    await openExam();
    vi.mocked(studentExamApi.syncAttempt).mockRejectedValue(offline());
    vi.mocked(roomApi.getMyAttempt).mockRejectedValue(offline());
    // Three minutes pass without a single timer running
    vi.setSystemTime(Date.now() + 180_000);
    await pass(1000);
    expect(screen.getByText("06:59")).toBeInTheDocument();
  });

  it("giữ một kết nối trực tiếp suốt buổi thi", async () => {
    const opened = vi.fn();
    class FakeSocket {
      static OPEN = 1;
      readyState = 1;
      constructor() {
        opened();
      }
      send() {}
      close() {}
    }
    vi.stubGlobal("WebSocket", FakeSocket);
    await openExam();
    await pass(15000);
    expect(opened).toHaveBeenCalledTimes(1);
  });

  it("thiết bị bị đặt lại thì về màn hình chọn tên", async () => {
    await openExam();
    vi.mocked(roomApi.getMyAttempt).mockRejectedValue(new ApiError("Phiên đã bị đặt lại.", 401, null));
    await pass(4000);
    expect(screen.getByLabelText("Mã phòng")).toBeInTheDocument();
    expect(window.sessionStorage.getItem("eg_student_token")).toBeNull();
  });

  it("tải đề lỗi mạng thì tự tải lại", async () => {
    vi.mocked(studentExamApi.getPaper).mockRejectedValueOnce(offline());
    await openExam();
    await pass(5000);
    expect(screen.getByText("Nội dung câu 1")).toBeInTheDocument();
  });

  it("không có bộ nhớ thì báo em đừng tải lại trang", async () => {
    vi.spyOn(localStorage, "setItem").mockImplementation(() => {
      throw new DOMException("blocked", "SecurityError");
    });
    await openExam();
    expect(
      screen.getByText(
        "Trình duyệt này không lưu tạm được. Khi mất mạng, em đừng tải lại hay đóng trang."
      )
    ).toBeInTheDocument();
  });
});
