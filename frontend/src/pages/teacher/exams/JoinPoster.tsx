import { useEffect, useRef, useState } from "react";
import { X } from "lucide-react";
import { roomApi, type ClassroomWifiDTO, type JoinLinkResponse } from "../../../api/client";
import { QrImage } from "../../../components/QrImage";
import { WifiNameAndPassword } from "../ClassroomWifi";

const REFRESH_MS = 10_000;
const WAITING_MS = 2_000;

/** The room's address and QR; asked for again now and then, because the laptop's Wi-Fi address can change.
 * `hosting`: this laptop's own Wi-Fi is on, which also moves the address.
 * Null while there is no address to give: phones on the new Wi-Fi could not open the old one. */
export function useJoinLink(examId: string, networkIp?: string, hosting = false): JoinLinkResponse | null {
  const [link, setLink] = useState<JoinLinkResponse | null>(null);
  const waiting = link?.own_wifi === "waiting";
  useEffect(() => {
    let live = true;
    const load = () =>
      roomApi
        .joinLink(examId, networkIp)
        .then((next) => {
          if (live) setLink(next);
        })
        .catch(() => undefined); // Keep the last one; the page already says when the server is away.
    void load();
    const timer = window.setInterval(() => void load(), waiting ? WAITING_MS : REFRESH_MS);
    return () => {
      live = false;
      window.clearInterval(timer);
    };
  }, [examId, networkIp, hosting, waiting]);
  return waiting ? null : link;
}

export function OtherNetworkNote({ link }: { link: JoinLinkResponse }) {
  if (link.own_wifi !== "missing") return null;
  return (
    <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
      Mã phòng này không đi qua Wi-Fi của máy. Hãy vào Cài đặt chọn mạng tự phát, hoặc tắt Wi-Fi rồi phát lại.
    </p>
  );
}

const SIDE_BY_SIDE = "aspect-square w-[min(48vh,34vw)]";

interface JoinPosterProps {
  link: JoinLinkResponse;
  joined: number;
  total: number;
  /** Shown first when this laptop gives out the Wi-Fi. */
  wifi?: ClassroomWifiDTO | null;
  onClose: () => void;
}

/** The whole window for the class to scan. No student names: everyone in the room can see it. */
export function JoinPoster({ link, joined, total, wifi, onClose }: JoinPosterProps) {
  const closeRef = useRef<HTMLButtonElement>(null);
  useEffect(() => closeRef.current?.focus(), []);
  const roomQr = { svg: link.qr_svg, label: `Mã QR vào phòng ${link.room_code}` };
  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Mã vào phòng"
      onKeyDown={(e) => {
        if (e.key === "Escape") onClose();
        if (e.key === "Tab") e.preventDefault(); // one button, nothing else to reach
      }}
      className={`fixed inset-0 z-40 m-0 grid items-center gap-[4vw] overflow-auto bg-white p-[4vw] ${
        wifi?.on ? "" : "grid-cols-[auto_minmax(0,1fr)]"
      }`}
    >
      <button
        ref={closeRef}
        type="button"
        onClick={onClose}
        className="absolute right-4 top-4 btn btn-plain"
      >
        <X className="h-4 w-4" aria-hidden="true" />
        Đóng
      </button>
      {wifi?.on ? (
        <div className="space-y-[3vh]">
          <div className="grid grid-cols-2 gap-[4vw] text-[clamp(1rem,1.6vw,1.5rem)]">
            <section className="space-y-[2vh]">
              <h2 className="text-center text-[clamp(1.25rem,2.6vw,2.5rem)] font-semibold">1. Vào Wi-Fi</h2>
              <QrImage svg={wifi.qr_svg} label={`Mã QR vào Wi-Fi ${wifi.name}`} className={SIDE_BY_SIDE} />
              <div className="flex justify-center">
                <WifiNameAndPassword wifi={wifi} />
              </div>
            </section>
            <section className="space-y-[2vh]">
              <h2 className="text-center text-[clamp(1.25rem,2.6vw,2.5rem)] font-semibold">2. Vào phòng thi</h2>
              <QrImage {...roomQr} className={SIDE_BY_SIDE} />
              <OtherNetworkNote link={link} />
              <p className="text-center text-slate-600">
                Quét mã rồi chạm tên mình. Không quét được: mở{" "}
                <span className="font-mono-data inline-block font-semibold break-all text-slate-900">{link.short_url}</span> rồi gõ mã <span className="font-mono-data font-semibold text-slate-900">{link.room_code}</span>
              </p>
            </section>
          </div>
          <p className="text-center text-[clamp(1rem,1.6vw,1.5rem)]">
            Điện thoại báo không có Internet thì vẫn chọn dùng mạng này.
            <span className="ml-[2vw] font-semibold">{`${joined} trên ${total} em đã vào`}</span>
          </p>
        </div>
      ) : (
        <>
          <QrImage {...roomQr} className="h-[min(74vh,46vw)] w-[min(74vh,46vw)]" />
          <div>
            <p className="text-[clamp(1.25rem,2.6vw,2.5rem)] font-semibold">Quét mã rồi chạm tên mình</p>
            <p className="mt-[3vh] text-[clamp(1rem,1.6vw,1.5rem)] text-slate-600">Không quét được: mở</p>
            <p className="font-mono-data text-[clamp(1rem,2.2vw,2.25rem)] font-semibold break-all">{link.short_url}</p>
            <p className="mt-[1vh] text-[clamp(1rem,1.6vw,1.5rem)] text-slate-600">rồi gõ mã</p>
            <p className="font-mono-data text-[clamp(2.5rem,6.5vw,6.5rem)] leading-tight font-semibold tracking-wider text-[#1E3A5F]">
              {link.room_code}
            </p>
            <p className="mt-[3vh] text-[clamp(1.25rem,2.6vw,2.5rem)]">{`${joined} trên ${total} em đã vào`}</p>
          </div>
        </>
      )}
    </div>
  );
}
