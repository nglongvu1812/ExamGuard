import { describe, expect, it } from "vitest";
import { student } from "../../../test/teacherFixtures";
import { countRoom, needsAttention } from "./attention";

const em = (name: string, extra: Parameters<typeof student>[0]) =>
  student({ student_id: name, full_name: name, attempt_id: `att-${name}`, ...extra });

describe("needsAttention", () => {
  it("sự cố trước, rồi em chờ vào và em cần xem, rồi em mất mạng lâu nhất", () => {
    const list = needsAttention(
      [
        em("ổn", {}),
        em("mất ngắn", { presence_state: "DISCONNECTED", heartbeat_age_s: 40, answered_count: 14 }),
        em("mất lâu", { presence_state: "DISCONNECTED", heartbeat_age_s: 130, answered_count: 9 }),
        em("chờ", { attempt_state: "PENDING_APPROVAL" }),
        em("khóa", { attempt_state: "LOCKED_PENDING_REVIEW", open_incident_id: "i", open_incident_summary: "Kiểm tra máy" }),
        em("dấu", { join_flags: ["NAME_CONTESTED"] }),
      ],
      20
    );
    expect(list.map((i) => [i.student.full_name, i.lines])).toEqual([
      ["khóa", ["Đang tạm khóa: Kiểm tra máy"]],
      ["chờ", ["Vừa vào, chờ thầy/cô cho làm bài"]],
      ["dấu", ["Có máy khác chọn tên này"]],
      ["mất lâu", ["Mất mạng 2 phút, đã lưu 9 trên 20 câu."]],
      ["mất ngắn", ["Mất mạng 40 giây, đã lưu 14 trên 20 câu."]],
    ]);
  });

  it("một em có nhiều chuyện thì chỉ hiện một dòng, đủ các lý do", () => {
    const list = needsAttention(
      [em("a", { join_flags: ["REBOUND"], presence_state: "DISCONNECTED", heartbeat_age_s: 60, answered_count: 2 })],
      3
    );
    expect(list).toHaveLength(1);
    expect(list[0]?.lines).toEqual([
      "Máy mới nhận lại tên này, chờ thầy/cô cho vào",
      "Mất mạng 1 phút, đã lưu 2 trên 3 câu.",
    ]);
    expect(list[0]).toMatchObject({ canApprove: true, canDismiss: false });
  });

  it("em chờ vào thì cho vào, em có dấu mà đã vào thì đánh dấu đã xem", () => {
    const [waiting, flagged] = needsAttention(
      [
        em("chờ", { attempt_state: "PENDING_APPROVAL", join_flags: ["LATE_JOIN"] }),
        em("dấu", { join_flags: ["SECOND_NAME"] }),
      ],
      3
    );
    expect(waiting).toMatchObject({ canApprove: true, canDismiss: false, lines: ["Vào khi đang thi"] });
    expect(flagged).toMatchObject({ canApprove: false, canDismiss: true });
  });

  it("tín hiệu yếu, chưa vào, đã nộp thì không cần chú ý", () => {
    expect(
      needsAttention(
        [
          em("yếu", { presence_state: "SUSPECTED", heartbeat_age_s: 7 }),
          em("vắng", { attempt_id: null, attempt_state: "NOT_JOINED", presence_state: "OFFLINE" }),
          em("nộp", { attempt_state: "SUBMITTED", presence_state: "DISCONNECTED", heartbeat_age_s: 300 }),
        ],
        3
      )
    ).toEqual([]);
  });
});

it("bốn con số không trùng nhau và cộng lại đủ sĩ số", () => {
  const roster = [
    em("làm", {}),
    em("khóa", { attempt_state: "LOCKED_PENDING_REVIEW" }),
    em("yếu", { presence_state: "SUSPECTED" }),
    em("mất", { presence_state: "DISCONNECTED" }),
    em("nộp", { attempt_state: "SUBMITTED", presence_state: "DISCONNECTED" }),
    em("kết thúc", { attempt_state: "ENDED_WITH_REVIEW" }),
    em("chờ", { attempt_state: "PENDING_APPROVAL", presence_state: "DISCONNECTED" }),
    em("vắng", { attempt_id: null, attempt_state: "NOT_JOINED" }),
  ];
  expect(countRoom(roster)).toEqual({ working: 3, submitted: 2, offline: 1, absent: 2 });
});
