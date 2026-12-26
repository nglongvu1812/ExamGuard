import { useEffect, useRef, useState } from "react";
import { resultsApi, type StudentPhucKhaoTraceDTO } from "../../../api/client";
import { AnswerComparison } from "../../../components/AnswerComparison";
import { RichContentBlocks } from "../../../components/RichContentBlocks";
import { answerText } from "../../../lib/answerFormat";
import { errorText } from "../../../lib/errorText";
import { formatWhen } from "../../../lib/examStatus";
import { scoreText } from "./scoreText";

interface StudentTraceDrawerProps {
  examId: string;
  student: { student_id: string; full_name: string; roster_code: string };
  onClose: () => void;
}

/** One student's paper exactly as they saw it, for when they ask to have it looked at again. */
export function StudentTraceDrawer({ examId, student, onClose }: StudentTraceDrawerProps) {
  const closeRef = useRef<HTMLButtonElement>(null);
  const [trace, setTrace] = useState<StudentPhucKhaoTraceDTO | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => closeRef.current?.focus(), []);
  useEffect(() => {
    let live = true;
    resultsApi
      .getStudentTrace(examId, student.student_id)
      .then((next) => {
        if (live) setTrace(next);
      })
      .catch((err: unknown) => {
        if (live) setError(errorText(err));
      });
    return () => {
      live = false;
    };
  }, [examId, student.student_id]);

  const savedChoice = (questionVersionId: string, optionIds: string[]) => {
    const question = trace?.questions.find((q) => q.question_version_id === questionVersionId);
    const saved = question ? answerText(question.question_type, question.options, optionIds) : "";
    const verb = question?.question_type === "short_answer" ? "ghi" : "chọn";
    return `Câu ${question?.seen_position ?? "?"}: ${saved ? `${verb} ${saved}` : "bỏ trống"}`;
  };

  return (
    <div className="fixed inset-0 z-40 m-0 flex justify-end bg-slate-900/40" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label={`Bài của ${student.full_name}`}
        onClick={(e) => e.stopPropagation()}
        onKeyDown={(e) => {
          if (e.key === "Escape") onClose();
        }}
        className="flex h-full w-full max-w-2xl flex-col bg-white shadow-xl"
      >
        <div className="flex items-start justify-between gap-3 border-b border-slate-200 p-5">
          <div className="min-w-0">
            <h2 className="text-lg font-semibold break-words">{`Bài của ${student.full_name}`}</h2>
            <p className="mt-0.5 text-sm text-slate-600">
              <span className="font-mono-data">{student.roster_code}</span>
              {trace ? (trace.submission ? `. Nộp lúc ${formatWhen(trace.submission.submitted_at)}.` : ". Chưa có bài nộp.") : ""}
            </p>
          </div>
          <button
            ref={closeRef}
            type="button"
            onClick={onClose}
            className="btn btn-plain"
          >
            Đóng
          </button>
        </div>

        <div className="flex-1 space-y-6 overflow-y-auto p-5 text-sm">
          {error ? (
            <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-red-800">
              {error}
            </p>
          ) : null}
          {!trace ? (
            error ? null : <p className="text-slate-600">Đang tải…</p>
          ) : (
            <>
              <section>
                <h3 className="text-base font-semibold">Các lần chấm</h3>
                {trace.score_versions.length === 0 ? <p className="mt-1 text-slate-600">Chưa chấm.</p> : null}
                <ul className="mt-1 divide-y divide-slate-200">
                  {trace.score_versions.map((v) => (
                    <li key={v.id} className="py-2">
                      <p className={v.is_current ? "font-semibold" : "text-slate-600"}>
                        {`Lần ${v.version}: ${scoreText(v.score_10)} điểm, đúng ${v.raw_correct} trên ${v.total_questions} câu`}
                        {v.is_current ? " (đang dùng)" : ""}
                      </p>
                      <p className="break-words text-slate-600">{`${formatWhen(v.created_at)}. ${v.reason}`}</p>
                    </li>
                  ))}
                </ul>
                {trace.receipt_versions.map((r) => (
                  <p key={r.id} className="mt-1 text-slate-600">
                    {"Biên nhận "}
                    <span className="font-mono-data">{r.receipt_code}</span>
                    {r.is_current ? ", đang dùng" : ", đã thay bằng bản mới"}
                  </p>
                ))}
              </section>

              {trace.incidents.length > 0 ? (
                <section>
                  <h3 className="text-base font-semibold">Sự cố trong lúc thi</h3>
                  <ul className="mt-1 divide-y divide-slate-200">
                    {trace.incidents.map((i) => (
                      <li key={i.id} className="py-2">
                        <p>{i.summary}</p>
                        <p className="text-slate-600">
                          {formatWhen(i.opened_at)}
                          {i.resolution_reason ? `. Đã xử lý: ${i.resolution_reason}` : ""}
                        </p>
                      </li>
                    ))}
                  </ul>
                </section>
              ) : null}

              <section className="space-y-3">
                <h3 className="text-base font-semibold">Bài làm, theo thứ tự em đã thấy</h3>
                {trace.questions.map((q) => (
                  <div key={q.question_version_id} className="border-t border-slate-200 pt-3">
                    <p className="font-semibold">
                      {`Câu ${q.seen_position}. `}
                      <span className={q.is_correct ? "text-[#0F766E]" : q.earned_points ? "text-[#92400E]" : "text-red-700"}>
                        {q.is_correct ? "Đúng" : q.selected_option_ids.length === 0 ? "Bỏ trống" : q.earned_points ? "Đúng một phần" : "Sai"}
                      </span>
                    </p>
                    <RichContentBlocks blocks={q.blocks} />
                    {q.question_type !== "single_choice" ? (
                      <div className="mt-2">
                        <AnswerComparison
                          kind={q.question_type}
                          options={q.options.map((o) => ({ ...o, label: o.seen_label }))}
                          selected={q.selected_option_ids}
                          correct={q.correct_option_ids}
                          who="Em"
                        />
                      </div>
                    ) : null}
                    <ul className="mt-2 space-y-1">
                      {(q.question_type === "single_choice" ? q.options : []).map((o) => (
                        <li
                          key={o.option_id}
                          className={`flex items-start justify-between gap-3 rounded-lg border px-3 py-1.5 ${
                            o.is_correct_option
                              ? "border-emerald-300 bg-emerald-50"
                              : o.selected
                                ? "border-red-300 bg-red-50"
                                : "border-slate-200"
                          }`}
                        >
                          <div className="flex min-w-0 gap-2">
                            <span className="font-semibold">{`${o.seen_label}.`}</span>
                            <RichContentBlocks blocks={o.blocks} />
                          </div>
                          <span className="shrink-0 space-x-2 font-semibold">
                            {o.selected ? <span>Em chọn</span> : null}
                            {o.is_correct_option ? <span className="text-[#0F766E]">Đáp án đúng</span> : null}
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </section>

              {trace.answer_revisions.length > 0 ? (
                <details>
                  <summary className="cursor-pointer font-semibold">
                    {`Các lần máy chủ lưu đáp án (${trace.answer_revisions.length})`}
                  </summary>
                  <ul className="mt-2 space-y-1">
                    {trace.answer_revisions.map((r) => (
                      <li key={r.revision} className="flex justify-between gap-3">
                        <span>{savedChoice(r.question_version_id, r.selected_option_ids)}</span>
                        <span className="font-mono-data text-slate-600">{formatWhen(r.committed_at)}</span>
                      </li>
                    ))}
                  </ul>
                </details>
              ) : null}
              {trace.submission ? (
                <p className="text-xs break-all text-slate-600">
                  {"Mã đối chiếu bài nộp: "}
                  <span className="font-mono-data">{trace.submission.snapshot_hash}</span>
                </p>
              ) : null}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
