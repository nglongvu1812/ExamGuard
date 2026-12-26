import { fireEvent, render, screen, within } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { KeyPicker } from "./KeyPicker";
import { ShortAnswerBox, StatementPicker } from "./StudentAnswers";
import { answerText, isAnswered, isWholeKey, sameAnswers, withStatement } from "../lib/answerFormat";

const text = (value: string) => [{ type: "text" as const, text: value }];
const statements = ["a", "b", "c", "d"].map((l) => ({ option_id: `s${l}`, label: l, blocks: text(`ý ${l}`) }));

describe("dạng đáp án", () => {
  it("mỗi ý chỉ giữ một lựa chọn, theo thứ tự các ý", () => {
    let chosen = withStatement(statements, [], "sb", true);
    chosen = withStatement(statements, chosen, "sa", false);
    expect(chosen).toEqual(["sa:false", "sb:true"]);
    expect(withStatement(statements, chosen, "sb", false)).toEqual(["sa:false", "sb:false"]);
  });

  it("câu đúng/sai chỉ xong khi đủ mọi ý", () => {
    const part = ["sa:true", "sb:true", "sc:false"];
    expect(isAnswered("true_false", 4, part)).toBe(false);
    expect(isAnswered("true_false", 4, [...part, "sd:true"])).toBe(true);
    expect(isAnswered("short_answer", 0, ["5"])).toBe(true);
    expect(isWholeKey("true_false", 4, part)).toBe(false);
    expect(isWholeKey("single_choice", 4, ["x"])).toBe(true);
  });

  it("ghi đáp án thành chữ", () => {
    expect(answerText("true_false", statements, ["sa:true", "sc:false"])).toBe("a) Đúng, c) Sai");
    expect(answerText("short_answer", [], ["1,5", "3/2"])).toBe("1,5 hoặc 3/2");
    expect(answerText("single_choice", statements, ["sb"])).toBe("b");
    expect(answerText("true_false", statements, [])).toBe("");
    expect(sameAnswers(["a", "b"], ["b", "a"])).toBe(true);
    expect(sameAnswers(["a"], ["a", "b"])).toBe(false);
  });
});

describe("ô trả lời ngắn", () => {
  function Box({ onAnswer }: { onAnswer: (v: string) => void }) {
    const [value, setValue] = useState("");
    return (
      <>
        <ShortAnswerBox
          label="Câu trả lời"
          value={value}
          disabled={false}
          onChange={(next) => {
            setValue(next);
            onAnswer(next);
          }}
        />
        <button onClick={() => setValue("99")}>máy chủ đổi</button>
      </>
    );
  }

  it("gửi ngay từng thay đổi, giữ dấu cách đang gõ, theo đáp án mới của máy chủ", () => {
    const onAnswer = vi.fn();
    render(<Box onAnswer={onAnswer} />);
    const box = screen.getByLabelText("Câu trả lời");
    fireEvent.change(box, { target: { value: "Hà" } });
    fireEvent.change(box, { target: { value: "Hà " } });
    expect(box).toHaveValue("Hà ");
    expect(onAnswer.mock.calls).toEqual([["Hà"]]);
    fireEvent.click(screen.getByText("máy chủ đổi"));
    expect(box).toHaveValue("99");
  });
});

describe("chọn đúng sai cho từng ý", () => {
  it("mỗi ý là một nhóm hai nút", () => {
    const onChange = vi.fn();
    render(
      <StatementPicker
        options={statements.map((s) => ({ option_id: s.option_id, display_label: s.label, blocks: s.blocks }))}
        selected={["sa:true"]}
        disabled={false}
        onChange={onChange}
      />
    );
    const first = screen.getByRole("group", { name: "Ý a" });
    expect(within(first).getByRole("button", { name: "Đúng" })).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(within(screen.getByRole("group", { name: "Ý c" })).getByRole("button", { name: "Sai" }));
    expect(onChange).toHaveBeenCalledWith(["sa:true", "sc:false"]);
  });
});

describe("giáo viên ghi đáp án", () => {
  it("trả lời ngắn nhận nhiều cách viết, chỉ gửi khi rời ô", () => {
    const onChange = vi.fn();
    render(<KeyPicker name="k" kind="short_answer" options={[]} value={["1,5"]} onChange={onChange} />);
    const box = screen.getByLabelText(/Đáp án được chấp nhận/);
    expect(box).toHaveValue("1,5");
    fireEvent.change(box, { target: { value: "1,5; 3/2 ;" } });
    expect(onChange).not.toHaveBeenCalled();
    fireEvent.blur(box);
    expect(onChange).toHaveBeenCalledWith(["1,5", "3/2"]);
  });
});
