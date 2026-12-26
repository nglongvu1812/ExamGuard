import type { ContentBlockDTO } from "../api/client";
import { statementValue, withStatement, type QuestionType } from "../lib/answerFormat";
import { RichContentBlocks } from "./RichContentBlocks";

interface KeyPickerProps {
  /** Unique on the page: groups the radio buttons. */
  name: string;
  kind: QuestionType;
  options: { option_id: string; label: string; blocks: ContentBlockDTO[] }[];
  value: string[];
  onChange: (next: string[]) => void;
}

/** Where the teacher marks the right answer, for every kind of question. */
export function KeyPicker({ name, kind, options, value, onChange }: KeyPickerProps) {
  if (kind === "short_answer") {
    const commit = (text: string) => {
      const next = text.split(";").map((t) => t.trim()).filter(Boolean);
      if (next.join(";") !== value.join(";")) onChange(next);
    };
    return (
      <label className="block font-medium">
        Đáp án được chấp nhận, cách nhau bằng dấu chấm phẩy
        <input
          key={value.join(";")}
          type="text"
          defaultValue={value.join("; ")}
          onBlur={(e) => commit(e.target.value)}
          onKeyDown={(e) => {
            if (e.key !== "Enter") return;
            e.preventDefault();
            commit(e.currentTarget.value);
          }}
          className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 font-normal"
        />
        <span className="mt-1 block font-normal text-slate-600">
          Máy tự coi 1,5 và 1.50 là một. Chỉ cần thêm khi có cách viết khác hẳn, như 3/2.
        </span>
      </label>
    );
  }
  if (kind === "true_false") {
    return options.map((o) => (
      <div
        key={o.option_id}
        role="group"
        aria-label={`Ý ${o.label}`}
        className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1 rounded-lg border border-slate-200 px-3 py-2"
      >
        <div className="flex min-w-0 flex-1 basis-60 gap-2">
          <span className="font-semibold">{`${o.label})`}</span>
          <RichContentBlocks blocks={o.blocks} />
        </div>
        <div className="flex gap-4">
          {[true, false].map((truth) => (
            <label key={String(truth)} className="flex cursor-pointer items-center gap-1.5 has-checked:font-semibold">
              <input
                type="radio"
                name={`${name}-${o.option_id}`}
                checked={statementValue(value, o.option_id) === truth}
                onChange={() => onChange(withStatement(options, value, o.option_id, truth))}
              />
              {truth ? "Đúng" : "Sai"}
            </label>
          ))}
        </div>
      </div>
    ));
  }
  return options.map((o) => (
    <label
      key={o.option_id}
      className="flex cursor-pointer items-start gap-2 rounded-lg border border-slate-200 px-3 py-2 has-checked:border-[#0F766E] has-checked:bg-emerald-50"
    >
      <input
        type="radio"
        className="mt-1"
        name={name}
        checked={value.includes(o.option_id)}
        onChange={() => onChange([o.option_id])}
      />
      <span className="font-semibold">{`${o.label}.`}</span> <RichContentBlocks blocks={o.blocks} />
    </label>
  ));
}
