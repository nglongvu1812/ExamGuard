import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Eye,
  Hourglass,
  Lock,
  PauseCircle,
  PencilLine,
  Play,
  QrCode,
  Send,
  Square,
  TimerReset,
  Users,
  UserX,
  Wifi,
  WifiOff,
  type LucideIcon,
} from "lucide-react";
import {
  examApi,
  monitoringApi,
  type ExamDetailDTO,
  type MonitoringRosterEntryDTO,
  type RoomMonitoringSnapshotDTO,
} from "../../../api/client";
import { useAskReason, useConfirm } from "../../../components/ConfirmDialog";
import { ExamStatusBadge } from "../../../components/ExamStatusBadge";
import { StatusBadge, type BadgeTone } from "../../../components/StatusBadge";
import { useClassroomWifi, WifiLostAlert } from "../ClassroomWifi";
import { isClassTimeUp, RoomAlerts } from "../RoomAlerts";
import { MonitoringPolicyForm } from "../settings/MonitoringPolicyForm";
import { AttemptDrawer } from "./AttemptDrawer";
import { countRoom, duration, isOffline, needsAttention, studentState } from "./attention";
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
  onWifiSwitched?: () => void;
  room: Room;
}

const BUTTON = "btn btn-plain";
const SMALL = "btn btn-plain btn-sm";

const WORK_LOOKS: Record<string, [BadgeTone, LucideIcon]> = {
  ACTIVE: ["success", PencilLine],
  SUBMITTED: ["primary", Send],
  ENDED_WITH_REVIEW: ["primary", CheckCircle2],
  LOCKED_PENDING_REVIEW: ["warning", Lock],
  PENDING_APPROVAL: ["warning", Hourglass],
  READY: ["info", Eye],
};

/** How far the student's paper is. The connection has its own column. */
function WorkBadge({ student }: { student: MonitoringRosterEntryDTO }) {
  const [tone, Icon] = WORK_LOOKS[student.attempt_state] ?? ["neutral", UserX];
  return (
    <StatusBadge
      tone={tone}
      label={studentState({ ...student, presence_state: "ACTIVE" })}
      icon={<Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />}
    />
  );
}

/** Quiet while all is well: only a lost connection gets a coloured badge. */
function Connection({ student: s }: { student: MonitoringRosterEntryDTO }) {
  if (isOffline(s)) {
    return (
      <StatusBadge
        tone="warning"
        label={s.heartbeat_age_s === null ? "Mất mạng" : `Mất ${duration(s.heartbeat_age_s)}`}
        icon={<WifiOff className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />}
      />
    );
  }
  if (s.attempt_state !== "ACTIVE" && s.attempt_state !== "LOCKED_PENDING_REVIEW") return null;
  const weak = s.presence_state === "SUSPECTED";
  return (
    <span className={`flex items-center gap-1.5 text-xs ${weak ? "font-medium text-amber-800" : "text-slate-600"}`}>
      <Wifi className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      {weak ? "Tín hiệu yếu" : "Ổn định"}
    </span>
  );
}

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

const QUIET = "border-slate-200 bg-slate-100 text-slate-700";

function Count({ icon: Icon, label, n, look }: { icon: LucideIcon; label: string; n: number; look: string }) {
  return (
    <li className={`flex flex-col justify-between rounded-lg border px-4 py-3 ${look}`}>
      <span className="flex items-center gap-1.5 text-sm font-medium">
        <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
        {label}
      </span>
      <span className="font-mono-data mt-2 text-5xl leading-none font-semibold">{n}</span>
    </li>
  );
}

export function RunningView({ exam, snapshot, heading, networkIp, onWifiSwitched, room }: RunningViewProps) {
  const { run } = room;
  const confirm = useConfirm();
  const askReason = useAskReason();
  const actions = useStudentActions(exam.exam_id, run);
  const wifi = useClassroomWifi(onWifiSwitched);
  const link = useJoinLink(exam.exam_id, networkIp, wifi.status?.on);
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
          <p className="mt-1.5 flex flex-wrap items-center gap-2 text-sm text-slate-600">
            <ExamStatusBadge status="RUNNING" isPaused={snapshot.is_paused} />
            <span>
              {`${questionCount} câu, mã phòng `}
              <span className="font-mono-data font-semibold text-slate-900">{exam.room_code}</span>
            </span>
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {link ? (
            <button type="button" onClick={(e) => show(e.currentTarget, () => setOpen("poster"))} className={BUTTON}>
              <QrCode aria-hidden="true" />
              Mã vào phòng
            </button>
          ) : null}
          {snapshot.interruption ? null : snapshot.is_paused ? (
            <button
              type="button"
              onClick={() => void resume(true)}
              className="btn btn-teal"
            >
              <Play aria-hidden="true" />
              Tiếp tục thi
            </button>
          ) : (
            <button type="button" onClick={() => void pause()} className="btn btn-amber">
              <PauseCircle aria-hidden="true" />
              Tạm dừng
            </button>
          )}
          {timeUp ? null : (
            <button
              type="button"
              onClick={() => void close()}
              className="btn btn-red"
            >
              <Square aria-hidden="true" />
              Đóng phòng thu bài
            </button>
          )}
        </div>
      </div>

      <WifiLostAlert wifi={wifi} />
      <RoomAlerts snapshot={snapshot} onResume={(c) => void resume(c)} onClose={() => void close()} />

      <section className="card grid gap-4 p-4 md:grid-cols-[260px_minmax(0,1fr)]">
        <div className="flex flex-col justify-between rounded-lg bg-navy p-4 text-white">
          <p className="flex items-center gap-1.5 text-sm text-blue-100">
            <Clock className="h-4 w-4" aria-hidden="true" />
            Còn lại
          </p>
          <p data-testid="clock" className="font-mono-data mt-2 text-5xl leading-none font-semibold">
            {clockText(left)}
          </p>
          <button
            type="button"
            onClick={(e) => show(e.currentTarget, () => setOpen("extend"))}
            className="btn mt-4 w-full bg-white text-navy hover:bg-blue-50"
          >
            <TimerReset aria-hidden="true" />
            Cộng giờ cả lớp
          </button>
        </div>
        <ul aria-label="Tình hình cả lớp" className="grid grid-cols-2 gap-3 min-[73.75rem]:grid-cols-4">
          <Count icon={PencilLine} label="Đang làm" n={counts.working} look="border-emerald-200 bg-emerald-50 text-emerald-800" />
          <Count icon={Send} label="Đã nộp" n={counts.submitted} look="border-blue-200 bg-blue-50 text-blue-800" />
          <Count
            icon={WifiOff}
            label="Mất mạng"
            n={counts.offline}
            look={counts.offline > 0 ? "border-amber-300 bg-amber-50 text-amber-800" : QUIET}
          />
          <Count icon={UserX} label="Chưa vào" n={counts.absent} look={QUIET} />
        </ul>
      </section>

      {attention.length > 0 ? (
        <section aria-label="Cần chú ý" className="rounded-xl border border-amber-300 bg-amber-50 p-5">
          <h2 className="flex items-center gap-2 font-semibold text-amber-900">
            <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
            {`Cần chú ý: ${attention.length} em`}
          </h2>
          {counts.offline > 0 ? (
            <p className="mt-1 text-sm text-amber-900">
              Em mất mạng vẫn làm tiếp được trên máy. Đáp án tự gửi khi có mạng lại.
            </p>
          ) : null}
          <ul className="mt-2 divide-y divide-amber-200">
            {attention.map(({ student: s, lines, canApprove, canDismiss }) => (
              <li key={s.student_id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                <div className="min-w-0 flex-1 basis-60">
                  <p className="text-sm font-semibold break-words">
                    {s.full_name} <span className="font-mono-data text-xs text-amber-900">{s.roster_code}</span>
                  </p>
                  {lines.map((line) => (
                    <p key={line} className="text-sm break-words text-amber-900">
                      {line}
                    </p>
                  ))}
                </div>
                <div className="flex gap-2">
                  {canApprove ? (
                    <button type="button" aria-label={`Cho vào ${s.full_name}`} onClick={() => void actions.approve(s)} className="btn btn-teal btn-sm">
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
                    <Eye aria-hidden="true" />
                    Xem
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <section className="card overflow-hidden">
        <div className="flex items-center justify-between gap-3 p-5">
          <h2 className="section-title">
            <Users aria-hidden="true" />
            Cả lớp
          </h2>
          <span className="text-sm text-slate-600">{`${roster.length} học sinh`}</span>
        </div>
        <div className="overflow-x-auto">
          <table className="data-table">
            <thead>
              <tr>
                <th>Mã HS</th>
                <th>Họ tên</th>
                <th>Bài làm</th>
                <th>Kết nối</th>
                <th>Đã lưu</th>
                <th>
                  <span className="sr-only">Thao tác</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {roster.map((s) => (
                <tr key={s.student_id}>
                  <td className="font-mono-data text-xs font-semibold whitespace-nowrap">{s.roster_code}</td>
                  <td>
                    <span className="font-medium break-words">{s.full_name}</span>
                    {s.extra_time_s > 0 ? (
                      <span className="block text-xs text-teal">{`Cộng riêng ${Math.round(s.extra_time_s / 60)} phút`}</span>
                    ) : null}
                  </td>
                  <td className="whitespace-nowrap">
                    <WorkBadge student={s} />
                  </td>
                  <td className="whitespace-nowrap">
                    <Connection student={s} />
                    {s.hidden_event_count > 0 ? (
                      <span className="block text-xs text-slate-600">{`Rời màn hình ${s.hidden_event_count} lần`}</span>
                    ) : null}
                  </td>
                  <td className="whitespace-nowrap">
                    {s.attempt_id ? (
                      <>
                        <span
                          className="mr-2.5 inline-block h-2 w-24 overflow-hidden rounded-full bg-slate-200 align-middle"
                          aria-hidden="true"
                        >
                          <span
                            className="block h-full rounded-full bg-teal"
                            style={{ width: `${questionCount > 0 ? (100 * s.answered_count) / questionCount : 0}%` }}
                          />
                        </span>
                        <span className="font-mono-data text-xs">{`${s.answered_count}/${questionCount}`}</span>
                      </>
                    ) : null}
                  </td>
                  <td className="text-right">
                    {s.attempt_id ? (
                      <button
                        type="button"
                        aria-label={`Xem ${s.full_name}`}
                        onClick={(e) => showStudent(e.currentTarget, s.student_id)}
                        className="row-action"
                      >
                        Xem
                      </button>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <details className="card max-w-xl p-5">
        <summary className="cursor-pointer text-sm font-semibold">Ngưỡng mất kết nối của buổi này</summary>
        <div className="mt-3">
          <MonitoringPolicyForm
            initial={snapshot.policy}
            save={(policy) => monitoringApi.updatePolicy(exam.exam_id, policy)}
          />
        </div>
      </details>

      {open === "poster" && link ? (
        <JoinPoster
          link={link}
          joined={roster.length - counts.absent}
          total={roster.length}
          wifi={wifi.status}
          onClose={closeOverlay}
        />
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
