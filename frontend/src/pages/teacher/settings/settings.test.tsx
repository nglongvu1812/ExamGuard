import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { ApiError, auditApi, backupApi, monitoringApi, systemApi, updateApi } from "../../../api/client";
import { AppRoutes } from "../../../App";

const settle = () => act(async () => void (await new Promise((r) => setTimeout(r, 0))));
const section = (name: string) => within(screen.getByRole("region", { name }));
const net = (ip: string) => ({
  port: 8000,
  selected_url: `http://${ip}:8000/join`,
  qr_svg: "<svg></svg>",
  interfaces: [
    { name: "Wi-Fi", ip: "192.168.1.10", url: "http://192.168.1.10:8000/join", kind: "wifi" as const, recommended: true },
    { name: "en5", ip: "10.0.0.7", url: "http://10.0.0.7:8000/join", kind: "ethernet" as const, recommended: false },
  ],
  firewall_guide: ["Máy của thầy/cô và điện thoại dùng chung một mạng Wi-Fi."],
  offline_ready: true,
});
const policy = { heartbeat_s: 3, suspected_s: 5, disconnect_s: 15, lock_after_s: 0, grace_submit_s: 30 };
const backup = {
  id: "bk",
  created_at: "2026-12-20T00:00:00Z",
  schema_version: "0011",
  sha256: "abcdef",
  location: "examguard_1.zip",
  record_counts: { exams: 1 },
  verified_at: null,
};
const log = {
  valid: true,
  event_count: 12,
  broken_event_id: null,
  limitation_note: "",
  recent_events: [
    {
      id: 12,
      actor_type: "teacher",
      actor_id: "1",
      action: "CLOSE_EXAM",
      target_type: "exam",
      target_id: "ex",
      before_hash: "",
      after_hash: "",
      event_hash: "abc",
      created_at: "2026-12-20T00:00:00Z",
      details: {},
    },
  ],
};

beforeEach(() => {
  vi.spyOn(systemApi, "getHealth").mockResolvedValue({
    status: "ok",
    app_name: "ExamGuard",
    app_version: "0.4.0",
    db_ok: true,
    db_journal_mode: "wal",
    data_dir_writable: true,
    server_time_utc: "2026-12-20T00:00:00Z",
  });
  vi.spyOn(systemApi, "getNetworkStatus").mockImplementation(async (ip) => net(ip ?? "192.168.1.10"));
  vi.spyOn(backupApi, "listBackups").mockResolvedValue([backup]);
  vi.spyOn(auditApi, "verifyChain").mockResolvedValue(log);
  vi.spyOn(monitoringApi, "getDefaults").mockResolvedValue(policy);
  vi.spyOn(updateApi, "get").mockResolvedValue({
    current_version: "0.4.0",
    can_install: true,
    auto_check: true,
    state: "current",
    latest_version: null,
    notes: "",
    size_bytes: 0,
    downloaded_bytes: 0,
    message: null,
    installed: null,
  });
});
afterEach(() => vi.restoreAllMocks());

const openSettings = async () => {
  render(
    <MemoryRouter initialEntries={["/settings"]}>
      <AppRoutes />
    </MemoryRouter>
  );
  await settle();
  await settle();
};

it("có đúng năm phần", async () => {
  await openSettings();
  expect(screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent)).toEqual([
    "Sao lưu",
    "Mạng Wi-Fi",
    "Ngưỡng mất kết nối",
    "Nhật ký",
    "Phiên bản",
  ]);
  expect(section("Phiên bản").getByText(/0\.4\.0/)).toBeInTheDocument();
});

it("sao lưu ngay, và kiểm tra một bản", async () => {
  const create = vi.spyOn(backupApi, "createBackup").mockResolvedValue(backup);
  const verify = vi.spyOn(backupApi, "verifyBackupDryRun").mockResolvedValue({
    manifest_id: "bk",
    archive_name: "examguard_1.zip",
    schema_version: "0011",
    checksum_valid: true,
    sqlite_integrity_ok: true,
    record_counts: { exams: 2, submissions: 40 },
    dry_run: true,
  });
  await openSettings();
  const part = section("Sao lưu");
  fireEvent.click(part.getByRole("button", { name: "Sao lưu ngay" }));
  await settle();
  expect(create).toHaveBeenCalledTimes(1);
  expect(part.getByRole("status")).toHaveTextContent("Đã sao lưu vào tệp examguard_1.zip");
  fireEvent.click(part.getByRole("button", { name: "Kiểm tra examguard_1.zip" }));
  await settle();
  expect(verify).toHaveBeenCalledWith("bk");
  expect(part.getByRole("status")).toHaveTextContent("dùng được: 2 buổi thi, 40 bài nộp");
  verify.mockRejectedValue(new ApiError("Dữ liệu trong bản sao lưu bị hỏng.", 400, null));
  fireEvent.click(part.getByRole("button", { name: "Kiểm tra examguard_1.zip" }));
  await settle();
  expect(part.getByRole("alert")).toHaveTextContent("Dữ liệu trong bản sao lưu bị hỏng.");
  expect(part.queryByRole("status")).toBeNull();
});

it("picking another network address updates the QR address", async () => {
  await openSettings();
  const part = section("Mạng Wi-Fi");
  expect(part.getByText("http://192.168.1.10:8000")).toBeInTheDocument();
  expect(part.getByRole("radio", { name: /192\.168\.1\.10/ })).toBeChecked();
  fireEvent.click(part.getByRole("radio", { name: /10\.0\.0\.7/ }));
  await settle();
  expect(systemApi.getNetworkStatus).toHaveBeenLastCalledWith("10.0.0.7");
  expect(part.getByText("http://10.0.0.7:8000")).toBeInTheDocument();
  expect(part.getByRole("radio", { name: /10\.0\.0\.7/ })).toBeChecked();
});

it("đổi ngưỡng mặc định, giữ nguyên phần không hiện", async () => {
  const save = vi.spyOn(monitoringApi, "setDefaults").mockImplementation(async (p) => p);
  await openSettings();
  const part = section("Ngưỡng mất kết nối");
  expect(part.getByLabelText("Tự tạm khóa bài khi mất mạng lâu")).not.toBeChecked();
  fireEvent.change(part.getByLabelText("Báo mất mạng sau (giây)"), { target: { value: "20" } });
  fireEvent.click(part.getByRole("button", { name: "Lưu ngưỡng" }));
  await settle();
  expect(save).toHaveBeenLastCalledWith({ ...policy, disconnect_s: 20 });
  expect(part.getByRole("status")).toHaveTextContent("Đã lưu");
  fireEvent.click(part.getByLabelText("Tự tạm khóa bài khi mất mạng lâu"));
  fireEvent.change(part.getByLabelText("Tạm khóa sau (giây)"), { target: { value: "90" } });
  fireEvent.click(part.getByRole("button", { name: "Lưu ngưỡng" }));
  await settle();
  expect(save).toHaveBeenLastCalledWith({ ...policy, disconnect_s: 20, lock_after_s: 90 });
});

it("nhật ký ghi bằng câu, và báo khi bị sai lệch", async () => {
  await openSettings();
  const part = section("Nhật ký");
  expect(part.getByText("Nhật ký còn nguyên vẹn, 12 việc đã ghi.")).toBeInTheDocument();
  expect(part.getByText("Đóng phòng thu bài")).toBeInTheDocument();
  vi.mocked(auditApi.verifyChain).mockResolvedValue({ ...log, valid: false, broken_event_id: 7 });
  fireEvent.click(part.getByRole("button", { name: "Kiểm tra lại" }));
  await settle();
  expect(part.getByRole("alert")).toHaveTextContent("Nhật ký bị sai lệch từ việc số 7");
});
