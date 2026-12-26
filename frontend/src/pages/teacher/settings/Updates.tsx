import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { updateApi, type UpdateStatusDTO } from "../../../api/client";
import { errorText } from "../../../lib/errorText";

const POLL_MS = 1_000;
const WORKING = new Set<UpdateStatusDTO["state"]>(["checking", "downloading", "installing"]);
const megabytes = (bytes: number) => Math.max(1, Math.round(bytes / 1_000_000));

/** The version in use, and a newer one when there is one. */
export function Updates() {
  const [status, setStatus] = useState<UpdateStatusDTO | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reopening, setReopening] = useState(false);

  useEffect(() => {
    updateApi.get().then(setStatus, (err: unknown) => setError(errorText(err)));
  }, []);

  const working = status !== null && WORKING.has(status.state);
  useEffect(() => {
    if (!working) return;
    const timer = window.setInterval(() => {
      updateApi.get().then(
        (next) => {
          setReopening(false);
          setStatus(next);
        },
        () => setReopening(true) // the old version has quit; the new one opens its own window
      );
    }, POLL_MS);
    return () => window.clearInterval(timer);
  }, [working]);

  const act = async (action: () => Promise<UpdateStatusDTO>) => {
    setError(null);
    try {
      setStatus(await action());
    } catch (err) {
      setError(errorText(err));
    }
  };

  if (reopening) {
    return (
      <p role="status" className="text-sm">
        App đang đóng và mở lại bằng bản mới, có thể mất một phút. Nếu cửa sổ này không tự đóng thì thầy/cô đóng nó.
      </p>
    );
  }
  if (!status) return error ? <Alert text={error} /> : <p className="text-sm">Đang tải…</p>;

  const offered = status.latest_version !== null && !working;
  const failure = error ?? status.message;
  return (
    <div className="space-y-3 text-sm">
      <p>{`ExamGuard ${status.current_version}`}</p>
      {status.installed === "ok" ? <p role="status">Đã cập nhật xong. Lớp, đề và bài làm vẫn còn nguyên.</p> : null}
      {status.installed === "failed" ? (
        <Alert text="Lần cập nhật vừa rồi chưa thay được tệp nên app vẫn dùng bản cũ. Hãy đóng các tệp đang mở trong thư mục ExamGuard rồi thử lại." />
      ) : null}
      {failure ? <Alert text={failure} /> : null}
      {status.state === "current" ? <p>Đây là bản mới nhất.</p> : null}
      {status.state === "unreachable" ? (
        <p>Chưa hỏi được có bản mới hay không, có thể do máy không có Internet. Tổ chức thi vẫn bình thường.</p>
      ) : null}
      {offered ? (
        <>
          <p>{`Đã có bản ${status.latest_version}, tải khoảng ${megabytes(status.size_bytes)} MB.`}</p>
          {status.notes ? (
            <p className="max-h-48 overflow-y-auto rounded-lg bg-slate-50 p-3 whitespace-pre-wrap">{status.notes}</p>
          ) : null}
        </>
      ) : null}
      {status.state === "downloading" ? (
        <div className="space-y-1">
          <p>{`Đang tải bản ${status.latest_version}: ${megabytes(status.downloaded_bytes)} trên ${megabytes(status.size_bytes)} MB.`}</p>
          <progress
            aria-label="Đã tải"
            className="w-full"
            max={status.size_bytes || 1}
            value={status.downloaded_bytes}
          />
        </div>
      ) : null}
      {status.state === "installing" ? <p role="status">Đã tải xong, đang kiểm tra bản mới. App sẽ tự đóng rồi mở lại.</p> : null}
      <div className="flex flex-wrap gap-2">
        {offered && status.can_install ? (
          <button type="button" className="btn btn-teal" onClick={() => void act(updateApi.install)}>
            Cập nhật và mở lại app
          </button>
        ) : null}
        {!working ? (
          <button type="button" className="btn btn-plain" onClick={() => void act(updateApi.check)}>
            Kiểm tra bản mới
          </button>
        ) : null}
      </div>
      {!status.can_install ? <p className="text-slate-600">App đang chạy từ mã nguồn nên không tự cài bản mới.</p> : null}
      <label className="flex items-start gap-2">
        <input
          type="checkbox"
          className="mt-1"
          checked={status.auto_check}
          onChange={(e) => {
            const wanted = e.target.checked;
            void act(() => updateApi.setAutoCheck(wanted));
          }}
        />
        <span>
          Tự hỏi có bản mới khi mở app. App chỉ hỏi trang phát hành trên GitHub, không gửi dữ liệu lớp học và không hỏi khi đang có phòng thi.
        </span>
      </label>
    </div>
  );
}

function Alert({ text }: { text: string }) {
  return (
    <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
      {text}
    </p>
  );
}

/** One line on the first page when a newer version is out. */
export function UpdateNotice() {
  const [version, setVersion] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    // The app asks GitHub while this page is opening, so look again a little later.
    const look = () =>
      updateApi.get().then(
        (s) => live && setVersion(s.can_install && !WORKING.has(s.state) ? s.latest_version : null),
        () => undefined
      );
    void look();
    const later = window.setTimeout(() => void look(), 15_000);
    return () => {
      live = false;
      window.clearTimeout(later);
    };
  }, []);
  if (!version) return null;
  return (
    <p className="rounded-lg border border-teal bg-teal-50 p-3 text-sm">
      <Link to="/settings" className="font-medium text-navy underline">
        {`Đã có bản ExamGuard ${version}. Xem và cập nhật`}
      </Link>
    </p>
  );
}
