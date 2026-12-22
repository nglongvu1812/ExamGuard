import { useState } from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, it } from "vitest";
import { TeacherLayout } from "./TeacherLayout";

function Queue() {
  const [left, setLeft] = useState(["An", "Bình", "Chi"]);
  return (
    <>
      <p>{left.join(", ")}</p>
      <button type="button" onClick={() => setLeft(left.slice(1))}>
        Duyệt
      </button>
    </>
  );
}

it("a double click does not reach the next one in the list", () => {
  render(
    <MemoryRouter>
      <TeacherLayout health={null} healthError={null}>
        <Queue />
      </TeacherLayout>
    </MemoryRouter>
  );
  const button = screen.getByRole("button", { name: "Duyệt" });
  fireEvent.click(button, { detail: 1 });
  fireEvent.click(button, { detail: 2 });
  expect(screen.getByText("Bình, Chi")).toBeInTheDocument();
  fireEvent.click(button, { detail: 1 });
  expect(screen.getByText("Chi")).toBeInTheDocument();
  fireEvent.click(button, { detail: 0 }); // keyboard
  expect(screen.queryByText("Chi")).toBeNull();
});
