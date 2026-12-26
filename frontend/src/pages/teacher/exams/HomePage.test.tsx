import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { Link, MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import {
  examApi,
  monitoringApi,
  questionSetApi,
  roomApi,
  rosterApi,
  type ExamDetailDTO,
  type NetworkStatusResponse,
} from "../../../api/client";
import { classroom, exam, questionSet, snapshot, student } from "../../../test/teacherFixtures";
import { firstVisit, HomePage } from "./HomePage";

const running = exam({ exam_id: "r", title: "Đang thi giả", status: "RUNNING", remaining_s: 522 });
const done = exam({ exam_id: "d", title: "Giữa kỳ giả", status: "PUBLISHED" });
const network: NetworkStatusResponse = {
  port: 8000,
  selected_url: "http://192.168.1.10:8000/join",
  qr_svg: "<svg></svg>",
  interfaces: [
    { name: "Wi-Fi", ip: "192.168.1.10", url: "http://192.168.1.10:8000/join", kind: "wifi", recommended: true },
    { name: "en5", ip: "10.0.0.7", url: "http://10.0.0.7:8000/join", kind: "ethernet", recommended: false },
  ],
  firewall_guide: [],
  offline_ready: true,
};

function serve(exams: ExamDetailDTO[], { classes = 1, sets = 1 } = {}) {
  vi.spyOn(examApi, "listExams").mockResolvedValue(exams);
  vi.spyOn(rosterApi, "listClasses").mockResolvedValue(Array.from({ length: classes }, () => classroom()));
  vi.spyOn(questionSetApi, "list").mockResolvedValue(
    Array.from({ length: sets }, () => questionSet({ waiting_count: 2 }))
  );
  vi.spyOn(monitoringApi, "getSnapshot").mockResolvedValue(
    snapshot({
      roster: [
        student(),
        student({ student_id: "s2", attempt_id: "a2", attempt_state: "SUBMITTED" }),
        student({ student_id: "s3", attempt_id: null, attempt_state: "NOT_JOINED" }),
      ],
    })
  );
  vi.spyOn(roomApi, "joinLink").mockResolvedValue({
    room_code: "PHONG1",
    url: "http://192.168.1.10:8000/join?room=PHONG1",
    short_url: "http://192.168.1.10:8000",
    own_wifi: null,
    qr_svg: "<svg></svg>",
  });
}

const onSelectIp = vi.fn();
const settle = (ms = 0) => act(async () => void (await new Promise((r) => setTimeout(r, ms))));

async function open(net: NetworkStatusResponse | null = network) {
  render(
    <MemoryRouter initialEntries={["/"]}>
      <Link to="/">Về tổng quan</Link>
      <Routes>
        <Route path="/" element={<HomePage network={net} onSelectIp={onSelectIp} />} />
        <Route path="/exams/:examId" element={<p>Trong buổi thi</p>} />
      </Routes>
    </MemoryRouter>
  );
  await settle();
  await settle();
}

beforeEach(() => {
  firstVisit.pending = false;
});
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

it("shows the open exam with its numbers and its own QR, not the finished ones", async () => {
  serve([done, running]);
  await open();
  const open_ = within(screen.getByRole("region", { name: "Đang mở" }));
  expect(open_.getByText("Đang thi giả, lớp 12A9")).toBeInTheDocument();
  expect(open_.getByText("Đang thi, còn 9 phút. 1 em đang làm, 1 em đã nộp.")).toBeInTheDocument();
  expect(open_.getByRole("link", { name: "Vào lại phòng thi" })).toHaveAttribute("href", "/exams/r");
  expect(screen.queryByText(/Giữa kỳ giả/)).toBeNull();
  expect(screen.getByLabelText("Mã QR vào phòng PHONG1")).toBeInTheDocument();
  expect(roomApi.joinLink).toHaveBeenCalledWith("r", undefined);
  expect(screen.getByRole("link", { name: "Tạo bài kiểm tra" })).toHaveAttribute("href", "/exams/new");
});

it("the exam still shows when its numbers cannot be read", async () => {
  serve([running]);
  vi.mocked(monitoringApi.getSnapshot).mockRejectedValue(new TypeError("Failed to fetch"));
  await open();
  expect(screen.getByText("Đang thi, còn 9 phút.")).toBeInTheDocument();
});

it("with no open room the QR only leads to the student page", async () => {
  serve([done]);
  await open();
  expect(screen.queryByRole("region", { name: "Đang mở" })).toBeNull();
  expect(roomApi.joinLink).not.toHaveBeenCalled();
  expect(screen.getByLabelText("Mã QR vào trang học sinh")).toBeInTheDocument();
});

it("opens the unfinished exam once", async () => {
  firstVisit.pending = true;
  serve([running, done]);
  await open();
  expect(await screen.findByText("Trong buổi thi")).toBeInTheDocument();
  fireEvent.click(screen.getByText("Về tổng quan"));
  expect(await screen.findByRole("region", { name: "Đang mở" })).toBeInTheDocument();
  await settle(20);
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

it("the three steps carry real numbers", async () => {
  serve([running]);
  await open();
  const steps = within(screen.getByRole("list", { name: "Quy trình 3 bước" })).getAllByRole("listitem");
  expect(steps.map((s) => within(s).getByRole("link").getAttribute("href"))).toEqual(["/classes", "/sets", "/exams/new"]);
  expect(steps[0]).toHaveTextContent("1 lớp, 40 học sinh");
  expect(steps[1]).toHaveTextContent("1 đề, 2 câu chờ xem");
  expect(steps[2]).toHaveTextContent("1 buổi đang mở");
});

it("first run says what is missing and offers no exam yet", async () => {
  serve([], { classes: 0, sets: 0 });
  await open();
  const steps = within(screen.getByRole("list", { name: "Quy trình 3 bước" })).getAllByRole("listitem");
  expect(steps[0]).toHaveTextContent("Chưa có lớp nào");
  expect(steps[1]).toHaveTextContent("Chưa có đề nào");
  expect(steps[2]).toHaveTextContent("Cần có lớp và đề trước");
  expect(screen.queryByRole("link", { name: /Tạo bài kiểm tra/ })).toBeNull();
});

it("the student address can be changed and copied", async () => {
  serve([]);
  const write = vi.fn().mockResolvedValue(undefined);
  vi.stubGlobal("navigator", { clipboard: { writeText: write } });
  try {
    await open();
    expect(screen.getByText("http://192.168.1.10:8000")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Mạng đang dùng"), { target: { value: "10.0.0.7" } });
    expect(onSelectIp).toHaveBeenCalledWith("10.0.0.7");
    fireEvent.click(screen.getByRole("button", { name: "Sao chép" }));
    await settle();
    expect(write).toHaveBeenCalledWith("http://192.168.1.10:8000");
    expect(screen.getByRole("status")).toHaveTextContent("Đã chép địa chỉ.");
    write.mockRejectedValue(new Error("NotAllowed"));
    fireEvent.click(screen.getByRole("button", { name: "Sao chép" }));
    await settle();
    expect(screen.getByRole("status")).toHaveTextContent("Chưa chép được");
  } finally {
    vi.unstubAllGlobals();
  }
});

it("says so when the laptop is on no network", async () => {
  serve([]);
  await open({ ...network, interfaces: [] });
  expect(screen.getByText(/Máy này chưa vào mạng nào/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Sao chép" })).toBeNull();
});

it("keeps the last picture while the server is away", async () => {
  vi.useFakeTimers();
  serve([running]);
  render(
    <MemoryRouter>
      <HomePage network={network} onSelectIp={onSelectIp} />
    </MemoryRouter>
  );
  await act(async () => void (await vi.advanceTimersByTimeAsync(10)));
  vi.mocked(examApi.listExams).mockRejectedValue(new Error("Failed to fetch"));
  await act(async () => void (await vi.advanceTimersByTimeAsync(6_000)));
  expect(screen.getByText("Đang thi giả, lớp 12A9")).toBeInTheDocument();
});
