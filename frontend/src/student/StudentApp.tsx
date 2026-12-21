import { useEffect, useState } from "react";
import { systemApi, type HealthResponse } from "../api/client";
import { StudentJoinShell } from "../pages/student/StudentJoinShell";

export function StudentApp() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);

  useEffect(() => {
    systemApi
      .getHealth()
      .then((h) => {
        setHealth(h);
        setHealthError(null);
      })
      .catch((err: unknown) => {
        setHealthError(err instanceof Error ? err.message : "Không thể kết nối máy chủ");
      });
  }, []);

  return <StudentJoinShell health={health} healthError={healthError} />;
}
