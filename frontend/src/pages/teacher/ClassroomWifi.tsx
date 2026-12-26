import { useCallback, useEffect, useRef, useState } from "react";
import { Wifi, WifiOff } from "lucide-react";
import { wifiApi, type ClassroomWifiDTO } from "../../api/client";
import { useConfirm } from "../../components/ConfirmDialog";
import { QrImage } from "../../components/QrImage";
import { errorText } from "../../lib/errorText";

const POLL_MS = 5_000;
/** What laptops usually take; not measured on a real one yet. */
const USUAL_LIMIT = 8;

export interface ClassroomWifiState {
  status: ClassroomWifiDTO | null;
  busy: boolean;
  error: string | null;
  start: () => Promise<void>;
  stop: () => Promise<void>;
}

/** The Wi-Fi this laptop gives out. `onSwitched`: the teacher just turned it on or off, so the address moves. */
export function useClassroomWifi(onSwitched?: () => void): ClassroomWifiState {
  const [status, setStatus] = useState<ClassroomWifiDTO | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const switches = useRef(0);

  useEffect(() => {
    let live = true;
    const load = () => {
      const asked = switches.current;
      wifiApi
        .get()
        .then((next) => {
          // An answer from before the last press would show the old state again.
          if (live && asked === switches.current) setStatus(next);
        })
        .catch(() => undefined); // Keep the last one; the page already says when the server is away.
    };
    load();
    const timer = window.setInterval(load, POLL_MS);
    return () => {
      live = false;
      window.clearInterval(timer);
    };
  }, []);

  const press = useCallback(
    async (action: () => Promise<ClassroomWifiDTO>) => {
      switches.current += 1;
      setBusy(true);
      setError(null);
      try {
        setStatus(await action());
        onSwitched?.();
      } catch (err) {
        setError(errorText(err));
      } finally {
        switches.current += 1;
        setBusy(false);
      }
    },
    [onSwitched]
  );
  const start = useCallback(() => press(wifiApi.start), [press]);
  const stop = useCallback(() => press(wifiApi.stop), [press]);
  return { status, busy, error, start, stop };
}

/** Name and password in letters big enough to copy by hand. */
export function WifiNameAndPassword({ wifi }: { wifi: ClassroomWifiDTO }) {
  return (
    <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1">
      <dt className="text-slate-600">Wi-Fi</dt>
      <dd className="font-mono-data font-semibold break-all">{wifi.name}</dd>
      <dt className="text-slate-600">Mật khẩu</dt>
      <dd className="font-mono-data font-semibold break-all">{wifi.password}</dd>
    </dl>
  );
}

interface ClassroomWifiProps {
  wifi: ClassroomWifiState;
  classSize?: number;
  /** Students already in the room: a new network takes them out of it. */
  joined?: number;
}

export function ClassroomWifi({ wifi, classSize, joined = 0 }: ClassroomWifiProps) {
  const confirm = useConfirm();
  const { status, busy, error, start, stop } = wifi;
  if (!status) return null;

  if (!status.can_host) {
    return (
      <details className="text-sm">
        <summary className="cursor-pointer font-semibold">Cách phát Wi-Fi từ máy này</summary>
        <ol className="mt-2 list-decimal space-y-1 pl-5">
          {status.manual_steps.map((step) => (
            <li key={step}>{step}</li>
          ))}
        </ol>
      </details>
    );
  }

  const turnOff = async () => {
    const ok =
      !status.exam_open ||
      (await confirm({
        title: "Tắt Wi-Fi của máy này",
        message: "Các em đang dùng Wi-Fi này sẽ mất mạng. Bài đã lưu vẫn còn.",
        confirmLabel: "Tắt Wi-Fi",
        danger: true,
      }));
    if (ok) await stop();
  };

  const turnOn = async () => {
    const ok =
      joined === 0 ||
      (await confirm({
        title: "Phát Wi-Fi từ máy này",
        message: `Đã có ${joined} em vào phòng. Địa chỉ phòng sẽ đổi nên các em có thể phải nối Wi-Fi mới, quét lại mã và chờ cho vào lần nữa.`,
        confirmLabel: "Phát Wi-Fi",
      }));
    if (ok) await start();
  };

  const crowded = classSize === undefined || classSize > USUAL_LIMIT;
  const problem = error ?? status.problem;
  return (
    <div className="space-y-3 text-sm">
      {crowded ? (
        <p className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-amber-950">
          {`Laptop thường chỉ nhận khoảng ${USUAL_LIMIT} máy. `}
          {classSize === undefined
            ? "Lớp đông hơn thì nên dùng bộ phát Wi-Fi riêng."
            : `Lớp này có ${classSize} em, nên dùng bộ phát Wi-Fi riêng.`}
        </p>
      ) : null}
      {problem ? (
        <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-red-800">
          {problem}
        </p>
      ) : null}
      {status.on ? (
        <div className="flex flex-wrap items-center gap-4">
          <QrImage
            svg={status.qr_svg}
            label={`Mã QR vào Wi-Fi ${status.name}`}
            className="aspect-square w-36 rounded-xl border border-slate-200 p-2"
          />
          <div className="min-w-48 flex-1 space-y-3">
            <WifiNameAndPassword wifi={status} />
            <p role="status">{`${status.connected} máy đang nối`}</p>
            <p className="text-slate-600">Cắm sạc và để mở máy: máy ngủ thì cả lớp mất Wi-Fi.</p>
            <button type="button" disabled={busy} onClick={() => void turnOff()} className="btn btn-plain">
              <WifiOff aria-hidden="true" />
              Tắt Wi-Fi
            </button>
          </div>
        </div>
      ) : (
        <>
          <p className="text-slate-600">
            Học sinh vào Wi-Fi này để làm bài, không cần Internet. Wi-Fi máy đang dùng có thể bị ngắt.
          </p>
          <div className="flex flex-wrap gap-2">
            <button type="button" disabled={busy} onClick={() => void turnOn()} className="btn btn-line">
              <Wifi aria-hidden="true" />
              {busy ? "Đang bật Wi-Fi…" : "Phát Wi-Fi từ máy này"}
            </button>
            {status.problem ? (
              <button type="button" disabled={busy} onClick={() => void stop()} className="btn btn-plain">
                Để tắt
              </button>
            ) : null}
          </div>
        </>
      )}
    </div>
  );
}

/** During an exam: silent until the Wi-Fi goes off by itself. */
export function WifiLostAlert({ wifi }: { wifi: ClassroomWifiState }) {
  const { status, busy, error, start, stop } = wifi;
  if (!status?.problem) return null;
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3 rounded-lg border border-red-300 bg-red-50 p-4 text-red-900">
      <WifiOff className="h-5 w-5 shrink-0" aria-hidden="true" />
      <div className="min-w-60 flex-1 text-sm">
        <p className="font-semibold">{status.problem}</p>
        <p>Các em dùng Wi-Fi này bị mất mạng là do máy này, không phải do các em. Bài đã lưu vẫn còn.</p>
        {error ? <p className="mt-1">{error}</p> : null}
      </div>
      <button type="button" disabled={busy} onClick={() => void stop()} className="btn btn-plain">
        Để tắt
      </button>
      <button type="button" disabled={busy} onClick={() => void start()} className="btn btn-red">
        {busy ? "Đang bật…" : "Phát lại"}
      </button>
    </div>
  );
}
