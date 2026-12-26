import { useState } from "react";
import type { ExamQuestionKeyDTO } from "../../../api/client";
import { KeyPicker } from "../../../components/KeyPicker";
import { RichContentBlocks } from "../../../components/RichContentBlocks";
import { sameAnswers } from "../../../lib/answerFormat";

interface AnswerKeyEditorProps {
  questions: ExamQuestionKeyDTO[];
  busy: boolean;
  /** ``changed`` holds only the questions whose answer is now different. */
  onRegrade: (reason: string, changed: Record<string, string[]>) => void;
  onCancel: () => void;
}

/** Fix a wrong answer key and mark the whole class again; earlier marks stay on record. */
export function AnswerKeyEditor({ questions, busy, onRegrade, onCancel }: AnswerKeyEditorProps) {
  const [picked, setPicked] = useState<Record<string, string[]>>({});
  const [reason, setReason] = useState("");

  const changed = Object.fromEntries(
    questions.flatMap((q) => {
      const next = picked[q.question_version_id];
      return next === undefined || sameAnswers(next, q.correct_option_ids) ? [] : [[q.question_version_id, next]];
    })
  );

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        onRegrade(reason.trim(), changed);
      }}
      className="card space-y-4 p-5"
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
            <div className={`mt-2 grid gap-1.5 ${q.question_type === "single_choice" ? "sm:grid-cols-2" : ""}`}>
              <KeyPicker
                name={`key-${q.question_version_id}`}
                kind={q.question_type}
                options={q.options}
                value={picked[q.question_version_id] ?? q.correct_option_ids}
                onChange={(next) => setPicked((prev) => ({ ...prev, [q.question_version_id]: next }))}
              />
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
          className="btn btn-plain"
        >
          Bỏ qua
        </button>
        <button
          type="submit"
          disabled={busy || reason.trim().length < 3}
          className="btn btn-teal"
        >
          Chấm lại
        </button>
      </div>
    </form>
  );
}
