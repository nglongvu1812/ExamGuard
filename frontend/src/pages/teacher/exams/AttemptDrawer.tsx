import { useEffect, useRef, useState } from "react";
import { monitoringApi, type AttemptTimelineResponse, type MonitoringRosterEntryDTO } from "../../../api/client";
import { useAskReason } from "../../../components/ConfirmDialog";
import { errorText } from "../../../lib/errorText";
import { formatWhen } from "../../../lib/examStatus";
import { studentState } from "./attention";
import type { StudentActions } from "./useStudentActions";
import type { Room } from "./useRoom";

const EVENT_TEXT: Record<string, string> = {
  HEARTBEAT_SUSPECTED: "Tín hiệu yếu",
  HEARTBEAT_TIMEOUT: "Mất mạng",
  RECONNECTED: "Có mạng lại",
  ACTIVE: "Bắt đầu có tín hiệu",
  LOCKED_PENDING_REVIEW: "Bài được tạm khóa",
  APP_HIDDEN: "Rời màn hình làm bài",
  PAGE_UNLOADED: "Đóng trang làm bài",
  NETWORK_LOST: "Máy của em báo mất mạng",
  CLIENT_RELOAD: "Mở lại trang làm bài",
  TEACHER_MANUAL_LOCK: "Thầy/cô khóa tạm",
  TEACHER_UNLOCK: "Thầy/cô mở khóa",
  TEACHER_EXTEND_TIME: "Thầy/cô cộng giờ riêng",
  TEACHER_REBIND: "Đổi sang máy khác",
  TEACHER_TERMINATE: "Thầy/cô kết thúc bài",
};

interface AttemptDrawerProps {
  examId: string;
  student: MonitoringRosterEntryDTO;
  questionCount: number;
  actions: StudentActions;
  run: Room["run"];
  onClose: () => void;
}

const BUTTON = "rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold hover:bg-slate-50";

/** Everything about one student: what the server saw, and what the teacher can do. */
export function AttemptDrawer({ examId, student, questionCount, actions, run, onClose }: AttemptDrawerProps) {
  const askReason = useAskReason();
  const closeRef = useRef<HTMLButtonElement>(null);
  const [timeline, setTimeline] = useState<AttemptTimelineResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [minutesText, setMinutesText] = useState("5");
  const attemptId = student.attempt_id!;

  useEffect(() => closeRef.current?.focus(), []);

  // Loaded again whenever something about this student changes in the room.
  const { attempt_state, presence_state, extra_time_s, open_incident_id, hidden_event_count } = student;
  useEffect(() => {
    let live = true;
    monitoringApi
      .getTimeline(examId, attemptId)
      .then((next) => {
        if (!live) return;
        setTimeline(next);
        setError(null);
      })
      .catch((err: unknown) => {
        if (live) setError(errorText(err));
      });
    return () => {
      live = false;
    };
  }, [examId, attemptId, attempt_state, presence_state, extra_time_s, open_incident_id, hidden_event_count]);

  const minutes = Number(minutesText);
  const minutesOk = Number.isInteger(minutes) && minutes >= 1 && minutes <= 60;
  const locked = attempt_state === "LOCKED_PENDING_REVIEW";
  const ended = attempt_state === "SUBMITTED" || attempt_state === "ENDED_WITH_REVIEW";
  const name = student.full_name;

  const resolve = async (
    action: "unlock" | "extend_time" | "terminate",
    ask: { title: string; message: string; confirmLabel: string; initial: string; danger?: boolean },
    done: string
  ) => {
    const reason = await askReason(ask);
    if (reason === null) return;
    await run(
      () =>
        monitoringApi.resolveIncident(examId, attemptId, {
          action,
          reason,
          extend_minutes: action === "extend_time" ? minutes : 0,
        }),
      done
    );
  };

  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-slate-900/40" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label={name}
        onClick={(e) => e.stopPropagation()}
        onKeyDown={(e) => {
          if (e.key === "Escape") onClose();
        }}
        className="flex h-full w-full max-w-lg flex-col bg-white shadow-xl"
      >
        <div className="flex items-start justify-between gap-3 border-b border-slate-200 p-5">
          <div className="min-w-0">
            <h2 className="text-lg font-semibold break-words">{name}</h2>
            <p className="mt-0.5 text-sm text-slate-600">
              <span className="font-mono-data">{student.roster_code}</span>
              {`. ${studentState(student)}, đã lưu ${student.answered_count} trên ${questionCount} câu.`}
              {extra_time_s > 0 ? ` Được cộng riêng ${Math.round(extra_time_s / 60)} phút.` : ""}
            </p>
          </div>
          <button ref={closeRef} type="button" onClick={onClose} className={BUTTON}>
            Đóng
          </button>
        </div>

        <div className="flex-1 space-y-6 overflow-y-auto p-5">
          {error ? (
            <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
              {error}
            </p>
          ) : null}

          {ended ? null : (
            <section className="space-y-3">
              <h3 className="font-semibold">Giúp em này</h3>
              <div className="flex flex-wrap items-center gap-2">
                {locked || open_incident_id ? (
                  <button
                    type="button"
                    onClick={() =>
                      void resolve(
                        "unlock",
                        {
                          title: "Mở khóa",
                          message: `${name} làm tiếp được ngay, giờ còn lại không đổi.`,
                          confirmLabel: "Mở khóa",
                          initial: "Đã kiểm tra, cho làm tiếp",
                        },
                        `${name} làm tiếp được rồi.`
                      )
                    }
                    className="rounded-lg bg-[#0F766E] px-3 py-2 text-sm font-semibold text-white hover:bg-[#0c5f59]"
                  >
                    Mở khóa cho làm tiếp
                  </button>
                ) : null}
                {attempt_state === "ACTIVE" ? (
                  <button type="button" onClick={() => void actions.lock(student)} className={BUTTON}>
                    Khóa tạm
                  </button>
                ) : null}
                {student.device_bound ? (
                  <button type="button" onClick={() => void actions.release(student)} className={BUTTON}>
                    Gỡ tên khỏi máy này
                  </button>
                ) : null}
              </div>
              {attempt_state === "PENDING_APPROVAL" ? null : (
                <>
                  <div className="flex flex-wrap items-center gap-2">
                    <input
                      type="number"
                      min={1}
                      max={60}
                      aria-label="Số phút cộng riêng"
                      value={minutesText}
                      onChange={(e) => setMinutesText(e.target.value)}
                      className="font-mono-data w-20 rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                    <span className="text-sm">phút</span>
                    <button
                      type="button"
                      disabled={!minutesOk}
                      onClick={() =>
                        void resolve(
                          "extend_time",
                          {
                            title: "Cộng giờ cho em",
                            message: `Chỉ ${name} được thêm ${minutes} phút.${locked ? " Bài đang tạm khóa sẽ được mở lại." : ""}`,
                            confirmLabel: `Cộng ${minutes} phút`,
                            initial: "Bù thời gian máy bị lỗi",
                          },
                          `Đã cộng ${minutes} phút cho ${name}.`
                        )
                      }
                      className={`${BUTTON} disabled:opacity-50`}
                    >
                      Cộng giờ cho em
                    </button>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      void resolve(
                        "terminate",
                        {
                          title: "Kết thúc bài của em",
                          message: `Máy chủ thu ${student.answered_count} câu ${name} đã lưu và kết thúc bài. Em không làm tiếp được, và việc này không hoàn tác được.`,
                          confirmLabel: "Kết thúc bài",
                          initial: "Em dừng làm bài",
                          danger: true,
                        },
                        `Đã kết thúc bài của ${name}.`
                      )
                    }
                    className="rounded-lg border border-red-200 bg-white px-3 py-2 text-sm font-semibold text-red-700 hover:bg-red-50"
                  >
                    Kết thúc bài của em
                  </button>
                </>
              )}
            </section>
          )}

          <section>
            <h3 className="font-semibold">Lịch sử</h3>
            <p className="mt-1 text-sm text-slate-600">
              Đây là tín hiệu kỹ thuật từ máy và mạng, không phải kết luận về học sinh.
            </p>
            {!timeline ? (
              <p className="mt-3 text-sm text-slate-600">{error ? "" : "Đang tải…"}</p>
            ) : timeline.events.length + timeline.incidents.length === 0 ? (
              <p className="mt-3 text-sm text-slate-600">Chưa có gì.</p>
            ) : (
              <ul className="mt-2 divide-y divide-slate-200 text-sm">
                {timeline.incidents.map((i) => (
                  <li key={i.id} className="py-2">
                    <p className="font-medium">{i.summary}</p>
                    <p className="text-slate-600">
                      {formatWhen(i.opened_at)}
                      {i.resolved_at
                        ? `. Đã xử lý lúc ${formatWhen(i.resolved_at)}${i.resolution_reason ? `: ${i.resolution_reason}` : ""}`
                        : ". Chưa xử lý"}
                    </p>
                  </li>
                ))}
                {timeline.events.map((e) => (
                  <li key={e.id} className="flex justify-between gap-3 py-2">
                    <span>{EVENT_TEXT[e.event_type] ?? "Sự kiện khác"}</span>
                    <span className="font-mono-data shrink-0 text-slate-600">{formatWhen(e.server_time)}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}
