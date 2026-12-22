import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { MonitorSmartphone } from "lucide-react";
import { ApiError, TEACHER_SIGNED_OUT, authApi, getStoredTeacherToken, setStoredTeacherToken } from "../api/client";

const KEY_IN_HASH = /^#app-key=([0-9a-f]{64})$/;

/** Read the launch key the ExamGuard window put in the address, then remove it from the address. */
function takeKeyFromAddress(): string | null {
  const match = KEY_IN_HASH.exec(window.location.hash);
  if (!match) return null;
  window.history.replaceState(null, "", window.location.pathname + window.location.search);
  return match[1] ?? null;
}

export function AppKeyGate({ children }: { children: ReactNode }) {
  const keyRef = useRef<string | null>(null);
  const [state, setState] = useState<"checking" | "in" | "out" | "failed">(() => {
    keyRef.current = takeKeyFromAddress();
    if (keyRef.current) return "checking";
    return getStoredTeacherToken() ? "in" : "out";
  });

  const tradeKey = useCallback(() => {
    const key = keyRef.current;
    keyRef.current = null; // StrictMode runs effects twice; trade the key once
    if (!key) return;
    setState("checking");
    authApi
      .appSession(key)
      .then(({ token }) => {
        setStoredTeacherToken(token);
        setState("in");
      })
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.status === 401) {
          setState("out");
        } else {
          keyRef.current = key; // the key is still good
          setState("failed");
        }
      });
  }, []);

  useEffect(tradeKey, [tradeKey]);

  useEffect(() => {
    const signOut = () => setState("out");
    window.addEventListener(TEACHER_SIGNED_OUT, signOut);
    return () => window.removeEventListener(TEACHER_SIGNED_OUT, signOut);
  }, []);

  if (state === "in") return <>{children}</>;
  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-50 p-6">
      <div className="max-w-md rounded-xl border border-slate-200 bg-white p-8 text-center shadow-sm">
        <MonitorSmartphone className="mx-auto h-10 w-10 text-slate-400" aria-hidden="true" />
        {state === "checking" ? (
          <p className="mt-4 text-sm text-slate-600" role="status">
            Đang mở ExamGuard...
          </p>
        ) : state === "failed" ? (
          <>
            <h1 className="mt-4 text-xl font-semibold text-slate-900">Chưa mở được trang giáo viên</h1>
            <p className="mt-2 text-sm text-slate-600">Máy chủ chưa trả lời. Đáp án đã lưu vẫn còn nguyên.</p>
            <button
              type="button"
              onClick={tradeKey}
              className="mt-4 rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white"
            >
              Thử lại
            </button>
          </>
        ) : (
          <>
            <h1 className="mt-4 text-xl font-semibold text-slate-900">Hãy mở bằng app ExamGuard</h1>
            <p className="mt-2 text-sm text-slate-600">
              Trang quản trị chỉ dùng được trong cửa sổ ExamGuard trên máy này.
            </p>
          </>
        )}
      </div>
    </main>
  );
}
