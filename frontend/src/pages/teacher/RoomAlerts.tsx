import { Play, Square } from "lucide-react";
import type { RoomMonitoringSnapshotDTO } from "../../api/client";
import { duration } from "./exams/attention";

/** The whole class has run out of time; students with extra time of their own may still be working. */
export function isClassTimeUp(snapshot: RoomMonitoringSnapshotDTO): boolean {
  return snapshot.status === "RUNNING" && !snapshot.is_paused && snapshot.remaining_s <= 0;
}

interface RoomAlertsProps {
  snapshot: RoomMonitoringSnapshotDTO;
  onResume: (compensate: boolean) => void;
  onClose: () => void;
}

/** What the teacher has to decide for the whole room right now. Shows nothing when all is well. */
export function RoomAlerts({ snapshot, onResume, onClose }: RoomAlertsProps) {
  const { interruption, summary } = snapshot;
  const timeUp = isClassTimeUp(snapshot);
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
    </>
  );
}
