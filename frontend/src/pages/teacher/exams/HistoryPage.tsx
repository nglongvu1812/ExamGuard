import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { BarChart3 } from "lucide-react";
import { examApi, rosterApi, type ExamDetailDTO } from "../../../api/client";
import { ExamStatusBadge } from "../../../components/ExamStatusBadge";
import { errorText } from "../../../lib/errorText";
import { formatWhen, isUnfinished } from "../../../lib/examStatus";

const POLL_MS = 5_000;

interface Loaded {
  exams: ExamDetailDTO[];
  classNames: Map<string, string>;
}

/** Every finished exam, and the way back into its results. */
export function HistoryPage() {
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [showArchived, setShowArchived] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (): Promise<Loaded> => {
    const [exams, classes] = await Promise.all([examApi.listExams(showArchived), rosterApi.listClasses(true)]);
    return {
      exams: exams.filter((e) => e.archived_at || !isUnfinished(e.status)),
      classNames: new Map(classes.map((c) => [c.id, c.name])),
    };
  }, [showArchived]);

  useEffect(() => {
    let live = true;
    const tick = () =>
      load()
        .then((next) => {
          if (live) setLoaded(next);
        })
        .catch(() => undefined); // Keep the last list on screen; the frame already says when the server is away.
    void tick();
    const timer = window.setInterval(() => void tick(), POLL_MS);
    return () => {
      live = false;
      window.clearInterval(timer);
    };
  }, [load]);

  const restore = async (exam: ExamDetailDTO) => {
    try {
      setError(null);
      await examApi.restoreExam(exam.exam_id);
      setLoaded(await load());
    } catch (err) {
      setError(errorText(err));
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Lịch sử & Kết quả</h1>
        <p className="mt-1 text-sm text-slate-600">Mở một buổi để chấm, duyệt, công bố điểm hoặc tải bảng điểm.</p>
      </div>

      {error ? (
        <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
          {error}
        </p>
      ) : null}

      <section className="card overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 p-5">
          <h2 className="section-title">
            <BarChart3 aria-hidden="true" />
            Buổi thi đã xong
          </h2>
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
        {!loaded ? (
          <p className="px-5 pb-5 text-sm text-slate-600">Đang tải danh sách buổi thi…</p>
        ) : loaded.exams.length === 0 ? (
          <p className="px-5 pb-5 text-sm text-slate-600">Chưa có buổi thi nào đã xong.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Buổi thi</th>
                  <th>Lớp</th>
                  <th>Bắt đầu lúc</th>
                  <th>Kết quả</th>
                  <th>
                    <span className="sr-only">Thao tác</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {loaded.exams.map((e) => (
                  <tr key={e.exam_id}>
                    <td className="font-medium">
                      <span className="break-words">{e.title}</span>
                      {e.archived_at ? <span className="ml-2 font-normal text-slate-500">(đã ẩn)</span> : null}
                    </td>
                    <td>{loaded.classNames.get(e.classroom_id) ?? "đã xóa"}</td>
                    <td className="font-mono-data text-xs whitespace-nowrap">
                      {e.start_at ? formatWhen(e.start_at) : "Chưa thi"}
                    </td>
                    <td className="whitespace-nowrap">
                      <ExamStatusBadge status={e.status} />
                    </td>
                    <td className="text-right whitespace-nowrap">
                      {e.archived_at ? (
                        <button
                          type="button"
                          aria-label={`Khôi phục ${e.title}`}
                          onClick={() => void restore(e)}
                          className="row-action mr-4"
                        >
                          Khôi phục
                        </button>
                      ) : null}
                      <Link to={`/exams/${e.exam_id}`} aria-label={`Mở ${e.title}`} className="row-action">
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
