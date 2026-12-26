import { useCallback, useEffect, useId, useState, type ReactNode } from "react";
import { DatabaseBackup, Info, ScrollText, Timer, Wifi, type LucideIcon } from "lucide-react";
import {
  auditApi,
  backupApi,
  monitoringApi,
  type AuditVerifyResponse,
  type BackupManifestDTO,
  type HealthResponse,
  type MonitoringPolicyDTO,
  type NetworkStatusResponse,
} from "../../../api/client";
import { errorText } from "../../../lib/errorText";
import { formatWhen } from "../../../lib/examStatus";
import { ClassroomWifi, useClassroomWifi } from "../ClassroomWifi";
import { AUDIT_TEXT } from "./auditText";
import { MonitoringPolicyForm } from "./MonitoringPolicyForm";

const KIND_TEXT: Record<string, string> = { wifi: "Wi-Fi", ethernet: "dây mạng", hotspot: "máy tự phát Wi-Fi" };
const WHO_TEXT: Record<string, string> = { teacher: "Thầy/cô", student: "Học sinh", system: "Máy" };
const BUTTON =
  "btn btn-plain";

interface SettingsPageProps {
  health: HealthResponse | null;
  network: NetworkStatusResponse | null;
  onSelectIp: (ip: string) => void;
  onWifiSwitched: () => void;
}

export function SettingsPage({ health, network, onSelectIp, onWifiSwitched }: SettingsPageProps) {
  return (
    <div className="max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Cài đặt</h1>
        <p className="mt-1 text-sm text-slate-600">Sao lưu dữ liệu, chọn mạng cho học sinh và xem lại nhật ký.</p>
      </div>
      <Backups />
      <WifiPart network={network} onSelectIp={onSelectIp} onWifiSwitched={onWifiSwitched} />
      <Thresholds />
      <Log />
      <Part title="Phiên bản" icon={Info}>
        <p className="text-sm">{health ? `ExamGuard ${health.app_version}` : "Chưa kết nối được với máy chủ."}</p>
      </Part>
    </div>
  );
}

function Part({ title, icon: Icon, children }: { title: string; icon: LucideIcon; children: ReactNode }) {
  const id = useId();
  return (
    <section aria-labelledby={id} className="card space-y-3 p-5">
      <h2 id={id} className="section-title">
        <Icon aria-hidden="true" />
        {title}
      </h2>
      {children}
    </section>
  );
}

function Problem({ text }: { text: string }) {
  return (
    <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
      {text}
    </p>
  );
}

function Backups() {
  const [backups, setBackups] = useState<BackupManifestDTO[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => setBackups(await backupApi.listBackups()), []);
  useEffect(() => {
    load().catch((err: unknown) => setError(errorText(err)));
  }, [load]);

  const act = async (action: () => Promise<string>) => {
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      setNotice(await action());
      await load();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Part title="Sao lưu" icon={DatabaseBackup}>
      <p className="text-sm text-slate-600">
        App tự sao lưu trước khi bắt đầu làm bài và sau khi đóng phòng. Bản sao lưu có tên và bài làm của học sinh, thầy/cô cất ở nơi chỉ mình mở được.
      </p>
      <button
        type="button"
        disabled={busy}
        onClick={() =>
          void act(async () => `Đã sao lưu vào tệp ${(await backupApi.createBackup()).location}, trong thư mục ExamGuardData/backups.`)
        }
        className="btn btn-teal"
      >
        Sao lưu ngay
      </button>
      {notice ? (
        <p role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm break-words text-emerald-800">
          {notice}
        </p>
      ) : null}
      {error ? <Problem text={error} /> : null}
      {backups?.length === 0 ? <p className="text-sm">Chưa có bản sao lưu nào.</p> : null}
      <ul className="max-h-72 divide-y divide-slate-200 overflow-y-auto text-sm">
        {backups?.map((b) => (
          <li key={b.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
            <div className="min-w-0">
              <p>{`${formatWhen(b.created_at)}${b.verified_at ? ", đã kiểm tra" : ""}`}</p>
              <p className="font-mono-data text-xs break-all text-slate-600">{b.location}</p>
            </div>
            <button
              type="button"
              disabled={busy}
              aria-label={`Kiểm tra ${b.location}`}
              onClick={() =>
                void act(async () => {
                  const r = await backupApi.verifyBackupDryRun(b.id);
                  return `Bản ${r.archive_name} dùng được: ${r.record_counts.exams ?? 0} buổi thi, ${r.record_counts.submissions ?? 0} bài nộp.`;
                })
              }
              className={BUTTON}
            >
              Kiểm tra
            </button>
          </li>
        ))}
      </ul>
    </Part>
  );
}

function WifiPart({ network, onSelectIp, onWifiSwitched }: Omit<SettingsPageProps, "health">) {
  const wifi = useClassroomWifi(onWifiSwitched);
  const address = network ? new URL(network.selected_url) : null;
  return (
    <Part title="Mạng Wi-Fi" icon={Wifi}>
      {!network || !address || network.interfaces.length === 0 ? (
        <p className="text-sm">Máy này chưa vào mạng nào. Hãy nối Wi-Fi hoặc cắm dây mạng.</p>
      ) : (
        <>
          <p className="text-sm">
            {"Điện thoại học sinh mở địa chỉ "}
            <strong className="font-mono-data">{address.origin}</strong>
          </p>
          <fieldset className="space-y-1.5 text-sm">
            <legend className="mb-1">Mã QR dùng mạng nào:</legend>
            {network.interfaces.map((n) => (
              <label key={n.ip} className="flex items-center gap-2">
                <input
                  type="radio"
                  name="network"
                  checked={n.ip === address.hostname}
                  onChange={() => onSelectIp(n.ip)}
                />
                <span>
                  {`${n.name}${KIND_TEXT[n.kind] && KIND_TEXT[n.kind] !== n.name ? ` (${KIND_TEXT[n.kind]})` : ""}, `}
                  <span className="font-mono-data">{n.ip}</span>
                </span>
              </label>
            ))}
          </fieldset>
        </>
      )}
      {wifi.status ? (
        <div className="space-y-2">
          <h3 className="text-sm font-semibold">Wi-Fi của máy này</h3>
          <ClassroomWifi wifi={wifi} />
        </div>
      ) : null}
      {network && network.firewall_guide.length > 0 ? (
        <div className="text-sm">
          <h3 className="font-semibold">Khi điện thoại không mở được trang thi</h3>
          <ol className="mt-1 list-decimal space-y-1 pl-5">
            {network.firewall_guide.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ol>
        </div>
      ) : null}
    </Part>
  );
}

function Thresholds() {
  const [policy, setPolicy] = useState<MonitoringPolicyDTO | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    monitoringApi
      .getDefaults()
      .then(setPolicy)
      .catch((err: unknown) => setError(errorText(err)));
  }, []);
  return (
    <Part title="Ngưỡng mất kết nối" icon={Timer}>
      <p className="text-sm text-slate-600">Dùng cho các buổi thi tạo từ nay về sau. Buổi đã tạo giữ ngưỡng của nó.</p>
      {error ? <Problem text={error} /> : null}
      {policy ? <MonitoringPolicyForm initial={policy} save={monitoringApi.setDefaults} /> : null}
    </Part>
  );
}

function Log() {
  const [log, setLog] = useState<AuditVerifyResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(async () => {
    try {
      setLog(await auditApi.verifyChain());
      setError(null);
    } catch (err) {
      setError(errorText(err));
    }
  }, []);
  useEffect(() => void load(), [load]);
  return (
    <Part title="Nhật ký" icon={ScrollText}>
      {error ? <Problem text={error} /> : null}
      {log && !log.valid ? (
        <Problem
          text={`Nhật ký bị sai lệch từ việc số ${log.broken_event_id}. Dữ liệu có thể đã bị sửa bên ngoài app. Hãy giữ nguyên thư mục dữ liệu và bản sao lưu gần nhất.`}
        />
      ) : null}
      <div className="flex flex-wrap items-center justify-between gap-3 text-sm">
        <p>{log?.valid ? `Nhật ký còn nguyên vẹn, ${log.event_count} việc đã ghi.` : ""}</p>
        <button type="button" onClick={() => void load()} className={BUTTON}>
          Kiểm tra lại
        </button>
      </div>
      <ul className="max-h-72 divide-y divide-slate-200 overflow-y-auto text-sm">
        {log?.recent_events.map((e) => (
          <li key={e.id} className="flex flex-wrap justify-between gap-x-4 py-1.5">
            <span>{AUDIT_TEXT[e.action] ?? "Việc khác"}</span>
            <span className="text-slate-600">{`${WHO_TEXT[e.actor_type] ?? "Máy"}, ${formatWhen(e.created_at)}`}</span>
          </li>
        ))}
      </ul>
    </Part>
  );
}
