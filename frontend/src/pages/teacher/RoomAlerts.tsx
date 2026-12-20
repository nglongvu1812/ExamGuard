import { Play, Square } from "lucide-react";
import type { RoomMonitoringSnapshotDTO } from "../../api/client";

function duration(seconds: number): string {
  return seconds < 60 ? `${seconds} giây` : `${Math.round(seconds / 60)} phút`;
}

/** The whole class has run out of time; students with extra time of their own may still be working. */
export function isClassTimeUp(snapshot: RoomMonitoringSnapshotDTO): boolean {
  return snapshot.status === "RUNNING" && !snapshot.is_paused && snapshot.remaining_s <= 0;
}

interface RoomAlertsProps {
  snapshot: RoomMonitoringSnapshotDTO;
  onResume: (compensate: boolean) => void;
  onClose: () => void;
}

/** What the teacher has to decide or look at right now. Shows nothing when all is well. */
export function RoomAlerts({ snapshot, onResume, onClose }: RoomAlertsProps) {
  const { interruption, summary } = snapshot;
  const timeUp = isClassTimeUp(snapshot);
  const disconnected =
    snapshot.status === "RUNNING"
      ? snapshot.roster.filter(
          (s) =>
            s.presence_state === "DISCONNECTED" &&
            (s.attempt_state === "ACTIVE" || s.attempt_state === "LOCKED_PENDING_REVIEW")
        )
      : [];
  const timeUpMessage = [
    summary.time_up_unsubmitted_count > 0
      ? `Đã hết giờ, còn ${summary.time_up_unsubmitted_count} em chưa nộp được.`
      : summary.extra_time_running_count > 0
      ? "Đã hết giờ chung."
      : "Đã hết giờ, các em đã nộp hết.",
    summary.extra_time_running_count > 0 ? `${summary.extra_time_running_count} em còn giờ riêng.` : "",
  ]
    .join(" ")
    .trim();

  return (
    <>
      {interruption ? (
        <div role="alert" className="rounded-lg border border-amber-300 bg-amber-50 p-4 space-y-3">
          <div>
            <p className="text-sm font-bold text-amber-950">
              {`Bị gián đoạn khoảng ${duration(interruption.gap_s)}. Bù giờ cho cả lớp?`}
            </p>
            <p className="mt-1 text-xs text-amber-900">
              Máy này đã tắt hoặc ngủ trong giờ thi. Đồng hồ đang dừng, đáp án đã lưu vẫn còn nguyên.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => onResume(true)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#0F766E] px-3.5 py-2 text-sm font-semibold text-white"
            >
              <Play className="h-4 w-4" aria-hidden="true" />
              <span>Bù giờ và tiếp tục</span>
            </button>
            <button
              type="button"
              onClick={() => onResume(false)}
              className="rounded-lg border border-amber-400 bg-white px-3.5 py-2 text-sm font-semibold text-amber-950"
            >
              Tiếp tục, không bù giờ
            </button>
          </div>
        </div>
      ) : null}

      {timeUp ? (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-amber-300 bg-amber-50 p-4"
        >
          <p className="text-sm font-bold text-amber-950">{timeUpMessage}</p>
          <button
            type="button"
            onClick={onClose}
            className="inline-flex items-center gap-1.5 rounded-lg bg-red-700 px-3.5 py-2 text-sm font-semibold text-white"
          >
            <Square className="h-4 w-4" aria-hidden="true" />
            <span>Đóng phòng thu bài</span>
          </button>
        </div>
      ) : null}

      {disconnected.length > 0 ? (
        <div role="status" className="rounded-lg border border-amber-200 bg-white p-4">
          <p className="text-sm font-bold text-slate-900">Cần chú ý</p>
          <ul className="mt-1 space-y-0.5 text-sm text-slate-800">
            {disconnected.map((s) => (
              <li key={s.student_id}>
                {`${s.full_name} (${s.roster_code}): mất kết nối`}
                {s.heartbeat_age_s !== null ? ` ${duration(s.heartbeat_age_s)}` : ""}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </>
  );
}
