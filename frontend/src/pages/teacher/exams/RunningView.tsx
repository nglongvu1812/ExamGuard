import { useEffect, useRef, useState } from "react";
import { examApi, monitoringApi, type ExamDetailDTO, type RoomMonitoringSnapshotDTO } from "../../../api/client";
import { useAskReason, useConfirm } from "../../../components/ConfirmDialog";
import { examStatusLabel } from "../../../lib/examStatus";
import { isClassTimeUp, RoomAlerts } from "../RoomAlerts";
import { MonitoringPolicyForm } from "../settings/MonitoringPolicyForm";
import { AttemptDrawer } from "./AttemptDrawer";
import { countRoom, needsAttention, studentState } from "./attention";
import { ExtendDialog } from "./ExtendDialog";
import { JoinPoster, useJoinLink } from "./JoinPoster";
import type { Room } from "./useRoom";
import { useStudentActions } from "./useStudentActions";

interface RunningViewProps {
  exam: ExamDetailDTO;
  snapshot: RoomMonitoringSnapshotDTO;
  /** Exam name and class. */
  heading: string;
  networkIp?: string;
  room: Room;
}

const BUTTON = "rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold hover:bg-slate-50";
const SMALL = "rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-semibold hover:bg-slate-50";

function clockText(seconds: number): string {
  const two = (n: number) => String(n).padStart(2, "0");
  return `${two(Math.floor(seconds / 60))}:${two(seconds % 60)}`;
}

/** The server's clock, carried forward second by second until its next word. */
function useClock(snapshot: RoomMonitoringSnapshotDTO, running: boolean): number {
  const [left, setLeft] = useState(snapshot.remaining_s);
  useEffect(() => {
    const heardAt = Date.now();
    setLeft(snapshot.remaining_s);
    if (!running) return;
    const timer = window.setInterval(() => {
      setLeft(Math.max(0, snapshot.remaining_s - Math.floor((Date.now() - heardAt) / 1000)));
    }, 250);
    return () => window.clearInterval(timer);
  }, [snapshot, running]);
  return left;
}

export function RunningView({ exam, snapshot, heading, networkIp, room }: RunningViewProps) {
  const { run } = room;
  const confirm = useConfirm();
  const askReason = useAskReason();
  const actions = useStudentActions(exam.exam_id, run);
  const link = useJoinLink(exam.exam_id, networkIp);
  const [open, setOpen] = useState<"poster" | "extend" | null>(null);
  const [studentId, setStudentId] = useState<string | null>(null);
  const openerRef = useRef<HTMLElement | null>(null);

  const { roster, question_count: questionCount } = snapshot;
  const left = useClock(snapshot, !snapshot.is_paused && !room.stale); // stops while the server is away
  const counts = countRoom(roster);
  const attention = needsAttention(roster, questionCount);
  const selected = roster.find((s) => s.student_id === studentId && s.attempt_id !== null);
  const timeUp = isClassTimeUp(snapshot);

  const show = (opener: HTMLElement, what: () => void) => {
    openerRef.current = opener;
    what();
  };
  const showStudent = (opener: HTMLElement, id: string) => {
    room.clearMessages();
    show(opener, () => setStudentId(id));
  };
  const closeOverlay = () => {
    setOpen(null);
    setStudentId(null);
    openerRef.current?.focus();
  };

  const pause = async () => {
    const reason = await askReason({
      title: "Tạm dừng",
      message: "Đồng hồ của cả lớp dừng lại, học sinh không chọn đáp án được cho tới khi thầy/cô bấm tiếp tục.",
      confirmLabel: "Tạm dừng",
      initial: "Xử lý sự cố trong phòng",
    });
    if (reason !== null) await run(() => examApi.pauseExam(exam.exam_id, reason), "Đã tạm dừng cả lớp.");
  };

  const resume = (compensate: boolean) =>
    run(
      () => examApi.resumeExam(exam.exam_id, compensate),
      compensate ? "Đã tiếp tục và bù thời gian dừng." : "Đã tiếp tục, không bù thời gian bị gián đoạn."
    );

  const close = async () => {
    const unfinished = counts.working + counts.offline;
    const ok = await confirm({
      title: "Đóng phòng thu bài",
      message: [
        unfinished > 0
          ? `Còn ${unfinished} em chưa nộp. Máy chủ thu những câu các em đã lưu.`
          : "Các em trong phòng đã nộp hết.",
        counts.offline > 0
          ? `${counts.offline} em đang mất mạng: đáp án gửi tới sau được để riêng cho thầy/cô xem.`
          : "",
        "Không mở lại được phòng sau khi đóng.",
      ]
        .filter(Boolean)
        .join("\n"),
      confirmLabel: "Đóng phòng",
      danger: true,
    });
    if (ok) await run(() => examApi.closeExam(exam.exam_id, "Giáo viên thu bài"), "Đã đóng phòng và thu bài.");
  };

  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-2xl font-bold tracking-tight break-words">{heading}</h1>
          <p className="mt-1 text-slate-600">{examStatusLabel("RUNNING", snapshot.is_paused)}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {link ? (
            <button type="button" onClick={(e) => show(e.currentTarget, () => setOpen("poster"))} className={BUTTON}>
              Mã vào phòng
            </button>
          ) : null}
          {snapshot.interruption ? null : snapshot.is_paused ? (
            <button
              type="button"
              onClick={() => void resume(true)}
              className="rounded-lg bg-[#0F766E] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#0c5f59]"
            >
              Tiếp tục thi
            </button>
          ) : (
            <button type="button" onClick={() => void pause()} className={BUTTON}>
              Tạm dừng
            </button>
          )}
          {timeUp ? null : (
            <button
              type="button"
              onClick={() => void close()}
              className="rounded-lg border border-red-200 bg-white px-4 py-2.5 text-sm font-semibold text-red-700 hover:bg-red-50"
            >
              Đóng phòng thu bài
            </button>
          )}
        </div>
      </div>

      <RoomAlerts snapshot={snapshot} onResume={(c) => void resume(c)} onClose={() => void close()} />

      <section className="flex flex-wrap items-center gap-x-10 gap-y-4 rounded-xl border border-slate-200 bg-white p-5">
        <p>
          <span data-testid="clock" className="font-mono-data block text-[56px] leading-none font-semibold">
            {clockText(left)}
          </span>
          <span className="text-sm text-slate-600">còn lại</span>
        </p>
        <ul aria-label="Tình hình cả lớp" className="flex flex-1 flex-wrap gap-x-8 gap-y-3">
          {(
            [
              [counts.working, "đang làm"],
              [counts.submitted, "đã nộp"],
              [counts.offline, "mất mạng"],
              [counts.absent, "chưa vào"],
            ] as const
          ).map(([n, label]) => (
            <li key={label}>
              <span
                className={`font-mono-data block text-[26px] leading-tight font-semibold ${
                  label === "mất mạng" && n > 0 ? "text-[#B45309]" : ""
                }`}
              >
                {n}
              </span>
              <span className="text-sm text-slate-600">{label}</span>
            </li>
          ))}
        </ul>
        <button type="button" onClick={(e) => show(e.currentTarget, () => setOpen("extend"))} className={BUTTON}>
          Cộng giờ cả lớp
        </button>
      </section>

      {attention.length > 0 ? (
        <section aria-label="Cần chú ý" className="rounded-xl border border-[#FDE68A] bg-[#FFFBEB] p-5">
          <h2 className="font-semibold text-[#92400E]">{`Cần chú ý: ${attention.length} em`}</h2>
          {counts.offline > 0 ? (
            <p className="mt-1 text-sm text-slate-700">
              Em mất mạng vẫn làm tiếp được trên máy. Đáp án tự gửi khi có mạng lại.
            </p>
          ) : null}
          <ul className="mt-2 divide-y divide-[#FDE68A]">
            {attention.map(({ student: s, lines, canApprove, canDismiss }) => (
              <li key={s.student_id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                <div className="min-w-0 flex-1 basis-60">
                  <p className="font-medium break-words">{s.full_name}</p>
                  {lines.map((line) => (
                    <p key={line} className="text-sm break-words text-slate-700">
                      {line}
                    </p>
                  ))}
                </div>
                <div className="flex gap-2">
                  {canApprove ? (
                    <button type="button" aria-label={`Cho vào ${s.full_name}`} onClick={() => void actions.approve(s)} className={SMALL}>
                      Cho vào
                    </button>
                  ) : null}
                  {canDismiss ? (
                    <button type="button" aria-label={`Đã xem ${s.full_name}`} onClick={() => void actions.dismiss(s)} className={SMALL}>
                      Đã xem
                    </button>
                  ) : null}
                  <button
                    type="button"
                    aria-label={`Xem ${s.full_name}`}
                    onClick={(e) => showStudent(e.currentTarget, s.student_id)}
                    className={SMALL}
                  >
                    Xem
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <section className="rounded-xl border border-slate-200 bg-white p-5">
        <h2 className="font-semibold">Cả lớp</h2>
        <table className="mt-2 w-full text-left text-sm">
          <thead>
            <tr className="text-slate-600">
              <th className="py-2 pr-3 font-semibold">Họ tên</th>
              <th className="py-2 pr-3 font-semibold">Tình trạng</th>
              <th className="py-2 pr-3 font-semibold">Đã lưu</th>
              <th className="py-2">
                <span className="sr-only">Thao tác</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {roster.map((s) => (
              <tr key={s.student_id} className="border-t border-slate-200">
                <td className="py-2.5 pr-3">
                  <span className="font-medium break-words">{s.full_name}</span>{" "}
                  <span className="font-mono-data text-xs text-slate-500">{s.roster_code}</span>
                  {s.extra_time_s > 0 ? (
                    <span className="block text-[#0F766E]">{`Cộng riêng ${Math.round(s.extra_time_s / 60)} phút`}</span>
                  ) : null}
                </td>
                <td className="py-2.5 pr-3">
                  {studentState(s)}
                  {s.hidden_event_count > 0 ? (
                    <span className="block text-slate-600">{`Rời màn hình ${s.hidden_event_count} lần`}</span>
                  ) : null}
                </td>
                <td className="py-2.5 pr-3 whitespace-nowrap">
                  {s.attempt_id ? (
                    <>
                      <span className="mr-2 hidden h-1.5 w-24 overflow-hidden rounded bg-slate-200 align-middle sm:inline-block" aria-hidden="true">
                        <span
                          className="block h-full bg-[#0F766E]"
                          style={{ width: `${questionCount > 0 ? (100 * s.answered_count) / questionCount : 0}%` }}
                        />
                      </span>
                      <span className="font-mono-data">{`${s.answered_count}/${questionCount}`}</span>
                    </>
                  ) : null}
                </td>
                <td className="py-2.5 text-right">
                  {s.attempt_id ? (
                    <button
                      type="button"
                      aria-label={`Xem ${s.full_name}`}
                      onClick={(e) => showStudent(e.currentTarget, s.student_id)}
                      className="px-1 font-semibold text-[#1E3A5F] underline"
                    >
                      Xem
                    </button>
                  ) : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <details className="max-w-xl rounded-xl border border-slate-200 bg-white p-5">
        <summary className="cursor-pointer text-sm font-semibold">Ngưỡng mất kết nối của buổi này</summary>
        <div className="mt-3">
          <MonitoringPolicyForm
            initial={snapshot.policy}
            save={(policy) => monitoringApi.updatePolicy(exam.exam_id, policy)}
          />
        </div>
      </details>

      {open === "poster" && link ? (
        <JoinPoster link={link} joined={roster.length - counts.absent} total={roster.length} onClose={closeOverlay} />
      ) : null}
      {open === "extend" ? (
        <ExtendDialog
          examId={exam.exam_id}
          onClose={closeOverlay}
          onDone={(message) => {
            closeOverlay();
            void run(async () => undefined, message);
          }}
        />
      ) : null}
      {selected ? (
        <AttemptDrawer
          key={selected.attempt_id}
          examId={exam.exam_id}
          student={selected}
          questionCount={questionCount}
          actions={actions}
          room={room}
          onClose={closeOverlay}
        />
      ) : null}
    </>
  );
}
