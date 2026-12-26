import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { examApi, rosterApi } from "../../../api/client";
import { ExamStatusBadge } from "../../../components/ExamStatusBadge";
import { isUnfinished } from "../../../lib/examStatus";
import { ExamHousekeeping } from "./ExamHousekeeping";
import { ResultsView } from "./ResultsView";
import { RunningView } from "./RunningView";
import { useRoom } from "./useRoom";
import { WaitingRoomView } from "./WaitingRoomView";

const BAR = "rounded-lg border p-3 text-sm";

interface ExamPageProps {
  networkIp?: string;
  /** The teacher turned this laptop's Wi-Fi on or off. */
  onWifiSwitched?: () => void;
  /** Told once the exam is over, so the menu can move to the results section. */
  onFinished?: (examId: string) => void;
}

/** One exam from waiting room to results; the screen follows the room's own state. */
export function ExamPage(props: ExamPageProps) {
  const { examId = "" } = useParams();
  return <Exam key={examId} examId={examId} {...props} />;
}

function Exam({ examId, networkIp, onWifiSwitched, onFinished }: ExamPageProps & { examId: string }) {
  const room = useRoom(examId);
  const { exam, snapshot, run } = room;
  const [classNames, setClassNames] = useState<Map<string, string> | null>(null);

  useEffect(() => {
    let live = true;
    rosterApi
      .listClasses(true)
      .then((classes) => {
        if (live) setClassNames(new Map(classes.map((c) => [c.id, c.name])));
      })
      .catch(() => undefined); // The exam works without the class name.
    return () => {
      live = false;
    };
  }, []);

  const finished = exam !== null && !isUnfinished(exam.status);
  useEffect(() => {
    if (finished) onFinished?.(examId);
  }, [finished, examId, onFinished]);

  if (room.missing) {
    return (
      <div className="space-y-3">
        <p className="font-semibold">Không tìm thấy buổi thi này.</p>
        <Link to="/" className="font-semibold text-[#1E3A5F] underline">
          Về Tổng quan
        </Link>
      </div>
    );
  }

  const className = exam ? classNames?.get(exam.classroom_id) : undefined;
  const heading = className ? `${exam?.title}, lớp ${className}` : exam?.title ?? "";
  const closed = finished && exam?.status !== "CANCELLED";

  return (
    <div className="space-y-6">
      {room.stale ? (
        <p role="alert" className={`${BAR} border-amber-300 bg-amber-50 text-amber-950`}>
          Chưa kết nối được với máy chủ, đang tự thử lại. Số liệu dưới đây là lần cập nhật gần nhất.
        </p>
      ) : null}
      {room.error ? (
        <p role="alert" className={`${BAR} border-red-200 bg-red-50 text-red-800`}>
          {room.error}
        </p>
      ) : null}
      {room.backupWarning ? (
        <p role="alert" className={`${BAR} border-amber-300 bg-amber-50 text-amber-950`}>
          {room.backupWarning}
        </p>
      ) : null}
      {room.notice ? (
        <p role="status" className={`${BAR} border-emerald-200 bg-emerald-50 text-emerald-800`}>
          {room.notice}
        </p>
      ) : null}

      {!exam || !snapshot ? (
        <p className="text-sm text-slate-600">Đang tải buổi thi…</p>
      ) : exam.status === "WAITING" ? (
        <WaitingRoomView
          exam={exam}
          snapshot={snapshot}
          heading={heading}
          networkIp={networkIp}
          onWifiSwitched={onWifiSwitched}
          run={run}
        />
      ) : exam.status === "RUNNING" ? (
        <RunningView
          exam={exam}
          snapshot={snapshot}
          heading={heading}
          networkIp={networkIp}
          onWifiSwitched={onWifiSwitched}
          room={room}
        />
      ) : closed ? (
        <ResultsView exam={exam} snapshot={snapshot} heading={heading} run={run} />
      ) : (
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight break-words">{heading}</h1>
            <p className="mt-1.5 flex flex-wrap items-center gap-2 text-sm text-slate-600">
              <ExamStatusBadge status={exam.status} />
              {`${exam.question_count} câu`}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <ExamHousekeeping exam={exam} snapshot={snapshot} run={run} />
            {exam.status === "CANCELLED" ? null : (
              <button
                type="button"
                onClick={() => void run(() => examApi.openWaiting(examId))}
                className="btn btn-teal"
              >
                Mở phòng chờ
              </button>
            )}
          </div>
        </div>
      )}

      {exam && isUnfinished(exam.status) ? (
        <Link
          to={`/exams/${encodeURIComponent(examId)}/paper`}
          className="inline-block text-sm font-semibold text-[#1E3A5F] underline"
        >
          Phiếu giấy của buổi này
        </Link>
      ) : null}
    </div>
  );
}
