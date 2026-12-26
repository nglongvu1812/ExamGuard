import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { RichContentBlocks } from "./RichContentBlocks";

describe("RichContentBlocks", () => {
  it("draws chemistry written with \\ce", () => {
    const { container } = render(<RichContentBlocks blocks={[{ type: "math", latex: "\\ce{H2SO4 ->[t^o] SO3}" }]} />);
    expect(container.querySelector(".katex")).not.toBeNull();
    expect(container.querySelector(".katex-error")).toBeNull();
  });

  // One of each structure the Word reader writes (backend/tests/test_v05_formulas.py).
  it.each([
    "\\left\\{\\begin{aligned}&x+y=1\\\\&x-y=3\\end{aligned}\\right.",
    "\\left[\\begin{matrix}1 & 2 \\\\ 3 & 4\\end{matrix}\\right]",
    "\\left({{n}\\atop{k}}\\right)",
    "\\xrightleftharpoons[{xt}]{t{}^\\circ}",
    "{}^{238}_{92}\\mathrm{U}",
    "\\text{điều kiện }x>0",
    "\\lim\\limits_{x\\to 2} \\frac{x}{2}",
    "\\overrightarrow{AB}+\\underbrace{a}+\\boxed{b}",
    "50\\%\\&3",
  ])("draws %s without an error", (latex) => {
    const { container } = render(<RichContentBlocks blocks={[{ type: "math", latex }]} />);
    expect(container.querySelector(".katex-html")).not.toBeNull();
    expect(container.querySelector(".katex-error")).toBeNull();
  });

  it("keeps words and formulas in one line of text, without a gap inside a chemical name", () => {
    const { container } = render(
      <RichContentBlocks
        blocks={[
          { type: "text", text: "Cho Ca(OH" },
          { type: "math", latex: "\\mathrm{)}_{2}", tight: true },
          { type: "text", text: " và" },
          { type: "math", latex: "x" },
        ]}
      />
    );
    expect(container.querySelector(".flex")).toBeNull();
    const formulas = [...container.querySelectorAll("[data-math]")];
    expect(formulas.map((f) => f.className.includes("mx-"))).toEqual([false, true]);
  });

  it("underlines the words the question is about", () => {
    const { container } = render(
      <RichContentBlocks blocks={[{ type: "text", text: "h" }, { type: "text", text: "a", underline: true }, { type: "text", text: "t" }]} />
    );
    expect(container.querySelector("u")?.textContent).toBe("a");
    expect(container.textContent).toBe("hat");
  });

  it("puts a formula that stood alone in the file on its own line", () => {
    const { container } = render(<RichContentBlocks blocks={[{ type: "math", latex: "y=x", display: true }]} />);
    expect(container.querySelector(".katex-display")).not.toBeNull();
  });

  it("still shows what was typed when a formula cannot be drawn", () => {
    render(<RichContentBlocks blocks={[{ type: "math", latex: "\\frac{1" }]} />);
    expect(screen.getByText("\\frac{1")).toBeInTheDocument();
  });

  it("says so when a formula came out empty", () => {
    render(<RichContentBlocks blocks={[{ type: "math", latex: "" }]} />);
    expect(screen.getByText("[Không đọc được công thức]")).toBeInTheDocument();
  });
});
