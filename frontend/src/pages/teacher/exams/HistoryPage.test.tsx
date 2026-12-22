import { act, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { ApiError, examApi, rosterApi, type ExamDetailDTO } from "../../../api/client";
import { classroom, exam } from "../../../test/teacherFixtures";
import { HistoryPage } from "./HistoryPage";

const running = exam({ exam_id: "r", title: "Đang thi giả", status: "RUNNING" });
const done = exam({ exam_id: "d", title: "Giữa kỳ giả", status: "PUBLISHED", start_at: "2026-12-20T00:00:00Z" });
const hidden = exam({ exam_id: "h", title: "Buổi đã ẩn", status: "CLOSED", archived_at: "2026-12-21T00:00:00Z" });

async function open(exams: ExamDetailDTO[]) {
  vi.spyOn(examApi, "listExams").mockImplementation(async (all) => exams.filter((e) => all || !e.archived_at));
  vi.spyOn(rosterApi, "listClasses").mockResolvedValue([classroom()]);
  render(
    <MemoryRouter>
      <HistoryPage />
    </MemoryRouter>
  );
  await act(async () => void (await new Promise((r) => setTimeout(r, 0))));
}

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

it("lists finished exams only, with a way into each", async () => {
  await open([running, done]);
  expect(screen.getByText("Đã công bố")).toBeInTheDocument();
  expect(screen.getByText("12A9")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Mở Giữa kỳ giả" })).toHaveAttribute("href", "/exams/d");
  expect(screen.queryByText("Đang thi giả")).toBeNull();
});

it("hides archived exams until asked, and brings one back", async () => {
  await open([done, hidden]);
  const restore = vi.spyOn(examApi, "restoreExam").mockResolvedValue(exam());
  expect(screen.queryByText("Buổi đã ẩn")).toBeNull();
  fireEvent.click(screen.getByLabelText("Hiện buổi thi đã ẩn"));
  fireEvent.click(await screen.findByRole("button", { name: "Khôi phục Buổi đã ẩn" }));
  expect(restore).toHaveBeenCalledWith("h");
  restore.mockRejectedValue(new ApiError("Chưa khôi phục được.", 409, null));
  fireEvent.click(screen.getByRole("button", { name: "Khôi phục Buổi đã ẩn" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Chưa khôi phục được.");
});

it("says so when nothing is finished yet", async () => {
  await open([running]);
  expect(screen.getByText("Chưa có buổi thi nào đã xong.")).toBeInTheDocument();
});

it("keeps the list while the server is away", async () => {
  vi.useFakeTimers();
  vi.spyOn(examApi, "listExams").mockResolvedValue([done]);
  vi.spyOn(rosterApi, "listClasses").mockResolvedValue([classroom()]);
  render(
    <MemoryRouter>
      <HistoryPage />
    </MemoryRouter>
  );
  await act(async () => void (await vi.advanceTimersByTimeAsync(10)));
  vi.mocked(examApi.listExams).mockRejectedValue(new Error("Failed to fetch"));
  await act(async () => void (await vi.advanceTimersByTimeAsync(6_000)));
  expect(screen.getByText("Giữa kỳ giả")).toBeInTheDocument();
});
