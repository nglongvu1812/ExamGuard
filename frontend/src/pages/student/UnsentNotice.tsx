import type { QueueSnapshot } from "../../lib/answerQueue";

/** What became of the answers that had not been saved yet when the exam ended. */
export function UnsentNotice({ queue }: { queue: QueueSnapshot }) {
  const waiting = new Set(queue.items.map((item) => item.question_version_id)).size;
  const results = Object.values(queue.status);
  const late = results.filter((status) => status === "late").length;
  const refused = results.filter((status) => status === "refused").length;
  if (waiting + late + refused === 0) return null;

  return (
    <div
      role="status"
      className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-left text-sm text-amber-950 space-y-1"
    >
      {waiting > 0 ? <p>{`Còn ${waiting} câu chưa gửi được. Máy đang tự thử lại.`}</p> : null}
      {waiting > 0 && queue.holdReason ? <p className="text-xs">{queue.holdReason}</p> : null}
      {late > 0 ? (
        <p>{`${late} câu đến sau khi hết giờ. Giáo viên sẽ xem và quyết định.`}</p>
      ) : null}
      {refused > 0 ? (
        <p>{`Máy chủ không nhận ${refused} câu. ${queue.refusedReason ?? "Em hãy báo giáo viên."}`}</p>
      ) : null}
    </div>
  );
}
