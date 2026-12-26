import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowRight, BookOpen, CheckCircle2, Copy, FilePlus2, Radio, Users, Wifi } from "lucide-react";
import {
  examApi,
  monitoringApi,
  questionSetApi,
  rosterApi,
  type ExamDetailDTO,
  type MonitoringRosterEntryDTO,
  type NetworkStatusResponse,
} from "../../../api/client";
import { examStatusLabel, isUnfinished } from "../../../lib/examStatus";
import { countRoom } from "./attention";
import { QrImage } from "../../../components/QrImage";
import { useJoinLink } from "./JoinPoster";
import { UpdateNotice } from "../settings/Updates";

const POLL_MS = 5_000;

/** Opening the app goes straight to an unfinished exam, but only once per launch. */
export const firstVisit = { pending: true };

interface OpenExam {
  exam: ExamDetailDTO;
  className: string;
  /** Null when no room is open yet, or when its numbers could not be read. */
  roster: MonitoringRosterEntryDTO[] | null;
}

interface Loaded {
  open: OpenExam[];
  classes: number;
  students: number;
  sets: number;
  questionsWaiting: number;
  /** A class and a set with at least one approved question: enough to make an exam. */
  ready: boolean;
}

interface HomePageProps {
  network: NetworkStatusResponse | null;
  networkIp?: string;
  onSelectIp: (ip: string) => void;
}

const hasRoom = (exam: ExamDetailDTO) => exam.status === "WAITING" || exam.status === "RUNNING";

function stateLine({ exam, roster }: OpenExam): string {
  const label = examStatusLabel(exam.status, exam.is_paused);
  if (exam.status === "WAITING" && roster) {
    const joined = roster.filter((s) => s.attempt_id !== null && s.attempt_state !== "PENDING_APPROVAL").length;
    return `${label}. ${joined} trên ${roster.length} em đã vào.`;
  }
  if (exam.status !== "RUNNING") return `${label}.`;
  const time =
    exam.remaining_s <= 0 ? "Đã hết giờ, chưa đóng phòng." : `${label}, còn ${Math.ceil(exam.remaining_s / 60)} phút.`;
  if (!roster) return time;
  const { working, submitted, offline } = countRoom(roster);
  return `${time} ${working} em đang làm, ${submitted} em đã nộp${offline > 0 ? `, ${offline} em mất mạng` : ""}.`;
}

export function HomePage({ network, networkIp, onSelectIp }: HomePageProps) {
  const navigate = useNavigate();
  const [loaded, setLoaded] = useState<Loaded | null>(null);

  const load = useCallback(async (): Promise<Loaded> => {
    const [exams, classes, sets] = await Promise.all([
      examApi.listExams(false),
      rosterApi.listClasses(true),
      questionSetApi.list(),
    ]);
    const active = classes.filter((c) => !c.archived);
    const open = await Promise.all(
      exams
        .filter((e) => isUnfinished(e.status))
        .map(async (exam) => ({
          exam,
          className: classes.find((c) => c.id === exam.classroom_id)?.name ?? "đã xóa",
          roster: hasRoom(exam)
            ? await monitoringApi.getSnapshot(exam.exam_id).then(
                (s) => s.roster,
                () => null
              )
            : null,
        }))
    );
    return {
      open,
      classes: active.length,
      students: active.reduce((sum, c) => sum + c.student_count, 0),
      sets: sets.length,
      questionsWaiting: sets.reduce((sum, s) => sum + s.waiting_count, 0),
      ready: active.length > 0 && sets.some((s) => s.question_count > 0),
    };
  }, []);

  useEffect(() => {
    let live = true;
    const tick = async () => {
      try {
        const next = await load();
        if (!live) return;
        const unfinished = next.open.find(({ exam }) => hasRoom(exam));
        if (firstVisit.pending && unfinished) navigate(`/exams/${unfinished.exam.exam_id}`);
        firstVisit.pending = false;
        setLoaded(next);
      } catch {
        // Keep the last picture on screen; the frame already says when the server is away.
      }
    };
    void tick();
    const timer = window.setInterval(() => void tick(), POLL_MS);
    return () => {
      live = false;
      window.clearInterval(timer);
    };
  }, [load, navigate]);

  if (!loaded) return <p className="text-sm text-slate-600">Đang tải…</p>;

  const { open, classes, students, sets, questionsWaiting, ready } = loaded;
  const rooms = open.filter(({ exam }) => hasRoom(exam));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Bảng điều khiển giáo viên</h1>
          <p className="mt-1 text-sm text-slate-600">Bài làm của học sinh lưu ngay trên máy này.</p>
        </div>
        {ready ? (
          <Link to="/exams/new" className="btn btn-navy">
            <FilePlus2 aria-hidden="true" />
            Tạo bài kiểm tra
          </Link>
        ) : null}
      </div>

      {rooms.length === 0 ? <UpdateNotice /> : null}

      {open.length > 0 ? (
        <section aria-label="Đang mở" className="space-y-3">
          {open.map((item) => (
            <div
              key={item.exam.exam_id}
              className="flex flex-wrap items-center justify-between gap-4 rounded-xl border-2 border-teal bg-teal-50 p-4 shadow-sm"
            >
              <div className="flex min-w-0 items-center gap-4">
                <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg bg-teal text-white">
                  <Radio
                    className={`h-5 w-5 ${item.exam.status === "RUNNING" ? "motion-safe:animate-pulse" : ""}`}
                    aria-hidden="true"
                  />
                </div>
                <div className="min-w-0">
                  <h2 className="font-bold break-words">{`${item.exam.title}, lớp ${item.className}`}</h2>
                  <p className="mt-0.5 text-sm text-teal-900">{stateLine(item)}</p>
                </div>
              </div>
              <Link to={`/exams/${item.exam.exam_id}`} className="btn btn-teal">
                {hasRoom(item.exam) ? "Vào lại phòng thi" : "Mở buổi thi"}
                <ArrowRight aria-hidden="true" />
              </Link>
            </div>
          ))}
        </section>
      ) : null}

      <section className="card p-5">
        <h2 className="text-base font-semibold">Quy trình 3 bước tổ chức kiểm tra</h2>
        <ol aria-label="Quy trình 3 bước" className="mt-4 grid gap-4 md:grid-cols-3">
          <Step
            title="Bước 1: Nhập danh sách lớp"
            icon={Users}
            fact={classes > 0 ? `${classes} lớp, ${students} học sinh` : "Chưa có lớp nào"}
            to="/classes"
            action={classes > 0 ? "Mở lớp học" : "Nhập danh sách lớp"}
          />
          <Step
            title="Bước 2: Nhập và duyệt đề"
            icon={BookOpen}
            fact={
              sets > 0
                ? `${sets} đề${questionsWaiting > 0 ? `, ${questionsWaiting} câu chờ xem` : ""}`
                : "Chưa có đề nào"
            }
            to="/sets"
            action={sets > 0 ? "Mở ngân hàng đề" : "Nhập đề"}
          />
          <Step
            title="Bước 3: Mở phòng và theo dõi"
            icon={Radio}
            fact={
              !ready
                ? "Cần có lớp và đề trước"
                : open.length > 0
                ? `${open.length} buổi đang mở`
                : "Chưa có buổi nào đang mở"
            }
            to={ready ? "/exams/new" : undefined}
            action="Tạo bài kiểm tra"
          />
        </ol>
      </section>

      <div className="grid gap-6 lg:grid-cols-5">
        <AddressCard network={network} onSelectIp={onSelectIp} />
        <section className="card p-5 text-center lg:col-span-2">
          {rooms[0] ? (
            <RoomQr
              key={rooms[0].exam.exam_id}
              examId={rooms[0].exam.exam_id}
              title={rooms.length > 1 ? rooms[0].exam.title : undefined}
              networkIp={networkIp}
            />
          ) : (
            <>
              <h2 className="font-semibold">Mã QR cho học sinh</h2>
              <p className="mt-1 text-sm text-slate-600">
                Chưa có phòng nào mở. Quét để thử điện thoại vào được trang thi.
              </p>
              {network && network.interfaces.length > 0 ? (
                <div
                  role="img"
                  aria-label="Mã QR vào trang học sinh"
                  className="mx-auto mt-3 h-36 w-36 rounded-xl border border-slate-200 p-2 [&>svg]:h-full [&>svg]:w-full"
                  dangerouslySetInnerHTML={{ __html: network.qr_svg }}
                />
              ) : null}
            </>
          )}
        </section>
      </div>
    </div>
  );
}

interface StepProps {
  title: string;
  icon: typeof Users;
  fact: string;
  /** Left out while the step cannot be done yet. */
  to?: string;
  action: string;
}

function Step({ title, icon: Icon, fact, to, action }: StepProps) {
  const box = "flex h-full flex-col rounded-lg bg-slate-50 p-4 ring-1 ring-slate-200";
  const body = (
    <>
      <span className="flex items-center gap-2 text-sm font-semibold text-navy">
        <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
        {title}
      </span>
      <span className="mt-2 text-sm text-slate-700">{fact}</span>
    </>
  );
  return (
    <li>
      {to ? (
        <Link
          to={to}
          className={`group ${box} transition-[box-shadow,background-color,transform] duration-150 hover:bg-white hover:shadow-md hover:ring-navy motion-safe:hover:-translate-y-0.5`}
        >
          {body}
          <span className="mt-4 inline-flex items-center gap-1 text-sm font-medium text-teal">
            {action}
            <ArrowRight
              className="h-3.5 w-3.5 transition-transform motion-safe:group-hover:translate-x-0.5"
              aria-hidden="true"
            />
          </span>
        </Link>
      ) : (
        <div className={box}>{body}</div>
      )}
    </li>
  );
}

function RoomQr({ examId, title, networkIp }: { examId: string; title?: string; networkIp?: string }) {
  const link = useJoinLink(examId, networkIp);
  return (
    <>
      <h2 className="font-semibold">Mã QR vào phòng đang mở</h2>
      <p className="mt-1 text-sm text-slate-600">{title ? `Phòng: ${title}` : "Quét mã rồi chạm tên mình"}</p>
      {link ? (
        <>
          <QrImage svg={link.qr_svg} label={`Mã QR vào phòng ${link.room_code}`} className="mt-3 h-36 w-36 rounded-xl border border-slate-200 p-2" />
          <p className="font-mono-data mt-3 text-xl font-semibold tracking-widest text-navy">{link.room_code}</p>
        </>
      ) : (
        <p className="py-10 text-sm text-slate-600">Đang tạo mã QR…</p>
      )}
    </>
  );
}

function AddressCard({ network, onSelectIp }: Pick<HomePageProps, "network" | "onSelectIp">) {
  const [copied, setCopied] = useState<string | null>(null);
  const address = network && network.interfaces.length > 0 ? new URL(network.selected_url) : null;

  const copy = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied("Đã chép địa chỉ.");
    } catch {
      setCopied("Chưa chép được. Thầy/cô bôi đen địa chỉ rồi chép.");
    }
  };

  return (
    <section className="card p-5 lg:col-span-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="section-title">
          <Wifi aria-hidden="true" />
          Địa chỉ cho học sinh
        </h2>
        <Link to="/settings" className="text-sm font-medium text-navy hover:underline">
          Điện thoại không vào được?
        </Link>
      </div>
      {network && address ? (
        <>
          <label className="mt-4 block text-sm font-medium text-slate-700">
            Mạng đang dùng
            <select
              value={address.hostname}
              onChange={(e) => {
                setCopied(null);
                onSelectIp(e.target.value);
              }}
              className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 font-normal text-slate-900"
            >
              {network.interfaces.map((n) => (
                <option key={n.ip} value={n.ip}>{`${n.name} (${n.ip})`}</option>
              ))}
            </select>
          </label>
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-lg bg-slate-50 px-4 py-3 ring-1 ring-slate-200">
            <div className="min-w-0">
              <p className="text-xs text-slate-600">Gõ vào trình duyệt điện thoại</p>
              <p className="font-mono-data mt-0.5 font-semibold break-all">{address.origin}</p>
            </div>
            <button type="button" onClick={() => void copy(address.origin)} className="btn btn-plain">
              <Copy aria-hidden="true" />
              Sao chép
            </button>
          </div>
          <p role="status" className="mt-4 flex gap-2 text-sm text-slate-600">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-teal" aria-hidden="true" />
            {copied ?? "Điện thoại học sinh phải dùng chung mạng Wi-Fi với máy này."}
          </p>
        </>
      ) : (
        <p className="mt-4 text-sm">Máy này chưa vào mạng nào. Hãy nối Wi-Fi hoặc cắm dây mạng.</p>
      )}
    </section>
  );
}
