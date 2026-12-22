import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, authApi, getStoredTeacherToken, signalTeacherSignedOut } from "../api/client";
import { AppKeyGate } from "./AppKeyGate";

describe("AppKeyGate", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.sessionStorage.clear();
    signalTeacherSignedOut();
    window.history.replaceState(null, "", "/");
  });

  it("trades the key in the address for a teacher token and hides the key", async () => {
    const appSession = vi.spyOn(authApi, "appSession").mockResolvedValue({ token: "tok-1" });
    window.history.replaceState(null, "", `/results#app-key=${"a".repeat(64)}`);

    render(
      <AppKeyGate>
        <p>Trang giáo viên</p>
      </AppKeyGate>
    );

    expect(await screen.findByText("Trang giáo viên")).toBeInTheDocument();
    expect(appSession).toHaveBeenCalledTimes(1);
    expect(appSession).toHaveBeenCalledWith("a".repeat(64));
    expect(window.location.hash).toBe("");
    expect(window.location.pathname).toBe("/results");
    expect(getStoredTeacherToken()).toBe("tok-1");
  });

  it("asks to open the app when there is no key and no token", () => {
    const appSession = vi.spyOn(authApi, "appSession");
    render(
      <AppKeyGate>
        <p>Trang giáo viên</p>
      </AppKeyGate>
    );
    expect(screen.getByText("Hãy mở bằng app ExamGuard")).toBeInTheDocument();
    expect(screen.queryByText("Trang giáo viên")).not.toBeInTheDocument();
    expect(appSession).not.toHaveBeenCalled();
  });

  it("goes back to the message when the server refuses the token", async () => {
    window.sessionStorage.setItem("eg_teacher_token", "old");
    render(
      <AppKeyGate>
        <p>Trang giáo viên</p>
      </AppKeyGate>
    );
    expect(screen.getByText("Trang giáo viên")).toBeInTheDocument();
    signalTeacherSignedOut();
    expect(await screen.findByText("Hãy mở bằng app ExamGuard")).toBeInTheDocument();
  });

  it("keeps the key and offers another try when the server has a passing fault", async () => {
    const appSession = vi
      .spyOn(authApi, "appSession")
      .mockRejectedValueOnce(new ApiError("Lỗi máy chủ", 500, null))
      .mockResolvedValue({ token: "tok-2" });
    window.history.replaceState(null, "", `/#app-key=${"b".repeat(64)}`);
    render(
      <AppKeyGate>
        <p>Trang giáo viên</p>
      </AppKeyGate>
    );
    fireEvent.click(await screen.findByRole("button", { name: "Thử lại" }));
    expect(await screen.findByText("Trang giáo viên")).toBeInTheDocument();
    expect(appSession).toHaveBeenLastCalledWith("b".repeat(64));
  });

  it("asks to open the app when the server refuses the key", async () => {
    vi.spyOn(authApi, "appSession").mockRejectedValue(new ApiError("Sai khóa", 401, null));
    window.history.replaceState(null, "", `/#app-key=${"c".repeat(64)}`);
    render(
      <AppKeyGate>
        <p>Trang giáo viên</p>
      </AppKeyGate>
    );
    expect(await screen.findByText("Hãy mở bằng app ExamGuard")).toBeInTheDocument();
  });
});
