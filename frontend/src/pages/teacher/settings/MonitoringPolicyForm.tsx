import { useState, type FormEvent } from "react";
import type { MonitoringPolicyDTO } from "../../../api/client";
import { errorText } from "../../../lib/errorText";

interface MonitoringPolicyFormProps {
  initial: MonitoringPolicyDTO;
  save: (policy: MonitoringPolicyDTO) => Promise<MonitoringPolicyDTO>;
}

const FIELDS = [
  ["heartbeat_s", "Máy học sinh báo tín hiệu mỗi (giây)"],
  ["suspected_s", "Báo tín hiệu yếu sau (giây)"],
  ["disconnect_s", "Báo mất mạng sau (giây)"],
] as const;
const INPUT = "font-mono-data w-24 rounded-lg border border-slate-300 px-3 py-2";

/** When a silent phone counts as offline. Used for the default and for the exam that is running. */
export function MonitoringPolicyForm({ initial, save }: MonitoringPolicyFormProps) {
  const [saved, setSaved] = useState(initial);
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [locks, setLocks] = useState(initial.lock_after_s > 0);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  const value = (key: keyof MonitoringPolicyDTO) => draft[key] ?? String(saved[key]);
  const lockValue = draft.lock_after_s ?? String(saved.lock_after_s || 60);
  const type = (key: string, text: string) => {
    setMessage(null);
    setDraft((prev) => ({ ...prev, [key]: text }));
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    try {
      const next = await save({
        ...saved,
        heartbeat_s: Number(value("heartbeat_s")),
        suspected_s: Number(value("suspected_s")),
        disconnect_s: Number(value("disconnect_s")),
        lock_after_s: locks ? Number(lockValue) : 0,
      });
      setSaved(next);
      setDraft({});
      setMessage({ ok: true, text: "Đã lưu." });
    } catch (err) {
      setMessage({ ok: false, text: errorText(err) });
    }
  };

  return (
    <form onSubmit={(e) => void submit(e)} className="space-y-3 text-sm">
      {FIELDS.map(([key, label]) => (
        <label key={key} className="flex flex-wrap items-center justify-between gap-2">
          {label}
          <input
            type="number"
            required
            min={1}
            max={300}
            value={value(key)}
            onChange={(e) => type(key, e.target.value)}
            className={INPUT}
          />
        </label>
      ))}
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          checked={locks}
          onChange={(e) => {
            setMessage(null);
            setLocks(e.target.checked);
          }}
        />
        Tự tạm khóa bài khi mất mạng lâu
      </label>
      {locks ? (
        <>
          <label className="flex flex-wrap items-center justify-between gap-2">
            Tạm khóa sau (giây)
            <input
              type="number"
              required
              min={1}
              max={600}
              value={lockValue}
              onChange={(e) => type("lock_after_s", e.target.value)}
              className={INPUT}
            />
          </label>
          <p className="text-[#92400E]">
            Điện thoại tắt màn hình cũng bị coi là mất mạng. Em bị khóa phải chờ thầy/cô mở mới làm tiếp được.
          </p>
        </>
      ) : null}
      {message ? (
        <p role={message.ok ? "status" : "alert"} className={message.ok ? "text-emerald-800" : "text-red-800"}>
          {message.text}
        </p>
      ) : null}
      <button type="submit" className="rounded-lg border border-slate-300 bg-white px-4 py-2 font-semibold hover:bg-slate-50">
        Lưu ngưỡng
      </button>
    </form>
  );
}
