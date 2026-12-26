import { useCallback, useEffect, useState } from "react";
import { questionApi, type QuestionDraftDTO } from "../../../api/client";
import { useConfirm } from "../../../components/ConfirmDialog";
import { KeyPicker } from "../../../components/KeyPicker";
import { RichContentBlocks } from "../../../components/RichContentBlocks";
import { isWholeKey, KIND_LABEL, type QuestionType } from "../../../lib/answerFormat";
import { errorText } from "../../../lib/errorText";

const WARNING_TEXT: Record<string, string> = {
  ANSWER_NOT_FOUND: "Chưa thấy đáp án đúng trong tệp. Thầy/cô chọn đáp án.",
  MULTIPLE_KEYS_DETECTED: "Tệp đánh dấu nhiều đáp án. Thầy/cô chọn một.",
  INSUFFICIENT_OPTIONS: "Chỉ đọc được dưới 2 phương án. Hãy sửa trong tệp rồi nhập lại.",
  EMPTY_QUESTION_BODY: "Không đọc được nội dung câu hỏi.",
  MATH_FALLBACK_IMAGE:
    "Công thức kiểu cũ (MathType) chỉ lấy được dạng ảnh. Nếu ảnh không hiện, hãy gõ lại bằng công thức của Word rồi nhập lại.",
  MATH_PARSE_WARNING: "Công thức có thể hiện chưa đúng. Hãy so với tệp gốc.",
  EXTERNAL_IMAGE_BLOCKED: "Ảnh nằm trên Internet nên không lấy vào. Hãy chèn ảnh thẳng vào tệp rồi nhập lại.",
  LEGACY_VECTOR_IMAGE: "Hình kiểu cũ không hiện được trên điện thoại. Hãy dán lại dưới dạng ảnh PNG rồi nhập lại.",
  CHART_REDRAWN: "Biểu đồ được vẽ lại từ số liệu trong tệp. Hãy so với biểu đồ gốc.",
  CHART_NOT_IMPORTED: "Có biểu đồ chưa lấy được. Hãy chụp biểu đồ, dán vào tệp dưới dạng ảnh rồi nhập lại.",
  SHAPE_NOT_IMPORTED:
    "Có hình vẽ hoặc khung chữ bằng công cụ vẽ của Word chưa lấy được. Hãy dán lại dưới dạng ảnh rồi nhập lại.",
  SYMBOL_NOT_READ: "Có ký hiệu đặc biệt máy không đọc được. Hãy so với tệp gốc.",
  MISSING_IMAGE_BINARY: "Thiếu ảnh trong tệp Word.",
  MISSING_IMAGE_RELATION: "Thiếu ảnh trong tệp Word.",
  PDF_VECTOR_OR_COMPLEX_LAYOUT: "Trang này có hình vẽ hoặc bảng. Hãy so với tệp gốc.",
  PDF_LOW_TEXT_DENSITY_OCR_NEEDED: "Trang này có vẻ là ảnh chụp nên máy đọc được ít chữ. Hãy so với tệp gốc.",
  SCANNED_PAGE:
    "Máy đọc câu này hoặc đáp án của nó từ bản quét nên có thể sai dấu, sai số. Hãy so từng chữ và đáp án với tệp gốc.",
  SCAN_PICTURE:
    "Chỗ máy đọc chưa rõ được cắt thành ảnh. Hãy xem ảnh có dính nét bút khoanh đáp án không, vì học sinh sẽ thấy ảnh này.",
  LAYOUT_UNSURE: "Máy chưa chắc đã tách đúng câu này. Hãy so với tệp gốc.",
  OPTION_COUNT_UNUSUAL: "Số phương án khác với các câu còn lại. Hãy so với tệp gốc.",
  STATEMENT_COUNT_UNUSUAL: "Câu đúng/sai này không có đủ 4 ý a, b, c, d. Hãy so với tệp gốc.",
  OPTIONS_OUT_OF_ORDER: "Các phương án trong tệp không theo thứ tự A, B, C, D. Hãy so với tệp gốc.",
  QUESTION_NUMBER_GAP: "Số câu nhảy cóc. Có thể máy đã bỏ sót một câu ngay trước câu này.",
  QUESTION_NUMBER_REPEATED: "Có hai câu cùng số nên chưa biết đáp án trong bảng là của câu nào. Thầy/cô chọn đáp án.",
  ANSWERS_CLASH: "Trong tệp có hai chỗ ghi đáp án khác nhau. Thầy/cô chọn đáp án.",
  KEY_SEVERAL_CODES: "Bảng đáp án có nhiều mã đề, chưa rõ đề này là mã nào. Thầy/cô chọn đáp án.",
  SHARED_TEXT_UNSURE: "Đã chép đoạn đọc chung vào câu này. Hãy xem câu này có dùng đoạn đó không.",
  UNDERLINE_LOST:
    "Câu này hỏi về chữ được gạch chân nhưng máy không thấy chữ nào gạch chân. Hãy so với tệp gốc rồi ghi rõ chữ đó vào câu.",
  GAP_UNKNOWN: "Chưa rõ câu này điền vào chỗ trống nào của đoạn văn. Hãy ghi rõ vào câu, vì học sinh nhận câu theo thứ tự khác.",
  HEADING_LEFT_OUT: "Có dòng tiêu đề ngay trước câu này chưa đưa vào câu. Hãy so với tệp gốc.",
  TEXT_LEFT_OUT: "Có chữ gần câu này chưa đưa vào câu. Hãy so với tệp gốc.",
  TABLE_FLATTENED: "Bảng trong câu này được ghi lại thành từng dòng chữ. Hãy so với tệp gốc.",
  DUPLICATE_OPTION_TEXT: "Có hai phương án giống nhau.",
};

interface ImportReviewProps {
  jobId: string;
  /** Some questions went into the Đề. */
  onApproved: () => Promise<void>;
}

type Blocks = QuestionDraftDTO["blocks"];
type Edited = Pick<QuestionDraftDTO, "blocks" | "options">;

/** A lone space between two pieces of a sentence stays. */
const withoutEmpty = (blocks: Blocks) =>
  blocks.some((b) => b.type !== "text" || b.text?.trim()) ? blocks.filter((b) => b.type !== "text" || b.text) : [];

/** The text of a question or an option in boxes to type in; formulas and pictures stay as they are. */
function TextFields({ name, blocks, onChange }: { name: string; blocks: Blocks; onChange: (next: Blocks) => void }) {
  let textNumber = 0;
  return blocks.map((block, i) => {
    if (block.type !== "text") return <RichContentBlocks key={i} blocks={[block]} />;
    textNumber += 1;
    return (
      <textarea
        key={i}
        rows={name === "Đoạn chữ" ? 2 : 1}
        aria-label={`${name} ${textNumber}`}
        value={block.text ?? ""}
        onChange={(e) => onChange(blocks.map((b, j) => (j === i ? { ...b, text: e.target.value } : b)))}
        className={`w-full rounded-lg border border-slate-300 p-2 ${block.underline ? "underline" : ""}`}
      />
    );
  });
}

/** An empty option under the first letter not in use: the file reader may have missed "B". */
function withOneMore(options: Edited["options"]): Edited["options"] {
  const letters = options.some((o) => /[a-z]/.test(o.label)) ? "abcdefgh" : "ABCDEFGH";
  const label = [...letters].find((letter) => !options.some((o) => o.label === letter));
  if (!label) return options;
  const added = { option_id: crypto.randomUUID(), label, blocks: [] };
  return [...options, added].sort((a, b) => a.label.localeCompare(b.label));
}

/** One question cut out of the picture of its page. */
function ScanPart({ assetId, box }: { assetId: string; box: number[] }) {
  const [pageShape, setPageShape] = useState(0.7);
  const room = 0.008;
  const x0 = Math.max(0, box[0]! - room);
  const y0 = Math.max(0, box[1]! - room);
  const width = Math.min(1, box[2]! + room) - x0;
  const height = Math.min(1, box[3]! + room) - y0;
  return (
    // Wide enough to tell "ể" from "ẻ"; a small window scrolls sideways. The border stays outside: the place of the
    // page is counted from the size of the inner box.
    <div className="overflow-x-auto rounded-lg border border-slate-200" tabIndex={0} role="group" aria-label="Bản quét">
      <div
        className="relative min-w-[44rem] overflow-hidden"
        style={{ aspectRatio: (pageShape * width) / height }}
      >
        <img
          src={`/api/v1/assets/${assetId}`}
          alt="Câu này trên bản quét"
          onLoad={(e) => setPageShape(e.currentTarget.naturalWidth / e.currentTarget.naturalHeight)}
          className="absolute max-w-none"
          style={{ width: `${100 / width}%`, left: `${(-100 * x0) / width}%`, top: `${(-100 * y0) / height}%` }}
        />
      </div>
    </div>
  );
}

const hasWholeKey = (d: QuestionDraftDTO) =>
  isWholeKey(d.question_type, d.options.length, d.answer.correct_option_ids);
const isClear = (d: QuestionDraftDTO) => d.warnings.length === 0 && hasWholeKey(d);

/** The questions of an imported file that the teacher has not let into the Đề yet. */
export function ImportReview({ jobId, onApproved }: ImportReviewProps) {
  const confirm = useConfirm();
  const [drafts, setDrafts] = useState<QuestionDraftDTO[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [edited, setEdited] = useState<Edited | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    const job = await questionApi.getImportJob(jobId);
    setDrafts(job.drafts.filter((d) => d.status !== "APPROVED" && d.status !== "DISCARDED"));
  }, [jobId]);

  useEffect(() => {
    load().catch((err: unknown) => setError(errorText(err)));
  }, [load]);

  const act = async (action: () => Promise<unknown>) => {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await action();
      setEdited(null);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };
  const approve = (action: () => Promise<unknown>) =>
    act(async () => {
      await action();
      await load();
      await onApproved();
    });
  const discard = async (draft: QuestionDraftDTO) => {
    const ok = await confirm({
      title: "Bỏ câu này",
      message: `Câu ${draft.position} sẽ không vào đề và không hiện ở đây nữa. Muốn dùng lại thì nhập lại tệp.`,
      confirmLabel: "Bỏ câu",
      danger: true,
    });
    if (ok) await approve(() => questionApi.discardDraft(draft.id));
  };
  const change = (draft: QuestionDraftDTO, payload: Parameters<typeof questionApi.updateDraft>[1]) =>
    act(async () => {
      const next = await questionApi.updateDraft(draft.id, payload);
      setDrafts((prev) => prev.map((d) => (d.id === draft.id ? next : d)));
    });

  const alert = error ? (
    <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
      {error}
    </p>
  ) : null;
  if (drafts.length === 0) return alert;

  const clear = drafts.filter(isClear).length;
  const selected = drafts.find((d) => d.id === selectedId) ?? drafts[0]!;
  const hasKey = hasWholeKey(selected);
  const scan = selected.source.scan ?? [];

  return (
    <section aria-label="Câu chờ xem" className="space-y-4 rounded-xl border border-[#FDE68A] bg-white p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-semibold">{`Còn ${drafts.length} câu chờ thầy/cô xem`}</h2>
          <p className="mt-0.5 text-sm text-slate-600">Câu chưa duyệt thì chưa nằm trong đề và không ra trong buổi thi.</p>
        </div>
        {clear > 0 ? (
          <button
            type="button"
            disabled={busy}
            onClick={() => void approve(() => questionApi.approveReadyInJob(jobId))}
            className="btn btn-teal"
          >
            {`Duyệt ${clear} câu đã rõ`}
          </button>
        ) : null}
      </div>
      {alert}

      <div className="grid gap-5 md:grid-cols-[220px_1fr]">
        <ul className="max-h-[70vh] space-y-1 overflow-y-auto pr-1">
          {drafts.map((d) => (
            <li key={d.id}>
              <button
                type="button"
                aria-current={d.id === selected.id}
                onClick={() => {
                  setSelectedId(d.id);
                  setEdited(null);
                }}
                className={`w-full rounded-lg px-3 py-2 text-left text-sm ${
                  d.id === selected.id ? "bg-slate-100" : "hover:bg-slate-50"
                }`}
              >
                <span className="font-semibold">{`Câu ${d.position}`}</span>
                <span className={isClear(d) ? "text-slate-600" : "text-[#92400E]"}>
                  {isClear(d) ? ", đã rõ" : !hasWholeKey(d) ? ", chưa đủ đáp án" : ", cần so lại"}
                </span>
              </button>
            </li>
          ))}
        </ul>

        <div className="min-w-0 space-y-4 text-sm">
          {selected.warnings.length > 0 ? (
            <ul className="space-y-1 rounded-lg bg-[#FFFBEB] p-3 text-[#92400E]">
              {selected.warnings.map((w) => (
                <li key={w}>{WARNING_TEXT[w] ?? "Có chỗ máy đọc chưa chắc. Hãy so với tệp gốc."}</li>
              ))}
            </ul>
          ) : null}

          <div>
            <div className="flex items-center justify-between gap-3">
              <h3 className="font-semibold">Học sinh sẽ thấy</h3>
              {edited ? null : (
                <button
                  type="button"
                  onClick={() => setEdited({ blocks: selected.blocks, options: selected.options })}
                  className="font-semibold text-[#1E3A5F] underline"
                >
                  Sửa chữ
                </button>
              )}
            </div>
            {edited ? (
              <div className="mt-2 space-y-2">
                <TextFields
                  name="Đoạn chữ"
                  blocks={edited.blocks}
                  onChange={(blocks) => setEdited({ ...edited, blocks })}
                />
                {(selected.question_type === "short_answer" ? [] : edited.options).map((o) => (
                  <div key={o.option_id} className="flex items-start gap-2">
                    <span className="mt-2 font-semibold">{`${o.label}.`}</span>
                    <div className="min-w-0 flex-1 space-y-1">
                      <TextFields
                        name={`Phương án ${o.label}, đoạn`}
                        blocks={o.blocks.length > 0 ? o.blocks : [{ type: "text", text: "" }]}
                        onChange={(blocks) =>
                          setEdited({
                            ...edited,
                            options: edited.options.map((own) => (own === o ? { ...own, blocks } : own)),
                          })
                        }
                      />
                    </div>
                  </div>
                ))}
                {selected.question_type === "short_answer" ? null : (
                  <>
                    <button
                      type="button"
                      onClick={() => setEdited({ ...edited, options: withOneMore(edited.options) })}
                      className="font-semibold text-[#1E3A5F] underline"
                    >
                      Thêm phương án
                    </button>
                    <p className="text-slate-600">Phương án để trống sẽ bị bỏ khi lưu.</p>
                  </>
                )}
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() =>
                      void change(selected, {
                        blocks: withoutEmpty(edited.blocks),
                        options: edited.options
                          .map((o) => ({ ...o, blocks: withoutEmpty(o.blocks) }))
                          .filter((o) => o.blocks.length > 0),
                      })
                    }
                    className="btn btn-teal btn-sm"
                  >
                    Lưu chữ
                  </button>
                  <button
                    type="button"
                    onClick={() => setEdited(null)}
                    className="btn btn-plain btn-sm"
                  >
                    Bỏ sửa
                  </button>
                </div>
              </div>
            ) : (
              <div className="mt-1">
                <RichContentBlocks blocks={selected.blocks} />
              </div>
            )}
          </div>

          <label className="block">
            <span className="font-semibold">Dạng câu hỏi</span>{" "}
            <select
              disabled={busy || edited !== null}
              value={selected.question_type}
              onChange={(e) => void change(selected, { question_type: e.target.value as QuestionType })}
              className="rounded-lg border border-slate-300 bg-white px-2 py-1.5"
            >
              {Object.entries(KIND_LABEL).map(([kind, label]) => (
                <option key={kind} value={kind}>
                  {label}
                </option>
              ))}
            </select>
          </label>

          <fieldset disabled={busy} className="space-y-1.5">
            <legend className="mb-1 font-semibold">Đáp án đúng</legend>
            <KeyPicker
              name={`answer-${selected.id}`}
              kind={selected.question_type}
              options={selected.options}
              value={selected.answer.correct_option_ids}
              onChange={(next) => void change(selected, { correct_option_ids: next })}
            />
          </fieldset>

          {scan.length > 0 ? (
            <div className="space-y-2">
              <h3 className="font-semibold">Câu này trên bản quét</h3>
              {scan.map((part, i) => (
                <ScanPart key={`${selected.id}-${i}`} assetId={part.asset_id} box={part.box} />
              ))}
            </div>
          ) : (
            <details open={!isClear(selected)}>
              <summary className="cursor-pointer font-semibold">Chữ trong tệp gốc</summary>
              <p className="mt-1 rounded-lg bg-slate-50 p-3 break-words whitespace-pre-wrap">
                {selected.source.raw_preview || "Không có chữ nào để so."}
              </p>
            </details>
          )}

          <div className="flex flex-wrap items-center gap-4">
            <button
              type="button"
              disabled={busy || !hasKey || edited !== null}
              onClick={() => void approve(() => questionApi.approveDraft(selected.id))}
              className="rounded-lg border border-[#0F766E] px-4 py-2 font-semibold text-[#0F766E] hover:bg-emerald-50 disabled:opacity-50"
            >
              Duyệt câu này
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => void discard(selected)}
              className="font-semibold text-red-700 underline disabled:opacity-50"
            >
              Bỏ câu này
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
