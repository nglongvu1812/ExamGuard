import { act, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { ApiError, updateApi, type UpdateStatusDTO } from "../../../api/client";
import { UpdateNotice, Updates } from "./Updates";

const base: UpdateStatusDTO = {
  current_version: "1.0.0",
  can_install: true,
  auto_check: true,
  state: "current",
  latest_version: null,
  notes: "",
  size_bytes: 0,
  downloaded_bytes: 0,
  message: null,
  installed: null,
};
const newer: UpdateStatusDTO = { ...base, state: "available", latest_version: "1.0.1", notes: "Sửa lỗi in.", size_bytes: 52_000_000 };
const settle = () => act(async () => void (await new Promise((r) => setTimeout(r, 0))));

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

const show = async (status: UpdateStatusDTO) => {
  vi.spyOn(updateApi, "get").mockResolvedValue(status);
  render(<Updates />);
  await settle();
};

it("offers the new version with its size and what changed", async () => {
  await show(newer);
  const install = vi.spyOn(updateApi, "install").mockResolvedValue({ ...newer, state: "downloading" });
  expect(screen.getByText("Đã có bản 1.0.1, tải khoảng 52 MB.")).toBeInTheDocument();
  expect(screen.getByText("Sửa lỗi in.")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Cập nhật và mở lại app" }));
  await settle();
  expect(install).toHaveBeenCalledOnce();
  expect(screen.getByRole("progressbar")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Cập nhật và mở lại app" })).toBeNull();
});

it("stays calm without Internet", async () => {
  await show({ ...base, state: "unreachable" });
  expect(screen.getByText(/Chưa hỏi được có bản mới hay không/)).toBeInTheDocument();
  expect(screen.queryByRole("alert")).toBeNull();
});

it("says why an update did not go in", async () => {
  await show({ ...newer, state: "failed", message: "Ổ đĩa không còn đủ chỗ trống để cập nhật." });
  expect(screen.getByRole("alert")).toHaveTextContent("Ổ đĩa không còn đủ chỗ trống");
  expect(screen.getByRole("button", { name: "Cập nhật và mở lại app" })).toBeEnabled();
});

it("shows the server's words when a room is open", async () => {
  await show(base);
  vi.spyOn(updateApi, "check").mockRejectedValue(new ApiError("Đang có buổi thi.", 409, null));
  fireEvent.click(screen.getByRole("button", { name: "Kiểm tra bản mới" }));
  await settle();
  expect(screen.getByRole("alert")).toHaveTextContent("Đang có buổi thi.");
});

it("lets the teacher stop the app from asking by itself", async () => {
  await show(base);
  const save = vi.spyOn(updateApi, "setAutoCheck").mockResolvedValue({ ...base, auto_check: false });
  fireEvent.click(screen.getByRole("checkbox", { name: /Tự hỏi/ }));
  await settle();
  expect(save).toHaveBeenCalledWith(false);
  expect(screen.getByRole("checkbox", { name: /Tự hỏi/ })).not.toBeChecked();
});

it("tells the teacher the app is reopening when the server goes away", async () => {
  await show({ ...newer, state: "installing" });
  vi.mocked(updateApi.get).mockRejectedValue(new TypeError("Failed to fetch"));
  await act(async () => void (await new Promise((r) => setTimeout(r, 1200))));
  expect(screen.getByRole("status")).toHaveTextContent("App đang đóng và mở lại");
});

it("tells once how the last update ended", async () => {
  await show({ ...base, installed: "failed" });
  expect(screen.getByRole("alert")).toHaveTextContent("vẫn dùng bản cũ");
});

it("points to a new version from the first page, and only then", async () => {
  vi.spyOn(updateApi, "get").mockResolvedValue(newer);
  const { unmount } = render(<UpdateNotice />, { wrapper: MemoryRouter });
  await settle();
  expect(screen.getByRole("link", { name: /1\.0\.1/ })).toHaveAttribute("href", "/settings");
  unmount();
  vi.mocked(updateApi.get).mockResolvedValue(base);
  const { container } = render(<UpdateNotice />, { wrapper: MemoryRouter });
  await settle();
  expect(container).toBeEmptyDOMElement();
});
