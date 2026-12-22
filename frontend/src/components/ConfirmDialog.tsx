import { createContext, useContext, useEffect, useId, useRef, useState, type ReactNode } from "react";

export interface ConfirmOptions {
  title: string;
  message: string;
  confirmLabel: string;
  danger?: boolean;
}

/** A confirmation that also needs a written reason; ``initial`` is a suggestion the teacher can edit. */
export interface ReasonOptions extends ConfirmOptions {
  initial: string;
}

interface Asks {
  confirm: (opts: ConfirmOptions) => Promise<boolean>;
  askReason: (opts: ReasonOptions) => Promise<string | null>;
}

const MIN_REASON = 3; // same limits as the server
const MAX_REASON = 250;

const ConfirmContext = createContext<Asks | null>(null);

function useAsks(): Asks {
  const asks = useContext(ConfirmContext);
  if (!asks) throw new Error("useConfirm needs a ConfirmProvider");
  return asks;
}

/** In-app replacement for window.confirm, which the ExamGuard window does not show. */
export function useConfirm(): Asks["confirm"] {
  return useAsks().confirm;
}

/** In-app replacement for window.prompt (same reason); null when the teacher cancels. */
export function useAskReason(): Asks["askReason"] {
  return useAsks().askReason;
}

interface Pending extends ConfirmOptions {
  initial?: string;
  resolve: (answer: string | null) => void;
}

export function ConfirmProvider({ children }: { children: ReactNode }) {
  const [pending, setPending] = useState<Pending | null>(null);
  const [asks] = useState<Asks>(() => ({
    confirm: (opts) =>
      new Promise((resolve) => setPending({ ...opts, resolve: (answer) => resolve(answer !== null) })),
    askReason: (opts) => new Promise((resolve) => setPending({ ...opts, resolve })),
  }));
  const answer = (value: string | null) => {
    pending?.resolve(value);
    setPending(null);
  };
  return (
    <ConfirmContext.Provider value={asks}>
      {children}
      {pending ? <Dialog {...pending} onAnswer={answer} /> : null}
    </ConfirmContext.Provider>
  );
}

interface DialogProps extends ConfirmOptions {
  initial?: string;
  onAnswer: (answer: string | null) => void;
}

function Dialog({ title, message, confirmLabel, danger, initial, onAnswer }: DialogProps) {
  const titleId = useId();
  const messageId = useId();
  const reasonId = useId();
  const reasonRef = useRef<HTMLInputElement>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);
  const okRef = useRef<HTMLButtonElement>(null);
  const [reason, setReason] = useState(initial ?? "");
  const asksReason = initial !== undefined;
  const ready = !asksReason || reason.trim().length >= MIN_REASON;

  useEffect(() => (reasonRef.current ?? cancelRef.current)?.focus(), []);

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") {
      e.preventDefault();
      onAnswer(null);
    } else if (e.key === "Tab") {
      e.preventDefault();
      const stops = [reasonRef.current, cancelRef.current, okRef.current].filter((el) => el && !el.disabled);
      const at = stops.findIndex((el) => el === document.activeElement);
      stops[(at + (e.shiftKey ? -1 : 1) + stops.length) % stops.length]?.focus();
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
      <form
        role="alertdialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={messageId}
        onKeyDown={onKeyDown}
        onSubmit={(e) => {
          e.preventDefault();
          if (ready) onAnswer(reason.trim());
        }}
        className="w-full max-w-md rounded-xl bg-white p-5 shadow-xl"
      >
        <h2 id={titleId} className="text-base font-semibold text-slate-900">
          {title}
        </h2>
        <p id={messageId} className="mt-2 whitespace-pre-line text-sm text-slate-700">
          {message}
        </p>
        {asksReason ? (
          <div className="mt-3">
            <label htmlFor={reasonId} className="block text-sm font-medium text-slate-800">
              Lý do
            </label>
            <input
              id={reasonId}
              ref={reasonRef}
              type="text"
              autoComplete="off"
              maxLength={MAX_REASON}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
            />
          </div>
        ) : null}
        <div className="mt-5 flex justify-end gap-2">
          <button
            ref={cancelRef}
            type="button"
            onClick={() => onAnswer(null)}
            className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Hủy
          </button>
          <button
            ref={okRef}
            type="submit"
            disabled={!ready}
            className={`rounded-lg px-4 py-2 text-sm font-semibold text-white disabled:opacity-60 ${
              danger ? "bg-red-700 hover:bg-red-800" : "bg-[#1E3A5F] hover:bg-[#162a45]"
            }`}
          >
            {confirmLabel}
          </button>
        </div>
      </form>
    </div>
  );
}
