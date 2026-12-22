import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { CheckCircle2, Clock, ShieldCheck, Wifi, WifiOff } from "lucide-react";
import {
  ApiError,
  roomApi,
  studentExamApi,
  type AttemptStatusResponse,
  type HealthResponse,
  type JoinRoomResponse,
} from "../../api/client";
import { createAnswerQueue, type AnswerQueue } from "../../lib/answerQueue";
import { formatWhen } from "../../lib/examStatus";
import { readItem, readSessionItem, writeItem, writeSessionItem } from "../../lib/safeStorage";
import { StatusBadge } from "../../components/StatusBadge";
import { forgetLastJoin, JoinByName } from "./JoinByName";
import { StudentExamPage } from "./StudentExamPage";
import { StudentResultPage } from "./StudentResultPage";
import { UnsentNotice } from "./UnsentNotice";

const TOKEN_KEY = "eg_student_token";
const RETRY_MS = 4000;

interface StudentJoinShellProps {
  health: HealthResponse | null;
  healthError: string | null;
}

let browserKeyWithoutStorage: string | null = null;

function getOrCreateBrowserKey(): string {
  const storageKey = "eg_browser_key";
  const existing = readItem(storageKey) ?? browserKeyWithoutStorage;
  if (existing && existing.length >= 8) return existing;
  const generated =
    typeof crypto !== "undefined" && "randomUUID" in crypto
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(36).slice(2, 12)}`;
  if (!writeItem(storageKey, generated)) browserKeyWithoutStorage = generated;
  return generated;
}

function roomFromAddress(): string | null {
  const room = new URLSearchParams(window.location.search).get("room");
  return room ? room.trim().toUpperCase() : null;
}

export function StudentJoinShell({ health, healthError }: StudentJoinShellProps) {
  const [error, setError] = useState<string | null>(null);
  const [initialRoom, setInitialRoom] = useState<string | null>(roomFromAddress);

  const [studentToken, setStudentToken] = useState<string | null>(() => readSessionItem(TOKEN_KEY));
  const [attempt, setAttempt] = useState<AttemptStatusResponse | null>(null);

  // The queue lives here, not in the exam page, so it keeps sending after the room closes.
  const tokenRef = useRef(studentToken);
  useEffect(() => {
    tokenRef.current = studentToken;
  }, [studentToken]);
  const attemptId = attempt?.attempt_id;
  const queue = useMemo<AnswerQueue | null>(
    () =>
      attemptId
        ? createAnswerQueue({
            attemptId,
            send: (item) => studentExamApi.saveAnswer(tokenRef.current ?? "", attemptId, item),
          })
        : null,
    [attemptId]
  );

  useEffect(() => {
    if (!queue) return;
    const flush = () => void queue.flush();
    flush();
    const timer = setInterval(flush, RETRY_MS);
    window.addEventListener("online", flush);
    return () => {
      clearInterval(timer);
      window.removeEventListener("online", flush);
    };
  }, [queue]);

  useEffect(() => {
    if (!studentToken) return;
    let cancelled = false;
    const poll = async () => {
      try {
        const res = await roomApi.getMyAttempt(studentToken);
        if (!cancelled) {
          setAttempt(res);
          setError(null);
        }
      } catch (err) {
        // Only the server can end a session. A dropped connection must not send the student back to
        // the name list and make it pick its name again.
        const ended = err instanceof ApiError && [401, 403, 404].includes(err.status);
        if (!cancelled && ended) {
          setError(err.message);
          writeSessionItem(TOKEN_KEY, null);
          setStudentToken(null);
          setAttempt(null);
        }
      }
    };
    void poll();
    const timer = setInterval(() => void poll(), 3000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [studentToken]);

  const handleJoined = (res: JoinRoomResponse) => {
    setError(null);
    writeSessionItem(TOKEN_KEY, res.attempt_token);
    setStudentToken(res.attempt_token);
    setAttempt(res.attempt);
  };

  const handleRelease = async () => {
    if (!studentToken || !attempt) return;
    try {
      await roomApi.releaseName(studentToken, attempt.attempt_id);
    } catch (err) {
      // Already let in by the teacher: say so and stay on this screen.
      setError(err instanceof Error ? err.message : "Không trả lại được tên.");
      return;
    }
    forgetLastJoin();
    setInitialRoom(attempt.room_code);
    writeSessionItem(TOKEN_KEY, null);
    setStudentToken(null);
    setAttempt(null);
  };

  const refreshNow = useCallback(async () => {
    if (!studentToken) return;
    try {
      const res = await roomApi.getMyAttempt(studentToken);
      setAttempt(res);
      setError(null);
    } catch {
      // keep existing UI state gracefully
    }
  }, [studentToken]);

  const handleLeave = () => {
    writeSessionItem(TOKEN_KEY, null);
    setStudentToken(null);
    setAttempt(null);
  };

  const handleTokenRefreshed = useCallback((newToken: string) => {
    writeSessionItem(TOKEN_KEY, newToken);
    setStudentToken(newToken);
  }, []);

  if (attempt && studentToken && attempt.exam_status === "PUBLISHED") {
    return <StudentResultPage studentToken={studentToken} onLeave={handleLeave} />;
  }

  if (
    attempt &&
    studentToken &&
    queue &&
    attempt.exam_status === "RUNNING" &&
    (attempt.state === "READY" ||
      attempt.state === "ACTIVE" ||
      attempt.state === "LOCKED_PENDING_REVIEW" ||
      attempt.state === "ENDED_WITH_REVIEW")
  ) {
    return (
      <StudentExamPage
        queue={queue}
        studentToken={studentToken}
        attemptId={attempt.attempt_id}
        examId={attempt.exam_id}
        initialAttemptState={attempt.state}
        initialIncidentReason={attempt.incident_reason ?? null}
        studentName={attempt.student_name}
        rosterCode={attempt.roster_code}
        onTokenRefreshed={handleTokenRefreshed}
        onSubmitted={refreshNow}
      />
    );
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="sticky top-0 z-10 border-b border-slate-200 bg-white px-4 py-3">
        <div className="mx-auto flex max-w-md items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#1E3A5F] text-white">
              <ShieldCheck className="h-4 w-4" aria-hidden="true" />
            </div>
            <span className="text-sm font-bold text-slate-900">ExamGuard Học sinh</span>
          </div>

          {health ? (
            <StatusBadge
              tone="success"
              label="Đã kết nối LAN"
              icon={<Wifi className="h-3.5 w-3.5" aria-hidden="true" />}
            />
          ) : (
            <StatusBadge
              tone="danger"
              label="Mất kết nối"
              detail={healthError ?? undefined}
              icon={<WifiOff className="h-3.5 w-3.5" aria-hidden="true" />}
            />
          )}
        </div>
      </header>

      <main className="mx-auto w-full max-w-md px-4 py-6">
        {attempt ? (
          <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
            <div className="flex items-start justify-between gap-2">
              <div>
                <p className="font-mono-data text-xs font-semibold text-slate-500">
                  PHÒNG {attempt.room_code} · {attempt.roster_code}
                </p>
                <h1 className="mt-1 text-xl font-bold text-slate-900">{attempt.student_name}</h1>
                <p className="text-sm text-slate-600">{attempt.exam_title}</p>
              </div>
            </div>

            {attempt.state === "SUBMITTED" ? (
              <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900 space-y-2">
                <div className="flex items-center gap-2 font-semibold">
                  <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>Bài làm đã được nộp lên máy chủ</span>
                </div>
                <p className="text-xs leading-relaxed">
                  Thời gian ghi nhận:{" "}
                  <span className="font-mono-data">{attempt.submitted_at ? formatWhen(attempt.submitted_at) : "Đã xác nhận"}</span>. Điểm số và đáp án chỉ mở sau khi giáo viên công bố kết quả toàn lớp.
                </p>
              </div>
            ) : attempt.state === "PENDING_APPROVAL" ? (
              <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900 space-y-2">
                <div className="flex items-center gap-2 font-semibold">
                  <Clock className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>Chờ thầy/cô cho vào lớp</span>
                </div>
                <p className="text-xs leading-relaxed">
                  Màn hình tự cập nhật khi thầy/cô cho em vào. Không tắt trình duyệt.
                </p>
                {error ? (
                  <p role="alert" className="text-xs font-semibold text-red-800">
                    {error}
                  </p>
                ) : null}
                <button
                  type="button"
                  onClick={() => void handleRelease()}
                  className="min-h-[44px] w-full text-sm font-medium text-amber-900 underline"
                >
                  Em chọn nhầm tên
                </button>
              </div>
            ) : (
              <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900 space-y-2">
                <p className="font-semibold">Đã được duyệt vào phòng thi</p>
                <p className="text-xs leading-relaxed">
                  Vui lòng giữ nguyên màn hình này. Bài thi sẽ tự động mở ngay khi giáo viên nhấn bắt đầu.
                </p>
              </div>
            )}

            {queue ? <QueueFooter queue={queue} onLeave={handleLeave} /> : null}
          </div>
        ) : studentToken ? (
          <div
            role="status"
            className="rounded-xl border border-slate-200 bg-white p-5 text-sm text-slate-700"
          >
            Đang nối lại với máy thầy cô. Em đợi một chút, đừng đóng trang.
          </div>
        ) : (
          <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
            {error ? (
              <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
                {error}
              </div>
            ) : null}
            <JoinByName
              key={initialRoom ?? ""}
              initialRoom={initialRoom}
              browserKey={getOrCreateBrowserKey}
              onJoined={handleJoined}
            />
          </div>
        )}

        <p className="mt-4 text-center text-xs text-slate-500">
          Hoạt động 100% trong mạng nội bộ lớp học · Không dùng dữ liệu di động
        </p>
      </main>
    </div>
  );
}

function QueueFooter({ queue, onLeave }: { queue: AnswerQueue; onLeave: () => void }) {
  const snapshot = useSyncExternalStore(queue.subscribe, queue.getSnapshot);
  return (
    <>
      <UnsentNotice queue={snapshot} />
      {snapshot.items.length === 0 ? (
        <button
          type="button"
          onClick={onLeave}
          className="min-h-[44px] w-full rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700"
        >
          Thoát về màn hình chọn tên
        </button>
      ) : null}
    </>
  );
}
