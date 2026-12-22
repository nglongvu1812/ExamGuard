import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { BarChart3, CheckCheck, CheckCircle2, Download, PencilLine, Printer, Search, Send, UserX } from "lucide-react";
import {
  resultsApi,
  type ExamDetailDTO,
  type RoomMonitoringSnapshotDTO,
  type TeacherResultsOverviewDTO,
  type TeacherStudentGradeRowDTO,
} from "../../../api/client";
import { useConfirm } from "../../../components/ConfirmDialog";
import { errorText } from "../../../lib/errorText";
import { ExamStatusBadge } from "../../../components/ExamStatusBadge";
import { StatusBadge } from "../../../components/StatusBadge";
import { formatWhen } from "../../../lib/examStatus";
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
  "btn btn-plain";
const NEXT =
  "btn btn-navy";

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
          <p className="mt-1.5 flex flex-wrap items-center gap-2 text-sm text-slate-600">
            <ExamStatusBadge status={info?.status ?? exam.status} />
            {exam.start_at ? formatWhen(exam.start_at) : null}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <ExamHousekeeping exam={exam} snapshot={snapshot} run={run} />
          <Link to={`/exams/${encodeURIComponent(examId)}/paper`} className={BUTTON}>
            <Printer aria-hidden="true" />
            Phiếu giấy
          </Link>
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
            <Download aria-hidden="true" />
            Tải Excel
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
          <section className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-blue-200 bg-blue-50 p-5 text-sm text-blue-900">
            <div className="min-w-0 flex-1 basis-80 space-y-0.5">
              {info.status === "PUBLISHED" ? (
                <p className="text-base font-semibold text-blue-950">
                  {info.published_at ? `Đã công bố lúc ${formatWhen(info.published_at)}` : "Đã công bố"}
                </p>
              ) : info.status === "REVIEWED" ? (
                <>
                  <p className="text-base font-semibold text-blue-950">Điểm đã duyệt</p>
                  <p>Bấm công bố thì học sinh mới xem được điểm và đáp án.</p>
                </>
              ) : !graded ? (
                <>
                  <p className="text-base font-semibold text-blue-950">Bài đã thu, chưa chấm</p>
                  <p>Bấm để máy chủ chấm theo đáp án trong đề; học sinh chưa thấy gì.</p>
                </>
              ) : pendingLate > 0 ? (
                <>
                  <p className="text-base font-semibold text-blue-950">{`Còn đáp án đến muộn của ${pendingLate} em chưa xử lý`}</p>
                  <p>Thầy/cô xem ở ngay bên dưới rồi mới duyệt được điểm.</p>
                </>
              ) : (
                <>
                  <p className="text-base font-semibold text-blue-950">Đã chấm xong</p>
                  <p>Thầy/cô xem lại bảng điểm bên dưới rồi duyệt.</p>
                </>
              )}
              {info.unresolved_attempts > 0 ? (
                <p className="font-medium text-amber-800">{`${info.unresolved_attempts} em đã vào phòng nhưng không có bài nộp.`}</p>
              ) : null}
            </div>
            {info.status === "REVIEWED" ? (
              <button type="button" disabled={busy} onClick={() => void publish()} className={NEXT}>
                <Send aria-hidden="true" />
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
                <CheckCircle2 aria-hidden="true" />
                Chấm điểm
              </button>
            ) : (
              <button type="button" disabled={busy || pendingLate > 0} onClick={() => void review()} className={NEXT}>
                <CheckCheck aria-hidden="true" />
                Duyệt điểm
              </button>
            )}
          </section>

          {stats.graded_count > 0 ? <ClassStats stats={stats} /> : null}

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

          <section className="card overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-3 p-5">
              <h2 className="section-title">
                <BarChart3 aria-hidden="true" />
                Bảng điểm
              </h2>
              <div className="flex flex-wrap items-center gap-2">
                <div className="relative">
                  <Search className="absolute top-2.5 left-3 h-4 w-4 text-slate-500" aria-hidden="true" />
                  <input
                    type="search"
                    aria-label="Tìm học sinh"
                    placeholder="Tìm mã hoặc họ tên"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    className="w-60 rounded-lg border border-slate-300 py-2 pr-3 pl-9 text-sm"
                  />
                </div>
                {graded && !editingKey ? (
                  <button type="button" onClick={() => setEditingKey(true)} className={BUTTON}>
                    <PencilLine aria-hidden="true" />
                    Sửa đáp án và chấm lại
                  </button>
                ) : null}
              </div>
            </div>
            <div className="overflow-x-auto">
              <table aria-label="Bảng điểm" className="data-table">
                <thead>
                  <tr>
                    <th>Mã HS</th>
                    <th>Họ tên</th>
                    <th>Bài làm</th>
                    <th>Câu đúng</th>
                    <th>Điểm</th>
                    <th>
                      <span className="sr-only">Thao tác</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((s) => (
                    <tr key={s.student_id}>
                      <td className="font-mono-data text-xs font-semibold whitespace-nowrap">{s.roster_code}</td>
                      <td className="font-medium break-words">{s.full_name}</td>
                      <td>
                        <StatusBadge
                          tone={s.submission_id ? "primary" : "neutral"}
                          label={s.status_label}
                          icon={
                            s.submission_id ? (
                              <Send className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                            ) : (
                              <UserX className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                            )
                          }
                        />
                        {s.regrade_count > 0 ? (
                          <span className="mt-0.5 block text-xs text-slate-600">{`Chấm lại ${s.regrade_count} lần`}</span>
                        ) : null}
                      </td>
                      <td className="font-mono-data">
                        {s.raw_correct !== null ? `${s.raw_correct}/${s.total_questions}` : ""}
                      </td>
                      <td className="font-mono-data text-base font-semibold text-navy">
                        {s.score_10 !== null ? scoreText(s.score_10) : ""}
                      </td>
                      <td className="text-right">
                        <button
                          type="button"
                          aria-label={`Xem bài ${s.full_name}`}
                          onClick={(e) => {
                            openerRef.current = e.currentTarget;
                            setViewing(s);
                          }}
                          className="row-action"
                        >
                          Xem bài
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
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

function ClassStats({ stats }: { stats: TeacherResultsOverviewDTO["stats"] }) {
  const missing = stats.total_students - stats.graded_count;
  const numbers = [
    ["Đã chấm", `${stats.graded_count}/${stats.total_students}`, missing > 0 ? `${missing} em chưa có điểm` : "Đủ cả lớp"],
    ["Điểm trung bình", scoreText(stats.mean_score), `Trung vị ${scoreText(stats.median_score)}`],
    ["Cao nhất", scoreText(stats.max_score), `Thấp nhất ${scoreText(stats.min_score)}`],
  ];
  const bins: [string, number, string][] = [
    ["Từ 8", stats.bins.excellent, "bg-teal"],
    ["6,5 đến dưới 8", stats.bins.good, "bg-navy"],
    ["5 đến dưới 6,5", stats.bins.average, "bg-sky-600"],
    ["Dưới 5", stats.bins.below_average, "bg-amber-600"],
  ];
  const most = Math.max(1, ...bins.map(([, n]) => n));
  return (
    <section
      aria-label="Số liệu của lớp"
      className="grid gap-4 sm:grid-cols-3 min-[73.75rem]:grid-cols-[1fr_1fr_1fr_minmax(0,1.7fr)]"
    >
      {numbers.map(([label, value, note]) => (
        <div key={label} className="card p-4">
          <p className="text-sm text-slate-600">{label}</p>
          <p className="font-mono-data mt-1.5 text-3xl font-semibold text-navy">{value}</p>
          <p className="mt-1.5 text-sm text-slate-600">{note}</p>
        </div>
      ))}
      <div className="card p-4 sm:col-span-3 min-[73.75rem]:col-span-1">
        <p className="text-sm text-slate-600">Phổ điểm (số em)</p>
        <ul className="mt-2 space-y-1.5 text-xs">
          {bins.map(([label, n, colour]) => (
            <li key={label} className="grid grid-cols-[92px_minmax(0,1fr)_24px] items-center gap-2">
              <span>{label}</span>
              <span className={`h-2.5 rounded-sm ${colour}`} style={{ width: `${(100 * n) / most}%` }} aria-hidden="true" />
              <span className="font-mono-data text-right font-semibold">{n}</span>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
