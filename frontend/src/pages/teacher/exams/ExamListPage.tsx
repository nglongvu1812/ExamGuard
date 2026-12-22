import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Check, FilePlus2 } from "lucide-react";
import { examApi, questionSetApi, rosterApi, type ExamDetailDTO } from "../../../api/client";
import { errorText } from "../../../lib/errorText";
import { examStatusLabel, formatWhen } from "../../../lib/examStatus";

const POLL_MS = 5_000;
const NOT_DONE = ["DRAFT", "READY", "WAITING", "RUNNING"];

/** Opening the app goes straight to an unfinished exam, but only once per launch. */
export const firstVisit = { pending: true };

interface Loaded {
  exams: ExamDetailDTO[];
  classNames: Map<string, string>;
  hasClass: boolean;
  hasSet: boolean;
}

function stateLine(exam: ExamDetailDTO): string {
  const label = examStatusLabel(exam.status, exam.is_paused);
  if (exam.status !== "RUNNING") return label;
  if (exam.remaining_s <= 0) return "Đã hết giờ, chưa đóng phòng";
  return `${label}, còn ${Math.ceil(exam.remaining_s / 60)} phút`;
}

export function ExamListPage() {
  const navigate = useNavigate();
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [showArchived, setShowArchived] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (): Promise<Loaded> => {
    const [exams, classes, sets] = await Promise.all([
      examApi.listExams(showArchived),
      rosterApi.listClasses(true),
      questionSetApi.list(),
    ]);
    return {
      exams,
      classNames: new Map(classes.map((c) => [c.id, c.name])),
      hasClass: classes.some((c) => !c.archived),
      hasSet: sets.some((s) => s.question_count > 0),
    };
  }, [showArchived]);

  useEffect(() => {
    let live = true;
    const tick = async () => {
      try {
        const next = await load();
        if (!live) return;
        const unfinished = next.exams.find(
          (e) => !e.archived_at && (e.status === "RUNNING" || e.status === "WAITING")
        );
        if (firstVisit.pending && unfinished) navigate(`/exams/${unfinished.exam_id}`);
        firstVisit.pending = false;
        setLoaded(next);
      } catch {
        // Keep the last list on screen; the frame already says when the server is away.
      }
    };
    void tick();
    const timer = window.setInterval(() => void tick(), POLL_MS);
    return () => {
      live = false;
      window.clearInterval(timer);
    };
  }, [load, navigate]);

  const restore = async (exam: ExamDetailDTO) => {
    try {
      setError(null);
      await examApi.restoreExam(exam.exam_id);
      setLoaded(await load());
    } catch (err) {
      setError(errorText(err));
    }
  };

  if (!loaded) return <p className="text-sm text-slate-600">Đang tải danh sách buổi thi…</p>;

  const { exams, classNames, hasClass, hasSet } = loaded;
  const ready = hasClass && hasSet;
  const open = exams.filter((e) => NOT_DONE.includes(e.status) && !e.archived_at);
  const finished = exams.filter((e) => !open.includes(e));
  const className = (e: ExamDetailDTO) => classNames.get(e.classroom_id) ?? "đã xóa";

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-bold tracking-tight">Buổi thi</h1>
        {ready ? (
          <Link
            to="/exams/new"
            className="inline-flex items-center gap-2 rounded-lg bg-[#0F766E] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#0c5f59]"
          >
            <FilePlus2 className="h-4 w-4" aria-hidden="true" />
            Tạo buổi thi
          </Link>
        ) : null}
      </div>

      {error ? (
        <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
          {error}
        </p>
      ) : null}

      {ready ? null : <FirstSteps hasClass={hasClass} hasSet={hasSet} />}

      {open.length > 0 ? (
        <section aria-label="Đang mở" className="space-y-3">
          {open.map((e) => (
            <div
              key={e.exam_id}
              className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-[#0F766E] bg-white p-5"
            >
              <div className="min-w-0">
                <h2 className="text-lg font-semibold break-words">{`${e.title}, lớp ${className(e)}`}</h2>
                <p className="mt-0.5 text-sm text-slate-600">{stateLine(e)}</p>
              </div>
              <Link
                to={`/exams/${e.exam_id}`}
                className="rounded-lg bg-[#0F766E] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#0c5f59]"
              >
                Vào phòng
              </Link>
            </div>
          ))}
        </section>
      ) : null}

      <section aria-label="Đã xong" className="rounded-xl border border-slate-200 bg-white p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-semibold">Đã xong</h2>
          <label className="flex items-center gap-2 text-sm text-slate-600">
            <input
              type="checkbox"
              checked={showArchived}
              onChange={(e) => setShowArchived(e.target.checked)}
              className="h-4 w-4"
            />
            Hiện buổi thi đã ẩn
          </label>
        </div>
        {finished.length === 0 ? (
          <p className="mt-3 text-sm text-slate-600">Chưa có buổi thi nào đã xong.</p>
        ) : (
          <div className="mt-2 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="text-slate-600">
                  <th className="py-2 pr-4 font-semibold">Buổi thi</th>
                  <th className="py-2 pr-4 font-semibold">Lớp</th>
                  <th className="py-2 pr-4 font-semibold">Bắt đầu lúc</th>
                  <th className="py-2 pr-4 font-semibold">Kết quả</th>
                  <th className="py-2">
                    <span className="sr-only">Thao tác</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {finished.map((e) => (
                  <tr key={e.exam_id} className="border-t border-slate-200">
                    <td className="py-3 pr-4 font-medium">
                      <span className="break-words">{e.title}</span>
                      {e.archived_at ? <span className="ml-2 font-normal text-slate-500">(đã ẩn)</span> : null}
                    </td>
                    <td className="py-3 pr-4">{className(e)}</td>
                    <td className="py-3 pr-4 whitespace-nowrap">{e.start_at ? formatWhen(e.start_at) : "Chưa thi"}</td>
                    <td className="py-3 pr-4">{examStatusLabel(e.status)}</td>
                    <td className="py-3 text-right whitespace-nowrap">
                      {e.archived_at ? (
                        <button
                          type="button"
                          aria-label={`Khôi phục ${e.title}`}
                          onClick={() => void restore(e)}
                          className="mr-4 font-semibold text-[#1E3A5F] underline"
                        >
                          Khôi phục
                        </button>
                      ) : null}
                      <Link
                        to={`/exams/${e.exam_id}`}
                        aria-label={`Mở ${e.title}`}
                        className="font-semibold text-[#1E3A5F] underline"
                      >
                        Mở
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

function FirstSteps({ hasClass, hasSet }: { hasClass: boolean; hasSet: boolean }) {
  const steps = [
    { done: hasClass, doneText: "Đã có danh sách lớp", to: "/classes", label: "Nhập danh sách lớp", hint: "Tệp Excel hoặc CSV có mã và họ tên học sinh." },
    { done: hasSet, doneText: "Đã có đề", to: "/sets", label: "Nhập đề", hint: "Tệp Word, PDF hoặc Excel. Thầy/cô xem lại từng câu trước khi dùng." },
  ];
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5">
      <h2 className="text-lg font-semibold">Trước buổi thi đầu tiên</h2>
      <ol aria-label="Ba việc để có buổi thi đầu tiên" className="mt-3 divide-y divide-slate-200">
        {steps.map((s) => (
          <li key={s.to} className="py-3">
            {s.done ? (
              <p className="flex items-center gap-2 font-medium text-[#15803D]">
                <Check className="h-4 w-4" aria-hidden="true" />
                <span>{s.doneText}</span>
              </p>
            ) : (
              <>
                <Link to={s.to} className="font-semibold text-[#1E3A5F] underline">
                  {s.label}
                </Link>
                <p className="mt-0.5 text-sm text-slate-600">{s.hint}</p>
              </>
            )}
          </li>
        ))}
        <li className="py-3">
          <p className="font-medium text-slate-600">Tạo buổi thi</p>
          <p className="mt-0.5 text-sm text-slate-600">Nút tạo hiện ra khi đã có lớp và đề.</p>
        </li>
      </ol>
    </section>
  );
}
