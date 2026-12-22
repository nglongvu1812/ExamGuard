import { useCallback, useEffect, useState } from "react";
import {
  ApiError,
  ensureTeacherToken,
  examApi,
  monitoringApi,
  type ExamDetailDTO,
  type RoomMonitoringSnapshotDTO,
} from "../../../api/client";
import { errorText } from "../../../lib/errorText";

const POLL_MS = 3000;

export interface Room {
  exam: ExamDetailDTO | null;
  snapshot: RoomMonitoringSnapshotDTO | null;
  /** The server is not answering; the numbers on screen are the last ones it sent. */
  stale: boolean;
  /** The server says there is no such exam. */
  missing: boolean;
  refresh: () => Promise<void>;
  /** Do something to the room, say what happened, and reload; false when it failed. */
  run: <T>(action: () => Promise<T>, done?: string | ((result: T) => string)) => Promise<boolean>;
  /** Forget the last message, so it is not taken for news about something else. */
  clearMessages: () => void;
  notice: string | null;
  error: string | null;
  /** The exam goes on, but the automatic backup did not work. */
  backupWarning: string | null;
}

/** One exam as the teacher sees it: asked for every 3 seconds, and pushed by the server in between. */
export function useRoom(examId: string): Room {
  const [exam, setExam] = useState<ExamDetailDTO | null>(null);
  const [snapshot, setSnapshot] = useState<RoomMonitoringSnapshotDTO | null>(null);
  const [stale, setStale] = useState(false);
  const [missing, setMissing] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [backupWarning, setBackupWarning] = useState<string | null>(null);

  // Two answers can cross on the way; the older one must not win.
  const keepNewer = useCallback((next: RoomMonitoringSnapshotDTO) => {
    setSnapshot((prev) => (prev && prev.server_time_utc > next.server_time_utc ? prev : next));
  }, []);

  const refresh = useCallback(async () => {
    try {
      const [detail, snap] = await Promise.all([examApi.getExam(examId), monitoringApi.getSnapshot(examId)]);
      setExam(detail);
      keepNewer(snap);
      setStale(false);
      setMissing(false);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) setMissing(true);
      else setStale(true);
    }
  }, [examId, keepNewer]);

  const status = exam?.status;
  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => void refresh(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [refresh]);

  const live = status === "WAITING" || status === "RUNNING";
  useEffect(() => {
    if (!live || typeof WebSocket === "undefined" || !window.location.host) return;
    let socket: WebSocket | null = null;
    let gone = false;
    void ensureTeacherToken()
      .then((token) => {
        if (gone) return;
        const scheme = window.location.protocol === "https:" ? "wss:" : "ws:";
        socket = new WebSocket(
          `${scheme}//${window.location.host}/ws/v1/room/${encodeURIComponent(examId)}?token=${encodeURIComponent(token)}`
        );
        socket.onmessage = (ev) => {
          if (gone) return;
          try {
            const msg = JSON.parse(String(ev.data)) as { type?: string; snapshot?: RoomMonitoringSnapshotDTO };
            if ((msg.type === "welcome" || msg.type === "room_snapshot") && msg.snapshot) keepNewer(msg.snapshot);
          } catch {
            // A broken message is skipped; the next poll brings the same news.
          }
        };
      })
      .catch(() => undefined); // Without the live channel, polling still keeps the page right.
    return () => {
      gone = true;
      socket?.close();
    };
  }, [examId, live, status, keepNewer]);

  const clearMessages = useCallback(() => {
    setNotice(null);
    setError(null);
  }, []);

  const run = useCallback(
    async <T,>(action: () => Promise<T>, done?: string | ((result: T) => string)): Promise<boolean> => {
      try {
        setError(null);
        setNotice(null);
        const result = await action();
        if (result && typeof result === "object" && "backup_warning" in result) {
          setBackupWarning((result.backup_warning as string | null) ?? null);
        }
        if (done) setNotice(typeof done === "string" ? done : done(result));
        await refresh();
        return true;
      } catch (err) {
        setError(errorText(err));
        await refresh();
        return false;
      }
    },
    [refresh]
  );

  return { exam, snapshot, stale, missing, refresh, run, clearMessages, notice, error, backupWarning };
}
