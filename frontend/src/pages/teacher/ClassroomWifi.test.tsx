import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  auditApi,
  backupApi,
  monitoringApi,
  roomApi,
  systemApi,
  wifiApi,
  type NetworkStatusResponse,
} from "../../api/client";
import { AppRoutes } from "../../App";
import { wifiOff, wifiOn } from "../../test/classroomWifi";
import { openExam, tick } from "../../test/openExam";
import { snapshot, student } from "../../test/teacherFixtures";

const LIMIT = "Laptop thường chỉ nhận khoảng 8 máy.";
const button = (name: string) => screen.queryByRole("button", { name });
const press = async (name: string) => {
  fireEvent.click(screen.getByRole("button", { name }));
  await tick();
};
const students = (n: number) =>
  Array.from({ length: n }, (_, i) => student({ student_id: `s${i}`, full_name: `Em ${i}`, attempt_id: `a${i}` }));

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("phòng chờ", () => {
  it("bật rồi hiện mã, tên, mật khẩu và số máy", async () => {
    vi.spyOn(wifiApi, "get").mockResolvedValue(wifiOff());
    vi.spyOn(wifiApi, "start").mockResolvedValue(wifiOn());
    await openExam("WAITING", snapshot({ roster: [student({ attempt_id: null })] }));
    await press("Phát Wi-Fi từ máy này");
    const card = within(screen.getByRole("region", { name: "Wi-Fi của máy này" }));
    expect(card.getByLabelText("Mã QR vào Wi-Fi ExamGuard-AB23")).toBeInTheDocument();
    expect(card.getByText("ExamGuard-AB23")).toBeInTheDocument();
    expect(card.getByText("matkhau234")).toBeInTheDocument();
    expect(card.getByText("3 máy đang nối")).toBeInTheDocument();
    vi.mocked(wifiApi.get).mockResolvedValue(wifiOn({ connected: 5 }));
    await tick(5_000);
    expect(card.getByText("5 máy đang nối")).toBeInTheDocument();
  });

  it("lớp đông thì khuyên dùng bộ phát riêng trước khi bật, nhưng vẫn cho bật", async () => {
    vi.spyOn(wifiApi, "get").mockResolvedValue(wifiOff());
    await openExam("WAITING", snapshot({ roster: students(40) }));
    expect(screen.getByText(`${LIMIT} Lớp này có 40 em, nên dùng bộ phát Wi-Fi riêng.`)).toBeInTheDocument();
    expect(button("Phát Wi-Fi từ máy này")).toBeEnabled();
  });

  it("lớp tám em thì không nhắc", async () => {
    vi.spyOn(wifiApi, "get").mockResolvedValue(wifiOff());
    await openExam("WAITING", snapshot({ roster: students(8) }));
    expect(screen.queryByText(new RegExp(LIMIT))).toBeNull();
  });

  it("không bật được thì nói lý do của máy chủ", async () => {
    vi.spyOn(wifiApi, "get").mockResolvedValue(wifiOff());
    vi.spyOn(wifiApi, "start").mockRejectedValue(new ApiError("Máy này chưa phát được Wi-Fi. Thử lại.", 409, null));
    await openExam("WAITING", snapshot({ roster: [student({ attempt_id: null })] }));
    await press("Phát Wi-Fi từ máy này");
    expect(screen.getByRole("alert")).toHaveTextContent("Máy này chưa phát được Wi-Fi. Thử lại.");
  });

  it("đã có em vào phòng thì hỏi trước khi bật", async () => {
    vi.spyOn(wifiApi, "get").mockResolvedValue(wifiOff());
    const start = vi.spyOn(wifiApi, "start").mockResolvedValue(wifiOn());
    await openExam("WAITING", snapshot());
    await press("Phát Wi-Fi từ máy này");
    expect(screen.getByRole("alertdialog")).toHaveTextContent("Đã có 1 em vào phòng.");
    expect(start).not.toHaveBeenCalled();
    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Phát Wi-Fi" }));
    await tick();
    expect(start).toHaveBeenCalledTimes(1);
  });

  it("đang có buổi thi thì hỏi trước khi tắt", async () => {
    vi.spyOn(wifiApi, "get").mockResolvedValue(wifiOn({ exam_open: true }));
    const stop = vi.spyOn(wifiApi, "stop").mockResolvedValue(wifiOff());
    await openExam("WAITING", snapshot());
    await press("Tắt Wi-Fi");
    await press("Quay lại");
    expect(stop).not.toHaveBeenCalled();
    await press("Tắt Wi-Fi");
    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "Tắt Wi-Fi" }));
    await tick();
    expect(stop).toHaveBeenCalledTimes(1);
  });

  it("màn phóng to có hai mã khi đang phát, một mã khi không", async () => {
    vi.spyOn(wifiApi, "get").mockResolvedValue(wifiOn());
    await openExam("WAITING", snapshot());
    await press("Phóng to cho cả lớp xem");
    const poster = within(screen.getByRole("dialog", { name: "Mã vào phòng" }));
    expect(poster.getByText("1. Vào Wi-Fi")).toBeInTheDocument();
    expect(poster.getByLabelText("Mã QR vào Wi-Fi ExamGuard-AB23")).toBeInTheDocument();
    expect(poster.getByText("matkhau234")).toBeInTheDocument();
    expect(poster.getByText("2. Vào phòng thi")).toBeInTheDocument();
    expect(poster.getByLabelText("Mã QR vào phòng PHONG1")).toBeInTheDocument();
    expect(poster.getByText(/không có Internet thì vẫn chọn dùng mạng này/)).toBeInTheDocument();
    vi.mocked(wifiApi.get).mockResolvedValue(wifiOff());
    await tick(5_000);
    expect(poster.queryByText("1. Vào Wi-Fi")).toBeNull();
    expect(poster.getAllByRole("img")).toHaveLength(1);
  });

  it("Wi-Fi chưa có địa chỉ thì chưa đưa mã phòng ra, có thì đưa ngay", async () => {
    vi.spyOn(wifiApi, "get").mockResolvedValue(wifiOn());
    await openExam("WAITING", snapshot());
    const link = await roomApi.joinLink("ex");
    vi.mocked(roomApi.joinLink).mockResolvedValue({ ...link, own_wifi: "waiting" });
    await tick(10_000);
    expect(screen.queryByLabelText("Mã QR vào phòng PHONG1")).toBeNull();
    expect(screen.queryByText(link.short_url)).toBeNull();
    vi.mocked(roomApi.joinLink).mockResolvedValue(link);
    await tick(2_000);
    expect(screen.getByLabelText("Mã QR vào phòng PHONG1")).toBeInTheDocument();
  });

  it("chờ mãi không có địa chỉ thì cảnh báo cạnh mã phòng, cả ở màn phóng to", async () => {
    vi.spyOn(wifiApi, "get").mockResolvedValue(wifiOn());
    await openExam("WAITING", snapshot());
    const link = await roomApi.joinLink("ex");
    expect(screen.queryByText(/Mã phòng này không đi qua Wi-Fi của máy/)).toBeNull();
    vi.mocked(roomApi.joinLink).mockResolvedValue({ ...link, own_wifi: "missing" });
    await tick(10_000);
    expect(screen.getByLabelText("Mã QR vào phòng PHONG1")).toBeInTheDocument();
    expect(screen.getByText(/Mã phòng này không đi qua Wi-Fi của máy/)).toBeInTheDocument();
    await press("Phóng to cho cả lớp xem");
    const poster = within(screen.getByRole("dialog", { name: "Mã vào phòng" }));
    expect(poster.getByText(/Mã phòng này không đi qua Wi-Fi của máy/)).toBeInTheDocument();
  });

  it("Wi-Fi tự tắt lúc chờ thì chọn để tắt được", async () => {
    vi.spyOn(wifiApi, "get").mockResolvedValue(wifiOff({ exam_open: true, problem: "Wi-Fi của máy này đã tắt." }));
    const stop = vi.spyOn(wifiApi, "stop").mockResolvedValue(wifiOff({ exam_open: true }));
    await openExam("WAITING", snapshot());
    await press("Để tắt");
    expect(stop).toHaveBeenCalledTimes(1);
    expect(screen.queryByText("Wi-Fi của máy này đã tắt.")).toBeNull();
    expect(button("Để tắt")).toBeNull();
  });

  it("Mac hiện các bước bật tay, không có nút", async () => {
    vi.spyOn(wifiApi, "get").mockResolvedValue(wifiOff({ can_host: false, manual_steps: ["Bước một.", "Bước hai."] }));
    await openExam("WAITING", snapshot());
    expect(screen.getByText("Bước hai.")).toBeInTheDocument();
    expect(button("Phát Wi-Fi từ máy này")).toBeNull();
  });
});

describe("đang thi", () => {
  it("chỉ lên tiếng khi Wi-Fi vừa tắt, và phát lại được", async () => {
    vi.spyOn(wifiApi, "get").mockResolvedValue(wifiOn({ exam_open: true }));
    const start = vi.spyOn(wifiApi, "start").mockResolvedValue(wifiOn({ exam_open: true }));
    await openExam("RUNNING", snapshot());
    expect(button("Phát lại")).toBeNull();
    vi.mocked(wifiApi.get).mockResolvedValue(wifiOff({ exam_open: true, problem: "Wi-Fi của máy này đã tắt. Bật lại." }));
    await tick(5_000);
    const alert = screen.getByText(/Wi-Fi của máy này đã tắt/).closest("[role=alert]");
    expect(alert).toHaveTextContent("Các em dùng Wi-Fi này bị mất mạng là do máy này");
    await press("Phát lại");
    expect(start).toHaveBeenCalledTimes(1);
    expect(button("Phát lại")).toBeNull();
  });

  it("bỏ qua lời báo thì coi như thầy/cô muốn tắt", async () => {
    vi.spyOn(wifiApi, "get").mockResolvedValue(wifiOff({ exam_open: true, problem: "Wi-Fi của máy này đã tắt." }));
    const stop = vi.spyOn(wifiApi, "stop").mockResolvedValue(wifiOff({ exam_open: true }));
    await openExam("RUNNING", snapshot());
    await press("Để tắt");
    expect(stop).toHaveBeenCalledTimes(1);
    expect(button("Phát lại")).toBeNull();
  });
});

describe("Cài đặt", () => {
  const net = (ip: string): NetworkStatusResponse => ({
    port: 8000,
    selected_url: `http://${ip}:8000/join`,
    qr_svg: "<svg></svg>",
    interfaces: ["192.168.1.10", "10.0.0.7", "192.168.137.1"].map((address, i) => ({
      name: `Mạng ${i}`,
      ip: address,
      url: `http://${address}:8000/join`,
      kind: "wifi",
      recommended: address === ip,
    })),
    firewall_guide: [],
    offline_ready: true,
  });

  beforeEach(() => {
    vi.useFakeTimers();
    vi.spyOn(systemApi, "getHealth").mockResolvedValue({
      status: "ok",
      app_name: "ExamGuard",
      app_version: "0.4.0",
      db_ok: true,
      db_journal_mode: "wal",
      data_dir_writable: true,
      server_time_utc: "2026-12-20T00:00:00Z",
    });
    vi.spyOn(backupApi, "listBackups").mockResolvedValue([]);
    vi.spyOn(auditApi, "verifyChain").mockRejectedValue(new Error("not needed here"));
    vi.spyOn(monitoringApi, "getDefaults").mockRejectedValue(new Error("not needed here"));
  });

  it("bật Wi-Fi thì dùng địa chỉ mới, không báo là địa chỉ tự đổi", async () => {
    let hosting = false;
    vi.spyOn(systemApi, "getNetworkStatus").mockImplementation(async (ip) =>
      net(ip ?? (hosting ? "192.168.137.1" : "192.168.1.10"))
    );
    vi.spyOn(wifiApi, "get").mockImplementation(async () => (hosting ? wifiOn() : wifiOff()));
    vi.spyOn(wifiApi, "start").mockImplementation(async () => wifiOn());
    render(
      <MemoryRouter initialEntries={["/settings"]}>
        <AppRoutes />
      </MemoryRouter>
    );
    await tick(50);
    expect(screen.getByText(LIMIT, { exact: false })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("radio", { name: /10\.0\.0\.7/ }));
    await tick();
    await press("Phát Wi-Fi từ máy này");
    hosting = true; // Windows gives the address a moment later
    await act(async () => void (await vi.advanceTimersByTimeAsync(10_000)));
    expect(screen.getByRole("radio", { name: /192\.168\.137\.1/ })).toBeChecked();
    expect(screen.queryByText(/Địa chỉ Wi-Fi của máy vừa đổi/)).toBeNull();
  });

  it("phát lại thì gỡ lời báo địa chỉ đổi, vì địa chỉ cũ dùng lại", async () => {
    let ip = "192.168.137.1";
    vi.spyOn(systemApi, "getNetworkStatus").mockImplementation(async () => net(ip));
    vi.spyOn(wifiApi, "get").mockResolvedValue(wifiOff({ problem: "Wi-Fi của máy này đã tắt." }));
    vi.spyOn(wifiApi, "start").mockResolvedValue(wifiOn());
    render(
      <MemoryRouter initialEntries={["/settings"]}>
        <AppRoutes />
      </MemoryRouter>
    );
    await tick(50);
    ip = "192.168.1.10";
    await tick(10_000);
    expect(screen.getByText(/Địa chỉ Wi-Fi của máy vừa đổi/)).toBeInTheDocument();
    await press("Phát Wi-Fi từ máy này");
    expect(screen.queryByText(/Địa chỉ Wi-Fi của máy vừa đổi/)).toBeNull();
  });
});
