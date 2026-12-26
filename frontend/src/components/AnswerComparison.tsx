import type { ContentBlockDTO } from "../api/client";
import { answerText, statementValue, type QuestionType } from "../lib/answerFormat";
import { RichContentBlocks } from "./RichContentBlocks";

interface AnswerComparisonProps {
  kind: Exclude<QuestionType, "single_choice">;
  options: { option_id: string; label: string; blocks: ContentBlockDTO[] }[];
  selected: string[];
  correct: string[];
  /** "Bạn" on the student's phone, "Em" on the teacher's screen. */
  who: "Bạn" | "Em";
}

const word = (value: boolean | null) => (value === null ? "bỏ trống" : value ? "Đúng" : "Sai");
const tone = (right: boolean) => (right ? "border-emerald-300 bg-emerald-50" : "border-red-300 bg-red-50");

/** A student's true or false choices, or short answer, next to the key. */
export function AnswerComparison({ kind, options, selected, correct, who }: AnswerComparisonProps) {
  if (kind === "short_answer") {
    return (
      <p className="rounded-lg border border-slate-200 px-3 py-2">
        {`${who} trả lời: `}
        <strong>{answerText(kind, [], selected) || "bỏ trống"}</strong>
        {". Đáp án: "}
        <strong className="text-[#0F766E]">{answerText(kind, [], correct)}</strong>
      </p>
    );
  }
  return (
    <ul className="space-y-1.5">
      {options.map((o) => {
        const mine = statementValue(selected, o.option_id);
        const key = statementValue(correct, o.option_id);
        return (
          <li
            key={o.option_id}
            className={`flex flex-wrap items-start justify-between gap-x-3 gap-y-1 rounded-lg border px-3 py-2 ${tone(mine === key)}`}
          >
            <div className="flex min-w-0 flex-1 basis-60 gap-2">
              <span className="font-semibold">{`${o.label})`}</span>
              <RichContentBlocks blocks={o.blocks} />
            </div>
            <span className="font-semibold">
              {`${who} chọn: ${word(mine)}. `}
              <span className="text-[#0F766E]">{`Đáp án: ${word(key)}`}</span>
            </span>
          </li>
        );
      })}
    </ul>
  );
}
