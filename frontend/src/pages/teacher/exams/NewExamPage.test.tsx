import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { ConfirmProvider } from "../../../components/ConfirmDialog";
import { ApiError, examApi, questionSetApi, rosterApi } from "../../../api/client";
import { classroom, exam, questionSet, questionSetDetail } from "../../../test/teacherFixtures";
import { NewExamPage } from "./NewExamPage";

const Where = () => <output data-testid="where">{useLocation().pathname}</output>;

async function open() {
  render(
    <ConfirmProvider>
    <MemoryRouter initialEntries={["/exams/new"]}>
      <Routes>
        <Route path="/exams/new" element={<NewExamPage />} />
        <Route path="*" element={null} />
      </Routes>
      <Where />
    </MemoryRouter>
    </ConfirmProvider>
  );
  await screen.findByRole("heading", { name: "Tạo bài kiểm tra" });
}

const openButton = () => screen.getByRole("button", { name: /Mở phòng/ });

beforeEach(() => {
  vi.spyOn(examApi, "listExams").mockResolvedValue([]);
  vi.spyOn(rosterApi, "listClasses").mockResolvedValue([classroom(), classroom({ id: "c2", name: "11B2" })]);
  vi.spyOn(questionSetApi, "list").mockResolvedValue([
    questionSet(),
    questionSet({ id: "empty", title: "Đề trống", question_count: 0 }),
  ]);
  vi.spyOn(questionSetApi, "get").mockImplementation(async (id) =>
    id === "set" ? questionSetDetail(3) : questionSetDetail(0, { id: "empty", title: "Đề trống" })
  );
});
afterEach(() => vi.restoreAllMocks());

it("creates from class, set and minutes", async () => {
  const create = vi.spyOn(examApi, "createExam").mockResolvedValue({ exam: exam({ exam_id: "moi" }) } as never);
  await open();
  await waitFor(() => expect(openButton()).toBeEnabled());
  fireEvent.change(screen.getByLabelText("Lớp"), { target: { value: "c2" } });
  fireEvent.change(screen.getByLabelText("Số phút làm bài"), { target: { value: "45" } });
  expect(screen.getByLabelText("Tên bài")).toHaveValue("Kiểm tra 45 phút");
  fireEvent.click(openButton());
  await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent("/exams/moi"));
  expect(create).toHaveBeenCalledWith({
    classroom_id: "c2",
    title: "Kiểm tra 45 phút",
    duration_s: 2700,
    question_set_id: "set",
    question_version_ids: ["v1", "v2", "v3"],
    shuffle_questions: true,
    shuffle_options: true,
    open_waiting: true,
  });
});

it("keeps a name the teacher typed", async () => {
  await open();
  fireEvent.change(screen.getByLabelText("Tên bài"), { target: { value: "Giữa kỳ" } });
  fireEvent.change(screen.getByLabelText("Số phút làm bài"), { target: { value: "45" } });
  expect(screen.getByLabelText("Tên bài")).toHaveValue("Giữa kỳ");
});

it("drops unticked questions and keeps their order", async () => {
  const create = vi.spyOn(examApi, "createExam").mockResolvedValue({ exam: exam() } as never);
  await open();
  const second = await screen.findByLabelText("Dùng câu 2");
  fireEvent.click(await screen.findByLabelText("Dùng câu 1"));
  fireEvent.click(second);
  fireEvent.click(screen.getByLabelText("Dùng câu 1"));
  expect(screen.getByText("Dùng 2 trên 3 câu")).toBeInTheDocument();
  fireEvent.click(openButton());
  await waitFor(() => expect(create).toHaveBeenCalled());
  expect(create.mock.calls[0]?.[0].question_version_ids).toEqual(["v1", "v3"]);
});

it("cannot open a room with no question", async () => {
  await open();
  for (const n of [1, 2, 3]) fireEvent.click(await screen.findByLabelText(`Dùng câu ${n}`));
  expect(openButton()).toBeDisabled();
  expect(screen.getByText("Hãy chọn ít nhất một câu để mở phòng.")).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Đề"), { target: { value: "empty" } });
  expect(await screen.findByText("Đề này chưa có câu nào dùng được. Hãy duyệt câu ở mục Ngân hàng đề.")).toBeInTheDocument();
  expect(openButton()).toBeDisabled();
});

it.each(["", "0", "241", "1.5"])("does not open with %s minutes", async (minutes) => {
  await open();
  await waitFor(() => expect(openButton()).toBeEnabled());
  fireEvent.change(screen.getByLabelText("Số phút làm bài"), { target: { value: minutes } });
  expect(openButton()).toBeDisabled();
});

it("points to the set page when there is none", async () => {
  vi.mocked(questionSetApi.list).mockResolvedValue([]);
  await open();
  expect(screen.getByText(/Chưa có đề\. Hãy nhập đề ở/)).toHaveTextContent("Chưa có đề. Hãy nhập đề ở mục Ngân hàng đề.");
  expect(screen.getByRole("link", { name: "mục Ngân hàng đề" })).toHaveAttribute("href", "/sets");
  expect(openButton()).toBeDisabled();
});

it("stays on the form and says why when the server refuses", async () => {
  vi.spyOn(examApi, "createExam").mockRejectedValue(new ApiError("Đề này đã ẩn.", 409, null));
  await open();
  await waitFor(() => expect(openButton()).toBeEnabled());
  fireEvent.click(openButton());
  expect(await screen.findByRole("alert")).toHaveTextContent("Đề này đã ẩn.");
  expect(openButton()).toBeEnabled();
});

it("a slow answer for the first set does not replace the one chosen after it", async () => {
  let release = () => {};
  vi.mocked(questionSetApi.list).mockResolvedValue([questionSet(), questionSet({ id: "b", title: "Đề khác" })]);
  vi.mocked(questionSetApi.get).mockImplementation(async (id) => {
    if (id === "set") await new Promise<void>((r) => (release = r));
    return questionSetDetail(id === "set" ? 3 : 1, { id });
  });
  await open();
  fireEvent.change(screen.getByLabelText("Đề"), { target: { value: "b" } });
  expect(await screen.findByText("Dùng 1 trên 1 câu")).toBeInTheDocument();
  release();
  await new Promise((r) => setTimeout(r, 10));
  expect(screen.getByText("Dùng 1 trên 1 câu")).toBeInTheDocument();
});

it("chọn sẵn đề đã có câu, không chọn đề vừa nhập còn trống", async () => {
  vi.mocked(questionSetApi.list).mockResolvedValue([
    questionSet({ id: "empty", title: "Đề mới nhập", question_count: 0, waiting_count: 4 }),
    questionSet({ id: "b", title: "Đề khác" }),
  ]);
  await open();
  await waitFor(() => expect(screen.getByLabelText("Đề")).toHaveValue("b"));
});

it("asks before a new room cancels the one already open for the class", async () => {
  vi.mocked(examApi.listExams).mockResolvedValue([
    exam({ exam_id: "cu", title: "Giữa kỳ", classroom_id: "c1", status: "WAITING" }),
    exam({ exam_id: "khac", title: "Của lớp khác", classroom_id: "c2", status: "WAITING" }),
  ]);
  const create = vi.spyOn(examApi, "createExam").mockResolvedValue({ exam: exam({ exam_id: "moi" }) } as never);
  await open();
  await waitFor(() => expect(openButton()).toBeEnabled());
  fireEvent.click(openButton());
  const dialog = await screen.findByRole("alertdialog");
  expect(dialog).toHaveTextContent("Giữa kỳ");
  expect(dialog).not.toHaveTextContent("Của lớp khác");
  fireEvent.click(within(dialog).getByRole("button", { name: "Quay lại" }));
  await waitFor(() => expect(openButton()).toBeEnabled());
  expect(create).not.toHaveBeenCalled();

  fireEvent.click(openButton());
  const again = await screen.findByRole("alertdialog");
  fireEvent.click(within(again).getByRole("button", { name: "Mở phòng mới" }));
  await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent("/exams/moi"));
});
