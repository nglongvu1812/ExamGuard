import { useCallback, useEffect, useRef, useState } from "react";
import {
  resultsApi,
  type ExamDetailDTO,
  type RoomMonitoringSnapshotDTO,
  type TeacherResultsOverviewDTO,
  type TeacherStudentGradeRowDTO,
} from "../../../api/client";
import { useConfirm } from "../../../components/ConfirmDialog";
import { errorText } from "../../../lib/errorText";
import { examStatusLabel, formatWhen } from "../../../lib/examStatus";
import { foldName } from "../../../lib/foldName";
import { saveBlob } from "../../../lib/saveBlob";
import { LateAnswersPanel } from "../LateAnswersPanel";
import { AnswerKeyEditor } from "./AnswerKeyEditor";
import { ExamHousekeeping } from "./ExamHousekeeping";
import { scoreText } from "./scoreText";
import { StudentTraceDrawer } from "./StudentTraceDrawer";
import type { Room } from "./useRoom";

/** Phones that were offline keep sending answers for a while after the room closes. */
const POLL_MS = 10_000;

interface ResultsViewProps {
  exam: ExamDetailDTO;
  snapshot: RoomMonitoringSnapshotDTO;
  /** Exam name and class. */
  heading: string;
  run: Room["run"];
}

const BUTTON =
  "rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold hover:bg-slate-50 disabled:opacity-50";
const NEXT =
  "rounded-lg bg-[#0F766E] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[#0c5f59] disabled:opacity-60";

/** From collected papers to published marks, one step at a time. */
export function ResultsView({ exam, snapshot, heading, run }: ResultsViewProps) {
  const confirm = useConfirm();
  const examId = exam.exam_id;
  const [overview, setOverview] = useState<TeacherResultsOverviewDTO | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [editingKey, setEditingKey] = useState(false);
  const [query, setQuery] = useState("");
  const [viewing, setViewing] = useState<TeacherStudentGradeRowDTO | null>(null);
  const openerRef = useRef<HTMLElement | null>(null);

  // An answer asked for before an action must not replace the one asked for after it.
  const asked = useRef(0);
  const load = useCallback(async () => {
    const turn = ++asked.current;
    try {
      const next = await resultsApi.getExamResults(examId);
      if (turn !== asked.current) return;
      setOverview(next);
      setLoadError(null);
    } catch (err) {
      if (turn === asked.current) setLoadError(errorText(err));
    }
  }, [examId]);

  useEffect(() => {
    void load();
    const timer = window.setInterval(() => void load(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [load, exam.status]);

  const act: Room["run"] = async (action, done) => {
    setBusy(true);
    try {
      const ok = await run(action, done);
      await load();
      return ok;
    } finally {
      setBusy(false);
    }
  };

  const review = async () => {
    const ok = await confirm({
      title: "Duyệt điểm",
      message: "Thầy/cô đã xem đáp án và điểm của cả lớp. Sau bước này không nhận thêm đáp án đến muộn nữa. Học sinh vẫn chưa thấy điểm.",
      confirmLabel: "Duyệt điểm",
    });
    if (ok) await act(() => resultsApi.reviewExam(examId, "Giáo viên đã xem và duyệt điểm"), "Đã duyệt điểm. Học sinh chưa thấy gì cho tới khi công bố.");
  };

  const publish = async () => {
    const ok = await confirm({
      title: "Công bố",
      message: "Học sinh xem được điểm và đáp án đúng ngay trên máy của mình.\nKhông thu hồi được sau khi công bố.",
      confirmLabel: "Công bố",
      danger: true,
    });
    if (ok) await act(() => resultsApi.publishExam(examId), (r) => `Đã công bố điểm cho ${r.receipts_issued} em.`);
  };

  const regrade = async (reason: string, changed: Record<string, string[]>) => {
    const count = Object.keys(changed).length;
    const published = overview?.exam.status === "PUBLISHED";
    const ok = await confirm({
      title: "Chấm lại",
      message: [
        count > 0 ? `Đổi đáp án của ${count} câu rồi chấm lại cả lớp.` : "Chấm lại cả lớp, giữ nguyên đáp án.",
        published ? "Điểm đã công bố: học sinh sẽ thấy điểm mới và biên nhận mới." : "",
        "Điểm cũ vẫn được giữ để đối chiếu.",
      ]
        .filter(Boolean)
        .join("\n"),
      confirmLabel: "Chấm lại",
    });
    if (!ok) return;
    const done = await act(
      () => resultsApi.gradeOrRegrade(examId, { reason, ...(count > 0 ? { updated_keys: changed } : {}) }),
      (r) => `Đã chấm lại ${r.scored_count} bài.`
    );
    if (done) setEditingKey(false);
  };

  const info = overview?.exam;
  const graded = (overview?.grade_runs.length ?? 0) > 0;
  const pendingLate = info?.pending_late_count ?? 0;
  const stats = overview?.stats;
  const folded = foldName(query);
  const rows =
    overview?.students.filter((s) => foldName(`${s.full_name} ${s.roster_code}`).includes(folded)) ?? [];

  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-2xl font-bold tracking-tight break-words">{heading}</h1>
          <p className="mt-1 text-slate-600">{examStatusLabel(info?.status ?? exam.status)}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <ExamHousekeeping exam={exam} snapshot={snapshot} run={run} />
          <button
            type="button"
            disabled={busy || !graded}
            onClick={() =>
              void act(async () => {
                const { blob, filename } = await resultsApi.downloadExcel(examId);
                saveBlob(blob, filename ?? "bang_diem.xlsx");
              }, "Đã tải bảng điểm Excel.")
            }
            className={BUTTON}
          >
            Tải bảng điểm Excel
          </button>
        </div>
      </div>

      {loadError ? (
        <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
          <span>{loadError}</span>
          <button type="button" onClick={() => void load()} className="font-semibold underline">
            Tải lại
          </button>
        </div>
      ) : null}

      {!overview || !info || !stats ? (
        loadError ? null : <p className="text-sm text-slate-600">Đang tải kết quả…</p>
      ) : (
        <>
          <section className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-5">
            <div className="min-w-0 flex-1 basis-80 space-y-1">
              {info.status === "PUBLISHED" ? (
                <p className="font-semibold">
                  {info.published_at ? `Đã công bố lúc ${formatWhen(info.published_at)}` : "Đã công bố"}
                </p>
              ) : info.status === "REVIEWED" ? (
                <p>Điểm đã duyệt. Bấm công bố thì học sinh mới xem được điểm và đáp án.</p>
              ) : !graded ? (
                <p>Đã thu bài. Bấm để máy chủ chấm theo đáp án trong đề; học sinh chưa thấy gì.</p>
              ) : pendingLate > 0 ? (
                <p>{`Còn đáp án đến muộn của ${pendingLate} em chưa xử lý. Thầy/cô xem ở ngay bên dưới rồi mới duyệt được điểm.`}</p>
              ) : (
                <p>Đã chấm xong. Thầy/cô xem lại bảng điểm bên dưới rồi duyệt.</p>
              )}
              {info.unresolved_attempts > 0 ? (
                <p className="text-sm text-[#92400E]">{`${info.unresolved_attempts} em đã vào phòng nhưng không có bài nộp.`}</p>
              ) : null}
            </div>
            {info.status === "REVIEWED" ? (
              <button type="button" disabled={busy} onClick={() => void publish()} className={NEXT}>
                Công bố
              </button>
            ) : info.status !== "CLOSED" ? null : !graded ? (
              <button
                type="button"
                disabled={busy}
                onClick={() =>
                  void act(
                    () => resultsApi.gradeOrRegrade(examId, { reason: "Chấm điểm toàn bộ bài nộp" }),
                    (r) => `Đã chấm ${r.scored_count} bài.`
                  )
                }
                className={NEXT}
              >
                Chấm điểm
              </button>
            ) : (
              <button type="button" disabled={busy || pendingLate > 0} onClick={() => void review()} className={NEXT}>
                Duyệt điểm
              </button>
            )}
          </section>

          <LateAnswersPanel
            overview={overview}
            busy={busy}
            onDecide={(attemptId, accept, reason) => {
              const shown = overview.late_answers.find((g) => g.attempt_id === attemptId && g.decision === "PENDING");
              void act(
                () =>
                  resultsApi.decideLateAnswers(
                    examId,
                    attemptId,
                    accept,
                    reason,
                    shown?.items.map((item) => item.late_answer_id) ?? []
                  ),
                accept
                  ? "Đã nhận đáp án đến muộn và chấm lại bài của em này. Bài nộp gốc vẫn được giữ nguyên."
                  : "Đã ghi nhận: không tính đáp án đến muộn của em này."
              );
            }}
          />

          {editingKey ? (
            <AnswerKeyEditor
              questions={overview.questions}
              busy={busy}
              onRegrade={(reason, changed) => void regrade(reason, changed)}
              onCancel={() => setEditingKey(false)}
            />
          ) : null}

          <section className="rounded-xl border border-slate-200 bg-white p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="font-semibold">Bảng điểm</h2>
              <div className="flex flex-wrap items-center gap-2">
                <input
                  type="search"
                  aria-label="Tìm học sinh"
                  placeholder="Tìm tên hoặc mã"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  className="w-52 rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
                {graded && !editingKey ? (
                  <button type="button" onClick={() => setEditingKey(true)} className={BUTTON}>
                    Sửa đáp án và chấm lại
                  </button>
                ) : null}
              </div>
            </div>
            {stats.graded_count > 0 ? (
              <p className="mt-3 text-sm text-slate-700">
                {`Đã chấm ${stats.graded_count} trên ${stats.total_students} em. Trung bình ${scoreText(stats.mean_score)}, trung vị ${scoreText(stats.median_score)}, cao nhất ${scoreText(stats.max_score)}, thấp nhất ${scoreText(stats.min_score)}.`}
                <br />
                {`Từ 8 điểm: ${stats.bins.excellent} em. Từ 6,5 đến dưới 8: ${stats.bins.good} em. Từ 5 đến dưới 6,5: ${stats.bins.average} em. Dưới 5: ${stats.bins.below_average} em.`}
              </p>
            ) : null}
            <table aria-label="Bảng điểm" className="mt-3 w-full text-left text-sm">
              <thead>
                <tr className="text-slate-600">
                  <th className="py-2 pr-3 font-semibold">Họ tên</th>
                  <th className="py-2 pr-3 font-semibold">Bài làm</th>
                  <th className="py-2 pr-3 font-semibold">Câu đúng</th>
                  <th className="py-2 pr-3 font-semibold">Điểm</th>
                  <th className="py-2">
                    <span className="sr-only">Thao tác</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.map((s) => (
                  <tr key={s.student_id} className="border-t border-slate-200">
                    <td className="py-2.5 pr-3">
                      <span className="font-medium break-words">{s.full_name}</span>{" "}
                      <span className="font-mono-data text-xs text-slate-500">{s.roster_code}</span>
                    </td>
                    <td className="py-2.5 pr-3">
                      {s.status_label}
                      {s.regrade_count > 0 ? (
                        <span className="block text-slate-600">{`Chấm lại ${s.regrade_count} lần`}</span>
                      ) : null}
                    </td>
                    <td className="font-mono-data py-2.5 pr-3">
                      {s.raw_correct !== null ? `${s.raw_correct}/${s.total_questions}` : ""}
                    </td>
                    <td className="font-mono-data py-2.5 pr-3 font-semibold">
                      {s.score_10 !== null ? scoreText(s.score_10) : ""}
                    </td>
                    <td className="py-2.5 text-right">
                      <button
                        type="button"
                        aria-label={`Xem bài ${s.full_name}`}
                        onClick={(e) => {
                          openerRef.current = e.currentTarget;
                          setViewing(s);
                        }}
                        className="px-1 font-semibold text-[#1E3A5F] underline"
                      >
                        Xem bài
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </>
      )}

      {viewing ? (
        <StudentTraceDrawer
          examId={examId}
          student={viewing}
          onClose={() => {
            setViewing(null);
            openerRef.current?.focus();
          }}
        />
      ) : null}
    </>
  );
}
