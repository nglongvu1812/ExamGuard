import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { Link, MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { examApi, questionSetApi, rosterApi, type ExamDetailDTO } from "../../../api/client";
import { ConfirmProvider } from "../../../components/ConfirmDialog";
import { exam } from "../../../test/teacherFixtures";
import { ExamListPage, firstVisit } from "./ExamListPage";

const running = exam({ exam_id: "r", title: "Đang thi giả", status: "RUNNING", remaining_s: 522 });
const done = exam({ exam_id: "d", title: "Giữa kỳ giả", status: "PUBLISHED", start_at: "2026-12-20T00:00:00Z" });
const hidden = exam({ exam_id: "h", title: "Buổi đã ẩn", status: "CLOSED", archived_at: "2026-12-21T00:00:00Z" });

function serve(exams: ExamDetailDTO[], { classes = 1, sets = 1 } = {}) {
  vi.spyOn(examApi, "listExams").mockImplementation(async (all) => exams.filter((e) => all || !e.archived_at));
  vi.spyOn(rosterApi, "listClasses").mockResolvedValue(
    Array.from({ length: classes }, () => ({
      id: "c1",
      name: "12A9",
      academic_year: "2026-2027",
      student_count: 40,
      archived: false,
    }))
  );
  vi.spyOn(questionSetApi, "list").mockResolvedValue(
    Array.from({ length: sets }, () => ({
      id: "set",
      title: "Hàm số",
      question_count: 3,
      waiting_count: 0,
      archived_at: null,
      created_at: "2026-12-20T00:00:00Z",
    }))
  );
}

async function open() {
  render(
    <ConfirmProvider>
      <MemoryRouter initialEntries={["/"]}>
        <Link to="/">Về danh sách</Link>
        <Routes>
          <Route path="/" element={<ExamListPage />} />
          <Route path="/exams/:examId" element={<p>Trong buổi thi</p>} />
        </Routes>
      </MemoryRouter>
    </ConfirmProvider>
  );
  await act(async () => void (await new Promise((r) => setTimeout(r, 0))));
}

beforeEach(() => {
  firstVisit.pending = false;
});
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

it("lists the open exam first", async () => {
  serve([done, running]);
  await open();
  const open_ = screen.getByRole("region", { name: "Đang mở" });
  expect(within(open_).getByText("Đang thi giả, lớp 12A9")).toBeInTheDocument();
  expect(within(open_).getByText("Đang thi, còn 9 phút")).toBeInTheDocument();
  expect(within(open_).getByRole("link", { name: "Vào phòng" })).toHaveAttribute("href", "/exams/r");
  const finished = screen.getByRole("region", { name: "Đã xong" });
  expect(open_.compareDocumentPosition(finished)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  expect(within(finished).getByText("Đã công bố")).toBeInTheDocument();
  expect(within(finished).getByRole("link", { name: "Mở Giữa kỳ giả" })).toHaveAttribute("href", "/exams/d");
  expect(screen.getByRole("link", { name: "Tạo buổi thi" })).toHaveAttribute("href", "/exams/new");
});

it("hides archived exams until asked, and brings one back", async () => {
  serve([done, hidden]);
  const restore = vi.spyOn(examApi, "restoreExam").mockResolvedValue(exam());
  await open();
  expect(screen.queryByText("Buổi đã ẩn")).toBeNull();
  fireEvent.click(screen.getByLabelText("Hiện buổi thi đã ẩn"));
  fireEvent.click(await screen.findByRole("button", { name: "Khôi phục Buổi đã ẩn" }));
  expect(restore).toHaveBeenCalledWith("h");
});

it("opens the unfinished exam once", async () => {
  firstVisit.pending = true;
  serve([running, done]);
  await open();
  expect(await screen.findByText("Trong buổi thi")).toBeInTheDocument();
  fireEvent.click(screen.getByText("Về danh sách"));
  expect(await screen.findByRole("region", { name: "Đang mở" })).toBeInTheDocument();
  await act(async () => void (await new Promise((r) => setTimeout(r, 20))));
  expect(screen.queryByText("Trong buổi thi")).toBeNull();
});

it("does not jump into an exam opened later", async () => {
  firstVisit.pending = true;
  serve([done]);
  await open();
  cleanup();
  serve([running, done]);
  await open();
  expect(screen.getByRole("region", { name: "Đang mở" })).toBeInTheDocument();
});

it("first run shows the three things to do", async () => {
  serve([], { classes: 0, sets: 0 });
  await open();
  const steps = screen.getByRole("list", { name: "Ba việc để có buổi thi đầu tiên" });
  expect(within(steps).getAllByRole("listitem")).toHaveLength(3);
  expect(within(steps).getByRole("link", { name: "Nhập danh sách lớp" })).toHaveAttribute("href", "/classes");
  expect(within(steps).getByRole("link", { name: "Nhập đề" })).toHaveAttribute("href", "/sets");
  expect(screen.queryByRole("link", { name: "Tạo buổi thi" })).toBeNull();
});

it("a finished step is marked done", async () => {
  serve([], { classes: 1, sets: 0 });
  await open();
  const steps = screen.getByRole("list", { name: "Ba việc để có buổi thi đầu tiên" });
  expect(within(steps).queryByRole("link", { name: "Nhập danh sách lớp" })).toBeNull();
  expect(within(steps).getByText("Đã có danh sách lớp")).toBeInTheDocument();
});

it("keeps the list while the server is away", async () => {
  vi.useFakeTimers();
  serve([done]);
  render(
    <ConfirmProvider>
      <MemoryRouter>
        <ExamListPage />
      </MemoryRouter>
    </ConfirmProvider>
  );
  await act(async () => void (await vi.advanceTimersByTimeAsync(10)));
  vi.mocked(examApi.listExams).mockRejectedValue(new Error("Failed to fetch"));
  await act(async () => void (await vi.advanceTimersByTimeAsync(6_000)));
  expect(screen.getByText("Giữa kỳ giả")).toBeInTheDocument();
});
