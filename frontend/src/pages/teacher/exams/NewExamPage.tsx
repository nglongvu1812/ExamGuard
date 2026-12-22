import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  examApi,
  questionSetApi,
  rosterApi,
  type ClassroomDTO,
  type QuestionSetDetailDTO,
  type QuestionSetDTO,
} from "../../../api/client";
import { useConfirm } from "../../../components/ConfirmDialog";
import { RichContentBlocks } from "../../../components/RichContentBlocks";
import { errorText } from "../../../lib/errorText";

const MAX_MINUTES = 240;
const FIELD = "mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm";

export function NewExamPage() {
  const navigate = useNavigate();
  const confirm = useConfirm();
  const [classes, setClasses] = useState<ClassroomDTO[]>([]);
  const [sets, setSets] = useState<QuestionSetDTO[] | null>(null);
  const [classId, setClassId] = useState("");
  const [setId, setSetId] = useState("");
  const [detail, setDetail] = useState<QuestionSetDetailDTO | null>(null);
  const [skipped, setSkipped] = useState<ReadonlySet<string>>(new Set());
  const [minutesText, setMinutesText] = useState("15");
  const [typedTitle, setTypedTitle] = useState<string | null>(null);
  const [shuffleQuestions, setShuffleQuestions] = useState(true);
  const [shuffleOptions, setShuffleOptions] = useState(true);
  const [opening, setOpening] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    Promise.all([rosterApi.listClasses(), questionSetApi.list()])
      .then(([classList, setList]) => {
        if (!live) return;
        setClasses(classList);
        setSets(setList);
        setClassId(classList[0]?.id ?? "");
        // A file just imported may have no approved question yet
        setSetId((setList.find((s) => s.question_count > 0) ?? setList[0])?.id ?? "");
      })
      .catch((err: unknown) => {
        if (live) setError(errorText(err));
      });
    return () => {
      live = false;
    };
  }, []);

  useEffect(() => {
    if (!setId) return;
    let live = true;
    setDetail(null);
    setSkipped(new Set());
    questionSetApi
      .get(setId)
      .then((d) => {
        if (live) setDetail(d);
      })
      .catch((err: unknown) => {
        if (live) setError(errorText(err));
      });
    return () => {
      live = false;
    };
  }, [setId]);

  const minutes = Number(minutesText);
  const minutesOk = Number.isInteger(minutes) && minutes >= 1 && minutes <= MAX_MINUTES;
  const title = typedTitle ?? (minutesOk ? `Kiểm tra ${minutes} phút` : "");
  const chosen = (detail?.questions ?? []).filter((q) => !skipped.has(q.version_id));
  const ready = classId !== "" && minutesOk && title.trim() !== "" && chosen.length > 0;

  const toggle = (versionId: string) => {
    const next = new Set(skipped);
    if (!next.delete(versionId)) next.add(versionId);
    setSkipped(next);
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!ready || opening) return;
    try {
      setOpening(true);
      setError(null);
      // The server keeps one waiting room per class and cancels the older one.
      const waiting = (await examApi.listExams()).find((x) => x.classroom_id === classId && x.status === "WAITING");
      if (waiting) {
        const ok = await confirm({
          title: "Lớp này đang có phòng chờ",
          message: `Buổi thi “${waiting.title}” đang mở phòng chờ. Mở phòng mới thì buổi đó bị hủy và không mở lại được: em đang chờ phải vào phòng mới, phiếu giấy đã in cho buổi đó không dùng được nữa.`,
          confirmLabel: "Mở phòng mới",
          danger: true,
        });
        if (!ok) {
          setOpening(false);
          return;
        }
      }
      const { exam } = await examApi.createExam({
        classroom_id: classId,
        title: title.trim(),
        duration_s: minutes * 60,
        question_set_id: setId,
        question_version_ids: chosen.map((q) => q.version_id),
        shuffle_questions: shuffleQuestions,
        shuffle_options: shuffleOptions,
        open_waiting: true,
      });
      navigate(`/exams/${exam.exam_id}`, { replace: true });
    } catch (err) {
      setError(errorText(err));
      setOpening(false);
    }
  };

  return (
    <form onSubmit={(e) => void submit(e)} className="max-w-3xl space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Tạo buổi thi</h1>
        <p className="mt-1 text-sm text-slate-600">
          Mở phòng xong, học sinh mới vào được. Giờ làm bài chỉ tính khi thầy/cô bấm bắt đầu.
        </p>
      </div>

      {error ? (
        <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
          {error}
        </p>
      ) : null}

      <div className="grid gap-4 rounded-xl border border-slate-200 bg-white p-5 sm:grid-cols-2">
        <div>
          <label htmlFor="exam-class" className="text-sm font-medium">
            Lớp
          </label>
          <select id="exam-class" value={classId} onChange={(e) => setClassId(e.target.value)} className={FIELD}>
            {classes.map((c) => (
              <option key={c.id} value={c.id}>
                {`${c.name} (${c.student_count} em)`}
              </option>
            ))}
          </select>
          {sets && classes.length === 0 ? (
            <p className="mt-1.5 text-sm text-amber-800">
              Chưa có lớp. Hãy nhập danh sách ở{" "}
              <Link to="/classes" className="font-semibold underline">
                mục Lớp
              </Link>
              .
            </p>
          ) : null}
        </div>

        <div>
          <label htmlFor="exam-set" className="text-sm font-medium">
            Đề
          </label>
          <select id="exam-set" value={setId} onChange={(e) => setSetId(e.target.value)} className={FIELD}>
            {(sets ?? []).map((s) => (
              <option key={s.id} value={s.id}>
                {`${s.title} (${s.question_count} câu)`}
              </option>
            ))}
          </select>
          {sets?.length === 0 ? (
            <p className="mt-1.5 text-sm text-amber-800">
              Chưa có đề. Hãy nhập đề ở{" "}
              <Link to="/sets" className="font-semibold underline">
                mục Đề
              </Link>
              .
            </p>
          ) : null}
        </div>

        <div>
          <label htmlFor="exam-minutes" className="text-sm font-medium">
            Số phút làm bài
          </label>
          <input
            id="exam-minutes"
            type="number"
            inputMode="numeric"
            min={1}
            max={MAX_MINUTES}
            value={minutesText}
            onChange={(e) => setMinutesText(e.target.value)}
            className={FIELD}
          />
          {minutesOk ? null : (
            <p className="mt-1.5 text-sm text-red-800">{`Nhập số phút từ 1 đến ${MAX_MINUTES}.`}</p>
          )}
        </div>

        <div>
          <label htmlFor="exam-title" className="text-sm font-medium">
            Tên bài
          </label>
          <input
            id="exam-title"
            type="text"
            maxLength={200}
            value={title}
            onChange={(e) => setTypedTitle(e.target.value)}
            className={FIELD}
          />
        </div>
      </div>

      {detail ? (
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <p className="font-semibold">{`Dùng ${chosen.length} trên ${detail.questions.length} câu`}</p>
          {detail.questions.length === 0 ? (
            <p className="mt-1 text-sm text-amber-800">
              Đề này chưa có câu nào dùng được. Hãy duyệt câu ở mục Đề.
            </p>
          ) : (
            <>
              {chosen.length === 0 ? (
                <p className="mt-1 text-sm text-amber-800">Hãy chọn ít nhất một câu để mở phòng.</p>
              ) : null}
              <details className="mt-3">
                <summary className="cursor-pointer text-sm font-semibold text-[#1E3A5F]">Xem lại câu hỏi</summary>
                <ol className="mt-2 divide-y divide-slate-200">
                  {detail.questions.map((q) => (
                    <li key={q.version_id} className="flex items-start gap-3 py-3 text-sm">
                      <input
                        type="checkbox"
                        aria-label={`Dùng câu ${q.position}`}
                        checked={!skipped.has(q.version_id)}
                        onChange={() => toggle(q.version_id)}
                        className="mt-1 h-4 w-4 shrink-0"
                      />
                      <span className="w-14 shrink-0 font-medium">{`Câu ${q.position}`}</span>
                      <div className="min-w-0">
                        <RichContentBlocks blocks={q.blocks} />
                      </div>
                    </li>
                  ))}
                </ol>
              </details>
            </>
          )}
          <details className="mt-3">
            <summary className="cursor-pointer text-sm font-semibold text-[#1E3A5F]">Tùy chọn</summary>
            <div className="mt-2 space-y-2 text-sm">
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={shuffleQuestions}
                  onChange={(e) => setShuffleQuestions(e.target.checked)}
                  className="h-4 w-4"
                />
                Trộn thứ tự câu cho từng em
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={shuffleOptions}
                  onChange={(e) => setShuffleOptions(e.target.checked)}
                  className="h-4 w-4"
                />
                Trộn thứ tự phương án A, B, C, D
              </label>
            </div>
          </details>
        </div>
      ) : null}

      <button
        type="submit"
        disabled={!ready || opening}
        className="rounded-lg bg-[#0F766E] px-5 py-3 font-semibold text-white hover:bg-[#0c5f59] disabled:cursor-not-allowed disabled:opacity-50"
      >
        {opening ? "Đang mở phòng…" : "Mở phòng chờ"}
      </button>
    </form>
  );
}
