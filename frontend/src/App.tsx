import { useCallback, useEffect, useRef, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes, useParams } from "react-router-dom";
import {
  systemApi,
  type HealthResponse,
  type NetworkStatusResponse,
} from "./api/client";
import { AppKeyGate } from "./admin/AppKeyGate";
import { ConfirmProvider } from "./components/ConfirmDialog";
import { TeacherLayout } from "./layouts/TeacherLayout";
import { ClassesPage } from "./pages/teacher/ClassesPage";
import { DashboardPage } from "./pages/teacher/DashboardPage";
import { LanHelpPage } from "./pages/teacher/LanHelpPage";
import { PaperBridgePage } from "./pages/teacher/PaperBridgePage";
import { QuestionBankPage } from "./pages/teacher/QuestionBankPage";
import { ResultsAuditPage } from "./pages/teacher/ResultsAuditPage";
import { SettingsBackupPage } from "./pages/teacher/SettingsBackupPage";
import { WaitingRoomPage } from "./pages/teacher/WaitingRoomPage";

const NETWORK_POLL_MS = 10_000;

function OldRoomAddress() {
  const { examId = "" } = useParams();
  return <Navigate to={`/exams/${encodeURIComponent(examId)}`} replace />;
}

export function AppRoutes() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [network, setNetwork] = useState<NetworkStatusResponse | null>(null);
  const [networkError, setNetworkError] = useState<string | null>(null);
  const [selectedIp, setSelectedIp] = useState<string | undefined>(undefined);

  // Address phones were last given, per chosen interface: a change means the QR in their hands is stale.
  const lastAddress = useRef<{ ip: string | undefined; host: string } | null>(null);
  const [addressChanged, setAddressChanged] = useState(false);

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
      if (last && last.ip === ip && last.host !== host) setAddressChanged(true);
      lastAddress.current = { ip, host };
      setNetwork(n);
      setNetworkError(null);
    } catch (err) {
      setNetwork(null);
      setNetworkError(err instanceof Error ? err.message : "Không thể kiểm tra mạng LAN");
    }
  }, []);

  useEffect(() => {
    void loadSystemState(selectedIp);
    const timer = window.setInterval(() => void loadSystemState(selectedIp), NETWORK_POLL_MS);
    return () => window.clearInterval(timer);
  }, [loadSystemState, selectedIp]);

  const handleSelectIp = (ip: string) => {
    setSelectedIp(ip || undefined);
  };

  return (
    <ConfirmProvider>
      <Routes>
        <Route
          path="*"
          element={
            <TeacherLayout
                health={health}
                healthError={healthError}
                addressChanged={addressChanged}
                onDismissAddressChange={() => setAddressChanged(false)}
              >
              <Routes>
                <Route
                  path="/"
                  element={
                    <DashboardPage
                      health={health}
                      network={network}
                      networkError={networkError}
                      onSelectIp={handleSelectIp}
                      onRefresh={() => void loadSystemState(selectedIp)}
                    />
                  }
                />
                <Route path="/classes" element={<ClassesPage />} />
                <Route path="/sets" element={<QuestionBankPage />} />
                <Route path="/sets/:setId" element={<QuestionBankPage />} />
                <Route path="/exams/new" element={<WaitingRoomPage />} />
                <Route path="/exams/:examId" element={<WaitingRoomPage />} />
                <Route path="/paper" element={<PaperBridgePage />} />
                <Route path="/results" element={<ResultsAuditPage />} />
                <Route
                  path="/settings"
                  element={
                    <div className="space-y-10">
                      <SettingsBackupPage health={health} />
                      <LanHelpPage network={network} onSelectIp={handleSelectIp} />
                    </div>
                  }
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
