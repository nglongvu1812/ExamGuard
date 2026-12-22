import { monitoringApi, roomApi, type MonitoringRosterEntryDTO } from "../../../api/client";
import { useAskReason } from "../../../components/ConfirmDialog";
import type { Room } from "./useRoom";

export interface StudentActions {
  approve: (student: MonitoringRosterEntryDTO) => Promise<void>;
  dismiss: (student: MonitoringRosterEntryDTO) => Promise<void>;
  release: (student: MonitoringRosterEntryDTO) => Promise<void>;
  lock: (student: MonitoringRosterEntryDTO) => Promise<void>;
}

/** What the teacher can do to one student, the same from every list that shows the student. */
export function useStudentActions(examId: string, run: Room["run"]): StudentActions {
  const askReason = useAskReason();
  return {
    approve: async (s) => void (await run(() => roomApi.approveAttempt(examId, s.attempt_id!))),
    dismiss: async (s) => void (await run(() => roomApi.dismissReview(examId, s.attempt_id!))),
    release: async (s) => {
      const reason = await askReason({
        title: "Gỡ tên khỏi máy này",
        message: `Máy đang giữ tên ${s.full_name} (${s.roster_code}) sẽ bị đưa ra khỏi phòng. Bài đã lưu vẫn còn. Máy nào chọn lại tên này phải chờ thầy/cô cho vào.`,
        confirmLabel: "Gỡ tên",
        initial: "Đổi sang máy khác",
      });
      if (reason === null) return;
      await run(
        () => roomApi.resetDevice(examId, s.attempt_id!, reason),
        `Đã gỡ tên ${s.full_name} khỏi máy cũ. Khi em chọn lại tên, thầy/cô bấm Cho vào.`
      );
    },
    lock: async (s) => {
      const reason = await askReason({
        title: "Khóa tạm bài làm",
        message: `${s.full_name} không làm tiếp được cho tới khi thầy/cô mở khóa. Bài đã lưu vẫn còn, đồng hồ của em vẫn chạy.`,
        confirmLabel: "Khóa tạm",
        initial: "Kiểm tra máy của em",
      });
      if (reason === null) return;
      await run(() => monitoringApi.lockAttempt(examId, s.attempt_id!, reason), `Đã khóa tạm bài của ${s.full_name}.`);
    },
  };
}
