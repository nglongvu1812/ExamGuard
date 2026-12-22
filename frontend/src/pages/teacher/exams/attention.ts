import type { MonitoringRosterEntryDTO } from "../../../api/client";
import { JOIN_FLAG_TEXT } from "./joinFlags";

export interface AttentionItem {
  student: MonitoringRosterEntryDTO;
  lines: string[];
  canApprove: boolean;
  canDismiss: boolean;
}

export function duration(seconds: number): string {
  return seconds < 60 ? `${seconds} giây` : `${Math.round(seconds / 60)} phút`;
}

export const isOffline = (s: MonitoringRosterEntryDTO) =>
  s.presence_state === "DISCONNECTED" && (s.attempt_state === "ACTIVE" || s.attempt_state === "LOCKED_PENDING_REVIEW");
const isLocked = (s: MonitoringRosterEntryDTO) => s.attempt_state === "LOCKED_PENDING_REVIEW";

/** Who may need the teacher now: open incidents, then joins to look at, then the longest without a signal. */
export function needsAttention(roster: MonitoringRosterEntryDTO[], questionCount: number): AttentionItem[] {
  const rank = (s: MonitoringRosterEntryDTO) => {
    if (s.open_incident_id || isLocked(s)) return 0;
    if (s.attempt_state === "PENDING_APPROVAL" || s.join_flags.length > 0) return 1;
    return isOffline(s) ? 2 : 3;
  };
  return roster
    .filter((s) => s.attempt_id !== null && rank(s) < 3)
    .sort((a, b) => rank(a) - rank(b) || (rank(a) === 2 ? (b.heartbeat_age_s ?? 0) - (a.heartbeat_age_s ?? 0) : 0))
    .map((student) => {
      const s = student;
      const waiting = s.attempt_state === "PENDING_APPROVAL";
      const rebound = s.join_flags.includes("REBOUND");
      const lines: string[] = [];
      if (isLocked(s)) lines.push(["Đang tạm khóa", s.open_incident_summary].filter(Boolean).join(": "));
      else if (s.open_incident_summary) lines.push(s.open_incident_summary);
      if (waiting && s.join_flags.length === 0) lines.push("Vừa vào, chờ thầy/cô cho làm bài");
      lines.push(...s.join_flags.map((flag) => JOIN_FLAG_TEXT[flag] ?? "Cần thầy/cô xem"));
      if (isOffline(s)) {
        const since = s.heartbeat_age_s === null ? "" : ` ${duration(s.heartbeat_age_s)}`;
        lines.push(`Mất mạng${since}, đã lưu ${s.answered_count} trên ${questionCount} câu.`);
      }
      return {
        student,
        lines,
        canApprove: waiting || rebound,
        canDismiss: s.join_flags.length > 0 && !waiting && !rebound,
      };
    });
}

/** Four numbers that never count a student twice and always add up to the class. */
export function countRoom(roster: MonitoringRosterEntryDTO[]) {
  const counts = { working: 0, submitted: 0, offline: 0, absent: 0 };
  for (const s of roster) {
    if (s.attempt_state === "SUBMITTED" || s.attempt_state === "ENDED_WITH_REVIEW") counts.submitted += 1;
    else if (isOffline(s)) counts.offline += 1;
    else if (s.attempt_state === "ACTIVE" || isLocked(s)) counts.working += 1;
    else counts.absent += 1;
  }
  return counts;
}

/** One student's state in the class list. */
export function studentState(s: MonitoringRosterEntryDTO): string {
  if (isOffline(s)) return isLocked(s) ? "Đang tạm khóa, mất mạng" : "Mất mạng";
  switch (s.attempt_state) {
    case "ACTIVE":
      return s.presence_state === "SUSPECTED" ? "Đang làm, tín hiệu yếu" : "Đang làm";
    case "SUBMITTED":
      return "Đã nộp";
    case "ENDED_WITH_REVIEW":
      return "Thầy/cô đã kết thúc bài";
    case "LOCKED_PENDING_REVIEW":
      return "Đang tạm khóa";
    case "PENDING_APPROVAL":
      return "Đang chờ cho vào";
    case "READY":
      return "Đã vào, chưa mở đề";
    default:
      return "Chưa vào";
  }
}
