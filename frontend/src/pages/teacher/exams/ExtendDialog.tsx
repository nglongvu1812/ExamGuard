import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { examApi } from "../../../api/client";
import { newKey } from "../../../lib/answerQueue";
import { errorText } from "../../../lib/errorText";

interface ExtendDialogProps {
  examId: string;
  onDone: (message: string) => void;
  onClose: () => void;
}

const FIELD = "mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm";

/** More time for everyone still working. One open dialog is one extension, however often it is sent. */
export function ExtendDialog({ examId, onDone, onClose }: ExtendDialogProps) {
  const [requestId] = useState(newKey);
  const [minutesText, setMinutesText] = useState("5");
  const [reason, setReason] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const sendingRef = useRef(false);
  const minutesRef = useRef<HTMLInputElement>(null);
  const id = useId();

  useEffect(() => minutesRef.current?.focus(), []);

  const minutes = Number(minutesText);
  const minutesOk = Number.isInteger(minutes) && minutes >= 1 && minutes <= 60;
  const ready = minutesOk && reason.trim().length >= 3;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!ready || sendingRef.current) return;
    sendingRef.current = true;
    setSending(true);
    setError(null);
    try {
      const { extended_count } = await examApi.extendForAll(examId, {
        minutes,
        reason: reason.trim(),
        request_id: requestId,
      });
      onDone(`Đã cộng ${minutes} phút cho ${extended_count} em.`);
    } catch (err) {
      setError(errorText(err));
      setSending(false);
      sendingRef.current = false;
    }
  };

  return (
    <div className="fixed inset-0 z-40 m-0 flex items-center justify-center bg-slate-900/40 p-4">
      <form
        role="dialog"
        aria-modal="true"
        aria-labelledby={`${id}-title`}
        onSubmit={(e) => void submit(e)}
        onKeyDown={(e) => {
          if (e.key === "Escape") onClose();
        }}
        className="w-full max-w-md space-y-3 rounded-xl bg-white p-5 shadow-xl"
      >
        <h2 id={`${id}-title`} className="text-lg font-semibold">
          Cộng giờ cả lớp
        </h2>
        <p className="text-sm text-slate-700">Em nào chưa nộp cũng được thêm giờ, kể cả em vào sau. Em đã nộp thì không.</p>
        {error ? (
          <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
            {error}
          </p>
        ) : null}
        <div>
          <label htmlFor={`${id}-minutes`} className="text-sm font-medium">
            Số phút
          </label>
          <input
            id={`${id}-minutes`}
            ref={minutesRef}
            type="number"
            min={1}
            max={60}
            value={minutesText}
            onChange={(e) => setMinutesText(e.target.value)}
            className={FIELD}
          />
          {minutesOk ? null : <p className="mt-1 text-sm text-red-800">Nhập từ 1 đến 60 phút.</p>}
        </div>
        <div>
          <label htmlFor={`${id}-reason`} className="text-sm font-medium">
            Lý do
          </label>
          <input
            id={`${id}-reason`}
            type="text"
            autoComplete="off"
            maxLength={250}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            className={FIELD}
          />
        </div>
        <div className="flex justify-end gap-2 pt-1">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium hover:bg-slate-50"
          >
            Hủy
          </button>
          <button
            type="submit"
            disabled={!ready || sending}
            className="rounded-lg bg-[#0F766E] px-4 py-2 text-sm font-semibold text-white disabled:opacity-60"
          >
            {`Cộng ${minutesOk ? minutes : 0} phút`}
          </button>
        </div>
      </form>
    </div>
  );
}
