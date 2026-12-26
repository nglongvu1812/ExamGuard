import { useCallback, useEffect, useRef, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes, useParams, useSearchParams } from "react-router-dom";
import {
  systemApi,
  type HealthResponse,
  type NetworkStatusResponse,
} from "./api/client";
import { AppKeyGate } from "./admin/AppKeyGate";
import { ConfirmProvider } from "./components/ConfirmDialog";
import { TeacherLayout } from "./layouts/TeacherLayout";
import { ClassesPage } from "./pages/teacher/ClassesPage";
import { ExamPage } from "./pages/teacher/exams/ExamPage";
import { HistoryPage } from "./pages/teacher/exams/HistoryPage";
import { HomePage } from "./pages/teacher/exams/HomePage";
import { NewExamPage } from "./pages/teacher/exams/NewExamPage";
import { PaperBridgePage } from "./pages/teacher/PaperBridgePage";
import { SetListPage } from "./pages/teacher/sets/SetListPage";
import { SetPage } from "./pages/teacher/sets/SetPage";
import { SettingsPage } from "./pages/teacher/settings/SettingsPage";

const NETWORK_POLL_MS = 10_000;
/** The computer takes a few seconds to give its own new Wi-Fi an address. */
const WIFI_SWITCH_MS = 30_000;

function OldRoomAddress() {
  const { examId = "" } = useParams();
  return <Navigate to={`/exams/${encodeURIComponent(examId)}`} replace />;
}

/** Older links name the exam in the query; without one this is the list of finished exams. */
function ResultsAddress() {
  const examId = useSearchParams()[0].get("examId");
  return examId ? <Navigate to={`/exams/${encodeURIComponent(examId)}`} replace /> : <HistoryPage />;
}

export function AppRoutes() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [network, setNetwork] = useState<NetworkStatusResponse | null>(null);
  const [selectedIp, setSelectedIp] = useState<string | undefined>(undefined);

  const [finishedExamId, setFinishedExamId] = useState<string | null>(null);

  // Address phones were last given, per chosen interface: a change means the QR in their hands is stale.
  const lastAddress = useRef<{ ip: string | undefined; host: string } | null>(null);
  const [addressChanged, setAddressChanged] = useState(false);
  const wifiSwitchedAt = useRef(-Infinity);

  const loadSystemState = useCallback(async (ip?: string) => {
    try {
      const h = await systemApi.getHealth();
      setHealth(h);
      setHealthError(null);
    } catch (err) {
      setHealth(null);
      setHealthError(err instanceof Error ? err.message : "Không thể kết nối máy chủ");
    }

    try {
      const n = await systemApi.getNetworkStatus(ip);
      const host = new URL(n.selected_url).hostname;
      const last = lastAddress.current;
      if (last && last.ip === ip && last.host !== host && Date.now() - wifiSwitchedAt.current > WIFI_SWITCH_MS) {
        setAddressChanged(true);
      }
      lastAddress.current = { ip, host };
      setNetwork(n);
    } catch {
      setNetwork(null);
    }
  }, []);

  useEffect(() => {
    void loadSystemState(selectedIp);
    const timer = window.setInterval(() => void loadSystemState(selectedIp), NETWORK_POLL_MS);
    return () => window.clearInterval(timer);
  }, [loadSystemState, selectedIp]);

  const handleSelectIp = (ip: string) => {
    setSelectedIp(ip || undefined);
    // Works for this session even when it could not be remembered.
    if (ip) void systemApi.rememberNetwork(ip).catch(() => undefined);
  };

  // The teacher did this, so the new address is no surprise, and an earlier choice of network no longer fits.
  const handleWifiSwitched = useCallback(() => {
    wifiSwitchedAt.current = Date.now();
    setSelectedIp(undefined);
    setAddressChanged(false);
    void loadSystemState(undefined);
  }, [loadSystemState]);

  return (
    <ConfirmProvider>
      <Routes>
        <Route
          path="*"
          element={
            <TeacherLayout
              health={health}
              healthError={healthError}
              network={network}
              finishedExamId={finishedExamId}
              addressChanged={addressChanged}
              onDismissAddressChange={() => setAddressChanged(false)}
            >
              <Routes>
                <Route path="/" element={<HomePage network={network} networkIp={selectedIp} onSelectIp={handleSelectIp} />} />
                <Route path="/classes" element={<ClassesPage />} />
                <Route path="/sets" element={<SetListPage />} />
                <Route path="/sets/:setId" element={<SetPage />} />
                <Route path="/exams/new" element={<NewExamPage />} />
                <Route path="/exams/:examId" element={<ExamPage networkIp={selectedIp} onWifiSwitched={handleWifiSwitched} onFinished={setFinishedExamId} />} />
                <Route path="/exams/:examId/paper" element={<PaperBridgePage />} />
                <Route path="/results" element={<ResultsAddress />} />
                <Route
                  path="/settings"
                  element={<SettingsPage health={health} network={network} onSelectIp={handleSelectIp} onWifiSwitched={handleWifiSwitched} />}
                />
                <Route path="/questions" element={<Navigate to="/sets" replace />} />
                <Route path="/lan-help" element={<Navigate to="/settings" replace />} />
                <Route path="/exams/:examId/waiting" element={<OldRoomAddress />} />
                <Route path="*" element={<Navigate to="/" replace />} />
              </Routes>
            </TeacherLayout>
          }
        />
      </Routes>
    </ConfirmProvider>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AppKeyGate>
        <AppRoutes />
      </AppKeyGate>
    </BrowserRouter>
  );
}
