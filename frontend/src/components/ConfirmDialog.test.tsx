import { act, fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ConfirmProvider, useConfirm, type ConfirmOptions } from "./ConfirmDialog";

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
    const cancel = screen.getByRole("button", { name: "Hủy" });
    const ok = screen.getByRole("button", { name: "Đóng phòng" });
    expect(cancel).toHaveFocus();
    fireEvent.keyDown(screen.getByRole("alertdialog"), { key: "Tab" });
    expect(ok).toHaveFocus();
    fireEvent.keyDown(screen.getByRole("alertdialog"), { key: "Tab" });
    expect(cancel).toHaveFocus();
  });
});
