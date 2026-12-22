const LABELS: Record<string, string> = {
  DRAFT: "Chưa mở phòng",
  READY: "Chưa mở phòng",
  WAITING: "Phòng chờ",
  RUNNING: "Đang thi",
  CLOSED: "Đã thu bài",
  REVIEWED: "Đã duyệt điểm",
  PUBLISHED: "Đã công bố",
  CANCELLED: "Đã hủy",
};

/** What a teacher reads instead of the server's status name. */
export function examStatusLabel(status: string, isPaused = false): string {
  if (status === "RUNNING" && isPaused) return "Đang tạm dừng";
  return LABELS[status] ?? "Chưa rõ";
}

/** Not over yet: still to be opened, waiting, or running. */
export function isUnfinished(status: string): boolean {
  return ["DRAFT", "READY", "WAITING", "RUNNING"].includes(status);
}

/** Server time in this laptop's own time zone. The server may leave out the zone; it always means UTC. */
export function formatWhen(iso: string): string {
  const at = new Date(/(Z|[+-]\d\d:?\d\d)$/.test(iso) ? iso : `${iso}Z`);
  const two = (n: number) => String(n).padStart(2, "0");
  return `${two(at.getHours())}:${two(at.getMinutes())}, ${two(at.getDate())}/${two(at.getMonth() + 1)}/${at.getFullYear()}`;
}
