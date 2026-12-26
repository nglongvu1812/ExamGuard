import { useState } from "react";
import type { ContentBlockDTO } from "../api/client";
import { statementValue, withStatement } from "../lib/answerFormat";
import { RichContentBlocks } from "./RichContentBlocks";

const tidy = (text: string) => text.replace(/\s+/g, " ").trim();

interface StatementPickerProps {
  options: { option_id: string; display_label: string; blocks: ContentBlockDTO[] }[];
  selected: string[];
  disabled: boolean;
  onChange: (next: string[]) => void;
}

/** The statements of a true or false question, each with its own two buttons. */
export function StatementPicker({ options, selected, disabled, onChange }: StatementPickerProps) {
  return options.map((o) => {
    const now = statementValue(selected, o.option_id);
    return (
      <div
        key={o.option_id}
        role="group"
        aria-label={`Ý ${o.display_label}`}
        className={`space-y-2.5 rounded-xl border p-3 ${now === null ? "border-slate-200" : "border-[#1E3A5F]"}`}
      >
        <div className="flex gap-2 text-sm">
          <span className="font-mono-data font-bold">{`${o.display_label})`}</span>
          <div className="min-w-0 flex-1">
            <RichContentBlocks blocks={o.blocks} />
          </div>
        </div>
        <div className="grid grid-cols-2 gap-2">
          {[true, false].map((value) => (
            <button
              key={String(value)}
              type="button"
              disabled={disabled}
              aria-pressed={now === value}
              onClick={() => onChange(withStatement(options, selected, o.option_id, value))}
              className={`min-h-[44px] rounded-lg border text-sm font-semibold disabled:opacity-60 ${
                now === value ? "border-[#1E3A5F] bg-[#1E3A5F] text-white" : "border-slate-300 bg-white text-slate-700"
              }`}
            >
              {value ? "Đúng" : "Sai"}
            </button>
          ))}
        </div>
      </div>
    );
  });
}

interface ShortAnswerBoxProps {
  label: string;
  value: string;
  disabled: boolean;
  onChange: (next: string) => void;
}

/** Reports every change at once: text still waiting in the box would be lost when time is up. */
export function ShortAnswerBox({ label, value, disabled, onChange }: ShortAnswerBoxProps) {
  const [typed, setTyped] = useState(value);
  // The server keeps answers tidied; do not take away the space being typed.
  const shown = tidy(typed) === value ? typed : value;
  return (
    <label className="block text-sm font-semibold text-slate-800">
      {label}
      <input
        type="text"
        maxLength={40}
        autoComplete="off"
        autoCapitalize="none"
        spellCheck={false}
        disabled={disabled}
        value={shown}
        onChange={(e) => {
          setTyped(e.target.value);
          const next = tidy(e.target.value);
          if (next !== value) onChange(next);
        }}
        className="font-mono-data mt-1 min-h-[48px] w-full rounded-xl border border-slate-300 bg-white px-3 text-lg font-normal disabled:opacity-60"
      />
    </label>
  );
}
