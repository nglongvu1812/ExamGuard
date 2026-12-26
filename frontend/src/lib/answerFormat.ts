/** Answers are lists of texts for every kind of question; see backend/app/services/answer_format.py. */
export type QuestionType = "single_choice" | "true_false" | "short_answer";

export const KIND_LABEL: Record<QuestionType, string> = {
  single_choice: "Chọn một phương án",
  true_false: "Đúng/sai từng ý",
  short_answer: "Trả lời ngắn",
};

type Option = { option_id: string; label?: string; display_label?: string; seen_label?: string };

const labelOf = (o: Option) => o.seen_label ?? o.display_label ?? o.label ?? "";

/** What an answer or a key says about one statement; null when it says nothing. */
export function statementValue(answer: readonly string[], optionId: string): boolean | null {
  if (answer.includes(`${optionId}:true`)) return true;
  return answer.includes(`${optionId}:false`) ? false : null;
}

export function withStatement(options: Option[], answer: readonly string[], optionId: string, value: boolean): string[] {
  return options.flatMap(({ option_id: id }) => {
    const now = id === optionId ? value : statementValue(answer, id);
    return now === null ? [] : [`${id}:${now}`];
  });
}

export const isAnswered = (kind: QuestionType, optionCount: number, answer: readonly string[]): boolean =>
  kind === "true_false" ? answer.length === optionCount : answer.length > 0;

export const isWholeKey = (kind: QuestionType, optionCount: number, key: readonly string[]): boolean =>
  key.length > 0 && isAnswered(kind, optionCount, key);

export const sameAnswers = (a: readonly string[], b: readonly string[]): boolean =>
  a.length === b.length && a.every((x) => b.includes(x));

/** "a) Đúng, b) Sai", "1,5 hoặc 3/2" or "B"; empty when nothing was answered. */
export function answerText(kind: QuestionType, options: Option[], answer: readonly string[]): string {
  if (kind === "short_answer") return answer.join(" hoặc ");
  if (kind === "single_choice")
    return options.filter((o) => answer.includes(o.option_id)).map(labelOf).join(", ");
  return options
    .flatMap((o) => {
      const value = statementValue(answer, o.option_id);
      return value === null ? [] : [`${labelOf(o)}) ${value ? "Đúng" : "Sai"}`];
    })
    .join(", ");
}
