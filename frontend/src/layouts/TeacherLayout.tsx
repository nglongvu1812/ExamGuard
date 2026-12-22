import type { MouseEvent, ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";
import { BookOpen, ClipboardList, Settings, ShieldCheck, Users } from "lucide-react";
import { type HealthResponse } from "../api/client";

interface TeacherLayoutProps {
  health: HealthResponse | null;
  healthError: string | null;
  addressChanged?: boolean;
  onDismissAddressChange?: () => void;
  children: ReactNode;
}

const SECTIONS = [
  { to: "/", label: "Buổi thi", icon: ClipboardList },
  { to: "/classes", label: "Lớp", icon: Users },
  { to: "/sets", label: "Đề", icon: BookOpen },
  { to: "/settings", label: "Cài đặt", icon: Settings },
];

function isIn(section: string, pathname: string): boolean {
  if (section === "/") return pathname === "/" || pathname.startsWith("/exams/");
  return pathname === section || pathname.startsWith(`${section}/`);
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
  addressChanged = false,
  onDismissAddressChange,
  children,
}: TeacherLayoutProps) {
  const { pathname } = useLocation();
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 lg:flex" onClickCapture={dropSecondClick}>
      <aside className="flex w-full shrink-0 items-center border-b border-slate-200 bg-white lg:sticky lg:top-0 lg:block lg:h-screen lg:w-52 lg:border-b-0 lg:border-r">
        <div className="hidden items-center gap-2.5 px-5 py-5 sm:flex">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#1E3A5F] text-white">
            <ShieldCheck className="h-5 w-5" aria-hidden="true" />
          </div>
          <p className="font-bold text-[#1E3A5F]">ExamGuard</p>
        </div>

        <nav aria-label="Mục chính" className="flex gap-1 overflow-x-auto p-3 lg:flex-col">
          {SECTIONS.map(({ to, label, icon: Icon }) => {
            const active = isIn(to, pathname);
            return (
              <Link
                key={to}
                to={to}
                aria-current={active ? "page" : undefined}
                className={`flex shrink-0 items-center gap-2.5 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                  active
                    ? "bg-[#1E3A5F] text-white"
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
        <main className="mx-auto w-full max-w-6xl flex-1 p-6">{children}</main>
      </div>
    </div>
  );
}
