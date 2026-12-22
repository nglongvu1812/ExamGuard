import { act, fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ConfirmProvider, useAskReason, useConfirm, type ConfirmOptions } from "./ConfirmDialog";

const OPTS: ConfirmOptions = { title: "Đóng phòng", message: "Xác nhận ĐÓNG phòng ABC?", confirmLabel: "Đóng phòng" };

function Asker({ onAnswer }: { onAnswer: (yes: boolean) => void }) {
  const confirm = useConfirm();
  return (
    <button type="button" onClick={() => void confirm(OPTS).then(onAnswer)}>
      Hỏi
    </button>
  );
}

async function ask(): Promise<boolean[]> {
  const answers: boolean[] = [];
  render(
    <ConfirmProvider>
      <Asker onAnswer={(yes) => answers.push(yes)} />
    </ConfirmProvider>
  );
  fireEvent.click(screen.getByRole("button", { name: "Hỏi" }));
  await screen.findByRole("alertdialog", { name: "Đóng phòng" });
  return answers;
}

describe("ConfirmDialog", () => {
  it("answers yes when the teacher confirms", async () => {
    const answers = await ask();
    expect(screen.getByText("Xác nhận ĐÓNG phòng ABC?")).toBeInTheDocument();
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Đóng phòng" })));
    expect(answers).toEqual([true]);
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
  });

  it("answers no on Escape", async () => {
    const answers = await ask();
    await act(async () => fireEvent.keyDown(screen.getByRole("alertdialog"), { key: "Escape" }));
    expect(answers).toEqual([false]);
  });

  it("starts on Hủy and keeps Tab inside the dialog", async () => {
    await ask();
    const cancel = screen.getByRole("button", { name: "Quay lại" });
    const ok = screen.getByRole("button", { name: "Đóng phòng" });
    expect(cancel).toHaveFocus();
    fireEvent.keyDown(screen.getByRole("alertdialog"), { key: "Tab" });
    expect(ok).toHaveFocus();
    fireEvent.keyDown(screen.getByRole("alertdialog"), { key: "Tab" });
    expect(cancel).toHaveFocus();
  });
});

function ReasonAsker({ onAnswer }: { onAnswer: (reason: string | null) => void }) {
  const askReason = useAskReason();
  return (
    <button type="button" onClick={() => void askReason({ ...OPTS, initial: "Lý do mẫu" }).then(onAnswer)}>
      Hỏi
    </button>
  );
}

describe("useAskReason", () => {
  async function askReason(): Promise<(string | null)[]> {
    const answers: (string | null)[] = [];
    render(
      <ConfirmProvider>
        <ReasonAsker onAnswer={(reason) => answers.push(reason)} />
      </ConfirmProvider>
    );
    fireEvent.click(screen.getByRole("button", { name: "Hỏi" }));
    await screen.findByRole("alertdialog", { name: "Đóng phòng" });
    return answers;
  }

  it("trả lại lý do đã sửa, bỏ khoảng trắng thừa", async () => {
    const answers = await askReason();
    const input = screen.getByLabelText("Lý do");
    expect(input).toHaveFocus();
    expect(input).toHaveValue("Lý do mẫu");
    fireEvent.change(input, { target: { value: "  Đổi điện thoại " } });
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Đóng phòng" })));
    expect(answers).toEqual(["Đổi điện thoại"]);
  });

  it("lý do dưới 3 ký tự thì chưa xác nhận được", async () => {
    const answers = await askReason();
    fireEvent.change(screen.getByLabelText("Lý do"), { target: { value: " a " } });
    expect(screen.getByRole("button", { name: "Đóng phòng" })).toBeDisabled();
    await act(async () => fireEvent.submit(screen.getByLabelText("Lý do").closest("form")!));
    expect(answers).toEqual([]);
  });

  it("Hủy và Escape trả về null", async () => {
    const answers = await askReason();
    await act(async () => fireEvent.keyDown(screen.getByRole("alertdialog"), { key: "Escape" }));
    expect(answers).toEqual([null]);
  });

  it("Tab chỉ đi trong hộp", async () => {
    await askReason();
    const tab = (shiftKey = false) => fireEvent.keyDown(screen.getByRole("alertdialog"), { key: "Tab", shiftKey });
    tab();
    expect(screen.getByRole("button", { name: "Quay lại" })).toHaveFocus();
    tab();
    expect(screen.getByRole("button", { name: "Đóng phòng" })).toHaveFocus();
    tab();
    expect(screen.getByLabelText("Lý do")).toHaveFocus();
    tab(true);
    expect(screen.getByRole("button", { name: "Đóng phòng" })).toHaveFocus();
  });
});
