import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { RoomMonitoringSnapshotDTO } from "../../api/client";
import { resultsOverview, snapshot } from "../../test/teacherFixtures";
import { LateAnswersPanel } from "./LateAnswersPanel";
import { RoomAlerts } from "./RoomAlerts";

const interrupted = {
  is_paused: true,
  interruption: { from: "2026-12-20T00:00:00Z", detected_at: "2026-12-20T00:04:00Z", gap_s: 240 },
};

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("RoomAlerts", () => {
  const show = (snap: RoomMonitoringSnapshotDTO) => {
    const onResume = vi.fn();
    const onClose = vi.fn();
    const view = render(<RoomAlerts snapshot={snap} onResume={onResume} onClose={onClose} />);
    return { onResume, onClose, ...view };
  };

  it("hỏi bù giờ sau khi bị gián đoạn", () => {
    const { onResume } = show(snapshot(interrupted));
    expect(
      screen.getByText("Bị gián đoạn khoảng 4 phút. Bù giờ cho cả lớp?")
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Bù giờ và tiếp tục" }));
    fireEvent.click(screen.getByRole("button", { name: "Tiếp tục, không bù giờ" }));
    expect(onResume.mock.calls).toEqual([[true], [false]]);
  });

  it("gián đoạn dưới một phút thì ghi theo giây", () => {
    show(snapshot({ is_paused: true, interruption: { ...interrupted.interruption, gap_s: 12 } }));
    expect(
      screen.getByText("Bị gián đoạn khoảng 12 giây. Bù giờ cho cả lớp?")
    ).toBeInTheDocument();
  });

  it("hết giờ thì nói còn mấy em chưa nộp và đưa nút đóng phòng", () => {
    const { onClose } = show(
      snapshot({ remaining_s: 0 }, { time_up_unsubmitted_count: 2, extra_time_running_count: 1 })
    );
    expect(screen.getByText(/Đã hết giờ, còn 2 em chưa nộp được/)).toBeInTheDocument();
    expect(screen.getByText(/1 em còn giờ riêng/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Đóng phòng thu bài" }));
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("hết giờ và mọi em đã nộp", () => {
    show(snapshot({ remaining_s: 0 }));
    expect(screen.getByText(/Đã hết giờ, các em đã nộp hết/)).toBeInTheDocument();
  });

  it("không có gì cần báo thì không hiện gì", () => {
    expect(show(snapshot()).container).toBeEmptyDOMElement();
  });
});

const button = (name: string) => screen.queryByRole("button", { name });

describe("LateAnswersPanel", () => {
  it("so đáp án trong bài nộp với đáp án đến muộn và cần lý do", () => {
    const onDecide = vi.fn();
    render(<LateAnswersPanel overview={resultsOverview(true)} onDecide={onDecide} />);
    const group = within(screen.getByRole("group", { name: "HS1 Em Giả" }));
    expect(group.getByText("một")).toBeInTheDocument();
    expect(group.getByText("hai")).toBeInTheDocument();
    const received = new Date("2026-12-20T00:16:30Z").toLocaleTimeString("vi-VN", { hour12: false });
    expect(group.getByText(new RegExp(received))).toBeInTheDocument();
    expect(
      screen.getByText("Giờ trên điện thoại chỉ để tham khảo vì học sinh chỉnh được.")
    ).toBeInTheDocument();

    expect(group.getByRole("button", { name: "Nhận đáp án" })).toBeDisabled();
    fireEvent.change(group.getByLabelText("Lý do"), { target: { value: "Mất Wi-Fi" } });
    fireEvent.click(group.getByRole("button", { name: "Nhận đáp án" }));
    fireEvent.click(group.getByRole("button", { name: "Không nhận" }));
    expect(onDecide.mock.calls).toEqual([
      ["att-1", true, "Mất Wi-Fi"],
      ["att-1", false, "Mất Wi-Fi"],
    ]);
  });

  it("đã quyết thì chỉ ghi lại quyết định", () => {
    render(<LateAnswersPanel overview={resultsOverview(false)} onDecide={vi.fn()} />);
    expect(screen.getByText("Đã nhận: Mất Wi-Fi")).toBeInTheDocument();
    expect(button("Nhận đáp án")).toBeNull();
  });

  it("không có đáp án đến muộn thì không hiện gì", () => {
    const { container } = render(
      <LateAnswersPanel overview={{ ...resultsOverview(false), late_answers: [] }} onDecide={vi.fn()} />
    );
    expect(container).toBeEmptyDOMElement();
  });
});
