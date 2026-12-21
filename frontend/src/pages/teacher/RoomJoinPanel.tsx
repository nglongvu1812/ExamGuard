import { useEffect, useState } from "react";
import { roomApi, type JoinLinkResponse, type RoomMonitoringSnapshotDTO } from "../../api/client";

type RosterEntry = RoomMonitoringSnapshotDTO["roster"][number];

const FLAG_TEXT: Record<string, string> = {
  NAME_CONTESTED: "Có máy khác chọn tên này",
  SECOND_NAME: "Máy này đã chọn một tên khác",
  LATE_JOIN: "Vào khi đang thi",
  REBOUND: "Máy mới nhận lại tên này, chờ thầy/cô cho vào",
};

interface RoomJoinPanelProps {
  examId: string;
  roomCode: string;
  roster: RosterEntry[];
  onApprove: (attemptId: string) => Promise<void>;
  onDismiss: (attemptId: string) => Promise<void>;
}

/** The room's QR code and the joins the teacher should look at ("Cần xem"). */
export function RoomJoinPanel({ examId, roomCode, roster, onApprove, onDismiss }: RoomJoinPanelProps) {
  const [link, setLink] = useState<JoinLinkResponse | null>(null);

  useEffect(() => {
    let cancelled = false;
    roomApi
      .joinLink(examId)
      .then((res) => {
        if (!cancelled) setLink(res);
      })
      .catch(() => {
        if (!cancelled) setLink(null);
      });
    return () => {
      cancelled = true;
    };
  }, [examId]);

  const review = roster.filter((e) => e.attempt_id && e.join_flags.length > 0);

  return (
    <section className="grid gap-4 rounded-xl border border-slate-200 bg-white p-5 md:grid-cols-[auto_1fr]">
      <div className="flex flex-col items-center gap-2 text-center">
        {link ? (
          <div
            role="img"
            aria-label={`Mã QR vào phòng ${roomCode}`}
            className="h-44 w-44 [&>svg]:h-full [&>svg]:w-full"
            dangerouslySetInnerHTML={{ __html: link.qr_svg }}
          />
        ) : null}
        <p className="text-xs text-slate-600">Học sinh quét mã, chạm tên mình.</p>
        {link ? <p className="font-mono-data text-sm font-semibold text-slate-900">{link.short_url}</p> : null}
        <p className="text-xs text-slate-600">
          Mã phòng <span className="font-mono-data text-base font-bold text-[#1E3A5F]">{roomCode}</span>
        </p>
      </div>

      <section aria-label="Cần xem" className="space-y-2">
        <h2 className="text-sm font-bold text-slate-900">
          Cần xem {review.length > 0 ? `(${review.length})` : ""}
        </h2>
        {review.length === 0 ? (
          <p className="text-xs text-slate-500">Chưa có em nào cần xem.</p>
        ) : (
          <ul className="divide-y divide-slate-100 rounded-lg border border-amber-200 bg-amber-50">
            {review.map((e) => (
              <li key={e.student_id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
                <div>
                  <p className="text-sm font-semibold text-slate-900">
                    {e.full_name} <span className="font-mono-data text-xs text-slate-500">{e.roster_code}</span>
                  </p>
                  <ul className="text-xs text-amber-900">
                    {e.join_flags.map((flag) => (
                      <li key={flag}>{FLAG_TEXT[flag] ?? flag}</li>
                    ))}
                  </ul>
                </div>
                <div className="flex gap-1.5">
                  {/* A phone that took a removed name holds the student's answers: only "Cho vào" lets it in. */}
                  {e.attempt_state === "PENDING_APPROVAL" || e.join_flags.includes("REBOUND") ? (
                    <button
                      type="button"
                      aria-label={`Cho vào ${e.full_name}`}
                      onClick={() => void onApprove(e.attempt_id!)}
                      className="rounded bg-[#1E3A5F] px-2.5 py-1 text-xs font-semibold text-white"
                    >
                      Cho vào
                    </button>
                  ) : null}
                  {e.join_flags.includes("REBOUND") ? null : (
                    <button
                      type="button"
                      aria-label={`Đã xem ${e.full_name}`}
                      onClick={() => void onDismiss(e.attempt_id!)}
                      className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700"
                    >
                      Đã xem
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </section>
  );
}
