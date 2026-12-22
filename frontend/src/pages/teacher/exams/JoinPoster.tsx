import { useEffect, useRef, useState } from "react";
import { X } from "lucide-react";
import { roomApi, type JoinLinkResponse } from "../../../api/client";

const REFRESH_MS = 10_000;

/** The room's address and QR; asked for again now and then, because the laptop's Wi-Fi address can change. */
export function useJoinLink(examId: string, networkIp?: string): JoinLinkResponse | null {
  const [link, setLink] = useState<JoinLinkResponse | null>(null);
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
    const timer = window.setInterval(() => void load(), REFRESH_MS);
    return () => {
      live = false;
      window.clearInterval(timer);
    };
  }, [examId, networkIp]);
  return link;
}

export function QrImage({ link, className }: { link: JoinLinkResponse; className: string }) {
  return (
    <div
      role="img"
      aria-label={`Mã QR vào phòng ${link.room_code}`}
      className={`mx-auto [&>svg]:h-full [&>svg]:w-full ${className}`}
      dangerouslySetInnerHTML={{ __html: link.qr_svg }}
    />
  );
}

interface JoinPosterProps {
  link: JoinLinkResponse;
  joined: number;
  total: number;
  onClose: () => void;
}

/** The whole window for the class to scan. No student names: everyone in the room can see it. */
export function JoinPoster({ link, joined, total, onClose }: JoinPosterProps) {
  const closeRef = useRef<HTMLButtonElement>(null);
  useEffect(() => closeRef.current?.focus(), []);
  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Mã vào phòng"
      onKeyDown={(e) => {
        if (e.key === "Escape") onClose();
        if (e.key === "Tab") e.preventDefault(); // one button, nothing else to reach
      }}
      className="fixed inset-0 z-40 m-0 grid grid-cols-[auto_minmax(0,1fr)] items-center gap-[4vw] overflow-auto bg-white p-[4vw]"
    >
      <button
        ref={closeRef}
        type="button"
        onClick={onClose}
        className="absolute right-4 top-4 inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold"
      >
        <X className="h-4 w-4" aria-hidden="true" />
        Đóng
      </button>
      <QrImage link={link} className="h-[min(74vh,46vw)] w-[min(74vh,46vw)]" />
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
    </div>
  );
}
