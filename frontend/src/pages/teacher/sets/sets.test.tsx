import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  questionApi,
  questionSetApi,
  type ImportJobResponse,
  type QuestionDraftDTO,
  type QuestionSetDetailDTO,
} from "../../../api/client";
import { ConfirmProvider } from "../../../components/ConfirmDialog";
import { questionSet, questionSetDetail } from "../../../test/teacherFixtures";
import { SetListPage } from "./SetListPage";
import { SetPage } from "./SetPage";

const settle = () => act(async () => void (await Promise.resolve()));
const press = async (name: string | RegExp, inside: HTMLElement = document.body) => {
  fireEvent.click(within(inside).getByRole("button", { name }));
  await settle();
};
const button = (name: string | RegExp) => screen.queryByRole("button", { name });

function draft(position: number, extra: Partial<QuestionDraftDTO> = {}): QuestionDraftDTO {
  return {
    id: `d${position}`,
    import_job_id: "job",
    position,
    question_type: "single_choice",
    blocks: [{ type: "text", text: `Câu giả ${position}` }],
    options: [
      { option_id: "a", label: "A", blocks: [{ type: "text", text: "một" }] },
      { option_id: "b", label: "B", blocks: [{ type: "text", text: "hai" }] },
    ],
    answer: { correct_option_ids: ["b"], status: "confirmed", provenance: null },
    source: { file_sha256: "f", filename: "Hàm số.docx", anchors: ["p1"], raw_preview: `Câu ${position}: bản gốc` },
    warnings: [],
    confidence: {},
    status: "DRAFT",
    approved_version_id: null,
    ...extra,
  };
}
const noKey = {
  answer: { correct_option_ids: [], status: "unknown", provenance: null },
  warnings: ["ANSWER_NOT_FOUND"],
};
const job = (drafts: QuestionDraftDTO[]): ImportJobResponse => ({
  job_id: "job",
  status: "NEEDS_REVIEW",
  parser_version: "v1",
  question_set_id: "set",
  summary: { total_questions: drafts.length, warnings_count: 0, unknown_key_count: 0, filename: "Hàm số.docx", sha256: "f" },
  drafts,
});

/** The two pages over a fake server: ``state.set`` and ``state.drafts`` are what it holds. */
async function open(address: string, first: { set?: QuestionSetDetailDTO; drafts?: QuestionDraftDTO[] } = {}) {
  const state = { set: first.set ?? questionSetDetail(3), drafts: first.drafts ?? [] };
  vi.spyOn(questionSetApi, "list").mockResolvedValue([questionSet({ question_count: 3 })]);
  vi.spyOn(questionSetApi, "get").mockImplementation(async () => structuredClone(state.set));
  vi.spyOn(questionApi, "getImportJob").mockImplementation(async () => job(structuredClone(state.drafts)));
  const update = vi.spyOn(questionSetApi, "update").mockImplementation(async (_id, change) => {
    if (change.title) state.set.title = change.title;
    if (change.archived !== undefined) state.set.archived_at = change.archived ? "2026-12-20T00:00:00Z" : null;
    if (change.version_ids) {
      const all = questionSetDetail(5).questions;
      state.set.questions = change.version_ids.map((id, i) => ({ ...all.find((q) => q.version_id === id)!, position: i + 1 }));
    }
    return structuredClone(state.set);
  });
  render(
    <ConfirmProvider>
      <MemoryRouter initialEntries={[address]}>
        <Routes>
          <Route path="/sets" element={<SetListPage />} />
          <Route path="/sets/:setId" element={<SetPage />} />
        </Routes>
      </MemoryRouter>
    </ConfirmProvider>
  );
  await settle();
  await settle();
  return { state, update };
}

const order = () =>
  within(screen.getByRole("list", { name: "Các câu trong đề" }))
    .getAllByRole("listitem")
    .filter((li) => li.dataset.question)
    .map((li) => li.dataset.question);

afterEach(() => vi.restoreAllMocks());

describe("danh sách đề", () => {
  it("import then approve gives one set with the file name", async () => {
    const { state } = await open("/sets", {
      set: questionSetDetail(0, { title: "Hàm số", import_job_id: "job" }),
      drafts: [draft(1), draft(2)],
    });
    const send = vi.spyOn(questionApi, "importFile").mockResolvedValue(job(state.drafts));
    const approve = vi.spyOn(questionApi, "approveReadyInJob").mockImplementation(async () => {
      state.drafts = state.drafts.map((d) => ({ ...d, status: "APPROVED" }));
      state.set = questionSetDetail(2, { title: "Hàm số", import_job_id: "job" });
      return { approved_count: 2, skipped_count: 0 };
    });
    const file = new File(["x"], "Hàm số.docx");
    fireEvent.change(screen.getByLabelText("Nhập đề từ tệp"), { target: { files: [file] } });
    await settle();
    await settle();

    expect(send).toHaveBeenCalledWith(file, "auto");
    expect(screen.getByRole("heading", { name: "Hàm số" })).toBeInTheDocument();
    expect(screen.getByText("Chưa có câu nào trong đề.")).toBeInTheDocument();
    await press("Duyệt 2 câu đã rõ");
    expect(approve).toHaveBeenCalledWith("job");
    expect(order()).toEqual(["v1", "v2"]);
    expect(screen.queryByRole("region", { name: "Câu chờ xem" })).toBeNull();
  });

  it("tệp có nhiều đề thì ở lại danh sách và nói rõ", async () => {
    await open("/sets");
    const many = job([draft(1)]);
    vi.spyOn(questionApi, "importFile").mockResolvedValue({ ...many, summary: { ...many.summary, exams_in_file: 20 } });
    fireEvent.change(screen.getByLabelText("Nhập đề từ tệp"), { target: { files: [new File(["x"], "Bộ đề.docx")] } });
    await settle();
    expect(screen.getByRole("status")).toHaveTextContent("Tệp này có 20 đề");
    expect(screen.getByRole("heading", { name: "Ngân hàng đề" })).toBeInTheDocument();
  });

  it("tệp không đọc được thì nói lý do và ở lại danh sách", async () => {
    await open("/sets");
    vi.spyOn(questionApi, "importFile").mockRejectedValue(new ApiError("Chỉ hỗ trợ file đề .docx.", 400, null));
    fireEvent.change(screen.getByLabelText("Nhập đề từ tệp"), { target: { files: [new File(["x"], "a.txt")] } });
    await settle();
    expect(screen.getByRole("alert")).toHaveTextContent("Chỉ hỗ trợ file đề .docx.");
    expect(screen.getByRole("link", { name: "Hàm số" })).toHaveAttribute("href", "/sets/set");
  });

  it("tệp không có câu nào thì nói ra, không im lặng", async () => {
    await open("/sets");
    vi.spyOn(questionApi, "importFile").mockResolvedValue({ ...job([]), question_set_id: null });
    fireEvent.change(screen.getByLabelText("Nhập đề từ tệp"), { target: { files: [new File(["x"], "scan.pdf")] } });
    await settle();
    expect(screen.getByRole("alert")).toHaveTextContent("Không tìm thấy câu hỏi nào trong tệp");
  });

  it("đề còn câu chờ xem thì ghi rõ; đề đã ẩn chỉ hiện khi hỏi", async () => {
    await open("/sets");
    vi.mocked(questionSetApi.list).mockResolvedValue([
      questionSet({ waiting_count: 2 }),
      questionSet({ id: "old", title: "Đề cũ", archived_at: "2026-12-20T00:00:00Z" }),
    ]);
    fireEvent.click(screen.getByLabelText("Hiện đề đã ẩn"));
    await settle();
    expect(questionSetApi.list).toHaveBeenLastCalledWith(true);
    expect(screen.getByText("2 câu chờ xem")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Đề cũ" })).toBeInTheDocument();
    expect(screen.getByText("Đã ẩn")).toBeInTheDocument();
  });
});

describe("câu chờ xem", () => {
  it("questions without a key stay in the review list", async () => {
    const { state } = await open("/sets/set", {
      set: questionSetDetail(0, { import_job_id: "job" }),
      drafts: [draft(1), draft(2, noKey), draft(3, { warnings: ["MATH_PARSE_WARNING"] })],
    });
    vi.spyOn(questionApi, "approveReadyInJob").mockImplementation(async () => {
      state.drafts[0]!.status = "APPROVED";
      state.set = questionSetDetail(1, { import_job_id: "job" });
      return { approved_count: 1, skipped_count: 2 };
    });
    const review = screen.getByRole("region", { name: "Câu chờ xem" });
    await press("Duyệt 1 câu đã rõ", review);
    expect(within(review).getAllByRole("button", { name: /^Câu \d/ }).map((b) => b.textContent)).toEqual([
      expect.stringContaining("Câu 2"),
      expect.stringContaining("Câu 3"),
    ]);
    expect(within(review).getByText("Chưa thấy đáp án đúng trong tệp. Thầy/cô chọn đáp án.")).toBeInTheDocument();
    expect(button("Duyệt câu này")).toBeDisabled();
    expect(button(/câu đã rõ/)).toBeNull();
  });

  it("chọn đáp án rồi duyệt từng câu", async () => {
    const { state } = await open("/sets/set", {
      set: questionSetDetail(0, { import_job_id: "job" }),
      drafts: [draft(2, noKey)],
    });
    const change = vi.spyOn(questionApi, "updateDraft").mockImplementation(async (_id, body) => {
      state.drafts[0] = draft(2, {
        answer: { correct_option_ids: body.correct_option_ids!, status: "confirmed", provenance: null },
      });
      return state.drafts[0];
    });
    const approve = vi.spyOn(questionApi, "approveDraft").mockImplementation(async () => {
      state.drafts[0]!.status = "APPROVED";
      return { question_id: "q", version_id: "v" };
    });
    fireEvent.click(screen.getByRole("radio", { name: /A\./ }));
    await settle();
    expect(change).toHaveBeenCalledWith("d2", { correct_option_ids: ["a"] });
    await press("Duyệt câu này");
    expect(approve).toHaveBeenCalledWith("d2");
    expect(screen.queryByRole("region", { name: "Câu chờ xem" })).toBeNull();
  });

  it("câu đúng/sai: chọn đủ từng ý mới duyệt được; đổi được dạng câu", async () => {
    const truth = draft(1, {
      question_type: "true_false",
      options: ["a", "b"].map((l) => ({ option_id: l, label: l, blocks: [{ type: "text", text: `ý ${l}` }] })),
      answer: { correct_option_ids: ["a:true"], status: "confirmed", provenance: null },
    });
    await open("/sets/set", { set: questionSetDetail(0, { import_job_id: "job" }), drafts: [truth] });
    expect(button(/câu đã rõ/)).toBeNull();
    expect(button("Duyệt câu này")).toBeDisabled();
    const change = vi.spyOn(questionApi, "updateDraft").mockResolvedValue({
      ...truth,
      answer: { ...truth.answer, correct_option_ids: ["a:true", "b:false"] },
    });
    fireEvent.click(within(screen.getByRole("group", { name: "Ý b" })).getByLabelText("Sai"));
    await settle();
    expect(change).toHaveBeenCalledWith("d1", { correct_option_ids: ["a:true", "b:false"] });
    expect(button("Duyệt câu này")).toBeEnabled();

    fireEvent.change(screen.getByLabelText("Dạng câu hỏi"), { target: { value: "short_answer" } });
    await settle();
    expect(change).toHaveBeenLastCalledWith("d1", { question_type: "short_answer" });
  });

  it("bỏ câu không dùng thì hỏi lại rồi mới bỏ", async () => {
    const { state } = await open("/sets/set", {
      set: questionSetDetail(0, { import_job_id: "job" }),
      drafts: [draft(1), draft(2)],
    });
    const drop = vi.spyOn(questionApi, "discardDraft").mockImplementation(async () => {
      state.drafts[0]!.status = "DISCARDED";
      return state.drafts[0]!;
    });
    await press("Bỏ câu này");
    expect(drop).not.toHaveBeenCalled();
    await press("Bỏ câu", screen.getByRole("alertdialog"));
    await settle();
    expect(drop).toHaveBeenCalledWith("d1");
    expect(screen.getByRole("heading", { name: "Còn 1 câu chờ thầy/cô xem" })).toBeInTheDocument();
  });

  it("sửa chữ không làm mất công thức hay đổi thứ tự các đoạn", async () => {
    const blocks = [
      { type: "text", text: "Tính " },
      { type: "math", latex: "x^2" },
      { type: "text", text: " tại x = 2" },
    ];
    await open("/sets/set", {
      set: questionSetDetail(0, { import_job_id: "job" }),
      drafts: [draft(1, { blocks })],
    });
    const change = vi.spyOn(questionApi, "updateDraft").mockResolvedValue(draft(1, { blocks }));
    await press("Sửa chữ");
    fireEvent.change(screen.getByLabelText("Đoạn chữ 2"), { target: { value: " tại x = 3" } });
    await press("Lưu chữ");
    expect(change).toHaveBeenCalledWith("d1", {
      blocks: [blocks[0], blocks[1], { type: "text", text: " tại x = 3" }],
      options: draft(1).options,
    });
  });

  it("sửa được chữ của phương án máy đọc sai", async () => {
    await open("/sets/set", { set: questionSetDetail(0, { import_job_id: "job" }), drafts: [draft(1)] });
    const change = vi.spyOn(questionApi, "updateDraft").mockResolvedValue(draft(1));
    await press("Sửa chữ");
    fireEvent.change(screen.getByLabelText("Phương án B, đoạn 1"), { target: { value: "hải" } });
    await press("Lưu chữ");
    expect(change).toHaveBeenCalledWith("d1", {
      blocks: draft(1).blocks,
      options: [draft(1).options[0], { option_id: "b", label: "B", blocks: [{ type: "text", text: "hải" }] }],
    });
  });

  it("thêm được phương án máy đọc sót, bỏ phương án để trống", async () => {
    const [a, b] = draft(1).options;
    const options = [a!, { ...b!, label: "C" }];
    await open("/sets/set", { set: questionSetDetail(0, { import_job_id: "job" }), drafts: [draft(1, { options })] });
    const change = vi.spyOn(questionApi, "updateDraft").mockResolvedValue(draft(1));
    await press("Sửa chữ");
    await press("Thêm phương án");
    await press("Thêm phương án");
    fireEvent.change(screen.getByLabelText("Phương án B, đoạn 1"), { target: { value: "ba" } });
    await press("Lưu chữ");
    expect(change.mock.calls[0]![1].options).toEqual([
      a,
      { option_id: expect.any(String), label: "B", blocks: [{ type: "text", text: "ba" }] },
      options[1],
    ]);
  });

  it("câu từ bản quét: cảnh báo, hiện đúng phần trang gốc, không nằm trong nhóm duyệt nhanh", async () => {
    const source = { ...draft(1).source, scan: [{ asset_id: "page", box: [0.1, 0.2, 0.6, 0.4] }] };
    await open("/sets/set", {
      set: questionSetDetail(0, { import_job_id: "job" }),
      drafts: [draft(1, { source, warnings: ["SCANNED_PAGE", "SCAN_PICTURE"] })],
    });
    expect(screen.getByText(/so từng chữ và đáp án với tệp gốc/)).toBeInTheDocument();
    expect(screen.getByText(/dính nét bút khoanh đáp án/)).toBeInTheDocument();
    expect(button(/câu đã rõ/)).toBeNull();
    expect(screen.queryByText("Chữ trong tệp gốc")).toBeNull();
    const page = screen.getByRole("img", { name: "Câu này trên bản quét" });
    expect(page).toHaveAttribute("src", "/api/v1/assets/page");
    // The part shown is half as wide as the page and starts a tenth in, with a little room around it.
    expect(parseFloat(page.style.width)).toBeCloseTo(100 / 0.516);
    expect(parseFloat(page.style.left)).toBeCloseTo((-100 * 0.092) / 0.516);
    expect(parseFloat(page.style.top)).toBeCloseTo((-100 * 0.192) / 0.216);
  });
});

describe("sửa đề", () => {
  it("rename, reorder, remove, hide", async () => {
    const { update } = await open("/sets/set");
    expect(order()).toEqual(["v1", "v2", "v3"]);

    await press("Đổi tên");
    fireEvent.change(screen.getByLabelText("Tên đề"), { target: { value: "Hàm số 12" } });
    await press("Lưu tên");
    expect(update).toHaveBeenLastCalledWith("set", { title: "Hàm số 12" });
    expect(screen.getByRole("heading", { name: "Hàm số 12" })).toBeInTheDocument();

    await press("Đưa câu 3 lên");
    expect(update).toHaveBeenLastCalledWith("set", { version_ids: ["v1", "v3", "v2"] });
    expect(order()).toEqual(["v1", "v3", "v2"]);
    expect(button("Đưa câu 2 lên")).toHaveFocus();
    await press("Đưa câu 1 xuống");
    expect(order()).toEqual(["v3", "v1", "v2"]);

    await press("Bỏ câu 1");
    const dialog = screen.getByRole("alertdialog");
    expect(dialog).toHaveTextContent("Buổi thi đã tạo không đổi");
    await press("Bỏ câu", dialog);
    expect(update).toHaveBeenLastCalledWith("set", { version_ids: ["v1", "v2"] });

    await press("Ẩn đề");
    expect(update).toHaveBeenLastCalledWith("set", { archived: true });
    await press("Khôi phục");
    expect(update).toHaveBeenLastCalledWith("set", { archived: false });
  });

  it("câu đầu không lên được nữa, câu cuối không xuống được nữa", async () => {
    const { update } = await open("/sets/set");
    await press("Đưa câu 1 lên");
    await press("Đưa câu 3 xuống");
    expect(update).not.toHaveBeenCalled();
    expect(button("Đưa câu 1 lên")).toHaveAttribute("aria-disabled", "true");
  });

  it("thêm câu từ đề khác, không đưa ra câu đã có", async () => {
    const { update } = await open("/sets/set", { set: questionSetDetail(2) });
    vi.mocked(questionSetApi.list).mockResolvedValue([questionSet(), questionSet({ id: "other", title: "Đề khác" })]);
    await press("Thêm câu từ đề khác");
    expect(screen.queryByRole("option", { name: /^Hàm số/ })).toBeNull();
    vi.mocked(questionSetApi.get).mockResolvedValue(questionSetDetail(4, { id: "other" }));
    fireEvent.change(screen.getByLabelText("Lấy từ đề"), { target: { value: "other" } });
    await settle();
    expect(screen.getAllByRole("checkbox")).toHaveLength(2);
    fireEvent.click(screen.getByRole("checkbox", { name: /Câu giả 4/ }));
    await press("Thêm 1 câu");
    expect(update).toHaveBeenLastCalledWith("set", { version_ids: ["v1", "v2", "v4"] });
  });

  it("lưu hỏng thì nói rõ và giữ thứ tự cũ", async () => {
    const { update } = await open("/sets/set");
    update.mockRejectedValue(new TypeError("Failed to fetch"));
    await press("Đưa câu 3 lên");
    expect(screen.getByRole("alert")).toHaveTextContent("Chưa kết nối được với máy chủ");
    expect(order()).toEqual(["v1", "v2", "v3"]);
  });
});
