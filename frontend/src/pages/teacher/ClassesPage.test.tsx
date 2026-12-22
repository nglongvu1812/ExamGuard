import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ApiError, rosterApi } from "../../api/client";
import { ConfirmProvider } from "../../components/ConfirmDialog";
import { classroom } from "../../test/teacherFixtures";
import { ClassesPage } from "./ClassesPage";

const settle = () => act(async () => void (await new Promise((r) => setTimeout(r, 0))));

async function open(classes = [classroom()]) {
  vi.spyOn(rosterApi, "listClasses").mockResolvedValue(classes);
  vi.spyOn(rosterApi, "listStudents").mockResolvedValue([
    { id: "s1", roster_code: "HS001", full_name: "Em Giả", archived: false },
  ]);
  render(
    <ConfirmProvider>
      <ClassesPage />
    </ConfirmProvider>
  );
  await settle();
}

afterEach(() => vi.restoreAllMocks());

it("adding a student opens a form that stays open for the next one", async () => {
  await open();
  const create = vi.spyOn(rosterApi, "createStudent").mockResolvedValue({} as never);
  expect(screen.queryByLabelText("Mã học sinh")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Thêm học sinh" }));
  const form = within(screen.getByRole("form", { name: "Thêm học sinh" }));
  fireEvent.change(form.getByLabelText("Mã học sinh"), { target: { value: "HS002" } });
  fireEvent.change(form.getByLabelText("Họ và tên"), { target: { value: "Em Mới" } });
  fireEvent.click(form.getByRole("button", { name: "Thêm vào lớp" }));
  await settle();
  expect(create).toHaveBeenCalledWith("c1", "HS002", "Em Mới");
  expect(form.getByLabelText("Mã học sinh")).toHaveValue("");
});

it("adding a class closes the form when done, keeps it when refused", async () => {
  await open();
  const create = vi.spyOn(rosterApi, "createClass").mockRejectedValueOnce(new ApiError("Lớp này đã có.", 409, null));
  fireEvent.click(screen.getByRole("button", { name: "Thêm lớp" }));
  const form = within(screen.getByRole("form", { name: "Thêm lớp" }));
  fireEvent.change(form.getByLabelText("Tên lớp"), { target: { value: "12A1" } });
  fireEvent.click(form.getByRole("button", { name: "Tạo lớp" }));
  await settle();
  expect(screen.getByRole("alert")).toHaveTextContent("Lớp này đã có.");
  expect(form.getByLabelText("Tên lớp")).toHaveValue("12A1");
  create.mockResolvedValue(classroom({ id: "c2", name: "12A1" }));
  fireEvent.click(form.getByRole("button", { name: "Tạo lớp" }));
  await settle();
  expect(screen.queryByRole("form", { name: "Thêm lớp" })).toBeNull();
  expect(screen.queryByRole("alert")).toBeNull();
});

it("the very first class starts with the form open", async () => {
  await open([]);
  expect(screen.getByRole("form", { name: "Thêm lớp" })).toBeInTheDocument();
});
