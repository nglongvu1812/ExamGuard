import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, roomApi, systemApi, type AttemptStatusResponse } from "../../api/client";
import { StudentApp } from "../../student/StudentApp";

const NAMES = {
  room_code: "ABC123",
  exam_title: "Kiểm tra 15 phút",
  class_name: "12A1",
  exam_status: "WAITING",
  names: [
    { student_id: "s-an", full_name: "Nguyễn Văn An", roster_code: null, taken: false },
    { student_id: "s-binh", full_name: "Trần Thị Bình", roster_code: null, taken: true },
  ],
};

const PENDING: AttemptStatusResponse = {
  attempt_id: "att-1",
  exam_id: "ex-1",
  room_code: "ABC123",
  exam_title: "Kiểm tra 15 phút",
  exam_status: "WAITING",
  student_id: "s-an",
  student_name: "Nguyễn Văn An",
  roster_code: "HS001",
  state: "PENDING_APPROVAL",
};

function openAt(path: string) {
  window.history.replaceState(null, "", path);
  return render(<StudentApp />);
}

describe("Học sinh chọn tên để vào phòng", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.sessionStorage.clear();
    window.localStorage.clear();
    vi.spyOn(systemApi, "getHealth").mockResolvedValue({
      status: "ok",
      app_name: "ExamGuard",
      app_version: "0.1.1",
      db_ok: true,
      db_journal_mode: "wal",
      data_dir_writable: true,
      server_time_utc: "2026-12-21T00:00:00Z",
    });
    vi.spyOn(roomApi, "names").mockResolvedValue(NAMES);
    vi.spyOn(roomApi, "getMyAttempt").mockResolvedValue(PENDING);
  });

  it("mở bằng QR thì thấy ngay danh sách tên, không có ô mã phòng", async () => {
    openAt("/join?room=abc123");
    expect(await screen.findByRole("button", { name: /Nguyễn Văn An/ })).toBeInTheDocument();
    expect(roomApi.names).toHaveBeenCalledWith("ABC123");
    expect(screen.queryByLabelText("Mã phòng")).not.toBeInTheDocument();
  });

  it("mở bằng địa chỉ ngắn thì nhập mã phòng trước", async () => {
    openAt("/join");
    fireEvent.change(await screen.findByLabelText("Mã phòng"), { target: { value: "abc123" } });
    fireEvent.click(screen.getByRole("button", { name: "Xem danh sách tên" }));
    expect(await screen.findByRole("button", { name: /Nguyễn Văn An/ })).toBeInTheDocument();
  });

  it("báo khi không thấy phòng", async () => {
    vi.mocked(roomApi.names).mockRejectedValue(
      new ApiError("Không tìm thấy phòng thi đang mở với mã này.", 404, null)
    );
    openAt("/join?room=ZZZZZZ");
    expect(await screen.findByRole("alert")).toHaveTextContent("Không tìm thấy phòng thi đang mở với mã này.");
    expect(screen.getByLabelText("Mã phòng")).toBeInTheDocument();
  });

  it("tìm tên gõ không dấu", async () => {
    openAt("/join?room=ABC123");
    fireEvent.change(await screen.findByLabelText("Tìm tên"), { target: { value: "an" } });
    expect(screen.getByRole("button", { name: /Nguyễn Văn An/ })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Tìm tên"), { target: { value: "van an" } });
    expect(screen.queryByRole("button", { name: /Trần Thị Bình/ })).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Tìm tên"), { target: { value: "tran thi" } });
    expect(screen.getByRole("button", { name: /Trần Thị Bình/ })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Tìm tên"), { target: { value: "khong co" } });
    expect(screen.getByText("Không thấy tên em? Hãy báo thầy/cô.")).toBeInTheDocument();
  });

  it("tên đã có máy giữ hiện Đã vào và không chạm được", async () => {
    openAt("/join?room=ABC123");
    const taken = await screen.findByRole("button", { name: /Trần Thị Bình/ });
    expect(taken).toBeDisabled();
    expect(taken).toHaveTextContent("Đã vào");
  });

  it("chạm tên, xác nhận rồi chờ thầy cô", async () => {
    const join = vi.spyOn(roomApi, "join").mockResolvedValue({ attempt_token: "tok-1", attempt: PENDING });
    openAt("/join?room=ABC123");
    fireEvent.click(await screen.findByRole("button", { name: /Nguyễn Văn An/ }));
    expect(screen.getByText("Em là Nguyễn Văn An?")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Không phải, chọn lại" }));
    fireEvent.click(await screen.findByRole("button", { name: /Nguyễn Văn An/ }));
    fireEvent.click(screen.getByRole("button", { name: "Đúng, vào phòng" }));

    expect(await screen.findByText("Chờ thầy/cô cho vào lớp")).toBeInTheDocument();
    expect(join).toHaveBeenCalledWith("ABC123", "s-an", expect.stringMatching(/.{8,}/));
    expect(JSON.parse(window.localStorage.getItem("eg_last_join") ?? "{}")).toMatchObject({
      student_id: "s-an",
      full_name: "Nguyễn Văn An",
    });
  });

  it("tên vừa bị máy khác chọn thì báo đúng lời nhắn", async () => {
    vi.spyOn(roomApi, "join").mockRejectedValue(
      new ApiError("Tên này đã có máy khác chọn. Hãy báo thầy/cô để được kiểm tra.", 409, null)
    );
    openAt("/join?room=ABC123");
    fireEvent.click(await screen.findByRole("button", { name: /Nguyễn Văn An/ }));
    fireEvent.click(screen.getByRole("button", { name: "Đúng, vào phòng" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Tên này đã có máy khác chọn. Hãy báo thầy/cô để được kiểm tra."
    );
    expect(await screen.findByLabelText("Tìm tên")).toBeInTheDocument();
  });

  it("chọn tên khác mà bị từ chối thì ở lại danh sách, không quay về lời mời tiếp tục", async () => {
    window.localStorage.setItem(
      "eg_last_join",
      JSON.stringify({ room_code: "ABC123", student_id: "s-old", full_name: "Lê Cũ", exam_title: "Kiểm tra 15 phút" })
    );
    vi.spyOn(roomApi, "join").mockRejectedValue(
      new ApiError("Tên này đã có máy khác chọn. Hãy báo thầy/cô để được kiểm tra.", 409, null)
    );
    openAt("/join?room=ABC123");
    fireEvent.click(await screen.findByRole("button", { name: "Chọn tên khác" }));
    fireEvent.click(screen.getByRole("button", { name: /Nguyễn Văn An/ }));
    fireEvent.click(screen.getByRole("button", { name: "Đúng, vào phòng" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Tên này đã có máy khác chọn.");
    await waitFor(() => expect(roomApi.names).toHaveBeenCalledTimes(2));
    expect(await screen.findByLabelText("Tìm tên")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Tiếp tục làm bài" })).not.toBeInTheDocument();
  });

  it("chọn nhầm tên thì trả lại và quay về danh sách", async () => {
    vi.spyOn(roomApi, "join").mockResolvedValue({ attempt_token: "tok-1", attempt: PENDING });
    const release = vi.spyOn(roomApi, "releaseName").mockResolvedValue({ status: "released" });
    openAt("/join?room=ABC123");
    fireEvent.click(await screen.findByRole("button", { name: /Nguyễn Văn An/ }));
    fireEvent.click(screen.getByRole("button", { name: "Đúng, vào phòng" }));

    fireEvent.click(await screen.findByRole("button", { name: "Em chọn nhầm tên" }));
    await waitFor(() => expect(release).toHaveBeenCalledWith("tok-1", "att-1"));
    expect(await screen.findByLabelText("Tìm tên")).toBeInTheDocument();
  });

  it("quét lại QR trên cùng máy thì mời tiếp tục bài đang làm", async () => {
    window.localStorage.setItem(
      "eg_last_join",
      JSON.stringify({
        room_code: "ABC123",
        student_id: "s-an",
        full_name: "Nguyễn Văn An",
        exam_title: "Kiểm tra 15 phút",
      })
    );
    const join = vi.spyOn(roomApi, "join").mockResolvedValue({ attempt_token: "tok-2", attempt: PENDING });
    openAt("/join?room=ABC123");
    expect(await screen.findByText("Em đang làm bài Kiểm tra 15 phút.")).toBeInTheDocument();
    // A shared phone must say whose work this is before anyone taps "continue".
    expect(screen.getByText("Nguyễn Văn An")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Tiếp tục làm bài" }));
    await waitFor(() => expect(join).toHaveBeenCalledWith("ABC123", "s-an", expect.any(String)));
    expect(await screen.findByText("Chờ thầy/cô cho vào lớp")).toBeInTheDocument();
  });
});
