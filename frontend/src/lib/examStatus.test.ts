import { expect, it } from "vitest";
import { examStatusLabel, formatWhen } from "./examStatus";

it.each([
  ["DRAFT", "Chưa mở phòng"],
  ["READY", "Chưa mở phòng"],
  ["WAITING", "Phòng chờ"],
  ["RUNNING", "Đang thi"],
  ["CLOSED", "Đã thu bài"],
  ["REVIEWED", "Đã duyệt điểm"],
  ["PUBLISHED", "Đã công bố"],
  ["CANCELLED", "Đã hủy"],
])("nói %s bằng tiếng Việt", (status, label) => {
  expect(examStatusLabel(status)).toBe(label);
});

it("đang thi mà tạm dừng thì nói là tạm dừng, trạng thái khác thì không", () => {
  expect(examStatusLabel("RUNNING", true)).toBe("Đang tạm dừng");
  expect(examStatusLabel("CLOSED", true)).toBe("Đã thu bài");
});

it("ghi giờ theo giờ của máy, kể cả khi máy chủ không ghi múi giờ", () => {
  const local = new Date(2026, 11, 22, 14, 5);
  const iso = local.toISOString();
  expect(formatWhen(iso)).toBe("14:05, 22/12/2026");
  expect(formatWhen(iso.replace("Z", "+00:00"))).toBe("14:05, 22/12/2026");
  expect(formatWhen(iso.replace(".000Z", ".123456"))).toBe("14:05, 22/12/2026");
});
