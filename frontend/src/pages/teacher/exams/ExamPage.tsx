import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { examApi, rosterApi } from "../../../api/client";
import { examStatusLabel } from "../../../lib/examStatus";
import { ExamHousekeeping } from "./ExamHousekeeping";
import { RunningView } from "./RunningView";
import { useRoom } from "./useRoom";
import { WaitingRoomView } from "./WaitingRoomView";

const BAR = "rounded-lg border p-3 text-sm";

/** One exam from waiting room to results; the screen follows the room's own state. */
export function ExamPage({ networkIp }: { networkIp?: string }) {
  const { examId = "" } = useParams();
  return <Exam key={examId} examId={examId} networkIp={networkIp} />;
}

function Exam({ examId, networkIp }: { examId: string; networkIp?: string }) {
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

  if (room.missing) {
    return (
      <div className="space-y-3">
        <p className="font-semibold">Không tìm thấy buổi thi này.</p>
        <Link to="/" className="font-semibold text-[#1E3A5F] underline">
          Về danh sách buổi thi
        </Link>
      </div>
    );
  }

  const className = exam ? classNames?.get(exam.classroom_id) : undefined;
  const heading = className ? `${exam?.title}, lớp ${className}` : exam?.title ?? "";
  const closed = exam && !["DRAFT", "READY", "WAITING", "RUNNING", "CANCELLED"].includes(exam.status);

  return (
    <div className="space-y-5">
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
        <WaitingRoomView exam={exam} snapshot={snapshot} heading={heading} networkIp={networkIp} run={run} />
      ) : exam.status === "RUNNING" ? (
        <RunningView
          exam={exam}
          snapshot={snapshot}
          heading={heading}
          networkIp={networkIp}
          stale={room.stale}
          run={run}
        />
      ) : closed ? (
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight break-words">{heading}</h1>
            <p className="mt-1 text-slate-600">{examStatusLabel(exam.status)}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <ExamHousekeeping exam={exam} snapshot={snapshot} run={run} />
            <Link
              to={`/results?examId=${encodeURIComponent(exam.exam_id)}`}
              className="rounded-lg bg-[#0F766E] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#0c5f59]"
            >
              Chấm điểm và công bố
            </Link>
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight break-words">{heading}</h1>
            <p className="mt-1 text-slate-600">{`${examStatusLabel(exam.status)}. ${exam.question_count} câu.`}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <ExamHousekeeping exam={exam} snapshot={snapshot} run={run} />
            {exam.status === "CANCELLED" ? null : (
              <button
                type="button"
                onClick={() => void run(() => examApi.openWaiting(examId))}
                className="rounded-lg bg-[#0F766E] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#0c5f59]"
              >
                Mở phòng chờ
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
