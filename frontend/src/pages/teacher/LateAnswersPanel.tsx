import { useState } from "react";
import type {
  ExamQuestionKeyDTO,
  LateAnswerGroupDTO,
  TeacherResultsOverviewDTO,
} from "../../api/client";
import { RichContentBlocks } from "../../components/RichContentBlocks";
import { answerText } from "../../lib/answerFormat";

interface LateAnswersPanelProps {
  overview: TeacherResultsOverviewDTO;
  busy?: boolean;
  onDecide: (attemptId: string, accept: boolean, reason: string) => void;
}

function clock(iso: string): string {
  return new Date(iso).toLocaleTimeString("vi-VN", { hour12: false });
}

/** Answers that arrived after time was up, next to what the submission already holds. */
export function LateAnswersPanel({ overview, busy = false, onDecide }: LateAnswersPanelProps) {
  if (overview.late_answers.length === 0) return null;
  const waiting = overview.late_answers.some((g) => g.decision === "PENDING");
  return (
    <section
      className={`rounded-xl border bg-white p-5 space-y-4 ${waiting ? "border-amber-300" : "border-slate-200"}`}
    >
      <div>
        <h2 className="text-base font-semibold text-slate-900">Đáp án đến muộn</h2>
        <p className="mt-1 text-sm text-slate-700">
          Các đáp án này tới máy sau khi hết giờ hoặc sau khi đóng phòng. Chúng chỉ được tính điểm nếu
          thầy/cô nhận.
        </p>
        <p className="mt-1 text-xs text-slate-600">
          Giờ trên điện thoại chỉ để tham khảo vì học sinh chỉnh được.
        </p>
      </div>
      {overview.late_answers.map((group) => (
        <LateAnswerGroup
          key={`${group.attempt_id}:${group.decision}`}
          group={group}
          questions={overview.questions}
          busy={busy}
          onDecide={onDecide}
        />
      ))}
    </section>
  );
}

function LateAnswerGroup({
  group,
  questions,
  busy,
  onDecide,
}: {
  group: LateAnswerGroupDTO;
  questions: ExamQuestionKeyDTO[];
  busy: boolean;
  onDecide: LateAnswersPanelProps["onDecide"];
}) {
  const [reason, setReason] = useState("");
  const name = `${group.roster_code} ${group.full_name}`;
  const reasonId = `late-reason-${group.attempt_id}`;
  const clean = reason.trim();
  const cannotDecide = busy || clean.length < 3;

  return (
    <fieldset aria-label={name} className="rounded-lg border border-slate-200 p-4 space-y-3">
      <p className="text-sm font-bold text-slate-900">{name}</p>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="border-b border-slate-200 text-xs text-slate-600">
              <th className="py-1.5 pr-4">Câu</th>
              <th className="py-1.5 pr-4">Trong bài nộp</th>
              <th className="py-1.5 pr-4">Đến muộn</th>
              <th className="py-1.5 pr-4">Máy chủ nhận lúc</th>
              <th className="py-1.5">Giờ trên điện thoại</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {group.items.map((item) => {
              const question = questions.find(
                (q) => q.question_version_id === item.question_version_id
              );
              return (
                <tr key={item.question_version_id}>
                  <td className="py-2 pr-4">{item.position}</td>
                  <td className="py-2 pr-4">
                    <Choice question={question} optionIds={item.previous_option_ids} />
                  </td>
                  <td className="py-2 pr-4 font-semibold">
                    <Choice question={question} optionIds={item.selected_option_ids} />
                  </td>
                  <td className="py-2 pr-4">{clock(item.received_at)}</td>
                  <td className="py-2 text-slate-600">
                    {item.client_timestamp ? clock(item.client_timestamp) : "Không rõ"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {group.decision === "PENDING" ? (
        <div className="flex flex-wrap items-end gap-2">
          <div className="min-w-[220px] flex-1">
            <label htmlFor={reasonId} className="block text-xs font-medium text-slate-700">
              Lý do
            </label>
            <input
              id={reasonId}
              type="text"
              maxLength={300}
              placeholder="Ví dụ: Mất Wi-Fi cuối giờ"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            />
          </div>
          <button
            type="button"
            disabled={cannotDecide}
            onClick={() => onDecide(group.attempt_id, true, clean)}
            className="btn btn-teal"
          >
            Nhận đáp án
          </button>
          <button
            type="button"
            disabled={cannotDecide}
            onClick={() => onDecide(group.attempt_id, false, clean)}
            className="btn btn-plain"
          >
            Không nhận
          </button>
        </div>
      ) : (
        <p className="text-sm text-slate-800">
          {`${group.decision === "ACCEPTED" ? "Đã nhận" : "Không nhận"}: ${group.decision_reason ?? ""}`}
        </p>
      )}
    </fieldset>
  );
}

function Choice({
  question,
  optionIds,
}: {
  question: ExamQuestionKeyDTO | undefined;
  optionIds: string[];
}) {
  if (question && question.question_type !== "single_choice" && optionIds.length > 0)
    return answerText(question.question_type, question.options, optionIds);
  const chosen = question?.options.filter((o) => optionIds.includes(o.option_id)) ?? [];
  if (chosen.length === 0) return <span className="text-slate-500">Chưa trả lời</span>;
  return (
    <>
      {chosen.map((option) => (
        <RichContentBlocks key={option.option_id} blocks={option.blocks} />
      ))}
    </>
  );
}
