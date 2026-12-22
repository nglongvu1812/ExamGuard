import type { MouseEvent, ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";
import { BarChart3, BookOpen, Home, Settings, ShieldCheck, Users, Wifi, WifiOff } from "lucide-react";
import { type HealthResponse, type NetworkStatusResponse } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";

interface TeacherLayoutProps {
  health: HealthResponse | null;
  healthError: string | null;
  network?: NetworkStatusResponse | null;
  /** The exam last seen finished: its pages belong to the results section. */
  finishedExamId?: string | null;
  addressChanged?: boolean;
  onDismissAddressChange?: () => void;
  children: ReactNode;
}

const SECTIONS = [
  { to: "/", label: "Tổng quan", icon: Home },
  { to: "/classes", label: "Lớp học", icon: Users },
  { to: "/sets", label: "Ngân hàng đề", icon: BookOpen },
  { to: "/results", label: "Lịch sử & Kết quả", icon: BarChart3 },
  { to: "/settings", label: "Cài đặt", icon: Settings },
];

function sectionOf(pathname: string, finishedExamId: string | null): string {
  if (pathname.startsWith("/exams/")) {
    return finishedExamId && pathname.split("/")[2] === finishedExamId ? "/results" : "/";
  }
  return `/${pathname.split("/")[1] ?? ""}`;
}

/** The second click of a double click would act on whatever just moved under the pointer. */
function dropSecondClick(e: MouseEvent) {
  if (e.detail > 1 && (e.target as Element).closest("button")) {
    e.preventDefault();
    e.stopPropagation();
  }
}

export function TeacherLayout({
  health,
  healthError,
  network = null,
  finishedExamId = null,
  addressChanged = false,
  onDismissAddressChange,
  children,
}: TeacherLayoutProps) {
  const { pathname } = useLocation();
  const section = sectionOf(pathname, finishedExamId);
  const address = network ? new URL(network.selected_url).hostname : "";
  const inUse = network?.interfaces.find((n) => n.ip === address);
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 lg:flex" onClickCapture={dropSecondClick}>
      <aside className="flex w-full shrink-0 items-center border-b border-slate-200 bg-white lg:sticky lg:top-0 lg:block lg:h-screen lg:w-64 lg:border-b-0 lg:border-r">
        <div className="hidden items-center gap-2.5 border-slate-200 px-5 py-4 sm:flex lg:border-b">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-navy text-white">
            <ShieldCheck className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <p className="text-sm font-bold tracking-tight">ExamGuard</p>
            <p className="text-xs text-slate-500">Phòng thi nội bộ</p>
          </div>
        </div>

        <nav aria-label="Mục chính" className="flex gap-1 overflow-x-auto p-3 lg:flex-col">
          {SECTIONS.map(({ to, label, icon: Icon }) => {
            const active = to === section;
            return (
              <Link
                key={to}
                to={to}
                aria-current={active ? "page" : undefined}
                className={`flex shrink-0 items-center gap-2.5 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                  active
                    ? "bg-navy text-white"
                    : "text-slate-700 hover:bg-slate-100 hover:text-slate-900"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{label}</span>
              </Link>
            );
          })}
        </nav>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex min-h-13 flex-wrap items-center gap-2 border-b border-slate-200 bg-white px-6 py-3">
          {health?.status === "ok" && !healthError ? <StatusBadge tone="success" label="Máy chủ sẵn sàng" /> : null}
          {!network ? null : inUse ? (
            <StatusBadge
              tone="info"
              label={`Đang dùng ${inUse.name}`}
              icon={<Wifi className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />}
            />
          ) : (
            <StatusBadge
              tone="warning"
              label="Chưa vào mạng nào"
              icon={<WifiOff className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />}
            />
          )}
          <span className="ml-auto text-xs text-slate-500">Không cần Internet</span>
        </header>
        {healthError ? (
          <div role="alert" className="border-b border-red-200 bg-red-50 px-6 py-2 text-sm text-red-900">
            Mất kết nối với máy chủ ExamGuard trên máy này. Đang thử lại; bài đã lưu không bị mất.
          </div>
        ) : health && health.status !== "ok" ? (
          <div role="alert" className="border-b border-red-200 bg-red-50 px-6 py-2 text-sm text-red-900">
            Máy chưa đọc hoặc ghi được dữ liệu. Kiểm tra ổ đĩa còn chỗ trống và thư mục dữ liệu trước khi
            cho học sinh vào thi.
          </div>
        ) : null}

        {addressChanged ? (
          <div
            role="alert"
            className="flex items-center justify-between gap-3 border-b border-amber-200 bg-amber-50 px-6 py-2 text-sm text-amber-900"
          >
            <span>Địa chỉ Wi-Fi của máy vừa đổi. Học sinh chưa vào phòng cần quét mã QR mới.</span>
            <button
              type="button"
              onClick={onDismissAddressChange}
              className="rounded border border-amber-300 px-2 py-0.5 text-xs font-medium hover:bg-amber-100"
            >
              Đã hiểu
            </button>
          </div>
        ) : null}
        <main className="mx-auto w-full max-w-7xl flex-1 p-6">{children}</main>
      </div>
    </div>
  );
}
