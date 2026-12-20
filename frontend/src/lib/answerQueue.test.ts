import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, type SaveAnswerAckResponse } from "../api/client";
import { createAnswerQueue, type QueuedAnswer } from "./answerQueue";
import { listKeys } from "./safeStorage";

type Reply = "saved" | "late" | Error;

function ack(item: QueuedAnswer, status: "saved" | "late"): SaveAnswerAckResponse {
  return {
    status,
    attempt_id: "att",
    question_version_id: item.question_version_id,
    selected_option_ids: item.selected_option_ids,
    server_revision: 1,
    idempotency_key: item.idempotency_key,
    committed_at: "2026-12-20T00:00:00Z",
    duplicate: false,
  };
}

/** Answers each request with the next scripted reply, then with "saved". */
function server(...replies: Reply[]) {
  const received: QueuedAnswer[] = [];
  const send = vi.fn(async (item: QueuedAnswer) => {
    received.push({ ...item });
    const reply = replies.shift() ?? "saved";
    if (reply instanceof Error) throw reply;
    return ack(item, reply);
  });
  return { send, received, choices: () => received.map((r) => r.selected_option_ids[0]) };
}

const offline = () => new TypeError("Failed to fetch");
const settle = () => new Promise((resolve) => setTimeout(resolve, 0));
const storedKeys = () => listKeys("eg_answer_att:");

afterEach(() => {
  vi.restoreAllMocks();
});

describe("answerQueue", () => {
  it("L1: đổi A sang B sau khi mất mạng, máy chủ nhận A rồi B, B là cuối", async () => {
    const s = server(offline());
    const queue = createAnswerQueue({ attemptId: "att", send: s.send });
    queue.enqueue("q1", ["A"]);
    await settle();
    expect(queue.getSnapshot().status.q1).toBe("waiting");
    queue.enqueue("q1", ["B"]);
    await queue.flush();
    expect(s.choices()).toEqual(["A", "A", "B"]);
    expect(queue.getSnapshot().items).toHaveLength(0);
    expect(queue.getSnapshot().status.q1).toBe("saved");
    expect(storedKeys()).toEqual([]);
  });

  it("L1: A hết giờ chờ, chọn B; A được gửi lại cùng khóa trước B", async () => {
    let giveUp: (reason: Error) => void = () => {};
    const received: QueuedAnswer[] = [];
    const send = vi.fn((item: QueuedAnswer) => {
      received.push({ ...item });
      if (received.length === 1) {
        return new Promise<SaveAnswerAckResponse>((_, reject) => {
          giveUp = reject;
        });
      }
      return Promise.resolve(ack(item, "saved"));
    });
    const queue = createAnswerQueue({ attemptId: "att", send });
    queue.enqueue("q1", ["A"]);
    queue.enqueue("q1", ["B"]);
    giveUp(new DOMException("Aborted", "AbortError"));
    await settle();
    await queue.flush();
    expect(received.map((r) => r.selected_option_ids[0])).toEqual(["A", "A", "B"]);
    expect(received[1]?.idempotency_key).toBe(received[0]?.idempotency_key);
    expect(received[2]?.idempotency_key).not.toBe(received[0]?.idempotency_key);
  });

  it("L2: thêm câu 2 trong lúc đang gửi câu 1, câu 2 vẫn được gửi", async () => {
    let answer: (value: SaveAnswerAckResponse) => void = () => {};
    const received: string[] = [];
    const send = vi.fn((item: QueuedAnswer) => {
      received.push(item.question_version_id);
      if (item.question_version_id !== "q1") return Promise.resolve(ack(item, "saved"));
      return new Promise<SaveAnswerAckResponse>((resolve) => {
        answer = () => resolve(ack(item, "saved"));
      });
    });
    const queue = createAnswerQueue({ attemptId: "att", send });
    queue.enqueue("q1", ["A"]);
    queue.enqueue("q2", ["C"]);
    expect(received).toEqual(["q1"]);
    answer(undefined as never);
    await queue.flush();
    expect(received).toEqual(["q1", "q2"]);
    expect(queue.getSnapshot().items).toHaveLength(0);
  });

  it("chỉ giữ lựa chọn mới nhất chưa gửi của một câu", async () => {
    const s = server(offline());
    const queue = createAnswerQueue({ attemptId: "att", send: s.send });
    queue.enqueue("q0", ["A"]); // in flight, so everything below waits unsent
    queue.enqueue("q1", ["A"]);
    queue.enqueue("q1", ["B"]);
    queue.enqueue("q1", ["C"]);
    expect(queue.getSnapshot().items.map((i) => i.selected_option_ids[0])).toEqual(["A", "C"]);
    expect(storedKeys()).toHaveLength(2);
    await settle();
    await queue.flush();
    expect(s.choices()).toEqual(["A", "A", "C"]);
  });

  it("ACK của lựa chọn cũ không báo đã lưu khi còn lựa chọn mới hơn", async () => {
    const seen: (string | undefined)[] = [];
    const queue = createAnswerQueue({
      attemptId: "att",
      send: async (item) => {
        seen.push(queue.getSnapshot().status.q1);
        return ack(item, "saved");
      },
    });
    queue.enqueue("q1", ["A"]);
    queue.enqueue("q1", ["B"]);
    await queue.flush();
    expect(seen[1]).toBe("sending");
    expect(queue.getSnapshot().status.q1).toBe("saved");
  });

  it("ghi bộ nhớ trước khi gọi send", async () => {
    const storedWhenSending: string[] = [];
    const queue = createAnswerQueue({
      attemptId: "att",
      send: async (item) => {
        storedWhenSending.push(localStorage.getItem(`eg_answer_att:${item.idempotency_key}`) ?? "");
        return ack(item, "saved");
      },
    });
    queue.enqueue("q1", ["A"]);
    await queue.flush();
    expect(JSON.parse(storedWhenSending[0] ?? "{}")).toMatchObject({
      selected_option_ids: ["A"],
      attempted: true,
    });
  });

  it("tải lại trang: hàng đợi mới đọc lại đủ mục và giữ nguyên khóa", async () => {
    const before = server(offline());
    const old = createAnswerQueue({ attemptId: "att", send: before.send });
    old.enqueue("q1", ["A"]);
    old.enqueue("q2", ["B"]);
    await settle();
    localStorage.setItem("eg_answer_att:broken", "{not json");

    const after = server();
    const queue = createAnswerQueue({ attemptId: "att", send: after.send });
    expect(queue.getSnapshot().items).toEqual(old.getSnapshot().items);
    expect(queue.getSnapshot().status).toEqual({ q1: "waiting", q2: "waiting" });
    await queue.flush();
    expect(after.received[0]?.idempotency_key).toBe(before.received[0]?.idempotency_key);
    expect(after.choices()).toEqual(["A", "B"]);
  });

  it("hai hàng đợi cùng attemptId không xóa mục của nhau", async () => {
    const tab1 = createAnswerQueue({ attemptId: "att", send: server(offline()).send });
    const s2 = server();
    const tab2 = createAnswerQueue({ attemptId: "att", send: s2.send });
    tab1.enqueue("q1", ["A"]);
    await settle();
    tab2.enqueue("q2", ["B"]);
    await tab2.flush();
    expect(s2.choices()).toEqual(["A", "B"]); // the other tab's answer is sent, never just removed
    expect(storedKeys()).toEqual([]);
  });

  it("tab cũ không gửi đè lựa chọn mới hơn của tab khác", async () => {
    const s1 = server(offline());
    const tab1 = createAnswerQueue({ attemptId: "att", send: s1.send });
    tab1.enqueue("q0", ["X"]);
    tab1.enqueue("q1", ["A"]);
    await settle();
    const s2 = server();
    const tab2 = createAnswerQueue({ attemptId: "att", send: s2.send });
    tab2.enqueue("q1", ["B"]);
    await tab2.flush();
    await tab1.flush();
    expect(s2.choices().at(-1)).toBe("B");
    expect(s1.choices()).toEqual(["X"]); // only the try that failed
    expect(tab1.getSnapshot().items).toHaveLength(0);
    expect(tab1.getSnapshot().status.q1).toBeUndefined();
  });

  it("thấy đáp án tab khác thêm sau khi mình đã mở", async () => {
    const tab2 = createAnswerQueue({ attemptId: "att", send: server(offline()).send });
    const tab1 = createAnswerQueue({ attemptId: "att", send: server(offline()).send });
    tab1.enqueue("q1", ["A"]);
    await settle();
    await tab2.flush();
    expect(tab2.getSnapshot()).toMatchObject({ items: [{ selected_option_ids: ["A"] }], status: { q1: "waiting" } });
  });

  it("dữ liệu trình duyệt bị xóa giữa giờ: câu đang chờ vẫn được gửi", async () => {
    const s = server(offline());
    const queue = createAnswerQueue({ attemptId: "att", send: s.send });
    queue.enqueue("q1", ["A"]);
    await settle();
    localStorage.clear();
    await queue.flush();
    expect(s.choices()).toEqual(["A", "A"]);
    expect(queue.getSnapshot().status.q1).toBe("saved");
  });

  it("tab thứ hai không gửi lại lựa chọn cũ mà tab đầu đã thay", async () => {
    const s1 = server(offline(), offline());
    const tab1 = createAnswerQueue({ attemptId: "att", send: s1.send });
    tab1.enqueue("q0", ["A"]);
    tab1.enqueue("q1", ["A"]);
    await settle();
    const s2 = server();
    const tab2 = createAnswerQueue({ attemptId: "att", send: s2.send });
    tab1.enqueue("q1", ["B"]);
    await settle();
    await tab1.flush();
    await tab2.flush();
    expect(s2.choices()).toEqual([]);
    expect(tab2.getSnapshot().items).toHaveLength(0);
  });

  it("tạm dừng thì giữ và thử lại; 400 thì dừng và nêu lý do", async () => {
    const s = server(
      new ApiError("Phòng thi đang tạm dừng bởi giáo viên.", 409, "EXAM_PAUSED"),
      new ApiError("Phương án lựa chọn không hợp lệ.", 400, null)
    );
    const queue = createAnswerQueue({ attemptId: "att", send: s.send });
    queue.enqueue("q1", ["A"]);
    await settle();
    expect(queue.getSnapshot()).toMatchObject({
      status: { q1: "waiting" },
      holdReason: "Phòng thi đang tạm dừng bởi giáo viên.",
    });
    expect(queue.getSnapshot().items).toHaveLength(1);

    await queue.flush();
    expect(queue.getSnapshot()).toMatchObject({
      items: [],
      status: { q1: "refused" },
      holdReason: null,
      refusedReason: "Phương án lựa chọn không hợp lệ.",
    });
    await queue.flush();
    expect(s.send).toHaveBeenCalledTimes(2);
  });

  it.each([401, 408, 429, 500, 503])("lỗi %i thì giữ đáp án", async (status) => {
    const queue = createAnswerQueue({
      attemptId: "att",
      send: server(new ApiError("lỗi", status, null)).send,
    });
    queue.enqueue("q1", ["A"]);
    await settle();
    expect(queue.getSnapshot().items).toHaveLength(1);
    expect(queue.getSnapshot().status.q1).toBe("waiting");
  });

  it("status late khi máy chủ trả late, còn nhớ sau khi tải lại", async () => {
    const queue = createAnswerQueue({ attemptId: "att", send: server("late").send });
    queue.enqueue("q1", ["A"]);
    await queue.flush();
    expect(queue.getSnapshot().status.q1).toBe("late");
    const reloaded = createAnswerQueue({ attemptId: "att", send: server().send });
    expect(reloaded.getSnapshot().status.q1).toBe("late");
    reloaded.enqueue("q1", ["B"]); // more time was given
    await reloaded.flush();
    expect(
      createAnswerQueue({ attemptId: "att", send: server().send }).getSnapshot().status.q1
    ).toBeUndefined();
  });

  it("không có bộ nhớ: vẫn gửi được, storageOk là false", async () => {
    vi.spyOn(localStorage, "setItem").mockImplementation(() => {
      throw new DOMException("blocked", "SecurityError");
    });
    const s = server();
    const queue = createAnswerQueue({ attemptId: "att", send: s.send });
    expect(queue.getSnapshot().storageOk).toBe(false);
    queue.enqueue("q1", ["A"]);
    await queue.flush();
    expect(s.choices()).toEqual(["A"]);
    expect(queue.getSnapshot().status.q1).toBe("saved");
  });

  it("snapshot giữ nguyên tham chiếu khi chưa đổi và báo cho người nghe khi đổi", async () => {
    const queue = createAnswerQueue({ attemptId: "att", send: server().send });
    const first = queue.getSnapshot();
    expect(queue.getSnapshot()).toBe(first);
    const listener = vi.fn();
    const stop = queue.subscribe(listener);
    queue.enqueue("q1", ["A"]);
    await queue.flush();
    expect(listener).toHaveBeenCalled();
    expect(queue.getSnapshot()).not.toBe(first);
    stop();
    listener.mockClear();
    queue.enqueue("q1", ["B"]);
    expect(listener).not.toHaveBeenCalled();
  });
});
