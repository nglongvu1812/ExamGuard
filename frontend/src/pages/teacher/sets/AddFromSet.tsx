import { useEffect, useState } from "react";
import { questionSetApi, type QuestionSetDetailDTO, type QuestionSetDTO } from "../../../api/client";
import { RichContentBlocks } from "../../../components/RichContentBlocks";
import { errorText } from "../../../lib/errorText";

interface AddFromSetProps {
  /** The Đề being edited, and what it already holds. */
  setId: string;
  have: string[];
  onAdd: (versionIds: string[]) => void;
  onCancel: () => void;
}

/** Pick questions out of another Đề. The other one stays as it is. */
export function AddFromSet({ setId, have, onAdd, onCancel }: AddFromSetProps) {
  const [others, setOthers] = useState<QuestionSetDTO[]>([]);
  const [sourceId, setSourceId] = useState("");
  const [source, setSource] = useState<QuestionSetDetailDTO | null>(null);
  const [picked, setPicked] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    questionSetApi
      .list()
      .then((all) => {
        if (live) setOthers(all.filter((s) => s.id !== setId && s.question_count > 0));
      })
      .catch((err: unknown) => {
        if (live) setError(errorText(err));
      });
    return () => {
      live = false;
    };
  }, [setId]);

  useEffect(() => {
    setSource(null);
    setPicked([]);
    if (!sourceId) return;
    let live = true;
    questionSetApi
      .get(sourceId)
      .then((d) => {
        if (live) setSource(d);
      })
      .catch((err: unknown) => {
        if (live) setError(errorText(err));
      });
    return () => {
      live = false;
    };
  }, [sourceId]);

  const available = source?.questions.filter((q) => !have.includes(q.version_id)) ?? [];

  return (
    <div className="space-y-3 rounded-lg border border-slate-200 p-4 text-sm">
      {error ? (
        <p role="alert" className="text-red-800">
          {error}
        </p>
      ) : null}
      <label className="block font-medium">
        Lấy từ đề{" "}
        <select
          value={sourceId}
          onChange={(e) => setSourceId(e.target.value)}
          className="ml-1 max-w-full rounded-lg border border-slate-300 bg-white px-3 py-2 font-normal"
        >
          <option value="">Chọn đề</option>
          {others.map((s) => (
            <option key={s.id} value={s.id}>
              {`${s.title} (${s.question_count} câu)`}
            </option>
          ))}
        </select>
      </label>
      {source && available.length === 0 ? <p>Mọi câu của đề này đã có ở đây rồi.</p> : null}
      <div className="max-h-80 space-y-2 overflow-y-auto">
        {available.map((q) => (
          <label key={q.version_id} className="flex cursor-pointer items-start gap-2">
            <input
              type="checkbox"
              className="mt-1"
              checked={picked.includes(q.version_id)}
              onChange={() =>
                setPicked((prev) =>
                  prev.includes(q.version_id) ? prev.filter((id) => id !== q.version_id) : [...prev, q.version_id]
                )
              }
            />
            <RichContentBlocks blocks={q.blocks} />
          </label>
        ))}
      </div>
      <div className="flex gap-2">
        <button
          type="button"
          disabled={picked.length === 0}
          onClick={() => onAdd(available.map((q) => q.version_id).filter((id) => picked.includes(id)))}
          className="rounded-lg bg-[#0F766E] px-4 py-2 font-semibold text-white disabled:opacity-50"
        >
          {`Thêm ${picked.length} câu`}
        </button>
        <button type="button" onClick={onCancel} className="rounded-lg border border-slate-300 px-4 py-2 font-semibold">
          Thôi
        </button>
      </div>
    </div>
  );
}
