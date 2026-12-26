import { useRef, useState } from "react";
import { AlertTriangle, CheckCheck, Maximize2, Play, UserCheck, UserX, Wifi, X } from "lucide-react";
import {
  examApi,
  roomApi,
  type ExamDetailDTO,
  type MonitoringRosterEntryDTO,
  type RoomMonitoringSnapshotDTO,
} from "../../../api/client";
import { useConfirm } from "../../../components/ConfirmDialog";
import { ExamStatusBadge } from "../../../components/ExamStatusBadge";
import { QrImage } from "../../../components/QrImage";
import { ClassroomWifi, useClassroomWifi } from "../ClassroomWifi";
import { JOIN_FLAG_TEXT } from "./joinFlags";
import { JoinPoster, OtherNetworkNote, useJoinLink } from "./JoinPoster";
import type { Room } from "./useRoom";
import { useStudentActions } from "./useStudentActions";

interface WaitingRoomViewProps {
  exam: ExamDetailDTO;
  snapshot: RoomMonitoringSnapshotDTO;
  /** Exam name and class. */
  heading: string;
  networkIp?: string;
  onWifiSwitched?: () => void;
  run: Room["run"];
}

const CARD = "card p-5";
const SMALL = "btn btn-plain btn-sm";

export function WaitingRoomView({ exam, snapshot, heading, networkIp, onWifiSwitched, run }: WaitingRoomViewProps) {
  const confirm = useConfirm();
  const actions = useStudentActions(exam.exam_id, run);
  const wifi = useClassroomWifi(onWifiSwitched);
  const link = useJoinLink(exam.exam_id, networkIp, wifi.status?.on);
  const [poster, setPoster] = useState(false);
  const enlargeRef = useRef<HTMLButtonElement>(null);

  const roster = snapshot.roster;
  const chosen = roster.filter((s) => s.attempt_id !== null);
  const waiting = chosen.filter((s) => s.attempt_state === "PENDING_APPROVAL");
  const missing = roster.filter((s) => s.attempt_id === null);
  const review = chosen.filter((s) => s.join_flags.length > 0);
  const joined = chosen.length - waiting.length;

  const start = async () => {
    const facts = [
      missing.length > 0 ? `Còn ${missing.length} em chưa vào. Bắt đầu luôn?` : "",
      waiting.length > 0 ? `Có ${waiting.length} em đang chờ thầy/cô cho vào.` : "",
      missing.length + waiting.length > 0
        ? "Em vào sau vẫn làm được, nhưng hết giờ cùng lúc với cả lớp."
        : "Cả lớp đã vào.",
      "Đồng hồ chạy ngay và không quay lại phòng chờ được.",
    ];
    const ok = await confirm({
      title: "Bắt đầu làm bài",
      message: facts.filter(Boolean).join("\n"),
      confirmLabel: "Bắt đầu",
    });
    if (ok) await run(() => examApi.startExam(exam.exam_id), "Đã bắt đầu. Đồng hồ đang chạy.");
  };

  const cancel = async () => {
    const ok = await confirm({
      title: "Hủy phòng chờ",
      message: "Học sinh đang chờ sẽ ra khỏi phòng. Buổi thi đã hủy không mở lại được; muốn thi thì tạo buổi mới.",
      confirmLabel: "Hủy phòng chờ",
      danger: true,
    });
    if (ok) await run(() => examApi.cancelExam(exam.exam_id, "Giáo viên hủy ở phòng chờ"), "Đã hủy buổi thi.");
  };

  const approveAll = () =>
    run(
      () => roomApi.approveAll(exam.exam_id),
      (res) =>
        `Đã cho ${res.approved_count} em vào.` +
        (res.skipped_count > 0 ? ` ${res.skipped_count} em trong mục Cần xem cần duyệt riêng.` : "")
    );

  const nameRow = (s: MonitoringRosterEntryDTO, note: string[]) => (
    <li key={s.student_id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
      <div className="min-w-0">
        <p className="font-medium break-words">
          {s.full_name} <span className="font-mono-data text-xs text-slate-600">{s.roster_code}</span>
        </p>
        {note.map((line) => (
          <p key={line} className="text-sm text-slate-600">
            {line}
          </p>
        ))}
      </div>
      <div className="flex gap-2">
        <button type="button" aria-label={`Gỡ tên ${s.full_name}`} onClick={() => void actions.release(s)} className={SMALL}>
          Gỡ tên
        </button>
        {/* A phone that took a removed name holds the student's answers: only "Cho vào" lets it in. */}
        {s.attempt_state === "PENDING_APPROVAL" || s.join_flags.includes("REBOUND") ? (
          <button type="button" aria-label={`Cho vào ${s.full_name}`} onClick={() => void actions.approve(s)} className="btn btn-teal btn-sm">
            Cho vào
          </button>
        ) : s.join_flags.length > 0 ? (
          <button type="button" aria-label={`Đã xem ${s.full_name}`} onClick={() => void actions.dismiss(s)} className={SMALL}>
            Đã xem
          </button>
        ) : null}
      </div>
    </li>
  );

  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-2xl font-bold tracking-tight break-words">{heading}</h1>
          <p className="mt-1.5 flex flex-wrap items-center gap-2 text-sm text-slate-600">
            <ExamStatusBadge status="WAITING" />
            {`${exam.question_count} câu, ${Math.round(exam.duration_s / 60)} phút`}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => void cancel()}
            className="btn btn-plain"
          >
            <X aria-hidden="true" />
            Hủy phòng chờ
          </button>
          <button
            type="button"
            onClick={() => void start()}
            className="btn btn-teal"
          >
            <Play aria-hidden="true" />
            Bắt đầu làm bài
          </button>
        </div>
      </div>

      <div className="grid items-start gap-6 md:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] min-[73.75rem]:grid-cols-[400px_minmax(0,1fr)]">
        <section aria-label="Mã vào phòng" className="card overflow-hidden text-center">
          <div className="p-5">
            <h2 className="font-semibold">Quét mã rồi chạm tên mình</h2>
            {link ? (
              <QrImage
                svg={link.qr_svg}
                label={`Mã QR vào phòng ${link.room_code}`}
                className="mt-4 aspect-square w-full max-w-72 rounded-xl border border-slate-200 p-2"
              />
            ) : (
              <p className="py-10 text-sm text-slate-600">Đang tạo mã QR…</p>
            )}
            {link ? <OtherNetworkNote link={link} /> : null}
          </div>
          <div className="bg-navy px-5 py-4 text-sm text-blue-100">
            {link ? (
              <p>
                Không quét được: mở{" "}
                <span className="font-mono-data block font-semibold break-all text-white">{link.short_url}</span>
              </p>
            ) : null}
            <p className="mt-2">{link ? "rồi gõ mã phòng" : "Mã phòng"}</p>
            <p className="font-mono-data text-4xl font-semibold tracking-[.15em] text-white">{exam.room_code}</p>
          </div>
          {link ? (
            <div className="p-4">
              <button ref={enlargeRef} type="button" onClick={() => setPoster(true)} className="btn btn-plain">
                <Maximize2 aria-hidden="true" />
                Phóng to cho cả lớp xem
              </button>
            </div>
          ) : null}
        </section>

        <div className="space-y-6">
          {wifi.status ? (
            <section aria-labelledby="own-wifi" className={`${CARD} space-y-3`}>
              <h2 id="own-wifi" className="section-title">
                <Wifi aria-hidden="true" />
                Wi-Fi của máy này
              </h2>
              <ClassroomWifi wifi={wifi} classSize={roster.length} joined={chosen.length} />
            </section>
          ) : null}
          <section className={CARD}>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="section-title">
                  <UserCheck aria-hidden="true" />
                  Đã vào phòng
                </h2>
                <p data-testid="joined" className="mt-3 text-slate-600">
                  <span className="font-mono-data text-4xl leading-none font-semibold text-teal">{joined}</span>
                  {` trên ${roster.length} em`}
                  {waiting.length > 0 ? `, ${waiting.length} em đang chờ` : ""}
                </p>
              </div>
              <button
                type="button"
                disabled={waiting.length === 0}
                onClick={() => void approveAll()}
                className="btn btn-line"
              >
                <CheckCheck aria-hidden="true" />
                Cho cả lớp vào
              </button>
            </div>
            <div className="mt-4 h-2.5 overflow-hidden rounded-full bg-slate-200" aria-hidden="true">
              <div
                className="h-full rounded-full bg-teal"
                style={{ width: `${roster.length > 0 ? (100 * joined) / roster.length : 0}%` }}
              />
            </div>
          </section>

          {review.length > 0 ? (
            <section aria-label="Cần xem" className="rounded-xl border border-amber-300 bg-amber-50 p-5">
              <h2 className="flex items-center gap-2 font-semibold text-amber-900">
                <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
                {`Cần xem: ${review.length} em`}
              </h2>
              <ul className="mt-2 divide-y divide-amber-200">
                {review.map((s) =>
                  nameRow(
                    s,
                    s.join_flags.map((flag) => JOIN_FLAG_TEXT[flag] ?? "Cần thầy/cô xem")
                  )
                )}
              </ul>
            </section>
          ) : null}

          {missing.length > 0 ? (
            <section aria-label="Chưa vào" className={CARD}>
              <h2 className="section-title">
                <UserX aria-hidden="true" />
                {`Chưa vào: ${missing.length} em`}
              </h2>
              <ul className="mt-3 grid grid-cols-2 gap-x-6 text-sm text-slate-700">
                {missing.map((s) => (
                  <li key={s.student_id} className="border-b border-slate-100 py-2 break-words">
                    {s.full_name}
                  </li>
                ))}
              </ul>
            </section>
          ) : null}

          {chosen.length > review.length ? (
            <details className={CARD} open={waiting.some((s) => s.join_flags.length === 0) || undefined}>
              <summary className="cursor-pointer font-semibold">{`Đã chọn tên: ${chosen.length} em`}</summary>
              <ul className="mt-2 divide-y divide-slate-200">
                {chosen
                  .filter((s) => s.join_flags.length === 0)
                  .map((s) => nameRow(s, [s.attempt_state === "PENDING_APPROVAL" ? "Đang chờ cho vào" : "Đã vào"]))}
              </ul>
            </details>
          ) : null}
        </div>
      </div>

      {poster && link ? (
        <JoinPoster
          link={link}
          joined={joined}
          total={roster.length}
          wifi={wifi.status}
          onClose={() => {
            setPoster(false);
            enlargeRef.current?.focus();
          }}
        />
      ) : null}
    </>
  );
}
