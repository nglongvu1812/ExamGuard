import { useState } from "react";
import type { ExamQuestionKeyDTO } from "../../../api/client";
import { RichContentBlocks } from "../../../components/RichContentBlocks";

interface AnswerKeyEditorProps {
  questions: ExamQuestionKeyDTO[];
  busy: boolean;
  /** ``changed`` holds only the questions whose answer is now different. */
  onRegrade: (reason: string, changed: Record<string, string[]>) => void;
  onCancel: () => void;
}

/** Fix a wrong answer key and mark the whole class again; earlier marks stay on record. */
export function AnswerKeyEditor({ questions, busy, onRegrade, onCancel }: AnswerKeyEditorProps) {
  const [picked, setPicked] = useState<Record<string, string>>({});
  const [reason, setReason] = useState("");

  const changed = Object.fromEntries(
    questions.flatMap((q) => {
      const next = picked[q.question_version_id];
      const same = q.correct_option_ids.length === 1 && q.correct_option_ids[0] === next;
      return next === undefined || same ? [] : [[q.question_version_id, [next]]];
    })
  );

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        onRegrade(reason.trim(), changed);
      }}
      className="space-y-4 rounded-xl border border-slate-200 bg-white p-5"
    >
      <div>
        <h2 className="font-semibold">Sửa đáp án và chấm lại</h2>
        <p className="mt-1 text-sm text-slate-600">
          Chấm lại cả lớp theo đáp án dưới đây. Điểm và đáp án cũ vẫn được giữ để đối chiếu.
        </p>
      </div>
      <div className="max-h-96 space-y-4 overflow-y-auto pr-1 text-sm">
        {questions.map((q) => (
          <fieldset key={q.question_version_id} className="border-t border-slate-200 pt-3">
            <legend className="float-left mb-1 w-full font-semibold">
              {`Câu ${q.position}`}
              {q.question_version_id in changed ? <span className="text-[#B45309]"> (vừa đổi)</span> : null}
              {q.key_history.length > 1 ? (
                <span className="font-normal text-slate-600">{`. Đã sửa đáp án ${q.key_history.length - 1} lần`}</span>
              ) : null}
            </legend>
            <div className="clear-both">
              <RichContentBlocks blocks={q.blocks} />
            </div>
            <div className="mt-2 grid gap-1.5 sm:grid-cols-2">
              {q.options.map((o) => (
                <label
                  key={o.option_id}
                  className="flex cursor-pointer items-start gap-2 rounded-lg border border-slate-200 px-3 py-2 has-checked:border-[#0F766E] has-checked:bg-emerald-50"
                >
                  <input
                    type="radio"
                    className="mt-1"
                    name={`key-${q.question_version_id}`}
                    checked={
                      picked[q.question_version_id] !== undefined
                        ? picked[q.question_version_id] === o.option_id
                        : q.correct_option_ids.includes(o.option_id)
                    }
                    onChange={() => setPicked((prev) => ({ ...prev, [q.question_version_id]: o.option_id }))}
                  />
                  <span className="font-semibold">{`${o.label}.`}</span>{" "}
                  <RichContentBlocks blocks={o.blocks} />
                </label>
              ))}
            </div>
          </fieldset>
        ))}
      </div>
      <div className="flex flex-wrap items-end gap-2">
        <label className="min-w-[240px] flex-1 text-sm font-medium">
          Lý do chấm lại
          <input
            type="text"
            maxLength={300}
            placeholder="Ví dụ: Đáp án câu 2 in sai"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 font-normal"
          />
        </label>
        <button
          type="button"
          onClick={onCancel}
          className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold hover:bg-slate-50"
        >
          Bỏ qua
        </button>
        <button
          type="submit"
          disabled={busy || reason.trim().length < 3}
          className="rounded-lg bg-[#0F766E] px-4 py-2 text-sm font-semibold text-white disabled:opacity-60"
        >
          Chấm lại
        </button>
      </div>
    </form>
  );
}
