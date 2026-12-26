import { useCallback, useEffect, useState, type ChangeEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Archive, BookOpen, FileUp } from "lucide-react";
import { questionApi, questionSetApi, type QuestionSetDTO } from "../../../api/client";
import { StatusBadge } from "../../../components/StatusBadge";
import { errorText } from "../../../lib/errorText";
import { formatWhen } from "../../../lib/examStatus";

const EXCEL_KINDS = [
  ["auto", "Tự nhận ra"],
  ["vn_standard", "Tên cột tiếng Việt"],
  ["english_bank", "Tên cột tiếng Anh"],
  ["positional_abcd", "Câu hỏi rồi A, B, C, D theo thứ tự cột"],
] as const;

/** Every Đề, and the way in for a new one: a file. */
export function SetListPage() {
  const navigate = useNavigate();
  const [sets, setSets] = useState<QuestionSetDTO[] | null>(null);
  const [showArchived, setShowArchived] = useState(false);
  const [excelKind, setExcelKind] = useState("auto");
  const [reading, setReading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setSets(await questionSetApi.list(showArchived));
    } catch (err) {
      setError(errorText(err));
    }
  }, [showArchived]);

  useEffect(() => void load(), [load]);

  const importFile = async (e: ChangeEvent<HTMLInputElement>) => {
    const input = e.target;
    const file = input.files?.[0];
    if (!file) return;
    setReading(true);
    setError(null);
    setNotice(null);
    try {
      const job = await questionApi.importFile(file, excelKind);
      const exams = job.summary.exams_in_file ?? 1;
      if (exams > 1) {
        await load();
        setNotice(`Tệp này có ${exams} đề, đã tách thành ${exams} mục trong danh sách. Mở từng đề để xem và duyệt câu.`);
      } else if (job.question_set_id) navigate(`/sets/${job.question_set_id}`);
      else
        setError(
          "Không tìm thấy câu hỏi nào trong tệp. Tệp Word và PDF cần có chữ “Câu 1”, “Câu 2” ở đầu mỗi câu. Nếu là bản quét, hãy quét lại cho rõ và thẳng. Với tệp Excel, thử chọn cách xếp cột khác."
        );
    } catch (err) {
      setError(errorText(err));
    } finally {
      setReading(false);
      input.value = ""; // so the same file can be chosen again after it is fixed
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Ngân hàng đề</h1>
          <p className="mt-1 text-sm text-slate-600">
            Mỗi đề trong tệp Word, PDF hoặc Excel thành một mục, giữ nguyên hình ảnh, bảng và công thức.
          </p>
        </div>
        <div className="flex flex-col items-end gap-2">
          <label className="btn btn-navy">
            <FileUp aria-hidden="true" />
            <span>{reading ? "Đang đọc tệp…" : "Nhập đề từ tệp"}</span>
            <input
              type="file"
              accept=".docx,.pdf,.xlsx"
              aria-label="Nhập đề từ tệp"
              disabled={reading}
              onChange={(e) => void importFile(e)}
              className="sr-only"
            />
          </label>
          <details className="text-sm">
            <summary className="cursor-pointer text-slate-600">Tùy chọn cho tệp Excel</summary>
            <label className="mt-1 block">
              Cách xếp cột{" "}
              <select
                value={excelKind}
                onChange={(e) => setExcelKind(e.target.value)}
                className="rounded-lg border border-slate-300 bg-white px-2 py-1.5"
              >
                {EXCEL_KINDS.map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
          </details>
        </div>
      </div>

      {error ? (
        <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
          {error}
        </p>
      ) : null}

      {notice ? (
        <p role="status" className="rounded-lg border border-emerald-300 bg-emerald-50 p-3 text-sm text-emerald-900">
          {notice}
        </p>
      ) : null}

      <section className="card overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 p-5">
          <h2 className="section-title">
            <BookOpen aria-hidden="true" />
            {sets && sets.length > 0 ? `${sets.length} đề` : "Danh sách đề"}
          </h2>
          <label className="flex items-center gap-2 text-sm text-slate-600">
            <input type="checkbox" checked={showArchived} onChange={(e) => setShowArchived(e.target.checked)} />
            Hiện đề đã ẩn
          </label>
        </div>
        {sets === null ? (
          error ? null : <p className="px-5 pb-5 text-sm text-slate-600">Đang tải…</p>
        ) : sets.length === 0 ? (
          <p className="px-5 pb-5 text-sm text-slate-600">Chưa có đề nào.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Tên đề</th>
                  <th>Số câu</th>
                  <th>Tình trạng</th>
                  <th>Nhập lúc</th>
                  <th>
                    <span className="sr-only">Thao tác</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {sets.map((s) => (
                  <tr key={s.id}>
                    <td>
                      <span className="flex items-center gap-3">
                        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-navy">
                          <BookOpen className="h-4 w-4" aria-hidden="true" />
                        </span>
                        <Link to={`/sets/${s.id}`} className="min-w-0 font-medium break-words hover:underline">
                          {s.title}
                        </Link>
                      </span>
                    </td>
                    <td className="font-mono-data">{s.question_count}</td>
                    <td className="whitespace-nowrap">
                      <SetBadge set={s} />
                    </td>
                    <td className="font-mono-data text-xs whitespace-nowrap">{formatWhen(s.created_at)}</td>
                    <td className="text-right">
                      <Link
                        to={`/sets/${s.id}`}
                        aria-label={`${s.waiting_count > 0 ? "Xem câu chờ của" : "Mở"} ${s.title}`}
                        className="row-action"
                      >
                        {s.waiting_count > 0 ? "Xem câu chờ" : "Mở đề"}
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

function SetBadge({ set }: { set: QuestionSetDTO }) {
  if (set.archived_at) {
    return (
      <StatusBadge
        tone="neutral"
        label="Đã ẩn"
        icon={<Archive className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />}
      />
    );
  }
  if (set.waiting_count > 0) return <StatusBadge tone="warning" label={`${set.waiting_count} câu chờ xem`} />;
  if (set.question_count === 0) return <StatusBadge tone="neutral" label="Chưa có câu" />;
  return <StatusBadge tone="success" label="Dùng được" />;
}
