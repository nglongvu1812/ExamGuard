import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowDown, ArrowUp, ListOrdered } from "lucide-react";
import { ApiError, questionSetApi, type QuestionSetDetailDTO } from "../../../api/client";
import { useConfirm } from "../../../components/ConfirmDialog";
import { RichContentBlocks } from "../../../components/RichContentBlocks";
import { answerText, KIND_LABEL, statementValue } from "../../../lib/answerFormat";
import { errorText } from "../../../lib/errorText";
import { AddFromSet } from "./AddFromSet";
import { ImportReview } from "./ImportReview";

const BUTTON = "btn btn-plain";
const MOVE = "rounded-lg border border-slate-300 bg-white p-2 hover:bg-slate-50 aria-disabled:opacity-40";

export function SetPage() {
  const { setId = "" } = useParams();
  return <OneSet key={setId} setId={setId} />;
}

/** One Đề: its name, its questions in order, and what still waits from its file. */
function OneSet({ setId }: { setId: string }) {
  const confirm = useConfirm();
  const [set, setSet] = useState<QuestionSetDetailDTO | null>(null);
  const [missing, setMissing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [name, setName] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const saving = useRef(false);
  const moved = useRef<string | null>(null);

  const load = useCallback(async () => {
    try {
      setSet(await questionSetApi.get(setId));
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) setMissing(true);
      else setError(errorText(err));
    }
  }, [setId]);
  useEffect(() => void load(), [load]);

  // Moving a question moves its buttons too; keep the keyboard on the one just pressed.
  useEffect(() => {
    if (moved.current) document.getElementById(moved.current)?.focus();
    moved.current = null;
  }, [set]);

  const save = async (change: Parameters<typeof questionSetApi.update>[1]): Promise<boolean> => {
    if (saving.current) return false;
    saving.current = true;
    setError(null);
    try {
      setSet(await questionSetApi.update(setId, change));
      return true;
    } catch (err) {
      setError(errorText(err));
      return false;
    } finally {
      saving.current = false;
    }
  };

  if (missing) {
    return (
      <div className="space-y-3">
        <p className="font-semibold">Không tìm thấy đề này.</p>
        <Link to="/sets" className="font-semibold text-[#1E3A5F] underline">
          Về Ngân hàng đề
        </Link>
      </div>
    );
  }

  const alert = error ? (
    <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
      {error}
    </p>
  ) : null;
  if (!set) return alert ?? <p className="text-sm text-slate-600">Đang tải đề…</p>;

  const ids = set.questions.map((q) => q.version_id);
  const move = (index: number, by: 1 | -1) => {
    const to = index + by;
    if (to < 0 || to >= ids.length) return;
    const next = [...ids];
    [next[index], next[to]] = [next[to]!, next[index]!];
    moved.current = `${by < 0 ? "up" : "down"}-${ids[index]}`;
    void save({ version_ids: next });
  };
  const remove = async (index: number) => {
    const ok = await confirm({
      title: "Bỏ câu khỏi đề",
      message: `Bỏ câu ${index + 1}. Buổi thi đã tạo không đổi.\nMuốn dùng lại câu này thì phải nhập lại tệp, trừ khi câu còn nằm trong đề khác.`,
      confirmLabel: "Bỏ câu",
      danger: true,
    });
    if (ok) await save({ version_ids: ids.filter((_, i) => i !== index) });
  };
  const rename = async (e: FormEvent) => {
    e.preventDefault();
    if (name?.trim() && (await save({ title: name.trim() }))) setName(null);
  };

  return (
    <div className="space-y-6">
      <div>
        <Link to="/sets" className="text-sm font-semibold text-[#1E3A5F] underline">
          Về Ngân hàng đề
        </Link>
        <div className="mt-1 flex flex-wrap items-start justify-between gap-4">
          {name === null ? (
            <div className="min-w-0">
              <h1 className="text-2xl font-bold tracking-tight break-words">{set.title}</h1>
              <p className="mt-1 text-slate-600">{set.archived_at ? "Đã ẩn, không chọn để thi được." : `${ids.length} câu`}</p>
            </div>
          ) : (
            <form onSubmit={(e) => void rename(e)} className="flex flex-1 flex-wrap gap-2">
              <input
                aria-label="Tên đề"
                autoFocus
                maxLength={200}
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="min-w-0 flex-1 basis-60 rounded-lg border border-slate-300 px-3 py-2"
              />
              <button type="submit" disabled={!name.trim()} className={`${BUTTON} disabled:opacity-50`}>
                Lưu tên
              </button>
              <button type="button" onClick={() => setName(null)} className={BUTTON}>
                Thôi
              </button>
            </form>
          )}
          {name === null ? (
            <div className="flex flex-wrap gap-2">
              <button type="button" onClick={() => setName(set.title)} className={BUTTON}>
                Đổi tên
              </button>
              <button type="button" onClick={() => void save({ archived: !set.archived_at })} className={BUTTON}>
                {set.archived_at ? "Khôi phục" : "Ẩn đề"}
              </button>
            </div>
          ) : null}
        </div>
      </div>
      {alert}

      {set.import_job_id ? <ImportReview jobId={set.import_job_id} onApproved={load} /> : null}

      <section className="card p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="section-title">
            <ListOrdered aria-hidden="true" />
            Câu trong đề
          </h2>
          {adding ? null : (
            <button type="button" onClick={() => setAdding(true)} className={BUTTON}>
              Thêm câu từ đề khác
            </button>
          )}
        </div>
        {adding ? (
          <div className="mt-3">
            <AddFromSet
              setId={setId}
              have={ids}
              onCancel={() => setAdding(false)}
              onAdd={(more) =>
                void save({ version_ids: [...ids, ...more] }).then((ok) => {
                  if (ok) setAdding(false);
                })
              }
            />
          </div>
        ) : null}
        {ids.length === 0 ? (
          <p className="mt-3 text-sm text-slate-600">Chưa có câu nào trong đề.</p>
        ) : (
          <ol aria-label="Các câu trong đề" className="mt-2 divide-y divide-slate-200">
            {set.questions.map((q, i) => (
              <li key={q.version_id} data-question={q.version_id} className="flex items-start gap-3 py-4 text-sm">
                <span className="font-mono-data w-7 shrink-0 pt-0.5 font-semibold">{i + 1}</span>
                <div className="min-w-0 flex-1">
                  {q.question_type === "single_choice" ? null : (
                    <p className="text-slate-600">{KIND_LABEL[q.question_type]}</p>
                  )}
                  <RichContentBlocks blocks={q.blocks} />
                  {q.question_type === "short_answer" ? (
                    <p className="mt-2 font-semibold text-[#0F766E]">
                      {`Đáp án: ${answerText(q.question_type, [], q.correct_option_ids)}`}
                    </p>
                  ) : null}
                  <div className={`mt-2 grid gap-x-6 gap-y-1 ${q.question_type === "single_choice" ? "sm:grid-cols-2" : ""}`}>
                    {q.options.map((o) => {
                      const truth = statementValue(q.correct_option_ids, o.option_id);
                      const right = truth ?? q.correct_option_ids.includes(o.option_id);
                      return (
                        <div key={o.option_id} className={`flex gap-2 ${right ? "font-semibold" : ""}`}>
                          <span className={right ? "text-[#0F766E]" : ""}>{`${o.label}.`}</span>
                          <RichContentBlocks blocks={o.blocks} />
                          {right ? <span className="shrink-0 text-[#0F766E]">Đúng</span> : null}
                          {truth === false ? <span className="shrink-0 font-semibold text-red-700">Sai</span> : null}
                        </div>
                      );
                    })}
                  </div>
                </div>
                <div className="flex shrink-0 items-center gap-1">
                  <button
                    type="button"
                    id={`up-${q.version_id}`}
                    aria-label={`Đưa câu ${i + 1} lên`}
                    aria-disabled={i === 0}
                    onClick={() => move(i, -1)}
                    className={MOVE}
                  >
                    <ArrowUp className="h-4 w-4" aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    id={`down-${q.version_id}`}
                    aria-label={`Đưa câu ${i + 1} xuống`}
                    aria-disabled={i === ids.length - 1}
                    onClick={() => move(i, 1)}
                    className={MOVE}
                  >
                    <ArrowDown className="h-4 w-4" aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    aria-label={`Bỏ câu ${i + 1}`}
                    onClick={() => void remove(i)}
                    className="px-2 py-1.5 font-semibold text-red-700 underline"
                  >
                    Bỏ
                  </button>
                </div>
              </li>
            ))}
          </ol>
        )}
      </section>
    </div>
  );
}
