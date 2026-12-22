import { useCallback, useEffect, useState, type ChangeEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { FileUp } from "lucide-react";
import { questionApi, questionSetApi, type QuestionSetDTO } from "../../../api/client";
import { errorText } from "../../../lib/errorText";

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
    try {
      const job = await questionApi.importFile(file, excelKind);
      if (job.question_set_id) navigate(`/sets/${job.question_set_id}`);
      else
        setError(
          "Không tìm thấy câu hỏi nào trong tệp. Tệp Word và PDF cần có chữ “Câu 1”, “Câu 2” ở đầu mỗi câu; bản quét hoặc ảnh chụp thì app không đọc được. Với tệp Excel, thử chọn cách xếp cột khác."
        );
    } catch (err) {
      setError(errorText(err));
    } finally {
      setReading(false);
      input.value = ""; // so the same file can be chosen again after it is fixed
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Đề</h1>
          <p className="mt-1 text-sm text-slate-600">
            Mỗi tệp Word, PDF hoặc Excel thành một đề. Thầy/cô xem lại rồi mới dùng để thi.
          </p>
        </div>
        <div className="space-y-2">
          <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg bg-[#0F766E] px-4 py-2.5 text-sm font-semibold text-white focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-[#0F766E] hover:bg-[#0c5f59]">
            <FileUp className="h-4 w-4" aria-hidden="true" />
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

      <section className="rounded-xl border border-slate-200 bg-white p-5">
        <label className="flex items-center justify-end gap-2 text-sm text-slate-600">
          <input type="checkbox" checked={showArchived} onChange={(e) => setShowArchived(e.target.checked)} />
          Hiện đề đã ẩn
        </label>
        {sets === null ? (
          error ? null : <p className="text-sm text-slate-600">Đang tải…</p>
        ) : sets.length === 0 ? (
          <p className="text-sm text-slate-600">Chưa có đề nào.</p>
        ) : (
          <ul className="divide-y divide-slate-200">
            {sets.map((s) => (
              <li key={s.id} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 py-3">
                <Link to={`/sets/${s.id}`} className="min-w-0 font-semibold break-words text-[#1E3A5F] underline">
                  {s.title}
                </Link>
                <span className="flex gap-4 text-sm text-slate-600">
                  {s.archived_at ? <span>Đã ẩn</span> : null}
                  {s.waiting_count > 0 ? (
                    <span className="text-[#92400E]">{`Còn ${s.waiting_count} câu chờ xem`}</span>
                  ) : null}
                  <span>{`${s.question_count} câu`}</span>
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
