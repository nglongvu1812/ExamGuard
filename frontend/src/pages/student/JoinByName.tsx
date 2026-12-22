import { useCallback, useEffect, useState } from "react";
import { roomApi, type JoinRoomResponse, type RoomNameDTO, type RoomNamesResponse } from "../../api/client";
import { readItem, removeItem, writeItem } from "../../lib/safeStorage";

const LAST_JOIN_KEY = "eg_last_join";

interface LastJoin {
  room_code: string;
  student_id: string;
  /** Shown before "Tiếp tục làm bài" so a shared phone says whose work it is. */
  full_name?: string;
  exam_title: string;
}

function readLastJoin(): LastJoin | null {
  try {
    const raw = readItem(LAST_JOIN_KEY);
    return raw ? (JSON.parse(raw) as LastJoin) : null;
  } catch {
    return null;
  }
}

/** Lower case without Vietnamese marks, so "an" finds "Nguyễn Văn An". */
export function foldName(text: string): string {
  return text
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[đĐ]/g, "d")
    .toLowerCase()
    .trim();
}

export function forgetLastJoin(): void {
  removeItem(LAST_JOIN_KEY);
}

interface JoinByNameProps {
  initialRoom: string | null;
  browserKey: () => string;
  onJoined: (res: JoinRoomResponse) => void;
}

type Stage = "code" | "resume" | "names" | "confirm";

export function JoinByName({ initialRoom, browserKey, onJoined }: JoinByNameProps) {
  const [roomInput, setRoomInput] = useState(initialRoom ?? "");
  const [room, setRoom] = useState<RoomNamesResponse | null>(null);
  const [stage, setStage] = useState<Stage>(initialRoom ? "names" : "code");
  const [picked, setPicked] = useState<RoomNameDTO | null>(null);
  const [query, setQuery] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [lastJoin, setLastJoin] = useState<LastJoin | null>(null);

  const loadRoom = useCallback(async (code: string, offerResume = true) => {
    const clean = code.trim().toUpperCase();
    if (!clean) return;
    setBusy(true);
    try {
      const res = await roomApi.names(clean);
      setRoom(res);
      const last = readLastJoin();
      if (offerResume && last && last.room_code === res.room_code) {
        setLastJoin(last);
        setStage("resume");
      } else {
        setStage("names");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không tìm thấy phòng thi đang mở với mã này.");
      setStage("code");
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    if (initialRoom) void loadRoom(initialRoom);
  }, [initialRoom, loadRoom]);

  const join = async (studentId: string) => {
    if (!room) return;
    setBusy(true);
    setError(null);
    try {
      const res = await roomApi.join(room.room_code, studentId, browserKey());
      writeItem(
        LAST_JOIN_KEY,
        JSON.stringify({
          room_code: room.room_code,
          student_id: studentId,
          full_name: room.names.find((n) => n.student_id === studentId)?.full_name ?? "",
          exam_title: room.exam_title,
        })
      );
      onJoined(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể vào phòng thi.");
      setPicked(null);
      // Refused after "Chọn tên khác": stay on the names, not back on the invitation to resume.
      await loadRoom(room.room_code, stage === "resume");
    } finally {
      setBusy(false);
    }
  };

  const errorBox = error ? (
    <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
      {error}
    </div>
  ) : null;

  if (stage === "code") {
    return (
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          setError(null);
          void loadRoom(roomInput);
        }}
      >
        <h1 className="text-xl font-bold text-slate-900">Vào phòng kiểm tra</h1>
        <div>
          <label htmlFor="room-code" className="block text-sm font-medium text-slate-800">
            Mã phòng
          </label>
          <input
            id="room-code"
            type="text"
            autoComplete="off"
            autoCapitalize="characters"
            placeholder="6 ký tự trên màn hình của thầy/cô"
            value={roomInput}
            onChange={(e) => setRoomInput(e.target.value)}
            className="font-mono-data mt-1.5 min-h-[48px] w-full rounded-lg border border-slate-300 bg-white px-3.5 text-base uppercase text-slate-900"
          />
        </div>
        {errorBox}
        <button
          type="submit"
          disabled={busy || !roomInput.trim()}
          className="min-h-[48px] w-full rounded-lg bg-[#1E3A5F] px-4 py-3 text-base font-semibold text-white disabled:opacity-60"
        >
          Xem danh sách tên
        </button>
      </form>
    );
  }

  if (!room) {
    return (
      <p role="status" className="text-sm text-slate-600">
        Đang tải danh sách tên...
      </p>
    );
  }

  const heading = (
    <p className="text-sm font-semibold text-slate-600">
      {room.class_name} · {room.exam_title}
    </p>
  );

  if (stage === "resume" && lastJoin) {
    return (
      <div className="space-y-4">
        {heading}
        {lastJoin.full_name ? <p className="text-xl font-bold text-slate-900">{lastJoin.full_name}</p> : null}
        <p className="text-lg font-bold text-slate-900">Em đang làm bài {lastJoin.exam_title}.</p>
        {errorBox}
        <button
          type="button"
          disabled={busy}
          onClick={() => void join(lastJoin.student_id)}
          className="min-h-[48px] w-full rounded-lg bg-[#1E3A5F] px-4 py-3 text-base font-semibold text-white disabled:opacity-60"
        >
          Tiếp tục làm bài
        </button>
        <button
          type="button"
          onClick={() => setStage("names")}
          className="min-h-[44px] w-full text-sm font-medium text-slate-600 underline"
        >
          Chọn tên khác
        </button>
      </div>
    );
  }

  if (stage === "confirm" && picked) {
    return (
      <div className="space-y-4">
        {heading}
        <p className="text-xl font-bold text-slate-900">Em là {picked.full_name}?</p>
        <button
          type="button"
          disabled={busy}
          onClick={() => void join(picked.student_id)}
          className="min-h-[48px] w-full rounded-lg bg-[#1E3A5F] px-4 py-3 text-base font-semibold text-white disabled:opacity-60"
        >
          Đúng, vào phòng
        </button>
        <button
          type="button"
          onClick={() => {
            setPicked(null);
            setStage("names");
          }}
          className="min-h-[44px] w-full text-sm font-medium text-slate-600 underline"
        >
          Không phải, chọn lại
        </button>
      </div>
    );
  }

  const folded = foldName(query);
  const shown = room.names.filter((n) => foldName(n.full_name).includes(folded));
  return (
    <div className="space-y-3">
      {heading}
      {errorBox}
      <label htmlFor="name-search" className="sr-only">
        Tìm tên
      </label>
      <input
        id="name-search"
        type="search"
        autoComplete="off"
        placeholder="Tìm tên…"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        className="min-h-[48px] w-full rounded-lg border border-slate-300 bg-white px-3.5 text-base text-slate-900"
      />
      {shown.length === 0 ? (
        <p className="text-sm text-slate-600">Không thấy tên em? Hãy báo thầy/cô.</p>
      ) : (
        <ul className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
          {shown.map((n) => (
            <li key={n.student_id}>
              <button
                type="button"
                disabled={n.taken || busy}
                onClick={() => {
                  setError(null);
                  setPicked(n);
                  setStage("confirm");
                }}
                className="flex min-h-[52px] w-full items-center justify-between gap-2 px-4 text-left text-base text-slate-900 disabled:text-slate-400"
              >
                <span>
                  {n.full_name}
                  {n.roster_code ? <span className="ml-2 text-xs text-slate-500">{n.roster_code}</span> : null}
                </span>
                {n.taken ? <span className="text-xs font-semibold">Đã vào</span> : null}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
