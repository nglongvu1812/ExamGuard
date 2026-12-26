import { act, render } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { vi } from "vitest";
import { examApi, monitoringApi, roomApi, rosterApi, type RoomMonitoringSnapshotDTO } from "../api/client";
import { ConfirmProvider } from "../components/ConfirmDialog";
import { ExamPage } from "../pages/teacher/exams/ExamPage";
import { classroom, exam } from "./teacherFixtures";

export const tick = (ms = 0) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)));

const Where = () => <output data-testid="where">{useLocation().pathname}</output>;

/** The exam page over a fake server whose room is ``snap``; time only moves with ``tick``. */
export async function openExam(status: string, snap: RoomMonitoringSnapshotDTO, networkIp?: string) {
  vi.useFakeTimers();
  vi.spyOn(rosterApi, "listClasses").mockResolvedValue([classroom()]);
  vi.spyOn(roomApi, "joinLink").mockResolvedValue({
    room_code: "PHONG1",
    url: "http://192.168.1.5:8000/join?room=PHONG1",
    short_url: "http://192.168.1.5:8000",
    own_wifi: null,
    qr_svg: "<svg></svg>",
  });
  // A new object every time, as the real API returns
  vi.spyOn(examApi, "getExam").mockImplementation(async () =>
    exam({ status, is_paused: snap.is_paused, question_count: snap.question_count })
  );
  vi.spyOn(monitoringApi, "getSnapshot").mockImplementation(async () => ({ ...snap, status }));
  render(
    <ConfirmProvider>
      <MemoryRouter initialEntries={["/exams/ex"]}>
        <Routes>
          <Route path="/exams/:examId" element={<ExamPage networkIp={networkIp} />} />
          <Route path="*" element={null} />
        </Routes>
        <Where />
      </MemoryRouter>
    </ConfirmProvider>
  );
  await tick(50);
}
