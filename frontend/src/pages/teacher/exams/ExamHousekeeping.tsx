import { useNavigate } from "react-router-dom";
import { examApi, type ExamDetailDTO, type RoomMonitoringSnapshotDTO } from "../../../api/client";
import { useConfirm } from "../../../components/ConfirmDialog";
import type { Room } from "./useRoom";

interface ExamHousekeepingProps {
  exam: ExamDetailDTO;
  snapshot: RoomMonitoringSnapshotDTO;
  run: Room["run"];
}

const BUTTON = "rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold hover:bg-slate-50";

/** Take a finished exam off the list: delete it if nobody ever came in, otherwise only hide it. */
export function ExamHousekeeping({ exam, snapshot, run }: ExamHousekeepingProps) {
  const confirm = useConfirm();
  const navigate = useNavigate();

  if (exam.archived_at) {
    return (
      <button
        type="button"
        onClick={() => void run(() => examApi.restoreExam(exam.exam_id), "Buổi thi đã hiện lại trong danh sách.")}
        className={BUTTON}
      >
        Khôi phục
      </button>
    );
  }
  if (snapshot.roster.some((s) => s.attempt_id !== null)) {
    return (
      <button
        type="button"
        onClick={() =>
          void run(
            () => examApi.archiveExam(exam.exam_id),
            "Đã ẩn buổi thi khỏi danh sách. Bài làm vẫn còn nguyên, khôi phục được bất cứ lúc nào."
          )
        }
        className={BUTTON}
      >
        Ẩn buổi thi
      </button>
    );
  }
  return (
    <button
      type="button"
      onClick={() =>
        void confirm({
          title: "Xóa buổi thi",
          message: "Chưa có học sinh nào vào buổi này. Xóa rồi không lấy lại được.",
          confirmLabel: "Xóa buổi thi",
          danger: true,
        }).then(async (ok) => {
          if (ok && (await run(() => examApi.deleteExam(exam.exam_id)))) navigate("/", { replace: true });
        })
      }
      className={BUTTON}
    >
      Xóa buổi thi
    </button>
  );
}
